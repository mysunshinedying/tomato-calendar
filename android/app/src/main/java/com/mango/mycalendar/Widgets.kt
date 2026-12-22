package com.mango.mycalendar

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.LocalSize
import androidx.glance.GlanceModifier
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.cornerRadius
import androidx.glance.appwidget.lazy.LazyColumn
import androidx.glance.appwidget.lazy.items
import androidx.glance.appwidget.provideContent
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxHeight
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.layout.size
import androidx.glance.layout.width
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextAlign
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.util.concurrent.TimeUnit

/*
 * 홈 화면 위젯. 그림은 폰 앱 화면과 같은 색(화면 색 설정)을 쓴다.
 * 위젯은 앱이 꺼져 있어도 SyncWorker가 30분마다 동기화하고 새로 그린다. 자정에도 한 번 새로 그린다.
 */

const val ACTION_ADD = "com.mango.mycalendar.ADD"
private const val WEEK = "일월화수목금토"

private fun col(hex: String, alpha: Float = 1f) = Color(android.graphics.Color.parseColor(hex)).copy(alpha = alpha)
private fun cp(hex: String, alpha: Float = 1f) = ColorProvider(col(hex, alpha))

private fun openApp(context: Context) = actionStartActivity(Intent(context, MainActivity::class.java))
private fun openAdd(context: Context) = actionStartActivity(Intent(context, MainActivity::class.java).setAction(ACTION_ADD))
private fun openDay(context: Context, day: LocalDate) =
    actionStartActivity(Intent(Intent.ACTION_VIEW, Uri.parse("tomato://day/$day"), context, MainActivity::class.java))

/** 위젯 바탕 불투명도 (화면 색 설정의 막대). 0~100 */
fun widgetAlpha(store: Store) = (store.getString("widget_alpha", "100").toIntOrNull() ?: 100).coerceIn(0, 100) / 100f

@Composable
private fun Label(text: String, size: TextUnit, color: String, bold: Boolean = false, modifier: GlanceModifier = GlanceModifier,
                  align: TextAlign = TextAlign.Start) =
    Text(text, modifier, style = TextStyle(cp(color), size, if (bold) FontWeight.Bold else FontWeight.Medium, textAlign = align), maxLines = 1)

@Composable
private fun Plus(context: Context, pal: Palette, size: Dp) =
    Box(GlanceModifier.size(size).background(cp(pal.accent)).cornerRadius(4.dp).clickable(openAdd(context)), Alignment.Center) {
        Label("+", 18.sp, pal.onAccent, true)
    }

@Composable
private fun Frame(pal: Palette, alpha: Float, content: @Composable () -> Unit) =
    Box(GlanceModifier.fillMaxSize().background(cp(pal.paper, alpha)).cornerRadius(18.dp).padding(12.dp)) { content() }

// ── ① 일정 ──
private class Upcoming(val today: LocalDate, val note: String, val holiday: Boolean, val rows: List<Pair<String, Event?>>)

private fun upcoming(core: Core): Upcoming {
    val today = LocalDate.now()
    val (lunar, term, holiday) = core.days[today]
    val found = core.store.between(today.toString(), today.plusDays(13).toString())
    val rows = mutableListOf<Pair<String, Event?>>()  // 날짜 줄은 (글, null), 일정은 (글, 일정)
    for (n in 0..13) {
        val d = today.plusDays(n.toLong())
        val list = found[d.toString()].orEmpty()
        if (list.isEmpty()) continue
        rows += (if (n == 0) "오늘" else if (n == 1) "내일" else "${d.monthValue}.${d.dayOfMonth} (${WEEK[d.dayOfWeek.value % 7]})") to null
        for (e in list) rows += (if (e.time.isNotEmpty()) "${e.time}  ${e.name}" else e.name) to e
    }
    val note = listOf("음력 $lunar".takeIf { lunar.isNotEmpty() }, holiday.ifEmpty { term }.ifEmpty { null }).filterNotNull().joinToString(" · ")
    return Upcoming(today, note, holiday.isNotEmpty(), rows)
}

@Composable
private fun EventsPart(context: Context, pal: Palette, u: Upcoming, modifier: GlanceModifier) {
    Column(modifier) {
        Row(GlanceModifier.fillMaxWidth().clickable(openApp(context))) {
            Column(GlanceModifier.defaultWeight()) {
                Row(verticalAlignment = Alignment.Bottom) {
                    Label(u.today.dayOfMonth.toString(), 30.sp, if (u.holiday || u.today.dayOfWeek.value == 7) pal.red else pal.ink, true)
                    Spacer(GlanceModifier.width(5.dp))
                    Label("${WEEK[u.today.dayOfWeek.value % 7]}요일", 12.sp, pal.sub, true, GlanceModifier.padding(bottom = 4.dp))
                }
                Label(u.note, 10.sp, if (u.holiday) pal.red else pal.sub)
            }
            Plus(context, pal, 30.dp)
        }
        Spacer(GlanceModifier.height(4.dp))
        if (u.rows.isEmpty()) Label("2주 안에 일정이 없습니다", 11.sp, pal.sub, modifier = GlanceModifier.padding(top = 6.dp))
        LazyColumn(GlanceModifier.fillMaxSize()) {
            items(u.rows) { (text, e) ->
                if (e == null) Label(text, 10.sp, pal.sub, true, GlanceModifier.padding(top = 5.dp, bottom = 2.dp).clickable(openApp(context)))
                else Column(GlanceModifier.padding(bottom = 3.dp)) {
                    Box(GlanceModifier.fillMaxWidth().background(cp(if (e.cat >= 0) pal.fill[e.cat] else pal.line))
                        .padding(horizontal = 7.dp, vertical = 3.dp).clickable(openDay(context, LocalDate.parse(e.date)))) {
                        Label(text, 12.sp, if (e.cat >= 0) Palette.CHIP_INK else pal.ink, e.cat == 0)
                    }
                }
            }
        }
    }
}

class EventsWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Single

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val core = Core.init(context)
        val pal = core.widgetPalette()
        val alpha = widgetAlpha(core.store)
        val u = upcoming(core)
        provideContent { Frame(pal, alpha) { EventsPart(context, pal, u, GlanceModifier.fillMaxSize()) } }
    }
}

// ── 달력 (②는 작게, ③은 크게) ──
@Composable
private fun MonthGrid(context: Context, core: Core, pal: Palette, big: Boolean, dots: Boolean, found: Map<String, List<Event>>, first: LocalDate, today: LocalDate) {
    val lead = first.dayOfWeek.value % 7
    val weeks = (lead + first.lengthOfMonth() + 6) / 7
    Row(GlanceModifier.fillMaxWidth().padding(bottom = if (big) 4.dp else 1.dp)) {
        for (i in 0..6) Label(WEEK[i].toString(), if (big) 11.sp else 10.sp, if (i == 0) pal.red else if (i == 6) pal.blue else pal.sub, true,
            GlanceModifier.defaultWeight(), TextAlign.Center)
    }
    Column(GlanceModifier.fillMaxSize()) {
        for (w in 0 until weeks) Row(GlanceModifier.fillMaxWidth().defaultWeight(), verticalAlignment = Alignment.CenterVertically) {
            for (d in 0..6) {
                val n = w * 7 + d - lead + 1
                val cell = GlanceModifier.defaultWeight().fillMaxHeight()  // fillMaxSize를 쓰면 한 칸이 줄 전체를 차지한다
                if (n < 1 || n > first.lengthOfMonth()) { Box(cell) {}; continue }
                val day = first.withDayOfMonth(n)
                val holiday = core.days[day][2].isNotEmpty()
                val isToday = day == today
                val ink = if (isToday) pal.onAccent else if (d == 0 || holiday) pal.red else if (d == 6) pal.blue else pal.ink
                val circle = if (big) 26.dp else if (dots) 19.dp else 21.dp
                Column(cell.clickable(if (big) openDay(context, day) else openApp(context)), horizontalAlignment = Alignment.CenterHorizontally,
                    verticalAlignment = Alignment.CenterVertically) {
                    Box(GlanceModifier.size(circle).let { if (isToday) it.background(cp(pal.accent)).cornerRadius(circle / 2) else it }, Alignment.Center) {
                        Label(n.toString(), if (big) 14.sp else if (dots) 11.sp else 12.sp, ink, isToday, align = TextAlign.Center)
                    }
                    if (dots) {
                        val ev = found[day.toString()].orEmpty().take(3)
                        Row(GlanceModifier.height(if (big) 7.dp else 4.dp).padding(top = if (big) 2.dp else 0.dp)) {
                            for ((i, e) in ev.withIndex()) {
                                if (i > 0) Spacer(GlanceModifier.width(2.dp))
                                val dot = if (big) 5.dp else 3.dp
                                Box(GlanceModifier.size(dot).background(cp(if (e.cat >= 0) pal.dots[e.cat] else pal.sub)).cornerRadius(dot)) {}
                            }
                        }
                    }
                }
            }
        }
    }
}

open class MonthBase(private val big: Boolean) : GlanceAppWidget() {
    override val sizeMode = SizeMode.Single

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val core = Core.init(context)
        val pal = core.widgetPalette()
        val alpha = widgetAlpha(core.store)
        val today = LocalDate.now()
        val first = today.withDayOfMonth(1)
        val found = if (big) core.store.between(first.toString(), first.plusMonths(1).minusDays(1).toString()) else emptyMap()
        provideContent {
            Frame(pal, alpha) {
                Column(GlanceModifier.fillMaxSize()) {
                    Row(GlanceModifier.fillMaxWidth().clickable(openApp(context)).padding(bottom = if (big) 6.dp else 3.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Label(if (big) "${first.year}.${first.monthValue}" else "${first.monthValue}월", if (big) 20.sp else 15.sp, pal.ink, true,
                            GlanceModifier.defaultWeight())
                        if (big) Plus(context, pal, 32.dp)
                    }
                    MonthGrid(context, core, pal, big, big, found, first, today)
                }
            }
        }
    }
}

/** ④ ①+② 합친 4×2: 왼쪽 점 있는 작은 달력, 오른쪽 일정 */
class WideWidget : GlanceAppWidget() {
    // 왼쪽 달력·오른쪽 일정의 폭을 실제 위젯 크기로 정해준다. 둘 다 비율(weight)로 두면 앱을 다녀온 뒤 다시 그릴 때
    // 오른쪽 일정 쪽이 폭을 다 가져가서 달력이 사라지는 일이 있었다.
    override val sizeMode = SizeMode.Exact

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val core = Core.init(context)
        val pal = core.widgetPalette()
        val alpha = widgetAlpha(core.store)
        val u = upcoming(core)
        val first = u.today.withDayOfMonth(1)
        val found = core.store.between(first.toString(), first.plusMonths(1).minusDays(1).toString())
        provideContent {
            val half = ((LocalSize.current.width - 24.dp - 19.dp) / 2).coerceAtLeast(60.dp)
            Frame(pal, alpha) {
                Row(GlanceModifier.fillMaxSize()) {
                    Column(GlanceModifier.width(half).fillMaxHeight()) {
                        MonthGrid(context, core, pal, false, true, found, first, u.today)
                    }
                    Spacer(GlanceModifier.width(8.dp))
                    Box(GlanceModifier.width(1.dp).fillMaxHeight().background(cp(pal.line))) {}
                    Spacer(GlanceModifier.width(10.dp))
                    EventsPart(context, pal, u, GlanceModifier.width(half).fillMaxHeight())
                }
            }
        }
    }
}

class MonthSmallWidget : MonthBase(false)
class MonthWidget : MonthBase(true)

abstract class Receiver : GlanceAppWidgetReceiver() {
    override fun onEnabled(context: Context) {
        super.onEnabled(context)
        SyncWorker.schedule(context)
    }
}
class EventsReceiver : Receiver() { override val glanceAppWidget = EventsWidget() }
class MonthSmallReceiver : Receiver() { override val glanceAppWidget = MonthSmallWidget() }
class MonthReceiver : Receiver() { override val glanceAppWidget = MonthWidget() }
class WideReceiver : Receiver() { override val glanceAppWidget = WideWidget() }

/** 앱을 안 열어도: 동기화하고 위젯을 새로 그린다. 30분마다, 그리고 자정 직후에. */
class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val core = Core.init(applicationContext)
        runCatching { core.days.fetch() }
        core.syncOnce()
        Core.refreshWidgets()
        scheduleMidnight(applicationContext)
        return Result.success()
    }

    companion object {
        fun schedule(context: Context) {
            val wm = WorkManager.getInstance(context)
            wm.enqueueUniquePeriodicWork("sync", ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<SyncWorker>(30, TimeUnit.MINUTES).build())
            scheduleMidnight(context)
        }

        fun scheduleMidnight(context: Context) {
            val now = LocalDateTime.now()
            val wait = Duration.between(now, now.toLocalDate().plusDays(1).atStartOfDay().plusSeconds(30))
            WorkManager.getInstance(context).enqueueUniqueWork("midnight", ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<SyncWorker>().setInitialDelay(wait.toMillis(), TimeUnit.MILLISECONDS).build())
        }
    }
}
