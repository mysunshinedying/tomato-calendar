"""holidays.json 만들기: 최신 holidays 자료 + holidays_extra.json(직접 넣거나 지울 날)."""
import json
from pathlib import Path

import holidays

ROOT = Path(__file__).resolve().parent.parent
FIRST, LAST = 2010, 2050

SHORT = {"신정연휴": "신정", "설날 전날": "설 연휴", "설날 다음날": "설 연휴", "추석 전날": "추석 연휴", "추석 다음날": "추석 연휴",
         "기독탄신일": "성탄절", "석가탄신일": "부처님오신날", "지방선거일": "지방선거", "국회의원 선거일": "국회의원선거",
         "대통령 선거일": "대통령선거"}  # 달력 칸에 들어가게 짧은 이름으로


def short(name):
    parts = []
    for part in name.split("; "):
        part = "대체휴일" if part.endswith("대체 휴일") else SHORT.get(part, part)
        if part not in parts:
            parts.append(part)
    return "·".join(parts)


days = {d.strftime("%Y%m%d"): short(name) for d, name in holidays.KR(years=range(FIRST, LAST + 1), language="ko").items()}
extra = ROOT / "holidays_extra.json"
for key, name in (json.loads(extra.read_text(encoding="utf-8")) if extra.exists() else {}).items():
    if key.isdigit():
        if name:
            days[key] = name
        else:
            days.pop(key, None)
data = {"years": [FIRST, LAST], "source": f"holidays {holidays.__version__} + holidays_extra.json", "days": dict(sorted(days.items()))}
(ROOT / "holidays.json").write_text(json.dumps(data, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
print(len(days), "days")
