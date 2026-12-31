# -*- coding: utf-8 -*-
import base64, ctypes, io, math, os, sys, time
from pathlib import Path
sys.path.insert(0, "app")
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter
from PIL import Image, ImageChops
app = QGuiApplication([])
import gif, movie
LINES = ["설정을 열고 디스플레이를 누르세요", "배율을 125%로 바꿉니다", "저장을 누르면 끝! ㅋㅋㅋ", "blog.example.com 참고"]

def screen(w, h, t):
    im = QImage(w, h, QImage.Format_RGB32); im.fill(QColor("#ffffff")); p = QPainter(im)
    p.fillRect(0, 0, w, 36, QColor("#2b6cff")); p.fillRect(0, h - 30, w // 2, 30, QColor("#e5383b")); p.fillRect(w // 2, h - 30, w // 2, 30, QColor("#1faa59"))
    f = QFont("Malgun Gothic"); f.setPixelSize(16); p.setFont(f); p.setPen(QColor("#111"))
    text = "\n".join(LINES)[:int(t * 12)]
    p.drawText(QRect(20, 50, w - 30, h), Qt.AlignLeft, text)
    p.fillRect(int(w * .3 + w * .25 * math.sin(t * 2)), int(h * .6), 14, 20, QColor("#000")); p.end(); return im

def video(w, h, t):
    im = QImage(w, h, QImage.Format_RGB32); p = QPainter(im); g = QLinearGradient(w * (.5 + .5 * math.sin(t)), 0, w, h)
    g.setColorAt(0, QColor("#ff8a00")); g.setColorAt(.5, QColor("#7a2bff")); g.setColorAt(1, QColor("#003b6f")); p.fillRect(im.rect(), g)
    for i in range(12): p.setBrush(QColor.fromHsv(i * 30, 200, 230)); p.drawEllipse(int(w * (.5 + .4 * math.sin(t + i))), int(h * (.5 + .4 * math.cos(t * 1.3 + i * 2))), w // 9, w // 9)
    p.end(); return im

def pil(im):
    im = im.convertToFormat(QImage.Format_RGB888); return Image.frombytes("RGB", (im.width(), im.height()), bytes(im.constBits()), "raw", "RGB", im.bytesPerLine())

def one(name, draw, w, h, secs):
    src, dst = "%s.mp4" % name, "%s.gif" % name
    m = movie.open_movie(src, w, h)
    for n in range(int(secs * 30)):
        im = draw(w, h, n / 30.).mirrored(False, True); data = bytes(im.constBits()); m.add(data, n)
    m.close(); t = time.time(); told = []
    info = gif.convert(src, dst, secs, told.append); spent = time.time() - t
    g = Image.open(dst); at = total = 0; worst = 0; marks = []; size = g.size
    for i in range(g.n_frames):
        g.seek(i); d = g.info["duration"]
        if i in (0, g.n_frames // 2, g.n_frames - 1):
            shot = g.convert("RGB"); want = pil(gif._shape(draw(w, h, round(total / 1000 * 30) / 30.), size)); diff = ImageChops.difference(shot, want).convert("L")
            marks.append((i, total, round(sum(k * v for k, v in enumerate(diff.histogram())) / size[0] / size[1], 2), shot.getpixel((8, 8)), shot.getpixel((8, size[1] - 5)), shot.getpixel((size[0] - 8, size[1] - 5))))
            last = shot
        total += d
    print("#", name, (w, h), "→", info, "파일 %dKB (mp4 %dKB)" % (os.path.getsize(dst) // 1024, os.path.getsize(src) // 1024), "%.1f초" % spent, "장", g.n_frames, "길이 %dms" % total, "되풀이", g.info.get("loop"), "진행", told[-1:], flush=True)
    print("   (번째, ms, 평균차, 위 #2b6cff=43,108,255 / 아래왼 229,56,59 / 아래오 31,170,89):", marks)
    if len(sys.argv) > 1:
        last.thumbnail((500, 500)); b = io.BytesIO(); last.save(b, "PNG"); print("PNG", name, base64.b64encode(b.getvalue()).decode())

part = sys.argv[1]
if part == "a":
    one("small", screen, 602, 402, 6); one("tiny", screen, 200, 202, 2); one("hd", screen, 1366, 768, 5)
else:
    one("full", screen, 1920, 1080, 5); one("movie", video, 1280, 720, 5); one("long", screen, 400, 300, 63)
try: print("없는 파일", gif.convert("no.mp4", "x.gif", 3))
except gif.GifError as e: print("없는 파일:", e)
print("그만두기", gif.convert(("small" if part == "a" else "full") + ".mp4", "y.gif", 3, None, lambda: True)); os.remove("y.gif"); print("지워짐", not os.path.exists("y.gif"))
if part == "a":                         # 예비 기능으로도 되는지
    gif._PROCESS = ("00000000-0000-0000-0000-000000000001", gif._PROCESS[1])
    real = gif._Reader
    class Old(real):
        def __init__(self, path, process):
            if process != gif._PROCESS[1]: raise OSError("없음")
            super().__init__(path, process)
    gif._Reader = Old
    one("backup", screen, 602, 402, 2)
