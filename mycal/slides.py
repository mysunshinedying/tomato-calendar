"""위쪽 그림 여러 장: 보여줄 크기로 미리 만들어두고 옆으로 밀며 넘긴다."""
import json
from collections import OrderedDict

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRect, QRectF, QRunnable, Qt, QThreadPool, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap

from . import cover


def visible_part(size, edit, focus, ratio):
    """그림(회전·반전까지 끝난 크기)에서 실제로 보일 네모. ratio = 달력 위쪽 칸의 폭/높이."""
    w, h = size
    crop = (edit or {}).get("crop")
    x, y, cw, ch = [v * s for v, s in zip(crop, (w, h, w, h))] if crop else (0, 0, w, h)
    if crop and not edit.get("lock", True):  # 자유롭게 자른 그림: 자른 범위 안에서만 맞춘다
        nw, nh = (ch * ratio, ch) if cw / ch > ratio else (cw, cw / ratio)
        return QRectF(x + (cw - nw) * focus[0], y + (ch - nh) * focus[1], nw, nh)
    # 비율에 맞춰 자른 그림: 칸 높이가 달라지면 가운데를 지키면서 보이는 범위를 늘리거나 줄인다
    nw = min(cw, w, h * ratio)
    nh = nw / ratio
    cx, cy = x + cw / 2, y + ch / 2
    return QRectF(min(w - nw, max(0, cx - nw / 2)), min(h - nh, max(0, cy - nh / 2)), nw, nh)


def render(image, item, w, h, smooth=True):
    r = visible_part((image.width(), image.height()), item.get("edit"), item.get("focus", [0.5, 0.5]), w / h)
    part = image.copy(QRect(round(r.x()), round(r.y()), max(1, round(r.width())), max(1, round(r.height()))))
    return part.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation if smooth else Qt.FastTransformation)


def full(item):
    return cover.turned(QImage(item["path"]), {**cover.EMPTY, **(item.get("edit") or {})})


class Signals(QObject):
    done = Signal(object, QImage)


class Job(QRunnable):
    def __init__(self, key, item, w, h, signals):
        super().__init__()
        self.args, self.key, self.signals = (item, w, h), key, signals

    def run(self):
        item, w, h = self.args
        try:
            image = full(item)
            self.signals.done.emit(self.key, render(image, item, w, h) if not image.isNull() else QImage())
        except Exception:
            pass


class Slides:
    def __init__(self, win, store):
        self.win, self.store = win, store
        items = store.get("covers")
        if items is None:  # 그림을 한 장만 쓰던 이전 버전의 설정을 옮긴다
            old = store.get("cover")
            items = [{"path": old, "edit": store.get("cover_edit"), "focus": store.get("cover_focus", [0.5, 0.5])}] if old else []
            store.set("covers", items)
        self.items = [i for i in items if not QImage(i["path"]).isNull()] if len(items) < 2 else items
        self.index, self.before, self.way = 0, 0, 1
        self.cache, self.waiting, self.big = OrderedDict(), set(), OrderedDict()
        self.signals = Signals()
        self.signals.done.connect(self.arrived)
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.anim = QVariantAnimation(startValue=0.0, endValue=1.0, duration=520)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(lambda _: self.repaint())
        self.anim.finished.connect(self.settled)
        self.timer = QTimer(timeout=self.auto_step)
        self.apply_auto()

    # ── 상태 ──
    @property
    def item(self):
        return self.items[self.index] if self.items else None

    @property
    def auto(self):
        return self.store.get("slide_auto", True)

    @property
    def seconds(self):
        return self.store.get("slide_seconds", 30)

    def set_auto(self, on):
        self.store.set("slide_auto", on)
        self.apply_auto()

    def set_seconds(self, n):
        self.store.set("slide_seconds", n)
        self.apply_auto()

    def apply_auto(self):
        self.timer.stop()
        if self.auto and len(self.items) > 1:
            self.timer.start(self.seconds * 1000)

    def save(self):
        self.store.set("covers", self.items)
        self.index = min(self.index, max(0, len(self.items) - 1))
        self.apply_auto()
        self.preload()
        self.win.redraw()

    # ── 그림 준비 ──
    def size(self):
        dpr = self.win.devicePixelRatioF()
        return max(1, round(self.win.bw * dpr)), max(1, round(self.win.cover_height() * dpr))

    def key(self, i):
        item = self.items[i]
        return item["path"], json.dumps([item.get("edit"), item.get("focus")]), *self.size()

    def pixmap(self, i, quick=False):
        key = self.key(i)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        image = self.big_image(i)
        if image.isNull():
            return QPixmap()
        pix = QPixmap.fromImage(render(image, self.items[i], key[2], key[3], not quick))
        if not quick:
            self.keep(key, pix)
        return pix

    def big_image(self, i):
        item = self.items[i]
        edit = {k: v for k, v in (item.get("edit") or {}).items() if k not in ("crop", "lock")}
        key = item["path"], json.dumps(edit, sort_keys=True)
        if key not in self.big:
            self.big[key] = full(item)
            while len(self.big) > 1:
                self.big.popitem(last=False)
        return self.big[key]

    def keep(self, key, pix):
        self.cache[key] = pix
        while len(self.cache) > 5:
            self.cache.popitem(last=False)

    def preload(self):
        """앞뒤 그림을 뒤에서 미리 만들어둔다. 넘길 때 버벅이지 않는다."""
        if len(self.items) < 2 or not self.win.cover_height():
            return
        for i in {(self.index + 1) % len(self.items), (self.index - 1) % len(self.items)}:
            key = self.key(i)
            if key not in self.cache and key not in self.waiting:
                self.waiting.add(key)
                self.pool.start(Job(key, dict(self.items[i]), key[2], key[3], self.signals))

    def arrived(self, key, image):
        self.waiting.discard(key)
        if not image.isNull():
            self.keep(key, QPixmap.fromImage(image))

    # ── 넘기기 ──
    def go(self, step):
        n = len(self.items)
        if n < 2:
            return
        self.anim.stop()
        self.before, self.index, self.way = self.index, (self.index + step) % n, 1 if step > 0 else -1
        self.pixmap(self.index)
        self.anim.start()
        self.apply_auto()

    def auto_step(self):
        w = self.win
        if w.isVisible() and not w.adjusting and not w.sizing and w.cover_height() and not w.busy:
            self.go(1)

    def settled(self):
        self.repaint()
        self.preload()

    def repaint(self):
        self.win.update(self.win.cover_area())

    # ── 그리기 ──
    def paint(self, p, r, hover):
        p.save()
        p.setClipRect(r)
        whole = lambda pix: QRectF(pix.rect())
        now = self.pixmap(self.index, quick=self.win.adjusting or self.win.sizing)
        if self.anim.state() == QVariantAnimation.Running:
            v = self.anim.currentValue() or 0.0
            old = self.pixmap(self.before)
            p.drawPixmap(r.translated(-self.way * v * r.width(), 0), old, whole(old))
            p.drawPixmap(r.translated(self.way * (1 - v) * r.width(), 0), now, whole(now))
        else:
            p.drawPixmap(r, now, whole(now))
        if hover and len(self.items) > 1:
            p.setRenderHint(QPainter.Antialiasing)
            for side, spot in zip((-1, 1), self.arrows(r)):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 215))
                p.drawEllipse(spot)
                c = spot.center()
                path = QPainterPath(QPointF(c.x() - side * 2.5, c.y() - 5))
                path.lineTo(c.x() + side * 2.5, c.y())
                path.lineTo(c.x() - side * 2.5, c.y() + 5)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor("#35313a"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)
            n = len(self.items)
            if n <= 20:
                p.setPen(QPen(QColor(53, 49, 58, 120), 1))
                for i in range(n):
                    p.setBrush(QColor("#ffffff") if i == self.index else QColor(255, 255, 255, 110))
                    p.drawEllipse(QPointF(r.center().x() + (i - (n - 1) / 2) * 14, r.bottom() - 11), 3.6, 3.6)
        p.restore()

    @staticmethod
    def arrows(r):
        s = 30
        y = r.center().y() - s / 2
        return QRectF(r.left() + 12, y, s, s), QRectF(r.right() - 12 - s, y, s, s)

    # ── 보일 부분 옮기기 ──
    def pan(self, d, was):
        """달력에서 그림을 직접 끌어 보일 부분을 바꾼다. was = 끌기 시작할 때의 설정."""
        i, item = self.big_image(self.index), self.item
        w, h = self.size()
        size, dpr = (i.width(), i.height()), self.win.devicePixelRatioF()
        edit, focus = was.get("edit"), was.get("focus", [0.5, 0.5])
        r = visible_part(size, edit, focus, w / h)
        k = r.width() / w * dpr
        if edit and edit.get("crop") and not edit.get("lock", True):
            c = edit["crop"]
            spare = c[2] * size[0] - r.width(), c[3] * size[1] - r.height()
            item["focus"] = [min(1, max(0, f - m * k / s)) if s > 1 else f
                             for f, m, s in zip(focus, (d.x(), d.y()), spare)]
        else:
            x = min(size[0] - r.width(), max(0, r.x() - d.x() * k))
            y = min(size[1] - r.height(), max(0, r.y() - d.y() * k))
            item["edit"] = {**cover.EMPTY, **(edit or {}), "lock": True,
                            "crop": [x / size[0], y / size[1], r.width() / size[0], r.height() / size[1]]}
        self.repaint()
