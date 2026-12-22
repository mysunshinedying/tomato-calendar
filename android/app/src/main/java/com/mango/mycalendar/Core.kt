package com.mango.mycalendar

import android.content.Context
import android.content.res.Configuration
import androidx.glance.appwidget.updateAll
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File
import java.io.PrintWriter
import java.io.StringWriter
import java.time.LocalDateTime

/** 앱 화면과 위젯·백그라운드 동기화가 같이 쓰는 저장소. 프로세스마다 하나. */
object Core {
    private var ready = false
    lateinit var folder: File; private set
    lateinit var days: Days; private set
    lateinit var store: Store; private set
    private lateinit var app: Context
    private val lock = Mutex()
    var client: Sync.Client? = null
    var error: String? = null
    var last: LocalDateTime? = null

    @Synchronized
    fun init(context: Context): Core {
        if (ready) return this
        app = context.applicationContext
        // 예전 Python 앱(Flet)이 쓰던 곳과 같다: 앱 전용 files/data
        folder = File(app.filesDir, "data").apply { mkdirs() }
        days = Days(folder, readDays(app))
        store = Store(folder, days) { AndroidDb(it) }
        loadKey()
        ready = true
        return this
    }

    val keyFile get() = File(folder, "firebase-key.json")

    fun loadKey() {
        client = null
        if (!keyFile.exists()) return
        try {
            client = Sync.Client(Sync.readKey(keyFile.readText()))
            error = null
        } catch (e: SyncError) {
            error = e.message
        }
    }

    fun log(e: Throwable) {
        runCatching {
            val w = StringWriter(); e.printStackTrace(PrintWriter(w))
            File(folder, "error.log").appendText("${LocalDateTime.now()}\n$w\n")
        }
    }

    /** 한 번 주고받는다. 앱과 위젯 작업이 동시에 하지 않게 줄을 세운다. 화면이 달라졌으면 true. */
    suspend fun syncOnce(): Boolean = lock.withLock {
        val c = client ?: return false
        try {
            val (remote, sent, cursor) = Sync.exchange(c, store.dirtyRows(), store.getCursor())
            if (c !== client) return false
            val changed = store.applySync(remote, sent, cursor)
            error = null; last = LocalDateTime.now()
            changed
        } catch (e: SyncError) {
            error = e.message; false
        } catch (e: Exception) {
            log(e); error = "알 수 없는 문제로 동기화하지 못했습니다."; false
        }
    }

    /** 앱 화면·위젯이 같이 쓰는 색. systemDark가 없으면 폰 설정을 직접 본다. */
    /** 위젯 색: 테마는 앱과 같고, 밝기는 위젯만 따로 고를 수 있다 (바탕화면에 맞추게) */
    fun widgetPalette(): Palette = when (val b = store.getString("widget_bright", "app")) {
        "light", "dark" -> palette(bright = b)
        else -> palette()
    }

    fun palette(systemDark: Boolean? = null, bright: String = store.getString("bright", "system")): Palette {
        val look = store.getString("look", "pc")
        val pc = store.shared(LOOK)
        val key = if (look == "pc") pc?.optString("key", "lavender") ?: "lavender" else look
        val sys = systemDark ?: ((app.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES)
        val dark = when (bright) {
            "pc" -> pc?.optBoolean("dark") ?: false
            "system" -> sys
            else -> bright == "dark"
        }
        val own = if (look == "pc") pc?.optJSONObject("own")?.optJSONObject(if (dark) "dark" else "light") else null
        return Palette.from(Theme.make(key, dark, own))
    }

    /** 위젯을 모두 새로 그린다. */
    suspend fun refreshWidgets() {
        runCatching {
            EventsWidget().updateAll(app)
            MonthSmallWidget().updateAll(app)
            MonthWidget().updateAll(app)
            WideWidget().updateAll(app)
        }.onFailure { log(it) }
    }
}
