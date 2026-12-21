"""PC 앱의 연동 담당: 뒤에서 주고받고, 결과는 화면 쪽에서 반영한다."""
import datetime as dt
import shutil
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import sync

EVERY = 20  # 초. 폰에서 바꾼 것을 확인하는 간격


class Link(QObject):
    finished = Signal(object, object, int)  # 결과, 오류, 몇 번째 연결인지
    changed = Signal()

    def __init__(self, win, store):
        super().__init__()
        self.win, self.store = win, store
        self.client, self.busy, self.again, self.round = None, False, False, 0
        self.error, self.last = None, None
        self.key_path = store.folder / "firebase-key.json"
        self.finished.connect(self.done)
        self.soon = QTimer(singleShot=True, interval=1500, timeout=self.run)
        self.timer = QTimer(interval=EVERY * 1000, timeout=self.run)
        store.on_change = lambda: self.client and self.soon.start()
        if self.key_path.exists():
            try:
                self.start(sync.read_key(self.key_path))
            except sync.SyncError as e:
                self.error = str(e)

    @property
    def on(self):
        return self.client is not None

    def start(self, key):
        self.client = sync.Client(key)
        self.round += 1
        self.busy = False
        self.timer.start()
        QTimer.singleShot(300, self.run)

    def use(self, path):
        """사용자가 고른 키 파일로 연결한다. 키는 앱 폴더에 복사해둔다."""
        key = sync.read_key(path)
        if key["project_id"] != self.store.get("sync_project"):
            self.store.reset_sync()
            self.store.set("sync_project", key["project_id"])
        if self.key_path != Path(path):
            shutil.copyfile(path, self.key_path)
        self.error, self.last = None, None
        self.start(key)
        self.changed.emit()

    def stop(self):
        self.timer.stop()
        self.soon.stop()
        self.client, self.error, self.last, self.busy = None, None, None, False
        self.round += 1
        self.key_path.unlink(missing_ok=True)
        self.changed.emit()

    def run(self):
        if not self.client:
            return
        if self.busy:
            self.again = True
            return
        self.busy = True
        self.changed.emit()
        args = self.client, self.store.dirty_rows(), self.store.get("sync_cursor"), self.round
        threading.Thread(target=self.work, args=args, daemon=True).start()

    def work(self, client, dirty, cursor, number):
        try:
            self.finished.emit(sync.exchange(client, dirty, cursor), None, number)
        except Exception as e:
            self.finished.emit(None, e, number)

    def done(self, result, error, number):
        if number != self.round:
            return  # 그 사이 연결을 끊었거나 바꿨다
        self.busy = False
        if error:
            before = self.error
            self.error = str(error) if isinstance(error, sync.SyncError) else "알 수 없는 문제로 동기화하지 못했습니다."
            if not getattr(error, "offline", False) and before != self.error:  # 같은 오류는 한 번만 기록
                note = RuntimeError(f"{error} {getattr(error, 'detail', '')}")
                sys.excepthook(RuntimeError, note, error.__traceback__)
        else:
            self.error, self.last = None, dt.datetime.now()
            if self.store.apply_sync(*result):
                self.win.rename_cats()
        self.changed.emit()
        if self.again:
            self.again = False
            self.soon.start()

    def status(self):
        if not self.on:
            return self.error or "아직 연결하지 않았습니다."
        if self.error:
            return self.error
        if self.last:
            return f"{self.last:%H:%M}에 동기화했습니다."
        return "연결하는 중입니다..."


class LinkDialog(QDialog):
    def __init__(self, link, css):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.link = link
        self.setWindowTitle("폰 연동")
        self.setStyleSheet(css)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(14)
        self.status = QLabel(objectName="title", wordWrap=True)
        self.help = QLabel(wordWrap=True)
        box.addWidget(self.status)
        box.addWidget(self.help)
        row = QHBoxLayout()
        self.pick = self.push("키 파일 고르기", self.choose)
        self.now = self.push("지금 동기화", link.run)
        self.cut = self.push("연동 끊기", link.stop)
        for b in (self.pick, self.now, self.cut):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.push("닫기", self.accept, "main"))
        box.addLayout(row)
        self.setFixedWidth(480)
        from .panels import hand
        hand(self)
        link.changed.connect(self.refresh)
        self.refresh()

    def push(self, name, act, kind=""):
        b = QPushButton(name, objectName=kind)
        b.setMinimumSize(96, 34)
        b.setAutoDefault(False)
        b.clicked.connect(lambda: act())
        return b

    def refresh(self):
        on = self.link.on
        self.status.setText(self.link.status())
        self.help.setText("일정을 바꾸면 바로 올라가고, 다른 기기에서 바꾼 것은 20초 안에 들어옵니다.\n"
                          "연동을 끊어도 이 PC의 일정은 그대로 남습니다." if on else
                          "Firebase의 프로젝트 설정 → 서비스 계정 → '새 비공개 키 생성'으로 받은 .json 파일을 골라주세요.\n"
                          "이 파일이 있으면 누구나 일정을 볼 수 있으니 다른 사람에게 보내지 마세요.")
        self.now.setVisible(on)
        self.cut.setVisible(on)
        self.pick.setText("키 파일 바꾸기" if on else "키 파일 고르기")
        self.adjustSize()

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Firebase 키 파일", "", "Firebase 키 (*.json)")
        if path:
            try:
                self.link.use(path)
            except sync.SyncError as e:
                self.link.error = str(e) if not self.link.on else self.link.error
                self.status.setText(str(e))
