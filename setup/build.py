# -*- coding: utf-8 -*-
"""설치 파일(캡처도구_설치.exe)을 만든다. 리눅스에서 돌린다.

    apt-get install nsis gcc-mingw-w64-x86-64-win32
    python3 setup/build.py <작업 폴더>

파이썬 · PySide6 · 윈도우 글자 인식 부품을 공식 저장소(nuget, PyPI)에서 받아
캡처도구가 쓰는 것만 추리고, 지금 저장소의 앱과 함께 exe 하나로 묶는다.
"""
import fnmatch
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PYTHON = "3.12.8"
PYTHON_URL = ("https://api.nuget.org/v3-flatcontainer/python/%s/python.%s"
              ".nupkg" % (PYTHON, PYTHON))
QT = ["PySide6_Essentials==6.8.1", "shiboken6==6.8.1"]
OCR = ["winrt-runtime", "winrt-Windows.Foundation",
       "winrt-Windows.Foundation.Collections", "winrt-Windows.Globalization",
       "winrt-Windows.Graphics.Imaging", "winrt-Windows.Media.Ocr",
       "winrt-Windows.Storage.Streams"]

# 캡처도구가 쓰지 않는 것
DROP_PYTHON = ["include/*", "libs/*", "Lib/test/*", "Lib/idlelib/*",
               "Lib/tkinter/*", "Lib/turtledemo/*", "Lib/lib2to3/*",
               "Lib/ensurepip/*", "Lib/pydoc_data/*", "Lib/site-packages/*",
               "*.pdb", "DLLs/sqlite3.dll", "DLLs/_sqlite3.pyd",
               "DLLs/_msi.pyd", "DLLs/_test*", "*/__pycache__/*"]
KEEP_QT = ["*.py", "pyside6.abi3.dll", "msvcp140*.dll", "vcruntime140*.dll",
           "concrt140.dll",
           "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Network.dll",
           "Qt6PrintSupport.dll", "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd",
           "QtNetwork.pyd", "QtPrintSupport.pyd",
           "plugins/platforms/qwindows.dll", "plugins/styles/*",
           "plugins/imageformats/q[gijtw]*.dll",
           "translations/qtbase_ko.qm", "translations/qt_ko.qm"]


def fits(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def fetch(work):
    cache = work / "받은것"
    cache.mkdir(parents=True, exist_ok=True)
    python = cache / "python.zip"
    if not python.is_file():
        subprocess.run(["curl", "-sSfL", "-o", str(python), PYTHON_URL],
                       check=True)
    if not list(cache.glob("*.whl")):
        subprocess.run(
            [sys.executable, "-m", "pip", "download", "-q", "-d", str(cache),
             "--only-binary=:all:", "--no-deps", "--platform", "win_amd64",
             "--python-version", "3.12"] + QT + OCR + ["typing_extensions"],
            check=True)
    return python, sorted(cache.glob("*.whl"))


def make_runtime(python, wheels, runtime):
    with zipfile.ZipFile(python) as archive:
        for name in archive.namelist():
            inner = name[len("tools/"):]
            if not name.startswith("tools/") or name.endswith("/") or \
                    fits(inner, DROP_PYTHON):
                continue
            to = runtime / inner
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(archive.read(name))
    site = runtime / "Lib" / "site-packages"
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as archive:
            for name in archive.namelist():
                if name.endswith("/") or fnmatch.fnmatchcase(name, "*.pyi"):
                    continue
                if name.startswith("PySide6/") and \
                        not fits(name[len("PySide6/"):], KEEP_QT):
                    continue
                to = site / name
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(archive.read(name))


def main():
    work = Path(sys.argv[1]).resolve()
    payload = work / "payload"
    shutil.rmtree(payload, ignore_errors=True)
    payload.mkdir(parents=True)
    make_runtime(*fetch(work), payload / "runtime")
    (payload / "app").mkdir()
    for path in sorted((ROOT / "app").iterdir()):
        if path.suffix in (".py", ".pyw"):
            shutil.copy2(path, payload / "app")
    for name in ("캡처도구.exe", "버전정보.json", "사용설명서.html",
                 "먼저 읽어보세요.txt"):
        shutil.copy2(ROOT / name, payload)
    (payload / "setup").mkdir()
    for name in ("engine.py", "setup.pyw"):
        shutil.copy2(HERE / name, payload / "setup")

    sys.path.insert(0, str(ROOT / "app"))
    sys.dont_write_bytecode = True
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    holder = QGuiApplication([])
    import appicon
    from config import VERSION
    appicon.save_ico(str(work / "icon.ico"))
    del holder
    out = work / "캡처도구_설치.exe"
    splash = work / "splash"
    splash.mkdir(exist_ok=True)
    bar = subprocess.run(
        [sys.executable, str(HERE / "splash_image.py"),
         str(splash / "splash.png")], check=True, capture_output=True,
        text=True).stdout.split()[-4:]
    subprocess.run(
        ["x86_64-w64-mingw32-gcc", "-O2", "-s", "-municode", "-mwindows",
         "-finput-charset=UTF-8", "-o", str(splash / "splash.exe"),
         str(HERE / "splash.c")] +
        ["-DBAR_%s=%s" % pair for pair in zip("XYWH", bar)] +
        ["-lgdiplus", "-lgdi32"], check=True)

    # 진짜 윈도우는 칸 사이에 틈이 있는 exe 를 켜 주지 않는다 (Wine 은 켠다)
    import updater
    for exe in [splash / "splash.exe"] + sorted(payload.rglob("*.exe")):
        if not updater.sound_exe(exe):
            sys.exit("망가진 exe: %s" % exe)

    fast = ["-DFAST"] if "--fast" in sys.argv else []     # 시험용
    subprocess.run(["makensis", "-V2"] + fast + ["-INPUTCHARSET", "UTF8",
                    "-DVERSION=" + VERSION, "-DPAYLOAD=" + str(payload),
                    "-DSPLASH=" + str(splash),
                    "-DICON=" + str(work / "icon.ico"), "-DOUT=" + str(out),
                    str(HERE / "setup.nsi")], check=True)
    if not updater.sound_exe(out):
        sys.exit("망가진 exe: %s" % out)
    whole = sum(p.stat().st_size for p in payload.rglob("*") if p.is_file())
    print("%s  %.1fMB (풀면 %.0fMB)" % (
        out, out.stat().st_size / 1e6, whole / 1e6))


if __name__ == "__main__":
    main()
