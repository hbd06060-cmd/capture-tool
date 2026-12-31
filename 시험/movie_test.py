# -*- coding: utf-8 -*-
"""진짜 윈도우에서 녹화 엔진을 돌려 본다. (GitHub Actions 전용)"""
import ctypes
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.stdout.reconfigure(encoding="utf-8")
OUT = Path("out")
OUT.mkdir(exist_ok=True)

import movie  # noqa: E402
import winutil  # noqa: E402

winutil.set_dpi_aware()
user = ctypes.WinDLL("user32")
W, H = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
print("화면", W, H, sys.getwindowsversion())

import tkinter as tk  # noqa: E402
root = tk.Tk()
root.overrideredirect(True)
root.geometry("%dx%d+0+0" % (W, H))
root.attributes("-topmost", True)
page = tk.Canvas(root, bg="white", highlightthickness=0)
page.pack(fill="both", expand=True)
for y in range(0, H, 18):
    page.create_text(8, y, anchor="nw", font=("Malgun Gothic", 10),
                     text="화면 녹화 시험 The quick brown fox 0123456789 " * 3,
                     fill=["black", "red", "blue", "green", "#707070"]
                     [y // 18 % 5])
for i, c in enumerate(["red", "lime", "blue", "yellow", "cyan", "magenta",
                       "#404040", "#00ffa3"]):
    page.create_rectangle(200 + i * 60, 300, 250 + i * 60, 350, fill=c,
                          outline=c)
box = page.create_rectangle(0, 500, 40, 540, fill="orange", outline="orange")
begin = time.perf_counter()


def turn():
    x = int((time.perf_counter() - begin) * 100) % 600
    page.coords(box, x, 500, x + 40, 540)
    root.after(10, turn)


turn()


def work():
    time.sleep(1)
    for name, rect, secs in (("a", (100, 101, 801, 601), 6),
                             ("b", (0, 0, W, H), 6),
                             ("c", (190, 290, 70, 71), 2)):
        for mode in ("sw", "hw"):
            path = OUT / ("%s_%s.mp4" % (name, mode))
            movie.BIG_AREA = 2560 * 1440 if mode == "sw" else 0
            screen = movie.Screen(rect[:2] + movie.fit(*rect[2:]), None)
            screen.grab()
            size = movie.fit(*rect[2:])
            raw = ctypes.string_at(screen.bits, screen.bytes)
            (OUT / ("%s_%s_%dx%d.bgr0" % (name, mode, *size))).write_bytes(raw)
            screen.close()
            t = time.perf_counter()
            try:
                out = movie.record(rect, path, lambda: time.perf_counter()
                                   - t > secs, None)
                print(name, mode, out, "%.2f초 걸림" % (time.perf_counter()-t),
                      os.path.getsize(path), flush=True)
            except Exception as exc:
                print(name, mode, "실패", repr(exc), flush=True)
    for hw in (0, 1):
        for q in (0, 1):
            try:
                m = movie.Movie(OUT / ("d%d%d.mp4" % (hw, q)), 1280, 720, 30,
                                hw, q)
                m._shut()
                print("열기 하드웨어", hw, "품질", q, "됨", flush=True)
            except Exception as exc:
                print("열기 하드웨어", hw, "품질", q, repr(exc), flush=True)
    for w, h in ((1920, 1080), (2560, 1440), (3840, 2160)):
        for hw in (0, 1):
            m = movie.Movie(OUT / ("s%d%d.mp4" % (w, hw)), w, h, 30, hw, 1)
            noise = os.urandom(w * 4 * 40) * (h // 40 + 2)
            page = (ctypes.c_char * (len(noise))).from_buffer_copy(noise)
            t = time.perf_counter()
            for n in range(40):
                m.add(ctypes.addressof(page) + n * w * 4 % (w * 160), n)
            m.close()
            print("속도 %dx%d 하드웨어 %d: 한 장 %.0fms" % (
                w, h, hw, (time.perf_counter() - t) * 25), flush=True)
    root.after(0, root.destroy)


threading.Thread(target=work, daemon=True).start()
root.after(90000, root.destroy)
root.mainloop()
