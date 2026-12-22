"""폰 달력: 보기, 입력, 수정, 삭제, 동기화."""
import asyncio
import calendar
import datetime as dt
import json
import os
import traceback
from pathlib import Path

import flet as ft

import about
from core import holidays, sync, theme
from core.store import LOOK, Store, split_time

HERE = Path(__file__).parent
DAYS = json.loads((HERE / "core" / "days.json").read_text(encoding="utf-8"))
FILL = ["#fec0cb", "#c0dafd", "#fbe6bc", "#c9edda", "#e6d7f0", "#e8e5eb"]  # 일정 칸 색(분류별). 테마를 따라 다시 정한다
CHIP_INK = "#35313a"
ACCENT = ON_ACCENT = SOFT = LINE = PALE = PAPER = INK = SUB = RED = BLUE = GREEN = TODAY = HINT = ""
LOOKS = [("pc", "PC와 같게")] + [(k, theme.make(k)["name"]) for k in theme.KEYS]
BRIGHT = [("system", "폰 설정 따라"), ("light", "밝게"), ("dark", "어둡게"), ("pc", "PC와 같게")]


def paint(t):
    """PC 테마(theme.make의 결과)에서 폰 화면 색을 정한다."""
    global ACCENT, ON_ACCENT, SOFT, LINE, PALE, PAPER, INK, SUB, RED, BLUE, GREEN, TODAY, HINT
    dark = t["dark"]
    # 분류 색: PC는 점 색으로 쓰고, 폰은 칸을 칠하므로 연하게. 글자는 늘 진한 색(CHIP_INK)
    FILL[:] = [c if dark else theme.mix(c, "#ffffff", .62 if n else .7) for n, c in enumerate(t["cats"])]
    ACCENT, ON_ACCENT, SOFT, LINE = t["strong"], t["on_strong"], t["soft"], t["line"]
    PAPER, INK = t["cell"], t["cell_ink"]
    PALE = theme.mix(PAPER, SOFT, .45)
    SUB = theme.mix(INK, PAPER, .38)
    RED, BLUE, GREEN = ("#ff9fa2", "#9cc8ff", "#9be3c4") if dark else ("#9e0000", "#4a6e92", "#55705e")
    TODAY = theme.mix(ACCENT, INK, .25)
    HINT = theme.mix(INK, PAPER, .6)


paint(theme.make("lavender"))
WEEK = "일월화수목금토"
EVERY = 20
FIRST, LAST = 2010 * 12, 2051 * 12  # 넘겨볼 수 있는 달 (끝은 빼고)
HEAD, WEEKBAR, FOOT, SIDE = 50, 24, 46, 8


def data_folder():
    return Path(os.environ.get("FLET_APP_STORAGE_DATA") or HERE / "storage")


def text(value="", size=14, weight=500, color=None, **more):
    return ft.Text(value, size=size, weight=getattr(ft.FontWeight, f"W_{weight}"), color=color or INK, **more)


class Cell:
    """날짜 한 칸. 한 번 만들어두고 달을 넘길 때 내용만 바꾼다."""

    def __init__(self, app):
        self.date = None
        self.number = text(size=14, text_align=ft.TextAlign.CENTER)
        self.note = text(size=9, text_align=ft.TextAlign.CENTER, max_lines=1, no_wrap=True)
        self.lines = ft.Column(spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.box = ft.Container(
            ft.Column([self.number, self.note, ft.Container(height=4), self.lines], spacing=0, tight=True,
                      horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            expand=True, padding=ft.Padding(2, 5, 2, 0), clip_behavior=ft.ClipBehavior.HARD_EDGE)

        async def tap(_):
            app.open_day(self.date)

        self.box.on_click = tap

    def fill(self, month, date, events, cap):
        self.date = date
        lunar, term, holiday = DAYS.get(date.strftime("%Y%m%d"), ["", "", ""])
        col = (date.weekday() + 1) % 7
        self.number.value = str(date.day)
        self.number.color = RED if col == 0 or holiday else BLUE if col == 6 else INK
        self.note.value = holiday or term or lunar
        self.note.color = RED if holiday else GREEN if term else SUB
        inside, today = date.month == month, date == dt.date.today()
        self.box.bgcolor = SOFT if today else PAPER if inside else PALE
        self.box.opacity = 1 if inside else 0.55
        edge = ft.BorderSide(1, LINE)
        self.box.border = ft.Border.all(1, TODAY) if today else ft.Border(top=edge)
        shown = events if len(events) <= cap else events[:max(0, cap - 1)]
        rows = [ft.Container(
            text(e["name"], 10, 700 if e["cat"] == 0 else 500, color=CHIP_INK if e["cat"] >= 0 else INK, max_lines=1, no_wrap=True,
                 overflow=ft.TextOverflow.CLIP, text_align=ft.TextAlign.CENTER),
            bgcolor=FILL[e["cat"]] if e["cat"] >= 0 else None,
            border=ft.Border.all(1, LINE) if e["cat"] < 0 else None,
            height=17, alignment=ft.Alignment.CENTER, padding=ft.Padding(1, 0, 1, 0), clip_behavior=ft.ClipBehavior.HARD_EDGE) for e in shown]
        if len(events) > len(shown):
            rows.append(text(f"+{len(events) - len(shown)}", 9, color=SUB, text_align=ft.TextAlign.CENTER))
        self.lines.controls = rows


class Month:
    """한 달치 화면. 옆으로 넘기는 쪽 하나에 들어간다."""

    def __init__(self, app, index):
        self.app, self.month = app, index % 12 + 1
        first = dt.date(index // 12, self.month, 1)
        lead = (first.weekday() + 1) % 7
        self.weeks = (lead + calendar.monthrange(first.year, self.month)[1] + 6) // 7
        start = first - dt.timedelta(days=lead)
        self.dates = [start + dt.timedelta(days=i) for i in range(self.weeks * 7)]
        self.cells = [Cell(app) for _ in self.dates]
        self.view = ft.Column([ft.Row([c.box for c in self.cells[i * 7:i * 7 + 7]], spacing=0, expand=True,
                                      vertical_alignment=ft.CrossAxisAlignment.STRETCH) for i in range(self.weeks)],
                              spacing=0, expand=True)
        self.fill()

    def fill(self):
        events = self.app.store.between(self.dates[0].isoformat(), self.dates[-1].isoformat())
        height = (self.app.page.height or 800) - HEAD - WEEKBAR - FOOT - 50
        cap = max(1, int((height / self.weeks - 41) // 19))
        for cell, date in zip(self.cells, self.dates):
            cell.fill(self.month, date, events.get(date.isoformat(), []), cap)


class App:
    def __init__(self, page):
        self.page = page
        self.store = Store(data_folder())
        self.store.days = DAYS
        holidays.load(data_folder(), DAYS)
        today = dt.date.today()
        self.index, self.goal = today.year * 12 + today.month - 1, None  # 보고 있는 달, 넘어가는 중인 달
        self.months = {}
        self.opened = 0
        self.client, self.syncing, self.again, self.awake = None, False, False, True
        self.key_path = data_folder() / "firebase-key.json"
        self.error, self.last = None, None
        self.day, self.editing, self.cat, self.time, self.repeat = today, None, 1, "", ""
        self.shown_look, self.look_wait = None, False
        self.dark = False
        self.pick_look(draw=False)
        self.build()
        self.store.on_change = lambda: self.page.run_task(self.soon)

    # ── 화면 ──
    def build(self):
        p = self.page
        p.title, p.padding, p.spacing, p.bgcolor = "토마토 캘린더", 0, 0, PAPER
        p.fonts = {"SUIT": "fonts/SUIT-Medium.ttf"}
        look = ft.Theme(font_family="SUIT", color_scheme_seed=ACCENT,
                        page_transitions=ft.PageTransitionsTheme(android=ft.PageTransitionTheme.CUPERTINO))
        p.theme = p.dark_theme = look
        p.theme_mode = ft.ThemeMode.DARK if self.dark else ft.ThemeMode.LIGHT
        self.title = text(size=17, weight=700)
        self.sync_text = text(size=11, color=SUB)
        self.sync_icon = ft.Icon(ft.Icons.SYNC, size=14, color=SUB)

        def nav(icon, step):
            async def go(_):
                await self.move((self.goal or self.index) + step)
            return ft.IconButton(icon, on_click=go, icon_color=INK, icon_size=21)

        async def today(_):
            now = dt.date.today()
            await self.move(now.year * 12 + now.month - 1)

        async def tap_sync(_):
            if self.client:
                await self.run_sync()
            else:
                self.open_link()

        self.back = ft.Container(text("오늘", 11), bgcolor=SOFT, padding=ft.Padding(10, 6, 10, 6), on_click=today)
        header = self.head = ft.Container(ft.Row([
            nav(ft.Icons.CHEVRON_LEFT, -1), self.title, nav(ft.Icons.CHEVRON_RIGHT, 1), self.back,
            ft.Container(expand=True),
            ft.IconButton(ft.Icons.PALETTE_OUTLINED, on_click=self.open_look, icon_color=SUB, icon_size=19, tooltip="화면 색"),
            ft.Container(ft.Row([self.sync_icon, self.sync_text], spacing=5, tight=True), on_click=tap_sync,
                         on_long_press=self.long_link, padding=ft.Padding(10, 12, 12, 12)),
        ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER), height=HEAD)
        week = ft.Container(ft.Row([
            ft.Container(text(n, 11, color=RED if i == 0 else BLUE if i == 6 else INK, text_align=ft.TextAlign.CENTER), expand=True)
            for i, n in enumerate(WEEK)], spacing=0), border=ft.Border(top=ft.BorderSide(1, LINE)),
            height=WEEKBAR, alignment=ft.Alignment.CENTER, margin=ft.Margin(SIDE, 0, SIDE, 0))
        # 달마다 빈 쪽을 하나씩 두고, 보고 있는 달과 그 옆만 채운다
        self.slots = [ft.Container(padding=ft.Padding(SIDE, 0, SIDE, 0)) for _ in range(FIRST, LAST)]

        async def turned(e):
            await self.arrive(FIRST + int(e.data))

        self.pages = ft.PageView(self.slots, selected_index=self.index - FIRST, on_change=turned, expand=True)

        async def add(_):
            now = dt.date.today()
            self.open_day(now if self.index == now.year * 12 + now.month - 1 else dt.date(self.index // 12, self.index % 12 + 1, 1))

        self.add_text = text(size=13, weight=700, color=ON_ACCENT)
        bottom = ft.Container(ft.Row([ft.Icon(ft.Icons.ADD, color=ON_ACCENT, size=18), self.add_text],
                                     alignment=ft.MainAxisAlignment.CENTER), bgcolor=ACCENT, height=FOOT, on_click=add)
        p.add(ft.SafeArea(ft.Column([header, week, self.pages, bottom], spacing=0, expand=True), expand=True))

        async def resized(_):
            self.refresh()

        async def life(e):
            self.awake = e.state in (ft.AppLifecycleState.RESUME, ft.AppLifecycleState.SHOW)
            if self.awake:
                self.refresh()
                await self.run_sync()

        async def popped(e):
            if e.route == self.page.views[-1].route:
                self.close_day()

        async def bright(_):
            self.pick_look()

        p.on_platform_brightness_change = bright
        p.on_view_pop = popped
        p.on_resize, p.on_app_lifecycle_state_change = resized, life
        self.refresh()

    async def move(self, index):
        """화살표·오늘 단추로 넘기기. 가까우면 밀어서, 멀면 바로 간다."""
        if not FIRST <= index < LAST or index == self.index and self.goal is None:
            return
        self.goal = index
        self.load(index, 0)
        self.pages.update()
        if abs(index - self.index) <= 2:
            await self.pages.go_to_page(index - FIRST, ft.Duration(milliseconds=320), ft.AnimationCurve.EASE_OUT_CUBIC)
        else:
            await self.pages.jump_to_page(index - FIRST)
        if self.goal == index:
            self.goal = None

    async def arrive(self, index):
        """다른 달로 넘어왔다. 넘어가는 움직임이 끝난 뒤에 옆 달을 준비한다."""
        self.index = index
        if index not in self.months:
            self.load(index, 0)
            self.pages.update()
        self.show_head()
        self.head.update()
        self.add_text.update()
        await asyncio.sleep(0.4)
        if index == self.index:
            self.load(index)
            self.pages.update()

    def load(self, index, around=2):
        for i in range(max(FIRST, index - around), min(LAST, index + around + 1)):
            if i not in self.months:
                self.months[i] = Month(self, i)
                self.slots[i - FIRST].content = self.months[i].view
        if around:
            for i in [i for i in self.months if abs(i - index) > 3]:
                del self.months[i]
                self.slots[i - FIRST].content = None

    def refresh(self):
        for month in self.months.values():
            month.fill()
        self.load(self.index)
        self.show_head()
        self.show_sync()
        self.page.update()

    def show_head(self):
        now = dt.date.today()
        here = self.index == now.year * 12 + now.month - 1
        month = self.index % 12 + 1
        self.title.value = f"{self.index // 12}.{month}"
        self.back.visible = not here
        self.add_text.value = f"{now.month}월 {now.day}일에 추가" if here else f"{month}월 1일에 추가"

    def show_sync(self):
        if not self.client:
            self.sync_text.value, self.sync_icon.icon = "연동하기", ft.Icons.LINK
        elif self.error:
            self.sync_text.value, self.sync_icon.icon = "동기화 안 됨", ft.Icons.SYNC_PROBLEM
        else:
            self.sync_text.value = f"{self.last:%H:%M} 동기화됨" if self.last else "연결 중"
            self.sync_icon.icon = ft.Icons.SYNC

    # ── 입력 ──
    def open_day(self, day):
        """그날 화면으로 넘어간다. 위는 목록과 입력칸, 아래(키보드 바로 위)는 분류."""
        if len(self.page.views) > 1:  # 두 번 눌려도 한 번만 연다
            return
        self.day = day
        self.listing = ft.Column(spacing=0, tight=True)
        self.hints = ft.Row(spacing=6, scroll=ft.ScrollMode.HIDDEN)
        self.hint_box = ft.Container(self.hints, padding=ft.Padding(16, 8, 16, 0), visible=False)
        self.problem = text("", 12, color=RED, visible=False)

        async def typed(_):
            self.fill_hints()

        async def save(_):
            await self.save()

        async def clear_time(_):
            self.set_time("")

        async def back(_):
            self.close_day()

        async def remove(_):
            self.store.delete(self.editing)
            self.close_day()

        async def fresh(_):
            self.start(None)
            self.page.update()
            await self.name.focus()

        self.name = ft.TextField(hint_text="예: 19:30 저녁 약속", hint_style=ft.TextStyle(color=HINT), autofocus=True,
                                 on_change=typed, on_submit=save, expand=True, text_size=16, border=ft.InputBorder.NONE,
                                 content_padding=ft.Padding(0, 14, 8, 14), text_style=ft.TextStyle(color=INK))
        self.clock_text = text("시간", 13, color=SUB)
        clock = ft.Container(self.clock_text, on_click=self.pick_time, on_long_press=clear_time, width=62, height=34,
                             alignment=ft.Alignment.CENTER, border=ft.Border.all(1, ACCENT))
        self.picks = []
        for i, name in enumerate(self.store.cats()):
            async def pick(_, i=i):
                self.set_cat(i)
            self.picks.append(ft.Container(text(name, 13, 700, text_align=ft.TextAlign.CENTER), on_click=pick, expand=True, height=38,
                                           alignment=ft.Alignment.CENTER))

        self.repeat_boxes = []
        for kind, name in (("", "한 번만"), ("year", "매년"), ("lunar", "음력 매년")):
            async def pick_again(_, kind=kind):
                self.set_repeat(kind)
            self.repeat_boxes.append((kind, ft.Container(text(name, 13, text_align=ft.TextAlign.CENTER), on_click=pick_again, expand=True,
                                                  height=34, alignment=ft.Alignment.CENTER)))
        self.lunar_note = text("음력 날짜가 없는 날이라 음력 매년은 쓸 수 없습니다.", 12, color=SUB, visible=False)

        def word(label, action, color=INK):
            return ft.Container(text(label, 15, 700, color=color), on_click=action, height=HEAD, alignment=ft.Alignment.CENTER,
                                padding=ft.Padding(14, 0, 14, 0))

        self.trash = word("삭제", remove, RED)
        self.new = ft.Container(ft.Row([ft.Icon(ft.Icons.ADD, size=16, color=SUB), text("새로 쓰기", 13, color=SUB)], spacing=6),
                                on_click=fresh, height=44, visible=False)
        lunar, term, holiday = DAYS.get(day.strftime("%Y%m%d"), ["", "", ""])
        note = "  ".join(x for x in (f"음력 {lunar}" if lunar else "", term, holiday) if x)
        head = ft.Container(ft.Row([
            ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=back, icon_color=INK, icon_size=26),
            ft.Container(expand=True), self.trash, word("저장", save)], spacing=0), height=HEAD)
        date = ft.Container(ft.Row([
            text(f"{day.year}년 {day.month}월 {day.day}일 {WEEK[(day.weekday() + 1) % 7]}요일", 16, 700, expand=True),
            text(note, 12, color=RED if holiday else SUB)]),
            padding=ft.Padding(0, 8, 0, 10), border=ft.Border(bottom=ft.BorderSide(1, LINE)))
        body = ft.Column([date, self.listing,
                          ft.Row([self.name, clock], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                          ft.Container(ft.Row([b for _, b in self.repeat_boxes], spacing=4), padding=ft.Padding(0, 4, 0, 6)),
                          self.lunar_note, self.problem, self.new], spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        self.start(None)
        self.opened += 1
        self.page.views.append(ft.View(route=f"/day/{self.opened}", padding=0, spacing=0, bgcolor=PAPER, controls=[ft.SafeArea(ft.Column([
            head, ft.Container(body, expand=True, padding=ft.Padding(20, 0, 20, 0)), self.hint_box,
            ft.Container(ft.Row(self.picks, spacing=4), padding=ft.Padding(12, 8, 12, 8)),
        ], spacing=0, expand=True), expand=True)]))
        self.page.update()

    def close_day(self):
        if len(self.page.views) > 1:
            self.page.views.pop()
        if self.look_wait:
            return self.pick_look()
        self.refresh()

    # ── 화면 색 ──
    def pick_look(self, draw=True):
        """고른 색과 밝기로 화면을 칠한다. 바뀐 게 없으면 그대로 둔다."""
        look, bright = self.store.get("look", "pc"), self.store.get("bright", "system")
        pc = self.store.shared(LOOK) or {}
        key = pc.get("key", "lavender") if look == "pc" else look
        if bright == "pc":
            dark = bool(pc.get("dark"))
        elif bright == "system":
            dark = self.page.platform_brightness == ft.Brightness.DARK
        else:
            dark = bright == "dark"
        own = (pc.get("own") or {}).get("dark" if dark else "light") if look == "pc" else None
        now = json.dumps([key, dark, own], sort_keys=True)
        if now == self.shown_look:
            return
        if draw and len(self.page.views) > 1:  # 일정 쓰는 중에는 나온 뒤에 바꾼다
            self.look_wait = True
            return
        self.shown_look, self.look_wait, self.dark = now, False, dark
        paint(theme.make(key, dark, own))
        if draw:
            self.page.controls.clear()
            self.months = {}
            self.build()

    def open_look(self, _):
        def chips(options, setting, base):
            now = self.store.get(setting, base)

            def chip(value, label):
                async def tap(_):
                    self.store.set(setting, value)
                    self.page.pop_dialog()
                    self.pick_look()
                on = value == now
                return ft.Container(text(label, 13, 700 if on else 500), on_click=tap, padding=ft.Padding(12, 8, 12, 8),
                                    bgcolor=SOFT if on else PAPER, border=ft.Border.all(2 if on else 1, INK if on else LINE))
            return ft.Row([chip(v, n) for v, n in options], wrap=True, spacing=6, run_spacing=6)

        async def close(_):
            self.page.pop_dialog()

        pc = self.store.shared(LOOK)
        note = "PC에서 고른 테마를 연동으로 받아옵니다." if pc else "PC가 연동되면 PC에서 고른 테마를 따라갑니다. 지금은 라벤더입니다."
        self.page.show_dialog(ft.AlertDialog(
            title=text("화면 색", 19, 700),
            content=ft.Column([text("테마", 14, 700), chips(LOOKS, "look", "pc"), text(note, 12, color=SUB),
                               ft.Container(height=6), text("밝기", 14, 700), chips(BRIGHT, "bright", "system")],
                              tight=True, spacing=8, width=360),
            bgcolor=PAPER, shape=ft.RoundedRectangleBorder(radius=0),
            actions=[ft.TextButton("닫기", on_click=close)]))

    def start(self, event):
        """새로 쓰기(None) 또는 이미 있는 일정 고치기."""
        self.editing = event["id"] if event else None
        self.name.value = event["name"] if event else ""
        self.set_time(event["time"] if event else "", False)
        self.set_cat(event["cat"] if event else 1, False)
        self.set_repeat(self.store.repeats().get(event["id"], "") if event else "", False)
        self.trash.visible = self.new.visible = bool(event)
        self.problem.visible = False
        self.show_hints([])
        day = self.day.isoformat()
        rows = []
        for e in self.store.between(day, day).get(day, []):
            async def edit(_, e=e):
                self.start(e)
                self.page.update()
                await self.name.focus()
            rows.append(ft.Container(ft.Row([
                ft.Container(width=11, height=11, bgcolor=FILL[e["cat"]] if e["cat"] >= 0 else None,
                             border=ft.Border.all(1, SUB) if e["cat"] < 0 else None),
                text(e["name"], 15, expand=True), text(e["time"], 13, color=SUB)], spacing=10),
                on_click=edit, height=44, padding=ft.Padding(4, 0, 4, 0), border=ft.Border(bottom=ft.BorderSide(1, LINE)),
                bgcolor=SOFT if event and e["id"] == event["id"] else None))
        self.listing.controls = rows

    def set_cat(self, i, draw=True):
        self.cat = i
        for k, box in enumerate(self.picks):
            box.bgcolor = FILL[k] if k == i else PAPER
            box.content.color = CHIP_INK if k == i else INK
            box.border = ft.Border.all(2, INK if k == i else FILL[k])
        if draw:
            self.page.update()

    def set_repeat(self, kind, draw=True):
        lunar = bool(self.store._lunar(self.day))
        if kind == "lunar" and not lunar:
            kind = ""
        self.repeat = kind
        self.lunar_note.visible = False
        for k, box in self.repeat_boxes:
            box.bgcolor = SOFT if k == kind else PAPER
            box.border = ft.Border.all(2 if k == kind else 1, INK if k == kind else ACCENT)
            box.opacity = .4 if k == "lunar" and not lunar else 1
        self.trash.content.value = "삭제 (매년 모두)" if self.editing and kind else "삭제"
        if draw:
            self.page.update()

    def set_time(self, value, draw=True):
        self.time = value
        self.clock_text.value, self.clock_text.color = value or "시간", INK if value else SUB
        if draw:
            self.page.update()

    async def pick_time(self, _):
        view = self.page.views[-1]

        async def shut(_):
            view.can_pop = True
            self.page.update()

        async def chosen(e):
            if e.control.value:
                self.set_time(f"{e.control.value.hour:02d}:{e.control.value.minute:02d}")
            await shut(None)

        view.can_pop = False  # 이 창이 떠 있는 동안 뒤로가기는 창만 닫는다
        view.update()
        h, m = map(int, (self.time or "19:00").split(":"))
        self.page.show_dialog(ft.TimePicker(value=dt.time(h, m), on_change=chosen, on_dismiss=shut, confirm_text="확인", cancel_text="취소",
                                            help_text="시간 고르기 (길게 누르면 지워집니다)"))

    def fill_hints(self):
        time, name = split_time(self.name.value or "")
        chips = []
        for word, cat in self.store.suggest(name):
            async def take(_, word=word, cat=cat, time=time):
                self.name.value = word
                if time:
                    self.set_time(time, False)
                if cat >= 0:
                    self.set_cat(cat, False)
                self.show_hints([])
                self.page.update()
                await self.name.focus()
            chips.append(ft.Container(text(word, 13), bgcolor=SOFT, padding=ft.Padding(12, 7, 12, 7), on_click=take))
        self.show_hints(chips)
        self.page.update()

    def show_hints(self, chips):
        self.hints.controls = chips
        self.hint_box.visible = bool(chips)

    async def save(self):
        time, name = split_time(self.name.value or "")
        if not name:
            self.problem.value, self.problem.visible = "내용을 적어주세요.", True
            return self.page.update()
        time = time or self.time
        if self.editing:
            self.store.edit(self.editing, name=name, time=time, cat=self.cat)
        else:
            self.editing = self.store.add(self.day.isoformat(), name, time, self.cat)
        self.store.set_repeat(self.editing, self.repeat)
        self.close_day()

    def close(self):
        self.page.pop_dialog()
        self.refresh()

    # ── 연동 ──
    async def long_link(self, _):
        self.open_link()

    def open_link(self):
        state = text("", 15, 700)
        info = text("", 14, color=SUB)

        def show(message=None):
            on = self.client is not None
            state.value = message or self.error or ("연동되어 있습니다." if on else "아직 연동하지 않았습니다.")
            info.value = "PC에서 쓴 것과 같은 Firebase 키 파일(.json)을 골라주세요. 고른 뒤에는 폰에 받아둔 파일을 지워도 됩니다."

        async def choose(_):
            files = await ft.FilePicker().pick_files(dialog_title="Firebase 키 파일", with_data=True)
            if not files:
                return
            try:
                temp = data_folder() / "picked.json"
                raw = files[0].bytes or Path(files[0].path).read_bytes()
                temp.write_bytes(raw)
                try:
                    self.use_key(temp)
                finally:
                    temp.unlink(missing_ok=True)
                show("연결하는 중입니다...")
                self.page.update()
                await self.run_sync()
                show("연동됐습니다." if not self.error else None)
            except sync.SyncError as e:
                show(str(e))
            except Exception:
                self.log()
                show("파일을 읽지 못했습니다.")
            self.page.update()

        async def cut(_):
            self.client, self.error, self.last = None, None, None
            self.key_path.unlink(missing_ok=True)
            show()
            self.refresh()

        async def close(_):
            self.close()

        show()
        self.page.show_dialog(ft.AlertDialog(
            title=text("연동과 정보", 19, 700),
            content=ft.Column([state, info, ft.Container(height=1, bgcolor=LINE), text(about.TITLE, 15, 700), text(about.STORY, 13, color=SUB),
                               text(about.BUGS, 13, color=SUB), text(about.CONTACT, 14, 700, selectable=True)],
                              tight=True, spacing=10, scroll=ft.ScrollMode.AUTO),
            bgcolor=PAPER, shape=ft.RoundedRectangleBorder(radius=0),
            actions=[ft.TextButton("키 파일 고르기", on_click=choose), ft.TextButton("연동 끊기", on_click=cut, visible=bool(self.client)),
                     ft.TextButton("닫기", on_click=close)]))

    def use_key(self, path):
        key = sync.read_key(path)
        if key["project_id"] != self.store.get("sync_project"):
            self.store.reset_sync()
            self.store.set("sync_project", key["project_id"])
        self.key_path.write_bytes(Path(path).read_bytes())
        self.client, self.error, self.last = sync.Client(key), None, None

    def log(self):
        with open(data_folder() / "error.log", "a", encoding="utf-8") as f:
            traceback.print_exc(file=f)

    async def soon(self):
        await asyncio.sleep(0.8)
        await self.run_sync()

    async def run_sync(self):
        if not self.client:
            return
        if self.syncing:
            self.again = True
            return
        self.syncing = True
        client, changed = self.client, False
        try:
            result = await asyncio.to_thread(sync.exchange, client, self.store.dirty_rows(), self.store.get("sync_cursor"))
            if client is self.client:
                changed = self.store.apply_sync(*result)
                self.error, self.last = None, dt.datetime.now()
        except sync.SyncError as e:
            self.error = str(e)
        except Exception:
            self.log()
            self.error = "알 수 없는 문제로 동기화하지 못했습니다."
        self.syncing = False
        if changed:
            self.pick_look()  # PC에서 테마를 바꿨을 수 있다
            self.refresh()
        else:
            self.show_sync()
            self.page.update()
        if self.again:
            self.again = False
            await self.run_sync()

    async def keep(self):
        if self.key_path.exists():
            try:
                self.client = sync.Client(sync.read_key(self.key_path))
            except sync.SyncError as e:
                self.error = str(e)
        day = dt.date.today()
        while True:
            if self.awake:
                if await asyncio.to_thread(holidays.fetch, data_folder(), DAYS):
                    self.refresh()
                await self.run_sync()
                if dt.date.today() != day:
                    day = dt.date.today()
                    self.refresh()
            await asyncio.sleep(EVERY)


async def main(page: ft.Page):
    app = App(page)
    page.run_task(app.keep)


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
