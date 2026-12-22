"""바탕화면에 붙는 달력 창. 화면을 한 장의 그림으로 만들어두고 바뀔 때만 다시 그린다."""
import calendar
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QCursor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QImageReader,
                           QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut, QTransform)
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QToolTip, QWidget

from . import cover, theme, winpin
from .slides import Slides
from .store import LOOK
from .panels import IMAGES, AdjustOverlay, Editor, SettingsMenu, style

HERE = Path(__file__).parent
DAYS = json.loads((HERE / "data" / "days.json").read_text(encoding="utf-8"))
SHOW = {"cover": True, "lunar": True, "term": True, "holiday": True, "other": True}
SUIT, FAMILY = {}, {}
PAD = 200  # 달력 바깥의 투명한 여백. 스티커가 여기까지 나갈 수 있다
MIN_W, MIN_H = 620, 460


def load_fonts():
    for weight, file in ((400, "Regular"), (500, "Medium"), (700, "Bold")):
        fid = QFontDatabase.addApplicationFont(str(HERE / "fonts" / f"SUIT-{file}.ttf"))
        names = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        SUIT[weight] = names[0] if names else "Malgun Gothic"
    FAMILY.update(SUIT)


def set_family(name):
    FAMILY.update({w: name for w in (400, 500, 700)} if name and name not in SUIT.values() else SUIT)


def font(px, weight=500):
    f = QFont(FAMILY.get(weight, "Malgun Gothic"))
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(weight))
    return f


def rgba(color, alpha=1.0):
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class CalendarWindow(QWidget):
    def __init__(self, store):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint)
        self.store = store
        store.days = DAYS
        self.setWindowTitle(winpin.TITLE)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)

        self.today = dt.date.today()
        self.year, self.month = self.today.year, self.today.month
        self.only = set()
        self.theme_key = store.get("theme", "lavender")
        self.dark = store.get("dark", False)
        self.own = store.get("own", {})
        self.alpha = store.get("alpha", {"light": 95, "dark": 98})
        self.show_ = {**SHOW, **store.get("show", {})}
        self.cover_h = store.get("cover_height")  # 없으면 달력 크기에 맞춰 자동
        # 날짜 칸 그림: {"2026-12-25": {"src", "size"(칸에 대한 비율), "year"(매년)}}
        self.day_pics = {k: v for k, v in store.get("day_pics", {}).items() if Path(v["src"]).is_file()}
        self.stickers = [s for s in store.get("stickers", []) if Path(s["src"]).is_file()]  # 예전 기본 스티커는 걸러진다
        self.scale = store.get("font_scale", 100) / 100
        set_family(store.get("font_family"))
        self.images, self.scaled, self.thumbs, self.cover_hover, self.busy = {}, {}, {}, False, False
        self.edge_hover = self.sizing = False
        history = store.get("sticker_history")
        if history is None:  # 이전 버전에서 넣어둔 스티커들
            files = (store.folder / "stickers").glob("*.png")
            history = [str(f) for f in sorted(files, key=lambda f: -f.stat().st_mtime)]
        self.sticker_history = [h for h in history if Path(h).is_file()]
        self.selected, self.pin, self.peek_from = None, None, 0
        self.canvas, self.dirty, self.adjusting, self.drag = None, True, False, None
        self.ink = self.ink_painter = None
        self.hits, self.cells, self.items = [], [], []
        self.slides = Slides(self, store)
        self.restyle()

        self.editor = Editor(self)
        self.menu = SettingsMenu(self)
        self.overlay = AdjustOverlay(self)
        for w in (self.editor, self.menu, self.overlay):
            w.hide()
        QShortcut(QKeySequence.Undo, self, self.undo)
        self.clock = QTimer(self, interval=20000, timeout=self.tick)
        self.clock.start()
        QApplication.instance().applicationStateChanged.connect(self.app_state)
        self.place()
        self.slides.preload()

    # ── 위치 ──
    def screen_area(self):
        s = self.screen() or QGuiApplication.primaryScreen()
        return s.availableGeometry()

    @property
    def bw(self):
        return self.width() - 2 * PAD

    @property
    def bh(self):
        return self.height() - 2 * PAD

    def body(self):
        """화면에서 달력이 실제로 차지하는 자리(투명 여백 제외)."""
        return self.geometry().adjusted(PAD, PAD, -PAD, -PAD)

    def set_body(self, rect):
        rect = QRect(rect.x(), rect.y(), max(MIN_W, rect.width()), max(MIN_H, rect.height()))
        self.setGeometry(rect.adjusted(-PAD, -PAD, PAD, PAD))

    def place(self):
        g = self.store.get("geometry")
        areas = [s.availableGeometry() for s in QGuiApplication.screens()]
        if g and any(a.intersects(QRect(*g).adjusted(40, 40, -40, -40)) for a in areas):
            self.set_body(QRect(*g))
        else:
            self.set_body(QGuiApplication.primaryScreen().availableGeometry().adjusted(16, 16, -16, -16))

    def save_place(self):
        g = self.body()
        self.store.set("geometry", [g.x(), g.y(), g.width(), g.height()])

    # ── 윈도우 바탕화면에 붙이기 ──
    def showEvent(self, e):
        super().showEvent(e)
        if winpin.WINDOWS:
            try:
                hwnd = int(self.winId())
                if not self.pin or self.pin.hwnd != hwnd:
                    self.pin = winpin.DesktopPin(hwnd)
                self.pin.apply()
            except Exception:  # 바탕화면에 못 붙여도 달력은 떠야 한다
                sys.excepthook(*sys.exc_info())

    def nativeEvent(self, kind, message):
        if self.__dict__.get("pin") and bytes(kind) == b"windows_generic_MSG":
            try:
                if winpin.asks_cursor(message, self.pin.hwnd):
                    if winpin.show_cursor(self.cursor_here()):
                        return True, 1
                else:
                    self.pin.filter(message)
            except Exception:
                pass
        return False, 0

    def cursor_here(self):
        pos = self.mapFromGlobal(QCursor.pos())
        return (self.childAt(pos) or self).cursor().shape().name

    def point(self, shape):
        if self.cursor().shape() != shape:
            self.setCursor(shape)
            winpin.show_cursor(shape.name)

    def keep_place(self):
        """바탕화면 자리를 지킨다. 앞으로 꺼낸 상태면 다른 창으로 옮겨갈 때 제자리로 돌린다."""
        if self.selected is not None and QApplication.applicationState() != Qt.ApplicationActive:
            self.select(None)
        if not self.pin or not self.isVisible():
            return
        if self.pin.peek:
            waited = time.monotonic() - self.peek_from
            if waited > 0.7 and QApplication.applicationState() != Qt.ApplicationActive:
                self.pin.set_peek(False)
        else:
            self.pin.tick()

    def peek(self):
        """트레이 아이콘 더블클릭: 다른 창에 가려져 있어도 잠깐 맨 앞으로 꺼낸다."""
        self.show()
        self.peek_from = time.monotonic()
        if self.pin:
            self.pin.set_peek(True)
        self.raise_()
        self.activateWindow()

    # ── 상태 바꾸기 ──
    def mode(self):
        return "dark" if self.dark else "light"

    def restyle(self):
        self.t = theme.make(self.theme_key, self.dark, self.own.get(self.mode()))
        self.store.set_shared(LOOK, {"key": self.theme_key, "dark": self.dark, "own": self.own})  # 폰이 따라올 수 있게
        self.redraw()

    def rename_cats(self):
        """분류 이름이 여기서나 다른 기기에서 바뀌었을 수 있다."""
        theme.CATS[:] = self.store.cats()
        for b, name in zip(self.editor.cats, theme.CATS):
            b.setText(name)
        self.redraw()

    def redraw(self):
        self.dirty = True
        self.update()

    def set_theme(self, key):
        self.theme_key, self.own = key, {}
        self.store.set("theme", key)
        self.store.set("own", {})
        self.restyle()

    def set_dark(self, on):
        self.dark = on
        self.store.set("dark", on)
        self.restyle()

    def set_own(self, part, color):
        self.own.setdefault(self.mode(), {})[part] = color
        self.store.set("own", self.own)
        self.restyle()

    def set_alpha(self, value):
        self.alpha[self.mode()] = value
        self.redraw()

    def set_font(self, family=None, scale=None):
        if family is not None:
            set_family(family)
            self.store.set("font_family", family)
        if scale is not None:
            self.scale = scale / 100
            self.store.set("font_scale", scale)
        self.redraw()

    def set_show(self, key, on):
        self.show_[key] = on
        self.store.set("show", self.show_)
        self.redraw()

    def go(self, step):
        self.finish_edit()
        self.select(None)
        n = self.year * 12 + self.month - 1 + step
        if 2010 * 12 <= n < 2051 * 12:
            self.year, self.month = n // 12, n % 12 + 1
            self.redraw()

    def go_date(self, date):
        self.year, self.month = date.year, date.month
        self.redraw()

    def undo(self):
        date = self.store.undo()
        if date:
            self.go_date(dt.date.fromisoformat(date))

    def tick(self):
        now = dt.date.today()
        if now != self.today:
            if (self.year, self.month) == (self.today.year, self.today.month):
                self.year, self.month = now.year, now.month
            self.today = now
            self.store.backup()
            self.redraw()

    # ── 그림 ──
    def import_image(self, path, folder, limit):
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > limit:
            reader.setScaledSize(size.scaled(limit, limit, Qt.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            return None
        target = self.store.folder / folder
        target.mkdir(exist_ok=True)
        out = target / f"{dt.datetime.now():%Y%m%d%H%M%S%f}.png"
        return str(out) if image.save(str(out)) else None

    def add_covers(self, paths):
        """그림을 넣고 마지막에 넣은 것을 보여준다. 넣은 장수를 돌려준다."""
        saved = [x for x in (self.import_image(p, "cover", 2600) for p in paths) if x]
        if saved:
            self.slides.items += [{"path": x, "edit": None, "focus": [0.5, 0.5]} for x in saved]
            self.slides.index = len(self.slides.items) - len(saved)
            self.slides.save()
            self.set_show("cover", True)
        return len(saved)

    def remove_cover(self, i):
        self.slides.anim.stop()
        del self.slides.items[i]
        if self.slides.index > i:
            self.slides.index -= 1
        self.slides.save()

    def edit_cover(self, i=None):
        i = self.slides.index if i is None else i
        if not 0 <= i < len(self.slides.items):
            return
        item = self.slides.items[i]
        image = QImage(item["path"])
        if image.isNull():
            return
        ratio = self.bw / (self.cover_height() or self.auto_cover_height())
        dialog = cover.CoverEditor(image, item.get("edit"), ratio, style(self.t))
        self.busy = True
        if dialog.exec() == QDialog.Accepted:
            item.update(edit=dialog.result_edit(), focus=[0.5, 0.5])
            self.slides.index = i
            self.slides.save()
            self.set_show("cover", True)
        self.busy = False

    def manage_covers(self):
        self.busy = True
        cover.CoverManager(self, style(self.t), IMAGES).exec()
        self.busy = False

    def cover_menu(self, pos):
        m, many = QMenu(self), len(self.slides.items) > 1
        if many:
            m.addAction("다음 그림", lambda: self.slides.go(1))
            m.addAction("이전 그림", lambda: self.slides.go(-1))
            auto = m.addAction("자동으로 넘기기", lambda: self.slides.set_auto(not self.slides.auto))
            auto.setCheckable(True)
            auto.setChecked(self.slides.auto)
            m.addSeparator()
        if self.slides.items:
            m.addAction("이 그림 편집", self.edit_cover)
            m.addAction("이 그림 빼기", lambda: self.remove_cover(self.slides.index))
        m.addAction("그림 관리", self.manage_covers)
        m.exec(pos)

    def cover_area(self):
        return QRect(PAD, PAD, self.bw, self.cover_height())

    def sticker_image(self, src):
        if src not in self.images:
            self.images[src] = QImage(str(src)).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        return self.images[src]

    def sticker_pixmap(self, s):
        """화면에 찍힐 크기로 미리 곱게 줄여둔다. 그릴 때 줄이면 가장자리가 깨져 보인다."""
        image, dpr = self.sticker_image(s["src"]), self.devicePixelRatioF()
        w, h = self.sticker_size(s)
        key = (s["src"], round(w * dpr), round(h * dpr), bool(s.get("flip")))
        if key not in self.scaled:
            if len(self.scaled) > 60:
                self.scaled.clear()
            small = image.scaled(max(1, key[1]), max(1, key[2]), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if key[3]:
                small = small.transformed(QTransform().scale(-1, 1))
            pix = QPixmap.fromImage(small)
            pix.setDevicePixelRatio(dpr)
            self.scaled[key] = pix
        return self.scaled[key]

    # ── 날짜 칸 그림 ──
    def day_pic(self, date):
        """그날의 그림. 그 날짜에 붙인 것이 먼저고, 없으면 매년 붙는 것."""
        iso = date.isoformat()
        if iso in self.day_pics:
            return iso, self.day_pics[iso]
        for key, pic in self.day_pics.items():
            if pic.get("year") and key[5:] == iso[5:] and key < iso:
                return key, pic
        return None, None

    def set_day_pic(self, date, src=None, **changes):
        """src를 주면 새로 붙이고, changes로 크기·매년을 바꾸고, 둘 다 없으면 뗀다."""
        key, pic = self.day_pic(date)
        key = key or date.isoformat()
        if src:
            self.day_pics[date.isoformat()] = {"src": src, "size": (pic or {}).get("size", .42), "year": (pic or {}).get("year", False)}
        elif changes and pic:
            pic.update(changes)
        else:
            self.day_pics.pop(key, None)
        self.store.set("day_pics", self.day_pics)
        self.redraw()

    def draw_day_pic(self, p, r, pic):
        """칸 오른쪽 아래에 붙인다. 가장 커도 칸 안에 꽉 차는 정도까지."""
        image = self.sticker_image(pic["src"])
        if image.isNull():
            return
        room = min(r.width(), r.height()) - 6
        side = max(12, min(room, room * pic.get("size", .42)))
        k = side / max(image.width(), image.height())
        w, h = round(image.width() * k), round(image.height() * k)
        key = ("day", pic["src"], w, h)
        if key not in self.scaled:
            self.scaled[key] = image.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p.drawImage(QPointF(round(r.right() - 3 - w), round(r.bottom() - 3 - h)), self.scaled[key])

    def sticker_size(self, s):
        i = self.sticker_image(s["src"])
        k = s["size"] / max(1, i.width(), i.height())
        return i.width() * k, i.height() * k

    def sticker_center(self, s):
        return QPointF(PAD + s["x"] * self.bw, PAD + s["y"] * self.bh)

    def sticker_local(self, s, pos):
        """창 좌표를 스티커 중심 기준(회전을 푼) 좌표로 바꾼다."""
        d = pos - self.sticker_center(s)
        a = -math.radians(s.get("angle", 0))
        return QPointF(d.x() * math.cos(a) - d.y() * math.sin(a), d.x() * math.sin(a) + d.y() * math.cos(a))

    @property
    def sticker_lock(self):
        return self.store.get("sticker_lock", False)

    def set_sticker_lock(self, on):
        """고정하면 스티커가 끌리거나 눌리지 않고, 클릭은 아래 날짜 칸으로 간다."""
        self.store.set("sticker_lock", on)
        self.select(None)

    def sticker_at(self, pos):
        if self.sticker_lock:
            return None
        for s in reversed(self.stickers):
            w, h = self.sticker_size(s)
            p = self.sticker_local(s, pos)
            if abs(p.x()) <= w / 2 and abs(p.y()) <= h / 2:
                return s
        return None

    def sticker_handle(self, pos):
        """선택한 스티커의 손잡이: 'size'(네 귀퉁이), 'turn'(위쪽 동그라미)."""
        s = self.selected
        if s is None:
            return None
        w, h = self.sticker_size(s)
        p = self.sticker_local(s, pos)
        if math.hypot(p.x(), p.y() + h / 2 + 26) <= 12:
            return "turn"
        if any(math.hypot(p.x() - x * w / 2, p.y() - y * h / 2) <= 11 for x in (-1, 1) for y in (-1, 1)):
            return "size"
        return None

    def sticker_area(self, s):
        w, h = self.sticker_size(s)
        k, c = math.hypot(w, h) / 2 + 46, self.sticker_center(s)
        return QRectF(c.x() - k, c.y() - k, 2 * k, 2 * k).toAlignedRect()

    def select(self, s):
        if s is not self.selected:
            self.selected = s
            self.update()

    def change_sticker(self, s, **values):
        """바뀐 자리만 다시 그린다."""
        old = self.sticker_area(s)
        s.update(values)
        self.update(old.united(self.sticker_area(s)))

    def add_sticker(self, src, pos=None):
        x = (pos.x() - PAD) / self.bw if pos else 0.5
        y = (pos.y() - PAD) / self.bh if pos else 0.5
        self.stickers.append({"src": src, "x": x, "y": y, "size": 130})
        self.remember_sticker(src)
        self.save_stickers()

    def add_sticker_file(self, path, pos=None):
        saved = self.import_image(path, "stickers", 1400)
        if saved:
            saved = self.same_sticker(saved)
            self.add_sticker(saved, pos)
        return bool(saved)

    def same_sticker(self, path):
        """똑같은 그림을 또 넣으면 새로 쌓지 않고 있던 것을 쓴다."""
        new = Path(path)
        data = new.read_bytes()
        for old in new.parent.glob("*.png"):
            if old != new and old.stat().st_size == len(data) and old.read_bytes() == data:
                new.unlink()
                return str(old)
        return path

    def remember_sticker(self, src):
        self.sticker_history = ([src] + [h for h in self.sticker_history if h != src])[:60]
        self.store.set("sticker_history", self.sticker_history)

    def forget_sticker(self, src):
        """최근 목록에서만 지운다. 달력에 붙어 있는 것은 그대로 둔다."""
        self.sticker_history = [h for h in self.sticker_history if h != src]
        self.store.set("sticker_history", self.sticker_history)

    def sticker_thumb(self, src):
        if src not in self.thumbs:
            reader = QImageReader(src)
            if reader.size().isValid():
                reader.setScaledSize(reader.size().scaled(140, 140, Qt.KeepAspectRatio))
            small = reader.read().scaled(70, 70, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.thumbs[src] = QPixmap.fromImage(small)
        return self.thumbs[src]

    def toggle_sticker(self, src):
        left = [s for s in self.stickers if s["src"] != src]
        if len(left) == len(self.stickers):
            self.add_sticker(src)
        else:
            self.stickers, self.selected = left, None
            self.save_stickers()

    def copy_sticker(self, s):
        self.stickers.append({**s, "x": s["x"] + 30 / self.bw, "y": s["y"] + 30 / self.bh})
        self.save_stickers()

    def save_stickers(self):
        self.store.set("stickers", self.stickers)
        self.redraw()

    # ── 배치 계산 ──
    def compact(self):
        fm, big = QFontMetricsF(font(self.px(13))), QFontMetricsF(font(self.px(22), 700))
        need = sum(fm.horizontalAdvance(n) + 34 for n in theme.CATS + ["미분류"])
        return self.bw < need + big.horizontalAdvance("12월") + fm.horizontalAdvance("2026") + 260

    def px(self, size):
        return max(8, round(size * self.scale))

    def cover_height(self):
        if not self.show_["cover"]:
            return 0
        return round(min(self.bh * 0.6, max(40, self.cover_h))) if self.cover_h else self.auto_cover_height()

    def auto_cover_height(self):
        return round(max(64, min(150, self.bh * 0.13)))

    def set_cover_height(self, px):
        self.cover_h = px and round(min(self.bh * 0.6, max(40, px)))
        self.redraw()

    def grid_dates(self):
        first = dt.date(self.year, self.month, 1)
        lead = (first.weekday() + 1) % 7
        days = calendar.monthrange(self.year, self.month)[1]
        rows = (lead + days + 6) // 7
        start = first - dt.timedelta(days=lead)
        return [start + dt.timedelta(days=i) for i in range(rows * 7)], rows

    # ── 그리기 ──
    def paintEvent(self, _):
        dpr = self.devicePixelRatioF()
        if self.dirty or self.canvas is None or self.canvas.devicePixelRatio() != dpr \
                or self.canvas.width() != round(self.bw * dpr) or self.canvas.height() != round(self.bh * dpr):
            # 두 겹으로 그린다: 바탕(칸·그림) → 스티커 → 글자(날짜·일정). 스티커가 일정을 가리지 않는다
            self.canvas, self.ink = (QPixmap(round(self.bw * dpr), round(self.bh * dpr)) for _ in range(2))
            for c in (self.canvas, self.ink):
                c.setDevicePixelRatio(dpr)
                c.fill(Qt.transparent)
            p, self.ink_painter = QPainter(self.canvas), QPainter(self.ink)
            for x in (p, self.ink_painter):
                x.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
            self.draw(p)
            p.end()
            self.ink_painter.end()
            self.ink_painter = None
            self.dirty = False
        p = QPainter(self)
        p.drawPixmap(PAD, PAD, self.canvas)
        if self.slides.items and self.cover_height():
            self.slides.paint(p, QRectF(self.cover_area()), self.cover_hover and not self.adjusting)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        for s in self.stickers:
            if self.sticker_image(s["src"]).isNull():
                continue
            w, h = self.sticker_size(s)
            pix = self.sticker_pixmap(s)
            p.save()
            if s.get("angle"):
                p.translate(self.sticker_center(s))
                p.rotate(s["angle"])
                p.drawPixmap(QRectF(-w / 2, -h / 2, w, h), pix, QRectF(pix.rect()))
            else:  # 화면 픽셀에 딱 맞춰 그대로 찍는다. 반 픽셀에 걸치면 다시 늘려 그려져 흐려진다
                dpr, c = pix.devicePixelRatio(), self.sticker_center(s)
                corner = QPointF(round((c.x() - pix.width() / dpr / 2) * dpr) / dpr, round((c.y() - pix.height() / dpr / 2) * dpr) / dpr)
                p.drawPixmap(corner, pix)
                p.translate(c)
            p.restore()
        p.drawPixmap(PAD, PAD, self.ink)
        if self.selected:  # 고르고 있는 스티커의 손잡이는 글자 위에
            s = self.selected
            p.save()
            p.translate(self.sticker_center(s))
            if s.get("angle"):
                p.rotate(s["angle"])
            self.draw_handles(p, *self.sticker_size(s))
            p.restore()
        if (self.edge_hover or self.sizing) and not self.adjusting:
            self.draw_edge(p)

    def edge_rect(self):
        return QRectF(PAD + self.bw / 2 - 48, PAD + self.cover_height() - 8, 96, 16)

    def near_edge(self, spot):
        """위쪽 그림의 아래쪽 경계 근처인지."""
        h = self.cover_height()
        return bool(h) and not self.adjusting and -11 <= spot.y() - PAD - h <= 7 and PAD <= spot.x() <= PAD + self.bw

    def set_edge_hover(self, on):
        if on != self.edge_hover:
            self.edge_hover = on
            self.update(self.edge_rect().toAlignedRect().adjusted(-3, -3, 3, 3))

    def draw_edge(self, p):
        r = self.edge_rect()
        p.setPen(QPen(QColor("#35313a"), 1.6))
        p.setBrush(QColor(self.t["strong"]))
        p.drawRoundedRect(r, 7, 7)
        for dy in (-2, 2):
            p.drawLine(QPointF(r.center().x() - 12, r.center().y() + dy), QPointF(r.center().x() + 12, r.center().y() + dy))

    def draw_handles(self, p, w, h):
        p.setBrush(Qt.NoBrush)
        for color, line in (("#ffffff", Qt.SolidLine), ("#35313a", Qt.DashLine)):
            p.setPen(QPen(QColor(color), 1.5, line))
            p.drawRect(QRectF(-w / 2, -h / 2, w, h))
            p.drawLine(QPointF(0, -h / 2), QPointF(0, -h / 2 - 18))
        p.setPen(QPen(QColor("#35313a"), 1.5))
        p.setBrush(QColor(self.t["strong"]))
        p.drawEllipse(QPointF(0, -h / 2 - 26), 8, 8)
        p.setBrush(QColor("#ffffff"))
        for x in (-1, 1):
            for y in (-1, 1):
                p.drawRect(QRectF(x * w / 2 - 6, y * h / 2 - 6, 12, 12))

    def text(self, p, rect, value, f, color, align=Qt.AlignLeft | Qt.AlignVCenter):
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(rect, align | Qt.TextSingleLine, value)

    def dot(self, p, x, y, color, ring=None):
        p.setPen(QPen(QColor(ring or color), 1.4))
        p.setBrush(QColor(color) if color else Qt.NoBrush)
        p.drawEllipse(QPointF(x, y), 3.4, 3.4)

    def button(self, p, rect, color, kind, payload=None, radius=9):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(rect, radius, radius)
        self.hits.append((rect, kind, payload))

    def chevron(self, p, rect, points, color):
        c = rect.center()
        path = QPainterPath(QPointF(c.x() + points[0][0], c.y() + points[0][1]))
        for x, y in points[1:]:
            path.lineTo(c.x() + x, c.y() + y)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(color), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)

    def draw(self, p):
        self.hits, self.cells, self.items = [], [], []
        y = self.cover_height()
        if y and not self.slides.items:
            self.draw_cover(p, QRectF(0, 0, self.bw, y))
        y = self.draw_bar(p, y)
        y = self.draw_week(p, y)
        self.draw_grid(p, y)

    def draw_cover(self, p, r):
        t = self.t
        p.save()
        p.setClipRect(r)
        p.fillRect(r, QColor(t["sky"]))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(r.width() * 0.78, r.height() * 0.38), r.height() * 0.24, r.height() * 0.24)
        back = [74, 40, 66, 24, 58, 34, 78, 50, 84, 44, 74, 38, 76, 52, 82, 46, 72, 52, 70]
        front = [92, 68, 88, 64, 92, 76, 94, 72, 94, 74, 90, 82]
        for ys, color in ((back, t["hill"]), (front, t["paper"])):
            pts = [QPointF(i / (len(ys) - 1) * r.width(), v / 104 * r.height()) for i, v in enumerate(ys)]
            path = QPainterPath(QPointF(0, r.height()))
            path.lineTo(pts[0])
            for a, b in zip(pts, pts[1:]):
                m = (b.x() - a.x()) / 2
                path.cubicTo(a.x() + m, a.y(), b.x() - m, b.y(), b.x(), b.y())
            path.lineTo(r.width(), r.height())
            p.fillPath(path, QColor(color))
        p.restore()

    def draw_bar(self, p, y):
        t, w, compact = self.t, self.bw, self.compact()
        line = max(48, self.px(46))
        height = line + max(34, self.px(34)) if compact else line
        p.fillRect(QRectF(0, y, w, height), QColor(t["paper"]))
        row = QRectF(14, y, w, line)
        title, big = f"{self.month}월", font(self.px(22), 700)
        tw = QFontMetricsF(big).horizontalAdvance(title)
        self.text(p, QRectF(row.x(), row.y(), tw + 4, row.height()), title, big, t["ink"])
        small = font(self.px(13))
        yw = QFontMetricsF(small).horizontalAdvance(str(self.year))
        self.text(p, QRectF(row.x() + tw + 6, row.y() + 3, yw + 4, row.height()), str(self.year), small, t["ink"])
        x, cy = row.x() + tw + yw + 18, row.center().y()
        for kind, pts in (("prev", [(2.5, -5), (-2.5, 0), (2.5, 5)]), ("next", [(-2.5, -5), (2.5, 0), (-2.5, 5)])):
            r = QRectF(x, cy - 16, 32, 32)
            self.button(p, r, t["soft"], kind)
            self.chevron(p, r, pts, t["ink"])
            x += 38
        if (self.year, self.month) != (self.today.year, self.today.month):
            r = QRectF(x, cy - 16, max(48, self.px(46)), 32)
            self.button(p, r, t["soft"], "today")
            self.text(p, r, "오늘", font(self.px(13), 700), t["ink"], Qt.AlignCenter)
        vee = QRectF(w - 48, cy - 16, 38, 32)
        self.button(p, vee, t["strong"], "menu")
        up = -1 if self.menu.isVisible() else 1
        self.chevron(p, vee, [(-5, -2.5 * up), (0, 2.5 * up), (5, -2.5 * up)], t["on_strong"])

        names, fm = theme.CATS + ["미분류"], QFontMetricsF(small)
        widths = [fm.horizontalAdvance(n) + 34 for n in names]
        fx = 6 if compact else vee.x() - 8 - sum(widths)
        fy = y + line + (height - line) / 2 - 3 if compact else cy
        for i, name in enumerate(names):
            cat = i if i < 6 else theme.UNSORTED
            r = QRectF(fx, fy - 15, widths[i], 30)
            if cat in self.only:
                self.button(p, r, t["soft"], "filter", cat, 8)
            else:
                self.hits.append((r, "filter", cat))
            p.setOpacity(1 if not self.only or cat in self.only else 0.5)
            self.dot(p, fx + 13, fy, t["cats"][cat] if cat >= 0 else None, t["ink"] if cat < 0 else None)
            self.text(p, QRectF(fx + 23, r.y(), widths[i], 30), name, small, t["ink"])
            p.setOpacity(1)
            fx += widths[i]
        return y + height

    def draw_week(self, p, y):
        t, w = self.t, self.bw
        wh = max(26, self.px(26))
        p.fillRect(QRectF(0, y, w, wh), QColor(t["week_bg"]))
        p.fillRect(QRectF(0, y, w, 1), QColor(t["line"]))
        p.fillRect(QRectF(0, y + wh - 1, w, 1), QColor(t["line"]))
        for i, name in enumerate("일월화수목금토"):
            self.text(p, QRectF(i * w / 7, y, w / 7, wh), name, font(self.px(13)), t["week_ink"], Qt.AlignCenter)
        return y + wh

    def draw_grid(self, p, top):
        t, dates = self.t, self.grid_dates()
        dates, rows = dates
        cw, ch = self.bw / 7, (self.bh - top) / rows
        events = self.store.between(dates[0].isoformat(), dates[-1].isoformat())
        alpha = self.alpha[self.mode()] / 100
        small, body, number = font(self.px(12)), font(self.px(14)), font(self.px(15), 700)
        head, step = max(28, self.px(32)), max(18, self.px(24))
        fm_small, fm_body = QFontMetricsF(small), QFontMetricsF(body)
        cap = max(1, int((ch - head - 2) // step))
        p.setRenderHint(QPainter.Antialiasing, True)
        for i, date in enumerate(dates):
            col, row = i % 7, i // 7
            x0, x1 = round(col * cw), round((col + 1) * cw)
            y0, y1 = round(top + row * ch), round(top + (row + 1) * ch)
            r = QRectF(x0, y0, x1 - x0, y1 - y0)
            part = "weekend" if col in (0, 6) else "cell"
            inside, ink, flip = date.month == self.month, t[part + "_ink"], t[part + "_flip"]
            p.fillRect(r, rgba(t[part], alpha if inside else alpha * (0.94 if self.dark else 0.8)))
            p.fillRect(QRectF(r.right() - 1, r.y(), 1, r.height()), QColor(t["line"]))
            p.fillRect(QRectF(r.x(), r.bottom() - 1, r.width() - 1, 1), QColor(t["line"]))
            self.cells.append((r, date))
            _, pic = self.day_pic(date)
            if pic and (inside or self.show_["other"]):
                p.save()
                p.setClipRect(r)
                p.setOpacity(1 if inside else 0.6)
                self.draw_day_pic(p, r, pic)
                p.restore()
            q = self.ink_painter or p  # 여기부터 글자는 스티커 위 겹에
            q.save()
            q.setClipRect(r)
            q.setOpacity(1 if inside else 0.6)
            if inside or self.show_["other"]:
                self.draw_date(q, r, date, ink, flip, part, number, small, fm_small)
            shown = [e for e in events.get(date.isoformat(), []) if not self.only or e["cat"] in self.only]
            over = len(shown) > cap
            y = r.y() + head
            for e in shown[:cap - 1 if over and cap > 1 else cap]:
                self.draw_event(q, QRectF(r.x() + 6, y, r.width() - 12, step), e, ink, flip, part, body, small, fm_body, fm_small)
                y += step
            if over:
                hidden = len(shown) - (cap - 1 if cap > 1 else cap)
                if cap > 1:
                    self.text(q, QRectF(r.x() + 12, y, r.width(), step), f"+{hidden}", small, ink)
                else:
                    self.text(q, QRectF(r.x(), r.y() + 5, r.width() - 8, 22), f"+{hidden}", small, ink,
                              Qt.AlignRight | Qt.AlignVCenter)
            q.restore()

    def draw_date(self, p, r, date, ink, flip, part, number, small, fm):
        t, key = self.t, date.strftime("%Y%m%d")
        lunar, term, holiday = DAYS.get(key, ["", "", ""])
        label = str(date.day)
        nw = max(self.px(24), QFontMetricsF(number).horizontalAdvance(label) + 8)
        box = QRectF(r.x() + 6, r.y() + 5, nw, max(20, self.px(22)))
        color = ink
        if date == self.today:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["strong"]))
            p.drawRoundedRect(box, 8, 8)
            color = t["on_strong"]
        self.text(p, box, label, number, color, Qt.AlignCenter)
        note = (holiday if self.show_["holiday"] else "") or (term if self.show_["term"] else "")
        special = bool(note)
        note = note or (lunar if self.show_["lunar"] else "")
        if note:
            red = special and holiday and self.show_["holiday"]
            f = font(self.px(12), 400) if red else small  # 같은 굵기라도 빨간 글씨는 더 두꺼워 보인다
            width = r.right() - box.right() - 12
            self.text(p, QRectF(box.right() + 6, box.y(), width, box.height()),
                      QFontMetricsF(f).elidedText(note, Qt.ElideRight, width), f, t[part + "_due"] if red else ink)

    def draw_event(self, p, r, e, ink, flip, part, body, small, fm, fm_small):
        t, cat = self.t, e["cat"]
        color = t[part + "_due"] if cat == 0 else ink
        self.dot(p, r.x() + 9, r.center().y(), t["cats"][cat] if cat >= 0 else None, ink if cat < 0 or flip else None)
        tw = fm_small.horizontalAdvance(e["time"]) if e["time"] else 0
        if r.width() - 30 - tw < min(56, fm.horizontalAdvance(e["name"])):
            tw = 0  # 칸이 아주 좁으면 시간 대신 제목을 보여준다
        if tw:
            self.text(p, QRectF(r.right() - tw - 3, r.y(), tw + 3, r.height()), e["time"], small, color)
        width = r.width() - 22 - (tw + 8 if tw else 0)
        name = fm.elidedText(e["name"], Qt.ElideRight, width)
        self.text(p, QRectF(r.x() + 19, r.y(), width + 2, r.height()), name, body, color)
        self.items.append((r, e, name != e["name"] or (e["time"] and not tw)))

    # ── 마우스 ──
    @staticmethod
    def find(rects, pos):
        return next((x for x in reversed(rects) if x[0].contains(pos)), None)

    def mousePressEvent(self, e):
        spot, pos = e.position(), e.position() - QPointF(PAD, PAD)
        self.finish_edit()
        handle = self.sticker_handle(spot)
        sticker = self.selected if handle else self.sticker_at(spot)
        if sticker is not self.selected:
            self.select(None)  # 조정 중에 다른 곳을 누르면 조정이 끝난다
        over_cover = self.cover_area().contains(spot.toPoint())
        if e.button() == Qt.RightButton:
            if sticker:
                self.sticker_menu(sticker, e.globalPosition().toPoint())
            elif over_cover:
                self.cover_menu(e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton:
            return
        if sticker:
            self.drag = (handle or "move", spot, dict(sticker), sticker)
            return
        if self.near_edge(spot) and not self.on_arrow(spot):
            self.sizing = True
            self.drag = ("edge", spot, self.cover_height(), None)
            self.redraw()
            return
        if over_cover and len(self.slides.items) > 1:
            left, right = self.slides.arrows(QRectF(self.cover_area()))
            if left.contains(spot) or right.contains(spot):
                self.slides.go(-1 if left.contains(spot) else 1)
            return
        hit = self.find(self.hits, pos)
        if hit:
            self.press(hit[1], hit[2], hit[0])

    def press(self, kind, payload, rect):
        if kind in ("prev", "next"):
            self.go(-1 if kind == "prev" else 1)
        elif kind == "today":
            self.go_date(self.today)
        elif kind == "filter":
            self.only ^= {payload}
            self.redraw()
        elif kind == "menu":
            if time.monotonic() - self.menu.closed_at < 0.35:
                return  # 열려 있던 메뉴가 방금 이 클릭으로 닫혔다
            self.menu.open_at(self.mapToGlobal((rect.bottomRight() + QPointF(PAD, PAD)).toPoint()))

    def mouseMoveEvent(self, e):
        spot, pos = e.position(), e.position() - QPointF(PAD, PAD)
        if self.drag:
            return self.drag_sticker(spot, e.modifiers())
        handle, sticker = self.sticker_handle(spot), self.sticker_at(spot)
        self.set_cover_hover(self.cover_area().contains(spot.toPoint()))
        arrow = self.on_arrow(spot)
        edge = self.near_edge(spot) and not arrow and not sticker and not handle
        self.set_edge_hover(edge)
        self.point(Qt.CrossCursor if handle == "turn" else Qt.SizeFDiagCursor if handle else
                       Qt.OpenHandCursor if sticker else Qt.SizeVerCursor if edge else
                       Qt.PointingHandCursor if arrow or self.find(self.hits, pos) else Qt.ArrowCursor)
        item = self.find(self.items, pos)
        if item and item[2] and not sticker:
            QToolTip.showText(e.globalPosition().toPoint(), f"{item[1]['time']} {item[1]['name']}".strip(), self)
        else:
            QToolTip.hideText()

    def on_arrow(self, spot):
        return self.cover_height() and len(self.slides.items) > 1 and any(
            a.contains(spot) for a in self.slides.arrows(QRectF(self.cover_area())))

    def set_cover_hover(self, on):
        if on != self.cover_hover:
            self.cover_hover = on
            self.update(self.cover_area())

    def leaveEvent(self, e):
        self.set_cover_hover(False)
        self.set_edge_hover(False)

    def app_state(self, state):
        if state != Qt.ApplicationActive:
            self.select(None)

    def drag_sticker(self, spot, keys):
        kind, start, was, s = self.drag
        if kind == "edge":
            return self.set_cover_height(was + spot.y() - start.y())
        c = self.sticker_center(was)
        if kind == "move":
            x = min(1 + PAD / self.bw, max(-PAD / self.bw, was["x"] + (spot.x() - start.x()) / self.bw))
            y = min(1 + PAD / self.bh, max(-PAD / self.bh, was["y"] + (spot.y() - start.y()) / self.bh))
            self.change_sticker(s, x=x, y=y)
        elif kind == "size":
            k = math.hypot(*(spot - c).toTuple()) / max(1, math.hypot(*(start - c).toTuple()))
            self.change_sticker(s, size=min(900, max(18, was["size"] * k)))
        else:
            a = math.degrees(math.atan2(spot.y() - c.y(), spot.x() - c.x())) + 90
            a = (a + 180) % 360 - 180
            near = round(a / 45) * 45
            self.change_sticker(s, angle=round(near if abs(a - near) < 4 else a, 1))

    def mouseReleaseEvent(self, e):
        if self.drag:
            kind, self.drag = self.drag[0], None
            if kind == "edge":
                self.sizing = False
                self.store.set("cover_height", self.cover_h)
                self.slides.preload()
                self.redraw()
            else:
                self.store.set("stickers", self.stickers)

    def mouseDoubleClickEvent(self, e):
        spot, pos = e.position(), e.position() - QPointF(PAD, PAD)
        if e.button() != Qt.LeftButton:
            return
        if self.sticker_handle(spot) or self.sticker_at(spot) or self.find(self.hits, pos):
            return self.mousePressEvent(e)
        cell = self.find(self.cells, pos)
        if cell:
            item = self.find(self.items, pos)
            self.open_editor(cell[1], item[1] if item else None)

    def wheelEvent(self, e):
        s = self.sticker_at(e.position())
        if s:
            self.resize_sticker(s, 1.08 if e.angleDelta().y() > 0 else 1 / 1.08)

    def keyPressEvent(self, e):
        s = self.selected
        if s and e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.drop_sticker(s)
        elif s and e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.select(None)
        else:
            super().keyPressEvent(e)

    def resize_sticker(self, s, k):
        self.change_sticker(s, size=min(900, max(18, s["size"] * k)))
        self.store.set("stickers", self.stickers)

    def drop_sticker(self, s):
        self.stickers = [x for x in self.stickers if x is not s]
        self.selected = None
        self.save_stickers()

    def order_sticker(self, s, front):
        rest = [x for x in self.stickers if x is not s]
        self.stickers = rest + [s] if front else [s] + rest
        self.save_stickers()

    def sticker_menu(self, s, pos):
        m = QMenu(self)
        chosen = m.addAction("크기·회전 조정")
        m.addAction("하나 더 붙이기", lambda: self.copy_sticker(s))
        m.addAction("좌우 반전", lambda: (self.change_sticker(s, flip=not s.get("flip")), self.save_stickers()))
        m.addAction("똑바로 세우기", lambda: (self.change_sticker(s, angle=0), self.save_stickers()))
        m.addAction("맨 앞으로", lambda: self.order_sticker(s, True))
        m.addAction("맨 뒤로", lambda: self.order_sticker(s, False))
        m.addSeparator()
        m.addAction("떼기", lambda: self.drop_sticker(s))
        if m.exec(pos) is chosen:
            self.activateWindow()
            self.select(s)

    # ── 그림 파일 끌어다 놓기 ──
    def dragEnterEvent(self, e):
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if self.cover_area().contains(e.position().toPoint()):
            self.add_covers(paths)
        else:
            for i, path in enumerate(paths):
                self.add_sticker_file(path, e.position() + QPointF(i * 24, i * 24))
        e.acceptProposedAction()

    # ── 입력창 ──
    def cell_rect(self, date):
        return next((r for r, d in self.cells if d == date), None)

    def open_editor(self, date, event=None):
        self.editor.open(date, event)

    def finish_edit(self):
        if self.editor.isVisible():
            self.editor.save()

    def resizeEvent(self, e):
        if not self.adjusting:
            QTimer.singleShot(0, self.slides.preload)
        self.dirty = True
        self.overlay.setGeometry(PAD, PAD, self.bw, self.bh)
        if self.editor.isVisible():
            self.grab_canvas()
            self.editor.place()

    def grab_canvas(self):
        """배치 정보를 바로 갱신한다."""
        self.dirty = True
        self.repaint()

    def set_adjusting(self, on):
        self.adjusting = on
        self.overlay.setGeometry(PAD, PAD, self.bw, self.bh)
        self.overlay.setVisible(on)
        if on:
            self.select(None)
            self.overlay.raise_()
            self.overlay.setFocus()
        else:
            self.save_place()
            self.store.set("cover_height", self.cover_h)
            self.slides.save()
        self.redraw()
