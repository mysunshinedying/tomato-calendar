"""색상 테마. 밝은 버전은 흰 바탕, 어두운 버전은 검정 바탕."""
from .store import CATS as _NAMES

CATS = list(_NAMES)  # 켤 때와 동기화할 때 저장소의 이름으로 바뀐다
UNSORTED = -1  # 미분류

_BASE = {  # 이름, 버튼(accent), 선(primary), 주말·연한 버튼(secondary)
    "lavender": ("라벤더", "#dccae7", "#e6d7f0", "#f0e6f5"),
    "pink": ("분홍", "#feb6c1", "#fec0cb", "#ffe4e1"),
    "blue": ("하늘", "#b6d8fd", "#c0dafd", "#e1edfe"),
    "mint": ("민트", "#b9e6d4", "#c9edda", "#e1f5ed"),
}
_DARK = {  # 주말 칸, 연한 버튼, 선
    "lavender": ("#a08ec1", "#54496a", "#6a5c82"),
    "pink": ("#c98a97", "#664853", "#805b68"),
    "blue": ("#7f9fc6", "#425876", "#546e91"),
    "mint": ("#7fb09c", "#3f6356", "#517c6c"),
}
LIGHT_CATS = ["#9e0000", "#86b4ec", "#edc67e", "#86cbae", "#b795d1", "#b9b4bf"]
DARK_CATS = ["#ff9fa2", "#9cc8ff", "#ffd98a", "#9be3c4", "#d8b8f2", "#d9d5df"]
KEYS = list(_BASE)


def luminance(hex_color):
    v = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def make(key, dark=False, own=None):
    own = own or {}
    name, accent, primary, secondary = _BASE.get(key, _BASE["lavender"])
    t = dict(key=key, name=name, dark=dark, strong=accent, sky=secondary, hill=primary, danger="#9e0000")
    if dark:
        we, soft, line = _DARK.get(key, _DARK["lavender"])
        t.update(on_strong="#2a272e", soft=soft, line=line, paper="#232326", field="#19191b",
                 ink="#fbf9fd", cell="#232326", weekend=we, week_bg=accent, week_ink="#2a272e",
                 cats=DARK_CATS, off="#5a5760")
    else:
        t.update(on_strong="#35313a", soft=secondary, line=primary, paper="#ffffff", field="#ffffff",
                 ink="#35313a", cell="#ffffff", weekend=secondary, week_bg="#ffffff", week_ink="#35313a",
                 cats=LIGHT_CATS, off="#c9c4ce")
    t["cell"] = own.get("cell", t["cell"])
    t["weekend"] = own.get("weekend", t["weekend"])
    text = own.get("ink", t["ink"])
    t["text"] = text
    for part in ("cell", "weekend"):  # 칸 색과 글자색이 비슷해서 안 읽히면 자동으로 뒤집는다
        a, b = luminance(t[part]), luminance(text)
        contrast = (max(a, b) + 0.05) / (min(a, b) + 0.05)
        light_bg = a > 0.18
        ink = text if contrast >= 3.6 else ("#1e1a24" if light_bg else "#fbf9fd")
        t[part + "_ink"] = ink
        t[part + "_flip"] = dark and light_bg          # 어두운 테마인데 이 칸만 밝음
        t[part + "_due"] = "#5e0000" if dark and light_bg else (t["cats"][0] if dark or light_bg else DARK_CATS[0])
    return t
