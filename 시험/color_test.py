# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, "app")
import ctypes
from PySide6.QtGui import QColor, QImage
import av, gif, movie
RGB = (229, 56, 59)
def yuv(kr, kb):
    r, g, b = RGB; y = kr * r + (1 - kr - kb) * g + kb * b
    return [round(16 + y * 219 / 255), round(128 + (b - y) / (2 - 2 * kb) * 224 / 255), round(128 + (r - y) / (2 - 2 * kr) * 224 / 255)]
A601, A709 = yuv(.299, .114), yuv(.2126, .0722)
print("# 601이면", A601, "709면", A709)
def look(w, h, put=None):
    real = movie.Movie._put
    if put: movie.Movie._put = staticmethod(lambda store, **v: real(store, **put(v)))
    try: m = movie.open_movie("c.mp4", w, h)
    finally: movie.Movie._put = staticmethod(real)
    im = QImage(w, h, QImage.Format_RGB32); im.fill(QColor(*RGB)); data = bytes(im.constBits())
    for n in range(6): m.add(data, n)
    m.close()
    with av.open("c.mp4") as f:
        fr = [x for x in f.decode(video=0)][-1]
        px = [fr.planes[i].line_size * (fr.planes[i].height // 2) + fr.planes[i].width // 2 for i in range(3)]
        got = [bytes(fr.planes[i])[px[i]] for i in range(3)]
        name = "601" if sum(abs(a - b) for a, b in zip(got, A601)) < 5 else "709" if sum(abs(a - b) for a, b in zip(got, A709)) < 5 else str(got)
    ctypes.WinDLL("ole32").CoInitializeEx(None, 0); off = []
    for process in gif._PROCESS:
        try:
            r = gif._Reader("c.mp4", process); last = None
            while True:
                g = r.read()
                if g is None: break
                last = g[1]
            r.close(); c = last.pixelColor(w // 2, h // 2); off.append(max(abs(a - b) for a, b in zip(RGB, (c.red(), c.green(), c.blue()))))
        except OSError as e: off.append(str(e)[-10:])
    return "%s(표시 %s) 윈도우로 읽은 색 차이 %s" % (name, int(fr.colorspace), off)
for w, h in [(200, 200), (602, 402), (720, 576), (720, 578), (1920, 400), (400, 900), (800, 600), (1280, 720), (1920, 1080), (2560, 1440), (3840, 2160)]:
    print("# ", (w, h), look(w, h), flush=True)
