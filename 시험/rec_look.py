# -*- coding: utf-8 -*-
from pathlib import Path

from look import frames, info, show

for path in sorted(Path("rec").rglob("*.mp4")):
    text = info(path)
    print(path.name, text)
    size = [p for l in text for p in l.split(", ") if "x" in p and
            p.split(" ")[0].replace("x", "").isdigit()][0].split(" ")[0]
    w, h = map(int, size.split("x"))
    got = frames(path, w, h)
    f = got[len(got) // 2].astype(int)
    red = (abs(f - [255, 77, 79]).sum(2) < 40).sum()
    print("   장", len(got), "테두리 빨강 픽셀", int(red))
    if w == 602:
        show("mouse", got[len(got) // 2 + 10][340:, 250:400])
