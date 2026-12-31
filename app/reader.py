# -*- coding: utf-8 -*-
"""인공지능 글자 인식 (PP-OCR) — 화면 글자를 윈도우 기본 인식보다 훨씬 잘 읽는다.

모델과 실행 부품(onnxruntime.dll)은 처음 쓸 때 한 번 내려받아 '자료' 폴더에
둔다. 그 뒤로는 인터넷 없이 이 컴퓨터 안에서만 읽는다.
numpy 같은 부품이 없어서 숫자 다루기는 array 와 Qt 로 한다.
"""
import ctypes
import os
import sys
from array import array
from bisect import bisect_left
from math import log10

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QTransform

HEIGHT = 48                      # 읽기 모델이 받는 줄 높이
STEP = 8                         # 읽기 모델은 8픽셀마다 한 글자씩 답한다
SMALL_SIDE = 1500                # 이보다 작은 그림은 두 배로 키워 줄을 찾는다
MAX_AREA = 2600000               # 줄 찾기에 한 번에 넣는 크기
TILE = 1600                      # 긴 그림은 이 높이쯤에서 나눠 읽는다


class ReaderError(Exception):
    pass


# ================================================================ 실행 부품
_ptr = ctypes.c_void_p
_API = {"GetErrorMessage": 2, "CreateEnv": 3, "CreateSession": 7, "Run": 9,
        "CreateSessionOptions": 10, "DisableMemPattern": 17,
        "SetIntraOpNumThreads": 24, "CreateTensorWithDataAsOrtValue": 49,
        "GetTensorMutableData": 51, "GetDimensionsCount": 61,
        "GetDimensions": 62, "GetTensorTypeAndShape": 65,
        "CreateCpuMemoryInfo": 69, "ReleaseStatus": 93, "ReleaseSession": 95,
        "ReleaseValue": 96, "ReleaseTensorTypeAndShapeInfo": 99,
        "ReleaseSessionOptions": 100}


class _Base(ctypes.Structure):
    _fields_ = [("GetApi", ctypes.CFUNCTYPE(_ptr, ctypes.c_uint32)),
                ("GetVersionString", ctypes.CFUNCTYPE(ctypes.c_char_p))]


class _Ort:
    """onnxruntime 의 C 함수들."""

    def __init__(self, path):
        try:
            if os.name == "nt":     # 같은 이름의 System32 것 말고 바로 이것을
                self.lib = ctypes.WinDLL(str(path), winmode=0x00001100)
            else:
                self.lib = ctypes.CDLL(str(path))
        except OSError as exc:
            raise ReaderError("인식 부품을 불러오지 못했습니다. (%s)" % exc)
        self.lib.OrtGetApiBase.restype = ctypes.POINTER(_Base)
        table = self.lib.OrtGetApiBase().contents.GetApi(17)
        if not table:
            raise ReaderError("인식 부품의 버전이 맞지 않습니다.")
        self.table = ctypes.cast(table, ctypes.POINTER(_ptr))
        self.env = _ptr()
        self("CreateEnv", 3, b"capture", ctypes.byref(self.env))
        self.memory = _ptr()
        self("CreateCpuMemoryInfo", 1, 0, ctypes.byref(self.memory))

    def _function(self, name, result, args):
        kinds = [type(a) if isinstance(a, (ctypes._SimpleCData, ctypes.Array))
                 else ctypes.c_char_p if isinstance(a, bytes)
                 else ctypes.c_wchar_p if isinstance(a, str)
                 else ctypes.c_int if isinstance(a, int) else _ptr
                 for a in args]
        return ctypes.CFUNCTYPE(result, *kinds)(self.table[_API[name]])

    def __call__(self, name, *args):
        status = self._function(name, _ptr, args)(*args)
        if status:
            status = _ptr(status)
            said = self._function("GetErrorMessage", ctypes.c_char_p,
                                  [status])(status) or b""
            text = said.decode("utf-8", "replace")
            self.drop("ReleaseStatus", status)
            raise ReaderError("글자 인식 중 문제가 생겼습니다. (%s)" % text)

    def drop(self, name, item):
        if item is not None and item.value:
            self._function(name, None, [item])(item)
            item.value = None


class _Model:
    def __init__(self, ort, path):
        self.ort = ort
        self.session, options = _ptr(), _ptr()
        ort("CreateSessionOptions", ctypes.byref(options))
        try:
            ort("SetIntraOpNumThreads", options,
                max(1, min(6, (os.cpu_count() or 2) // 2 or 1)))
            ort("DisableMemPattern", options)      # 그림 크기가 매번 다르다
            ort("CreateSession", ort.env, str(path) if os.name == "nt"
                else os.fsencode(str(path)), options,
                ctypes.byref(self.session))
        finally:
            ort.drop("ReleaseSessionOptions", options)

    def run(self, values, height, width):
        """array('f') 하나를 넣고 (모양, array('f')) 를 받는다."""
        ort, given, answer, info = self.ort, _ptr(), _ptr(), _ptr()
        shape = (ctypes.c_int64 * 4)(1, 3, height, width)
        try:
            ort("CreateTensorWithDataAsOrtValue", ort.memory,
                _ptr(values.buffer_info()[0]),
                ctypes.c_size_t(len(values) * 4), shape, ctypes.c_size_t(4),
                1, ctypes.byref(given))
            ort("Run", self.session, _ptr(), (ctypes.c_char_p * 1)(b"x"),
                (_ptr * 1)(given.value), ctypes.c_size_t(1),
                (ctypes.c_char_p * 1)(b"fetch_name_0"), ctypes.c_size_t(1),
                ctypes.byref(answer))
            ort("GetTensorTypeAndShape", answer, ctypes.byref(info))
            count = ctypes.c_size_t()
            ort("GetDimensionsCount", info, ctypes.byref(count))
            sizes = (ctypes.c_int64 * count.value)()
            ort("GetDimensions", info, sizes, count)
            total = 1
            for n in sizes:
                total *= n
            spot = _ptr()
            ort("GetTensorMutableData", answer, ctypes.byref(spot))
            out = array("f")
            out.frombytes(ctypes.string_at(spot, total * 4))
            return list(sizes), out
        finally:
            ort.drop("ReleaseTensorTypeAndShapeInfo", info)
            ort.drop("ReleaseValue", answer)
            ort.drop("ReleaseValue", given)

    def close(self):
        self.ort.drop("ReleaseSession", self.session)


# ============================================================== 그림 다루기
def _pixels(image):
    """빈틈 없이 이어진 BGRA 바이트."""
    image = image.convertToFormat(QImage.Format_RGB32)
    raw = bytes(image.constBits())
    line, want = image.bytesPerLine(), image.width() * 4
    if line != want:
        raw = b"".join(raw[y * line:y * line + want]
                       for y in range(image.height()))
    return raw


def _floats(raw, tables):
    """BGRA 바이트를 모델이 받는 (파랑, 초록, 빨강) 실수 묶음으로."""
    out = array("f")
    for channel, table in enumerate(tables):
        out.extend(map(table.__getitem__, raw[channel::4]))
    return out


_FIND = [[(v / 255.0 - m) / s for v in range(256)]
         for m, s in ((.485, .229), (.456, .224), (.406, .225))]
_READ = [[v / 127.5 - 1 for v in range(256)]] * 3


def _is_dark(image):
    tiny = image.scaled(32, 32, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    raw = bytes(tiny.convertToFormat(QImage.Format_Grayscale8).constBits())
    return sorted(raw)[len(raw) // 2] < 110


# ================================================================ 줄 찾기
def _blobs(chance, width, height, least=.3):
    """글자일 확률이 높은 곳을 덩어리로 묶는다 → [(x0, y0, x1, y1, 확률)]"""
    parent, stats = [], []

    def root(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    above = []
    for y in range(height):
        row = chance[y * width:(y + 1) * width]
        now = []
        if max(row) > least:
            marks = bytes(map(least.__lt__, row))
            x = marks.find(1)
            while x >= 0:
                end = marks.find(0, x)
                end = width if end < 0 else end
                me = len(parent)
                parent.append(me)
                stats.append([x, y, end, y + 1, sum(row[x:end]), end - x])
                for left, right, other in above:
                    if left < end and right > x:
                        a, b = root(me), root(other)
                        if a != b:
                            parent[a] = b
                            s, t = stats[b], stats[a]
                            s[0], s[1] = min(s[0], t[0]), min(s[1], t[1])
                            s[2], s[3] = max(s[2], t[2]), max(s[3], t[3])
                            s[4] += t[4]
                            s[5] += t[5]
                now.append((x, end, me))
                x = marks.find(1, end)
        above = now
    return [tuple(stats[n][:4]) + (stats[n][4] / stats[n][5],)
            for n in range(len(parent)) if parent[n] == n]


def _cut_rows(image):
    """아주 긴 그림을 글자가 없는 자리에서 나눈다."""
    height, top, cuts = image.height(), 0, []
    while height - top > TILE * 1.3:
        best = None
        for y in range(top + TILE, top + TILE - 500, -1):
            line = bytes(image.copy(0, y, image.width(), 1).constBits())
            kinds = len(set(line[1::8]))
            if best is None or kinds < best[0]:
                best = (kinds, y)
            if kinds == 1:
                break
        cuts.append((top, best[1]))
        top = best[1]
    return cuts + [(top, height)]


def _find_lines(model, image):
    """글자 줄의 자리 [QRect] — image 좌표."""
    width, height = image.width(), image.height()
    scale = 2.0 if max(width, height) < SMALL_SIDE else 1.0
    scale = min(scale, (MAX_AREA / float(width * height)) ** .5)
    w = max(32, int(round(width * scale / 32.0)) * 32)
    h = max(32, int(round(height * scale / 32.0)) * 32)
    page = image.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    shape, chance = model.run(_floats(_pixels(page), _FIND), h, w)
    out, sx, sy = [], width / float(w), height / float(h)
    for x0, y0, x1, y1, sure in _blobs(chance, shape[3], shape[2]):
        bw, bh = x1 - x0, y1 - y0
        if sure < .5 or min(bw, bh) < 3:
            continue
        # 모델은 글자를 조금 안쪽으로 줄여 알려 준다. 그만큼 다시 넓힌다
        grow = bw * bh * 1.6 / (2.0 * (bw + bh))
        left, top = int((x0 - grow) * sx), int((y0 - grow) * sy)
        rect = QRect(left, top, int((x1 + grow) * sx + .999) - left,
                     int((y1 + grow) * sy + .999) - top)
        out.append(rect.intersected(image.rect()))
    return out


# ================================================================== 읽기
def _gaps(line, limit=.3):
    """줄 그림(회색)에서 글자가 없는 세로 틈 [(왼쪽, 오른쪽)]."""
    side = line.transformed(QTransform().rotate(90))
    side = side.convertToFormat(QImage.Format_Grayscale8)
    raw, step, wide = bytes(side.constBits()), side.bytesPerLine(), side.width()
    rows = [raw[y * step + 3:y * step + wide - 3]
            for y in range(side.height())]
    spread = [max(r) - min(r) for r in rows]
    top = max(spread or [0])
    if top < 12:
        return []
    marks = bytes(s > top * limit for s in spread)
    out, x = [], marks.find(0)
    while x >= 0:
        end = marks.find(1, x)
        end = len(marks) if end < 0 else end
        out.append((x, end))
        x = marks.find(0, end)
    return out


def _read_line(model, letters, image, rect, dark):
    """한 줄을 읽는다 → [[글자, 가운데 x, 확신, 칸]], 칸마다 빈칸일 확률, ..."""
    crop = image.copy(rect)
    if dark:
        crop.invertPixels()
    scale = HEIGHT / float(max(1, crop.height()))
    width = max(16, int(round(crop.width() * scale)))
    crop = crop.scaled(width, HEIGHT, Qt.IgnoreAspectRatio,
                       Qt.SmoothTransformation)
    shape, out = model.run(_floats(_pixels(crop), _READ), HEIGHT, width)
    if shape[2] != len(letters):
        raise ReaderError("글자 표와 모델이 맞지 않습니다.")
    kinds, found, hints, before = shape[2], [], array("f"), 0
    for t in range(shape[1]):
        row = out[t * kinds:(t + 1) * kinds]
        sure = max(row)
        which = row.index(sure)
        hints.append(row[-1])
        if which and which != before:
            found.append([letters[which], (t + .5) * width / shape[1], sure,
                          t])
        before = which
    return found, hints, crop, scale


def _with_spaces(found, hints, crop):
    """띄어쓰기를 넣는다 → [[글자들], ...] 낱말 묶음

    글자 사이의 틈과, 모델이 그 사이를 빈칸이라고 여긴 정도를 함께 본다.
    숫자를 정해 둔 식은 여러 글꼴·크기의 화면으로 맞춘 것이다.
    """
    solid = [f for f in found if f[0].strip()]
    if not solid:
        return []
    gaps = _gaps(crop)
    middles = [(a + b) / 2.0 for a, b in gaps]
    blank = _gaps(crop.transformed(QTransform().rotate(-90)))
    tall = max(20.0, HEIGHT - 6.0 - sum(b - a for a, b in blank))
    words, word = [], [solid[0]]
    for one, two in zip(solid, solid[1:]):
        i, wide = bisect_left(middles, one[1] - 2), 0
        while i < len(gaps) and middles[i] < two[1] + 2:
            wide = max(wide, gaps[i][1] - gaps[i][0])
            i += 1
        wide = wide / tall - .08 * ((one[0] == "1") + (two[0] == "1"))
        hint = max(hints[one[3]:two[3] + 1] or [0])
        laugh = one[0] == two[0] and one[0] in "ㅋㅎㅠㅜㅡ"
        if wide - .3 * laugh + .08 * log10(max(hint, 1e-7)) > .171:
            words.append(word)
            word = []
        word.append(two)
    return words + [word]


# ================================================================ 순서 잡기
def _order(lines):
    """읽는 차례로 세운다. 나란한 두 단은 왼쪽 단부터."""
    if len(lines) < 2:
        return lines
    tall = sorted(l[0].height() for l in lines)[len(lines) // 2]
    if len(lines) >= 6:                      # 세로로 갈라지는 두 단
        edges = sorted(lines, key=lambda l: l[0].left())
        right = edges[0][0].right()
        for i, line in enumerate(edges[1:], 1):
            if line[0].left() - right > tall * 1.2:
                sides = edges[:i], edges[i:]
                if all(len(s) >= 3 and sorted(
                        l[0].width() for l in s)[len(s) // 2] > tall * 9
                       for s in sides):
                    return _order(sides[0]) + _order(sides[1])
            right = max(right, line[0].right())
    rows = []
    for line in sorted(lines, key=lambda l: l[0].center().y()):
        middle = line[0].center().y()
        if rows and rows[-1][0][0].top() < middle < rows[-1][0][0].bottom() \
                and abs(middle - rows[-1][0][0].center().y()) < tall * .5:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [l for row in rows
            for l in sorted(row, key=lambda l: l[0].left())]


# ================================================================== 밖에서
# 화면의 작은 따옴표는 굽은 쪽을 알아보기 어려워 짝이 어긋난다
_QUOTES = str.maketrans("\u201c\u201d\u2018\u2019", "\"\"''")


class Reader:
    """한 번 만들어 두고 계속 쓴다. 본 스레드가 아닌 곳에서 부를 것."""

    def __init__(self, library, finder, reader, letters):
        ort = _Ort(library)
        self.finder = _Model(ort, finder)
        self.reader = _Model(ort, reader)
        self.letters = letters

    def lines(self, image, stop=None):
        """[[(낱말, (x, y, 너비, 높이)), ...], ...] — 읽는 차례대로."""
        image = image.convertToFormat(QImage.Format_RGB32)
        done = []
        for top, bottom in _cut_rows(image):
            part = image if (top, bottom) == (0, image.height()) else \
                image.copy(0, top, image.width(), bottom - top)
            dark = _is_dark(part)
            for rect in _find_lines(self.finder, part):
                if stop is not None and stop():
                    return []
                if rect.width() < 4 or rect.height() < 4:
                    continue
                found, hints, crop, scale = _read_line(
                    self.reader, self.letters, part, rect, dark)
                words = []
                for word in _with_spaces(found, hints, crop):
                    sure = sum(f[2] for f in word) / len(word)
                    if sure < .5:
                        continue
                    half = HEIGHT * .5
                    x0 = max(0, word[0][1] - half) / scale + rect.left()
                    x1 = min(crop.width(), word[-1][1] + half) / scale \
                        + rect.left()
                    words.append(("".join(f[0] for f in word)
                                  .translate(_QUOTES),
                                  (x0, float(rect.top() + top), x1 - x0,
                                   float(rect.height()))))
                if words:
                    done.append((rect.translated(0, top), words))
        return [(rect, words) for rect, words in _order(done)]


def as_text(lines):
    """한 줄에 나란한 것은 이어 쓰고, 문단 사이는 한 줄 띄운다."""
    out, last = [], None
    for rect, words in lines:
        text = " ".join(w for w, _box in words)
        if last is not None:
            tall = min(rect.height(), last.height())
            if abs(rect.center().y() - last.center().y()) < tall * .5 and \
                    rect.left() >= last.center().x():
                wide = rect.left() - last.right()
                out[-1] += ("    " if wide > tall * 2 else " ") + text
                last = rect
                continue
            if rect.top() - last.bottom() > tall * .75:
                out.append("")
        out.append(text)
        last = rect
    return "\n".join(out)


# ================================================================ 내려받기
# (이름, 풀린 크기, 지문(SHA-256), [(주소, 시작, 끝)]) — 시작·끝이 있으면 꾸러미
# 속의 그 부분만 받아 압축을 푼다. 지문이 다르면 쓰지 않는다.
_PYPI = "https://files.pythonhosted.org/packages/"
PARTS = [
    ("onnxruntime.dll", 13557792,
     "c0926f3b9a7f166e13630f600d78c155562d808936ca3c3a9e0449c755ec7e39",
     [(_PYPI + "dd/80/76979e0b744307d488c79e41051117634b956612cc731f1028eb17ee"
       "7294/onnxruntime-1.20.1-cp312-cp312-win_amd64.whl", 43238, 4988040)]),
    ("find.onnx", 9929594,
     "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
     [(_PYPI + "95/6b/9867b4316ef83931a631470c9a79145a4f1206866085363b012b7bf5"
       "8c75/rapidocr-3.10.1-py3-none-any.whl", 147223, 8201434)]),
    ("read.onnx", 13443278,
     "ee0dfde503d787c91fd0455daae2eb85311b4b5bdcddf85a54d8c1e0adc157de",
     [("https://huggingface.co/snowfluke/ppu-paddle-ocr-models/resolve/main/"
       "recognition/multi/korean/v5/korean_PP-OCRv5_mobile_rec_infer.onnx",
       0, 0),
      ("https://media.githubusercontent.com/media/PT-Perkasa-Pilar-Utama/"
       "ppu-paddle-ocr-models/main/recognition/multi/korean/v5/"
       "korean_PP-OCRv5_mobile_rec_infer.onnx", 0, 0)]),
]
DOWNLOAD_MB = 27


def folder():
    """부품을 두는 곳."""
    from config import base_dir
    return base_dir() / "자료" / "글자인식"


def ready(where=None):
    """부품이 다 있는지. (받을 때 지문을 확인했으므로 크기만 본다)"""
    where = where or folder()
    try:
        return all((where / name).stat().st_size == size
                   for name, size, _print, _from in PARTS)
    except OSError:
        return False


def _fingerprint(data):
    from PySide6.QtCore import QCryptographicHash
    return bytes(QCryptographicHash.hash(
        data, QCryptographicHash.Algorithm.Sha256).toHex()).decode()


def download(where=None, progress=None, stop=None):
    """없는 부품을 받는다. progress(0~1). 그만두면 False."""
    import zlib

    from updater import UpdateError, fetch_to_file
    where = where or folder()
    where.mkdir(parents=True, exist_ok=True)
    total, before = float(sum(p[1] for p in PARTS)), 0
    for name, size, mark, sources in PARTS:
        goal, raw, wrong = where / name, where / "part.tmp", ""
        if goal.is_file() and goal.stat().st_size == size:
            before += size
            continue
        for url, first, last in sources:
            if stop is not None and stop():
                return False

            def step(got, all_, before=before, size=size):
                if progress is not None and all_:
                    progress((before + size * min(1., got / all_)) / total)
            head = {"User-Agent": "CaptureTool"}
            if last:
                head["Range"] = "bytes=%d-%d" % (first, last)
            try:
                fetch_to_file(url, "*/*", raw, timeout=600, progress=step,
                              headers=head)
                data = raw.read_bytes()
                if last:
                    if len(data) != last - first + 1:   # 통째로 온 경우
                        data = data[first:last + 1]
                    data = zlib.decompress(data, -15)
            except (UpdateError, OSError, zlib.error) as exc:
                wrong = str(exc)
                continue
            if len(data) == size and _fingerprint(data) == mark:
                raw.write_bytes(data)
                del data
                os.replace(raw, goal)
                wrong = ""
                break
            wrong = "받은 파일이 온전하지 않습니다."
        try:
            raw.unlink()
        except OSError:
            pass
        if wrong:
            raise ReaderError("글자 인식 부품을 받지 못했습니다.\n%s" % wrong)
        before += size
        if progress is not None:
            progress(before / total)
    return True


# ============================================================ 따로 돌리기
def read_apart(png, hold=None, where=None):
    """그림 파일 하나를 따로 띄운 프로그램으로 읽는다 → lines() 와 같은 모양.

    인식 부품이 잘못되어 죽더라도 캡처도구는 멀쩡하게 하려는 것이다.
    hold(프로세스) 로 받아 두면 도중에 그만둘 수 있다.
    """
    import json
    import subprocess
    python = sys.executable
    done = subprocess.Popen(
        [python, "-B", os.path.abspath(__file__), str(where or folder()),
         str(png)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **({"creationflags": 0x08000000} if os.name == "nt" else {}))
    if hold is not None:
        hold(done)
    try:
        said, wrong = done.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        done.kill()
        raise ReaderError("글자 인식이 너무 오래 걸려 그만두었습니다.")
    if done.returncode != 0:
        text = wrong.decode("utf-8", "replace").strip().split("\n")[-1]
        raise ReaderError("글자 인식이 멈췄습니다. (%s) %s"
                          % (done.returncode, text[:200]))
    return [(QRect(*rect), [(w, tuple(box)) for w, box in words])
            for rect, words in json.loads(said.decode("ascii"))]


def _main(where, png):
    import json
    from letters import LETTERS
    names = [os.path.join(where, part[0]) for part in PARTS]
    image = QImage(png)
    if image.isNull():
        raise ReaderError("그림을 열지 못했습니다.")
    lines = Reader(*names, LETTERS).lines(image)
    sys.stdout.write(json.dumps([(rect.getRect(), words)
                                 for rect, words in lines]))
    sys.stdout.flush()


if __name__ == "__main__":
    # 내장 파이썬은 파일이 있는 폴더를 알아서 찾지 않는다
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    _main(*sys.argv[1:3])
    os._exit(0)                             # 뒷정리는 윈도우에 맡긴다
