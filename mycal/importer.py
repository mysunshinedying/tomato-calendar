"""기존 '데스크톱 캘린더(DesktopCal)'의 일정을 읽어온다. 원본은 읽기 전용으로만 연다."""
import html
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path

SPACE = uuid.UUID("5d0f3a1e-6f0b-4c55-9f7e-2f1f0c3f7a10")


def default_path():
    return Path(os.environ.get("APPDATA", "")) / "DesktopCal" / "Db" / "calendar.db"


def read(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        rows = db.execute("SELECT it_unique_id, it_content FROM item_table ORDER BY it_unique_id").fetchall()
    finally:
        db.close()
    out, now = [], time.time()
    for uid, content in rows:
        m = re.fullmatch(r"dkcal_mdays_(\d{4})(\d{2})(\d{2})", uid or "")
        if not m:
            continue
        date, seen = "-".join(m.groups()), {}
        content = html.unescape((content or "").replace("|&quot;|", '"'))
        for i, line in enumerate(content.splitlines()):
            name = " ".join(line.split())
            if not name:
                continue
            seen[name] = seen.get(name, 0) + 1
            out.append(dict(id=uuid.uuid5(SPACE, f"{date}|{name}|{seen[name]}").hex, date=date, name=name, time="",
                            cat=-1, created=i, updated=now, deleted=0))
    return out
