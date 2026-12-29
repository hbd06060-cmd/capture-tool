# -*- coding: utf-8 -*-
"""프로그램 아이콘을 코드로 그린다 (외부 파일 불필요).

모양: 기울어진 캡처 프레임을 한 각도로 두 번 자른 것.
검정과 흰색만 쓰고, 어느 테마에서든 같은 아이콘을 쓴다.
"""
import math

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QIcon, QImage, QPainter, QPainterPath,
                           QPixmap, QPolygonF)

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

TILE = "#111111"
MARK = "#ffffff"

# 아이콘 한 변을 100 으로 본 치수
WIDE, TALL = 58, 51       # 프레임의 가로(기울이기 전)와 세로
LEAN = 0.29               # 기울기
LINE = 11.5               # 획 굵기
CUT = 38                 # 자르는 각도
TOP, SIDE = 11, 7       # 위쪽 획과 옆쪽 획의 끝을 줄이는 길이


def _mark(size):
    """심볼. 작은 크기에서는 가로 획을 픽셀에 맞춘다."""
    unit = size / 100
    tall, line = TALL * unit, LINE * unit
    if size <= 48:
        tall = 2 * round((tall - size % 2) / 2) + size % 2
        line = max(2, round(line))
    wide, top, side = WIDE * unit, TOP * unit, SIDE * unit
    thick = line * math.hypot(1, LEAN)      # 기운 획도 같은 굵기로 보이게
    angle = math.radians(CUT)
    reach = thick / (math.cos(angle) - LEAN * math.sin(angle))
    tip = LEAN * tall + wide - top
    points = [
        (LEAN * tall, 0), (tip, 0), (tip - line / math.tan(angle), line),
        (LEAN * (tall - line) + thick, line),
        (LEAN * side + reach * math.cos(angle),
         tall - side - reach * math.sin(angle)),
        (LEAN * side, tall - side),
    ]
    left = (size - LEAN * tall - wide) / 2
    above = (size - tall) / 2
    points = [QPointF(left + x, above + y) for x, y in points]
    path = QPainterPath()
    path.addPolygon(QPolygonF(points))
    path.closeSubpath()
    path.addPolygon(QPolygonF([QPointF(size - p.x(), size - p.y())
                               for p in points]))      # 반대쪽은 반 바퀴
    path.closeSubpath()
    return path


def _image(size: int) -> QImage:
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(TILE))
    painter.drawRoundedRect(QRectF(0, 0, size, size), size * 0.23, size * 0.23)
    painter.fillPath(_mark(size), QColor(MARK))
    painter.end()
    return image


def _draw(size: int) -> QPixmap:
    return QPixmap.fromImage(_image(size))


def app_icon() -> QIcon:
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(_draw(size))
    return icon


def icon_pixmap(size=256) -> QPixmap:
    return _draw(size)


def save_ico(path):
    """캡처도구.exe 에 넣을 .ico 를 만든다. (개발할 때만 쓴다)"""
    import struct              # 앱이 켜질 때는 부르지 않는다
    pictures = []
    for size in SIZES:
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        _image(size).save(buffer, "PNG")
        buffer.close()
        pictures.append((size, bytes(data)))
    offset = 6 + 16 * len(pictures)
    head = struct.pack("<HHH", 0, 1, len(pictures))
    for size, data in pictures:
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
                            len(data), offset)
        offset += len(data)
    with open(path, "wb") as handle:
        handle.write(head + b"".join(data for _, data in pictures))
