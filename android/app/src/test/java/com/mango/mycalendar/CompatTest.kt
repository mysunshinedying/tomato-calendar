package com.mango.mycalendar

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/** PC·예전 폰 앱(Python)이 만든 결과와 똑같이 나오는지 본다. 기준 자료는 /tmp/ref (Python으로 만든 것). */
class CompatTest {
    private val ref = File("/tmp/ref")

    private fun store(): Store {
        val folder = File("/tmp/kt-compat").apply { deleteRecursively(); mkdirs() }
        File(ref, "data/calendar.db").copyTo(File(folder, "calendar.db"))
        return testStore(folder)
    }

    @Test fun oldDataOpens() {
        assumeTrue(ref.exists())
        val s = store()
        assertEquals("tomato-proj", s.getString("sync_project", ""))
        assertEquals("pc", s.getString("look", ""))
        assertEquals("2026-12-22T10:00:00.123456Z", s.getCursor()!!.getString(0))
        assertEquals("mint", s.shared(LOOK)!!.getString("key"))
        val misc = JSONObject(File(ref, "misc.json").readText())
        assertEquals(misc.getJSONArray("cats").toString(), JSONArray(s.cats()).toString())
        for (k in listOf("suggest" to "저", "suggest2" to "정")) {
            val want = misc.getJSONArray(k.first)
            assertEquals(want.toString(), JSONArray(s.suggest(k.second).map { JSONArray().put(it.first).put(it.second) }).toString())
        }
    }

    @Test fun betweenMatchesPython() {
        assumeTrue(ref.exists())
        val s = store()
        val want = JSONObject(File(ref, "between.json").readText())
        for (range in want.keys()) {
            val (first, last) = range.split("|")
            val got = s.between(first, last)
            val w = want.getJSONObject(range)
            assertEquals("$range 날짜", w.keys().asSequence().toSortedSet(), got.keys.toSortedSet())
            for (day in w.keys()) {
                val exp = w.getJSONArray(day).toString()
                val act = JSONArray(got.getValue(day).map { JSONArray().put(it.id).put(it.name).put(it.time).put(it.cat).put(it.repeat) }).toString()
                assertEquals("$range $day", exp, act)
            }
        }
    }

    @Test fun splitTimeMatchesPython() {
        assumeTrue(ref.exists())
        val cases = JSONArray(File(ref, "split.json").readText())
        for (i in 0 until cases.length()) {
            val c = cases.getJSONArray(i)
            assertEquals(c.getString(0), c.getString(1) to c.getString(2), splitTime(c.getString(0)))
        }
    }

    @Test fun themeMatchesPython() {
        assumeTrue(ref.exists())
        val cases = JSONArray(File(ref, "theme.json").readText())
        for (i in 0 until cases.length()) {
            val c = cases.getJSONArray(i)
            val own = c.optJSONObject(2)
            val t = Theme.make(c.getString(0), c.getBoolean(1), own)
            val want = c.getJSONObject(3)
            for (k in want.keys()) {
                val exp = want.get(k).toString()
                val act = (t[k] as? List<*>)?.let { JSONArray(it).toString() } ?: t[k].toString()
                assertEquals("$c / $k", exp, act)
            }
        }
    }
}
