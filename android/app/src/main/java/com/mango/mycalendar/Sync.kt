package com.mango.mycalendar

import java.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.KeyFactory
import java.security.PrivateKey
import java.security.Signature
import java.security.spec.PKCS8EncodedKeySpec

/**
 * Firebase(Firestore) 동기화. PC 앱의 mycal/sync.py와 같은 방식이다.
 * 바뀐 일정만 올리고, 지난번 이후에 바뀐 것만 받는다. 양쪽에서 고쳤으면 나중에 고친 쪽이 남는다.
 */
class SyncError(message: String, val offline: Boolean = false) : Exception(message)

object Sync {
    const val HOST = "https://firestore.googleapis.com/v1"
    private const val SCOPE = "https://www.googleapis.com/auth/datastore"
    private const val BATCH = 200
    private const val PAGE = 300

    fun privateKey(pem: String): PrivateKey {
        val body = pem.lines().filter { "-----" !in it }.joinToString("")
        return KeyFactory.getInstance("RSA").generatePrivate(PKCS8EncodedKeySpec(Base64.getMimeDecoder().decode(body)))
    }

    fun readKey(text: String): JSONObject {
        try {
            val key = JSONObject(text)
            require(key.optString("type") == "service_account")
            privateKey(key.getString("private_key"))
            key.getString("project_id"); key.getString("client_email")
            return key
        } catch (e: Exception) {
            throw SyncError("서비스 계정 키 파일이 아닙니다. Firebase의 '새 비공개 키 생성'으로 받은 .json 파일을 골라주세요.")
        }
    }

    private fun pack(e: Event) = JSONObject()
        .put("date", JSONObject().put("stringValue", e.date))
        .put("name", JSONObject().put("stringValue", e.name))
        .put("time", JSONObject().put("stringValue", e.time))
        .put("cat", JSONObject().put("integerValue", e.cat.toString()))
        .put("created", JSONObject().put("doubleValue", e.created))
        .put("updated", JSONObject().put("doubleValue", e.updated))
        .put("deleted", JSONObject().put("booleanValue", e.deleted != 0))

    private fun unpack(doc: JSONObject): Event {
        val f = doc.getJSONObject("fields")
        fun value(k: String): Any? = f.optJSONObject(k)?.let { o -> o.keys().asSequence().firstOrNull()?.let { o.get(it) } }
        fun num(k: String) = value(k)?.toString()?.toDoubleOrNull() ?: 0.0
        return Event(
            doc.getString("name").substringAfterLast("/"), value("date")?.toString() ?: "", value("name")?.toString() ?: "",
            value("time")?.toString() ?: "", value("cat")?.toString()?.toDoubleOrNull()?.toInt() ?: -1,
            num("created"), num("updated"), if (value("deleted") == true || value("deleted")?.toString() == "true") 1 else 0,
        )
    }

    class Client(private val key: JSONObject, private val host: String = HOST) {
        private val private = privateKey(key.getString("private_key"))
        private var token: String? = null
        private var until = 0L
        private var root: String? = null

        private fun open(url: String, body: ByteArray?, type: String, auth: Boolean): Any {
            val c = try { URL(url).openConnection() as HttpURLConnection } catch (e: IOException) { throw offline() }
            try {
                c.connectTimeout = 25000; c.readTimeout = 25000
                c.setRequestProperty("Content-Type", type)
                if (auth) c.setRequestProperty("Authorization", "Bearer $token")
                if (body != null) {
                    c.requestMethod = "POST"; c.doOutput = true
                    c.outputStream.use { it.write(body) }
                }
                val code = c.responseCode
                if (code >= 400) throw explain(code, c.errorStream?.bufferedReader()?.readText().orEmpty())
                val text = c.inputStream.bufferedReader().readText().trim()
                return if (text.startsWith("[")) JSONArray(text) else JSONObject(text)
            } catch (e: SyncError) {
                throw e
            } catch (e: IOException) {
                throw offline()
            } finally {
                c.disconnect()
            }
        }

        private fun offline() = SyncError("인터넷에 연결되지 않았습니다. 연결되면 자동으로 이어집니다.", offline = true)

        private fun explain(code: Int, body: String): SyncError {
            val low = body.lowercase()
            val text = when {
                "invalid_grant" in low && ("iat" in low || "exp" in low || "timeframe" in low) ->
                    "이 기기의 시계가 맞지 않아 로그인하지 못했습니다. 날짜와 시간을 자동으로 맞춰주세요."
                "invalid_grant" in low || "invalid_client" in low || code == 401 -> "키가 지워졌거나 더 이상 쓸 수 없습니다. Firebase에서 새 키를 받아주세요."
                "has not been used" in low || "service_disabled" in low || "is disabled" in low ->
                    "Firestore가 아직 켜지지 않았습니다. 방금 만드셨다면 몇 분 뒤에 다시 해주세요."
                "datastore mode" in low -> "데이터베이스가 다른 방식(Datastore 모드)으로 만들어졌습니다. Native 모드로 만들어야 합니다."
                code == 429 || "resource_exhausted" in low -> "오늘 무료 사용량을 다 썼습니다. 내일 자동으로 이어집니다."
                code == 403 -> "이 키에 데이터베이스를 쓸 권한이 없습니다."
                code == 404 -> "이 프로젝트에서 Firestore 데이터베이스를 찾지 못했습니다."
                else -> "Firebase가 오류를 돌려줬습니다. (번호 $code)"
            }
            return SyncError(text, offline = code >= 500)
        }

        private fun b64(data: ByteArray): String = Base64.getUrlEncoder().withoutPadding().encodeToString(data)

        private fun login() {
            val t = System.currentTimeMillis() / 1000
            if (token != null && t < until - 120) return
            val uri = key.optString("token_uri", "https://oauth2.googleapis.com/token")
            val head = b64("""{"alg":"RS256","typ":"JWT"}""".toByteArray())
            val claim = b64(JSONObject().put("iss", key.getString("client_email")).put("scope", SCOPE).put("aud", uri)
                .put("iat", t).put("exp", t + 3600).toString().toByteArray())
            val unsigned = "$head.$claim"
            val sig = Signature.getInstance("SHA256withRSA").run { initSign(private); update(unsigned.toByteArray()); sign() }
            val form = "grant_type=" + URLEncoder.encode("urn:ietf:params:oauth:grant-type:jwt-bearer", "UTF-8") +
                "&assertion=" + URLEncoder.encode("$unsigned.${b64(sig)}", "UTF-8")
            val got = open(uri, form.toByteArray(), "application/x-www-form-urlencoded", false) as JSONObject
            token = got.getString("access_token")
            until = t + got.optLong("expires_in", 3600)
        }

        fun call(path: String, body: JSONObject? = null): Any {
            login()
            return open("$host/$path", body?.toString()?.toByteArray(), "application/json", true)
        }

        /** 쓸 데이터베이스를 찾는다. 이름을 따로 붙여 만들었어도 찾아낸다. */
        private fun connect(): String {
            root?.let { return it }
            val base = "projects/${key.getString("project_id")}/databases"
            val list = (call(base) as JSONObject).optJSONArray("databases") ?: JSONArray()
            val names = (0 until list.length()).map { list.getJSONObject(it) }
                .filter { it.optString("type") != "DATASTORE_MODE" }.map { it.getString("name") }
            if (names.isEmpty()) throw SyncError("이 프로젝트에서 Firestore 데이터베이스를 찾지 못했습니다.")
            return (if (names.any { it.endsWith("/(default)") }) "$base/(default)" else "$base/${names[0].substringAfterLast("/")}")
                .also { root = it }
        }

        fun push(rows: List<Event>) {
            val docs = "${connect()}/documents"
            for (part in rows.chunked(BATCH)) {
                val writes = JSONArray()
                for (r in part) writes.put(JSONObject()
                    .put("update", JSONObject().put("name", "$docs/events/${r.id}").put("fields", pack(r)))
                    .put("updateTransforms", JSONArray().put(JSONObject().put("fieldPath", "at").put("setToServerValue", "REQUEST_TIME"))))
                call("$docs:commit", JSONObject().put("writes", writes))
            }
        }

        /** cursor([서버시각, 문서이름]) 뒤에 바뀐 것을 모두 받는다. */
        fun pull(start: JSONArray?): Pair<List<Event>, JSONArray?> {
            val docs = "${connect()}/documents"
            val rows = mutableListOf<Event>()
            var cursor = start
            while (true) {
                val query = JSONObject()
                    .put("from", JSONArray().put(JSONObject().put("collectionId", "events")))
                    .put("limit", PAGE)
                    .put("orderBy", JSONArray().put(JSONObject().put("field", JSONObject().put("fieldPath", "at")))
                        .put(JSONObject().put("field", JSONObject().put("fieldPath", "__name__"))))
                if (cursor != null) query.put("startAt", JSONObject().put("before", false).put("values", JSONArray()
                    .put(JSONObject().put("timestampValue", cursor.getString(0)))
                    .put(JSONObject().put("referenceValue", cursor.getString(1)))))
                val answer = call("$docs:runQuery", JSONObject().put("structuredQuery", query)) as JSONArray
                val got = (0 until answer.length()).mapNotNull { answer.getJSONObject(it).optJSONObject("document") }
                rows += got.map { unpack(it) }
                if (got.isNotEmpty()) {
                    val last = got.last()
                    cursor = JSONArray().put(last.getJSONObject("fields").getJSONObject("at").getString("timestampValue")).put(last.getString("name"))
                }
                if (got.size < PAGE) return rows to cursor
            }
        }
    }

    /** 한 번의 동기화(네트워크 부분). 먼저 받고, 서버 것이 더 새로운 일정은 빼고 올린다. */
    fun exchange(client: Client, dirty: List<Event>, cursor: JSONArray?): Triple<List<Event>, List<Event>, JSONArray?> {
        val (remote, next) = client.pull(cursor)
        val newer = remote.associate { it.id to it.updated }
        val send = dirty.filter { (newer[it.id] ?: -1.0) < it.updated }
        client.push(send)
        return Triple(remote, send, next)
    }
}
