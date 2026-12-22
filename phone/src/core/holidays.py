"""공휴일 갱신 (PC 앱과 같은 파일을 쓴다). 저장소의 holidays.json을 하루 한 번 받아와 공휴일 칸만 바꾼다."""
import json
import re
import ssl
import time
import urllib.request

URL = "https://raw.githubusercontent.com/mysunshinedying/tomato-calendar/main/holidays.json"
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


def load(folder, days):
    """전에 받아둔 것을 적용한다."""
    try:
        data = json.loads((folder / FILE).read_text(encoding="utf-8"))
        if valid(data):
            apply(days, data)
    except (OSError, ValueError):
        pass


def fetch(folder, days):
    """새로 받아본다(20시간에 한 번). 공휴일이 바뀌었으면 True. 느리니 따로 돌린다."""
    path = folder / FILE
    if path.exists() and time.time() - path.stat().st_mtime < 20 * 3600:
        return False
    try:
        try:
            import certifi
            tls = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            tls = ssl.create_default_context()
        request = urllib.request.Request(URL, headers={"User-Agent": "holiday-check"})
        with urllib.request.urlopen(request, timeout=20, context=tls) as r:
            data = json.loads(r.read(1 << 20).decode("utf-8"))
    except Exception:
        return False  # 인터넷이 없으면 다음에 다시 본다
    if not valid(data):
        return False
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    if data != old:
        apply(days, data)
        return True
    return False
