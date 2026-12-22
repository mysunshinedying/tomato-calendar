package com.mango.mycalendar

import android.app.TimePickerDialog
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Icon
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawBehind
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathFillType
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.format.DateTimeFormatter

private const val WEEK = "일월화수목금토"
private const val FIRST = 2010 * 12
private const val LAST = 2051 * 12  // 넘겨볼 수 있는 달 (끝은 빼고)
private val HEAD = 50.dp

val Suit = FontFamily(
    Font(R.font.suit_regular, FontWeight.W400),
    Font(R.font.suit_medium, FontWeight.W500),
    Font(R.font.suit_bold, FontWeight.W700),
)

fun c(hex: String) = Color(android.graphics.Color.parseColor(hex))

@Composable
fun T(
    text: String, size: Int = 14, color: String, weight: Int = 500, modifier: Modifier = Modifier,
    align: TextAlign? = null, lines: Int = Int.MAX_VALUE, clip: Boolean = false,
) = Text(
    text, modifier, color = c(color), fontSize = size.sp, fontFamily = Suit, fontWeight = FontWeight(weight),
    textAlign = align, maxLines = lines, softWrap = !clip, overflow = if (clip) TextOverflow.Clip else TextOverflow.Ellipsis,
    lineHeight = (size * 1.3).sp,
)

/** 팔레트 아이콘 (Material "palette" 모양) */
private val PaletteIcon: ImageVector by lazy {
    ImageVector.Builder("palette", 24.dp, 24.dp, 24f, 24f).addPath(
        addPathNodes("M12,22C6.49,22 2,17.51 2,12S6.49,2 12,2s10,4.04 10,9c0,3.31 -2.69,6 -6,6h-1.77c-0.28,0 -0.5,0.22 -0.5,0.5c0,0.12 0.05,0.23 0.13,0.33c0.41,0.47 0.64,1.06 0.64,1.67C14.5,20.88 13.38,22 12,22zM12,4c-4.41,0 -8,3.59 -8,8s3.59,8 8,8c0.28,0 0.5,-0.22 0.5,-0.5c0,-0.16 -0.08,-0.28 -0.14,-0.35c-0.41,-0.46 -0.63,-1.05 -0.63,-1.65c0,-1.38 1.12,-2.5 2.5,-2.5H16c2.21,0 4,-1.79 4,-4C20,7.14 16.41,4 12,4zM6.5,10a1.5,1.5 0,1 0,0 3a1.5,1.5 0,1 0,0 -3zM9.5,6a1.5,1.5 0,1 0,0 3a1.5,1.5 0,1 0,0 -3zM14.5,6a1.5,1.5 0,1 0,0 3a1.5,1.5 0,1 0,0 -3zM17.5,10a1.5,1.5 0,1 0,0 3a1.5,1.5 0,1 0,0 -3z"),
        fill = SolidColor(Color.Black), pathFillType = PathFillType.NonZero,
    ).build()
}

fun Modifier.topLine(color: Color) = drawBehind { drawLine(color, Offset(0f, 0f), Offset(size.width, 0f), 1.dp.toPx()) }
fun Modifier.bottomLine(color: Color) = drawBehind { drawLine(color, Offset(0f, size.height), Offset(size.width, size.height), 1.dp.toPx()) }

@Composable
fun Root(app: AppState, pal: Palette) {
    Box(Modifier.fillMaxSize().background(c(pal.paper)).windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top + WindowInsetsSides.Horizontal))) {
        CalendarScreen(app, pal)
        app.day?.let { key(it) { DayScreen(app, pal, it) } }
    }
}

// ── 달력 ──
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun CalendarScreen(app: AppState, pal: Palette) {
    val today = remember(app.rev) { LocalDate.now() }
    val thisMonth = today.year * 12 + today.monthValue - 1
    val pager = rememberPagerState(initialPage = thisMonth - FIRST) { LAST - FIRST }
    val scope = rememberCoroutineScope()
    val index = FIRST + pager.currentPage
    var look by remember { mutableStateOf(false) }
    var link by remember { mutableStateOf(false) }

    fun go(target: Int) {
        if (target !in FIRST until LAST) return
        scope.launch {
            if (kotlin.math.abs(target - index) <= 2) pager.animateScrollToPage(target - FIRST) else pager.scrollToPage(target - FIRST)
        }
    }

    Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.navigationBars)) {
        Row(Modifier.height(HEAD).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(44.dp).clickable { go(index - 1) }, Alignment.Center) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, "이전 달", tint = c(pal.ink))
            }
            T("${index / 12}.${index % 12 + 1}", 17, pal.ink, 700)
            Box(Modifier.size(44.dp).clickable { go(index + 1) }, Alignment.Center) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, "다음 달", tint = c(pal.ink))
            }
            if (index != thisMonth)
                Box(Modifier.background(c(pal.soft)).clickable { go(thisMonth) }.padding(10.dp, 6.dp)) { T("오늘", 11, pal.ink) }
            Spacer(Modifier.weight(1f))
            Box(Modifier.size(44.dp).clickable { look = true }, Alignment.Center) {
                Icon(PaletteIcon, "화면 색", Modifier.size(19.dp), tint = c(pal.sub))
            }
            val (label, icon) = when {
                app.client == null -> "연동하기" to Icons.Filled.Share
                app.error != null -> "동기화 안 됨" to Icons.Filled.Warning
                else -> (app.last?.format(DateTimeFormatter.ofPattern("HH:mm"))?.let { "$it 동기화됨" } ?: "연결 중") to Icons.Filled.Refresh
            }
            Row(Modifier.combinedClickable(onLongClick = { link = true }) {
                if (app.client != null) scope.launch { app.runSync() } else link = true
            }.padding(10.dp, 12.dp, 12.dp, 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(icon, null, Modifier.size(14.dp), tint = c(pal.sub))
                Spacer(Modifier.width(5.dp))
                T(label, 11, pal.sub)
            }
        }
        Row(Modifier.padding(horizontal = 8.dp).height(24.dp).fillMaxWidth().topLine(c(pal.line)), verticalAlignment = Alignment.CenterVertically) {
            WEEK.forEachIndexed { i, d ->
                T(d.toString(), 11, if (i == 0) pal.red else if (i == 6) pal.blue else pal.ink, modifier = Modifier.weight(1f), align = TextAlign.Center)
            }
        }
        HorizontalPager(pager, Modifier.weight(1f).fillMaxWidth(), beyondViewportPageCount = 1) { page ->
            MonthPage(app, pal, FIRST + page, today)
        }
        val here = index == thisMonth
        val month = index % 12 + 1
        Row(Modifier.fillMaxWidth().height(46.dp).background(c(pal.accent)).clickable {
            app.day = if (here) today else LocalDate.of(index / 12, month, 1)
        }, horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Filled.Add, null, Modifier.size(18.dp), tint = c(pal.onAccent))
            Spacer(Modifier.width(8.dp))
            T(if (here) "${today.monthValue}월 ${today.dayOfMonth}일에 추가" else "${month}월 1일에 추가", 13, pal.onAccent, 700)
        }
    }
    if (look) LookDialog(app, pal) { look = false }
    if (link) LinkDialog(app, pal) { link = false }
}

@Composable
fun MonthPage(app: AppState, pal: Palette, index: Int, today: LocalDate) {
    val first = LocalDate.of(index / 12, index % 12 + 1, 1)
    val lead = first.dayOfWeek.value % 7
    val weeks = (lead + first.lengthOfMonth() + 6) / 7
    val start = first.minusDays(lead.toLong())
    val events = remember(index, app.rev) { app.store.between(start.toString(), start.plusDays(weeks * 7L - 1).toString()) }
    BoxWithConstraints(Modifier.fillMaxSize().padding(horizontal = 8.dp)) {
        val cap = maxOf(1, ((maxHeight.value / weeks - 41) / 19).toInt())
        Column(Modifier.fillMaxSize()) {
            for (w in 0 until weeks) Row(Modifier.weight(1f).fillMaxWidth()) {
                for (d in 0 until 7) {
                    val date = start.plusDays(w * 7L + d)
                    Cell(app, pal, date, date.monthValue == first.monthValue, date == today, events[date.toString()].orEmpty(), cap,
                        Modifier.weight(1f).fillMaxHeight())
                }
            }
        }
    }
}

@Composable
fun Cell(app: AppState, pal: Palette, date: LocalDate, inside: Boolean, today: Boolean, events: List<Event>, cap: Int, modifier: Modifier) {
    val (lunar, term, holiday) = app.days[date]
    val col = date.dayOfWeek.value % 7
    val line = c(pal.line)
    var m = modifier.alpha(if (inside) 1f else .55f)
        .background(c(if (today) pal.soft else if (inside) pal.paper else pal.pale))
    m = if (today) m.border(1.dp, c(pal.today)) else m.topLine(line)
    Column(m.clipToBounds().clickable { app.day = date }.padding(2.dp, 5.dp, 2.dp, 0.dp)) {
        T(date.dayOfMonth.toString(), 14, if (col == 0 || holiday.isNotEmpty()) pal.red else if (col == 6) pal.blue else pal.ink,
            modifier = Modifier.fillMaxWidth(), align = TextAlign.Center, lines = 1)
        T(holiday.ifEmpty { term.ifEmpty { lunar } }, 9, if (holiday.isNotEmpty()) pal.red else if (term.isNotEmpty()) pal.green else pal.sub,
            modifier = Modifier.fillMaxWidth(), align = TextAlign.Center, lines = 1, clip = true)
        Spacer(Modifier.height(4.dp))
        val shown = if (events.size <= cap) events else events.take(maxOf(0, cap - 1))
        for (e in shown) {
            var chip = Modifier.fillMaxWidth().height(17.dp)
            chip = if (e.cat >= 0) chip.background(c(pal.fill[e.cat])) else chip.border(1.dp, line)
            Box(chip.padding(horizontal = 1.dp).clipToBounds(), Alignment.Center) {
                T(e.name, 10, if (e.cat >= 0) Palette.CHIP_INK else pal.ink, if (e.cat == 0) 700 else 500, align = TextAlign.Center, lines = 1, clip = true)
            }
            Spacer(Modifier.height(2.dp))
        }
        if (events.size > shown.size)
            T("+${events.size - shown.size}", 9, pal.sub, modifier = Modifier.fillMaxWidth(), align = TextAlign.Center)
    }
}

// ── 그날 화면: 위는 목록과 입력칸, 아래(키보드 바로 위)는 분류 ──
@Composable
fun DayScreen(app: AppState, pal: Palette, day: LocalDate) {
    val store = app.store
    val context = LocalContext.current
    val focus = remember { FocusRequester() }
    val keyboard = LocalSoftwareKeyboardController.current
    var editing by remember { mutableStateOf<Event?>(null) }
    var name by remember { mutableStateOf(TextFieldValue("")) }
    var time by remember { mutableStateOf("") }
    var cat by remember { mutableIntStateOf(1) }
    var repeat by remember { mutableStateOf("") }
    var problem by remember { mutableStateOf("") }
    val hasLunar = remember(day) { store.lunar(day) != null }
    val iso = day.toString()
    val list = remember(app.rev, iso) { store.between(iso, iso)[iso].orEmpty() }
    val cats = remember(app.rev) { store.cats() }
    val hints = remember(name.text, app.rev) { store.suggest(splitTime(name.text).second) }

    fun close() { keyboard?.hide(); app.day = null }
    fun start(e: Event?) {
        editing = e
        name = TextFieldValue(e?.name.orEmpty(), TextRange(e?.name?.length ?: 0))
        time = e?.time.orEmpty(); cat = e?.cat ?: 1
        repeat = e?.let { store.repeats()[it.id] }.orEmpty().let { if (it == "lunar" && !hasLunar) "" else it }
        problem = ""
        runCatching { focus.requestFocus() }
    }
    fun save() {
        val (t, n) = splitTime(name.text)
        if (n.isEmpty()) { problem = "내용을 적어주세요."; return }
        val at = t.ifEmpty { time }
        val id = editing?.let { store.edit(it.id, name = n, time = at, cat = cat); it.id } ?: store.add(iso, n, at, cat)
        store.setRepeat(id, repeat)
        close()
    }

    BackHandler { close() }
    LaunchedEffect(day) { focus.requestFocus(); keyboard?.show() }

    Column(Modifier.fillMaxSize().background(c(pal.paper)).pointerInput(Unit) { detectTapGestures { } }  // 아래 달력이 눌리지 않게
        .windowInsetsPadding(WindowInsets.ime.union(WindowInsets.navigationBars))) {
        Row(Modifier.height(HEAD).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(48.dp).clickable { close() }, Alignment.Center) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, "뒤로", Modifier.size(26.dp), tint = c(pal.ink))
            }
            Spacer(Modifier.weight(1f))
            if (editing != null) Box(Modifier.fillMaxHeight().clickable { store.delete(editing!!.id); close() }.padding(horizontal = 14.dp), Alignment.Center) {
                T(if (repeat.isNotEmpty()) "삭제 (매년 모두)" else "삭제", 15, pal.red, 700)
            }
            Box(Modifier.fillMaxHeight().clickable { save() }.padding(horizontal = 14.dp), Alignment.Center) { T("저장", 15, pal.ink, 700) }
        }
        Column(Modifier.weight(1f).padding(horizontal = 20.dp).verticalScroll(rememberScrollState())) {
            val (lunar, term, holiday) = app.days[day]
            Row(Modifier.fillMaxWidth().bottomLine(c(pal.line)).padding(top = 8.dp, bottom = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                T("${day.year}년 ${day.monthValue}월 ${day.dayOfMonth}일 ${WEEK[day.dayOfWeek.value % 7]}요일", 16, pal.ink, 700, Modifier.weight(1f))
                T(listOf(if (lunar.isNotEmpty()) "음력 $lunar" else "", term, holiday).filter { it.isNotEmpty() }.joinToString("  "), 12,
                    if (holiday.isNotEmpty()) pal.red else pal.sub)
            }
            for (e in list) {
                Row(Modifier.fillMaxWidth().height(44.dp).background(if (editing?.id == e.id) c(pal.soft) else Color.Transparent)
                    .bottomLine(c(pal.line)).clickable { start(e) }.padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    var dot = Modifier.size(11.dp)
                    dot = if (e.cat >= 0) dot.background(c(pal.fill[e.cat])) else dot.border(1.dp, c(pal.sub))
                    Box(dot)
                    Spacer(Modifier.width(10.dp))
                    T(e.name, 15, pal.ink, modifier = Modifier.weight(1f), lines = 1)
                    T(e.time, 13, pal.sub)
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.weight(1f).padding(vertical = 14.dp)) {
                    if (name.text.isEmpty()) T("예: 19:30 저녁 약속", 16, pal.hint)
                    BasicTextField(name, { name = it; problem = "" }, Modifier.fillMaxWidth().focusRequester(focus),
                        textStyle = TextStyle(color = c(pal.ink), fontSize = 16.sp, fontFamily = Suit, fontWeight = FontWeight.W500),
                        cursorBrush = SolidColor(c(pal.ink)), singleLine = true,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done), keyboardActions = KeyboardActions { save() })
                }
                Spacer(Modifier.width(6.dp))
                Box(Modifier.size(62.dp, 34.dp).border(1.dp, c(pal.accent)).combinedClick(
                    onLongClick = { time = "" },
                    onClick = {
                        val (h, mm) = (time.ifEmpty { "19:00" }).split(":").map { it.toInt() }
                        TimePickerDialog(context, { _, hh, mi -> time = "%02d:%02d".format(hh, mi) }, h, mm, true).show()
                    }), Alignment.Center) {
                    T(time.ifEmpty { "시간" }, 13, if (time.isEmpty()) pal.sub else pal.ink)
                }
            }
            Row(Modifier.padding(top = 4.dp, bottom = 6.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                for ((kind, label) in listOf("" to "한 번만", "year" to "매년", "lunar" to "음력 매년")) {
                    val on = kind == repeat
                    val usable = kind != "lunar" || hasLunar
                    Box(Modifier.weight(1f).height(34.dp).alpha(if (usable) 1f else .4f).background(c(if (on) pal.soft else pal.paper))
                        .border(if (on) 2.dp else 1.dp, c(if (on) pal.ink else pal.accent)).clickable(enabled = usable) { repeat = kind },
                        Alignment.Center) { T(label, 13, pal.ink) }
                }
            }
            if (problem.isNotEmpty()) T(problem, 12, pal.red)
            if (editing != null) Row(Modifier.height(44.dp).clickable { start(null) }, verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Add, null, Modifier.size(16.dp), tint = c(pal.sub))
                Spacer(Modifier.width(6.dp))
                T("새로 쓰기", 13, pal.sub)
            }
        }
        if (hints.isNotEmpty()) Row(Modifier.padding(16.dp, 8.dp, 16.dp, 0.dp).horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            val t = splitTime(name.text).first
            for ((word, k) in hints) Box(Modifier.background(c(pal.soft)).clickable {
                name = TextFieldValue(word, TextRange(word.length))
                if (t.isNotEmpty()) time = t
                if (k >= 0) cat = k
            }.padding(12.dp, 7.dp)) { T(word, 13, pal.ink) }
        }
        Row(Modifier.padding(12.dp, 8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            cats.forEachIndexed { i, label ->
                val on = i == cat
                Box(Modifier.weight(1f).height(38.dp).background(c(if (on) pal.fill[i] else pal.paper))
                    .border(2.dp, c(if (on) pal.ink else pal.fill[i])).clickable { cat = i }, Alignment.Center) {
                    T(label, 13, if (on) Palette.CHIP_INK else pal.ink, 700, lines = 1)
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
fun Modifier.combinedClick(onLongClick: () -> Unit, onClick: () -> Unit) = combinedClickable(onLongClick = onLongClick, onClick = onClick)

// ── 창 ──
@Composable
fun Panel(pal: Palette, title: String, close: () -> Unit, buttons: @Composable RowScope.() -> Unit = {}, body: @Composable ColumnScope.() -> Unit) {
    Dialog(onDismissRequest = close) {
        Column(Modifier.fillMaxWidth().background(c(pal.paper)).padding(24.dp, 22.dp, 16.dp, 8.dp)) {
            T(title, 19, pal.ink, 700)
            Spacer(Modifier.height(14.dp))
            Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()).padding(end = 8.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp), content = body)
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.End) {
                buttons()
                Box(Modifier.clickable { close() }.padding(14.dp, 12.dp)) { T("닫기", 14, pal.ink, 700) }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LookDialog(app: AppState, pal: Palette, close: () -> Unit) {
    @Composable
    fun Chips(options: List<Pair<String, String>>, setting: String, base: String) {
        val now = app.store.getString(setting, base)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            for ((value, label) in options) {
                val on = value == now
                Box(Modifier.background(c(if (on) pal.soft else pal.paper)).border(if (on) 2.dp else 1.dp, c(if (on) pal.ink else pal.line))
                    .clickable { app.setLook(setting, value); close() }.padding(12.dp, 8.dp)) { T(label, 13, pal.ink, if (on) 700 else 500) }
            }
        }
    }
    Panel(pal, "화면 색", close) {
        T("테마", 14, pal.ink, 700)
        Chips(listOf("pc" to "PC와 같게") + Theme.KEYS.map { it to Theme.name(it) }, "look", "pc")
        T(if (app.store.shared(LOOK) != null) "PC에서 고른 테마를 연동으로 받아옵니다."
          else "PC가 연동되면 PC에서 고른 테마를 따라갑니다. 지금은 라벤더입니다.", 12, pal.sub)
        Spacer(Modifier.height(6.dp))
        T("밝기", 14, pal.ink, 700)
        Chips(listOf("system" to "폰 설정 따라", "light" to "밝게", "dark" to "어둡게", "pc" to "PC와 같게"), "bright", "system")
        Spacer(Modifier.height(6.dp))
        T("위젯 밝기", 14, pal.ink, 700)
        Chips(listOf("app" to "앱과 같게", "light" to "밝게", "dark" to "어둡게"), "widget_bright", "app")
        Spacer(Modifier.height(6.dp))
        T("위젯 바탕", 14, pal.ink, 700)
        var alpha by remember { mutableFloatStateOf(app.store.getString("widget_alpha", "100").toFloatOrNull() ?: 100f) }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Slider(alpha, { alpha = it }, Modifier.weight(1f), valueRange = 0f..100f, steps = 9,
                onValueChangeFinished = { app.setLook("widget_alpha", alpha.toInt().toString()) },
                colors = SliderDefaults.colors(thumbColor = c(pal.ink), activeTrackColor = c(pal.accent), inactiveTrackColor = c(pal.line),
                    activeTickColor = c(pal.ink).copy(alpha = .3f), inactiveTickColor = c(pal.ink).copy(alpha = .3f)))
            Spacer(Modifier.width(10.dp))
            T("불투명 ${alpha.toInt()}%", 13, pal.ink, modifier = Modifier.width(78.dp))
        }
        T("위젯 색은 위의 테마를 따라갑니다. 바탕을 투명하게 했으면 위젯 밝기를 바탕화면에 맞춰 골라주세요. 밝은 바탕화면이면 밝게.", 12, pal.sub)
    }
}

@Composable
fun LinkDialog(app: AppState, pal: Palette, close: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var message by remember { mutableStateOf<String?>(null) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        try {
            val text = context.contentResolver.openInputStream(uri)!!.use { it.readBytes().toString(Charsets.UTF_8) }
            app.useKey(text)
            message = "연결하는 중입니다..."
            scope.launch {
                app.runSync()
                message = if (app.error == null) "연동됐습니다." else app.error
            }
        } catch (e: SyncError) {
            message = e.message
        } catch (e: Exception) {
            app.log(e); message = "파일을 읽지 못했습니다."
        }
    }
    val on = app.client != null
    Panel(pal, "연동과 정보", close, buttons = {
        Box(Modifier.clickable { pick.launch(arrayOf("application/json", "application/octet-stream", "text/plain", "*/*")) }
            .padding(14.dp, 12.dp)) { T("키 파일 고르기", 14, pal.ink, 700) }
        if (on) Box(Modifier.clickable { app.cut(); message = null }.padding(14.dp, 12.dp)) { T("연동 끊기", 14, pal.ink, 700) }
    }) {
        T(message ?: app.error ?: if (on) "연동되어 있습니다." else "아직 연동하지 않았습니다.", 15, pal.ink, 700)
        T("PC에서 쓴 것과 같은 Firebase 키 파일(.json)을 골라주세요. 고른 뒤에는 폰에 받아둔 파일을 지워도 됩니다.", 14, pal.sub)
        Box(Modifier.fillMaxWidth().height(1.dp).background(c(pal.line)))
        T(About.TITLE, 15, pal.ink, 700)
        T(About.STORY, 13, pal.sub)
        T(About.BUGS, 13, pal.sub)
        SelectionContainer { T(About.CONTACT, 14, pal.ink, 700) }
    }
}

object About {
    val VERSION: String = BuildConfig.VERSION_NAME
    val TITLE = "토마토 캘린더 $VERSION"
    const val STORY = "만든 사람 @mysunshinedying\n아이콘 Phosphor Icons (MIT)\n개발은 Python으로 Claude를 통하여 바이브코딩으로 만들었습니다.\n유지보수는 정기적으로 이루어질 예정입니다."
    const val BUGS = "버그를 발견하면 아래 주소로 메일을 보내주세요. 쓰는 버전과 언제, 무엇을 하다가 생겼는지, 화면 캡처를 함께 보내주시면 큰 도움이 됩니다."
    const val CONTACT = "bizecommission@gmail.com"
}
