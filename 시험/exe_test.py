# -*- coding: utf-8 -*-
"""캡처도구.exe 를 윈도우가 받아 주는지 (WinError 193)."""
import subprocess
import time
from pathlib import Path

for name, rev in (("고치기 전", "65a9268~1"), ("고친 것", "HEAD")):
    folder = Path("exe_" + rev[:4])
    folder.mkdir(exist_ok=True)
    data = subprocess.run(["git", "show", rev + ":캡처도구.exe"],
                          capture_output=True, check=True).stdout
    path = folder / "캡처도구.exe"
    path.write_bytes(data)
    try:
        p = subprocess.Popen([str(path.resolve())])
        time.sleep(2)
        print(name, "켜짐, 상태", p.poll())
        p.kill()
    except OSError as exc:
        print(name, "안 켜짐:", exc)
