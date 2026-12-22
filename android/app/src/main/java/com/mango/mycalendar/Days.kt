package com.mango.mycalendar

import android.content.Context
import android.util.JsonReader
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate

/** 앱에 든 days.json을 빠르게 읽는다. */
fun readDays(context: Context): HashMap<String, Array<String>> {
    val map = HashMap<String, Array<String>>(16000)
    context.assets.open("days.json").bufferedReader().use { input ->
        JsonReader(input).use { r ->
            r.beginObject()
            while (r.hasNext()) {
                val key = r.nextName()
                r.beginArray()
                val v = arrayOf(r.nextString(), r.nextString(), r.nextString())
                while (r.hasNext()) r.skipValue()
                r.endArray()
                map[key] = v
            }
            r.endObject()
        }
    }
    return map
}

/** 날짜별 [음력, 절기, 공휴일] (2010~2050). 공휴일은 저장소의 holidays.json으로 갱신된다. */
class Days(private val folder: File, private val map: HashMap<String, Array<String>>) {
    init {
        runCatching { apply(JSONObject(File(folder, FILE).readText())) }  // 전에 받아둔 공휴일
    }

    private fun key(day: LocalDate) = "%04d%02d%02d".format(day.year, day.monthValue, day.dayOfMonth)
    operator fun get(day: LocalDate): Array<String> = map[key(day)] ?: arrayOf("", "", "")
    fun lunar(day: LocalDate): String? = map[key(day)]?.get(0)

    // ── 공휴일 갱신 (PC 앱과 같은 파일) ──
    private fun valid(data: JSONObject): Boolean = runCatching {
        val years = data.getJSONArray("years")
        val first = years.getInt(0); val last = years.getInt(1)
        val days = data.getJSONObject("days")
        1900 < first && first <= last && last < 2200 && days.length() < 5000 &&
            days.keys().asSequence().all { Regex("\\d{8}").matches(it) && (days.get(it) as? String)?.let { v -> v.length <= 20 } == true }
    }.getOrDefault(false)

    private fun apply(data: JSONObject) {
        if (!valid(data)) return
        val years = data.getJSONArray("years")
        val first = years.getInt(0); val last = years.getInt(1)
        val days = data.getJSONObject("days")
        synchronized(map) {
            for ((k, v) in map) if (k.substring(0, 4).toInt() in first..last) v[2] = days.optString(k, "")
        }
    }

    /** 20시간에 한 번 새로 받아본다. 공휴일이 바뀌었으면 true. 느리니 바깥 스레드에서 부른다. */
    fun fetch(): Boolean {
        val file = File(folder, FILE)
        if (file.exists() && System.currentTimeMillis() - file.lastModified() < 20L * 3600 * 1000) return false
        val text = try {
            (URL(URL_).openConnection() as HttpURLConnection).run {
                connectTimeout = 20000; readTimeout = 20000
                setRequestProperty("User-Agent", "holiday-check")
                try { inputStream.bufferedReader().readText() } finally { disconnect() }
            }
        } catch (e: Exception) {
            return false  // 인터넷이 없으면 다음에 다시 본다
        }
        val data = runCatching { JSONObject(text) }.getOrNull() ?: return false
        if (!valid(data)) return false
        val old = runCatching { file.readText() }.getOrNull()
        file.writeText(text)
        if (old == text) return false
        apply(data)
        return true
    }

    companion object {
        const val URL_ = "https://raw.githubusercontent.com/mysunshinedying/tomato-calendar/main/holidays.json"
        const val FILE = "holidays.json"
    }
}
