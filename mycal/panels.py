"""입력창, V 메뉴, 위치·크기 조정 화면."""
import sys
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QColorDialog, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu,
                               QComboBox, QLineEdit, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget)

from . import about, fontlist, ownicon, theme
from .store import split_time

ARROW = (Path(__file__).parent / "data" / "down.png").as_posix()
IMAGES = "그림 (*.png *.jpg *.jpeg *.bmp *.gif *.webp)"


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def hand(root):
    """누를 수 있는 것들 위에서는 손가락 커서가 나오게 한다."""
    for kind in (QAbstractButton, QComboBox, QSlider):
        for w in root.findChildren(kind):
            w.setCursor(Qt.PointingHandCursor)
            if kind is QComboBox:
                w.view().viewport().setCursor(Qt.PointingHandCursor)


def dot_icon(color, ring=None):
    pix = QPixmap(32, 32)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(ring or color), 1.4))
    p.setBrush(QColor(color) if color else Qt.NoBrush)
    p.drawEllipse(QPointF(8, 8), 4, 4)
    p.end()
    return QIcon(pix)


def style(t):
    from .view import FAMILY
    return f"""
        * {{ font-family: '{FAMILY.get(500)}'; font-size: 13px; color: {t['ink']}; }}
        QFrame#panel {{ background: {t['paper']}; border: 1px solid {t['strong']}; }}
        QFrame#editor {{ background: {t['paper']}; border: 1px solid {t['strong']}; border-radius: 10px; }}
        QDialog {{ background: {t['paper']}; }}
        QComboBox {{ background: {t['field']}; border: 1px solid {t['strong']}; border-radius: 7px; padding: 4px 8px; }}
        QComboBox::drop-down {{ border: 0; width: 24px; }}
        QComboBox::down-arrow {{ image: url("{ARROW}"); width: 12px; height: 12px; }}
        QComboBox QAbstractItemView {{ background: {t['field']}; color: {t['ink']};
                                       selection-background-color: {t['strong']}; selection-color: {t['on_strong']}; }}
        QComboBox QLineEdit {{ border: 0; padding: 0; }}
        QLabel {{ background: transparent; border: 0; }}
        QLabel#title {{ font-family: '{FAMILY.get(700)}'; font-size: 15px; font-weight: 700; }}
        QLineEdit {{ background: {t['field']}; border: 1px solid {t['strong']}; border-radius: 7px; padding: 0 9px;
                     font-size: 14px; selection-background-color: {t['strong']}; selection-color: {t['on_strong']}; }}
        QPushButton {{ background: {t['soft']}; border: 0; border-radius: 8px; padding: 0 8px; }}
        QPushButton:hover {{ border: 1px solid {t['strong']}; }}
        QPushButton#main {{ background: {t['strong']}; color: {t['on_strong']}; font-family: '{FAMILY.get(700)}';
                            font-weight: 700; }}
        QPushButton#danger {{ background: {t['danger']}; color: #ffffff; }}
        QPushButton#row {{ text-align: left; }}
        QPushButton#cat {{ background: transparent; border: 1px solid {t['line']}; border-radius: 7px; padding: 0; }}
        QPushButton#cat:checked {{ background: {t['soft']}; border: 1px solid {t['ink']}; }}
        QPushButton#flat {{ background: transparent; }}
        QPushButton#sticker {{ background: {t['soft']}; border: 2px solid transparent; padding: 0; }}
        QPushButton#sticker:checked {{ border: 2px solid {t['strong']}; }}
        QPushButton#plus {{ background: transparent; border: 2px dashed {t['strong']}; font-size: 18px; padding: 0; }}
        QListWidget {{ background: {t['field']}; border: 1px solid {t['line']}; border-radius: 8px; }}
        QListWidget::item {{ padding: 4px; color: {t['ink']}; }}
        QListWidget::item:selected {{ background: {t['strong']}; color: {t['on_strong']}; }}
        QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: {t['line']}; }}
        QSlider::handle:horizontal {{ width: 16px; margin: -5px 0; border-radius: 8px; background: {t['strong']};
                                      border: 1px solid {t['ink']}; }}
    """


class EventEdit(QLineEdit):
    """한글을 조합하는 중에도 자동완성이 따라오도록 조합 중 글자까지 알려준다."""
    typed = Signal(str)

    def __init__(self):
        super().__init__()
        self.pre = ""
        self.textChanged.connect(lambda _: self.tell())

    def inputMethodEvent(self, e):
        super().inputMethodEvent(e)
        self.pre = e.preeditString()
        self.tell()

    def tell(self):
        c = self.cursorPosition()
        self.typed.emit(self.text()[:c] + self.pre + self.text()[c:])


class Editor(QFrame):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.date, self.event_id, self.cat = win, None, None, 1
        self.setObjectName("editor")
        self.setFixedWidth(304)
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 10, 12, 12)
        box.setSpacing(8)
        top = QHBoxLayout()
        self.title = QLabel(objectName="title")
        close = QPushButton("✕")
        close.setFixedSize(26, 26)
        close.setFocusPolicy(Qt.NoFocus)
        close.clicked.connect(self.hide)
        top.addWidget(self.title, 1)
        top.addWidget(close)
        box.addLayout(top)
        self.day_list = QVBoxLayout()
        self.day_list.setSpacing(4)
        box.addLayout(self.day_list)
        line = QHBoxLayout()
        line.setSpacing(6)
        self.edit = EventEdit()
        self.edit.setPlaceholderText("19:30 저녁 약속")
        self.edit.setFixedHeight(36)
        self.edit.returnPressed.connect(self.save)
        self.edit.typed.connect(self.refresh_suggest)
        ok = QPushButton("저장", objectName="main")
        ok.setFixedSize(52, 36)
        ok.setFocusPolicy(Qt.NoFocus)
        ok.clicked.connect(self.save)
        line.addWidget(self.edit, 1)
        line.addWidget(ok)
        box.addLayout(line)
        self.suggest = QVBoxLayout()
        self.suggest.setSpacing(4)
        box.addLayout(self.suggest)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.cats = []
        for i, name in enumerate(theme.CATS):
            b = QPushButton(name, objectName="cat", checkable=True)
            b.setFixedHeight(30)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, i=i: self.pick(i))
            grid.addWidget(b, i // 3, i % 3)
            self.cats.append(b)
        box.addLayout(grid)
        again = QHBoxLayout()
        again.setSpacing(4)
        self.repeat, self.again = "", []
        for kind, name in (("", "한 번만"), ("year", "매년"), ("lunar", "음력 매년")):
            b = QPushButton(name, objectName="cat", checkable=True)
            b.setFixedHeight(28)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, k=kind: self.pick_repeat(k))
            again.addWidget(b)
            self.again.append((kind, b))
        box.addLayout(again)
        pics = QHBoxLayout()
        pics.setSpacing(6)
        self.pic_button = QPushButton("칸에 그림 붙이기", objectName="cat")
        self.pic_button.setFixedHeight(28)
        self.pic_button.setFocusPolicy(Qt.NoFocus)
        self.pic_button.clicked.connect(self.pick_pic)
        self.pic_size = QSlider(Qt.Horizontal, minimum=15, maximum=100)
        self.pic_size.setToolTip("그림 크기 (100이면 칸에 꽉 찹니다)")
        self.pic_size.valueChanged.connect(lambda v: self.date and self.win.set_day_pic(self.date, size=v / 100))
        self.pic_year = QPushButton("그림 매년", objectName="cat", checkable=True)
        self.pic_year.setFixedSize(72, 28)
        self.pic_year.setFocusPolicy(Qt.NoFocus)
        self.pic_year.setToolTip("매년 이 날짜에 같은 그림을 붙입니다")
        self.pic_year.toggled.connect(lambda on: self.date and self.win.set_day_pic(self.date, year=on))
        self.pic_off = QPushButton("떼기", objectName="cat")
        self.pic_off.setFixedSize(52, 28)
        self.pic_off.setFocusPolicy(Qt.NoFocus)
        self.pic_off.clicked.connect(lambda: (self.win.set_day_pic(self.date), self.show_pic()))
        pics.addWidget(self.pic_button, 1)
        pics.addWidget(self.pic_size, 1)
        pics.addWidget(self.pic_year)
        pics.addWidget(self.pic_off)
        box.addLayout(pics)
        self.remove = QPushButton("삭제", objectName="danger")
        self.remove.setFixedHeight(30)
        self.remove.setFocusPolicy(Qt.NoFocus)
        self.remove.clicked.connect(self.delete)
        box.addWidget(self.remove)
        hand(self)

    def open(self, date, event=None):
        t = self.win.t
        self.setStyleSheet(style(t))
        for i, b in enumerate(self.cats):
            b.setIcon(dot_icon(t["cats"][i]))
        self.date = date
        self.title.setText(f"{date.month}월 {date.day}일 {'월화수목금토일'[date.weekday()]}요일")
        self.fill_day_list(event)
        self.load(event)
        self.show_pic()
        self.show()
        self.raise_()
        self.win.activateWindow()
        self.edit.setFocus(Qt.OtherFocusReason)
        self.edit.end(False)
        self.place()

    def fill_day_list(self, event):
        """칸에 다 안 보이는 날에는 그날 일정을 전부 보여준다."""
        clear(self.day_list)
        day = self.date.isoformat()
        rows = self.win.store.between(day, day).get(day, [])
        visible = {e["id"] for _, e, _ in self.win.items}
        if event or all(e["id"] in visible for e in rows):
            return
        for e in rows[:12]:
            b = QPushButton(f"{e['time']} {e['name']}".strip(), objectName="row")
            b.setIcon(dot_icon(self.win.t["cats"][e["cat"]] if e["cat"] >= 0 else None, self.win.t["ink"] if e["cat"] < 0 else None))
            b.setFixedHeight(26)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, e=e: (self.load(e), self.edit.end(False), self.place()))
            self.day_list.addWidget(b)
            b.show()

    def load(self, event):
        self.event_id = event["id"] if event else None
        self.pick(event["cat"] if event else 1)
        self.pick_repeat(self.win.store.repeats().get(event["id"], "") if event else "")
        self.remove.setText("삭제 (매년 모두)" if event and self.repeat else "삭제")
        self.edit.pre = ""
        self.edit.setText(f"{event['time']} {event['name']}".strip() if event else "")
        self.remove.setVisible(bool(event))
        clear(self.suggest)

    def pick(self, i):
        self.cat = i
        for k, b in enumerate(self.cats):
            b.setChecked(k == i)

    def show_pic(self):
        """이 날짜의 그림이 있으면 크기·매년·떼기를 보여준다."""
        _, pic = self.win.day_pic(self.date)
        for b in (self.pic_size, self.pic_year, self.pic_off):
            b.setVisible(bool(pic))
            b.blockSignals(True)
        self.pic_button.setText("그림 바꾸기" if pic else "칸에 그림 붙이기")
        if pic:
            self.pic_size.setValue(round(pic.get("size", .42) * 100))
            self.pic_year.setChecked(bool(pic.get("year")))
        for b in (self.pic_size, self.pic_year, self.pic_off):
            b.blockSignals(False)
        if self.isVisible():
            self.place()

    def pick_pic(self):
        """최근 스티커 중에서 고르거나 파일에서 고른다."""
        m, w = QMenu(self), self.win
        for src in w.sticker_history[:12]:
            m.addAction(QIcon(QPixmap.fromImage(w.sticker_image(src)).scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation)), "",
                        lambda s=src: (w.set_day_pic(self.date, s), self.show_pic()))
        if not m.isEmpty():
            m.addSeparator()
        m.addAction("파일에서 고르기...", self.pic_from_file)
        m.setStyleSheet("QMenu { icon-size: 40px; }")
        m.exec(self.pic_button.mapToGlobal(QPoint(0, self.pic_button.height())))

    def pic_from_file(self):
        date = self.date
        path, _ = QFileDialog.getOpenFileName(self, "칸에 붙일 그림", "", IMAGES)
        saved = path and self.win.import_image(path, "stickers", 1400)
        if saved:
            saved = self.win.same_sticker(saved)
            self.win.remember_sticker(saved)
            self.win.set_day_pic(date, saved)
            self.show_pic()

    def pick_repeat(self, kind):
        self.repeat = kind
        for k, b in self.again:
            b.setChecked(k == kind)

    def refresh_suggest(self, text):
        if not self.isVisible():
            return
        clear(self.suggest)
        time, name = split_time(text)
        for word, cat in self.win.store.suggest(name):
            b = QPushButton(word, objectName="row")
            b.setIcon(dot_icon(self.win.t["cats"][cat] if cat >= 0 else None, self.win.t["ink"] if cat < 0 else None))
            b.setFixedHeight(28)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, w=word, c=cat, t=time: self.take(t, w, c))
            self.suggest.addWidget(b)
            b.show()
        self.place()

    def take(self, time, word, cat):
        QGuiApplication.inputMethod().reset()
        self.edit.pre = ""
        self.edit.setText(f"{time} {word}".strip())
        if cat >= 0:
            self.pick(cat)
        clear(self.suggest)
        self.edit.setFocus()
        self.place()

    def place(self):
        self.layout().invalidate()
        self.layout().activate()
        self.resize(self.width(), self.layout().totalSizeHint().height())
        from .view import PAD
        r, w = self.win.cell_rect(self.date), self.win
        if r is None:
            return
        x = r.right() + 4 if r.right() + 4 + self.width() <= w.bw else r.left() - 4 - self.width()
        y = min(r.top(), w.bh - self.height() - 6)
        self.move(int(PAD + max(4, x)), int(PAD + max(4, y)))

    def save(self):
        if not self.isVisible():
            return
        QGuiApplication.inputMethod().commit()
        text = self.edit.text()
        self.hide()
        time, name = split_time(text)
        if name:
            if self.event_id:
                self.win.store.edit(self.event_id, name=name, time=time, cat=self.cat)
            else:
                self.event_id = self.win.store.add(self.date.isoformat(), name, time, self.cat)
            self.win.store.set_repeat(self.event_id, self.repeat)
        self.win.redraw()

    def delete(self):
        self.hide()
        self.win.store.delete(self.event_id)
        self.win.redraw()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        e.accept()

    mouseDoubleClickEvent = mousePressEvent


class Switch(QAbstractButton):
    def __init__(self, text, on, t, changed):
        super().__init__(checkable=True, checked=on)
        self.setText(text)
        self.t = t
        self.setFixedHeight(26)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(changed)

    def sizeHint(self):
        return QSize(130, 26)

    def paintEvent(self, _):
        from .view import font
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font(13))
        p.setPen(QColor(self.t["ink"]))
        p.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        r = QRectF(self.width() - 36, 4, 36, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.t["strong"] if self.isChecked() else self.t["off"]))
        p.drawRoundedRect(r, 9, 9)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(r.right() - 9 if self.isChecked() else r.left() + 9, r.center().y()), 7, 7)


class Swatch(QAbstractButton):
    def __init__(self, colors, ring, clicked, height=34):
        super().__init__()
        self.colors, self.ring = colors, ring
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(clicked)

    def sizeHint(self):
        return QSize(60, self.height())

    def paintEvent(self, _):
        p = QPainter(self)
        n = len(self.colors)
        for i, c in enumerate(self.colors):
            p.fillRect(QRectF(self.width() * i / n, 0, self.width() / n + 1, self.height()), QColor(c))
        p.setPen(QPen(QColor(self.ring), 3 if n > 1 else 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))


class FontBox(QComboBox):
    """글꼴 고르기. 목록은 실제로 펼칠 때 채운다."""
    chosen = Signal(str)

    def __init__(self, now, ours):
        super().__init__()
        self.now, self.ours, self.filled = now, ours, False
        self.setFixedHeight(30)
        self.setMaxVisibleItems(14)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.addItem("SUIT (기본)", "")
        if now:
            self.addItem(now, now)
            self.setCurrentIndex(1)
        self.activated.connect(self.pick)

    def fill(self):
        if self.filled:
            return
        self.filled = True
        korean, rest = fontlist.get()
        now = self.currentData()
        self.clear()
        self.addItem("SUIT (기본)", "")
        for name in korean:
            if name not in self.ours:
                self.addItem(name, name)
        self.insertSeparator(self.count())
        for name in rest:
            if name not in self.ours:
                self.addItem(name, name)
        self.setCurrentIndex(max(0, self.findData(now)))

    def showPopup(self):
        self.fill()
        super().showPopup()

    def pick(self, i):
        self.chosen.emit(self.itemData(i) or "")


class SettingsMenu(QFrame):
    """V 버튼을 누르면 펼쳐지는 설정. 바깥을 누르면 닫힌다."""

    def __init__(self, win):
        super().__init__(win, Qt.Popup | Qt.FramelessWindowHint)
        self.win = win
        self.actions_ = {}  # main.py에서 채운다: import, autostart, quit
        self.setObjectName("panel")
        self.setFixedWidth(316)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(14, 14, 14, 14)
        self.box.setSpacing(11)
        self.corner = QPoint()
        self.closed_at, self.built = 0, None

    def open_at(self, corner):
        self.corner = corner
        if self.state() == self.built:
            self.settle()  # 바뀐 게 없으면 만들어둔 메뉴를 그대로 보여준다
        else:
            self.build()
        self.show()

    def state(self):
        w = self.win
        return repr((w.t, w.alpha, w.scale, w.store.get("font_family"), w.show_, w.adjusting, w.slides.auto, w.slides.seconds,
                     w.sticker_history, [s["src"] for s in w.stickers], w.store.get("autostart"), sorted(self.actions_)))

    def prepare(self):
        """켜고 나서 한가할 때 미리 만들어둔다."""
        if not self.isVisible():
            self.build()

    def showEvent(self, e):
        self.win.redraw()

    def hideEvent(self, e):
        self.closed_at = time.monotonic()
        self.win.redraw()

    def rebuild(self):
        self.build()

    def build(self):
        self.built = self.state()
        self.old = set(self.findChildren(QWidget, options=Qt.FindDirectChildrenOnly))
        clear(self.box)
        self.setStyleSheet(style(self.win.t))
        for part in (self.add_themes, self.add_colors, self.add_opacity, self.add_fonts, self.add_stickers, self.add_switches,
                     self.add_slides, self.add_buttons):
            try:  # 한 부분에 문제가 생겨도 나머지 메뉴는 떠야 한다
                part(self.win, self.win.t)
            except Exception:
                sys.excepthook(*sys.exc_info())
        hand(self)
        for w in self.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
            if self.box.indexOf(w) >= 0 or w not in self.old:
                w.show()  # 열려 있는 채로 다시 만들 때 높이가 바로 맞도록
        self.box.invalidate()
        self.box.activate()
        self.adjustSize()
        self.settle()

    def add_themes(self, w, t):
        row = QGridLayout()
        row.setHorizontalSpacing(6)
        row.setVerticalSpacing(3)
        for i, key in enumerate(theme.KEYS):
            one = theme.make(key, w.dark)
            on = key == w.theme_key and not w.own.get(w.mode(), {}).get("strong")
            row.addWidget(Swatch([one["strong"], one["weekend"]], t["ink"] if on else "transparent",
                                 lambda _=False, k=key: (w.set_theme(k), self.rebuild())), i // 4 * 2, i % 4)
            row.addWidget(QLabel(one["name"], alignment=Qt.AlignCenter), i // 4 * 2 + 1, i % 4)
        self.box.addLayout(row)

    def add_colors(self, w, t):
        row = QGridLayout()
        row.setHorizontalSpacing(6)
        row.setVerticalSpacing(3)
        for i, (part, name, now) in enumerate((("strong", "버튼·선", t["strong"]), ("cell", "평일 칸", t["cell"]),
                                               ("weekend", "주말 칸", t["weekend"]), ("ink", "글자", t["text"]))):
            row.addWidget(QLabel(name), 0, i)
            row.addWidget(Swatch([now], t["ink"], lambda _=False, p=part, c=now, n=name: self.color(p, c, n), 26), 1, i)
        self.box.addLayout(row)

    def add_opacity(self, w, t):
        row = QHBoxLayout()
        row.setSpacing(10)
        slider = QSlider(Qt.Horizontal, minimum=30, maximum=100, value=w.alpha[w.mode()])
        slider.valueChanged.connect(w.set_alpha)
        slider.valueChanged.connect(lambda _: w.store.set("alpha", w.alpha))
        row.addWidget(QLabel("진하기"))
        row.addWidget(slider, 1)
        self.box.addLayout(row)

    def add_fonts(self, w, t):
        row = QHBoxLayout()
        row.setSpacing(8)
        from .view import FAMILY, SUIT
        fonts = FontBox("" if FAMILY[500] in SUIT.values() else FAMILY[500], set(SUIT.values()))
        fonts.chosen.connect(lambda name: (w.set_font(family=name), self.setStyleSheet(style(w.t))))
        row.addWidget(QLabel("글꼴"))
        row.addWidget(fonts, 1)
        self.box.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(10)
        size = QSlider(Qt.Horizontal, minimum=70, maximum=180, singleStep=5, pageStep=10, value=round(w.scale * 100))
        shown = QLabel(f"{round(w.scale * 100)}%", alignment=Qt.AlignRight | Qt.AlignVCenter)
        shown.setFixedWidth(40)
        size.valueChanged.connect(lambda v: (w.set_font(scale=v), shown.setText(f"{v}%")))
        row.addWidget(QLabel("글자 크기"))
        row.addWidget(size, 1)
        row.addWidget(shown)
        self.box.addLayout(row)

    def add_stickers(self, w, t):
        """최근에 쓴 스티커들. 누르면 붙고, 붙어 있는 걸 누르면 떼진다."""
        grid = QGridLayout()
        grid.setSpacing(5)
        used, recent = {s["src"] for s in w.stickers}, w.sticker_history[:17]
        for i, src in enumerate(recent):
            b = QPushButton(objectName="sticker", checkable=True, checked=src in used,
                            toolTip="누르면 붙이기 / 떼기, 우클릭하면 목록에서 지우기")
            b.setFixedSize(43, 43)
            b.setIcon(QIcon(w.sticker_thumb(src)))
            b.setIconSize(QSize(35, 35))
            b.clicked.connect(lambda _=False, s=src: w.toggle_sticker(s))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, s=src, b=b: self.forget(s, b.mapToGlobal(pos)))
            grid.addWidget(b, i // 6, i % 6)
        plus = QPushButton("+", objectName="plus", toolTip="내 그림을 스티커로 붙이기")
        plus.setFixedSize(43, 43)
        plus.clicked.connect(self.new_sticker)
        grid.addWidget(plus, len(recent) // 6, len(recent) % 6)
        grid.setColumnStretch(6, 1)
        head = QHBoxLayout()
        head.addWidget(QLabel("스티커"), 1)
        lock = Switch("스티커 고정", w.sticker_lock, t, w.set_sticker_lock)
        lock.setToolTip("실수로 끌리지 않고, 클릭이 아래 날짜 칸으로 통과합니다")
        head.addWidget(lock)
        self.box.addLayout(head)
        self.box.addLayout(grid)

    def forget(self, src, pos):
        m = QMenu(self)
        m.addAction("목록에서 지우기", lambda: (self.win.forget_sticker(src), self.rebuild()))
        m.exec(pos)

    def add_switches(self, w, t):
        row = QGridLayout()
        row.setHorizontalSpacing(16)
        row.setVerticalSpacing(5)
        switches = [
            Switch("위치·크기 조정", w.adjusting, t, lambda on: (self.hide(), w.set_adjusting(on))),
            Switch("어둡게", w.dark, t, lambda on: (w.set_dark(on), self.rebuild())),
        ]
        for key, name in (("cover", "위쪽 그림"), ("lunar", "음력"), ("term", "24절기"), ("holiday", "공휴일"),
                          ("other", "앞뒤 달 날짜")):
            switches.append(Switch(name, w.show_[key], t, lambda on, k=key: w.set_show(k, on)))
        switches.append(Switch("그림 자동 넘기기", w.slides.auto, t, w.slides.set_auto))
        if "autostart" in self.actions_:
            switches.append(Switch("부팅 때 실행", w.store.get("autostart", False), t, self.actions_["autostart"]))
        for i, s in enumerate(switches):
            row.addWidget(s, i // 2, i % 2)
        self.box.addLayout(row)

    def add_slides(self, w, t):
        choices = [(5, "5초"), (10, "10초"), (30, "30초"), (60, "1분"), (300, "5분"), (600, "10분"), (3600, "1시간")]
        row = QHBoxLayout()
        row.setSpacing(8)
        every = QComboBox()
        every.setFixedHeight(30)
        every.addItems([name for _, name in choices])
        seconds = [n for n, _ in choices]
        every.setCurrentIndex(seconds.index(w.slides.seconds) if w.slides.seconds in seconds else 2)
        every.activated.connect(lambda i: w.slides.set_seconds(seconds[i]))
        row.addWidget(QLabel("그림 넘기는 간격"))
        row.addWidget(every, 1)
        self.box.addLayout(row)

    def add_buttons(self, w, t):
        row = QGridLayout()
        row.setSpacing(6)
        buttons = [("위쪽 그림 넣기", "", self.new_cover), ("위쪽 그림 관리", "", lambda: (self.hide(), w.manage_covers())),
                   ("일정 되돌리기", "", w.undo), ("분류 이름 바꾸기", "", lambda: (self.hide(), CatNames(w).exec()))]
        if "link" in self.actions_:
            buttons.append(("폰 연동", "", lambda: (self.hide(), self.actions_["link"]())))
        if "import" in self.actions_:
            buttons.append(("DesktopCal 일정 가져오기", "", lambda: (self.hide(), self.actions_["import"]())))
        if "icon" in self.actions_:
            buttons.append(("앱 아이콘 바꾸기", "", self.change_icon))
        if "about" in self.actions_:
            buttons.append(("프로그램 정보", "", lambda: (self.hide(), self.actions_["about"]())))
        if "quit" in self.actions_:
            buttons.append(("끄기", "", self.actions_["quit"]))
        for i, (name, kind, act) in enumerate(buttons):
            b = QPushButton(name, objectName=kind)
            b.setFixedHeight(34)
            b.clicked.connect(lambda _=False, a=act: a())
            last = i == len(buttons) - 1 and i % 2 == 0
            row.addWidget(b, i // 2, i % 2, 1, 2 if last else 1)
        self.box.addLayout(row)

    def change_icon(self):
        m = QMenu(self)
        m.addAction("내 그림으로 바꾸기", self.pick_icon)
        m.addAction("기본 아이콘으로", lambda: self.actions_["icon"](None))
        m.exec(QCursor.pos())

    def pick_icon(self):
        self.hide()
        path, _ = QFileDialog.getOpenFileName(None, "앱 아이콘으로 쓸 그림", "", ownicon.FILES)
        if path:
            self.actions_["icon"](path)

    def settle(self):
        screen = QGuiApplication.screenAt(self.corner) or QGuiApplication.primaryScreen()
        a = screen.availableGeometry()
        x = min(max(a.left(), self.corner.x() - self.width()), a.right() - self.width())
        y = min(self.corner.y() + 8, a.bottom() - self.height())
        self.move(x, max(a.top(), y))

    def color(self, part, now, name):
        self.hide()
        c = QColorDialog.getColor(QColor(now), None, f"{name} 색 고르기")
        if c.isValid():
            self.win.set_own(part, c.name())
        self.open_at(self.corner)

    def new_sticker(self):
        self.hide()
        paths, _ = QFileDialog.getOpenFileNames(None, "스티커로 붙일 그림 (여러 장 가능)", "", IMAGES)
        for path in paths:
            self.win.add_sticker_file(path)

    def new_cover(self):
        self.hide()
        paths, _ = QFileDialog.getOpenFileNames(None, "위쪽에 넣을 그림 (여러 장 가능)", "", IMAGES)
        if paths and self.win.add_covers(paths) == 1:
            self.win.edit_cover()


class About(QDialog):
    def __init__(self, update, css):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("프로그램 정보")
        self.setStyleSheet(css + "QPushButton { min-height: 32px; padding: 0 12px; }")
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 18, 22, 18)
        box.setSpacing(9)
        about.fill(box, update.name, update, lambda text: QLabel(text, wordWrap=True))
        self.setFixedWidth(430)
        hand(self)


class CatNames(QDialog):
    """분류 이름 바꾸기. 색과 순서는 그대로다."""

    def __init__(self, win):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.win, self.boxes = win, []
        self.setWindowTitle("분류 이름 바꾸기")
        self.setStyleSheet(style(win.t))
        grid = QGridLayout(self)
        grid.setContentsMargins(20, 18, 20, 18)
        grid.setVerticalSpacing(8)
        for i, name in enumerate(theme.CATS):
            dot = QLabel()
            dot.setPixmap(dot_icon(win.t["cats"][i]).pixmap(16, 16))
            box = QLineEdit(name, maxLength=8)
            box.setFixedHeight(32)
            grid.addWidget(dot, i, 0)
            grid.addWidget(box, i, 1, 1, 2)
            self.boxes.append(box)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        for col, (text, act, kind) in enumerate((("취소", self.reject, ""), ("적용", self.accept, "main"))):
            b = QPushButton(text, objectName=kind)
            b.setFixedHeight(34)
            b.setAutoDefault(kind == "main")
            b.clicked.connect(lambda _=False, a=act: a())
            grid.addWidget(b, 6, 1 + col)
        self.setFixedWidth(300)
        hand(self)

    def accept(self):
        names = [" ".join(b.text().split()) or old for b, old in zip(self.boxes, theme.CATS)]
        if names != theme.CATS:
            self.win.store.set_cats(names)
            self.win.rename_cats()
        super().accept()


class AdjustOverlay(QWidget):
    HANDLES = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
    CURSORS = [Qt.SizeFDiagCursor, Qt.SizeVerCursor, Qt.SizeBDiagCursor, Qt.SizeHorCursor] * 2

    def __init__(self, win):
        super().__init__(win)
        self.win, self.drag = win, None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    def handle_rects(self):
        s, w, h = 18, self.width() - 18, self.height() - 18
        return [QRectF((x + 1) / 2 * w, (y + 1) / 2 * h, s, s) for x, y in self.HANDLES]

    def cover_handle(self):
        """위쪽 그림 아래쪽의 높이 조절 손잡이."""
        return QRectF(self.width() / 2 - 48, self.win.cover_height() - 8, 96, 16)

    def bar(self):
        box = QRectF(0, 0, 390, 60)
        box.moveCenter(QRectF(self.rect()).center())
        return box, QRectF(box.right() - 214, box.y() + 12, 126, 36), QRectF(box.right() - 80, box.y() + 12, 68, 36)

    def paintEvent(self, _):
        from .view import font
        t, p = self.win.t, QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(53, 49, 58, 90))
        p.setPen(QPen(QColor(t["ink"]), 2))
        p.drawRect(self.rect().adjusted(1, 1, -1, -1))
        if self.win.slides.items and self.win.cover_height() >= 60:
            r = QRectF(self.width() / 2 - 130, self.win.cover_height() / 2 - 16, 260, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["paper"]))
            p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor(t["ink"]))
            p.setFont(font(13))
            p.drawText(r, Qt.AlignCenter, "여기를 끌면 그림의 보일 부분이 바뀝니다")
        if self.win.cover_height():
            r = self.cover_handle()
            p.setPen(QPen(QColor("#35313a"), 2))
            p.setBrush(QColor(t["strong"]))
            p.drawRoundedRect(r, 7, 7)
            p.setPen(QPen(QColor("#35313a"), 1.5))
            for dy in (-2, 2):
                p.drawLine(QPointF(r.center().x() - 12, r.center().y() + dy), QPointF(r.center().x() + 12, r.center().y() + dy))
        for r in self.handle_rects():
            p.setPen(QPen(QColor("#35313a"), 2))
            p.setBrush(QColor("#ffffff"))
            p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 3, 3)
        box, fill, done = self.bar()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["paper"]))
        p.drawRoundedRect(box, 10, 10)
        p.setBrush(QColor(t["soft"]))
        p.drawRoundedRect(fill, 8, 8)
        p.setBrush(QColor(t["strong"]))
        p.drawRoundedRect(done, 8, 8)
        p.setFont(font(15))
        p.setPen(QColor(t["ink"]))
        p.drawText(box.adjusted(18, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, f"{self.width()} × {self.height()}")
        p.setFont(font(13))
        p.drawText(fill, Qt.AlignCenter, "화면에 꽉 채우기")
        p.setPen(QColor(t["on_strong"]))
        p.setFont(font(14, 700))
        p.drawText(done, Qt.AlignCenter, "완료")

    def what(self, pos):
        box, fill, done = self.bar()
        if done.contains(pos):
            return "done"
        if fill.contains(pos):
            return "fill"
        for i, r in enumerate(self.handle_rects()):
            if r.adjusted(-4, -4, 4, 4).contains(pos):
                return i
        if self.win.cover_height() and self.cover_handle().adjusted(-6, -5, 6, 5).contains(pos):
            return "height"
        return "cover" if self.win.slides.items and pos.y() < self.win.cover_height() else "move"

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        kind = self.what(e.position())
        if kind == "done":
            self.win.set_adjusting(False)
        elif kind == "fill":
            self.win.set_body(self.win.screen_area())
        else:
            self.drag = (kind, e.globalPosition(), self.win.body(), 
                         self.win.cover_height() if kind == "height" else dict(self.win.slides.item or {}))

    def mouseMoveEvent(self, e):
        if not self.drag:
            k = self.what(e.position())
            self.setCursor(self.CURSORS[k] if isinstance(k, int) else
                           {"move": Qt.SizeAllCursor, "cover": Qt.OpenHandCursor, "height": Qt.SizeVerCursor}.get(k, Qt.PointingHandCursor))
            return
        kind, start, g, was = self.drag
        d = (e.globalPosition() - start).toPoint()
        if kind == "move":
            self.win.set_body(g.translated(d))
        elif kind == "cover":
            self.win.slides.pan(d, was)
        elif kind == "height":
            self.win.set_cover_height(was + d.y())
            self.update()
        else:
            x, y = self.HANDLES[kind]
            from .view import MIN_H as mh, MIN_W as mw
            left, top, right, bottom = g.x(), g.y(), g.x() + g.width(), g.y() + g.height()
            if x == 1:
                right = max(left + mw, right + d.x())
            if x == -1:
                left = min(right - mw, left + d.x())
            if y == 1:
                bottom = max(top + mh, bottom + d.y())
            if y == -1:
                top = min(bottom - mh, top + d.y())
            self.win.set_body(QRect(left, top, right - left, bottom - top))

    def mouseReleaseEvent(self, e):
        self.drag = None

    def mouseDoubleClickEvent(self, e):
        self.mousePressEvent(e)

    def keyPressEvent(self, e):
        step = {Qt.Key_Left: (-10, 0), Qt.Key_Right: (10, 0), Qt.Key_Up: (0, -10), Qt.Key_Down: (0, 10)}.get(e.key())
        if step:
            self.win.move(self.win.pos() + QPoint(*step))
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            self.win.set_adjusting(False)
