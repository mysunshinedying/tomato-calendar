"""새 버전 확인. GitHub의 최신 배포(Release)를 보고, 사용자가 원할 때만 받아서 설치한다."""
import hashlib
import json
import os
import re
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QMessageBox, QProgressDialog

HERE = Path(__file__).resolve().parent
API = "https://api.github.com/repos/{}/releases/latest"
SAFE = ("https://github.com/", "https://api.github.com/")


def about():
    try:
        return json.loads((HERE / "data" / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": "개발용", "repo": ""}


def number(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def read_release(data, now):
    """배포 정보에서 설치 파일을 찾는다. 지금보다 새것이 아니면 None."""
    version = str(data.get("tag_name", "")).lstrip("vV")
    if not number(version) or number(version) <= number(now):
        return None
    for a in data.get("assets", []):
        digest = str(a.get("digest") or "")
        if re.search(r"setup.*\.exe$", a.get("name", ""), re.I) and digest.startswith("sha256:") and \
                a.get("browser_download_url", "").startswith(SAFE):
            return {"version": version, "notes": str(data.get("body") or "").strip()[:800], "url": a["browser_download_url"],
                    "sha": digest[7:].lower(), "size": int(a.get("size") or 0)}
    return None


def on_top(box):
    """프로그램 정보·설정 창이 항상 위에 떠 있어도 그보다 위에 뜨게 한다."""
    box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    QTimer.singleShot(0, lambda: (box.raise_(), box.activateWindow()))


class Updater(QObject):
    checked = Signal(object, str, bool)  # 새 버전, 오류, 직접 눌러서 확인했는지
    moved = Signal(int)
    ready = Signal(str, str)  # 받은 파일, 오류

    def __init__(self, name, store, tray, css, leave):
        super().__init__()
        self.name, self.store, self.tray, self.css, self.leave = name, store, tray, css, leave
        self.info, self.new, self.box, self.stop = about(), None, None, False
        self.checked.connect(self.told)
        self.moved.connect(lambda n: self.box and self.box.setValue(n))
        self.ready.connect(self.arrived)
        self.timer = QTimer(self, interval=6 * 3600 * 1000, timeout=self.check)
        if self.on:
            tray.messageClicked.connect(lambda: self.new and self.ask())
            self.timer.start()
            QTimer.singleShot(20000, self.check)

    @property
    def on(self):
        return bool(self.info.get("repo"))

    @property
    def version(self):
        return self.info["version"]

    def open(self, url):
        request = urllib.request.Request(url, headers={"User-Agent": "app-update-check", "Accept": "application/vnd.github+json"
                                                       if "api." in url else "application/octet-stream"})
        return urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context())

    def check(self, asked=False):
        if not self.on or (not asked and time.time() - self.store.get("update_seen", 0) < 20 * 3600):
            return

        def work():
            try:
                with self.open(API.format(self.info["repo"])) as r:
                    new, error = read_release(json.load(r), self.version), ""
            except Exception:
                new, error = None, "새 버전을 확인하지 못했습니다. 인터넷 연결을 확인해주세요."
            self.checked.emit(new, error, asked)

        threading.Thread(target=work, daemon=True).start()

    def told(self, new, error, asked):
        self.new = new
        if not error:
            self.store.set("update_seen", time.time())
        if asked:
            if new:
                self.ask()
            else:
                self.say(error or f"지금 쓰는 {self.version}이 최신 버전입니다.")
        elif new and self.store.get("update_skip") != new["version"]:
            self.tray.showMessage(self.name, f"새 버전 {new['version']}이 나왔습니다. 누르면 업데이트합니다.", self.tray.icon(), 10000)

    def message(self, text):
        box = QMessageBox()
        box.setWindowTitle(f"{self.name} 업데이트")
        box.setStyleSheet(self.css())
        box.setText(text)
        on_top(box)
        return box

    def say(self, text):
        box = self.message(text)
        box.addButton("닫기", QMessageBox.AcceptRole)
        box.exec()

    def ask(self):
        new = self.new
        box = self.message(f"새 버전 {new['version']}이 있습니다. (지금은 {self.version})")
        box.setInformativeText((new["notes"] + "\n\n" if new["notes"] else "") + "저장한 내용은 그대로 남고, 설치가 끝나면 다시 켜집니다.")
        go = box.addButton("업데이트", QMessageBox.AcceptRole)
        skip = box.addButton("이 버전 건너뛰기", QMessageBox.DestructiveRole)
        box.addButton("나중에", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is go:
            self.fetch()
        elif box.clickedButton() is skip:
            self.store.set("update_skip", new["version"])

    def fetch(self):
        new, self.stop = self.new, False
        self.box = QProgressDialog("새 버전을 받는 중입니다.", "취소", 0, 100)
        self.box.setWindowTitle(f"{self.name} 업데이트")
        self.box.setStyleSheet(self.css())
        on_top(self.box)
        self.box.setMinimumDuration(0)
        self.box.setAutoClose(False)
        self.box.canceled.connect(lambda: setattr(self, "stop", True))
        self.box.setValue(0)

        def work():
            path = Path(tempfile.mkdtemp(prefix="update-")) / "setup.exe"
            try:
                got, sha = 0, hashlib.sha256()
                with self.open(new["url"]) as r, open(path, "wb") as f:
                    while part := r.read(1 << 17):
                        if self.stop:
                            return self.ready.emit("", "")
                        f.write(part)
                        sha.update(part)
                        got += len(part)
                        self.moved.emit(min(99, got * 100 // max(1, new["size"])))
                if sha.hexdigest() != new["sha"]:  # 받다가 깨졌거나 바꿔치기된 파일은 실행하지 않는다
                    path.unlink()
                    return self.ready.emit("", "받은 파일이 올바르지 않아 설치하지 않았습니다. 잠시 뒤에 다시 해주세요.")
                self.ready.emit(str(path), "")
            except Exception:
                self.ready.emit("", "새 버전을 받지 못했습니다. 잠시 뒤에 다시 해주세요.")

        threading.Thread(target=work, daemon=True).start()

    def arrived(self, path, error):
        self.box.blockSignals(True)
        self.box.close()
        self.box = None
        if error:
            self.say(error)
        elif path:
            self.start(path)

    def start(self, path):
        subprocess.Popen([path, "/S", "/UPDATE"], cwd=os.path.dirname(path))
        self.leave()
