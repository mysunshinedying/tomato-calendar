package com.mango.mycalendar

import android.content.Intent
import android.os.Bundle
import java.time.LocalDate
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private lateinit var app: AppState

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        app = AppState(applicationContext, lifecycleScope)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                app.awake = true
                app.rev++  // 다시 보일 때 오늘 표시 등을 새로 그린다
                app.keep()
            }
        }
        SyncWorker.schedule(applicationContext)
        handle(intent)
        setContent {
            val systemDark = isSystemInDarkTheme()
            val pal = remember(app.lookRev, systemDark) { app.palette(systemDark) }
            val view = LocalView.current
            SideEffect {
                WindowCompat.getInsetsController(window, view).run {
                    isAppearanceLightStatusBars = !pal.dark
                    isAppearanceLightNavigationBars = !pal.dark
                }
            }
            Root(app, pal)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handle(intent)
    }

    /** 위젯에서 들어왔을 때: "+"는 오늘 일정 쓰기, 날짜는 그날 화면 */
    private fun handle(intent: Intent?) {
        when {
            intent?.action == ACTION_ADD -> app.day = LocalDate.now()
            intent?.data?.scheme == "tomato" -> runCatching { LocalDate.parse(intent.data!!.lastPathSegment) }.getOrNull()?.let { app.day = it }
        }
    }

    override fun onPause() {
        app.awake = false
        super.onPause()
    }
}
