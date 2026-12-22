"""윈도우 전용: 창을 '바탕화면 바로 위, 다른 창들 아래'에 붙이고, 부팅 때 자동 실행을 등록한다.

무조건 맨 아래(HWND_BOTTOM)로 보내면 바탕화면 창보다도 밑으로 들어가 안 보일 수 있다.
그래서 아이콘이 놓인 바탕화면 창을 찾아 항상 그 바로 위에 둔다. '바탕화면 보기'(Win+D)는
바탕화면 창을 다른 창들 위로 끌어올리는 방식이라, 그동안에는 달력도 같이 위로 올린다.
"""
import os
import sys

WINDOWS = sys.platform == "win32"
RUN_KEY, RUN_NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "MyDesktopCalendar"

if WINDOWS:
    import ctypes
    import winreg
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    dwmapi = ctypes.WinDLL("dwmapi")
    HWND, LPCWSTR, c_int, UINT = wintypes.HWND, wintypes.LPCWSTR, ctypes.c_int, wintypes.UINT

    def _api(name, result, *args):
        f = getattr(user32, name)
        f.argtypes, f.restype = args, result
        return f

    GetShellWindow = _api("GetShellWindow", HWND)
    FindWindow = _api("FindWindowW", HWND, LPCWSTR, LPCWSTR)
    FindWindowEx = _api("FindWindowExW", HWND, HWND, HWND, LPCWSTR, LPCWSTR)
    GetWindow = _api("GetWindow", HWND, HWND, UINT)
    IsWindow = _api("IsWindow", wintypes.BOOL, HWND)
    IsWindowVisible = _api("IsWindowVisible", wintypes.BOOL, HWND)
    IsIconic = _api("IsIconic", wintypes.BOOL, HWND)
    GetForegroundWindow = _api("GetForegroundWindow", HWND)
    GetClassName = _api("GetClassNameW", c_int, HWND, wintypes.LPWSTR, c_int)
    GetWindowThreadProcessId = _api("GetWindowThreadProcessId", wintypes.DWORD, HWND, ctypes.POINTER(wintypes.DWORD))
    # 작업 표시줄·시작 메뉴·바탕화면처럼 '다른 창을 쓰는 중'으로 치지 않을 창들
    SHELL = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland",
             "Progman", "WorkerW", "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow", "ForegroundStaging",
             "MultitaskingViewFrame", "TaskListThumbnailWnd"}
    GetWindowLong = _api("GetWindowLongW", ctypes.c_long, HWND, c_int)
    SetWindowPos = _api("SetWindowPos", wintypes.BOOL, HWND, HWND, c_int, c_int, c_int, c_int, UINT)
    CreateWindowEx = _api("CreateWindowExW", HWND, wintypes.DWORD, LPCWSTR, LPCWSTR, wintypes.DWORD, c_int, c_int,
                          c_int, c_int, HWND, HWND, HWND, ctypes.c_void_p)
    LoadCursor = _api("LoadCursorW", wintypes.HANDLE, wintypes.HINSTANCE, ctypes.c_void_p)
    SetCursor = _api("SetCursor", wintypes.HANDLE, wintypes.HANDLE)
    WM_SETCURSOR = 0x0020
    # Qt 커서 모양 → 윈도우 기본 커서 번호
    CURSORS = {"ArrowCursor": 32512, "IBeamCursor": 32513, "CrossCursor": 32515, "SizeFDiagCursor": 32642,
               "SizeBDiagCursor": 32643, "SizeHorCursor": 32644, "SizeVerCursor": 32645, "SizeAllCursor": 32646,
               "PointingHandCursor": 32649}
    GW_NEXT, GW_PREV, GWL_EXSTYLE = 2, 3, -20
    TOP, BOTTOM, TOPMOST, NOTOPMOST = 0, 1, -1, -2
    NOSIZE, NOMOVE, NOZORDER, NOACTIVATE, NOOWNERZORDER = 0x1, 0x2, 0x4, 0x10, 0x200
    KEEP = NOSIZE | NOMOVE | NOACTIVATE | NOOWNERZORDER
    EX_TOPMOST, EX_TOOL = 0x8, 0x80
    WM_WINDOWPOSCHANGING = 0x0046
    MARK = "MyCalendarDesktopMark"

    class WINDOWPOS(ctypes.Structure):
        _fields_ = [("hwnd", HWND), ("after", ctypes.c_void_p), ("x", c_int), ("y", c_int),
                    ("cx", c_int), ("cy", c_int), ("flags", UINT)]


class DesktopPin:
    def __init__(self, hwnd):
        self.hwnd, self.raised, self.peek, self.busy = hwnd, False, False, False
        self.mark = CreateWindowEx(EX_TOOL | 0x08000000, "Static", MARK, 0x80000000, 0, 0, 0, 0, None, None, None, None)
        self.apply()

    @staticmethod
    def desktop():
        """바탕화면 아이콘(SHELLDLL_DefView)이 들어 있는 창."""
        shell = GetShellWindow() or FindWindow("Progman", None)
        if shell and FindWindowEx(shell, None, "SHELLDLL_DefView", None):
            return shell
        w = FindWindowEx(None, None, "WorkerW", None)
        while w:
            if FindWindowEx(w, None, "SHELLDLL_DefView", None):
                return w
            w = FindWindowEx(None, w, "WorkerW", None)
        return shell

    def slot(self, target):
        """target 바로 위에 놓으려면 어느 창 뒤에 넣어야 하는지. None이면 이미 그 자리."""
        above = GetWindow(target, GW_PREV)
        if above == self.hwnd:
            return None
        if not above:
            return TOP
        return NOTOPMOST if GetWindowLong(above, GWL_EXSTYLE) & EX_TOPMOST else above

    def lift_mark(self, desktop):
        if desktop and GetWindow(desktop, GW_PREV) != self.mark:
            above = GetWindow(desktop, GW_PREV)
            if above == self.hwnd:  # 달력 - 표시 - 바탕화면 순서
                after = self.hwnd
            else:
                after = self.slot(desktop)
            SetWindowPos(self.mark, after if after is not None else TOP, 0, 0, 0, 0, KEEP)

    def someone_else_in_front(self, desktop):
        """다른 프로그램 창을 앞으로 꺼내 쓰고 있는지. 항상 위·작업 표시줄에 안 보이는 창(에그투두 같은)도 센다."""
        fg = GetForegroundWindow()
        if not fg or fg in (self.hwnd, desktop, self.mark) or not IsWindowVisible(fg) or IsIconic(fg):
            return False
        pid = wintypes.DWORD()
        GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False  # 이 앱의 메뉴·설정 창
        name = ctypes.create_unicode_buffer(64)
        GetClassName(fg, name, 64)
        return name.value not in SHELL

    def ordinary_above(self, desktop):
        """바탕화면 창보다 위에 보통 창이 보이고 있거나 다른 창을 쓰는 중이면 '바탕화면 보기' 상태가 아니다."""
        if self.someone_else_in_front(desktop):
            return True
        w, n = GetWindow(desktop, GW_PREV), 0
        while w and n < 3000:
            if w != self.hwnd and IsWindowVisible(w) and not IsIconic(w):
                if not GetWindowLong(w, GWL_EXSTYLE) & (EX_TOPMOST | EX_TOOL):
                    cloaked = wintypes.DWORD()
                    dwmapi.DwmGetWindowAttribute(HWND(w), 14, ctypes.byref(cloaked), 4)
                    if not cloaked.value:
                        return True
            w, n = GetWindow(w, GW_PREV), n + 1
        return False

    def settled(self, desktop):
        """달력 바로 아래가 바탕화면인지. 사이에 다른 창이 끼어 있으면 아직 제자리가 아니다."""
        w, n = GetWindow(self.hwnd, GW_NEXT), 0
        while w and w != desktop and n < 200:
            if w != self.mark and IsWindowVisible(w) and not IsIconic(w):
                return False
            w, n = GetWindow(w, GW_NEXT), n + 1
        return w == desktop

    def below(self, desktop, title):
        return FindWindowEx(None, desktop, None, title)

    def apply(self):
        self.busy = True
        try:
            if self.raised or self.peek:
                SetWindowPos(self.hwnd, TOPMOST, 0, 0, 0, 0, KEEP)
                return
            if GetWindowLong(self.hwnd, GWL_EXSTYLE) & EX_TOPMOST:
                SetWindowPos(self.hwnd, NOTOPMOST, 0, 0, 0, 0, KEEP)
            desktop = self.desktop()
            if not desktop:
                SetWindowPos(self.hwnd, BOTTOM, 0, 0, 0, 0, KEEP)
                return
            self.lift_mark(desktop)
            after = self.slot(self.mark if GetWindow(desktop, GW_PREV) == self.mark else desktop)
            if after is not None:
                SetWindowPos(self.hwnd, after, 0, 0, 0, 0, KEEP)
        finally:
            self.busy = False

    def tick(self):
        """0.15초마다 불린다. 바탕화면이 달력을 덮었는지 확인하고 제자리로 돌린다."""
        desktop = self.desktop()
        if not desktop or self.peek:
            return
        covered = self.below(desktop, MARK) == self.mark
        raised = covered and not self.ordinary_above(desktop)
        if raised != self.raised or (not raised and not self.settled(desktop)):
            self.raised = raised
            self.apply()

    def filter(self, message):
        """다른 이유로 창 순서가 바뀌려 하면 바탕화면 바로 위 자리로 고쳐준다."""
        if self.busy or self.raised or self.peek:
            return
        msg = wintypes.MSG.from_address(int(message))
        if msg.message != WM_WINDOWPOSCHANGING or not msg.lParam or msg.hWnd != self.hwnd:
            return
        pos = WINDOWPOS.from_address(msg.lParam)
        if pos.flags & NOZORDER:
            return
        desktop = self.desktop()
        if not desktop:
            pos.after = BOTTOM
            return
        after = self.slot(self.mark if GetWindow(desktop, GW_PREV) == self.mark else desktop)
        if after is None:
            pos.flags |= NOZORDER
        else:
            pos.after = after

    def set_peek(self, on):
        self.peek = on
        self.apply()


TITLE = "MyDesktopCalendarWindow"


def show_cursor(name):
    """창이 활성화돼 있지 않아도 커서 모양이 확실히 바뀌도록 윈도우에 직접 알린다."""
    if WINDOWS and name in CURSORS:
        SetCursor(LoadCursor(None, CURSORS[name]))
        return True
    return False


def asks_cursor(message, hwnd):
    """윈도우가 '이 창 위에서 무슨 커서를 보여줄까'라고 묻는 메시지인지."""
    msg = wintypes.MSG.from_address(int(message))
    return msg.message == WM_SETCURSOR and msg.wParam == hwnd and msg.lParam & 0xFFFF == 1


def alive(hwnd):
    return bool(IsWindow(hwnd)) if WINDOWS else True


def set_autostart(on, command):
    if not WINDOWS:
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
