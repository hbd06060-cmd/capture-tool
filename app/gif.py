# -*- coding: utf-8 -*-
"""녹화한 동영상을 움짤(움직이는 GIF)로 바꾼다.

읽기는 윈도우의 미디어 기능(Media Foundation), 쓰기는 윈도우의 그림 기능(WIC)을
바로 불러 쓴다. GIF 는 원래 용량이 크므로, 장마다 달라진 곳만 담고 나머지는
투명하게 비워 둔다.

이 파일은 창을 띄우지 않는다. 화면 쪽은 record.py 가 맡는다.
"""
import ctypes

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QImage, QPainter

import winutil
from movie import _MAJOR, _RGB32, _SIZE, _STRIDE, _SUBTYPE, _VIDEO, _drop
from winutil import _GUID, _com

STEP = 8                        # 한 장이 머무는 시간 (1/100초). 1초에 12.5장
SIDE = 800                      # 긴 쪽이 이보다 크면 비율대로 줄인다
SECONDS = 60                    # 여기까지만 담는다
NOISE = 6                       # 색마다 이만큼(0~255)까지는 그대로라고 본다

_ref, _u32, _u64 = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64
_word, _whole = ctypes.c_wchar_p, ctypes.c_int
# 색을 바꿔 주는 기능 둘. 앞의 것이 동영상에 적힌 색 기준을 지킨다
_PROCESS = ("0f81da2c-b537-4672-a8b2-a681b17307a3",
            "fb394f3d-ccf1-42ee-bbb3-f9b845d5681d")
_FACTORY = "cacaf262-9370-4615-a13b-9f5539da4c0a"
_IFACTORY = "ec5ec8a9-c395-4314-9c77-54d7a935ff70"
_GIF = "1f8a5601-7d4d-4cbd-9c82-1bc8d4eeb9a5"
_BGRA = "6fddc324-4e03-4bfe-b185-3d77768dc90f"
_INDEXED = "6fddc324-4e03-4bfe-b185-3d77768dc904"
_FIRST_VIDEO = 0xFFFFFFFC

_CHANGED = bytes([0] * (NOISE + 1) + [255] * (255 - NOISE))
_ANY = bytes([0] + [255] * 255)


class GifError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 말로 적는다."""


_at = ctypes.pointer            # 가리키는 동안 원래 것이 사라지지 않게 붙들어 준다


def fit(width, height):
    """움짤의 (너비, 높이). 너비는 4의 배수로 맞춘다."""
    scale = min(1.0, SIDE / float(max(width, height)))
    return (max(4, int(width * scale + .5) // 4 * 4),
            max(4, int(height * scale + .5)))


# ==================================================================== 읽기
class _Reader:
    """동영상을 한 장씩 읽는다."""

    def __init__(self, path, process):
        self._pointer = _ref()
        self._plat = ctypes.WinDLL("mfplat")
        library = ctypes.WinDLL("mfreadwrite")
        self._check(self._plat.MFStartup(_u32(0x00020070), _u32(0)))
        held = []
        try:
            options, kind = _ref(), _ref()
            self._check(self._plat.MFCreateAttributes(
                ctypes.byref(options), _u32(1)))
            held.append(options)
            _com(options, 21, _at(_GUID(process)), _u32(1))
            self._check(library.MFCreateSourceReaderFromURL(
                _word(str(path)), options, ctypes.byref(self._pointer)))
            self._check(self._plat.MFCreateMediaType(ctypes.byref(kind)))
            held.append(kind)
            _com(kind, 24, _at(_GUID(_MAJOR)), _at(_GUID(_VIDEO)))
            _com(kind, 24, _at(_GUID(_SUBTYPE)), _at(_GUID(_RGB32)))
            _com(self._pointer, 7, _u32(_FIRST_VIDEO), _ref(), kind)
            self._look()
            self.size = self.width, self.height
        except Exception:
            self.close()
            raise
        finally:
            for pointer in held:
                _drop(pointer)

    @staticmethod
    def _check(code):
        if code < 0:
            raise OSError("MF 0x%08x" % (code & 0xffffffff))

    def _look(self):
        """지금 나오는 그림의 크기와 한 줄 길이."""
        kind, size, stride = _ref(), _u64(), _u32()
        _com(self._pointer, 6, _u32(_FIRST_VIDEO), _at(kind))
        try:
            _com(kind, 8, _at(_GUID(_SIZE)), _at(size))
            self.width, self.height = size.value >> 32, size.value & 0xffffffff
            try:
                _com(kind, 7, _at(_GUID(_STRIDE)), _at(stride))
                self.stride = ctypes.c_int32(stride.value).value
            except OSError:
                self.stride = self.width * 4
        finally:
            _drop(kind)

    def read(self):
        """(초, QImage). 끝났으면 None."""
        while True:
            index, flags, when = _u32(), _u32(), ctypes.c_longlong()
            sample, page, spot, count = _ref(), _ref(), _ref(), _u32()
            _com(self._pointer, 9, _u32(_FIRST_VIDEO), _u32(0), _at(index),
                 _at(flags), _at(when), _at(sample))
            try:
                if flags.value & 0x20:
                    self._look()
                if not sample.value:
                    if flags.value & 0x3:
                        return None
                    continue
                _com(sample, 41, _at(page))
                _com(page, 3, _at(spot), _ref(), _at(count))
                line = abs(self.stride)
                rows = min(self.height, count.value // line)
                try:
                    data = ctypes.string_at(spot, line * rows)
                finally:
                    _com(page, 4)
                image = QImage(data, self.width, rows, line,
                               QImage.Format_RGB32)
                if self.stride < 0:
                    image = image.mirrored(False, True)
                # 오른쪽과 아래에 여백이 붙어 나오기도 한다
                return when.value / 1e7, image.copy(0, 0, *self.size)
            finally:
                _drop(page)
                _drop(sample)

    def close(self):
        _drop(self._pointer)
        self._plat.MFShutdown()


# ==================================================================== 쓰기
class _Variant(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint16), ("rest", ctypes.c_uint16 * 3),
                ("a", _u64), ("b", _u64)]


class _Writer:
    """GIF 파일 하나. add() 로 넣고 close() 로 마무리한다."""

    def __init__(self, path):
        self._held = []
        self._factory = self._new()
        code = ctypes.WinDLL("ole32").CoCreateInstance(
            _at(_GUID(_FACTORY)), None, _u32(1), _at(_GUID(_IFACTORY)),
            _at(self._factory))
        if code < 0:
            raise OSError("WIC 0x%08x" % (code & 0xffffffff))
        self.count = 0
        try:
            stream, self._encoder = self._new(), self._new()
            _com(self._factory, 14, _at(stream))
            _com(stream, 15, _word(str(path)), _u32(0x40000000))
            _com(self._factory, 8, _at(_GUID(_GIF)), _ref(),
                 _at(self._encoder))
            _com(self._encoder, 3, stream, _whole(2))
            about = _ref()
            _com(self._encoder, 12, _at(about))
            try:                                  # 끝없이 되풀이
                self._say(about, "/appext/application", b"NETSCAPE2.0")
                self._say(about, "/appext/data", b"\x03\x01\x00\x00\x00")
            finally:
                _drop(about)
        except Exception:
            self._shut()
            raise

    def _new(self):
        pointer = _ref()
        self._held.append(pointer)
        return pointer

    @staticmethod
    def _say(about, name, value, kind=18):
        """꼬리표를 단다. kind: 18 두 바이트 수, 17 한 바이트 수, 11 예/아니오"""
        if isinstance(value, bytes):
            room = ctypes.create_string_buffer(value, len(value))
            note = _Variant(0x1011, a=len(value), b=ctypes.addressof(room))
        else:
            note = _Variant(kind, a=0xffff if value is True else int(value))
        _com(about, 7, _word(name), _at(note))

    def add(self, image, left, top, delay):
        """image(ARGB32)를 (left, top)에 delay(1/100초) 동안 보여 준다."""
        held = []

        def new():
            held.append(_ref())
            return held[-1]
        try:
            width, height = image.width(), image.height()
            data = bytes(image.constBits())
            source, palette, plain = new(), new(), new()
            _com(self._factory, 20, _u32(width), _u32(height),
                 _at(_GUID(_BGRA)), _u32(image.bytesPerLine()),
                 _u32(len(data)), ctypes.c_char_p(data), _at(source))
            _com(self._factory, 9, _at(palette))
            _com(palette, 5, source, _u32(256), _whole(1))
            _com(self._factory, 10, _at(plain))
            _com(plain, 8, source, _at(_GUID(_INDEXED)), _whole(0), palette,
                 ctypes.c_double(50.0), _whole(0))
            colors, known = (_u32 * 256)(), _u32()
            _com(palette, 9, _u32(256), _at(colors), _at(known))
            clear = next((i for i in range(known.value)
                          if colors[i] >> 24 == 0), None)
            frame, bag, about = new(), new(), new()
            _com(self._encoder, 10, _at(frame), _at(bag))
            _com(frame, 3, bag)
            _com(frame, 4, _u32(width), _u32(height))
            _com(frame, 6, _at(_GUID(_INDEXED)))
            _com(frame, 8, palette)
            _com(frame, 13, _at(about))
            self._say(about, "/grctlext/Delay", delay)
            self._say(about, "/grctlext/Disposal", 1, 17)
            if clear is not None:
                self._say(about, "/grctlext/TransparencyFlag", True, 11)
                self._say(about, "/grctlext/TransparentColorIndex", clear, 17)
            self._say(about, "/imgdesc/Left", left)
            self._say(about, "/imgdesc/Top", top)
            _com(frame, 11, plain, _ref())
            _com(frame, 12)
            self.count += 1
        finally:
            for pointer in reversed(held):
                _drop(pointer)

    def close(self):
        try:
            _com(self._encoder, 11)
        finally:
            self._shut()

    def _shut(self):
        for pointer in reversed(self._held):
            _drop(pointer)


# ================================================================ 달라진 곳
def changed(shown, image):
    """(달라진 곳만 남긴 그림, 왼쪽, 위). 그대로면 None.

    shown 은 지금까지 보여 준 모습. 너비는 4의 배수여야 한다.
    """
    apart = QImage(image)
    painter = QPainter(apart)
    painter.setCompositionMode(QPainter.CompositionMode_Difference)
    painter.drawImage(0, 0, shown)
    painter.end()
    width, height = image.width(), image.height()
    # 빨강·초록·파랑 중 하나라도 달라졌으면 달라진 점이다
    marks = bytes(apart.constBits()).translate(_CHANGED)
    apart = QImage(marks, width, height, apart.bytesPerLine(),
                   QImage.Format_RGB32).convertToFormat(
                       QImage.Format_Grayscale8)
    line = apart.bytesPerLine()
    marks = bytes(apart.constBits()).translate(_ANY)
    first = marks.find(b"\xff")
    if first < 0:
        return None
    top, bottom = first // line, marks.rfind(b"\xff") // line
    left, right = width, 0
    for y in range(top, bottom + 1):
        start = marks.find(b"\xff", y * line, (y + 1) * line)
        if start >= 0:
            left = min(left, start - y * line)
            right = max(right, marks.rfind(b"\xff", start,
                                           (y + 1) * line) - y * line)
    part = image.convertToFormat(QImage.Format_ARGB32)
    part.setAlphaChannel(QImage(marks, width, height, line,
                                QImage.Format_Alpha8))
    part = part.copy(QRect(left, top, right - left + 1, bottom - top + 1))
    return part.convertToFormat(QImage.Format_ARGB32), left, top


# ================================================================== 바꾸기
def _shape(image, size):
    if image.width() - size[0] in range(4) and image.height() == size[1]:
        return image.copy(0, 0, *size)            # 줄이지 않으면 그대로 또렷하다
    return image.scaled(QSize(*size), Qt.IgnoreAspectRatio,
                        Qt.SmoothTransformation).convertToFormat(
                            QImage.Format_RGB32)


def convert(source, target, seconds, tick=None, stop=None):
    """동영상 source 를 움짤 target 으로. seconds 는 동영상 길이.

    tick(0~1) 을 가끔 부르고, stop() 이 참이면 그만둔다.
    돌려주는 값: (초, 장 수, 너비, 높이), 그만뒀으면 None
    """
    if not winutil.IS_WIN:
        raise GifError("움짤 만들기는 윈도우에서만 됩니다.")
    end = min(float(seconds), SECONDS)
    ole = ctypes.WinDLL("ole32")
    joined = ole.CoInitializeEx(None, 0) >= 0
    reader = writer = None
    try:
        try:
            reader = _Reader(source, _PROCESS[0])
        except OSError:
            reader = _Reader(source, _PROCESS[1])
        writer = _Writer(target)
        size = fit(*reader.size)
        shown, waiting, last = None, None, -1
        while True:
            if stop is not None and stop():
                return None
            got = reader.read()
            if got is None or got[0] >= end:
                break
            number = int(got[0] * 100 / STEP + 1e-6)
            if number <= last:
                continue
            last = number
            image = _shape(got[1], size)
            if shown is None:
                shown = QImage(image)
                part = image.convertToFormat(QImage.Format_ARGB32), 0, 0
            else:
                part = changed(shown, image)
                if part is None:
                    continue                   # 그대로면 앞 장이 더 머문다
                painter = QPainter(shown)
                painter.drawImage(part[1], part[2], part[0])
                painter.end()
            now = number * STEP
            if waiting is not None:
                writer.add(*waiting[0], now - waiting[1])
            waiting = part, now
            if tick is not None:
                tick(min(1.0, got[0] / max(end, .01)))
        if waiting is None:
            raise GifError("동영상에 담긴 그림이 없습니다.")
        writer.add(*waiting[0], max(STEP, int(end * 100) - waiting[1]))
        done, writer = writer, None
        done.close()
        return end, done.count, size[0], size[1]
    except OSError as exc:
        raise GifError("움짤을 만들지 못했습니다. (%s)" % exc)
    finally:
        if writer is not None:
            writer._shut()
        if reader is not None:
            reader.close()
        if joined:
            ole.CoUninitialize()
