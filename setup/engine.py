# -*- coding: utf-8 -*-
"""설치 프로그램이 실제로 하는 일 — 찾기 · 받기 · 깔기 · 치우기.

화면(setup.pyw)과 떼어 놓아서 따로 시험할 수 있다.

지키는 것
  * 새 설치가 제자리에 놓인 다음에야 예전 것을 치운다. 중간에 실패하면
    쓰던 것이 그대로 남는다.
  * 캡처도구가 만든 것만 치운다. 폴더 안에 모르는 파일이 있으면 남긴다.
  * 치울 때는 지우지 않고 휴지통으로 보낸다.
"""
import ctypes
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import updater
import winutil

IS_WIN = winutil.IS_WIN
NAME = "캡처도구"
LAUNCHER = NAME + ".exe"
REMOVER = "제거.exe"
SETTINGS = "설정.json"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

# 캡처도구가 만든 것들. 이 밖의 것은 절대 치우지 않는다.
OUR_DIRS = {"app", "runtime", "자료"}
OUR_FILES = {LAUNCHER, REMOVER, SETTINGS, "버전정보.json", "사용설명서.html",
             "먼저 읽어보세요.txt", "오류기록.txt", ".gitignore",
             ".write_test", "desktop.ini"}
# 다시 깔 때 옮겨 오는 것
KEEP = (SETTINGS, "오류기록.txt", "자료/최근기록.json", "자료/임시보관",
        "자료/업데이트토큰.txt", "자료/실행기록.txt")

STAGE = ".설치중"
ASIDE = ".이전"


class SetupError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 한국어 오류."""


def same(a, b):
    return os.path.normcase(os.path.normpath(str(a))) == \
        os.path.normcase(os.path.normpath(str(b)))


def inside(path, folder):
    path = os.path.normcase(os.path.normpath(str(path)))
    folder = os.path.normcase(os.path.normpath(str(folder)))
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


# ============================================================ 찾기
class Found:
    """찾아낸 캡처도구 하나."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.version = updater._version_in(self.folder / "app" / "config.py")
        self.used = 0.0                    # 마지막으로 쓴 때
        for name in (SETTINGS, "자료/실행기록.txt", "자료/최근기록.json",
                     LAUNCHER):
            try:
                self.used = max(self.used,
                                (self.folder / name).stat().st_mtime)
            except OSError:
                pass
        self.source_copy = (self.folder / ".git").exists()
        self.running = False
        self.autostart = False

    @property
    def can_update(self):
        """코드만 바꿔 끼울 수 있는 온전한 설치인지."""
        return bool(self.version) and self.python().is_file()

    def python(self):
        return self.folder / "runtime" / "python.exe"


def is_install(folder):
    folder = Path(folder)
    try:
        if (folder / "app" / "main.pyw").is_file():
            return "캡처도구" in (folder / "app" / "config.py").read_text(
                encoding="utf-8", errors="replace")[:600]
        return (folder / LAUNCHER).is_file() and (
            (folder / "runtime").is_dir() or (folder / SETTINGS).is_file())
    except OSError:
        return False


_SKIP = {"$recycle.bin", "system volume information", "windows", "windows.old",
         "$windows.~bt", "$windows.~ws", "recovery", "windowsapps", "winsxs",
         "node_modules", ".git", "__pycache__", "site-packages",
         "$winreagent", "msocache"}
# 다른 프로그램들의 자리라 바로 아래 칸까지만 본다 (빠르게 찾을 때)
_SHALLOW = {"program files", "program files (x86)", "programdata", "appdata",
            "steamapps", "steamlibrary", "riot games", "epic games",
            "xboxgames", "intel", "amd", "nvidia", "drivers"}
DEPTH = 6                 # 빠르게 찾을 때 내려가 보는 깊이
WORKERS = 8


def drives():
    """이 컴퓨터에 붙은 저장장치 (USB 메모리·네트워크 제외)."""
    if not IS_WIN:
        return []
    kernel32 = ctypes.WinDLL("kernel32")
    mask = kernel32.GetLogicalDrives()
    out = []
    for index in range(26):
        root = "%s:\\" % chr(65 + index)
        if mask >> index & 1 and \
                kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) == 3:
            out.append(root)
    return out


def shell_folder(key, fallback):
    """바탕화면처럼 사용자가 옮겼을 수 있는 폴더의 진짜 자리."""
    try:
        import winreg
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer"
                r"\User Shell Folders") as handle:
            path = os.path.expandvars(winreg.QueryValueEx(handle, key)[0])
            if os.path.isdir(path):
                return Path(path)
    except Exception:
        pass
    return Path.home() / fallback


def _likely_places():
    """먼저 들여다볼 곳. 대개 여기서 다 나온다."""
    places = [default_target().parent,
              shell_folder("{374DE290-123F-4565-9164-39C4925E467B}",
                           "Downloads"),
              shell_folder("Desktop", "Desktop"),
              shell_folder("Personal", "Documents")]
    return [str(p) for p in places if p.is_dir()]


def _registered():
    """자동 실행과 앱 목록에 적힌 폴더."""
    out = []
    command = winutil.get_autostart_command(NAME)
    target = winutil._first_path(command)
    if target:
        folder = Path(target).parent
        out += [folder, folder.parent]     # runtime\\pythonw.exe 인 경우
    where = installed_entry().get("InstallLocation")
    if where:
        out.append(Path(where))
    return out


def _look(jobs):
    """폴더 몇 개를 들여다본다. [(폴더, 캡처도구인지, 더 볼 폴더들)]"""
    out = []
    for folder, left in jobs:
        names, deeper = set(), []
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    name = entry.name
                    names.add(name)
                    try:
                        if not entry.is_dir(follow_symlinks=False) or \
                                entry.is_junction():
                            continue
                    except OSError:
                        continue
                    low = name.lower()
                    if low in _SKIP:
                        continue
                    rest = left
                    if left is not None:
                        if left <= 0 or low.startswith("."):
                            continue
                        rest = min(left - 1, 1) if low in _SHALLOW \
                            else left - 1
                    deeper.append((entry.path, rest))
        except OSError:
            pass
        mine = ("app" in names or LAUNCHER in names) and is_install(folder)
        # 찾은 것의 안쪽은 보지 않는다 (백업 속의 옛 코드까지 세지 않게)
        out.append((folder, mine, [] if mine else deeper))
    return out


def scan(roots=None, tell=None, stop=None, ignore=(), quick=None,
         thorough=False):
    """저장장치를 훑어 캡처도구 폴더를 모두 찾는다.

    하나를 찾아도 멈추지 않고 모든 드라이브를 본다. 여러 갈래로
    나눠 보고, 다른 프로그램의 속처럼 있을 리 없는 곳은 건너뛴다.
    thorough 면 건너뛰지 않고 샅샅이 본다.

    tell(드라이브, 폴더, 훑은 폴더 수, 찾은 목록) 을 가끔 부르고,
    stop() 이 참이면 거기서 멈춘다.
    """
    from concurrent.futures import ThreadPoolExecutor
    found, seen = [], set()
    ignore = [str(p) for p in ignore]
    count, last = 0, 0.0

    def add(folder):
        if not any(same(folder, f.folder) for f in found):
            found.append(Found(folder))

    if quick is None:
        quick = _registered() if IS_WIN else []
    for folder in quick:
        if not any(inside(folder, p) for p in ignore) and is_install(folder):
            add(folder)
    if roots is None:
        roots = _likely_places() + drives()
    depth = None if thorough else DEPTH
    with ThreadPoolExecutor(WORKERS) as pool:
        for root in roots:
            level = [(str(root), depth)]
            while level:
                jobs = []
                for folder, left in level:
                    mark = os.path.normcase(folder).rstrip("\\/")
                    if mark not in seen and \
                            not any(inside(folder, p) for p in ignore):
                        seen.add(mark)
                        jobs.append((folder, left))
                level = []
                parts = [jobs[i:i + 48] for i in range(0, len(jobs), 48)]
                for start in range(0, len(parts), WORKERS * 2):
                    if stop is not None and stop():
                        return finish(found)
                    for done in pool.map(_look,
                                         parts[start:start + WORKERS * 2]):
                        for folder, mine, deeper in done:
                            count += 1
                            if mine:
                                add(folder)
                            level.extend(deeper)
                        now = time.time()
                        if tell is not None and done and now - last > .05:
                            last = now
                            tell(str(root), done[-1][0], count, found)
    if tell is not None:
        tell("", "", count, found)
    return finish(found)


def finish(found):
    """실행 중인지, 자동 실행인지 표시하고 최근에 쓴 순서로 놓는다."""
    exes = [path for _pid, path in processes()]
    auto = winutil._first_path(winutil.get_autostart_command(NAME))
    for item in found:
        item.running = any(inside(path, item.folder) for path in exes)
        item.autostart = bool(auto) and inside(auto, item.folder)
    found.sort(key=lambda f: (f.running, f.used), reverse=True)
    return found


# ============================================================ 실행 중인 것
def _kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    ptr, num = ctypes.c_void_p, ctypes.c_uint32
    k.OpenProcess.restype = ptr
    k.OpenProcess.argtypes = [num, ctypes.c_int, num]
    k.CloseHandle.argtypes = [ptr]
    k.TerminateProcess.argtypes = [ptr, ctypes.c_uint]
    k.WaitForSingleObject.argtypes = [ptr, num]
    k.QueryFullProcessImageNameW.argtypes = [
        ptr, num, ctypes.c_wchar_p, ctypes.POINTER(num)]
    k.K32EnumProcesses.argtypes = [ptr, num, ctypes.POINTER(num)]
    return k


def processes():
    """[(번호, 실행 파일 경로)] — 볼 수 있는 것만."""
    if not IS_WIN:
        return []
    k = _kernel()
    ids = (ctypes.c_uint32 * 8192)()
    got = ctypes.c_uint32(0)
    if not k.K32EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(got)):
        return []
    out = []
    for pid in ids[:got.value // 4]:
        if not pid or pid == os.getpid():
            continue
        handle = k.OpenProcess(0x1000, 0, pid)
        if not handle:
            continue
        try:
            size = ctypes.c_uint32(1024)
            text = ctypes.create_unicode_buffer(1024)
            if k.QueryFullProcessImageNameW(handle, 0, text,
                                            ctypes.byref(size)):
                out.append((pid, text.value))
        finally:
            k.CloseHandle(handle)
    return out


def _alive(folders):
    return [(pid, path) for pid, path in processes()
            if any(inside(path, folder) for folder in folders)]


def ask_to_quit(python, main):
    """떠 있는 캡처도구에게 끄라고 부탁한다 (v1.13.8 부터 알아듣는다)."""
    try:
        subprocess.run([str(python), str(main), "--quit"], timeout=70,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, **updater._hidden())
    except Exception:
        pass


def stop_running(items, python=None, main=None):
    """이 폴더들에서 돌고 있는 캡처도구를 끈다."""
    if not IS_WIN:
        return
    folders = [i.folder for i in items]
    if not _alive(folders):
        return
    if python and any(updater.parse_version(i.version) >= (1, 13, 8)
                      for i in items if i.running):
        ask_to_quit(python, main)
        time.sleep(.8)
    k = _kernel()
    for _ in range(3):
        alive = _alive(folders)
        if not alive:
            return
        # 실행기부터 끈다. 안쪽 파이썬을 먼저 끄면 실행기가 놀라서
        # '예상치 못하게 종료' 창을 띄운다.
        alive.sort(key=lambda one: not one[1].lower().endswith(
            LAUNCHER.lower()))
        for pid, _path in alive:
            handle = k.OpenProcess(0x100001, 0, pid)     # 끄기 + 기다리기
            if handle:
                k.TerminateProcess(handle, 0)
                k.WaitForSingleObject(handle, 4000)
                k.CloseHandle(handle)
        time.sleep(.4)
    if _alive(folders):
        raise SetupError("실행 중인 캡처도구를 끄지 못했습니다.\n"
                         "시계 옆 캡처도구 아이콘을 오른쪽 클릭해 "
                         "[종료]를 누른 뒤 다시 시도해 주세요.")


# ============================================================ 최신 버전 받기
def fetch_latest(bundled, progress=None):
    """가장 새 코드를 받아 (폴더, 버전) 을 돌려준다.

    받은 것보다 설치 파일에 든 것이 더 새로우면 그것을 쓴다.
    인터넷이 안 되면 updater.UpdateError.
    """
    zip_path = updater.download(progress)
    folder = updater.work_dir() / updater.EXTRACT_NAME
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    if not (updater._unzip_python(zip_path, folder) or
            updater._unzip_tar(zip_path, folder)):
        raise updater.UpdateError("압축을 풀 도구를 찾지 못했습니다.")
    inner = [c for c in folder.iterdir() if c.is_dir()]
    root = inner[0] if len(inner) == 1 else folder
    version = updater._version_in(root / "app" / "config.py")
    if not version or not (root / "app" / "main.pyw").is_file():
        raise updater.UpdateError("받은 파일이 캡처도구가 아닌 것 같습니다.")
    mine = updater._version_in(Path(bundled) / "app" / "config.py")
    if updater.is_newer(mine, version):
        return Path(bundled), mine
    return root, version


# ============================================================ 업데이트만
def update(item, source, remover=None):
    """찾은 것 하나의 프로그램 파일만 새 것으로 바꾼다. 설정은 그대로."""
    from config import CONFIG
    CONFIG.path = item.folder / SETTINGS        # 백업이 그 폴더에 남도록
    updater.VERSION = item.version or "모름"
    result = updater.install(source, item.folder, item.python())
    if remover and Path(remover).is_file():
        try:
            updater.copy_file(remover, item.folder / REMOVER)
        except OSError:
            pass
        spare, mine = Path(remover).parent / LAUNCHER, item.folder / LAUNCHER
        try:                   # 쓰던 실행기도 받은 것도 망가졌을 때
            if not updater.sound_exe(mine) and updater.sound_exe(spare):
                updater.copy_file(spare, mine)
        except OSError:
            pass
    return result


# ============================================================ 깔기
def default_target():
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local")
    return Path(base) / "Programs" / NAME


def leftover(target):
    """제거하면서 '설정은 남기기' 를 고른 자리인지. (이어받을 설정이 있다)"""
    return (Path(target) / SETTINGS).is_file() and not is_install(target)


def check_target(target, found):
    """여기에 깔아도 되는지. 안 되면 SetupError."""
    target = Path(target)
    for item in found:
        if inside(target, item.folder) and not same(target, item.folder):
            raise SetupError("예전 캡처도구 폴더 안쪽입니다. "
                             "다른 곳을 골라 주세요.")
        if same(target, item.folder):
            return
    try:
        inner = list(target.iterdir()) if target.exists() else []
        if inner and not (leftover(target) and all(map(is_ours, inner))):
            raise SetupError("이 폴더에는 이미 다른 파일이 있습니다.\n%s\n"
                             "다른 곳을 골라 주세요." % target)
        target.parent.mkdir(parents=True, exist_ok=True)
        probe = target.parent / (".%d.tmp" % os.getpid())
        probe.write_text("1")
        probe.unlink()
    except SetupError:
        raise
    except OSError as exc:
        raise SetupError("이 폴더에는 쓸 수 없습니다. 다른 곳을 골라 "
                         "주세요.\n(%s)" % exc) from exc


def _copy_tree(source, target, tell=None):
    files = [p for p in Path(source).rglob("*") if p.is_file()]
    for index, path in enumerate(files):
        to = Path(target) / path.relative_to(source)
        to.parent.mkdir(parents=True, exist_ok=True)
        updater.copy_file(path, to)
        if tell is not None and index % 25 == 0:
            tell(index / max(1, len(files)))


def build(target, source, runtime, remover=None, tell=None):
    """새 설치를 target 옆의 임시 폴더에 모두 만들고, 켜지는지 시험한다."""
    target = Path(target)
    stage = target.with_name(target.name + STAGE)
    shutil.rmtree(stage, ignore_errors=True)
    try:
        stage.mkdir(parents=True)
        _copy_tree(runtime, stage / "runtime", tell)
        for new_file, relative in updater._planned_files(Path(source)):
            to = stage / relative
            to.parent.mkdir(parents=True, exist_ok=True)
            updater.copy_file(new_file, to)
        # 받은 실행기가 망가져 있으면 설치 파일에 든 것을 쓴다
        spare = Path(runtime).parent / LAUNCHER
        good = [p for p in (Path(source) / LAUNCHER, spare)
                if updater.sound_exe(p)]
        if not good:
            raise SetupError("캡처도구.exe 가 온전하지 않아 설치를 "
                             "멈췄습니다. 바뀐 것은 없습니다.")
        updater.copy_file(good[0], stage / LAUNCHER)
        if remover and Path(remover).is_file():
            updater.copy_file(remover, stage / REMOVER)
        (stage / "자료").mkdir(exist_ok=True)
        if IS_WIN:
            updater._try_start(stage, stage / "runtime" / "python.exe")
    except (updater.UpdateError, SetupError):
        shutil.rmtree(stage, ignore_errors=True)
        raise
    except OSError as exc:
        shutil.rmtree(stage, ignore_errors=True)
        raise SetupError("파일을 복사하지 못했습니다. 저장 공간이 모자라거나 "
                         "백신이 막고 있을 수 있습니다.\n(%s)" % exc) from exc
    return stage


def carry_over(old, stage, target):
    """예전 설정과 최근 기록을 새 설치로 옮겨 적는다."""
    old, stage, target = Path(old), Path(stage), Path(target)
    for name in KEEP:
        source, to = old / name, stage / name
        try:
            if source.is_dir():
                shutil.copytree(source, to, dirs_exist_ok=True,
                                copy_function=updater.copy_file)
            elif source.is_file():
                to.parent.mkdir(parents=True, exist_ok=True)
                updater.copy_file(source, to)
        except OSError:
            pass
    # 임시 보관 그림의 자리가 바뀌었으니 최근 기록도 새 자리를 가리키게
    index = stage / "자료" / "최근기록.json"
    try:
        items = json.loads(index.read_text(encoding="utf-8"))
        store = old / "자료" / "임시보관"
        for item in items:
            if inside(item.get("path", ""), store):
                item["path"] = str(target / "자료" / "임시보관" /
                                   Path(item["path"]).name)
        index.write_text(json.dumps(items, ensure_ascii=False, indent=1),
                         encoding="utf-8")
    except Exception:
        pass


def swap_in(stage, target):
    """만들어 둔 것을 제자리에 놓는다. 있던 것은 옆으로 비켜 둔다.

    돌려주는 값: 비켜 둔 폴더 (없었으면 None). 실패하면 원래대로 둔다.
    """
    stage, target = Path(stage), Path(target)
    aside = None
    try:
        if target.exists():
            aside = target.with_name(target.name + ASIDE)
            number = 2
            while aside.exists():
                aside = target.with_name("%s%s%d" % (target.name, ASIDE,
                                                     number))
                number += 1
            os.rename(target, aside)
        os.rename(stage, target)
    except OSError as exc:
        if aside is not None and aside.exists() and not target.exists():
            os.rename(aside, target)
        shutil.rmtree(stage, ignore_errors=True)
        raise SetupError(
            "폴더를 바꾸지 못했습니다. 그 폴더를 열어 둔 창이 있으면 닫고 "
            "다시 시도해 주세요.\n(%s)" % exc) from exc
    if aside is not None:
        for path in list(aside.iterdir()):        # 모르는 파일은 돌려놓는다
            if not is_ours(path) and not (target / path.name).exists():
                try:
                    os.rename(path, target / path.name)
                except OSError:
                    pass
        saves = _save_dir(aside)                  # 저장 폴더가 '자료' 안이면
        if saves and inside(saves, target) and not same(saves, target):
            part = os.path.relpath(str(saves), str(target))
            if (aside / part).is_dir() and not (target / part).exists():
                try:
                    (target / part).parent.mkdir(parents=True, exist_ok=True)
                    os.rename(aside / part, target / part)
                except OSError:
                    pass
    return aside


# ============================================================ 치우기
def is_ours(path):
    return path.name in (OUR_DIRS if path.is_dir() else OUR_FILES)


def _save_dir(folder):
    """그 설치의 설정에 적힌 캡처 저장 폴더."""
    try:
        raw = json.loads((Path(folder) / SETTINGS).read_text(
            encoding="utf-8")).get("save_dir")
        return Path(raw) if raw else None
    except Exception:
        return None


def trash(paths):
    """휴지통으로 보낸다. 하나라도 남으면 False."""
    paths = [str(p) for p in paths]
    if not paths:
        return True
    if not IS_WIN:                               # 개발 컴퓨터에서 시험할 때
        for path in paths:
            shutil.rmtree(path) if os.path.isdir(path) else os.unlink(path)
        return True
    for attempt in range(3):
        left = [p for p in paths if os.path.exists(p)]
        if not left:
            return True
        if attempt:
            time.sleep(1)
        winutil.move_to_recycle_bin(left)
    return not any(os.path.exists(p) for p in paths)


def clear_out(folder, saves=()):
    """예전 설치 폴더를 치운다.

    saves 는 캡처 그림이 저장되는 폴더들 — 그게 이 안에 있으면 남긴다.
    돌려주는 값: (다 치웠는지, 남겨 둔 파일 이름들)
    """
    folder = Path(folder)
    if not folder.is_dir():
        return True, []
    saves = [s for s in list(saves) + [_save_dir(folder)] if s]
    ours, kept = [], []
    for path in folder.iterdir():
        if is_ours(path) and not any(inside(s, path) for s in saves):
            ours.append(path)
        else:
            kept.append(path.name)
    if kept or any(same(s, folder) for s in saves):
        return trash(ours), kept
    done = trash([folder])
    if done:
        try:              # 압축을 풀 때 생긴 바깥 폴더도 비었으면 치운다
            if folder.parent.name.startswith(NAME):
                folder.parent.rmdir()
        except OSError:
            pass
    return done, []


# ============================================================ 윈도우에 등록
def installed_entry():
    out = {}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            winutil.UNINSTALL_KEY) as key:
            for name in ("InstallLocation", "DisplayVersion"):
                out[name] = winreg.QueryValueEx(key, name)[0]
    except Exception:
        pass
    return out


def register(target, version):
    """설정 > 앱 목록에 올린다. 거기서 제거할 수 있다."""
    if not IS_WIN:
        return
    import winreg
    target = Path(target)
    size = 0
    for path in target.rglob("*"):
        try:
            size += path.stat().st_size if path.is_file() else 0
        except OSError:
            pass
    remover = '"%s"' % (target / REMOVER)
    values = {"DisplayName": NAME, "DisplayVersion": version,
              "Publisher": NAME, "InstallLocation": str(target),
              "DisplayIcon": str(target / LAUNCHER),
              "UninstallString": remover,
              "InstallDate": time.strftime("%Y%m%d"),
              "NoModify": 1, "NoRepair": 1,
              "EstimatedSize": size // 1024}
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                          winutil.UNINSTALL_KEY) as key:
        for name, value in values.items():
            kind = winreg.REG_DWORD if isinstance(value, int) \
                else winreg.REG_SZ
            winreg.SetValueEx(key, name, 0, kind, value)


ABOUT = "화면 캡처 · 편집 · 핀 고정"


def _link_places():
    roaming = Path(os.environ.get("APPDATA") or Path.home())
    start = winutil.start_menu_link()
    places = [shell_folder("Desktop", "Desktop"),
              roaming / "Microsoft" / "Internet Explorer" / "Quick Launch" /
              "User Pinned" / "TaskBar",
              roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" /
              "Startup"]
    if start:
        places.append(Path(start).parent)
    return places


def fix_links(gone, launcher, places=None):
    """없어진 폴더를 가리키던 바로가기를 새 자리로 고친다. 고친 개수."""
    marks = [str(Path(f) / LAUNCHER).lower() for f in gone]
    fixed = 0
    for place in places if places is not None else _link_places():
        try:
            links = [p for p in Path(place).iterdir()
                     if p.suffix.lower() == ".lnk"]
        except OSError:
            continue
        for link in links:
            try:
                raw = link.read_bytes()
            except OSError:
                continue
            texts = [raw[skip:].decode("utf-16-le", "ignore").lower()
                     for skip in (0, 1)]
            if any(mark in text for mark in marks for text in texts):
                fixed += winutil.make_shortcut(str(link), str(launcher),
                                               about=ABOUT)
    return fixed


def hook_up(target, version, autostart=None, desktop=False):
    """시작 메뉴 · 바탕화면 · 자동 실행 · 앱 목록을 이 설치로 맞춘다."""
    target = Path(target)
    launcher = target / LAUNCHER
    register(target, version)
    linked = winutil.set_start_menu(True, str(launcher), NAME)
    if desktop:
        winutil.make_shortcut(
            str(shell_folder("Desktop", "Desktop") / (NAME + ".lnk")),
            str(launcher), about=ABOUT)
    if autostart is not None:
        winutil.set_autostart(autostart, NAME, '"%s"' % launcher)
    path = target / SETTINGS
    try:
        data = json.loads(path.read_text(encoding="utf-8")) \
            if path.is_file() else {}
        data["start_menu"] = True
        data["start_menu_target"] = str(launcher) if linked else ""
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    except Exception:
        pass


def launch(target):
    """깐 것을 켠다. 설치 프로그램이 꺼져도 남아 있게 따로 띄운다."""
    target = Path(target)
    flags = 0x00000008 | 0x00000200 if IS_WIN else 0
    skip = ("PYTHONPATH", "PYTHONHOME", "QT_PLUGIN_PATH")
    env = {k: v for k, v in os.environ.items() if k.upper() not in skip}
    extra = dict(cwd=str(target), env=env, close_fds=True,
                 creationflags=flags)
    try:
        subprocess.Popen([str(target / LAUNCHER)], **extra)
    except OSError:                    # 실행기가 막히면 안쪽 것을 바로 켠다
        subprocess.Popen([str(target / "runtime" / "pythonw.exe"),
                          str(target / "app" / "main.pyw")], **extra)
