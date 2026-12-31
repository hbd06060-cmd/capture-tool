# -*- coding: utf-8 -*-
"""둥근 막대·아이콘 단추·알림처럼 여러 창이 함께 쓰는 부품.

아이콘은 그림 파일 없이 선으로 그린다. 어떤 화면 배율에서도 또렷하고,
색도 테마를 따라 바로 바뀐다.
"""
from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation,
                            QRectF, QSize, Qt, QTimer, Signal)
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QFontMetrics,
                           QPainter, QPainterPath, QPen, QPolygonF)
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel,
                               QSizePolicy, QWidget)

import theme


# ------------------------------------------------------------------ 아이콘
# 24 x 24 칸 위의 좌표. ("선", 점들) ("면", 점들) ("칸", x, y, 너비, 높이, 둥글기)
# ("원", x, y, 너비, 높이) ("채움", x, y, 너비, 높이, 둥글기)
_CORNERS = [("선", [(4, 8.5), (4, 4), (8.5, 4)]),
            ("선", [(15.5, 4), (20, 4), (20, 8.5)]),
            ("선", [(20, 15.5), (20, 20), (15.5, 20)]),
            ("선", [(8.5, 20), (4, 20), (4, 15.5)])]
ICONS = {
    "select": [("면", [(6, 4), (6, 18), (9.9, 14.6), (12.3, 20), (14.8, 18.9),
                      (12.4, 13.6), (17.6, 13.2)])],
    "rect": [("칸", 4, 5.5, 16, 13, 2.5)],
    "ellipse": [("원", 3.5, 5, 17, 14)],
    "arrow": [("선", [(5, 19), (18.5, 5.5)]),
              ("선", [(9.5, 5), (19, 5), (19, 14.5)])],
    "line": [("선", [(5, 19), (19, 5)])],
    "pen": [("면", [(4.5, 19.5), (5.6, 14.9), (15.8, 4.7), (19.3, 8.2),
                   (9.1, 18.4)]), ("선", [(13.2, 7.3), (16.7, 10.8)])],
    "highlight": [("면", [(8.3, 11.2), (14.8, 3.8), (19.7, 8.4), (12.8, 15.4)]),
                  ("선", [(8.3, 11.2), (6.6, 16.6), (12.8, 15.4)]),
                  ("선", [(4, 20.5), (20, 20.5)])],
    "text": [("선", [(5, 7.5), (5, 5), (19, 5), (19, 7.5)]),
             ("선", [(12, 5), (12, 19)]), ("선", [(9.3, 19), (14.7, 19)])],
    "number": [("원", 3.5, 3.5, 17, 17),
               ("선", [(10, 9.7), (12.4, 8), (12.4, 16)])],
    "mosaic": [("칸", 4, 4, 16, 16, 2.5), ("채움", 4, 4, 5.4, 5.4, 1),
               ("채움", 14.6, 4, 5.4, 5.4, 1), ("채움", 9.3, 9.3, 5.4, 5.4, 0),
               ("채움", 4, 14.6, 5.4, 5.4, 1),
               ("채움", 14.6, 14.6, 5.4, 5.4, 1)],
    "blur": [("방울",)],
    "crop": [("선", [(7, 3), (7, 17), (21, 17)]),
             ("선", [(3, 7), (17, 7), (17, 21)])],
    "undo": [("선", [(8.5, 5), (4.5, 9), (8.5, 13)]), ("돌아감", False)],
    "redo": [("선", [(15.5, 5), (19.5, 9), (15.5, 13)]), ("돌아감", True)],
    "plus": [("선", [(12, 5.5), (12, 18.5)]), ("선", [(5.5, 12), (18.5, 12)])],
    "minus": [("선", [(5.5, 12), (18.5, 12)])],
    "fit": _CORNERS,
    "pin": [("선", [(8.5, 4), (15.5, 4)]),
            ("면", [(10, 4), (10, 10), (7, 14), (17, 14), (14, 10), (14, 4)]),
            ("선", [(12, 14), (12, 20.5)])],
    "ocr": _CORNERS + [("선", [(8.5, 8.8), (15.5, 8.8)]),
                       ("선", [(12, 8.8), (12, 15.8)])],
    "copy": [("칸", 8.5, 8.5, 11.5, 11.5, 2.5),
             ("선", [(5.6, 15.5), (4, 14), (4, 6), (6, 4), (14, 4),
                    (15.5, 5.6)])],
    "save": [("선", [(12, 4), (12, 14.8)]),
             ("선", [(7.6, 10.6), (12, 15), (16.4, 10.6)]),
             ("선", [(5, 19.5), (19, 19.5)])],
    "more": [("채움", 4, 10.4, 3.2, 3.2, 1.6), ("채움", 10.4, 10.4, 3.2, 3.2, 1.6),
             ("채움", 16.8, 10.4, 3.2, 3.2, 1.6)],
    "image": [("칸", 3.5, 4.5, 17, 15, 2.5), ("원", 7, 8, 3, 3),
              ("선", [(4, 17), (9.5, 12.6), (12.5, 15), (16, 11.2),
                     (20, 15)])],
    "trash": [("선", [(4.5, 6.8), (19.5, 6.8)]),
              ("선", [(9, 6.5), (9.6, 4), (14.4, 4), (15, 6.5)]),
              ("선", [(6.3, 7), (7.2, 20), (16.8, 20), (17.7, 7)])],
    "front": [("채움", 4, 4, 11, 11, 2.5),
              ("선", [(18, 9), (20, 9), (20, 20), (9, 20), (9, 18)])],
    "back": [("칸", 4, 4, 11, 11, 2.5),
             ("채움", 17.4, 9, 2.6, 11, 1), ("채움", 9, 17.4, 11, 2.6, 1)],
    "shield": [("면", [(12, 3.5), (19, 6.3), (18.4, 13.5), (12, 20.5),
                      (5.6, 13.5), (5, 6.3)]),
               ("선", [(9, 11.8), (11.3, 14), (15.2, 9.6)])],
    "qr": [("칸", 4, 4, 6, 6, 1.2), ("칸", 14, 4, 6, 6, 1.2),
           ("칸", 4, 14, 6, 6, 1.2), ("채움", 13.4, 13.4, 3, 3, .5),
           ("채움", 17.8, 17.8, 3, 3, .5), ("채움", 17.8, 13.4, 3, 3, .5),
           ("채움", 13.4, 17.8, 3, 3, .5)],
    "scroll": [("칸", 5, 3.5, 14, 17, 2.5), ("선", [(12, 7.5), (12, 16)]),
               ("선", [(9, 13.2), (12, 16.2), (15, 13.2)])],
    "record": [("원", 3.5, 3.5, 17, 17), ("채움", 8, 8, 8, 8, 4)],
    "folder": [("선", [(3.5, 18.5), (3.5, 5.5), (9.5, 5.5), (11.5, 8),
                      (20.5, 8), (20.5, 18.5), (3.5, 18.5)])],
    "check": [("선", [(5, 12.5), (10, 17.3), (19, 7)])],
    "close": [("선", [(6, 6), (18, 18)]), ("선", [(18, 6), (6, 18)])],
}


def draw_icon(painter, name, rect, color, weight=1.7):
    """rect 안에 아이콘을 그린다."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.translate(rect.left(), rect.top())
    painter.scale(rect.width() / 24.0, rect.height() / 24.0)
    line = QPen(QColor(color), weight * 20 / max(1.0, rect.width()) * 1.1,
                Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    for kind, *args in ICONS.get(name, ()):
        painter.setPen(line)
        painter.setBrush(Qt.NoBrush)
        if kind == "선":
            painter.drawPolyline(QPolygonF([QPointF(*p) for p in args[0]]))
        elif kind == "면":
            painter.drawPolygon(QPolygonF([QPointF(*p) for p in args[0]]))
        elif kind == "칸":
            painter.drawRoundedRect(QRectF(*args[:4]), args[4], args[4])
        elif kind == "원":
            painter.drawEllipse(QRectF(*args))
        elif kind == "채움":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(*args[:4]), args[4], args[4])
        elif kind == "방울":
            path = QPainterPath(QPointF(12, 3.5))
            path.cubicTo(15, 7.3, 18.5, 10.8, 18.5, 14.3)
            path.cubicTo(18.5, 18, 15.6, 20.7, 12, 20.7)
            path.cubicTo(8.4, 20.7, 5.5, 18, 5.5, 14.3)
            path.cubicTo(5.5, 10.8, 9, 7.3, 12, 3.5)
            painter.drawPath(path)
        elif kind == "돌아감":
            path = QPainterPath(QPointF(4.8, 9))
            path.lineTo(14.2, 9)
            path.arcTo(QRectF(9.2, 9, 10, 10), 90, -180)
            path.lineTo(9.5, 19)
            if args[0]:
                painter.translate(24, 0)
                painter.scale(-1, 1)
            painter.drawPath(path)
    painter.restore()


# -------------------------------------------------------------------- 단추
class IconButton(QAbstractButton):
    """아이콘(과 글자)이 든 둥근 단추.

    tone: "dock" 짙은 막대 위 · "plain" 바탕 위 · "soft" 옅은 바탕 ·
          "primary" 주요 · "accept"/"deny" 알림 속 단추 ·
          "glass" 비치는 카드 위의 보조 단추
    """

    TONES = {   # 바탕, 올렸을 때, 글자, 골랐을 때 바탕, 골랐을 때 글자
        "dock": (None, "dock_hover", "on_dock", "dock_on", "on_dock_on"),
        "plain": (None, "raised", "text", "raised", "text"),
        "soft": ("raised", "hover", "text", "accent", "on_accent"),
        "primary": ("accent", "accent_hover", "on_accent", "accent",
                    "on_accent"),
        "accept": ("dock_on", "dock_on", "on_dock_on", "dock_on",
                   "on_dock_on"),
        "deny": (None, "dock_hover", "on_dock", "dock_on", "on_dock_on"),
        "glass": (None, None, "on_dock", None, "on_dock"),
        "segment": (None, "track", "sub", "track_on", "#141414"),
        "danger": (None, "raised", "bad", "raised", "bad"),
    }

    def __init__(self, icon="", text="", tone="plain", parent=None,
                 below=False, size=20, height=36, arrow=False):
        super().__init__(parent)
        self.icon_name = icon
        self.tone = tone
        self.below = below               # 글자를 아이콘 아래에
        self.icon_px = size
        self.arrow = arrow               # 눌러서 펼치는 메뉴 표시
        self.menu = None
        self._height = height
        self._action = None
        self.look = ""                  # "bold"/"italic"/"underline" 글자 모양
        self.setText(text)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._ring = False               # Tab 키로 옮겨 왔을 때의 테두리
        self.clicked.connect(self._pressed_once)

    def bind(self, action):
        """QAction 과 켜짐·선택 상태를 함께 쓰고, 누르면 그 동작을 한다."""
        self._action = action
        self.setCheckable(action.isCheckable())
        action.changed.connect(self._follow)
        self._follow()
        return self

    def _follow(self):
        action = self._action
        self.setEnabled(action.isEnabled())
        if action.isCheckable():
            self.setChecked(action.isChecked())
        keys = action.shortcut().toString()
        tip = action.toolTip()
        self.setToolTip("%s  (%s)" % (tip, keys) if keys else tip)
        self.update()

    def nextCheckState(self):
        if self._action is None:         # 묶인 단추는 동작 쪽이 정한다
            super().nextCheckState()

    def show_ring(self):
        """키보드로 옮겨 왔다는 테두리를 보인다."""
        self._ring = True
        self.update()

    def focusOutEvent(self, event):
        self._ring = False
        super().focusOutEvent(event)

    def _pressed_once(self):
        if self._action is not None:
            self._action.trigger()
        elif self.menu is not None:
            spot = self.mapToGlobal(QPoint(0, self.height() + 6))
            self.menu.adjustSize()
            if self.menu.property("right"):
                spot.setX(spot.x() + self.width()
                          - self.menu.sizeHint().width())
            self.menu.popup(spot)

    def _font(self):
        font = self.font()
        if self.below:
            font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        font.setWeight(QFont.DemiBold if self.tone in (
            "primary", "accept", "deny", "glass", "soft", "segment") else QFont.Normal)
        if self.look:
            font.setWeight(QFont.Bold if self.look == "bold"
                           else QFont.Normal)
            font.setItalic(self.look == "italic")
            font.setUnderline(self.look == "underline")
        return font

    def sizeHint(self):
        metrics = QFontMetrics(self._font())
        words = metrics.horizontalAdvance(self.text())
        if self.below:
            return QSize(max(50, words + 14), 52)
        if not self.text() or self.look:
            return QSize(self._height, self._height)
        width = words + 28 + (self.icon_px + 6 if self.icon_name else 0) \
            + (12 if self.arrow else 0)
        return QSize(max(self._height, width), self._height)

    minimumSizeHint = sizeHint

    def paintEvent(self, event):
        back, hover, ink, back_on, ink_on = self.TONES[self.tone]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        box = QRectF(self.rect())
        if self.isChecked():
            back, ink = back_on, ink_on
        elif self.isEnabled() and (self.underMouse() or self.isDown()):
            back = hover
        radius = 14 if self.below else box.height() / 2
        if back and self.isEnabled():
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.color(back, 215 if self.isDown() else 255))
            painter.drawRoundedRect(box, radius, radius)
        if self.tone == "glass" or (self.tone == "accept"
                                    and not self.isEnabled()):
            ink = "on_dock"              # 뒤가 비치는 옅은 흰빛
            lit = self.isEnabled() and self.underMouse()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 58 if lit else 32))
            painter.drawRoundedRect(box, radius, radius)
        if self.tone == "deny":
            painter.setPen(QPen(theme.color("dock_line"), 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5),
                                    radius, radius)
        if self._ring:
            painter.setPen(QPen(theme.color("edge"), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(box.adjusted(1, 1, -1, -1),
                                    radius - 1, radius - 1)
        if self.tone == "primary" and not self.isEnabled():
            ink = "text"                 # 꺼졌을 때는 옅은 단추로
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.color("raised"))
            painter.drawRoundedRect(box, radius, radius)
        color = QColor(ink) if ink[0] == "#" else theme.color(ink)
        if not self.isEnabled():
            color.setAlpha(75)
        font = self._font()
        painter.setFont(font)
        size = self.icon_px
        if self.below:
            draw_icon(painter, self.icon_name,
                      QRectF((box.width() - size) / 2, 8, size, size), color)
            painter.setPen(color)
            painter.drawText(QRectF(0, 30, box.width(), 18),
                             Qt.AlignCenter, self.text())
        elif not self.text():
            draw_icon(painter, self.icon_name,
                      QRectF((box.width() - size) / 2,
                             (box.height() - size) / 2, size, size), color)
        else:
            left = 0.0 if self.look else 14.0
            if self.icon_name:
                draw_icon(painter, self.icon_name,
                          QRectF(left - 1, (box.height() - size) / 2,
                                 size, size), color)
                left += size + 5
            painter.setPen(color)
            right = 2 if self.look else 14 + (12 if self.arrow else 0)
            painter.drawText(QRectF(left, 0, box.width() - left - right + 2,
                                    box.height()),
                             Qt.AlignCenter if not self.icon_name
                             else Qt.AlignLeft | Qt.AlignVCenter, self.text())
            if self.arrow:
                x, y = box.width() - 17, box.height() / 2
                painter.setPen(QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap,
                                    Qt.RoundJoin))
                painter.drawPolyline(QPolygonF([
                    QPointF(x - 3.5, y - 1.6), QPointF(x, y + 1.9),
                    QPointF(x + 3.5, y - 1.6)]))
        painter.end()


class ColorDot(QAbstractButton):
    """색 하나를 고르는 동그라미. color 가 없으면 '다른 색' 무지개."""

    def __init__(self, color=None, tip="", parent=None):
        super().__init__(parent)
        self.color = QColor(color) if color else None
        self.setCheckable(True)
        self.setFixedSize(26, 26)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip(tip)

    def nextCheckState(self):
        pass                             # 고른 표시는 편집창이 정한다

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        middle = QRectF(self.rect()).center()
        radius = 9.0 if self.underMouse() or self.isChecked() else 8.0
        if self.color is not None:
            painter.setBrush(self.color)
        else:
            rainbow = QConicalGradient(middle, 90)
            for step in range(7):
                rainbow.setColorAt(step / 6.0,
                                   QColor.fromHsvF((step % 6) / 6.0, .75, 1))
            painter.setBrush(rainbow)
        painter.setPen(QPen(QColor(128, 128, 128, 110), 1))
        painter.drawEllipse(middle, radius, radius)
        if self.isChecked():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(theme.color("text"), 2))
            painter.drawEllipse(middle, 11.8, 11.8)
        painter.end()


class Segments(QWidget):
    """몇 가지 중 하나를 고르는 이어진 단추."""

    picked = Signal(int)

    def __init__(self, labels, index=0, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        theme.style(self, "Segments { background: @track;"
                          " border-radius: 15px; }")
        row = QHBoxLayout(self)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(0)
        self.buttons = []
        for number, label in enumerate(labels):
            button = IconButton("", label, "segment", self, height=27)
            button.setCheckable(True)
            button.nextCheckState = lambda: None
            button.clicked.connect(lambda _=False, n=number: self.pick(n))
            row.addWidget(button)
            self.buttons.append(button)
        self.pick(index, False)

    def pick(self, index, tell=True):
        for number, button in enumerate(self.buttons):
            button.setChecked(number == index)
        if tell:
            self.picked.emit(index)


# -------------------------------------------------------------------- 막대
def paint_pill(painter, rect, radius, back, border=None, shadow=0):
    """부드러운 그림자가 깔린 둥근 막대를 그린다."""
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    for step in range(shadow, 0, -1):
        painter.setBrush(QColor(0, 0, 0, 2))
        grown = rect.adjusted(-step, -step + 3, step, step + 1)
        painter.drawRoundedRect(grown, radius + step, radius + step)
    painter.setPen(QPen(border, 1) if border is not None else Qt.NoPen)
    painter.setBrush(back)
    inner = rect.adjusted(.5, .5, -.5, -.5) if border is not None else rect
    painter.drawRoundedRect(inner, radius, radius)


class Pill(QWidget):
    """단추들을 담는 떠 있는 둥근 막대. tone: "dock" 또는 "card"."""

    SHADOW = 10

    def __init__(self, tone="dock", radius=24, parent=None, pad=(8, 6)):
        super().__init__(parent)
        self.tone = tone
        self.radius = radius
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.row = QHBoxLayout(self)
        edge = self.SHADOW
        self.row.setContentsMargins(edge + pad[0], edge + pad[1],
                                    edge + pad[0], edge + pad[1])
        self.row.setSpacing(2)

    def separator(self):
        line = Divider(self.tone, self)
        self.row.addWidget(line)
        return line

    def paintEvent(self, event):
        painter = QPainter(self)
        edge = self.SHADOW
        box = QRectF(self.rect()).adjusted(edge, edge, -edge, -edge)
        dock = self.tone == "dock"
        paint_pill(painter, box, min(self.radius, box.height() / 2),
                   theme.color("dock" if dock else "surface"),
                   None if dock else theme.color("line"), edge)
        painter.end()


class Divider(QWidget):
    def __init__(self, tone="card", parent=None):
        super().__init__(parent)
        self.tone = tone
        self.setFixedSize(13, 22)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(6, 0, 1, self.height(), theme.color(
            "dock_line" if self.tone == "dock" else "line"))
        painter.end()


class Notice(Pill):
    """창 아래쪽에 잠깐 떠오르는 둥근 알림. 단추를 달 수 있다."""

    def __init__(self, parent):
        super().__init__("dock", 30, parent, pad=(20, 10))
        self.row.setSpacing(6)
        self.label = QLabel("", self)
        self.label.setTextFormat(Qt.PlainText)
        theme.style(self.label, "color: @on_dock; font-weight: 600;")
        self.row.addWidget(self.label)
        self._buttons = []
        self.lift = 0                     # 아래에서 띄울 높이
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(180)
        self._slide.setEasingCurve(QEasingCurve.OutCubic)
        self.hide()

    def say(self, text, actions=(), ms=2600):
        """actions: [(글자, 할 일), …] 첫 번째가 강조된다. ms=0 이면 계속."""
        for button in self._buttons:
            self.row.removeWidget(button)
            button.hide()
            button.deleteLater()
        self._buttons = []
        width = max(200, self.parentWidget().width() - 340)
        metrics = self.label.fontMetrics()
        self.label.setText("\n".join(
            metrics.elidedText(part, Qt.ElideMiddle, width)
            for part in text.split("\n")))
        for number, (word, slot) in enumerate(actions):
            button = IconButton("", word, "accept" if number == 0 else "deny",
                                self)
            button.clicked.connect(lambda _=False, s=slot: self._chosen(s))
            self.row.addWidget(button)
            button.show()
            self._buttons.append(button)
        side = self.SHADOW
        self.row.setContentsMargins(side + 22, side + 10,
                                    side + (11 if actions else 22), side + 10)
        self.label.setMinimumHeight(36)
        self.row.activate()
        self.adjustSize()
        spot = self.place(move=False)
        fresh = not self.isVisible()
        self.show()
        self.raise_()
        self._slide.stop()
        if fresh:
            self._slide.setStartValue(spot + QPoint(0, 14))
            self._slide.setEndValue(spot)
            self._slide.start()
        else:
            self.move(spot)
        self._timer.stop()
        if ms:
            self._timer.start(ms + (1800 if actions else 0))

    def _chosen(self, slot):
        self.hide()
        if slot is not None:
            slot()

    def place(self, move=True):
        area = self.parentWidget().rect()
        spot = QPoint((area.width() - self.width()) // 2,
                      area.height() - self.height() - self.lift)
        if move:
            self._slide.stop()
            self.move(spot)
        return spot

    def enterEvent(self, event):
        if self._timer.isActive():        # 읽는 동안은 사라지지 않게
            self._timer.start(self._timer.interval())
        super().enterEvent(event)
