"""위쪽 그림 편집: 회전, 기울기, 반전, 자르기. 원본은 그대로 두고 편집값만 저장한다."""
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

EMPTY = {"turn": 0, "tilt": 0, "flip_h": False, "flip_v": False, "crop": None, "lock": True}


def turned(image, edit):
    """회전·반전·기울기까지 적용한 그림. 기울이면 빈 모서리가 안 생기게 살짝 확대한다."""
    m = QTransform().rotate(90 * edit["turn"]).scale(-1 if edit["flip_h"] else 1, -1 if edit["flip_v"] else 1)
    image = image.transformed(m) if not m.isIdentity() else image
    if not edit["tilt"]:
        return image
    w, h, a = image.width(), image.height(), math.radians(abs(edit["tilt"]))
    k = math.cos(a) + math.sin(a) * max(w / h, h / w)
    out = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.translate(w / 2, h / 2)
    p.rotate(edit["tilt"])
    p.scale(k, k)
    p.drawImage(QPointF(-w / 2, -h / 2), image)
    p.end()
    return out


def hand(dialog):
    from .panels import hand as apply
    apply(dialog)


class CropArea(QWidget):
    HANDLES = [(0, 0), (.5, 0), (1, 0), (1, .5), (1, 1), (.5, 1), (0, 1), (0, .5)]

    def __init__(self, dialog):
        super().__init__()
        self.d, self.grab_ = dialog, None
        self.setMinimumSize(560, 380)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)

    def area(self):
        i = self.d.shown
        k = min((self.width() - 24) / i.width(), (self.height() - 24) / i.height())
        r = QRectF(0, 0, i.width() * k, i.height() * k)
        r.moveCenter(QRectF(self.rect()).center())
        return r

    def crop_rect(self):
        a, c = self.area(), self.d.crop
        return QRectF(a.x() + c[0] * a.width(), a.y() + c[1] * a.height(), c[2] * a.width(), c[3] * a.height())

    def handles(self):
        r = self.crop_rect()
        return [QRectF(r.x() + x * r.width() - 7, r.y() + y * r.height() - 7, 14, 14) for x, y in self.HANDLES]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#1b1a1d"))
        a, r = self.area(), self.crop_rect()
        p.drawImage(a, self.d.shown)
        shade = QColor(0, 0, 0, 150)
        p.fillRect(QRectF(a.left(), a.top(), a.width(), r.top() - a.top()), shade)
        p.fillRect(QRectF(a.left(), r.bottom(), a.width(), a.bottom() - r.bottom()), shade)
        p.fillRect(QRectF(a.left(), r.top(), r.left() - a.left(), r.height()), shade)
        p.fillRect(QRectF(r.right(), r.top(), a.right() - r.right(), r.height()), shade)
        p.setPen(QPen(QColor(255, 255, 255, 90), 1))
        for i in (1, 2):
            p.drawLine(QPointF(r.x() + r.width() * i / 3, r.y()), QPointF(r.x() + r.width() * i / 3, r.bottom()))
            p.drawLine(QPointF(r.x(), r.y() + r.height() * i / 3), QPointF(r.right(), r.y() + r.height() * i / 3))
        p.setPen(QPen(QColor("#ffffff"), 2))
        p.drawRect(r)
        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(QColor("#35313a"), 1))
        for h in self.handles():
            p.drawRect(h.adjusted(2, 2, -2, -2))

    def what(self, pos):
        for i, h in enumerate(self.handles()):
            if h.adjusted(-4, -4, 4, 4).contains(pos):
                return i
        return "move" if self.crop_rect().contains(pos) else None

    def mousePressEvent(self, e):
        k = self.what(e.position())
        if k is not None:
            self.grab_ = (k, e.position(), list(self.d.crop))

    def mouseReleaseEvent(self, e):
        self.grab_ = None

    def mouseMoveEvent(self, e):
        if not self.grab_:
            k = self.what(e.position())
            cursors = [Qt.SizeFDiagCursor, Qt.SizeVerCursor, Qt.SizeBDiagCursor, Qt.SizeHorCursor] * 2
            self.setCursor(cursors[k] if isinstance(k, int) else Qt.SizeAllCursor if k else Qt.ArrowCursor)
            return
        kind, start, (x, y, w, h) = self.grab_
        a = self.area()
        dx, dy = (e.position().x() - start.x()) / a.width(), (e.position().y() - start.y()) / a.height()
        if kind == "move":
            self.d.crop = [min(1 - w, max(0, x + dx)), min(1 - h, max(0, y + dy)), w, h]
        else:
            self.d.crop = self.resized(self.HANDLES[kind], x, y, w, h, dx, dy)
        self.d.preview.update()
        self.update()

    def resized(self, handle, x, y, w, h, dx, dy):
        hx, hy = handle
        l, t, r, b, small = x, y, x + w, y + h, 0.04
        if hx == 0:
            l = min(r - small, max(0, l + dx))
        if hx == 1:
            r = max(l + small, min(1, r + dx))
        if hy == 0:
            t = min(b - small, max(0, t + dy))
        if hy == 1:
            b = max(t + small, min(1, b + dy))
        if not self.d.lock.isChecked():
            return [l, t, r - l, b - t]
        ratio = self.d.unit_ratio()  # 칸 비율을 유지: 폭/높이 (0~1 단위)
        nw = (b - t) * ratio if hx == .5 else r - l
        ax = x + w if hx == 0 else x if hx == 1 else x + w / 2     # 고정되는 쪽
        ay = y + h if hy == 0 else y if hy == 1 else y + h / 2
        room_x = ax if hx == 0 else 1 - ax if hx == 1 else 2 * min(ax, 1 - ax)
        room_y = ay if hy == 0 else 1 - ay if hy == 1 else 2 * min(ay, 1 - ay)
        nw = max(small, min(nw, room_x, room_y * ratio))
        nh = nw / ratio
        return [ax - nw * (1 - hx), ay - nh * (1 - hy), nw, nh]


class Preview(QWidget):
    """달력 위쪽에 실제로 보일 모습."""

    def __init__(self, dialog):
        super().__init__()
        self.d = dialog
        self.setFixedHeight(84)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        ratio = self.d.ratio
        w = min(self.width(), self.height() * ratio)
        r = QRectF((self.width() - w) / 2, (self.height() - w / ratio) / 2, w, w / ratio)
        i, c = self.d.shown, self.d.crop
        src = QRectF(c[0] * i.width(), c[1] * i.height(), c[2] * i.width(), c[3] * i.height())
        if src.width() / src.height() > ratio:
            cut = src.width() - src.height() * ratio
            src.adjust(cut / 2, 0, -cut / 2, 0)
        else:
            cut = src.height() - src.width() / ratio
            src.adjust(0, cut / 2, 0, -cut / 2)
        p.drawImage(r, i, src)


class CoverEditor(QDialog):
    def __init__(self, image, edit, ratio, css):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("위쪽 그림 편집")
        self.setObjectName("dialog")
        self.setStyleSheet(css)
        # 편집 화면에서는 줄인 그림으로 빠르게 보여준다
        big = max(image.width(), image.height()) > 1300
        self.source = image.scaled(1300, 1300, Qt.KeepAspectRatio, Qt.SmoothTransformation) if big else image
        self.ratio, self.edit = ratio, {**EMPTY, **(edit or {})}
        self.shown = turned(self.source, self.edit)
        self.lock = QCheckBox("달력 위쪽 비율에 맞추기", checked=True)
        self.lock.setChecked(bool(self.edit["lock"]))
        self.crop = self.start_crop()
        self.lock.toggled.connect(lambda on: on and self.reset_crop())

        box = QVBoxLayout(self)
        box.setSpacing(10)
        self.area = CropArea(self)
        box.addWidget(self.area, 1)
        box.addWidget(QLabel("미리보기"))
        self.preview = Preview(self)
        box.addWidget(self.preview)
        row = QGridLayout()
        for i, (name, act) in enumerate((("왼쪽으로 회전", lambda: self.turn(-1)), ("오른쪽으로 회전", lambda: self.turn(1)),
                                         ("좌우 반전", lambda: self.flip("flip_h")), ("상하 반전", lambda: self.flip("flip_v")))):
            row.addWidget(self.push(name, act), 0, i)
        box.addLayout(row)
        row = QHBoxLayout()
        self.tilt = QSlider(Qt.Horizontal, minimum=-45, maximum=45, value=self.edit["tilt"])
        self.tilt_text = QLabel(f"{self.edit['tilt']}°")
        self.tilt_text.setFixedWidth(36)
        self.tilt.valueChanged.connect(self.set_tilt)
        row.addWidget(QLabel("기울기"))
        row.addWidget(self.tilt, 1)
        row.addWidget(self.tilt_text)
        row.addSpacing(12)
        row.addWidget(self.lock)
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self.push("처음으로", self.restart))
        row.addStretch(1)
        row.addWidget(self.push("취소", self.reject))
        row.addWidget(self.push("적용", self.accept, "main"))
        box.addLayout(row)
        self.resize(760, 700)
        hand(self)

    def push(self, name, act, kind=""):
        b = QPushButton(name, objectName=kind)
        b.setMinimumSize(96, 34)
        b.setAutoDefault(False)
        b.clicked.connect(lambda: act())
        return b

    def unit_ratio(self):
        return self.ratio * self.shown.height() / self.shown.width()

    def start_crop(self):
        if not self.edit["crop"]:
            return self.best_crop()
        if not self.lock.isChecked():
            return list(self.edit["crop"])
        from .slides import visible_part  # 달력에서 지금 보이는 범위 그대로 시작한다
        w, h = self.shown.width(), self.shown.height()
        r = visible_part((w, h), self.edit, [0.5, 0.5], self.ratio)
        return [r.x() / w, r.y() / h, r.width() / w, r.height() / h]

    def best_crop(self):
        k = self.unit_ratio()
        w, h = (1, 1 / k) if k >= 1 else (k, 1)
        return [(1 - w) / 2, (1 - h) / 2, w, h]

    def refresh(self):
        self.shown = turned(self.source, self.edit)
        self.area.update()
        self.preview.update()

    def reset_crop(self):
        self.crop = self.best_crop() if self.lock.isChecked() else [0, 0, 1, 1]
        self.area.update()
        self.preview.update()

    def turn(self, step):
        # 회전은 반전보다 나중에 보이도록: 한 축만 뒤집힌 상태에서도 보이는 방향대로 돈다
        self.edit["turn"] = (self.edit["turn"] + step) % 4
        self.refresh()
        self.reset_crop()

    def flip(self, axis):
        seen = axis if self.edit["turn"] % 2 == 0 else {"flip_h": "flip_v", "flip_v": "flip_h"}[axis]
        self.edit[seen] = not self.edit[seen]
        self.edit["tilt"] = -self.edit["tilt"]
        self.tilt.blockSignals(True)
        self.tilt.setValue(self.edit["tilt"])
        self.tilt.blockSignals(False)
        self.tilt_text.setText(f"{self.edit['tilt']}°")
        x, y, w, h = self.crop
        self.crop = [1 - x - w, y, w, h] if axis == "flip_h" else [x, 1 - y - h, w, h]
        self.refresh()

    def set_tilt(self, v):
        self.edit["tilt"] = v
        self.tilt_text.setText(f"{v}°")
        self.refresh()

    def restart(self):
        self.edit = dict(EMPTY)
        self.tilt.setValue(0)
        self.refresh()
        self.lock.setChecked(True)
        self.reset_crop()

    def result_edit(self):
        return {**self.edit, "crop": [round(v, 6) for v in self.crop], "lock": self.lock.isChecked()}


class CoverManager(QDialog):
    """위쪽 그림 여러 장을 넣고, 빼고, 순서를 바꾸는 창. 끌어서도 순서를 바꿀 수 있다."""

    def __init__(self, win, css, filters):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.win, self.filters = win, filters
        self.setWindowTitle("위쪽 그림 관리")
        self.setStyleSheet(css)
        box = QVBoxLayout(self)
        box.setSpacing(10)
        box.addWidget(QLabel("위에서부터 차례로 넘어갑니다. 끌어서 순서를 바꿀 수 있습니다."))
        self.list = QListWidget()
        self.list.setIconSize(QSize(320, 60))
        self.list.setSpacing(3)
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.model().rowsMoved.connect(lambda *_: self.reorder())
        self.list.itemDoubleClicked.connect(lambda _: self.edit())
        box.addWidget(self.list, 1)
        row = QHBoxLayout()
        for name, act in (("넣기", self.add), ("편집", self.edit), ("빼기", self.remove), ("위로", lambda: self.shift(-1)),
                          ("아래로", lambda: self.shift(1))):
            row.addWidget(self.push(name, act))
        row.addStretch(1)
        row.addWidget(self.push("닫기", self.accept, "main"))
        box.addLayout(row)
        self.resize(560, 460)
        hand(self)
        self.fill(self.win.slides.index)

    def push(self, name, act, kind=""):
        b = QPushButton(name, objectName=kind)
        b.setMinimumSize(68, 34)
        b.setAutoDefault(False)
        b.clicked.connect(lambda: act())
        return b

    def fill(self, row=0):
        from .slides import full, render
        self.list.clear()
        ratio = self.win.bw / max(1, self.win.cover_height() or 100)
        w = min(320, round(60 * ratio))
        for n, item in enumerate(self.win.slides.items):
            image = full(item)
            icon = QIcon() if image.isNull() else QIcon(QPixmap.fromImage(render(image, item, w, max(1, round(w / ratio)))))
            entry = QListWidgetItem(icon, f"{n + 1}번째" if not image.isNull() else "그림 파일을 찾을 수 없음")
            entry.setData(Qt.UserRole, n)
            self.list.addItem(entry)
        self.list.setCurrentRow(min(row, self.list.count() - 1))

    def reorder(self):
        s = self.win.slides
        order = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]
        if sorted(order) == list(range(len(s.items))):
            s.items = [s.items[i] for i in order]
            s.save()
            for i in range(self.list.count()):
                self.list.item(i).setData(Qt.UserRole, i)
                self.list.item(i).setText(f"{i + 1}번째")

    def shift(self, step):
        s, a = self.win.slides, self.list.currentRow()
        b = a + step
        if a >= 0 and 0 <= b < len(s.items):
            s.items[a], s.items[b] = s.items[b], s.items[a]
            s.save()
            self.fill(b)

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "위쪽에 넣을 그림 (여러 장 가능)", "", self.filters)
        if paths and self.win.add_covers(paths):
            self.fill(self.list.count())

    def edit(self):
        row = self.list.currentRow()
        if row >= 0:
            self.win.edit_cover(row)
            self.fill(row)

    def remove(self):
        row = self.list.currentRow()
        if row >= 0:
            self.win.remove_cover(row)
            self.fill(row)
