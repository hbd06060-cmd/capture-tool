# -*- coding: utf-8 -*-
"""앱을 진짜 마우스와 키보드로 다뤄 본다. (GitHub Actions 전용)"""
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.stdout.reconfigure(encoding="utf-8")
SAVE = Path("rec").resolve()
SAVE.mkdir(exist_ok=True)

from config import CONFIG  # noqa: E402
CONFIG.data["save_dir"] = str(SAVE)
CONFIG.save = lambda: True
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
import app as A  # noqa: E402
import toast  # noqa: E402

U = ctypes.WinDLL("user32")
back = subprocess.Popen([sys.executable, str(ROOT / "시험" / "back.py")])
time.sleep(3)
me = A.CaptureApp(sys.argv[:1])
said = []
real_notify = me.notify
me.notify = lambda t, x="", *a, **k: (said.append((t, x)),
                                      real_notify(t, x, *a, **k))[1]
A.MessageBox.warning = staticmethod(
    lambda *a, **k: print("경고창!", a[1:], flush=True))


def key(*codes):
    for c in codes:
        U.keybd_event(c, 0, 0, 0)
    for c in reversed(codes):
        U.keybd_event(c, 0, 2, 0)


def at(x, y):
    U.SetCursorPos(int(x), int(y))


def click(widget):
    p = widget.mapToGlobal(widget.rect().center())
    at(p.x(), p.y())
    yield .15
    U.mouse_event(2, 0, 0, 0, 0)
    yield .1
    U.mouse_event(4, 0, 0, 0, 0)
    yield .1


def drag(x1, y1, x2, y2):
    at(x1, y1)
    yield .2
    U.mouse_event(2, 0, 0, 0, 0)
    for i in range(1, 11):
        at(x1 + (x2 - x1) * i / 10, y1 + (y2 - y1) * i / 10)
        yield .03
    U.mouse_event(4, 0, 0, 0, 0)
    yield .4


def button(text):
    bar = me.overlay.overlays[0].bar
    import ui
    return [b for b in bar.findChildren(ui.IconButton) if b.text() == text][0]


def left():
    return sorted(p.name for p in SAVE.rglob("*") if p.is_file())


def steps():
    print("화면", [(s.geometry().getRect(), s.devicePixelRatio())
                 for s in QGuiApplication.screens()])
    yield 1
    key(0x11, 0x12, 0x52)                       # Ctrl+Alt+R
    yield 1.2
    print("1 단축키로 선택 화면", me.overlay is not None)
    yield from drag(100, 120, 701, 521)
    yield from click(button("녹화"))
    at(400, 550 - 40)
    yield 3.5
    bar = me.recording.bar
    print("1 녹화 중", bar.clock.text(), bar.geometry().getRect(),
          me.recording.outline.geometry().getRect(), left())
    yield from click(bar.done)
    yield 2
    print("1 끝", me.recording, said[-1:], left())
    print("1 클립보드", [u.toLocalFile() for u in
                     QGuiApplication.clipboard().mimeData().urls()])
    toast.clear()
    me.toggle_record()
    yield 1.2
    yield from drag(100, 120, 500, 420)
    key(0x52)
    yield 1.5
    print("2 녹화 중", me.recording is not None)
    yield from click(me.recording.bar.drop)
    yield 1.5
    print("2 버린 뒤", me.recording, said[-1:], left())
    toast.clear()
    me.toggle_record()
    yield 1.2
    yield from drag(0, 0, 1023, 767)
    key(0x0D)                                   # Enter
    yield 1.5
    print("3 화면 전체 막대 자리", me.recording.bar.geometry().getRect())
    at(500, 300)
    yield 1
    key(0x11, 0x12, 0x52)
    yield 2
    print("3 끝", me.recording, said[-1:], left())
    toast.clear()
    me.toggle_record()
    yield 1.2
    yield from drag(100, 100, 140, 400)         # 너무 좁다
    key(0x52)
    yield 1
    print("4 좁은 영역", me.recording, said[-1:])
    import movie
    real, seen = movie.Movie.add, [0]

    def broken(self, bits, number):
        seen[0] += 1
        if seen[0] > 45:
            raise OSError("디스크 가득 참 흉내")
        real(self, bits, number)
    movie.Movie.add = broken
    me.toggle_record()
    yield 1.2
    yield from drag(200, 200, 600, 500)
    key(0x52)
    yield 4
    print("4-2 도중에 문제", me.recording, said[-1:])
    movie.Movie.add = real
    toast.clear()
    me.toggle_record()
    yield 1.2
    yield from drag(200, 200, 600, 500)
    key(0x52)
    yield 2
    print("5 녹화 중에 끄기", me.recording is not None, flush=True)
    t = time.time()
    me.quit()
    print("5 끔 %.1f초" % (time.time() - t), left(), flush=True)


walk = steps()


def go():
    try:
        wait = next(walk)
    except StopIteration:
        return done()
    except Exception:
        import traceback
        traceback.print_exc()
        return done()
    QTimer.singleShot(int(wait * 1000), go)


def done():
    sys.stdout.flush()
    back.kill()
    os._exit(0)


QTimer.singleShot(500, go)
QTimer.singleShot(60000, lambda: (print("너무 오래 걸림"), done()))
me.run()
back.kill()
