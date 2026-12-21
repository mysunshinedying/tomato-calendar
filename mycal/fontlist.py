"""PC에 깔린 글꼴 이름 목록. Qt에 물어보면 처음에 몇 초씩 걸려서, 윈도우에 직접 묻고 켤 때 뒤에서 미리 받아둔다."""
import sys
import threading

_result = None
_thread = None


def _windows():
    import ctypes
    from ctypes import wintypes as w
    gdi, user = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")

    class LOGFONT(ctypes.Structure):
        _fields_ = [(n, w.LONG) for n in ("height", "width", "escapement", "orientation", "weight")] + \
                   [(n, w.BYTE) for n in ("italic", "underline", "strike", "charset", "out", "clip", "quality", "pitch")] + \
                   [("face", w.WCHAR * 32)]

    CALL = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.POINTER(LOGFONT), ctypes.c_void_p, w.DWORD, w.LPARAM)
    user.GetDC.argtypes, user.GetDC.restype = [w.HWND], w.HDC
    user.ReleaseDC.argtypes = [w.HWND, w.HDC]
    gdi.EnumFontFamiliesExW.argtypes = [w.HDC, ctypes.POINTER(LOGFONT), CALL, w.LPARAM, w.DWORD]
    dc = user.GetDC(None)

    def names(charset):
        found = set()

        def each(font, _metric, _kind, _):
            found.add(font.contents.face)
            return 1

        ask = LOGFONT()
        ask.charset = charset
        gdi.EnumFontFamiliesExW(dc, ctypes.byref(ask), CALL(each), 0, 0)
        return {f for f in found if f.strip() and not f.startswith("@")}

    try:
        return names(129), names(1)  # 한글, 전체
    finally:
        user.ReleaseDC(None, dc)


def _load():
    global _result
    try:
        korean, every = _windows() if sys.platform == "win32" else (set(), set())
    except Exception:
        korean, every = set(), set()
    _result = sorted(korean), sorted(every - korean)


def start():
    global _thread
    if _thread is None:
        _thread = threading.Thread(target=_load, daemon=True)
        _thread.start()


def get():
    """(한글 글꼴, 나머지)"""
    start()
    _thread.join()
    if not any(_result):
        from PySide6.QtGui import QFontDatabase
        return [], [f for f in QFontDatabase.families() if f.strip() and not f.startswith("@")]
    return _result
