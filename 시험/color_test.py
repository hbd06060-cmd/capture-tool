# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, "app")
from PySide6.QtGui import QColor, QImage, QPainter
import av, movie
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
        fr = [x for x in f.decode(video=0)][-1]; cc = f.streams.video[0].codec_context
        px = [fr.planes[i].line_size * (fr.planes[i].height // 2) + fr.planes[i].width // 2 for i in range(3)]
        got = [bytes(fr.planes[i])[px[i]] for i in range(3)]
        name = "601" if sum(abs(a - b) for a, b in zip(got, A601)) < 5 else "709" if sum(abs(a - b) for a, b in zip(got, A709)) < 5 else str(got)
        return "%s(표시 %s)" % (name, int(fr.colorspace))
def as601(v): return dict(v, MATRIX=2) if "MATRIX" in v else v
def source(v): return dict(v, MATRIX=1, PRIMARIES=2, TRANSFER=5) if "STRIDE" in v else v
def none(v): return {k: x for k, x in v.items() if k not in ("MATRIX", "PRIMARIES", "TRANSFER")}
print("# 실제값(표시: 1=709 2=모름 5,6=601)   지금 | 601로 적기 | 원본에도 709 | 안 적기")
for w, h in [(200, 200), (602, 402), (400, 900), (720, 480), (720, 576), (722, 480), (720, 578), (800, 600), (1000, 500), (1024, 576), (1026, 576), (1200, 560), (1920, 400), (1280, 578), (1280, 718), (1280, 720), (600, 1080), (1366, 768), (1920, 1080), (2560, 1440), (3840, 2160)]:
    row = []
    for put in (None, as601, source, none):
        try: row.append(look(w, h, put))
        except Exception as e: row.append(repr(e)[:50])
    print("# ", (w, h), " | ".join(row), flush=True)
