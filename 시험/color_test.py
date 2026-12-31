# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, "app")
from PySide6.QtGui import QColor, QImage
import gif, movie, ctypes
WANT = [("#e5383b", (229, 56, 59)), ("#1faa59", (31, 170, 89)), ("#2b6cff", (43, 108, 255))]
def off(w, h, put=None):
    real = movie.Movie._put
    if put: movie.Movie._put = staticmethod(lambda store, **v: real(store, **put(v)))
    try: m = movie.open_movie("c.mp4", w, h)
    finally: movie.Movie._put = staticmethod(real)
    im = QImage(w, h, QImage.Format_RGB32)
    for i, (c, _) in enumerate(WANT):
        for y in range(h * i // 3, h * (i + 1) // 3): pass
    from PySide6.QtGui import QPainter
    p = QPainter(im)
    for i, (c, _) in enumerate(WANT): p.fillRect(0, h * i // 3, w, h // 3 + 2, QColor(c))
    p.end(); data = bytes(im.mirrored(False, True).constBits())
    for n in range(8): m.add(data, n)
    m.close(); ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
    r = gif._Reader("c.mp4", gif._PROCESS[0]); last = None
    while True:
        g = r.read()
        if g is None: break
        last = g[1]
    r.close(); out = []
    for i, (_, want) in enumerate(WANT):
        c = last.pixelColor(w // 2, h * (2 * i + 1) // 6); out.append(max(abs(a - b) for a, b in zip(want, (c.red(), c.green(), c.blue()))))
    return max(out)
def as601(v): return dict(v, MATRIX=2) if "MATRIX" in v else v
def source(v): return dict(v, MATRIX=1, PRIMARIES=2, TRANSFER=5) if "STRIDE" in v else v
def none(v): return {k: x for k, x in v.items() if k not in ("MATRIX", "PRIMARIES", "TRANSFER")}
print("# 크기: 지금 / 601로 적기 / 원본에도 709 / 안 적기  (색 차이, 작을수록 맞음)")
for w, h in [(200, 200), (602, 402), (400, 900), (720, 480), (720, 576), (722, 480), (720, 578), (800, 600), (1000, 500), (1024, 576), (1026, 576), (1024, 578), (1200, 560), (1920, 400), (1280, 576), (1280, 718), (1278, 720), (1280, 720), (600, 1080), (700, 1000), (1920, 1080), (2560, 1440), (3840, 2160)]:
    row = []
    for put in (None, as601, source, none):
        try: row.append(off(w, h, put))
        except Exception as e: row.append(str(e)[:30])
    print("# ", (w, h), row, flush=True)
