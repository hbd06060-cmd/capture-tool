# -*- coding: utf-8 -*-
"""둥근 알림 두 가지.

show   — 마우스 옆에 잠깐 떴다 사라지는 짧은 확인 ("#1E88E5 복사했습니다")
notice — 화면 아래 가운데에 떠오르는 알림. 단추를 달 수 있다.

트레이 알림 풍선은 느리고 알림 센터에 쌓이므로 이것으로 보여 준다.
"""
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics,
                           QGuiApplication, QPainter, QPen)
from PySide6.QtWidgets import QHBoxLayout, QWidget

import theme
import ui

_current = {}                # "show" / "notice" → 지금 떠 있는 것
EDGE = 12                    # 그림자가 번질 자리
MAX_TEXT = 460


class Toast(QWidget):
    def __init__(self, text, color=None, title="", actions=()):
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                 Qt.NoDropShadowWindowHint)
        if not actions:
            flags |= Qt.WindowTransparentForInput    # 클릭을 가로채지 않는다
        super().__init__(None, flags)
        self.text = text
        self.title = title
        self.swatch = color
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.body_font = QFont(self.font())
        self.body_font.setPointSizeF(10)
        self.body_font.setBold(not title)
        self.title_font = QFont(self.body_font)
        self.title_font.setBold(True)

        flow = Qt.AlignLeft | Qt.TextWordWrap
        space = QRect(0, 0, MAX_TEXT, 2000)
        body = QFontMetrics(self.body_font).boundingRect(space, flow, text)
        head = QFontMetrics(self.title_font).boundingRect(space, flow, title) \
            if title else QRect()
        self.head_h = head.height() + 4 if title else 0
        width = max(body.width(), head.width()) + 4
        height = max(60 if actions else 46, self.head_h + body.height() + 24)
        self.left = 22 + (26 if color is not None else 0)
        self.words = QRectF(EDGE + self.left, EDGE, width, height)
        self.radius = min(height / 2.0, 30.0)

        side = 20
        if actions:
            holder = QWidget(self)
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            for number, (word, slot) in enumerate(actions):
                button = ui.IconButton("", word,
                                       "accept" if number == 0 else "deny",
                                       holder, height=36)
                button.clicked.connect(lambda _=False, s=slot: self._chosen(s))
                row.addWidget(button)
            holder.adjustSize()
            holder.move(int(self.words.right()) + 14,
                        EDGE + int(height - holder.height()) // 2)
            side = 14 + holder.width() + 12
        self.setFixedSize(int(self.left + width + side) + EDGE * 2,
                          int(height) + EDGE * 2)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.close)

    def _chosen(self, slot):
        self.close()
        if slot is not None:
            slot()

    def paintEvent(self, event):
        painter = QPainter(self)
        box = QRectF(self.rect()).adjusted(EDGE, EDGE, -EDGE, -EDGE)
        ui.paint_pill(painter, box, self.radius, theme.color("dock", 245),
                      None, EDGE)
        if self.swatch is not None:
            painter.setPen(QPen(QColor(255, 255, 255, 130), 1))
            painter.setBrush(self.swatch)
            painter.drawEllipse(QRectF(EDGE + 17, box.center().y() - 9,
                                       18, 18))
        flow = Qt.AlignLeft | Qt.TextWordWrap
        words = QRectF(self.words)
        if self.title:
            words.adjust(0, 12, 0, 0)
            painter.setFont(self.title_font)
            painter.setPen(theme.color("on_dock"))
            painter.drawText(words, flow, self.title)
            words.adjust(0, self.head_h, 0, 0)
            painter.setPen(theme.color("dock_sub"))
        else:
            flow |= Qt.AlignVCenter
            painter.setPen(theme.color("on_dock"))
        painter.setFont(self.body_font)
        painter.drawText(words, flow, self.text)
        painter.end()


def _pop(kind, toast, point, ms):
    old = _current.pop(kind, None)
    try:
        if old is not None:
            old.close()
    except RuntimeError:
        pass
    toast.move(point)
    toast.show()
    try:                      # 떠 있는 동안 캡처해도 찍히지 않게
        import winutil
        winutil.exclude_from_capture(int(toast.winId()))
    except Exception:
        pass
    toast.timer.start(max(400, int(ms)))
    toast.destroyed.connect(lambda *_: _forget(kind, toast))
    _current[kind] = toast
    return toast


def show(text, ms=1500, color=None, at=None):
    """마우스 옆 알림을 띄운다. 이전 알림이 있으면 바꿔치기한다."""
    point = QPoint(at) if at is not None else QCursor.pos()
    return _pop("show", Toast(text, color), point + QPoint(8, 12), ms)


def notice(title, text="", actions=(), ms=None):
    """화면 아래 가운데에 알림을 띄운다. actions: [(글자, 할 일), …]"""
    toast = Toast(text or title, None, title if text else "", actions)
    screen = QGuiApplication.screenAt(QCursor.pos()) or \
        QGuiApplication.primaryScreen()
    area = screen.availableGeometry()
    point = QPoint(area.center().x() - toast.width() // 2,
                   area.bottom() - toast.height() - 18)
    if ms is None:
        ms = 2400 + 45 * len(title + text) + (1800 if actions else 0)
    return _pop("notice", toast, point, ms)


def clear():
    """캡처하기 직전에 떠 있는 알림을 모두 치운다."""
    for toast in list(_current.values()):
        try:
            toast.close()
        except RuntimeError:
            pass
    _current.clear()


def _forget(kind, toast):
    if _current.get(kind) is toast:
        _current.pop(kind, None)
