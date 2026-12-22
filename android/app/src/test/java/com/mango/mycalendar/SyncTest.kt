package com.mango.mycalendar

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/** 가짜 Firestore(/tmp/fakeinfo.json)로 PC(Python)와 주고받는다. PC 쪽은 /tmp/syncpeer.py가 맡는다. */
class SyncTest {
    @Test fun syncWithPc() {
        val info = File("/tmp/fakeinfo.json")
        assumeTrue(info.exists())
        val fake = JSONObject(info.readText())
        val folder = File("/tmp/kt-sync").apply { deleteRecursively(); mkdirs() }
        val s = testStore(folder)
        val c = Sync.Client(Sync.readKey(fake.getJSONObject("key").toString()), fake.getString("url"))
        fun go() { val (r, sent, cur) = Sync.exchange(c, s.dirtyRows(), s.getCursor()); s.applySync(r, sent, cur) }
        go()
        val dec = s.between("2026-12-01", "2026-12-31")
        assertEquals(listOf("PC 파티"), dec["2026-12-25"]!!.map { it.name })
        assertEquals(listOf("PC 기념일"), dec["2026-12-28"]!!.map { it.name })  // 2020년에 넣은 매년 일정
        assertEquals("pink", s.shared(LOOK)!!.getString("key"))
        val a = s.add("2026-12-26", "폰에서 쓴 것", "09:30", 1)
        s.setRepeat(a, "year")
        val b = s.add("2026-12-27", "지울 것", "", 0)
        s.delete(b)
        s.edit(dec["2026-12-25"]!!.first().id, name = "PC 파티 (폰에서 고침)")
        go()
        assertEquals(0, s.dirtyRows().size)
        go()  // 한 번 더 해도 바뀌는 게 없어야 한다
        assertEquals(0, s.dirtyRows().size)
        File("/tmp/stepB.done").writeText("ok")
    }

    @Test fun badKey() {
        val e = runCatching { Sync.readKey("""{"type":"user"}""") }.exceptionOrNull()
        assertEquals(true, e is SyncError)
    }
}
