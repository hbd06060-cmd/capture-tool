# -*- coding: utf-8 -*-
"""캡처 이미지 편집 창."""
import math
import os
import time

from PySide6.QtCore import (QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                            Signal)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QCursor,
                           QGuiApplication, QImage, QKeySequence, QPainter,
                           QPen, qGray)
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QPlainTextEdit, QPushButton,
                               QScrollArea, QSlider, QSpinBox, QVBoxLayout,
                               QWidget)

import imageops
import saver
import sharp
import sheet
import theme
import ui
from config import CONFIG
from shapes import Shape
from sheet import MessageBox

TOOLS = [
    ("select", "선택", "V", "도형을 클릭해 옮기거나 Delete로 지웁니다"),
    ("rect", "사각형", "R", "사각형 테두리"),
    ("ellipse", "타원", "E", "원/타원 테두리"),
    ("arrow", "화살표", "A", "가리키는 화살표"),
    ("line", "직선", "L", "직선"),
    ("pen", "펜", "P", "자유롭게 그리기"),
    ("highlight", "형광펜", "H", "반투명 강조"),
    ("text", "글자", "T", "클릭한 자리에 글자 입력"),
    ("number", "번호", "N", "1, 2, 3 순서 표시"),
    ("mosaic", "모자이크", "M", "개인정보를 네모나게 가립니다"),
    ("blur", "흐리게", "B", "선택 영역을 뿌옇게 만듭니다"),
    ("crop", "자르기", "C", "필요한 부분만 남깁니다"),
]

PALETTE = [("#e53935", "빨강"), ("#fb8c00", "주황"), ("#fdd835", "노랑"),
           ("#43a047", "초록"), ("#1e88e5", "파랑"), ("#5e35b1", "보라"),
           ("#000000", "검정"), ("#ffffff", "흰색")]

# 도구 막대에서 사이를 띄울 자리 (이 도구 앞)
TOOL_GAPS = ("rect", "pen", "text", "mosaic", "crop")
# 그리자마자 고른 상태가 되어 바로 옮기고 크기를 바꿀 수 있는 도형
ADJUSTABLE = ("rect", "ellipse", "arrow", "line", "text")

HINTS = {
    "select": "그린 것을 클릭해 고르세요. 글자는 더블클릭하면 고칠 수 있습니다",
    "mosaic": "가릴 부분을 드래그",
    "blur": "흐리게 할 부분을 드래그",
    "crop": "남길 부분을 드래그",
}


class TextInput(QPlainTextEdit):
    """이미지 위에 띄우는 여러 줄 글자 입력 상자."""

    committed = Signal()
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QPlainTextEdit.NoFrame)
        self.textChanged.connect(self._grow)

    def _grow(self):
        lines = max(1, self.toPlainText().count("\n") + 1)
        line_height = self.fontMetrics().height()
        self.setFixedHeight(int(line_height * lines + 14))

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self.cancelled.emit()
            return
        if key in (Qt.Key_Return, Qt.Key_Enter) and \
                (event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)):
            self.committed.emit()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.committed.emit()


class Canvas(QWidget):
    """이미지 + 주석을 그리고 마우스 입력을 처리하는 영역."""

    changed = Signal()
    statusMessage = Signal(str)
    cropChanged = Signal(object)
    selectionChanged = Signal(object)      # 고른 도형(없으면 None)

    def __init__(self, image: QImage, parent=None):
        super().__init__(parent)
        self.base = image
        self.original = image.copy()
        self.shapes = []
        self.zoom = 1.0                # 그림 1 픽셀이 차지하는 논리 픽셀
        self._drawer = sharp.SharpDrawer()
        self.tool = "rect"
        self.color = QColor(CONFIG["pen_color"])
        self.pen_width = int(CONFIG["pen_width"])
        self.font_size = int(CONFIG["font_size"])
        self.fill_shape = False
        self.next_number = 1
        self.mosaic_level = 1          # 0 약함 · 1 보통 · 2 강함
        self.text_bold = True
        self.text_italic = False
        self.text_underline = False
        self.crop_rect = None
        self._crop_handle = None
        self._crop_move_from = None
        self.scroll_area = None
        self._space_held = False
        self._panning = False
        self._pan_from = None
        self._pan_start = (0, 0)

        self._undo = []
        self._redo = []
        self._current = None
        self._drag_rect = None
        self._selected = None
        self._move_last = None
        self._moving_pushed = False
        self._resize_handle = None
        self._editor_box = None
        self._typed_at = 0.0
        self._editing = None           # 고쳐 쓰는 중인 글자
        self._merge = None             # 슬라이더를 끄는 동안 되돌리기를 하나로

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.CrossCursor)
        self._sync_size()

    # ------------------------------------------------------------ 상태
    def _sync_size(self):
        self.setFixedSize(QSize(max(1, math.ceil(self.width_px() - 0.01)),
                                max(1, math.ceil(self.height_px() - 0.01))))
        self.update()

    def set_zoom(self, zoom):
        self.zoom = max(0.1, min(8.0, zoom))
        self._sync_size()

    def zoom_at(self, factor, view_point=None):
        """마우스가 가리키던 지점이 제자리에 남도록 확대·축소한다."""
        area = self.scroll_area
        old = self.zoom
        new = max(0.1, min(8.0, old * factor))
        if abs(new - old) < 1e-6:
            return
        if area is None:
            self.set_zoom(new)
            return
        bar_h = area.horizontalScrollBar()
        bar_v = area.verticalScrollBar()
        if view_point is None:
            view_point = area.viewport().rect().center()
        image_x = (bar_h.value() + view_point.x()) / old
        image_y = (bar_v.value() + view_point.y()) / old
        self.set_zoom(new)
        bar_h.setValue(int(round(image_x * new - view_point.x())))
        bar_v.setValue(int(round(image_y * new - view_point.y())))

    MOSAIC_BLOCKS = (8, 14, 24)
    BLUR_STRENGTH = (5, 8, 14)

    def set_tool(self, tool):
        self._commit_text_box()
        self.tool = tool
        self._selected = None
        self._resize_handle = None
        self.selectionChanged.emit(None)
        self.crop_rect = None
        self._crop_handle = None
        self.cropChanged.emit(self.crop_rect)
        if tool == "select":
            self.setCursor(Qt.ArrowCursor)
        elif tool == "text":
            self.setCursor(Qt.IBeamCursor)
        else:
            self.setCursor(Qt.CrossCursor)
        self.update()

    def push_undo(self):
        self._merge = None
        self._undo.append((self.base, [s.clone() for s in self.shapes],
                           self.next_number))
        if len(self._undo) > 40:
            self._undo.pop(0)
        self._redo.clear()
        self.changed.emit()

    def undo(self):
        if not self._undo:
            return
        self._redo.append((self.base, [s.clone() for s in self.shapes],
                           self.next_number))
        self.base, self.shapes, self.next_number = self._undo.pop()
        self._selected = None
        self._resize_handle = None
        self.selectionChanged.emit(None)
        self._sync_size()
        self.changed.emit()

    def redo(self):
        if not self._redo:
            return
        self._undo.append((self.base, [s.clone() for s in self.shapes],
                           self.next_number))
        self.base, self.shapes, self.next_number = self._redo.pop()
        self._selected = None
        self._resize_handle = None
        self.selectionChanged.emit(None)
        self._sync_size()
        self.changed.emit()

    def reset_edits(self):
        """편집을 모두 지우고 원본으로 되돌린다."""
        if self.base is self.original and not self.shapes:
            return False
        self.push_undo()
        self.base = self.original.copy()
        self.shapes = []
        self.next_number = 1
        self._selected = None
        self._resize_handle = None
        self.selectionChanged.emit(None)
        if self.tool == "crop":
            self.crop_rect = None
            self.cropChanged.emit(None)
        self._sync_size()
        return True

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def is_modified(self):
        return bool(self._undo)

    # ------------------------------------------------------------ 렌더링
    def render_image(self) -> QImage:
        out = self.base.copy()
        painter = QPainter(out)
        painter.setRenderHint(QPainter.Antialiasing, True)
        for shape in self.shapes:
            shape.draw(painter)
        painter.end()
        return out

    def paintEvent(self, event):
        painter = QPainter(self)
        self._drawer.draw(painter, self.base, self.width_px(),
                          self.height_px(), self.devicePixelRatioF() or 1.0)
        painter.scale(self.zoom, self.zoom)
        painter.setRenderHint(QPainter.Antialiasing, True)
        for shape in self.shapes:
            if shape is not self._editing:
                shape.draw(painter)
        if self._current is not None:
            self._current.draw(painter)
        if self._drag_rect is not None:
            pen = QPen(theme.color("edge"), max(1.0, 1.5 / self.zoom), Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self._drag_rect)
        if self.tool == "crop" and self.crop_rect is not None:
            self._paint_crop(painter)
        if self._selected is not None:
            pen = QPen(theme.color("edge"), max(1.0, 1.5 / self.zoom), Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self._selected.bounds())
            self._paint_handles(painter)
        painter.end()

    HANDLE_PIXELS = 10         # 화면에서 보이는 조절점 크기(픽셀)

    def _handle_size(self):
        """확대해도 조절점은 화면상 같은 크기로 보이게."""
        return self.HANDLE_PIXELS / max(0.1, self.zoom)

    def _paint_handles(self, painter):
        shape = self._selected
        if shape is None:
            return
        spots = shape.handles()
        if not spots:
            return
        size = self._handle_size()
        half = size / 2.0
        painter.setPen(QPen(theme.color("edge"), max(1.0, 1.2 / self.zoom)))
        painter.setBrush(QColor("#ffffff"))
        for point in spots.values():
            painter.drawEllipse(QRectF(point.x() - half, point.y() - half,
                                       size, size))

    CROP_HANDLE = 9

    def _paint_crop(self, painter):
        rect = self.crop_rect
        full = QRectF(self.base.rect())
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 110))
        for area in (QRectF(full.left(), full.top(), full.width(),
                            rect.top() - full.top()),
                     QRectF(full.left(), rect.bottom(), full.width(),
                            full.bottom() - rect.bottom()),
                     QRectF(full.left(), rect.top(), rect.left() - full.left(),
                            rect.height()),
                     QRectF(rect.right(), rect.top(),
                            full.right() - rect.right(), rect.height())):
            if area.width() > 0 and area.height() > 0:
                painter.drawRect(area)
        painter.setPen(QPen(QColor("#ffffff"), max(1.0, 1.5 / self.zoom)))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(rect)
        size = self.CROP_HANDLE / max(0.2, self.zoom)
        painter.setPen(QPen(theme.color("edge"), max(1.0, 1.0 / self.zoom)))
        painter.setBrush(QColor("#ffffff"))
        for point in self._crop_points(rect).values():
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2,
                                    size, size))

    @staticmethod
    def _crop_points(rect):
        cx, cy = rect.center().x(), rect.center().y()
        return {"tl": QPointF(rect.left(), rect.top()),
                "tr": QPointF(rect.right(), rect.top()),
                "bl": QPointF(rect.left(), rect.bottom()),
                "br": QPointF(rect.right(), rect.bottom()),
                "t": QPointF(cx, rect.top()), "b": QPointF(cx, rect.bottom()),
                "l": QPointF(rect.left(), cy), "r": QPointF(rect.right(), cy)}

    def _crop_handle_at(self, point):
        if self.crop_rect is None:
            return None
        reach = self.CROP_HANDLE / max(0.2, self.zoom)
        for name, hp in self._crop_points(self.crop_rect).items():
            if abs(hp.x() - point.x()) <= reach and \
                    abs(hp.y() - point.y()) <= reach:
                return name
        return None

    def set_crop_size(self, width, height):
        if self.crop_rect is None:
            return
        rect = QRectF(self.crop_rect)
        rect.setWidth(max(2, min(width, self.base.width() - rect.left())))
        rect.setHeight(max(2, min(height, self.base.height() - rect.top())))
        self.crop_rect = rect
        self.update()

    def width_px(self):
        return self.base.width() * self.zoom

    def height_px(self):
        return self.base.height() * self.zoom

    # ------------------------------------------------------- 좌표 변환
    def to_image(self, pos) -> QPointF:
        return QPointF(pos.x() / self.zoom, pos.y() / self.zoom)

    def to_view(self, point) -> QPoint:
        return QPoint(int(point.x() * self.zoom), int(point.y() * self.zoom))

    # ------------------------------------------------- 화면 끌기 (손 도구)
    def set_space_held(self, held):
        """Space 를 누르고 있는 동안 손 모양으로 바꾼다."""
        if self._space_held == held:
            return
        self._space_held = held
        if held:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self._panning = False
            self._pan_from = None
            self._restore_cursor()        # 원래 도구의 커서로 되돌린다

    def _restore_cursor(self):
        """그리던 내용은 그대로 두고 커서 모양만 도구에 맞게 되돌린다."""
        if self.tool == "select":
            self.setCursor(Qt.ArrowCursor)
        elif self.tool == "text":
            self.setCursor(Qt.IBeamCursor)
        else:
            self.setCursor(Qt.CrossCursor)

    def _can_pan(self):
        area = self.scroll_area
        if area is None:
            return False
        return (area.horizontalScrollBar().maximum() > 0 or
                area.verticalScrollBar().maximum() > 0)

    def _begin_pan(self, global_pos):
        area = self.scroll_area
        if area is None:
            return False
        self._panning = True
        self._pan_from = global_pos
        self._pan_start = (area.horizontalScrollBar().value(),
                           area.verticalScrollBar().value())
        self.setCursor(Qt.ClosedHandCursor)
        return True

    def _do_pan(self, global_pos):
        area = self.scroll_area
        if area is None or self._pan_from is None:
            return
        dx = global_pos.x() - self._pan_from.x()
        dy = global_pos.y() - self._pan_from.y()
        area.horizontalScrollBar().setValue(self._pan_start[0] - dx)
        area.verticalScrollBar().setValue(self._pan_start[1] - dy)

    def _end_pan(self):
        self._panning = False
        self._pan_from = None
        if self._space_held:
            self.setCursor(Qt.OpenHandCursor)
        else:
            self._restore_cursor()

    # -------------------------------------------------------------- 입력
    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton or \
                (self._space_held and event.button() == Qt.LeftButton):
            self._begin_pan(event.globalPosition().toPoint())
            return
        if event.button() != Qt.LeftButton:
            return
        # 누르는 순간 입력 상자가 먼저 닫히므로 방금 닫혔는지도 본다
        typing = self._text_box_open() or \
            time.monotonic() - self._typed_at < 0.15
        self._commit_text_box()
        point = self.to_image(event.position())
        if typing and self.tool == "text":
            return                       # 바깥을 누르면 입력을 끝내기만 한다
        if self.tool not in ("select", "crop") and self._grab_selected(point):
            return

        if self.tool == "select":
            # 이미 고른 도형의 조절점을 먼저 살펴본다
            handle = self._shape_handle_at(point)
            if handle:
                self.push_undo()
                self._resize_handle = handle
                self._move_last = None
                return
            self._selected = None
            for shape in reversed(self.shapes):
                if shape.contains(point):
                    self._selected = shape
                    break
            self._move_last = point
            self.selectionChanged.emit(self._selected)
            self.update()
            return

        if self.tool == "crop":
            handle = self._crop_handle_at(point)
            if handle:
                self._crop_handle = handle
            elif self.crop_rect is not None and self.crop_rect.contains(point):
                self._crop_move_from = point
            else:
                self.crop_rect = QRectF(point, point)
                self._crop_handle = "br"
            self.update()
            return

        if self.tool in ("mosaic", "blur"):
            self._drag_rect = QRectF(point, point)
            self.update()
            return

        if self.tool == "text":
            self._open_text_box(point)
            return

        if self.tool == "number":
            self.push_undo()
            shape = Shape("number", self.color, self.pen_width, False,
                          self.font_size, "", self.next_number)
            shape.points = [point]
            self.shapes.append(shape)
            self.next_number += 1
            self.update()
            return

        shape = Shape(self.tool, self.color, self.pen_width,
                      self.fill_shape, self.font_size)
        shape.points = [point, point]
        self._current = shape
        self.update()

    def _on_outline(self, point):
        """방금 고른 도형의 선 위인지. 안쪽 빈 곳은 새로 그릴 자리로 남긴다."""
        shape = self._selected
        if shape is None or not shape.contains(point):
            return False
        reach = max(4.0, 7.0 / max(0.1, self.zoom)) + shape.width / 2.0
        if shape.kind in ("rect", "ellipse"):
            inner = shape.raw_bounds().adjusted(reach, reach, -reach, -reach)
            return not inner.contains(point)
        if shape.kind in ("line", "arrow"):
            a, b = shape.points[0], shape.points[-1]
            dx, dy = b.x() - a.x(), b.y() - a.y()
            length = math.hypot(dx, dy) or 1.0
            away = abs((point.x() - a.x()) * dy - (point.y() - a.y()) * dx)
            return away / length <= reach
        return True

    def _grab_selected(self, point):
        """그리는 도구를 쓰는 중에도 방금 그린 것은 바로 끌 수 있게 한다."""
        handle = self._shape_handle_at(point)
        if handle:
            self.push_undo()
            self._resize_handle = handle
            self._move_last = None
            return True
        if self.tool == "text" and not (
                self._selected is not None and self._selected.contains(point)):
            for shape in reversed(self.shapes):
                if shape.kind == "text" and shape.contains(point):
                    self.select_shape(shape)
                    break
        if self._on_outline(point):
            self._move_last = point
            return True
        if self._selected is not None:
            self.select_shape(None)
        return False

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self.tool in ("select", "text"):
            point = self.to_image(event.position())
            for shape in reversed(self.shapes):
                if shape.kind == "text" and shape.contains(point):
                    self._move_last = None
                    self._open_text_box(QPointF(shape.points[0]), shape)
                    return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            self._do_pan(event.globalPosition().toPoint())
            return
        point = self.to_image(event.position())
        self.statusMessage.emit("%d, %d" % (int(point.x()), int(point.y())))
        if not (event.buttons() & Qt.LeftButton):
            if self.tool == "crop":
                handle = self._crop_handle_at(point)
                self.setCursor(self._CROP_CURSORS.get(handle, Qt.CrossCursor)
                               if handle else Qt.CrossCursor)
            elif self.tool == "select":
                handle = self._shape_handle_at(point)
                self.setCursor(self._HANDLE_CURSORS.get(handle, Qt.ArrowCursor)
                               if handle else Qt.ArrowCursor)
            elif self._selected is not None and not self._space_held:
                handle = self._shape_handle_at(point)
                if handle:
                    self.setCursor(self._HANDLE_CURSORS.get(
                        handle, Qt.SizeAllCursor))
                elif self._on_outline(point):
                    self.setCursor(Qt.SizeAllCursor)
                else:
                    self._restore_cursor()
            return
        if self.tool == "crop":
            self._drag_crop(point)
            return
        if self._resize_handle is not None and self._selected is not None:
            self._selected.resize(self._resize_handle, point,
                                  bool(event.modifiers() & Qt.ShiftModifier))
            self.update()
            self.changed.emit()
            return
        if self._selected is not None and self._current is None \
                and self._drag_rect is None:
            if self._move_last is not None:
                dx = point.x() - self._move_last.x()
                dy = point.y() - self._move_last.y()
                if dx or dy:
                    if not self._moving_pushed:
                        # push_undo 는 복제본을 저장하므로 원본을 그대로 옮겨도 안전
                        self.push_undo()
                        self._moving_pushed = True
                    self._selected.translate(dx, dy)
                self._move_last = point
                self.update()
            return
        if self._drag_rect is not None:
            self._drag_rect = QRectF(self._drag_rect.topLeft(), point)
            self.update()
            return
        if self._current is not None:
            if self._current.kind in ("pen", "highlight"):
                self._current.points.append(point)
            else:
                self._current.points[-1] = self._constrain(
                    self._current, point, event.modifiers())
            self.update()

    _CROP_CURSORS = {"tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
                     "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
                     "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
                     "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor}

    def _drag_crop(self, point):
        if self.crop_rect is None:
            return
        full = QRectF(self.base.rect())
        point = QPointF(max(full.left(), min(point.x(), full.right())),
                        max(full.top(), min(point.y(), full.bottom())))
        rect = (QRectF(self.crop_rect) if self.crop_rect is not None
                else QRectF(full))
        if self._crop_move_from is not None:
            dx = point.x() - self._crop_move_from.x()
            dy = point.y() - self._crop_move_from.y()
            rect.translate(dx, dy)
            if rect.left() < full.left():
                rect.moveLeft(full.left())
            if rect.top() < full.top():
                rect.moveTop(full.top())
            if rect.right() > full.right():
                rect.moveRight(full.right())
            if rect.bottom() > full.bottom():
                rect.moveBottom(full.bottom())
            self._crop_move_from = point
        elif self._crop_handle:
            h = self._crop_handle
            left, top = rect.left(), rect.top()
            right, bottom = rect.right(), rect.bottom()
            if "l" in h:
                left = point.x()
            if "r" in h:
                right = point.x()
            if h.startswith("t"):
                top = point.y()
            if h.startswith("b"):
                bottom = point.y()
            rect = QRectF(QPointF(min(left, right), min(top, bottom)),
                          QPointF(max(left, right), max(top, bottom)))
        self.crop_rect = rect
        self.cropChanged.emit(rect)
        self.update()

    def apply_crop_now(self):
        """현재 자르기 영역을 적용한다."""
        if self.crop_rect is None:
            return False
        rect = self.crop_rect.toRect()
        if rect.width() < 2 or rect.height() < 2:
            return False
        self.apply_crop(rect)
        self.crop_rect = None
        self.cropChanged.emit(None)
        return True

    def mouseReleaseEvent(self, event):
        if self._panning:
            self._end_pan()
            return
        if event.button() != Qt.LeftButton:
            return
        self._moving_pushed = False
        self._move_last = None
        if self._resize_handle is not None:
            self._resize_handle = None
            self.update()
            return
        if self.tool == "crop":
            self._crop_handle = None
            self._crop_move_from = None
            return
        if self._drag_rect is not None:
            rect = self._drag_rect.normalized().toRect()
            tool = self.tool
            self._drag_rect = None
            if rect.width() > 2 and rect.height() > 2:
                level = max(0, min(2, int(self.mosaic_level)))
                if tool == "mosaic":
                    self.push_undo()
                    self.base = imageops.mosaic(self.base, rect,
                                                self.MOSAIC_BLOCKS[level])
                elif tool == "blur":
                    self.push_undo()
                    self.base = imageops.blur(self.base, rect,
                                              self.BLUR_STRENGTH[level])
            self.update()
            return
        if self._current is not None:
            shape = self._current
            self._current = None
            if shape.is_valid():
                self.push_undo()
                self.shapes.append(shape)
                if shape.kind in ADJUSTABLE:
                    self.select_shape(shape)
            self.update()

    @staticmethod
    def _constrain(shape, point, modifiers):
        """Shift 를 누르면 정사각형 / 정원 / 45도 단위 직선."""
        if not (modifiers & Qt.ShiftModifier) or not shape.points:
            return point
        start = shape.points[0]
        dx = point.x() - start.x()
        dy = point.y() - start.y()
        if shape.kind in ("rect", "ellipse"):
            side = max(abs(dx), abs(dy))
            return QPointF(start.x() + (side if dx >= 0 else -side),
                           start.y() + (side if dy >= 0 else -side))
        if shape.kind in ("line", "arrow"):
            import math
            angle = math.atan2(dy, dx)
            step = math.pi / 4
            angle = round(angle / step) * step
            length = math.hypot(dx, dy)
            return QPointF(start.x() + length * math.cos(angle),
                           start.y() + length * math.sin(angle))
        return point

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            if not self._text_box_open():
                self.set_space_held(True)
                event.accept()
                return
        if self.tool == "crop":
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.apply_crop_now()
                return
            if event.key() == Qt.Key_Escape:
                self.crop_rect = None
                self.cropChanged.emit(None)
                self.update()
                return
        arrows = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0),
                  Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        if event.key() in arrows and self._selected is not None:
            step = 10 if event.modifiers() & Qt.ShiftModifier else 1
            dx, dy = arrows[event.key()]
            self.nudge_selected(dx * step, dy * step)
            return
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and \
                self._selected is not None:
            self.delete_selected()
            return
        if event.key() == Qt.Key_Escape and self._selected is not None:
            self.select_shape(None)
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            if self._space_held:
                self.set_space_held(False)
                event.accept()
                return
        super().keyReleaseEvent(event)

    def _text_box_open(self):
        return bool(self._editor_box)

    # ------------------------------------------------- 도형 크기 조절
    _HANDLE_CURSORS = {
        "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
        "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
        "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
        "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
        "p0": Qt.SizeAllCursor, "p1": Qt.SizeAllCursor,
    }

    def _shape_handle_at(self, point):
        """고른 도형의 조절점 위에 마우스가 있으면 그 이름을 돌려준다."""
        if self._selected is None:
            return None
        spots = self._selected.handles()
        if not spots:
            return None
        reach = max(4.0, self._handle_size() * 0.8)
        best = None
        best_distance = reach
        for name, spot in spots.items():
            distance = max(abs(spot.x() - point.x()), abs(spot.y() - point.y()))
            if distance <= best_distance:
                best_distance = distance
                best = name
        return best

    # ------------------------------------------------- 이미지 자체 변형
    def _after_image_change(self):
        self._selected = None
        self._resize_handle = None
        self.crop_rect = None
        self._crop_handle = None
        self.selectionChanged.emit(None)
        self.cropChanged.emit(None)
        self._sync_size()
        self.changed.emit()

    def transform_image(self, mode):
        """이미지를 돌리거나 뒤집는다. 그려 놓은 주석도 같이 따라간다."""
        if self.base.isNull():
            return False
        width = float(self.base.width())
        height = float(self.base.height())
        if mode == "right":                       # 시계 방향 90도
            image = imageops.rotate(self.base, 90)
            move = lambda x, y: (height - y, x)          # noqa: E731
        elif mode == "left":                      # 반시계 방향 90도
            image = imageops.rotate(self.base, 270)
            move = lambda x, y: (y, width - x)           # noqa: E731
        elif mode == "flip":                      # 좌우 뒤집기
            image = imageops.flip(self.base, True)
            move = lambda x, y: (width - x, y)           # noqa: E731
        elif mode == "flipv":                     # 위아래 뒤집기
            image = imageops.flip(self.base, False)
            move = lambda x, y: (x, height - y)          # noqa: E731
        else:
            return False
        self.push_undo()
        self.base = image
        for shape in self.shapes:
            shape.map_points(move)
        self._after_image_change()
        return True

    def add_frame(self, margin, line, margin_color="#ffffff",
                  line_color="#c8ced8"):
        """바깥에 여백과 테두리를 두른다."""
        margin = max(0, int(margin))
        line = max(0, int(line))
        if margin == 0 and line == 0:
            return False
        self.push_undo()
        self.base = imageops.add_border(self.base, margin, line,
                                        margin_color, line_color)
        pad = margin + line
        for shape in self.shapes:
            shape.translate(pad, pad)
        self._after_image_change()
        return True

    def stamp_text(self, text, corner="br"):
        """오른쪽 아래에 날짜나 기관명을 새긴다."""
        import stamp
        if not (text or "").strip():
            return False
        self.push_undo()
        self.base = stamp.apply(self.base, text, corner)
        self._after_image_change()
        return True

    def scale_image(self, width, height):
        """이미지 크기를 바꾼다. 주석의 위치와 굵기도 같은 비율로 맞춘다."""
        old_w = max(1, self.base.width())
        old_h = max(1, self.base.height())
        width = max(1, int(width))
        height = max(1, int(height))
        if width == old_w and height == old_h:
            return False
        self.push_undo()
        self.base = imageops.resized(self.base, width, height)
        sx = self.base.width() / float(old_w)
        sy = self.base.height() / float(old_h)
        average = (sx + sy) / 2.0
        for shape in self.shapes:
            shape.map_points(lambda x, y: (x * sx, y * sy))   # noqa: B023
            shape.width = max(1, int(round(shape.width * average)))
            shape.font_size = max(8, int(round(shape.font_size * average)))
        self._after_image_change()
        return True

    # --------------------------------------------- 고른 도형 손보기
    def restyle_selected(self, merge=False, **changes):
        """이미 그려 놓은 도형의 색·굵기 등을 지우지 않고 바꾼다."""
        shape = self._selected
        if shape is None:
            return False
        real = {}
        for key, value in changes.items():
            if value is None:
                continue
            if key == "color":
                value = QColor(value)
            if getattr(shape, key, None) != value:
                real[key] = value
        if not real:
            return False
        token = (id(shape), tuple(sorted(real)))
        if not (merge and self._merge == token):
            self.push_undo()
            self._merge = token if merge else None
        for key, value in real.items():
            setattr(shape, key, value)
        self.update()
        self.changed.emit()
        return True

    def delete_selected(self):
        """고른 도형을 지운다."""
        if self._selected is None:
            return False
        self.push_undo()
        try:
            self.shapes.remove(self._selected)
        except ValueError:
            pass
        self.select_shape(None)
        self.changed.emit()
        return True

    def duplicate_selected(self, offset=14):
        """고른 도형을 살짝 옮겨서 하나 더 만든다."""
        shape = self._selected
        if shape is None:
            return False
        self.push_undo()
        copy = shape.clone()
        copy.translate(offset, offset)
        if copy.kind == "number":
            copy.number = self.next_number
            self.next_number += 1
        self.shapes.append(copy)
        self._selected = copy
        self._resize_handle = None
        self.selectionChanged.emit(copy)
        self.update()
        self.changed.emit()
        return True

    def reorder_selected(self, to_front=True):
        """고른 도형을 맨 앞으로 보내거나 맨 뒤로 보낸다."""
        shape = self._selected
        if shape is None or len(self.shapes) < 2:
            return False
        try:
            index = self.shapes.index(shape)
        except ValueError:
            return False
        if to_front and index == len(self.shapes) - 1:
            return False
        if not to_front and index == 0:
            return False
        self.push_undo()
        self.shapes.pop(index)
        if to_front:
            self.shapes.append(shape)
        else:
            self.shapes.insert(0, shape)
        self.update()
        self.changed.emit()
        return True

    def nudge_selected(self, dx, dy):
        """방향키로 고른 도형을 조금씩 옮긴다."""
        if self._selected is None:
            return False
        self.push_undo()
        self._selected.translate(dx, dy)
        self.update()
        self.changed.emit()
        return True

    def select_shape(self, shape):
        self._selected = shape
        self._resize_handle = None
        self.selectionChanged.emit(shape)
        self.update()

    def selected_shape(self):
        return self._selected

    # ---------------------------------------------------------- 글자 입력
    def _open_text_box(self, point, shape=None):
        """글자 입력 상자를 연다. shape 를 주면 이미 쓴 글자를 고친다."""
        if shape is not None:
            self.select_shape(shape)        # 색·크기 칸도 이 글자에 맞춘다
            self._editing = shape
            self.font_size = shape.font_size
            self.color = QColor(shape.color)
        box = TextInput(self)
        self._editor_box = (box, point)
        self._style_text_box()
        if shape is not None:
            box.setPlainText(shape.text)
            box.selectAll()
        box.move(self.to_view(point))
        box.setFixedWidth(max(180, int(260 * self.zoom)))
        box._grow()
        box.show()
        box.setFocus()
        box.committed.connect(self._commit_text_box)
        box.cancelled.connect(self._cancel_text_box)
        self.update()

    def _style_text_box(self):
        """입력 중에 색이나 크기를 바꿔도 바로 보이게 한다."""
        if not self._editor_box:
            return
        box = self._editor_box[0]
        pixels = max(10, int(self.font_size * self.zoom * 1.33))
        # 밝은 글자는 어두운 바탕에서 입력해야 보인다
        back = ("rgba(30,30,30,225)" if qGray(self.color.rgb()) > 150
                else "rgba(255,255,255,238)")
        box.setStyleSheet(
            "QPlainTextEdit { background: %s; border: 2px solid %s;"
            " border-radius: 8px; padding: 3px; color: %s;"
            " font-size: %dpx; font-weight: %s; font-style: %s;"
            " text-decoration: %s; }"
            % (back, theme.COLORS["edge"], self.color.name(), pixels,
               "700" if self.text_bold else "400",
               "italic" if self.text_italic else "normal",
               "underline" if self.text_underline else "none"))
        box._grow()

    def _close_text_box(self):
        if not self._editor_box:
            return None
        box, point = self._editor_box
        self._editor_box = None
        self._typed_at = time.monotonic()
        text = box.toPlainText()
        box.hide()
        box.deleteLater()
        return text, point

    def _cancel_text_box(self):
        self._close_text_box()
        self._editing = None
        self.update()

    def _commit_text_box(self):
        closed = self._close_text_box()
        if closed is None:
            return
        text, point = closed
        old, self._editing = self._editing, None
        if old is not None:
            if not text.strip():
                self._selected = old
                self.delete_selected()
            elif text.rstrip("\n") != old.text and old in self.shapes:
                self.push_undo()
                old.text = text.rstrip("\n")
                self.changed.emit()
        elif text.strip():
            self.push_undo()
            shape = Shape("text", self.color, self.pen_width, False,
                          self.font_size, text.rstrip("\n"), 1,
                          self.text_bold, self.text_italic,
                          self.text_underline)
            shape.points = [QPointF(point)]
            self.shapes.append(shape)
            self.select_shape(shape)
        self.update()

    # -------------------------------------------------------------- 자르기
    def apply_crop(self, rect: QRect):
        rect = rect.intersected(self.base.rect())
        if rect.width() < 2 or rect.height() < 2:
            return
        self.push_undo()
        flattened = self.render_image()
        self.base = flattened.copy(rect)
        self.shapes = []
        self._selected = None
        self._resize_handle = None
        self.selectionChanged.emit(None)
        self._sync_size()

    def select_all_crop(self):
        self._drag_rect = None
        self.update()


class EditorWindow(QMainWindow):
    """편집 창."""

    pinRequested = Signal(QImage)
    ocrRequested = Signal(QImage)
    closed = Signal(object)

    # 높이가 폭의 이 배수 이상이면 '긴 그림' 으로 보고 폭에만 맞춰 연다
    TALL_RATIO = 1.5

    def __init__(self, image: QImage, saved_path=None, parent=None,
                 long_image=False):
        super().__init__(parent)
        self.setWindowTitle("캡처 편집")
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.saved_path = saved_path
        self._asking = False           # 닫을지 묻는 창이 떠 있는지
        self._saved_clean = saved_path is not None
        self._syncing = False          # 도구 막대 값을 맞추는 중인지
        self._hint_text = ""

        self.canvas = Canvas(image, self)
        self.canvas.changed.connect(self._refresh_actions)
        self.canvas.statusMessage.connect(self._show_position)

        self.canvas.cropChanged.connect(self._crop_changed)

        self.scroll = QScrollArea(self)
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setWidget(self.canvas)
        self.canvas.scroll_area = self.scroll      # 손 도구·확대 기준점용
        theme.style(self.scroll,
                    "QScrollArea { background: @stage; border: none; }")
        self.scroll.viewport().setAutoFillBackground(False)

        self.stage = QWidget(self)
        self.stage.setObjectName("stage")
        self.stage.setAttribute(Qt.WA_StyledBackground, True)
        theme.style(self.stage, "QWidget#stage { background: @stage; }")
        column = QVBoxLayout(self.stage)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self._make_actions()
        self.header = self._build_header()
        self.options = self._build_options()
        self.dock = self._build_dock()
        # 두 막대의 너비를 같게 고정해 도구를 바꿔도 칸이 움직이지 않는다
        width = max(self.dock.sizeHint().width(), self._widest_options())
        self.options.setFixedSize(width, 58)
        extra = width - self.dock.sizeHint().width()
        tools = self.dock.findChildren(ui.IconButton)
        for number, button in enumerate(tools):
            more = extra // len(tools) + (number < extra % len(tools))
            button.setFixedWidth(button.sizeHint().width() + more)
        column.addWidget(self.header)
        column.addWidget(self.scroll, 1)
        column.addWidget(self._centered(self.options, 62))
        column.addWidget(self._dock_row())
        self.setCentralWidget(self.stage)
        self.notice = ui.Notice(self.stage)
        self.notice.lift = self.dock.sizeHint().height() + 54
        self.setMinimumSize(900, 560)

        self.canvas.selectionChanged.connect(self._selection_changed)
        self._set_tool("rect")
        self._resize_to_image(image, long_image)
        self._refresh_actions()
        if saved_path:
            self._said_saved(saved_path)

    # ---------------------------------------------------------- 화면 구성
    def _resize_to_image(self, image, long_image=False):
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)
        # 100% 는 '그림 1 픽셀 = 화면 실제 1 픽셀' (윈도우 배율과 무관)
        actual = 1.0 / ((screen.devicePixelRatio() if screen else 1.0) or 1.0)
        shown_w = int(image.width() * actual)
        shown_h = int(image.height() * actual)
        if long_image or image.height() >= image.width() * self.TALL_RATIO:
            self._open_long(available, actual, shown_w, shown_h)
            return
        chrome = self._chrome_height()
        width = min(shown_w + 60, int(available.width() * 0.9))
        height = min(shown_h + chrome, int(available.height() * 0.9))
        self.resize(max(900, width), max(560, height))
        self.canvas.set_zoom(actual)
        if shown_w + 60 > available.width() * 0.9 or \
                shown_h + chrome > available.height() * 0.9:
            fit_w = (available.width() * 0.85) / max(1, image.width())
            fit_h = (available.height() * 0.9 - chrome) / max(1, image.height())
            self.canvas.set_zoom(min(actual, fit_w, fit_h))
        self.move(available.center() - self.rect().center())

    def _open_long(self, available, actual, shown_w, shown_h):
        """스크롤 캡처처럼 긴 그림 — 되도록 원본 크기(100%)로 연다.

        한 화면에 다 넣으면 30% 안팎까지 줄어 글자가 뭉개져 보인다.
        창을 화면 폭까지 넓히고, 그래도 많이 넘칠 때만 폭에 맞춰 줄인다.
        조금 넘치는 정도면 줄이지 않는다 (90% 로만 줄여도 글자가 흐려진다).
        """
        self.resize(max(900, min(shown_w + 60, available.width() - 16)),
                    max(560, min(shown_h + self._chrome_height(),
                                 int(available.height() * 0.9))))
        fit = (available.width() - 50) / float(max(1, shown_w))
        self.canvas.set_zoom(actual if fit >= 0.85 else actual * fit)
        self.move(available.center() - self.rect().center())

    def _make_actions(self):
        """단추·메뉴·단축키가 함께 쓰는 동작들."""
        self._tool_group = QActionGroup(self)
        self._tool_group.setExclusive(True)
        self._tool_actions = {}
        for key, label, shortcut, tip in TOOLS:
            action = QAction(label, self)
            action.setCheckable(True)
            action.setToolTip(tip)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(lambda _=False, k=key: self._set_tool(k))
            self._tool_group.addAction(action)
            self.addAction(action)
            self._tool_actions[key] = action

        def make(text, shortcut, slot, tip=""):
            action = QAction(text, self)
            if isinstance(shortcut, (list, tuple)):
                action.setShortcuts([QKeySequence(k) for k in shortcut])
            elif shortcut:
                action.setShortcut(QKeySequence(shortcut))
            action.setToolTip(tip or text)
            action.triggered.connect(lambda _=False: slot())
            self.addAction(action)       # 메뉴를 열지 않아도 단축키가 듣게
            return action

        self.undo_action = make("실행 취소", "Ctrl+Z", self.canvas.undo)
        self.redo_action = make("다시 실행", ["Ctrl+Y", "Ctrl+Shift+Z"],
                                self.canvas.redo)
        self.reset_action = make("처음 상태로 되돌리기", None,
                                 self._reset_edits)
        self.save_action = make("저장", "Ctrl+S", self.save,
                                "설정한 폴더에 저장합니다")
        self.save_as_action = make("다른 이름으로 저장…", "Ctrl+Shift+S",
                                   self.save_as)
        self.copy_action = make("복사", "Ctrl+C", self.copy_to_clipboard,
                                "클립보드로 복사합니다")
        self.pin_action = make("핀 고정", "Ctrl+T", self.pin,
                               "화면 위에 항상 띄워 둡니다")
        self.ocr_action = make("글자 추출", "Ctrl+E", self.run_ocr,
                               "그림 속 글자를 텍스트로 뽑습니다")
        self.print_action = make("인쇄…", "Ctrl+P", self.print_image)
        self.close_action = make("닫기", "Ctrl+W", self.close)
        self.zoom_in = make("확대", ["Ctrl++", "Ctrl+="],
                            lambda: self._zoom_by(1.25))
        self.zoom_out = make("축소", "Ctrl+-", lambda: self._zoom_by(0.8))
        self.zoom_full = make("원래 크기로 보기", "Ctrl+0",
                              lambda: self._set_zoom(
                                  1.0 / (self.devicePixelRatioF() or 1.0)))
        self.zoom_fit = make("창에 맞춰 보기", "Ctrl+9", self.fit_to_window)

        self.copy_shape = make("복제", "Ctrl+D", self._duplicate_shape,
                               "하나 더 만듭니다")
        self.to_front = make("맨 앞으로", "Ctrl+Shift+Up",
                             lambda: self._order_shape(True))
        self.to_back = make("맨 뒤로", "Ctrl+Shift+Down",
                            lambda: self._order_shape(False))
        self.remove_shape = make("지우기", None, self.canvas.delete_selected,
                                 "지웁니다  (Delete)")
        self._shape_actions = [self.copy_shape, self.to_front, self.to_back,
                               self.remove_shape]

        self.redact_action = make(
            "개인정보 자동 가리기", "Ctrl+Shift+M", self.auto_redact,
            "이메일·전화번호·주민등록번호·카드번호를 찾아 모자이크합니다")

        menu = self.image_menu = QMenu(self)
        for item in self._image_items():
            if item is None:
                menu.addSeparator()
            else:
                menu.addAction(make(*item))
        menu.addSeparator()
        menu.addAction(self.redact_action)

        menu = self.more_menu = QMenu(self)
        menu.setProperty("right", True)
        for action in (self.save_as_action, self.print_action, None,
                       self.zoom_full, self.zoom_fit, None,
                       self.reset_action, None, self.close_action):
            if action is None:
                menu.addSeparator()
            else:
                menu.addAction(action)
        for menu in (self.image_menu, self.more_menu):
            theme.soften_menu(menu)

    def _image_items(self):
        return (
            ("왼쪽으로 돌리기", "Ctrl+Shift+L",
             lambda: self._transform("left")),
            ("오른쪽으로 돌리기", "Ctrl+Shift+R",
             lambda: self._transform("right")),
            ("좌우 뒤집기", None, lambda: self._transform("flip")),
            ("위아래 뒤집기", None, lambda: self._transform("flipv")),
            None,
            ("크기 바꾸기…", None, self._ask_resize),
            ("여백·테두리 두르기…", None, self._ask_frame),
            None,
            ("날짜 도장 찍기", None, lambda: self._stamp(date_only=True)),
            ("워터마크 넣기…", None, lambda: self._stamp(date_only=False)),
        )

    # 위쪽 줄 — 되돌리기 / 보기 크기 / 내보내기
    def _build_header(self):
        bar = QWidget(self)
        bar.setObjectName("header")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        theme.style(bar, "QWidget#header { background: @bg;"
                         " border-bottom: 1px solid @line; }")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 9, 12, 10)
        row.setSpacing(4)

        def button(action, icon, text="", tone="plain"):
            made = ui.IconButton(icon, text, tone, bar).bind(action)
            row.addWidget(made)
            return made

        button(self.undo_action, "undo")
        button(self.redo_action, "redo")
        image = ui.IconButton("image", "이미지", "plain", bar, arrow=True)
        image.setToolTip("돌리기·크기·여백·날짜 도장")
        image.menu = self.image_menu
        row.addWidget(image)
        self.size_label = QLabel("", bar)
        self.size_label.setToolTip("그림 크기 (픽셀)")
        theme.style(self.size_label, "color: @hint;")
        self.size_label.setFixedWidth(104)       # 크기가 바뀌어도 옆이 안 밀리게
        row.addWidget(self.size_label)
        row.addStretch(1)

        button(self.zoom_out, "minus")
        self.zoom_label = ui.IconButton("", "100%", "plain", bar)
        self.zoom_label.bind(self.zoom_full)
        self.zoom_label.setFixedWidth(62)
        row.addWidget(self.zoom_label)
        button(self.zoom_in, "plus")
        button(self.zoom_fit, "fit")
        row.addStretch(1)

        button(self.pin_action, "pin", "핀")
        button(self.ocr_action, "ocr", "글자 추출")
        button(self.copy_action, "copy", "복사", "soft")
        button(self.save_action, "save", "저장", "primary")
        more = ui.IconButton("more", "", "plain", bar)
        more.setToolTip("더 보기")
        more.menu = self.more_menu
        row.addWidget(more)
        return bar

    # 아래쪽 — 고른 도구에 맞춰 바뀌는 막대
    def _build_options(self):
        pill = ui.Pill("card", 23, self, pad=(10, 4))
        self._groups = []           # (보일 도구들, 위젯)

        def group(kinds, *widgets, spacing=2):
            holder = QWidget(pill)
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(spacing)
            line = ui.Divider("card", holder)
            row.addWidget(line)
            for widget in widgets:
                row.addWidget(widget)
            pill.row.addWidget(holder)
            self._groups.append((kinds, holder, line))
            return holder

        def label(text, width=0):
            made = QLabel(text, pill)
            theme.style(made, "color: @sub;")
            if width:
                made.setFixedWidth(width)
                made.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            return made

        def slider(low, high, value, slot):
            made = QSlider(Qt.Horizontal, pill)
            made.setRange(low, high)
            made.setValue(value)
            made.setFixedWidth(92)
            made.setFocusPolicy(Qt.NoFocus)
            made.valueChanged.connect(slot)
            made.sliderReleased.connect(
                lambda: setattr(self.canvas, "_merge", None))
            return made

        self.dots = [ui.ColorDot(color, name, pill) for color, name in PALETTE]
        for dot in self.dots:
            dot.clicked.connect(
                lambda _=False, d=dot: self._apply_color(QColor(d.color)))
        self.other_dot = ui.ColorDot(None, "다른 색 고르기", pill)
        self.other_dot.clicked.connect(self._pick_color)
        lines = ("rect", "ellipse", "arrow", "line", "pen", "highlight")
        fonts = ("text", "number")
        group(lines + fonts, *self.dots, self.other_dot)

        self.width_value = label(str(self.canvas.pen_width), 20)
        self.width_slider = slider(1, 40, self.canvas.pen_width,
                                   self._set_width)
        group(lines, label("굵기"), self.width_slider, self.width_value,
              spacing=7)

        self.font_value = label(str(self.canvas.font_size), 24)
        self.font_slider = slider(8, 160, self.canvas.font_size,
                                  self._set_font_size)
        group(fonts, label("크기"), self.font_slider, self.font_value,
              spacing=7)

        self.fill_check = ui.IconButton("", "채우기", "soft", pill, height=28)
        self.fill_check.setCheckable(True)
        self.fill_check.setToolTip("안쪽을 반투명하게 채웁니다")
        self.fill_check.toggled.connect(self._set_fill)
        group(("rect", "ellipse"), self.fill_check)

        self.style_buttons = {}
        for key, tip, default in (("bold", "굵게", True),
                                  ("italic", "기울임", False),
                                  ("underline", "밑줄", False)):
            button = ui.IconButton("", "가", "soft", pill, height=30)
            button.look = key
            button.setToolTip(tip)
            button.setCheckable(True)
            button.setChecked(default)
            button.toggled.connect(
                lambda on, k=key: self._set_text_style(k, on))
            self.style_buttons[key] = button
        group(("text",), *self.style_buttons.values(), spacing=4)

        self.hint_label = label("")
        # 도구마다 안내 길이가 달라도 그 옆의 단추 자리는 그대로
        metrics = self.hint_label.fontMetrics()
        self.hint_label.setMinimumWidth(8 + max(
            metrics.horizontalAdvance(HINTS[kind])
            for kind in ("mosaic", "blur", "crop")))
        self._hint_group = group(("select", "mosaic", "blur", "crop"),
                                 self.hint_label)
        self._hint_group.layout().setContentsMargins(6, 0, 6, 0)

        levels = ui.Segments(["약하게", "보통", "강하게"], 1, pill)
        levels.picked.connect(
            lambda level: setattr(self.canvas, "mosaic_level", level))
        redact = ui.IconButton("shield", "개인정보 자동으로 찾기", "soft",
                               pill, size=17, height=30)
        redact.bind(self.redact_action)
        group(("mosaic", "blur"), levels, redact, spacing=8)

        self.crop_w = QSpinBox(pill)
        self.crop_h = QSpinBox(pill)
        for spin in (self.crop_w, self.crop_h):
            spin.setRange(2, 40000)
            spin.setSuffix(" px")
            spin.setFixedWidth(92)
            spin.valueChanged.connect(self._crop_size_typed)
        self.crop_ok = ui.IconButton("check", "자르기", "primary", pill,
                                     size=17, height=32)
        self.crop_ok.setToolTip("Enter")
        self.crop_ok.clicked.connect(self._apply_crop)
        cancel = ui.IconButton("", "취소", "plain", pill, height=32)
        cancel.clicked.connect(lambda: self._set_tool("select"))
        group(("crop",), self.crop_w, label("×"), self.crop_h, self.crop_ok,
              cancel, spacing=6)

        # 고른 도형에만 쓰는 것들
        buttons = [ui.IconButton(icon, "", tone, pill, size=18, height=30)
                   .bind(action) for icon, action, tone in (
                       ("copy", self.copy_shape, "plain"),
                       ("front", self.to_front, "plain"),
                       ("back", self.to_back, "plain"),
                       ("trash", self.remove_shape, "danger"))]
        pill.row.addStretch(1)
        self._shape_group = group(None, *buttons, spacing=0)
        return pill

    def _widest_options(self):
        """어느 도구를 골라도 다 들어가는 너비."""
        widest = 0
        for kind in [tool[0] for tool in TOOLS]:
            need = sum(holder.sizeHint().width() + 2
                       for kinds, holder, _line in self._groups
                       if kinds is not None and kind in kinds)
            if kind in ("rect", "ellipse", "text", "pen", "arrow", "number"):
                need += self._shape_group.sizeHint().width()
            widest = max(widest, need)
        margins = self.options.row.contentsMargins()
        return widest + margins.left() + margins.right()

    # 맨 아래 — 도구 막대
    def _build_dock(self):
        dock = ui.Pill("dock", 22, self, pad=(7, 6))
        for key, label, _shortcut, _tip in TOOLS:
            if key in TOOL_GAPS:
                dock.separator()
            dock.row.addWidget(ui.IconButton(
                key, label, "dock", dock, below=True, size=21)
                .bind(self._tool_actions[key]))
        return dock

    def _centered(self, widget, height):
        holder = QWidget(self)
        holder.setFixedHeight(height)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(widget)
        row.addStretch(1)
        return holder

    def _dock_row(self):
        holder = QWidget(self)
        row = QHBoxLayout(holder)
        row.setContentsMargins(14, 0, 14, 8)
        self.pos_label = QLabel("", holder)
        self.pos_label.setToolTip("마우스가 가리키는 자리")
        self.pos_label.setMinimumWidth(1)
        theme.style(self.pos_label, "color: @hint; font-size: 11px;")
        row.addWidget(self.pos_label, 1, Qt.AlignLeft | Qt.AlignBottom)
        row.addWidget(self.dock)
        row.addWidget(QWidget(holder), 1)
        return holder

    def _chrome_height(self):
        """그림 말고 창에 필요한 높이."""
        return (self.header.sizeHint().height() + 62
                + self.dock.sizeHint().height() + 8 + 24)

    # ------------------------------------------------------------- 알림
    def say(self, text, actions=(), ms=2600):
        """창 아래쪽에 둥근 알림을 띄운다."""
        self.notice.say(text, actions, ms)

    def _said_saved(self, path):
        self.setWindowTitle("캡처 편집 — %s" % os.path.basename(path))

        def show():
            from quickview import _reveal
            _reveal(path)
        self.say("저장했습니다  ·  %s" % os.path.basename(path),
                 [("폴더 열기", show)])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "notice"):
            self.notice.place()

    # ----------------------------------------------------------- 자르기
    def _crop_changed(self, rect):
        if not hasattr(self, "crop_ok"):
            return
        active = rect is not None
        for widget in (self.crop_w, self.crop_h, self.crop_ok):
            widget.setEnabled(active)
        if not active:
            return
        self._syncing_crop = True
        self.crop_w.setValue(max(2, int(round(rect.width()))))
        self.crop_h.setValue(max(2, int(round(rect.height()))))
        self._syncing_crop = False

    def _crop_size_typed(self):
        if getattr(self, "_syncing_crop", False):
            return
        self.canvas.set_crop_size(self.crop_w.value(), self.crop_h.value())

    def _apply_crop(self):
        if self.canvas.apply_crop_now():
            self.say("%d × %d 로 잘랐습니다" % (self.canvas.base.width(),
                                          self.canvas.base.height()),
                     [("되돌리기", self.canvas.undo)])
            self._set_tool("select")

    # ------------------------------------------------------------- 도구
    def _sync_options(self):
        """고른 도구나 도형에 필요한 것만 보여 준다."""
        shape = self.canvas.selected_shape()
        kind = shape.kind if shape is not None else self.canvas.tool
        self.hint_label.setText(HINTS.get(kind, ""))
        first = True
        for kinds, holder, line in self._groups:
            on = shape is not None if kinds is None else kind in kinds
            holder.setVisible(on)
            line.setVisible(on and not first)
            first = first and not on
        for action in self._shape_actions:
            action.setEnabled(shape is not None)
        self.options.row.activate()
        if kind == "crop":
            self._crop_changed(self.canvas.crop_rect)

    def _set_tool(self, key):
        self.canvas.set_tool(key)
        action = self._tool_actions.get(key)
        if action is not None and not action.isChecked():
            action.setChecked(True)
        self._show_color(self.canvas.color)
        self._sync_options()

    def _show_color(self, color):
        """고른 색 동그라미에 표시를 한다."""
        color = QColor(color)
        known = False
        for dot in self.dots:
            same = dot.color.rgb() == color.rgb()
            dot.setChecked(same)
            known = known or same
        self.other_dot.setChecked(not known)

    def _pick_color(self):
        color = QColorDialog.getColor(self.canvas.color, self, "색 선택")
        if color.isValid():
            self._apply_color(color)

    def _apply_color(self, color):
        self.canvas.color = QColor(color)
        self._show_color(color)
        self.canvas._style_text_box()
        CONFIG["pen_color"] = color.name()
        CONFIG.save()
        # 고른 도형이 있으면 그 도형 색도 함께 바꾼다
        self.canvas.restyle_selected(color=QColor(color))

    def _set_width(self, value):
        self.canvas.pen_width = value
        self.width_value.setText(str(value))
        CONFIG["pen_width"] = value
        if self._syncing:
            return
        self.canvas.restyle_selected(merge=True, width=value)

    def _set_font_size(self, value):
        self.canvas.font_size = value
        self.font_value.setText(str(value))
        self.canvas._style_text_box()
        CONFIG["font_size"] = value
        if self._syncing:
            return
        self.canvas.restyle_selected(merge=True, font_size=value)

    def _set_fill(self, checked):
        self.canvas.fill_shape = checked
        if self._syncing:
            return
        self.canvas.restyle_selected(fill=checked)

    def _set_text_style(self, key, on):
        setattr(self.canvas, "text_" + key, on)
        self.canvas._style_text_box()
        if self._syncing:
            return
        self.canvas.restyle_selected(**{key: on})

    # ------------------------------------------------ 고른 도형 다루기
    def _selection_changed(self, shape):
        """도형을 고르면 도구 모음이 그 도형의 값을 보여 주게 한다."""
        self._syncing = True
        try:
            if shape is not None:
                self.width_slider.setValue(max(1, min(40, shape.width)))
                self.font_slider.setValue(max(8, min(160, shape.font_size)))
                self.fill_check.setChecked(bool(shape.fill))
                for key, button in self.style_buttons.items():
                    button.setChecked(bool(getattr(shape, key, False)))
                self._show_color(shape.color)
        finally:
            self._syncing = False
        self._sync_options()

    # ------------------------------------------------- 이미지 변형 조작
    def _transform(self, mode):
        names = {"left": "왼쪽으로 돌렸습니다",
                 "right": "오른쪽으로 돌렸습니다",
                 "flip": "좌우로 뒤집었습니다",
                 "flipv": "위아래로 뒤집었습니다"}
        if self.canvas.transform_image(mode):
            self.say("%s (%d × %d)" % (
                names.get(mode, "바꿨습니다"),
                self.canvas.base.width(), self.canvas.base.height()))
            self._refresh_actions()

    def _ask_frame(self):
        dialog = QDialog(self)
        sheet.let_capture(dialog)
        dialog.setWindowTitle("여백 · 테두리")
        form = QFormLayout(dialog)
        margin = QSpinBox(dialog)
        margin.setRange(0, 200)
        margin.setValue(int(CONFIG.get("frame_margin", 12)))
        margin.setSuffix(" 픽셀")
        line = QSpinBox(dialog)
        line.setRange(0, 20)
        line.setValue(int(CONFIG.get("frame_line", 1)))
        line.setSuffix(" 픽셀")
        form.addRow("바깥 여백", margin)
        form.addRow("테두리 선 굵기", line)
        note = QLabel("흰 배경을 캡처했을 때 문서에 붙이면\n"
                      "어디까지가 그림인지 또렷하게 보입니다.", dialog)
        note.setStyleSheet(theme.css("color: @sub; font-size: 12px;"))
        form.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
                                   parent=dialog)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        CONFIG["frame_margin"] = margin.value()
        CONFIG["frame_line"] = line.value()
        CONFIG.save()
        if self.canvas.add_frame(margin.value(), line.value()):
            self.say("여백을 둘렀습니다 (%d × %d)" % (
                self.canvas.base.width(), self.canvas.base.height()))
            self._refresh_actions()

    def _ask_resize(self):
        image = self.canvas.base
        start_w, start_h = image.width(), image.height()
        dialog = QDialog(self)
        sheet.let_capture(dialog)
        dialog.setWindowTitle("이미지 크기 바꾸기")
        form = QFormLayout(dialog)
        width = QSpinBox(dialog)
        width.setRange(1, 20000)
        width.setValue(start_w)
        height = QSpinBox(dialog)
        height.setRange(1, 20000)
        height.setValue(start_h)
        keep = QCheckBox("가로세로 비율 유지", dialog)
        keep.setChecked(True)
        guard = {"busy": False}

        def sync(source):
            if not keep.isChecked() or guard["busy"] or not start_w or not start_h:
                return
            guard["busy"] = True
            try:
                if source == "w":
                    height.setValue(max(1, int(round(
                        width.value() * start_h / float(start_w)))))
                else:
                    width.setValue(max(1, int(round(
                        height.value() * start_w / float(start_h)))))
            finally:
                guard["busy"] = False

        width.valueChanged.connect(lambda: sync("w"))
        height.valueChanged.connect(lambda: sync("h"))
        form.addRow("가로", width)
        form.addRow("세로", height)
        form.addRow(keep)

        quick = QHBoxLayout()
        for label, factor in (("50%", 0.5), ("75%", 0.75), ("100%", 1.0)):
            button = QPushButton(label, dialog)
            button.clicked.connect(
                lambda _=False, f=factor: width.setValue(
                    max(1, int(round(start_w * f)))))
            quick.addWidget(button)
        form.addRow("빠른 선택", quick)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
                                   parent=dialog)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        if self.canvas.scale_image(width.value(), height.value()):
            self.say("크기를 바꿨습니다 (%d × %d)" % (
                self.canvas.base.width(), self.canvas.base.height()))
            self._refresh_actions()

    def _stamp(self, date_only=True):
        import stamp
        text = stamp.today_text()
        if not date_only:
            current = CONFIG.get("watermark_text", "") or ""
            typed, ok = sheet.ask_text(
                self, "워터마크", "이미지 오른쪽 아래에 넣을 글자",
                current or "유디센터")
            if not ok:
                return
            typed = typed.strip()
            if not typed:
                return
            CONFIG["watermark_text"] = typed
            CONFIG.save()
            text = typed
        self.canvas.stamp_text(text)
        self.say("'%s' 를 오른쪽 아래에 넣었습니다" % text)
        self._refresh_actions()

    def auto_redact(self):
        """글자 인식으로 개인정보 자리를 찾아 한 번에 모자이크한다."""
        if getattr(self, "_redact_task", None) is not None:
            return
        try:
            import ocr
            task = ocr.WordsTask(self.canvas.base, CONFIG["ocr_language"] or "")
        except Exception as exc:
            MessageBox.information(self, "개인정보 자동 가리기",
                                    "글자 인식을 시작하지 못했습니다.\n%s" % exc)
            return
        self.say("개인정보를 찾는 중입니다…", ms=0)
        QApplication.setOverrideCursor(Qt.BusyCursor)

        def done(lines):
            self._redact_task = None
            QApplication.restoreOverrideCursor()
            self._apply_redact(lines)

        def failed(message):
            self._redact_task = None
            QApplication.restoreOverrideCursor()
            self.notice.hide()
            MessageBox.information(self, "개인정보 자동 가리기", message)

        task.finished.connect(done)
        task.failed.connect(failed)
        self._redact_task = task
        task.start()

    def _apply_redact(self, lines):
        import redact
        base = self.canvas.base
        found = redact.find(lines, (base.width(), base.height()))
        found = [(kind, rect) for kind, rect in found
                 if rect.width() > 2 and rect.height() > 2]
        if not found:
            self.say("개인정보를 찾지 못했습니다. 모자이크로 직접 가려 주세요",
                     [("모자이크", lambda: self._set_tool("mosaic"))], 5000)
            return
        self.say("개인정보 %d곳을 찾았습니다 (%s)"
                 % (len(found), redact.summary(found)),
                 [("모두 가리기", lambda: self._cover(found)), ("취소", None)],
                 ms=0)

    def _cover(self, found):
        """찾아 둔 자리를 모자이크한다."""
        import redact
        self.canvas.push_undo()
        image = self.canvas.base
        for _kind, rect in found:
            block = max(4, min(Canvas.MOSAIC_BLOCKS[1], rect.height() // 2))
            image = imageops.mosaic(image, rect, block)
        self.canvas.base = image
        self.canvas.update()
        self.canvas.changed.emit()
        self._refresh_actions()
        self.say("%d곳을 가렸습니다 (%s)"
                 % (len(found), redact.summary(found)),
                 [("되돌리기", self.canvas.undo)])

    def _duplicate_shape(self):
        if not self.canvas.duplicate_selected():
            self.say("먼저 선택 도구(V)로 도형을 골라 주세요")

    def _order_shape(self, to_front):
        if self.canvas.reorder_selected(to_front):
            self.say(
                "맨 앞으로 보냈습니다" if to_front else "맨 뒤로 보냈습니다")
        else:
            self.say("순서를 바꿀 도형이 없습니다")

    def _reset_edits(self):
        if not self.canvas.is_modified():
            self.say("되돌릴 편집 내용이 없습니다")
            return
        if self.canvas.reset_edits():
            self.say("처음 캡처한 상태로 되돌렸습니다",
                     [("취소하기", self.canvas.undo)], 4000)

    # ------------------------------------------------------------- 확대
    def _zoom_by(self, factor):
        self.canvas.zoom_at(factor)          # 화면 가운데를 기준으로
        self._refresh_actions()

    def _set_zoom(self, zoom):
        self.canvas.set_zoom(zoom)
        self._refresh_actions()

    def fit_to_window(self):
        area = self.scroll.viewport().size()
        image = self.canvas.base
        if image.width() and image.height():
            self._set_zoom(min((area.width() - 32) / image.width(),
                               (area.height() - 16) / image.height()))

    def wheelEvent(self, event):
        modifiers = event.modifiers()
        if modifiers & Qt.ControlModifier:
            delta = event.angleDelta().y()
            factor = 1.15 if delta > 0 else 1 / 1.15
            # 마우스가 가리키던 지점이 제자리에 남도록
            point = self.scroll.viewport().mapFromGlobal(QCursor.pos())
            if not self.scroll.viewport().rect().contains(point):
                point = None
            self.canvas.zoom_at(factor, point)
            self._refresh_actions()
            event.accept()
            return
        if modifiers & Qt.ShiftModifier:
            delta = event.angleDelta().y() or event.angleDelta().x()
            if delta:
                bar = self.scroll.horizontalScrollBar()
                bar.setValue(bar.value() - delta)
                event.accept()
                return
        super().wheelEvent(event)

    # ------------------------------------------------------------- 손 도구
    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat() \
                and not self.canvas._text_box_open():
            self.canvas.set_space_held(True)
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self.canvas.tool != "select":
            self._set_tool("select")
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self.canvas.set_space_held(False)
            event.accept()
            return
        super().keyReleaseEvent(event)

    def changeEvent(self, event):
        # 창이 비활성화되면 손 모양이 남아 있지 않도록 되돌린다
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow():
            self.canvas.set_space_held(False)
        super().changeEvent(event)

    # ------------------------------------------------------------- 동작
    def image(self) -> QImage:
        self.canvas._commit_text_box()       # 입력 중이던 글자도 담는다
        return self.canvas.render_image()

    def save(self):
        path = saver.save_image(self.image())
        if path:
            self.saved_path = path
            self._saved_clean = True
            self._said_saved(path)
        else:
            MessageBox.warning(self, "저장 실패",
                                "파일을 저장하지 못했습니다.\n"
                                "설정에서 저장 폴더를 확인해 주세요.")
        return path

    def save_as(self):
        suggested = saver.suggest_path()
        path, _selected = QFileDialog.getSaveFileName(
            self, "다른 이름으로 저장", str(suggested),
            "PNG 이미지 (*.png);;JPEG 이미지 (*.jpg);;비트맵 (*.bmp)")
        if not path:
            return None
        if saver.write_image(self.image(), path):
            saver.register(path, self.image())
            self.saved_path = path
            self._saved_clean = True
            self._said_saved(path)
            return path
        MessageBox.warning(self, "저장 실패", "파일을 저장하지 못했습니다.")
        return None

    def copy_to_clipboard(self):
        QGuiApplication.clipboard().setImage(self.image())
        self.say("클립보드에 복사했습니다")

    def pin(self):
        self.pinRequested.emit(self.image())

    def run_ocr(self):
        self.ocrRequested.emit(self.image())

    def print_image(self):
        """미리보기 창을 먼저 보여 주고, 거기서 인쇄한다."""
        try:
            from PySide6.QtGui import QPageLayout
            from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
        except Exception:
            MessageBox.information(self, "인쇄", "이 환경에서는 인쇄를 지원하지 않습니다.")
            return
        image = self.image()
        if image.isNull():
            return
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(self.windowTitle() or "캡처")
        # 가로로 긴 캡처는 용지도 가로로 (미리보기에서 바꿀 수 있음)
        if image.width() > image.height():
            printer.setPageOrientation(QPageLayout.Landscape)
        else:
            printer.setPageOrientation(QPageLayout.Portrait)
        # 캡처 픽셀은 실제 화면 픽셀 → 화면 배율을 알아야 원래 크기로 찍힌다
        screen_dpi = 96.0 * (self.devicePixelRatioF() or 1.0)

        dialog = QPrintPreviewDialog(printer, self)
        sheet.let_capture(dialog)
        dialog.setWindowTitle("인쇄 미리보기")
        dialog.resize(900, 760)
        dialog.paintRequested.connect(
            lambda p: self._paint_print_page(p, image, screen_dpi))
        dialog.exec()

    def _paint_print_page(self, printer, image, screen_dpi):
        """이미지를 화면에서 보던 크기로, 용지보다 크면 줄여서 가운데에 그린다."""
        painter = QPainter()
        if not painter.begin(printer):
            MessageBox.warning(self, "인쇄 실패", "프린터를 시작하지 못했습니다.")
            return
        page_w, page_h = printer.width(), printer.height()
        ratio = printer.resolution() / screen_dpi
        w, h = image.width() * ratio, image.height() * ratio
        if w > page_w or h > page_h:
            shrink = min(page_w / w, page_h / h)
            w, h = w * shrink, h * shrink
        target = QRectF((page_w - w) / 2, (page_h - h) / 2, w, h)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.drawImage(target, image)
        painter.end()

    # ------------------------------------------------------------- 갱신
    def _refresh_actions(self):
        self.undo_action.setEnabled(self.canvas.can_undo())
        self.redo_action.setEnabled(self.canvas.can_redo())
        self.zoom_label.setText("%d%%" % round(
            self.canvas.zoom * (self.devicePixelRatioF() or 1.0) * 100))
        self.size_label.setText("%d × %d" % (self.canvas.base.width(),
                                             self.canvas.base.height()))
        self.reset_action.setEnabled(self.canvas.is_modified())
        if self.canvas.is_modified():
            self._saved_clean = False

    def _show_position(self, text):
        self.pos_label.setText(text)

    # ------------------------------------------------------------- 종료
    def closeEvent(self, event):
        self.canvas._commit_text_box()
        if self.canvas.is_modified() and not self._saved_clean:
            self._asking = True
            try:
                answer = MessageBox.question(
                    self, "편집 내용",
                    "편집한 내용을 저장하지 않고 닫을까요?",
                    MessageBox.Save | MessageBox.Discard | MessageBox.Cancel,
                    MessageBox.Save)
            finally:
                self._asking = False
            if answer == MessageBox.Cancel:
                event.ignore()
                return
            if answer == MessageBox.Save:
                if not self.save():
                    event.ignore()
                    return
        self.closed.emit(self)
        super().closeEvent(event)
