"""공휴일 갱신. 임시공휴일이나 법이 바뀌면 저장소의 holidays.json이 고쳐지고, 앱은 하루 한 번 그것만 받아온다."""
import json
import re
import ssl
import threading
import time
import urllib.request

from PySide6.QtCore import QObject, QTimer, Signal

URL = "https://raw.githubusercontent.com/{}/main/holidays.json"
FILE = "holidays.json"


def valid(data):
    """받은 내용이 공휴일 목록 모양인지. 아니면 쓰지 않는다."""
    try:
        first, last = (int(y) for y in data["years"])
        days = data["days"]
        return 1900 < first <= last < 2200 and isinstance(days, dict) and len(days) < 5000 and all(
            re.fullmatch(r"\d{8}", k) and isinstance(v, str) and len(v) <= 20 for k, v in days.items())
    except (KeyError, TypeError, ValueError):
        return False


def apply(days, data):
    """들어 있는 해의 공휴일을 받은 목록으로 바꾼다. 음력과 절기는 그대로 둔다."""
    first, last = (int(y) for y in data["years"])
    for key, value in days.items():
        if first <= int(key[:4]) <= last:
            value[2] = data["days"].get(key, "")


class Holidays(QObject):
    changed = Signal()
    arrived = Signal(object)

    def __init__(self, folder, days, repo):
        super().__init__()
        self.path, self.days, self.repo = folder / FILE, days, repo
        self.arrived.connect(self.take)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if valid(data):
                apply(days, data)
        except (OSError, ValueError):
            pass
        if repo:
            self.timer = QTimer(self, interval=6 * 3600 * 1000, timeout=self.fetch)
            self.timer.start()
            QTimer.singleShot(30000, self.fetch)

    def fetch(self):
        if self.path.exists() and time.time() - self.path.stat().st_mtime < 20 * 3600:
            return

        def work():
            try:
                request = urllib.request.Request(URL.format(self.repo), headers={"User-Agent": "holiday-check"})
                with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context()) as r:
                    data = json.loads(r.read(1 << 20).decode("utf-8"))
                if valid(data):
                    self.arrived.emit(data)
            except Exception:
                pass  # 인터넷이 없으면 다음에 다시 본다

        threading.Thread(target=work, daemon=True).start()

    def take(self, data):
        old = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else None
        self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        if data != old:
            apply(self.days, data)
            self.changed.emit()
