"""일정 저장소(SQLite). 폰 동기화를 붙일 수 있게 고유번호·수정시각·삭제표시를 함께 저장한다."""
import datetime as dt
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path

CATS = ["마감", "일정", "약속", "취미", "기념일", "기타"]  # 분류의 기본 이름
NAMES = "category-names"  # 바꾼 이름을 담아두는 줄. 지운 일정으로 표시해서 화면에는 안 나온다
REPEAT = "repeat-rules"  # 매년 반복하는 일정 목록. 같은 방식으로 숨겨서 예전 버전과도 연동이 깨지지 않는다
LOOK = "theme-info"  # PC에서 고른 테마. 폰이 "PC와 같게"일 때 따라간다
FIELDS = ("id", "date", "name", "time", "cat", "created", "updated", "deleted")


def split_time(text):
    """'19:30 저녁' / '오후 7시 반 저녁' → ('19:30', '저녁'). 시간이 없으면 ('', 원문)."""
    text = " ".join(text.split())
    m = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", text)
    if m and int(m[1]) < 24 and int(m[2]) < 60:
        return f"{int(m[1]):02d}:{m[2]}", m[3]
    m = re.match(r"^(오전|오후)?\s*(\d{1,2})시(?:\s*(반)|\s*(\d{1,2})분)?\s+(.+)$", text)
    if m and int(m[2]) <= 24 and int(m[4] or 0) < 60 and not re.fullmatch(r"반|\d+분", m[5]):
        h = int(m[2]) % 24
        if m[1] == "오후" and h < 12:
            h += 12
        if m[1] == "오전" and h == 12:
            h = 0
        return f"{h:02d}:{30 if m[3] else int(m[4] or 0):02d}", m[5]
    return "", text


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "calendar.db"
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events(
                id TEXT PRIMARY KEY, date TEXT NOT NULL, name TEXT NOT NULL, time TEXT NOT NULL DEFAULT '',
                cat INTEGER NOT NULL DEFAULT -1, created REAL NOT NULL, updated REAL NOT NULL,
                deleted INTEGER NOT NULL DEFAULT 0);
            CREATE INDEX IF NOT EXISTS events_date ON events(date);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        if "dirty" not in [c[1] for c in self.db.execute("PRAGMA table_info(events)")]:
            # 아직 서버에 안 올린 일정 표시. 새로 쓰거나 고치면 기본값 1이 들어간다
            self.db.execute("ALTER TABLE events ADD COLUMN dirty INTEGER NOT NULL DEFAULT 1")
        self.db.commit()
        self.on_change = None
        self.undo_stack = []
        self._names = None
        self.days = None  # {"20261225": [음력, 절기, 공휴일]}. 음력 반복에 쓴다

    # ── 설정 ──
    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))

    # ── 읽기 ──
    def between(self, first, last):
        out = {}
        for row in self.db.execute(
                f"SELECT {','.join(FIELDS)} FROM events WHERE deleted=0 AND date BETWEEN ? AND ? "
                "ORDER BY date, time, created", (first, last)):
            out.setdefault(row[1], []).append(dict(zip(FIELDS, row)))
        return self._add_repeats(out, first, last)

    def repeats(self):
        """{일정 고유번호: "year" 또는 "lunar"}"""
        row = self.row(REPEAT)
        try:
            return json.loads(row["name"]) if row else {}
        except ValueError:
            return {}

    def set_repeat(self, event_id, kind):
        rules = self.repeats()
        if rules.get(event_id, "") == kind:
            return
        if kind:
            rules[event_id] = kind
        else:
            rules.pop(event_id, None)
        now, old = time.time(), self.row(REPEAT)
        self._write(dict(id=REPEAT, date="0001-01-01", name=json.dumps(rules), time="", cat=-1,
                         created=old["created"] if old else now, updated=now, deleted=1))

    def shared(self, row_id, default=None):
        """다른 기기와 나눠 쓰는 숨은 값 (반복 목록과 같은 방식)."""
        row = self.row(row_id)
        try:
            return json.loads(row["name"]) if row else default
        except ValueError:
            return default

    def set_shared(self, row_id, value):
        if self.shared(row_id) == value:
            return
        now, old = time.time(), self.row(row_id)
        self._write(dict(id=row_id, date="0001-01-01", name=json.dumps(value), time="", cat=-1,
                         created=old["created"] if old else now, updated=now, deleted=1))

    def _lunar(self, day):
        text = (self.days or {}).get(day.strftime("%Y%m%d"), [""])[0]
        return None if not text or text.startswith("윤") else text

    def _add_repeats(self, out, first, last):
        rules = self.repeats()
        if not rules:
            return out
        marks = ",".join("?" * len(rules))
        events = [dict(zip(FIELDS, r)) for r in self.db.execute(
            f"SELECT {','.join(FIELDS)} FROM events WHERE deleted=0 AND date < ? AND id IN ({marks})", (last, *rules))]
        if not events:
            return out
        solar, lunar = {}, {}
        for e in events:
            start = dt.date.fromisoformat(e["date"])
            if rules[e["id"]] == "lunar":
                key = self._lunar(start)
                if key:
                    lunar.setdefault(key, []).append(e)
            else:
                solar.setdefault((start.month, start.day), []).append(e)
        day, end = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
        while day <= end:
            found = list(solar.get((day.month, day.day), []))
            if day.month == 2 and day.day == 28 and (day + dt.timedelta(1)).month == 3:
                found += solar.get((2, 29), [])  # 2월 29일 일정은 평년에 28일에 보인다
            moon = self._lunar(day)
            if moon:
                found += lunar.get(moon, [])
                m, d = moon.split(".")
                after = self._lunar(day + dt.timedelta(1))
                if d == "29" and after and after.endswith(".1"):
                    found += lunar.get(f"{m}.30", [])  # 30일이 없는 달에는 29일에 보인다
            iso = day.isoformat()
            new = [dict(e, date=iso, repeat=rules[e["id"]]) for e in found if e["date"] < iso]
            if new:
                out[iso] = sorted(out.get(iso, []) + new, key=lambda e: (e["time"], e["created"]))
            day += dt.timedelta(1)
        return out

    def row(self, event_id):
        r = self.db.execute(f"SELECT {','.join(FIELDS)} FROM events WHERE id=?", (event_id,)).fetchone()
        return dict(zip(FIELDS, r)) if r else None

    def suggest(self, word, limit=3):
        if self._names is None:
            self._names = {}
            for name, cat in self.db.execute("SELECT name, cat FROM events WHERE deleted=0 ORDER BY updated, created"):
                count, old = self._names.get(name, (0, -1))
                self._names[name] = (count + 1, cat if cat >= 0 else old)
        word = word.strip().lower()
        if not word:
            return []
        hits = [(not n.lower().startswith(word), -c, n, k) for n, (c, k) in self._names.items()
                if word in n.lower() and n.lower() != word]
        return [(n, k) for _, _, n, k in sorted(hits)[:limit]]

    # ── 분류 이름 ──
    def cats(self):
        row = self.row(NAMES)
        names = row["name"].split("\n") if row else []
        return names if len(names) == len(CATS) and all(names) else list(CATS)

    def set_cats(self, names):
        now, old = time.time(), self.row(NAMES)
        self._write(dict(id=NAMES, date="0001-01-01", name="\n".join(names), time="", cat=-1,
                         created=old["created"] if old else now, updated=now, deleted=1))

    # ── 쓰기 ──
    def _write(self, row):
        with self.db:
            self.db.execute(f"INSERT OR REPLACE INTO events({','.join(FIELDS)}) VALUES({','.join('?' * len(FIELDS))})",
                            [row[f] for f in FIELDS])
        self._names = None
        if self.on_change:
            self.on_change()

    def _remember(self, event_id):
        self.undo_stack.append((event_id, self.row(event_id)))
        del self.undo_stack[:-100]

    def add(self, date, name, time_="", cat=-1):
        now = time.time()
        row = dict(id=uuid.uuid4().hex, date=date, name=name, time=time_, cat=cat, created=now, updated=now, deleted=0)
        self._remember(row["id"])
        self._write(row)
        return row["id"]

    def edit(self, event_id, **changes):
        row = self.row(event_id)
        if not row or all(row[k] == v for k, v in changes.items()):
            return
        self._remember(event_id)
        row.update(changes, updated=time.time())
        self._write(row)

    def delete(self, event_id):
        self.edit(event_id, deleted=1)
        self.set_repeat(event_id, "")

    def undo(self):
        """마지막 추가·수정·삭제를 되돌리고 그 일정의 날짜를 돌려준다."""
        if not self.undo_stack:
            return None
        event_id, before = self.undo_stack.pop()
        now = self.row(event_id)
        row = dict(before) if before else dict(now, deleted=1)
        row["updated"] = time.time()
        self._write(row)
        return row["date"]

    def insert_new(self, rows):
        """이미 있는 고유번호는 건너뛰고 새 것만 넣는다."""
        with self.db:
            before = self.db.total_changes
            self.db.executemany(f"INSERT OR IGNORE INTO events({','.join(FIELDS)}) VALUES({','.join('?' * len(FIELDS))})",
                                [[r[f] for f in FIELDS] for r in rows])
            added = self.db.total_changes - before
        self._names = None
        return added

    # ── 동기화 ──
    def dirty_rows(self):
        return [dict(zip(FIELDS, r)) for r in self.db.execute(f"SELECT {','.join(FIELDS)} FROM events WHERE dirty=1")]

    def apply_sync(self, remote, sent, cursor):
        """받은 일정을 반영한다. 화면에 보이는 게 달라졌으면 True."""
        changed, pushed = False, {r["id"]: r["updated"] for r in sent}
        with self.db:
            for r in sent:  # 올리는 사이에 또 고친 일정은 다음에 다시 올린다
                self.db.execute("UPDATE events SET dirty=0 WHERE id=? AND updated=?", (r["id"], r["updated"]))
            for r in remote:
                mine = self.row(r["id"])
                if mine and mine["updated"] > r["updated"] and pushed.get(r["id"]) == mine["updated"]:
                    continue  # 방금 올린 것이 더 최신
                if mine and mine["updated"] > r["updated"]:
                    self.db.execute("UPDATE events SET dirty=1 WHERE id=?", (r["id"],))  # 내 것이 최신: 다시 올린다
                    continue
                if mine and mine["updated"] == r["updated"]:
                    self.db.execute("UPDATE events SET dirty=0 WHERE id=?", (r["id"],))
                    continue
                self.db.execute(f"INSERT OR REPLACE INTO events({','.join(FIELDS)},dirty) "
                                f"VALUES({','.join('?' * len(FIELDS))},0)", [r[f] for f in FIELDS])
                changed = True
        self.set("sync_cursor", cursor)
        if changed:
            self._names = None
        return changed

    def reset_sync(self):
        """다른 데이터베이스에 연결할 때: 처음부터 전부 주고받는다."""
        with self.db:
            self.db.execute("UPDATE events SET dirty=1")
        self.set("sync_cursor", None)

    # ── 백업 ──
    def backup(self, keep=14):
        folder = self.folder / "backup"
        folder.mkdir(exist_ok=True)
        target = folder / f"calendar-{dt.date.today():%Y%m%d}.db"
        self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")
        if target.exists() and target.stat().st_size * 2 > self.path.stat().st_size:
            return  # 오늘 백업이 이미 있다. (일정을 가져오기 전의 빈 백업이면 다시 만든다)
        part = target.with_suffix(".part")
        copy = sqlite3.connect(part)
        try:
            self.db.backup(copy)
        finally:
            copy.close()
        part.replace(target)
        for old in sorted(folder.glob("calendar-*.db"))[:-keep]:
            old.unlink(missing_ok=True)

    def close(self):
        self.db.close()
