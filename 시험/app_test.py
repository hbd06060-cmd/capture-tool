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


def press(text):
    """떠 있는 알림의 단추"""
    import ui
    t = toast._current["notice"]
    yield from click([b for b in t.findChildren(ui.IconButton) if b.text() == text][0])


def clip():
    return [u.toLocalFile() for u in QGuiApplication.clipboard().mimeData().urls()]


def begin(secs):
    me.toggle_record()
    yield 1.2
    yield from drag(100, 120, 701, 521)
    key(0x52)
    yield 1
    for i in range(int(secs * 10)):
        at(200 + i * 6 % 400, 300)
        yield .1


def steps():
    from PySide6.QtWidgets import QDialog, QApplication
    yield 1
    yield from begin(3)
    bar = me.recording.bar
    print("# 1 막대", bar.geometry().getRect())
    yield from click(bar.gif)
    for _ in range(40):
        yield .25
        if any("GIF" in t for t, _x in said): break
    print("1 막대의 움짤로:", said, left(), clip())
    said.clear(); toast.clear()
    yield from begin(3)
    yield from click(me.recording.bar.done)
    yield 1.5
    print("2 완료:", said, [b.text() for b in toast._current["notice"].findChildren(A.ui.IconButton if hasattr(A, "ui") else __import__("ui").IconButton)], toast._current["notice"].geometry().getRect())
    said.clear()
    yield from press("GIF로 저장")
    for _ in range(40):
        yield .25
        if said: break
    print("2 알림의 GIF로 저장:", said, left(), clip())
    mp4 = [p for p in SAVE.rglob("*.mp4")][0]
    said.clear(); toast.clear()
    me._make_gif(str(mp4), 4)
    yield .3
    w = [w for w in QApplication.topLevelWidgets() if w.isVisible() and isinstance(w, QDialog)]
    print("3 진행 창", [type(x).__name__ for x in w])
    w and w[0].reject()
    yield 1.5
    print("3 취소", said, left(), me._gif_worker)
    me._make_gif(str(mp4), 4)
    yield .1
    me.quit()
    print("4 만드는 중에 끄기", left(), flush=True)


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
