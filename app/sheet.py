# -*- coding: utf-8 -*-
"""둥근 카드 모양의 작은 창 — 묻기·알리기·진행 표시·업데이트 안내.

윈도우 제목줄 없이, 뒤가 뿌옇게 비치는 카드로 뜬다. 아무 데나 잡고 끌면
옮겨지고, Enter 는 강조된 단추, Esc 와 × 는 취소다.

QMessageBox 를 쓰던 자리에는 MessageBox 를 그대로 바꿔 넣으면 된다.
"""
import re

from PySide6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation, QRectF,
                            Qt, QTimer, Signal)
from PySide6.QtGui import (QBrush, QColor, QCursor, QGuiApplication, QImage,
                           QPainter, QPainterPath, QPen, QTextOption,
                           QTransform)
from PySide6.QtWidgets import (QAbstractButton, QDialog, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QSizePolicy,
                               QTextEdit, QVBoxLayout, QWidget)

import theme
import ui

EDGE = 22                # 그림자가 번질 자리
PAD = 24                 # 카드 안쪽 여백
RADIUS = 22
SEE_THROUGH = 214        # 바탕의 불투명한 정도 (255 가 꽉 찬 색)
WIDTH = 420              # 글이 차지하는 너비


def plain_text(text):
    """글자를 서식으로 읽히지 않게 바꾼다.

    파이썬의 html 부품을 쓰면 안 된다. 배포본의 내장 파이썬에는 용량을
    줄이느라 빠져 있어서, 부르는 순간 프로그램이 아예 켜지지 않는다.
    """
    for mark, safe in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"),
                       ('"', "&quot;"), ("'", "&#x27;")):
        text = text.replace(mark, safe)
    return text


def _frost(screen):
    """화면을 뿌옇게 흐린 작은 그림. 못 찍으면 None.

    글자가 그대로 비치면 카드의 글을 읽기 어려우므로 흐려서 깐다.
    """
    try:
        shot = screen.grabWindow(0).toImage()
        area = screen.geometry()
        if shot.isNull():
            return None
        shot.setDevicePixelRatio(1)

        def scaled(image, part):
            return image.scaled(max(1, area.width() // part),
                                max(1, area.height() // part),
                                Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        soft = scaled(shot, 8)
        for _ in range(2):
            soft = scaled(scaled(soft, 28), 8)
        return soft.convertToFormat(QImage.Format_RGB32)
    except Exception:
        return None


class Words(QTextEdit):
    """카드 위의 글. 긴 경로도 줄을 바꾸고, 아주 길면 굴려서 본다."""

    def __init__(self, text="", token="on_dock", parent=None, width=WIDTH,
                 limit=300, pick=False):
        super().__init__(parent)
        self.limit = limit
        self.pick = pick                  # 마우스로 글을 고를 수 있게
        self.setReadOnly(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setFixedWidth(width)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setFocusPolicy(Qt.ClickFocus if pick else Qt.NoFocus)
        self.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard if pick
            else Qt.NoTextInteraction)
        self.paint(token)
        self.say(text)

    def paint(self, token):
        theme.style(self, "QTextEdit { color: @%s; background: transparent;"
                          " border: none; border-radius: 0; padding: 0; }"
                          "QScrollBar::handle, QScrollBar::handle:hover"
                          " { background: rgba(255, 255, 255, 70); }"
                          % token)

    def say(self, text, rich=False):
        self.setHtml(text) if rich else self.setPlainText(text)
        self.document().setTextWidth(self.width())
        tall = int(self.document().size().height() + .99)
        rolls = tall > self.limit
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if rolls else Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(min(tall, self.limit))
        # 굴리거나 고를 일이 없으면 여기를 잡고도 창을 끌 수 있게
        self.viewport().setCursor(Qt.IBeamCursor if self.pick
                                  else Qt.ArrowCursor)
        self.setAttribute(Qt.WA_TransparentForMouseEvents,
                          not (rolls or self.pick))


class Bar(QWidget):
    """가는 진행 막대. 얼마나 남았는지 모르면 조각이 흘러간다."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.part = None
        self._step = 0
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._flow)

    def set_part(self, part):
        """0~1, 모르면 None."""
        self.part = part
        self._run()
        self.update()

    def _run(self):
        if self.part is None and self.isVisible():
            self._timer.start(16)
        else:
            self._timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._run()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()

    def _flow(self):
        self._step = (self._step + 1) % 90
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        box = QRectF(self.rect())
        painter.setBrush(QColor(255, 255, 255, 40))
        painter.drawRoundedRect(box, 3, 3)
        painter.setBrush(theme.color("dock_on"))
        if self.part is None:
            piece = box.width() * .3
            left = (box.width() + piece) * self._step / 90.0 - piece
            fill = QRectF(left, 0, piece, box.height()).intersected(box)
        else:
            fill = QRectF(0, 0, box.width() * min(1.0, max(0.0, self.part)),
                          box.height())
        if fill.width() > 0:
            painter.drawRoundedRect(fill, 3, 3)
        painter.end()


def let_capture(dialog):
    """이 창이 떠 있어도 캡처 화면은 마우스와 키를 받게 한다.

    exec() 로 띄운 창은 원래 프로그램의 다른 창을 모두 막는다. 그러면 그 위에
    뜬 캡처 화면이 멈춘 것처럼 보이고, Esc 도 이 창이 먹어 닫혀 버린다.
    '부모 창만 막기' 로 바꿔 두면 부모가 없는 캡처 화면은 막히지 않는다.
    """
    dialog.setWindowModality(Qt.WindowModal)


class Sheet(QDialog):
    """카드 모양 창의 바탕. body 에 내용을, button() 으로 단추를 넣는다."""

    def __init__(self, title="", parent=None, width=WIDTH):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint |
                         Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        let_capture(self)
        self.wide = width
        self.default = None               # Enter 로 눌리는 단추
        self._grab = None
        self._shown = False
        self._behind = None              # (흐린 화면 그림, 그 화면의 자리)

        outer = QVBoxLayout(self)
        side = EDGE + PAD
        outer.setContentsMargins(side, EDGE + 18, side, EDGE + 20)
        outer.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.heading = QLabel(self)
        self.heading.setTextFormat(Qt.PlainText)
        theme.style(self.heading,
                    "color: @on_dock; font-size: 17px; font-weight: 700;")
        self.heading.setFixedHeight(28)
        self.closer = ui.IconButton("close", "", "dock", self, size=16,
                                    height=28)
        self.closer.setToolTip("닫기 (Esc)")
        self.closer.clicked.connect(self.reject)
        head.addWidget(self.heading, 1)
        head.addWidget(self.closer)
        outer.addLayout(head)
        outer.addSpacing(10)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        outer.addLayout(self.body)
        self._gap = QWidget(self)
        self._gap.setFixedHeight(20)
        self._gap.hide()
        outer.addWidget(self._gap)
        self.row = QHBoxLayout()
        self.row.setSpacing(8)
        self.left = QHBoxLayout()
        self.row.addLayout(self.left)
        self.row.addStretch(1)
        outer.addLayout(self.row)
        self.setWindowTitle(title)

    def setWindowTitle(self, title):
        super().setWindowTitle(title or "캡처도구")
        self.heading.setText(self.heading.fontMetrics().elidedText(
            title, Qt.ElideRight, self.wide - 40))

    def words(self, text, token="on_dock", **more):
        label = Words(text, token, self, self.wide, **more)
        self.body.addWidget(label)
        return label

    def button(self, text, slot, main=False, left=False):
        """main 이면 강조하고 Enter 로 눌리게 한다."""
        made = ui.IconButton("", text, "accept" if main else "glass", self,
                             height=36)
        made.setFocusPolicy(Qt.StrongFocus)
        made.clicked.connect(lambda _=False: slot())
        (self.left if left else self.row).addWidget(made)
        if main:
            self.default = made
        self._gap.show()
        return made

    def fit(self):
        """내용에 맞춰 크기를 정한다. 윗변은 제자리에 둔다."""
        self.layout().activate()
        self.setFixedSize(self.wide + 2 * (EDGE + PAD),
                          self.layout().sizeHint().height())

    # ---------------------------------------------------------- 보이기
    def showEvent(self, event):
        if not self._shown:
            self._shown = True
            self.fit()
            self._place()
            if self.default is not None:
                self.default.setFocus(Qt.OtherFocusReason)
            self._fade = QPropertyAnimation(self, b"windowOpacity", self)
            self._fade.setDuration(130)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.setEasingCurve(QEasingCurve.OutCubic)
            self._fade.start()
        super().showEvent(event)
        self.raise_()
        self.activateWindow()

    def _place(self):
        owner = self.parentWidget()
        owner = owner.window() if owner is not None else None
        if owner is not None and owner.isVisible() and \
                not owner.isMinimized():
            middle = owner.frameGeometry().center()
            screen = owner.screen()
        else:
            screen = QGuiApplication.screenAt(QCursor.pos()) or \
                QGuiApplication.primaryScreen()
            middle = screen.availableGeometry().center()
        room = screen.availableGeometry()
        x = middle.x() - self.width() // 2
        y = middle.y() - self.height() // 2
        soft = _frost(screen)             # 아직 보이기 전이라 내 모습은 안 찍힌다
        if soft is not None:
            self._behind = (soft, screen.geometry())
        self.move(max(room.left() - EDGE,
                      min(x, room.right() + EDGE - self.width())),
                  max(room.top() - EDGE,
                      min(y, room.bottom() + EDGE - self.height())))

    def paintEvent(self, event):
        painter = QPainter(self)
        box = QRectF(self.rect()).adjusted(EDGE, EDGE, -EDGE, -EDGE)
        tint = theme.color("dock").darker(135)
        ui.paint_pill(painter, box, RADIUS, tint, None, EDGE - 2)
        if self._behind is not None:
            soft, area = self._behind
            path = QPainterPath()
            path.addRoundedRect(box, RADIUS, RADIUS)
            brush = QBrush(soft)
            spot = self.mapToGlobal(QPoint(0, 0))
            brush.setTransform(QTransform.fromTranslate(
                area.left() - spot.x(), area.top() - spot.y()).scale(
                    area.width() / soft.width(),
                    area.height() / soft.height()))
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
            painter.fillPath(path, brush)
            tint.setAlpha(SEE_THROUGH)
            painter.fillPath(path, tint)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5),
                                RADIUS, RADIUS)
        painter.end()

    def moveEvent(self, event):
        super().moveEvent(event)
        self.update()                     # 비치는 자리도 따라 옮긴다

    # ------------------------------------------------------ 끌기와 키
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self.windowHandle()
            if handle is None or not handle.startSystemMove():
                self._grab = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self._grab is not None:
            self.move(event.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, event):
        self._grab = None

    def focusNextPrevChild(self, forward):
        moved = super().focusNextPrevChild(forward)
        target = self.focusWidget()
        if isinstance(target, ui.IconButton):
            target.show_ring()
        return moved

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            focused = self.focusWidget()
            target = focused if isinstance(focused, QAbstractButton) \
                else self.default
            if target is not None and target.isEnabled():
                target.click()
            return
        super().keyPressEvent(event)      # Esc 는 여기서 reject 로 간다


# ------------------------------------------------------------ 묻기·알리기
_LABELS = (           # 왼쪽부터 놓이는 순서
    (QMessageBox.Cancel, "취소"), (QMessageBox.Discard, "저장 안 함"),
    (QMessageBox.No, "아니요"), (QMessageBox.Close, "닫기"),
    (QMessageBox.Save, "저장"), (QMessageBox.Yes, "예"),
    (QMessageBox.Ok, "확인"),
)
_WAY_OUT = (QMessageBox.Cancel, QMessageBox.No, QMessageBox.Close,
            QMessageBox.Ok)


class MessageBox(Sheet):
    """QMessageBox 처럼 쓰는 카드 창 (이 앱이 쓰는 기능만 있다)."""

    AcceptRole = QMessageBox.AcceptRole
    RejectRole = QMessageBox.RejectRole
    ActionRole = QMessageBox.ActionRole
    Yes, No, Ok = QMessageBox.Yes, QMessageBox.No, QMessageBox.Ok
    Save, Discard = QMessageBox.Save, QMessageBox.Discard
    Cancel, Close = QMessageBox.Cancel, QMessageBox.Close

    def __init__(self, parent=None, width=WIDTH):
        super().__init__("", parent, width)
        self._plan = []                   # (글자, 역할)
        self._built = {}
        self._text = self._more = ""
        self._pick = False
        self._clicked = None

    def setText(self, text):
        self._text = text

    def setInformativeText(self, text):
        self._more = text

    def setTextInteractionFlags(self, flags):
        self._pick = bool(flags & Qt.TextSelectableByMouse)

    def addButton(self, text, role):
        """돌려준 값을 clickedButton() 과 비교하면 된다."""
        self._plan.append((text, role))
        return text

    def clickedButton(self):
        return self._clicked

    def _choose(self, text):
        self._clicked = text
        self.accept()

    def exec(self):
        if not self._plan:
            self._plan.append(("확인", self.AcceptRole))
        if self._text:
            self.words(self._text)
        if self._more:
            self.words(self._more, "dock_sub", pick=self._pick)
        # 강조할 것이 늘 맨 오른쪽에 오도록: 닫기 · 다른 일 · 주요
        order = {self.RejectRole: 0, self.ActionRole: 1, self.AcceptRole: 2}
        plan = sorted(self._plan, key=lambda item: order.get(item[1], 1))
        for text, role in plan:
            self.button(text, lambda t=text: self._choose(t),
                        main=text == plan[-1][0])
        return super().exec()

    @classmethod
    def _ask(cls, parent, title, text, buttons, default):
        box = cls(parent)
        box.setWindowTitle(title)
        head, _, rest = text.partition("\n")
        box.words(head)
        if rest.strip():
            box.words(rest.strip("\n"), "dock_sub")
        answer = {"is": next((b for b in _WAY_OUT if buttons & b), cls.Ok)}

        def choose(kind):
            answer["is"] = kind
            box.accept()
        shown = [(kind, word) for kind, word in _LABELS if buttons & kind]
        for kind, word in shown:
            box.button(word, lambda k=kind: choose(k),
                       main=kind == default or len(shown) == 1)
        Sheet.exec(box)
        box.deleteLater()
        return answer["is"]

    @classmethod
    def question(cls, parent, title, text, buttons=None, default=None):
        return cls._ask(parent, title, text,
                        buttons if buttons is not None else cls.Yes | cls.No,
                        default if default is not None else cls.Yes)

    @classmethod
    def information(cls, parent, title, text):
        return cls._ask(parent, title, text, cls.Ok, cls.Ok)

    warning = information


def ask_text(parent, title, text, value=""):
    """한 줄 글자를 받는다. (글자, 확인을 눌렀는지)"""
    box = Sheet(title, parent)
    box.words(text)
    field = QLineEdit(value, box)
    field.setFixedHeight(36)
    theme.style(field, "QLineEdit { color: @on_dock; background: @dock_hover;"
                       " border: 1px solid @dock_line; padding: 4px 12px;"
                       " selection-background-color: @dock_on;"
                       " selection-color: @on_dock_on; }"
                       "QLineEdit:focus { border-color: @dock_on; }")
    box.body.addWidget(field)
    box.button("취소", box.reject)
    box.button("확인", box.accept, main=True)
    QTimer.singleShot(0, lambda: (field.setFocus(), field.selectAll()))
    done = box.exec() == QDialog.Accepted
    typed = field.text()
    box.deleteLater()
    return typed, done


def reference(parent, title, text, hint=""):
    """'키   설명' 줄로 된 글을 두 칸에 가지런히 맞춰 보여 준다."""
    rows = []
    for line in text.split("\n"):
        plain = plain_text(line.strip())
        if not plain:
            continue
        if not line.startswith(" "):
            rows.append("<tr><td colspan=2 style='padding-top:%dpx;"
                        " padding-bottom:4px; color:%s'><b>%s</b></td></tr>"
                        % (18 if rows else 0, theme.COLORS["on_dock"], plain))
            continue
        parts = re.split(r"\s{2,}", line.strip(), maxsplit=1)
        if len(line) - len(line.lstrip()) > 8:       # 앞줄에 이어지는 설명
            parts = ["", line.strip()]
        key, means = (parts + [""])[:2]
        if not means:
            rows.append("<tr><td colspan=2 style='padding:2px 0'>%s</td></tr>"
                        % plain_text(key))
        else:
            rows.append("<tr><td width=230 style='padding:2px 12px 2px 0;"
                        " color:%s'>%s</td><td style='padding:2px 0'>%s</td>"
                        "</tr>" % (theme.COLORS["on_dock"], plain_text(key),
                                   plain_text(means)))
    box = Sheet(title, parent, 600)
    if hint:
        box.words(hint, "dock_sub")
    table = box.words("", "dock_sub", limit=460)
    table.say("<table width='100%%' cellspacing=0 cellpadding=0>%s</table>"
              % "".join(rows), rich=True)
    box.button("닫기", box.accept, main=True)
    box.exec()
    box.deleteLater()


# -------------------------------------------------------------- 기다리는 중
class Progress(Sheet):
    """오래 걸리는 일을 하는 동안 떠 있는 작은 카드."""

    canceled = Signal()

    def __init__(self, title, text, cancel=False):
        super().__init__(title, None, 320)
        self.over = False
        self.words(text, "dock_sub")
        self.bar = Bar(self)
        self.body.addSpacing(4)
        self.body.addWidget(self.bar)
        if cancel:
            self.button("취소", self.reject)

    def start(self, wait=200):
        """금방 끝나면 아예 보이지 않도록 조금 뒤에 띄운다."""
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.timeout.connect(self._appear)
        self._wait.start(wait)

    def _appear(self):
        if not self.over:
            self.show()

    def finish(self):
        self.over = True
        self.hide()
        self.deleteLater()

    def reject(self):
        if not self.over:
            self.canceled.emit()
            self.finish()
