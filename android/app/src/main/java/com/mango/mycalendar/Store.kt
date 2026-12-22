package com.mango.mycalendar

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import java.util.UUID

/**
 * 일정 저장소(SQLite). PC 앱의 mycal/store.py와 같은 표·같은 규칙을 쓴다.
 * 예전 폰 앱(Python)이 쓰던 파일을 그대로 열어서, 덮어 깔아도 일정과 설정이 남는다.
 */
val CATS = listOf("마감", "일정", "약속", "취미", "기념일", "기타")  // 분류의 기본 이름
const val NAMES = "category-names"  // 바꾼 분류 이름을 담는 숨은 줄
const val REPEAT = "repeat-rules"   // 매년 반복하는 일정 목록
const val LOOK = "theme-info"       // PC에서 고른 테마

data class Event(
    val id: String, val date: String, val name: String, val time: String, val cat: Int,
    val created: Double, val updated: Double, val deleted: Int, val repeat: String = "",
)

fun now() = System.currentTimeMillis() / 1000.0

/** '19:30 저녁' / '오후 7시 반 저녁' → ('19:30', '저녁'). 시간이 없으면 ('', 원문). */
fun splitTime(raw: String): Pair<String, String> {
    val text = raw.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
    Regex("^(\\d{1,2}):(\\d{2})\\s+(.+)$").find(text)?.let { m ->
        val (h, mm, rest) = m.destructured
        if (h.toInt() < 24 && mm.toInt() < 60) return "%02d:%s".format(h.toInt(), mm) to rest
    }
    Regex("^(오전|오후)?\\s*(\\d{1,2})시(?:\\s*(반)|\\s*(\\d{1,2})분)?\\s+(.+)$").find(text)?.let { m ->
        val g = m.groupValues
        val minute = g[4].ifEmpty { "0" }.toInt()
        if (g[2].toInt() <= 24 && minute < 60 && !Regex("반|\\d+분").matches(g[5])) {
            var h = g[2].toInt() % 24
            if (g[1] == "오후" && h < 12) h += 12
            if (g[1] == "오전" && h == 12) h = 0
            return "%02d:%02d".format(h, if (g[3].isNotEmpty()) 30 else minute) to g[5]
        }
    }
    return "" to text
}

/** SQLite를 쓰는 최소한의 창구. 폰에서는 안드로이드 것을, 시험에서는 컴퓨터용을 끼운다. */
interface Db {
    fun query(sql: String, args: List<Any?> = emptyList()): List<List<Any?>>
    fun exec(sql: String, args: List<Any?> = emptyList())
    fun <T> tx(block: () -> T): T
}

class Store(val folder: File, private val days: Days, open: (File) -> Db) {
    private val db: Db
    var onChange: (() -> Unit)? = null
    private var names: MutableMap<String, Pair<Int, Int>>? = null

    init {
        folder.mkdirs()
        db = open(File(folder, "calendar.db"))
        db.query("PRAGMA journal_mode=WAL")
        db.exec("""CREATE TABLE IF NOT EXISTS events(
            id TEXT PRIMARY KEY, date TEXT NOT NULL, name TEXT NOT NULL, time TEXT NOT NULL DEFAULT '',
            cat INTEGER NOT NULL DEFAULT -1, created REAL NOT NULL, updated REAL NOT NULL,
            deleted INTEGER NOT NULL DEFAULT 0)""")
        db.exec("CREATE INDEX IF NOT EXISTS events_date ON events(date)")
        db.exec("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        val columns = db.query("PRAGMA table_info(events)").map { it[1] as String }
        if ("dirty" !in columns) db.exec("ALTER TABLE events ADD COLUMN dirty INTEGER NOT NULL DEFAULT 1")
    }

    // ── 설정 (값은 PC와 같게 JSON 글자로 저장) ──
    private fun raw(key: String): String? = db.query("SELECT value FROM settings WHERE key=?", listOf(key)).firstOrNull()?.get(0) as String?

    private fun setRaw(key: String, json: String) = db.exec("INSERT OR REPLACE INTO settings VALUES(?,?)", listOf(key, json))

    fun getString(key: String, default: String): String =
        raw(key)?.let { runCatching { JSONArray("[$it]").get(0) as? String }.getOrNull() } ?: default

    fun setString(key: String, value: String) = setRaw(key, JSONObject.quote(value))

    fun getCursor(): JSONArray? = raw("sync_cursor")?.let { runCatching { JSONArray(it) }.getOrNull() }
    fun setCursor(cursor: JSONArray?) = setRaw("sync_cursor", cursor?.toString() ?: "null")

    // ── 읽기 ──
    private val fields = "id,date,name,time,cat,created,updated,deleted"

    private fun read(sql: String, args: List<Any?>): List<Event> = db.query(sql, args).map {
        Event(it[0] as String, it[1] as String, it[2] as String, it[3] as String, (it[4] as Number).toInt(),
            (it[5] as Number).toDouble(), (it[6] as Number).toDouble(), (it[7] as Number).toInt())
    }

    fun row(id: String): Event? = read("SELECT $fields FROM events WHERE id=?", listOf(id)).firstOrNull()

    fun between(first: String, last: String): Map<String, List<Event>> {
        val out = mutableMapOf<String, MutableList<Event>>()
        for (e in read("SELECT $fields FROM events WHERE deleted=0 AND date BETWEEN ? AND ? ORDER BY date, time, created",
            listOf(first, last))) out.getOrPut(e.date) { mutableListOf() }.add(e)
        addRepeats(out, first, last)
        return out
    }

    /** {일정 고유번호: "year" 또는 "lunar"} */
    fun repeats(): Map<String, String> {
        val row = row(REPEAT) ?: return emptyMap()
        return runCatching {
            val o = JSONObject(row.name); o.keys().asSequence().associateWith { o.getString(it) }
        }.getOrDefault(emptyMap())
    }

    fun setRepeat(id: String, kind: String) {
        val rules = repeats().toMutableMap()
        if (rules[id].orEmpty() == kind) return
        if (kind.isNotEmpty()) rules[id] = kind else rules.remove(id)
        writeHidden(REPEAT, JSONObject(rules as Map<*, *>).toString())
    }

    /** PC와 나눠 쓰는 숨은 값 */
    fun shared(id: String): JSONObject? = row(id)?.let { runCatching { JSONObject(it.name) }.getOrNull() }

    private fun writeHidden(id: String, value: String) {
        val old = row(id); val t = now()
        write(Event(id, "0001-01-01", value, "", -1, old?.created ?: t, t, 1))
    }

    fun lunar(day: LocalDate): String? = days.lunar(day)?.takeIf { it.isNotEmpty() && !it.startsWith("윤") }

    private fun addRepeats(out: MutableMap<String, MutableList<Event>>, first: String, last: String) {
        val rules = repeats()
        if (rules.isEmpty()) return
        val marks = rules.keys.joinToString(",") { "?" }
        val events = read("SELECT $fields FROM events WHERE deleted=0 AND date < ? AND id IN ($marks)",
            listOf(last) + rules.keys)
        if (events.isEmpty()) return
        val solar = mutableMapOf<Pair<Int, Int>, MutableList<Event>>()
        val moon = mutableMapOf<String, MutableList<Event>>()
        for (e in events) {
            val start = LocalDate.parse(e.date)
            if (rules[e.id] == "lunar") lunar(start)?.let { moon.getOrPut(it) { mutableListOf() }.add(e) }
            else solar.getOrPut(start.monthValue to start.dayOfMonth) { mutableListOf() }.add(e)
        }
        var day = LocalDate.parse(first); val end = LocalDate.parse(last)
        while (!day.isAfter(end)) {
            val found = solar[day.monthValue to day.dayOfMonth].orEmpty().toMutableList()
            if (day.monthValue == 2 && day.dayOfMonth == 28 && day.plusDays(1).monthValue == 3)
                found += solar[2 to 29].orEmpty()  // 2월 29일 일정은 평년에 28일에 보인다
            lunar(day)?.let { m ->
                found += moon[m].orEmpty()
                val (mm, dd) = m.split(".")
                val after = lunar(day.plusDays(1))
                if (dd == "29" && after != null && after.endsWith(".1")) found += moon["$mm.30"].orEmpty()  // 30일이 없는 달
            }
            val iso = day.toString()
            val new = found.filter { it.date < iso }.map { it.copy(date = iso, repeat = rules.getValue(it.id)) }
            if (new.isNotEmpty())
                out[iso] = (out[iso].orEmpty() + new).sortedWith(compareBy({ it.time }, { it.created })).toMutableList()
            day = day.plusDays(1)
        }
    }

    fun suggest(word: String, limit: Int = 3): List<Pair<String, Int>> {
        val all = names ?: mutableMapOf<String, Pair<Int, Int>>().also { m ->
            for (r in db.query("SELECT name, cat FROM events WHERE deleted=0 ORDER BY updated, created")) {
                val n = r[0] as String; val k = (r[1] as Number).toInt()
                val (count, old) = m[n] ?: (0 to -1)
                m[n] = (count + 1) to (if (k >= 0) k else old)
            }
            names = m
        }
        val w = word.trim().lowercase()
        if (w.isEmpty()) return emptyList()
        return all.filter { (n, _) -> w in n.lowercase() && n.lowercase() != w }
            .entries.sortedWith(compareBy({ !it.key.lowercase().startsWith(w) }, { -it.value.first }, { it.key }))
            .take(limit).map { it.key to it.value.second }
    }

    fun cats(): List<String> {
        val parts = row(NAMES)?.name?.split("\n").orEmpty()
        return if (parts.size == CATS.size && parts.all { it.isNotEmpty() }) parts else CATS
    }

    // ── 쓰기 ──
    private fun put(e: Event, dirty: Int) = db.exec("INSERT OR REPLACE INTO events($fields,dirty) VALUES(?,?,?,?,?,?,?,?,?)",
        listOf(e.id, e.date, e.name, e.time, e.cat, e.created, e.updated, e.deleted, dirty))

    private fun write(e: Event) {
        put(e, 1)
        names = null
        onChange?.invoke()
    }

    fun add(date: String, name: String, time: String, cat: Int): String {
        val t = now()
        val e = Event(UUID.randomUUID().toString().replace("-", ""), date, name, time, cat, t, t, 0)
        write(e)
        return e.id
    }

    fun edit(id: String, name: String? = null, time: String? = null, cat: Int? = null, deleted: Int? = null) {
        val r = row(id) ?: return
        val new = r.copy(name = name ?: r.name, time = time ?: r.time, cat = cat ?: r.cat, deleted = deleted ?: r.deleted)
        if (new == r) return
        write(new.copy(updated = now()))
    }

    fun delete(id: String) {
        edit(id, deleted = 1)
        setRepeat(id, "")
    }

    // ── 동기화 ──
    fun dirtyRows(): List<Event> = read("SELECT $fields FROM events WHERE dirty=1", emptyList())

    /** 받은 일정을 반영한다. 화면에 보이는 게 달라졌으면 true. */
    fun applySync(remote: List<Event>, sent: List<Event>, cursor: JSONArray?): Boolean {
        var changed = false
        val pushed = sent.associate { it.id to it.updated }
        db.tx {
            for (r in sent)  // 올리는 사이에 또 고친 일정은 다음에 다시 올린다
                db.exec("UPDATE events SET dirty=0 WHERE id=? AND updated=?", listOf(r.id, r.updated))
            for (r in remote) {
                val mine = row(r.id)
                if (mine != null && mine.updated > r.updated && pushed[r.id] == mine.updated) continue
                if (mine != null && mine.updated > r.updated) {
                    db.exec("UPDATE events SET dirty=1 WHERE id=?", listOf(r.id)); continue
                }
                if (mine != null && mine.updated == r.updated) {
                    db.exec("UPDATE events SET dirty=0 WHERE id=?", listOf(r.id)); continue
                }
                put(r, 0)
                changed = true
            }
            setCursor(cursor)
        }
        if (changed) names = null
        return changed
    }

    /** 다른 데이터베이스에 연결할 때: 처음부터 전부 주고받는다. */
    fun resetSync() {
        db.exec("UPDATE events SET dirty=1")
        setCursor(null)
    }
}
