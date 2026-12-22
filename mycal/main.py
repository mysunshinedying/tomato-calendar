import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QLockFile, QProcess, QTimer
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import fontlist, importer, ownicon, theme, winpin
from .link import Link, LinkDialog
from .panels import About, style
from .store import NAMES, Store
from .updater import Updater
from .view import HERE, CalendarWindow, load_fonts

ROOT = HERE.parent


def data_folder():
    if os.environ.get("MYCAL_DATA"):
        return Path(os.environ["MYCAL_DATA"])
    return Path(os.environ.get("APPDATA") or Path.home() / ".local" / "share") / "MyCalendar"


def command():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")
    return [str(quiet if quiet.exists() else exe), str(ROOT / "app.pyw")]


def main():
    folder = data_folder()
    folder.mkdir(parents=True, exist_ok=True)

    def report(kind, value, tb):
        with open(folder / "error.log", "a", encoding="utf-8") as f:
            traceback.print_exception(kind, value, tb, file=f)

    sys.excepthook = report
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("토마토 캘린더")
    icon = ownicon.get(folder, HERE / "data" / "icon.ico")
    app.setWindowIcon(icon)
    lock = QLockFile(str(folder / "running.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(300):
        return 0  # 이미 켜져 있음

    store = Store(folder)
    store.backup()
    load_fonts()

    def bring_old(path):
        return store.insert_new(importer.read(path))

    old = importer.default_path()
    if not store.get("names_kept"):
        if not store.row(NAMES) and store.db.execute("SELECT 1 FROM events LIMIT 1").fetchone():
            store.set_cats(["마감", "일정", "약속", "취미", "TRPG", "기타"])  # 예전 버전을 쓰던 사람은 분류 이름을 그대로 둔다
        store.set("names_kept", True)
    theme.CATS[:] = store.cats()

    win = CalendarWindow(store)

    def autostart(on):
        try:
            winpin.set_autostart(on, " ".join(f'"{c}"' for c in command()))
        except OSError:
            report(*sys.exc_info())
        store.set("autostart", on)

    if store.get("autostart"):
        autostart(True)  # 설치 위치가 바뀌었어도 지금 프로그램이 켜지게 다시 적는다

    def import_again():
        try:
            n = bring_old(old)
            text = f"새 일정 {n}개를 가져왔습니다." if n else "새로 가져올 일정이 없습니다."
        except Exception:
            report(*sys.exc_info())
            text = "데스크톱 캘린더의 일정 파일을 읽지 못했습니다."
        win.redraw()
        QMessageBox.information(None, "DesktopCal 일정 가져오기", text)

    def leave():
        link.timer.stop()
        link.soon.stop()
        link.round += 1
        store.close()
        lock.unlock()
        app.quit()

    link = Link(win, store)

    def open_link():
        win.busy = True
        LinkDialog(link, style(win.t)).exec()
        win.busy = False

    win.menu.actions_ = {"link": open_link, "autostart": autostart, "quit": leave}
    if old.exists():  # 데스크톱 캘린더(DesktopCal)를 쓰던 PC에서만 보인다
        win.menu.actions_["import"] = import_again

    tray = QSystemTrayIcon(icon, app)
    tray_menu = QMenu()
    tray_menu.addAction("앞으로 꺼내기", win.peek)
    tray_menu.addAction("보이기 / 숨기기", lambda: win.setVisible(not win.isVisible()))
    tray_menu.addAction("끄기", leave)
    tray.setContextMenu(tray_menu)
    tray.setToolTip("토마토 캘린더 (더블클릭하면 앞으로 나옵니다)")
    tray.activated.connect(lambda why: win.peek() if why == QSystemTrayIcon.DoubleClick else None)
    tray.show()
    update = Updater("토마토 캘린더", store, tray, lambda: style(win.t), leave)

    def change_icon(source):
        """source가 None이면 기본 아이콘으로 돌린다."""
        if source is None:
            ownicon.reset(folder)
        elif not ownicon.choose(folder, source):
            return QMessageBox.information(None, "아이콘", "읽을 수 없는 그림입니다.")
        now = ownicon.get(folder, HERE / "data" / "icon.ico")
        app.setWindowIcon(now)
        tray.setIcon(now)
        ownicon.dress_shortcuts(folder, "토마토 캘린더")

    win.menu.actions_["icon"] = change_icon
    from .holidays import Holidays
    from .view import DAYS
    holidays = Holidays(folder, DAYS, update.info.get("repo", ""))
    holidays.changed.connect(win.redraw)
    win.menu.actions_["about"] = lambda: About(update, style(win.t)).exec()

    def watch():
        """탐색기(explorer)가 재시작되면 바탕화면에 붙은 창도 같이 사라지므로 다시 켠다."""
        if win.pin and win.isVisible() and not winpin.alive(win.pin.hwnd):
            lock.unlock()
            c = command()
            QProcess.startDetached(c[0], c[1:])
            os._exit(0)

    guard = QTimer(interval=3000, timeout=watch)
    guard.start()

    def keep():
        try:
            win.keep_place()
        except Exception:
            report(*sys.exc_info())
            keeper.stop()

    keeper = QTimer(interval=150, timeout=keep)
    keeper.start()
    win.show()
    fontlist.start()
    QTimer.singleShot(700, win.menu.prepare)
    return app.exec()
