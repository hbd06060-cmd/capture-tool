# -*- coding: utf-8 -*-
"""만들어진 동영상을 뜯어 본다."""
import base64
import io
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

FF = imageio_ffmpeg.get_ffmpeg_exe()


def info(path):
    text = subprocess.run([FF, "-i", str(path)], capture_output=True).stderr
    return [l.strip() for l in text.decode("utf-8", "replace").splitlines()
            if "Video:" in l or "Duration:" in l]


def frames(path, w, h):
    raw = subprocess.run([FF, "-v", "error", "-i", str(path), "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def psnr(a, b):
    err = np.mean((a.astype(float) - b.astype(float)) ** 2)
    return 99.0 if err == 0 else 10 * np.log10(65025 / err)


def show(name, picture):
    out = io.BytesIO()
    Image.fromarray(picture).save(out, "PNG", optimize=True)
    data = base64.b64encode(out.getvalue()).decode()
    for i in range(0, len(data), 2000):
        print("PNG:%s:%s" % (name, data[i:i + 2000]))


if __name__ == "__main__":
    for raw in sorted(Path("out").glob("*.bgr0")):
        name, mode, size = raw.stem.split("_")
        w, h = map(int, size.split("x"))
        path = raw.with_name("%s_%s.mp4" % (name, mode))
        real = np.frombuffer(raw.read_bytes(), np.uint8).reshape(
            h, w, 4)[::-1, :, 2::-1]
        got = frames(path, w, h)
        still = slice(0, 380 if name == "a" else 480)
        print(name, mode, info(path), "장", len(got))
        print("   원본과 차이 PSNR", ["%.1f" % psnr(real[still], got[i][still])
                                 for i in (0, 5, 30, len(got) - 1)
                                 if i < len(got)])
        if name == "b":
            for i in range(8):
                print("   색", real[325, 225 + i * 60], got[30][325, 225 + i * 60])
            spots = []
            for f in got[::30]:
                hit = np.where((f[520, :, 0] > 220) & (f[520, :, 2] < 80)
                               & (f[520, :, 1] > 120))[0]
                spots.append(int(hit.min()) if len(hit) else -1)
            print("   1초마다 상자 위치", spots)
        if name == "a" and mode == "sw":
            a, b = real[0:200, 0:330], got[40][0:200, 0:330]
            show("cmp", np.concatenate([a, b], 1))
