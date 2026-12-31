# -*- coding: utf-8 -*-
"""시험용 배경 화면 — 글자와 색, 움직이는 상자."""
import ctypes
import time
import tkinter as tk

ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
user = ctypes.WinDLL("user32")
W, H = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
root = tk.Tk()
root.overrideredirect(True)
root.geometry("%dx%d+0+0" % (W, H))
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
root.mainloop()
