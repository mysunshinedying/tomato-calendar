package com.mango.mycalendar

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.PrintWriter
import java.io.StringWriter
import java.time.LocalDate
import java.time.LocalDateTime

/** 화면이 보는 상태와 동기화. 화면(Compose)은 rev가 바뀌면 다시 그린다. */
class AppState(context: Context, private val scope: CoroutineScope) {
    // 예전 Python 앱(Flet)이 쓰던 곳과 같다: 앱 전용 files/data
    val folder = File(context.filesDir, "data").apply { mkdirs() }
    val days = Days(folder, readDays(context))
    val store = Store(folder, days) { AndroidDb(it) }
    private val keyFile = File(folder, "firebase-key.json")

    var rev by mutableIntStateOf(0)        // 일정이 바뀔 때마다 올린다
    var lookRev by mutableIntStateOf(0)    // 화면 색 설정이 바뀔 때마다 올린다
    var client: Sync.Client? by mutableStateOf(null)
    var error: String? by mutableStateOf(null)
    var last: LocalDateTime? by mutableStateOf(null)
    var day: LocalDate? by mutableStateOf(null)  // 열려 있는 날짜 화면
    var awake = true
    private var syncing = false
    private var again = false
    private var soonJob: Job? = null

    init {
        if (keyFile.exists()) {
            try {
                client = Sync.Client(Sync.readKey(keyFile.readText()))
            } catch (e: SyncError) {
                error = e.message
            }
        }
        store.onChange = {
            rev++
            soonJob?.cancel()
            soonJob = scope.launch { delay(800); runSync() }
        }
    }

    // ── 화면 색 ──
    fun palette(systemDark: Boolean): Palette {
        val look = store.getString("look", "pc")
        val bright = store.getString("bright", "system")
        val pc = store.shared(LOOK)
        val key = if (look == "pc") pc?.optString("key", "lavender") ?: "lavender" else look
        val dark = when (bright) {
            "pc" -> pc?.optBoolean("dark") ?: false
            "system" -> systemDark
            else -> bright == "dark"
        }
        val own = if (look == "pc") pc?.optJSONObject("own")?.optJSONObject(if (dark) "dark" else "light") else null
        return Palette.from(Theme.make(key, dark, own))
    }

    fun setLook(setting: String, value: String) {
        store.setString(setting, value)
        lookRev++
    }

    // ── 연동 ──
    fun useKey(text: String) {
        val key = Sync.readKey(text)
        if (key.getString("project_id") != store.getString("sync_project", "")) {
            store.resetSync()
            store.setString("sync_project", key.getString("project_id"))
        }
        keyFile.writeText(text)
        client = Sync.Client(key); error = null; last = null
    }

    fun cut() {
        client = null; error = null; last = null
        keyFile.delete()
    }

    fun log(e: Throwable) {
        runCatching {
            val w = StringWriter(); e.printStackTrace(PrintWriter(w))
            File(folder, "error.log").appendText("${LocalDateTime.now()}\n$w\n")
        }
    }

    suspend fun runSync() {
        val c = client ?: return
        if (syncing) { again = true; return }
        syncing = true
        var changed = false
        try {
            val result = withContext(Dispatchers.IO) { Sync.exchange(c, store.dirtyRows(), store.getCursor()) }
            if (c === client) {
                changed = withContext(Dispatchers.IO) { store.applySync(result.first, result.second, result.third) }
                error = null; last = LocalDateTime.now()
            }
        } catch (e: SyncError) {
            error = e.message
        } catch (e: Exception) {
            log(e)
            error = "알 수 없는 문제로 동기화하지 못했습니다."
        }
        syncing = false
        if (changed) { rev++; lookRev++ }  // PC에서 테마를 바꿨을 수도 있다
        if (again) { again = false; runSync() }
    }

    /** 앱이 보이는 동안 20초마다: 공휴일 확인, 동기화, 날짜 넘어감 */
    suspend fun keep() {
        var today = LocalDate.now()
        while (true) {
            if (awake) {
                if (withContext(Dispatchers.IO) { days.fetch() }) rev++
                runSync()
                if (LocalDate.now() != today) { today = LocalDate.now(); rev++ }
            }
            delay(20_000)
        }
    }
}
