# -*- coding: utf-8 -*-
"""진짜 윈도우 인식기가 얼마나 읽는지 잰다."""
import difflib
import html
import os
import re
import subprocess
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, "app")
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

import ocr

app = QGuiApplication([])
TEXT = [
    "3. 오래 끓여서 더 진한 듯해요",
    "국물이 식으면서 간이 달라지면 혀는 짠맛을 \"감칠맛\"으로 느껴요. 여기에 "
    "단맛까지 있으니 \"달고, 고소하고, 구수하다 = 잘 끓였네\" 하고 착각하는 거죠.",
    "참고로 이 방법이 처음 나온 건 아니에요. 2024년 방송에 나온 영상 [youtube.com] "
    "으로 다시 유명해졌는데, 2010년 블로그 [blog.naver.com] 에도 같은 방법이 있고 "
    "신문에도 소개됐다 [namu.wiki] 고 해요.",
    "짜게 먹는 거라 몸에 좋진 않아요. 궁금하면 살짝 덜어서 맛만 봐도 비슷한 느낌은 "
    "날 거예요. 기름에 튀긴 음식이라 불이 잘 붙으니 그것만 조심하세요.",
    "가격은 12,900원 → 9,800원(24% 할인), 문의: 010-1234-5678 / help@example.com",
]
TRUE = " ".join(TEXT).replace("[", "").replace("]", "")
EDGE = [p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        if os.path.exists(p)][0]


def shot(name, back, fore, pill, px, scale):
    body = "".join("<p>%s</p>" % re.sub(
        r"\[(.*?)\]", r"<span>\1</span>", html.escape(t)) for t in TEXT)
    page = Path(name + ".html")
    page.write_text(
        "<meta charset=utf-8><style>body{margin:16px;background:%s;color:%s;"
        "font:%dpx/1.6 'Malgun Gothic'}span{background:%s;border-radius:9px;"
        "padding:2px 8px;font-size:.85em}p{margin:0 0 14px}</style>%s"
        % (back, fore, px, pill, body), encoding="utf-8")
    out = Path(name + ".png").resolve()
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=%s" % scale,
                    "--window-size=860,330", "--screenshot=%s" % out,
                    page.resolve().as_uri()], capture_output=True, timeout=60)
    return QImage(str(out)).convertToFormat(QImage.Format_RGB32)


def score(text):
    a = re.sub(r"\s+", "", TRUE)
    b = re.sub(r"\s+", "", text)
    m = [[0] * (len(b) + 1) for _ in range(2)]
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return 100.0 * prev[-1] / len(a)


def way(img, factor, gray, flip, pad=0):
    img = img.scaled(int(img.width() * factor), int(img.height() * factor),
                     Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if gray:
        img = img.convertToFormat(QImage.Format_Grayscale8)
    if flip and img.scaled(1, 1, Qt.IgnoreAspectRatio,
                           Qt.SmoothTransformation).pixelColor(0, 0).lightness() < 128:
        img.invertPixels()
    if pad:
        big = QImage(img.width() + 2 * pad, img.height() + 2 * pad,
                     QImage.Format_RGB32)
        big.fill(img.pixelColor(0, 0))
        p = QPainter(big)
        p.drawImage(pad, pad, img)
        p.end()
        img = big
    return img.convertToFormat(QImage.Format_RGB32)


print("언어", ocr.available_languages())
cases = [("어둡게", "#1b1b1b", "#ececec", "#333", 14, 1),
         ("어둡게작게", "#1b1b1b", "#ececec", "#333", 12, 1),
         ("밝게", "#fff", "#111", "#eee", 14, 1),
         ("밝게150", "#fff", "#111", "#eee", 14, 1.5)]
for case in cases:
    img = shot(*case)
    print("==", case[0], img.width(), img.height())
    ways = [("지금", None)] + [
        ("%s배%s%s%s" % (f, " 회색" if g else "", " 뒤집기" if v else "",
                       " 여백" if p else ""), (f, g, v, p))
        for f, g, v, p in ((1.5, 0, 0, 0), (2, 0, 0, 0), (2.5, 0, 0, 0),
                           (3, 0, 0, 0), (4, 0, 0, 0), (2, 1, 1, 0),
                           (3, 1, 0, 0), (3, 1, 1, 0), (3, 1, 1, 40),
                           (4, 1, 1, 0))]
    best = None
    for name, w in ways:
        use = ocr._prepare(img) if w is None else way(img, *w)
        if max(use.width(), use.height()) > 9000:
            continue
        try:
            text = ocr.recognize_bytes(ocr._png_bytes(use), "ko")
        except Exception as exc:
            print(name, exc)
            continue
        s = score(text)
        print("  %-18s 틀림 %.1f%%" % (name, s), flush=True)
        if name == "지금":
            print("    " + text.replace("\n", "\n    "))
        elif best is None or s < best[0]:
            best = (s, name, text)
    print("  가장 나은 것:", best[1])
    print("    " + best[2].replace("\n", "\n    "), flush=True)
