# -*- coding: utf-8 -*-
"""화면의 한 부분을 계속 찍어 mp4 동영상(H.264)으로 만든다.

윈도우에 들어 있는 미디어 기능(Media Foundation)을 바로 불러 쓴다. 따로
설치하거나 딸려 보낼 것이 없다. 화면은 실제 픽셀 그대로, 줄이지 않고 담는다.

이 파일은 창을 띄우지 않는다. 화면 쪽은 record.py 가 맡는다.
"""
import ctypes
import time

import winutil
from winutil import _GUID, _com

FPS = 30
QUALITY = 85                    # 0~100. 글자가 번지지 않는 정도
MIN_SIDE = 64                   # 인코더가 받는 가장 작은 크기
MAX_SIDE = 4096                 # 인코더가 받는 가장 큰 크기
MAX_AREA = 4096 * 2304
OLD_COLOR = 576                 # 높이가 이 이하면 색을 옛 기준으로 담는다
BIG_AREA = 2560 * 1440          # 이보다 크면 그래픽카드의 힘을 빌린다


class MovieError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 말로 적는다."""


def fit(width, height):
    """(담을 너비, 높이). 짝수여야 하고, 너무 크면 비율을 지켜 줄인다."""
    scale = min(1.0, MAX_SIDE / float(width), MAX_SIDE / float(height),
                (MAX_AREA / float(width * height)) ** .5)
    return (int(width * scale) // 2 * 2, int(height * scale) // 2 * 2)


def bitrate(width, height, fps=FPS):
    return int(max(4e6, min(50e6, width * height * fps * .2)))


# ==================================================================== 화면
class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _CursorInfo(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                ("cursor", ctypes.c_void_p), ("at", _Point)]


class _IconInfo(ctypes.Structure):
    _fields_ = [("icon", ctypes.c_int), ("x", ctypes.c_uint32),
                ("y", ctypes.c_uint32), ("mask", ctypes.c_void_p),
                ("color", ctypes.c_void_p)]


class _BitmapHeader(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("width", ctypes.c_int32),
                ("height", ctypes.c_int32), ("planes", ctypes.c_uint16),
                ("bits", ctypes.c_uint16), ("packing", ctypes.c_uint32),
                ("bytes", ctypes.c_uint32), ("rest", ctypes.c_uint32 * 4)]


def _call(library, name, result, *kinds):
    function = getattr(library, name)
    function.restype, function.argtypes = result, kinds
    return function


class Screen:
    """화면의 (x, y, 너비, 높이) — 실제 픽셀 — 를 거듭 찍는다."""

    def __init__(self, rect, size=None, cursor=True):
        self.x, self.y, self.width, self.height = rect
        self.out_w, self.out_h = size or (self.width, self.height)
        self.cursor = cursor
        whole, handle, number = ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32
        user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        self._release = _call(user, "ReleaseDC", whole, handle, handle)
        self._cursor_info = _call(user, "GetCursorInfo", whole, handle)
        self._icon_info = _call(user, "GetIconInfo", whole, handle, handle)
        self._draw_icon = _call(user, "DrawIconEx", whole, handle, whole,
                                whole, handle, whole, whole, number, handle,
                                number)
        self._blt = _call(gdi, "BitBlt", whole, handle, *[whole] * 4,
                          handle, whole, whole, number)
        self._stretch = _call(gdi, "StretchBlt", whole, handle, *[whole] * 4,
                              handle, *[whole] * 4, number)
        self._flush = _call(gdi, "GdiFlush", whole)
        self._drop = _call(gdi, "DeleteObject", whole, handle)
        self._drop_dc = _call(gdi, "DeleteDC", whole, handle)
        select = _call(gdi, "SelectObject", handle, handle, handle)
        make = _call(gdi, "CreateDIBSection", handle, handle, handle, number,
                     handle, handle, number)

        self.bits = ctypes.c_void_p()
        self.bytes = self.out_w * self.out_h * 4
        self._sheet = None
        self._screen = _call(user, "GetDC", handle, handle)(None)
        self._memory = _call(gdi, "CreateCompatibleDC", handle,
                             handle)(self._screen)
        # 아랫줄부터 담는다. Media Foundation 이 RGB 를 그렇게 읽는다.
        head = _BitmapHeader(40, self.out_w, self.out_h, 1, 32, 0, self.bytes)
        self._sheet = make(self._memory, ctypes.byref(head), 0,
                           ctypes.byref(self.bits), None, 0)
        if not self._sheet:
            self.close()
            raise MovieError("화면을 담을 자리를 마련하지 못했습니다.")
        self._old = select(self._memory, self._sheet)
        self._select = select
        _call(gdi, "SetStretchBltMode", whole, handle, whole)(self._memory, 4)

    def grab(self):
        """한 장 찍는다. 잠금 화면처럼 못 찍는 때는 앞 장이 그대로 남는다."""
        if (self.out_w, self.out_h) == (self.width, self.height):
            done = self._blt(self._memory, 0, 0, self.width, self.height,
                             self._screen, self.x, self.y, 0x00CC0020)
        else:
            done = self._stretch(self._memory, 0, 0, self.out_w, self.out_h,
                                 self._screen, self.x, self.y, self.width,
                                 self.height, 0x00CC0020)
        if done and self.cursor:
            self._draw_cursor()
        self._flush()
        return bool(done)

    def _draw_cursor(self):
        info = _CursorInfo(ctypes.sizeof(_CursorInfo))
        if not self._cursor_info(ctypes.byref(info)) or \
                not info.flags & 1 or not info.cursor:
            return
        left, top = info.at.x - self.x, info.at.y - self.y
        if not (-64 < left < self.width + 64 and
                -64 < top < self.height + 64):
            return
        icon = _IconInfo()
        if not self._icon_info(info.cursor, ctypes.byref(icon)):
            return
        for bitmap in (icon.mask, icon.color):    # 안 버리면 계속 쌓인다
            if bitmap:
                self._drop(bitmap)
        scale = self.out_w / float(self.width)
        self._draw_icon(self._memory, int((left - icon.x) * scale),
                        int((top - icon.y) * scale), info.cursor, 0, 0, 0,
                        None, 3)

    def close(self):
        if self._sheet:
            self._select(self._memory, self._old)
            self._drop(self._sheet)
            self._sheet = None
        if self._memory:
            self._drop_dc(self._memory)
            self._memory = None
        if self._screen:
            self._release(None, self._screen)
            self._screen = None


# ==================================================================== 영상
_BASE = "-0000-0010-8000-00aa00389b71"
_VIDEO = "73646976" + _BASE
_H264 = "34363248" + _BASE
_RGB32 = "00000016" + _BASE
_MAJOR = "48eba18e-f8c9-4687-bf11-0a74c9f96a8f"
_SUBTYPE = "f7e34c9a-42e8-4714-b74b-cb29d72c35e5"
_BITRATE = "20332624-fb0d-4d9e-bd0d-cbf6786c102e"
_INTERLACE = "e2724bb8-e676-4806-b4b2-a8d6efb44ccd"
_SIZE = "1652c33d-d6b2-4012-b834-72030849a37d"
_RATE = "c459a2e8-3d2c-4e44-b132-fee5156c7bb0"
_ASPECT = "c6376a1e-8d0a-4027-be45-6d9a0ad39bb6"
_PROFILE = "ad76a80b-2d5c-4e0b-b375-64e520137036"
_STRIDE = "644b4e48-1e02-4516-b0eb-c01ca9d49ac6"
_PRIMARIES = "dbfbe4d7-0740-4ee0-8192-850ab0e21935"
_TRANSFER = "5fb0fce9-be5c-4935-a811-ec838f8eed93"
_MATRIX = "3e23d450-2c75-4d25-a00e-b91670d12327"
_RANGE = "c21b8ee5-b956-4071-8daf-325edf5cab11"
_CONTAINER = "150ff23f-4abc-478b-ac4f-e1916fba1cca"
_MP4 = "dc6cd05d-b9d0-40ef-bd35-fa622c1ab28a"
_HARDWARE = "a634a91c-822b-41b9-a494-4de4643612b0"
_RATE_MODE = "1c0608e9-370c-4710-8a58-cb6181c42423"
_QUALITY = "fcbf57a3-7ea5-4b0c-9644-69b40c39c391"
_KEY_EVERY = "95f31b26-95a4-41aa-9303-246a7fc6eef1"

_ref, _u32, _u64 = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64
_time = ctypes.c_longlong


def _drop(pointer):
    if pointer is not None and pointer.value:
        _com(pointer, 2)
        pointer.value = None


class Movie:
    """mp4 파일 하나. add() 로 한 장씩 넣고 close() 로 마무리한다.

    만들고 넣고 닫는 일을 모두 같은 일꾼(스레드)에서 해야 한다.
    """

    def __init__(self, path, width, height, fps=FPS, hardware=False,
                 quality=True):
        self.width, self.height, self.fps = width, height, fps
        self.bytes = width * height * 4
        self.count = 0
        self._writer = _ref()
        self._ready = False
        try:
            self._ole = ctypes.WinDLL("ole32")
            self._plat = ctypes.WinDLL("mfplat")
            self._readwrite = ctypes.WinDLL("mfreadwrite")
        except OSError:
            raise MovieError(
                "이 윈도우에는 동영상 기능이 없습니다. 윈도우 설정 → 앱 → "
                "선택적 기능에서 '미디어 기능 팩' 을 추가해 주세요.")
        self._joined = self._ole.CoInitializeEx(None, 0) >= 0
        self._check(self._plat.MFStartup(_u32(0x00020070), _u32(0)))
        self._ready = True
        held = []
        try:
            self._open(path, hardware, quality, held)
        except Exception:
            self._shut()
            raise
        finally:
            for pointer in held:
                _drop(pointer)

    @staticmethod
    def _check(code):
        if code < 0:
            raise OSError("MF 0x%08x" % (code & 0xffffffff))

    def _make(self, name, held, *args):
        out = _ref()
        self._check(getattr(self._plat, name)(ctypes.byref(out), *args))
        held.append(out)
        return out

    @staticmethod
    def _put(store, **values):
        """값을 적는다. 이름 끝의 밑줄 앞이 위의 GUID 이름이다."""
        for name, value in values.items():
            key = _GUID(globals()["_" + name])
            spot = _ref(ctypes.addressof(key))
            if isinstance(value, str):
                guid = _GUID(value)
                _com(store, 24, spot, _ref(ctypes.addressof(guid)))
            elif isinstance(value, tuple):
                _com(store, 22, spot, _u64(value[0] << 32 | value[1]))
            else:
                _com(store, 21, spot, _u32(value & 0xffffffff))

    def _open(self, path, hardware, quality, held):
        options = self._make("MFCreateAttributes", held, _u32(2))
        self._put(options, CONTAINER=_MP4, HARDWARE=int(bool(hardware)))
        self._check(self._readwrite.MFCreateSinkWriterFromURL(
            ctypes.c_wchar_p(str(path)), None, options,
            ctypes.byref(self._writer)))
        shape = dict(MAJOR=_VIDEO, SIZE=(self.width, self.height),
                     RATE=(self.fps, 1), ASPECT=(1, 1), INTERLACE=2)
        # 윈도우는 높이가 576 이하면 옛 기준(BT.601), 넘으면 고화질 기준
        # (BT.709)으로 색을 담는다. 담긴 그대로 적어 둬야 재생할 때 안 틀어진다
        tint = dict(PRIMARIES=5, TRANSFER=5, MATRIX=2) \
            if self.height <= OLD_COLOR else \
            dict(PRIMARIES=2, TRANSFER=5, MATRIX=1)
        target = self._make("MFCreateMediaType", held)
        self._put(target, SUBTYPE=_H264, PROFILE=100, RANGE=2,
                  BITRATE=bitrate(self.width, self.height, self.fps),
                  **shape, **tint)
        self._stream = _u32()
        _com(self._writer, 3, target, _ref(ctypes.addressof(self._stream)))
        source = self._make("MFCreateMediaType", held)
        self._put(source, SUBTYPE=_RGB32, STRIDE=-self.width * 4, RANGE=1,
                  **shape)
        tuning = None
        if quality:                      # 용량보다 선명함을 지키는 방식
            tuning = self._make("MFCreateAttributes", held, _u32(3))
            self._put(tuning, RATE_MODE=3, QUALITY=QUALITY,
                      KEY_EVERY=self.fps * 2)
        _com(self._writer, 4, self._stream, source, tuning or _ref())
        _com(self._writer, 5)

    def add(self, bits, number):
        """number 번째(1초에 fps 장) 그림을 넣는다. 번호는 늘기만 한다."""
        held = []
        try:
            page = _ref()
            self._check(self._plat.MFCreateMemoryBuffer(
                _u32(self.bytes), ctypes.byref(page)))
            held.append(page)
            spot = _ref()
            _com(page, 3, _ref(ctypes.addressof(spot)), _ref(), _ref())
            ctypes.memmove(spot, bits, self.bytes)
            _com(page, 4)
            _com(page, 6, _u32(self.bytes))
            sample = self._make("MFCreateSample", held)
            _com(sample, 42, page)
            start = number * 10000000 // self.fps
            _com(sample, 36, _time(start))
            _com(sample, 38, _time((number + 1) * 10000000 // self.fps
                                   - start))
            _com(self._writer, 6, self._stream, sample)
            self.count += 1
        finally:
            for pointer in reversed(held):
                _drop(pointer)

    def close(self):
        """마무리한다. 이것까지 끝나야 재생되는 파일이 된다."""
        try:
            if self._writer.value and self.count:
                _com(self._writer, 11)
        finally:
            self._shut()

    def _shut(self):
        _drop(self._writer)
        if self._ready:
            self._ready = False
            self._plat.MFShutdown()
        if self._joined:
            self._joined = False
            self._ole.CoUninitialize()


def open_movie(path, width, height, fps=FPS):
    """이 컴퓨터에서 되는 방식을 찾아 연다. 좋은 것부터 해 본다."""
    big = width * height > BIG_AREA
    last = None
    for hardware, quality in ((big, True), (not big, True), (False, False),
                              (True, False)):
        try:
            return Movie(path, width, height, fps, hardware, quality)
        except OSError as exc:
            last = exc
    raise MovieError("동영상을 만들 준비를 하지 못했습니다. (%s)" % last)


# ==================================================================== 녹화
def record(rect, path, stop, tick=None, fps=FPS, cursor=True):
    """rect(실제 픽셀)를 path 에 녹화한다. stop() 이 참이 되면 마무리한다.

    tick(지난 초) 를 가끔 부른다.
    돌려주는 값: (초, 장 수, 너비, 높이, 도중에 멈춘 까닭 또는 빈 글자)
    """
    if not winutil.IS_WIN:
        raise MovieError("화면 녹화는 윈도우에서만 됩니다.")
    size = fit(rect[2], rect[3])
    if size == (rect[2] // 2 * 2, rect[3] // 2 * 2):
        rect = (rect[0], rect[1]) + size          # 홀수면 한 줄만 뺀다
    kernel, clock = ctypes.WinDLL("kernel32"), None
    kernel.SetThreadExecutionState.argtypes = [_u32]
    screen = Screen(rect, size, cursor)
    movie = None
    try:
        movie = open_movie(path, size[0], size[1], fps)
        kernel.SetThreadExecutionState(0x80000003)   # 녹화 중 화면 안 꺼지게
        clock = ctypes.WinDLL("winmm")
        clock.timeBeginPeriod(1)                     # 장 사이를 고르게
        begin, number, told, trouble = time.perf_counter(), 0, -1.0, ""
        while True:
            screen.grab()
            try:
                movie.add(screen.bits, number)
            except OSError as exc:               # 디스크가 가득 찼다든지
                if movie.count < fps:
                    raise
                trouble = str(exc)               # 여기까지라도 살린다
                break
            spent = time.perf_counter() - begin
            if tick is not None and spent - told >= .2:
                told = spent
                tick(spent)
            if stop():
                break
            # 늦었으면 놓친 장은 건너뛴다. 재생 속도는 실제 시간과 같다.
            number = max(number + 1, int(spent * fps))
            wait = begin + number / float(fps) - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        done, movie = movie, None
        done.close()
        return ((number + 1) / float(fps), done.count, size[0], size[1],
                trouble)
    except OSError as exc:
        raise MovieError("녹화하다 문제가 생겼습니다. (%s)" % exc)
    finally:
        try:
            if movie is not None:
                movie.close()
        except OSError:
            pass
        screen.close()
        if clock is not None:
            clock.timeEndPeriod(1)
        kernel.SetThreadExecutionState(0x80000000)
