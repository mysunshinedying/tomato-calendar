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
import java.time.LocalDate
import java.time.LocalDateTime

/** 화면이 보는 상태. 저장소와 동기화는 Core가 맡고, 화면(Compose)은 rev가 바뀌면 다시 그린다. */
class AppState(context: Context, private val scope: CoroutineScope) {
    private val core = Core.init(context)
    val days get() = core.days
    val store get() = core.store

    var rev by mutableIntStateOf(0)        // 일정이 바뀔 때마다 올린다
    var lookRev by mutableIntStateOf(0)    // 화면 색 설정이 바뀔 때마다 올린다
    var client: Sync.Client? by mutableStateOf(core.client)
    var error: String? by mutableStateOf(core.error)
    var last: LocalDateTime? by mutableStateOf(core.last)
    var day: LocalDate? by mutableStateOf(null)  // 열려 있는 날짜 화면
    var awake = true
    private var soonJob: Job? = null
    private var widgetJob: Job? = null

    init {
        store.onChange = {
            rev++
            soonJob?.cancel()
            soonJob = scope.launch { delay(800); runSync() }
            widgets()
        }
    }

    /** 위젯은 잠깐 모아서 한 번에 새로 그린다 */
    fun widgets() {
        widgetJob?.cancel()
        widgetJob = scope.launch { delay(400); withContext(Dispatchers.IO) { Core.refreshWidgets() } }
    }

    fun palette(systemDark: Boolean): Palette = core.palette(systemDark)

    fun setLook(setting: String, value: String) {
        store.setString(setting, value)
        lookRev++
        widgets()
    }

    // ── 연동 ──
    fun useKey(text: String) {
        val key = Sync.readKey(text)
        if (key.getString("project_id") != store.getString("sync_project", "")) {
            store.resetSync()
            store.setString("sync_project", key.getString("project_id"))
        }
        core.keyFile.writeText(text)
        core.loadKey()
        pull()
        last = null
    }

    fun cut() {
        core.keyFile.delete()
        core.loadKey()
        core.error = null; core.last = null
        pull()
    }

    private fun pull() { client = core.client; error = core.error; last = core.last }

    fun log(e: Throwable) = core.log(e)

    suspend fun runSync() {
        if (core.client == null) return pull()
        val changed = withContext(Dispatchers.IO) { core.syncOnce() }
        pull()
        if (changed) { rev++; lookRev++; widgets() }  // PC에서 테마를 바꿨을 수도 있다
    }

    /** 앱이 보이는 동안 20초마다: 공휴일 확인, 동기화, 날짜 넘어감 */
    suspend fun keep() {
        var today = LocalDate.now()
        while (true) {
            if (awake) {
                if (withContext(Dispatchers.IO) { days.fetch() }) { rev++; widgets() }
                runSync()
                if (LocalDate.now() != today) { today = LocalDate.now(); rev++; widgets() }
            }
            delay(20_000)
        }
    }
}
