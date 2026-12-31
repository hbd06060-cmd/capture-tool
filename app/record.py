# -*- coding: utf-8 -*-
"""화면 녹화 — 고른 영역 둘레에 테두리와 조작 막대를 띄우고 mp4 로 담는다.

실제로 찍고 담는 일은 movie.py 가 한다.
"""
import os
import time

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QRegion
from PySide6.QtWidgets import QLabel, QWidget

import gif
import movie
import theme
import ui
import winutil

RED = "#ff4d4f"
LINE = 3                         # 테두리 굵기


def clock_text(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return "%d:%02d:%02d" % (seconds // 3600, seconds // 60 % 60,
                                 seconds % 60)
    return "%d:%02d" % (seconds // 60, seconds % 60)


def size_text(count):
    return "%.1fMB" % (count / 1048576.0) if count >= 104858 \
        else "%dKB" % max(1, count // 1024)


class Worker(QThread):
    """찍는 일꾼. 화면이 멈칫하지 않게 따로 돈다."""

    ticked = Signal(float)
    done = Signal(object, str)       # movie.record 의 값 또는 None, 오류 글

    def __init__(self, rect, path, parent=None):
        super().__init__(parent)
        self.rect, self.path = rect, path
        self.enough = False

    def run(self):
        try:
            self.done.emit(movie.record(self.rect, self.path,
                                        lambda: self.enough,
                                        self.ticked.emit), "")
        except movie.MovieError as exc:
            self.done.emit(None, str(exc))
        except Exception as exc:
            self.done.emit(None, "예상하지 못한 문제가 생겼습니다. (%s: %s)"
                           % (type(exc).__name__, exc))


class GifWorker(QThread):
    """동영상을 GIF로 바꾸는 일꾼. done(경로, 정보, 오류 글)

    그만두었으면 경로와 오류 글이 모두 비어 있다.
    """

    ticked = Signal(float)
    done = Signal(str, object, str)

    def __init__(self, source, seconds, parent=None):
        super().__init__(parent)
        self.source, self.seconds = source, seconds
        self.enough = False

    def cancel(self):
        self.enough = True

    def _place(self):
        """동영상 옆, 같은 이름의 gif. 이미 있으면 번호를 붙인다."""
        head = os.path.splitext(self.source)[0]
        path, number = head + ".gif", 2
        while os.path.exists(path):
            path, number = "%s (%d).gif" % (head, number), number + 1
        return path

    def run(self):
        path = self._place()
        folder, name = os.path.split(path)
        part = os.path.join(folder, "만드는 중 - " + name)
        info, wrong = None, ""
        try:
            info = gif.convert(self.source, part, self.seconds,
                               self.ticked.emit, lambda: self.enough)
            if info:
                settle(part, path)
        except gif.GifError as exc:
            wrong = str(exc)
        except Exception as exc:
            wrong = "GIF를 만들지 못했습니다. (%s: %s)" % (
                type(exc).__name__, exc)
        if wrong or not info:
            try:
                os.remove(part)
            except OSError:
                pass
            path = ""
        self.done.emit(path, info, wrong)


def settle(part, path):
    """제 이름으로 바꾼다. 백신이 잠깐 붙들고 있을 수 있어 다시 해 본다."""
    for left in range(9, -1, -1):
        try:
            os.replace(part, path)
            return
        except OSError:
            if not left:
                raise
            time.sleep(.1)


FLAGS = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
         Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)


class Outline(QWidget):
    """녹화하는 영역의 바깥 테두리. 안쪽은 뚫려 있어 클릭이 지나간다."""

    def __init__(self, area):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        edge = LINE + 1                   # 한 칸 띄워 영역 안을 물지 않게
        self.setGeometry(area.adjusted(-edge, -edge, edge, edge))
        whole = QRect(QPoint(0, 0), self.size())
        self.setMask(QRegion(whole).subtracted(
            QRegion(whole.adjusted(LINE, LINE, -LINE, -LINE))))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(RED))
        painter.end()


class Dot(QWidget):
    """깜박이는 빨간 점."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self.lit = True

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        color = QColor(RED)
        color.setAlpha(255 if self.lit else 90)
        painter.setBrush(color)
        painter.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        painter.end()


class Bar(ui.Pill):
    """지난 시간과 [완료] [GIF로 저장] [버리기]."""

    stopped = Signal()
    animated = Signal()
    dropped = Signal()

    def __init__(self, area, hotkey=""):
        super().__init__("dock", 26, None, pad=(16, 8))
        self.setWindowFlags(FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.row.setSpacing(8)
        self.dot = Dot(self)
        self.clock = QLabel("준비 중", self)
        theme.style(self.clock, "color: @on_dock; font-size: 14px;"
                                " font-weight: 700;")
        self.clock.setMinimumWidth(52)
        self.done = ui.IconButton("", "완료", "accept", self)
        self.done.setToolTip("녹화를 마치고 저장합니다"
                             + ("  (%s)" % hotkey if hotkey else ""))
        self.gif = ui.IconButton("", "GIF로 저장", "deny", self)
        self.gif.setToolTip("녹화를 마치고 GIF로도 저장합니다")
        self.drop = ui.IconButton("", "버리기", "deny", self)
        self.drop.setToolTip("저장하지 않고 그만둡니다")
        for widget in (self.dot, self.clock, self.done, self.gif, self.drop):
            self.row.addWidget(widget)
        self.done.clicked.connect(self.stopped.emit)
        self.gif.clicked.connect(self.animated.emit)
        self.drop.clicked.connect(self.dropped.emit)
        self.adjustSize()
        self.move(self._spot(area))

    def _spot(self, area):
        """영역 아래, 안 되면 위. 화면을 꽉 채웠으면 영역 안 아래쪽."""
        screen = QGuiApplication.screenAt(area.center()) or \
            QGuiApplication.primaryScreen()
        room = screen.availableGeometry()
        x = max(room.left(), min(area.center().x() - self.width() // 2,
                                 room.right() - self.width()))
        for y in (area.bottom() + 6, area.top() - self.height() - 6):
            if room.top() <= y and y + self.height() <= room.bottom():
                return QPoint(x, y)
        return QPoint(x, room.bottom() - self.height() - 6)

    def tick(self, seconds):
        self.clock.setText(clock_text(seconds))
        self.dot.lit = int(seconds * 2) % 2 == 0
        self.dot.update()

    def closing(self):
        self.clock.setText("저장하는 중")
        self.done.setEnabled(False)
        self.gif.setEnabled(False)
        self.drop.setEnabled(False)
        self.adjustSize()


class Recording(QObject):
    """녹화 한 번. finished(경로, 정보, 오류 글) — 버렸으면 경로가 빈 글자."""

    finished = Signal(str, object, str)

    def __init__(self, area, rect, path, hotkey="", parent=None):
        """area 는 화면 좌표(논리), rect 는 실제 픽셀 (x, y, 너비, 높이)."""
        super().__init__(parent)
        self.path = str(path)
        # 다 끝나기 전의 파일은 재생되지 않으므로 이름으로 구분해 둔다
        head, tail = os.path.split(self.path)
        self.part = os.path.join(head, "녹화 중 - " + tail)
        self.keep = True
        self.as_gif = False              # 마친 뒤 GIF로도 만들지
        self.outline = Outline(area)
        self.bar = Bar(area, hotkey)
        self.bar.stopped.connect(self.stop)
        self.bar.animated.connect(self.stop_as_gif)
        self.bar.dropped.connect(self.discard)
        self.worker = Worker(rect, self.part, self)
        self.worker.ticked.connect(self.bar.tick)
        self.worker.done.connect(self._done)

    def start(self):
        for window in (self.outline, self.bar):
            window.show()
            winutil.exclude_from_capture(int(window.winId()))
        QTimer.singleShot(120, self._begin)      # 선택 화면이 다 걷힌 뒤에

    def _begin(self):
        if self.bar is not None and not self.worker.enough:
            self.worker.start()
        elif self.bar is not None:               # 시작도 하기 전에 그만뒀다
            self.keep = False
            self._done(None, "")

    def hwnds(self):
        return [int(w.winId()) for w in (self.outline, self.bar)
                if w is not None]

    def stop(self):
        if self.worker.enough:
            return
        self.worker.enough = True
        self.bar.closing()

    def stop_as_gif(self):
        if not self.worker.enough:
            self.as_gif = True
            self.stop()

    def discard(self):
        if not self.worker.enough:
            self.keep = False
            self.stop()

    def finish_now(self):
        """프로그램이 꺼지기 전에 부른다. 파일이 마무리될 때까지 기다린다."""
        self.stop()
        if self.worker.isRunning():
            self.worker.wait(20000)
        QGuiApplication.sendPostedEvents(self, 0)

    def _done(self, info, wrong):
        if self.bar is None:
            return
        for window in (self.outline, self.bar):
            window.close()
        self.outline = self.bar = None
        path = ""
        if info and self.keep and not wrong:
            path = self._settle()
        if not path:
            try:
                os.remove(self.part)
            except OSError:
                pass
            if self.keep and not wrong:
                wrong = "녹화한 파일을 저장하지 못했습니다."
        self.finished.emit(path, info, wrong)

    def _settle(self):
        try:
            settle(self.part, self.path)
            return self.path
        except OSError:
            pass
        return self.part if os.path.isfile(self.part) else ""
