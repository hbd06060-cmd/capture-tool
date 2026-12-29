# -*- coding: utf-8 -*-
"""그림을 화면에 또렷하게 그린다 (편집창·핀 창 공용).

윈도우 배율이 150% 면 Qt 의 '1 픽셀' 은 실제 화면 픽셀 1.5 개다.
캡처한 그림은 실제 픽셀 그대로이므로, 배율을 따지지 않고 그리면
1.5 배로 늘어나 글자가 뭉개진다. 실제 픽셀을 기준으로 맞춰 그린다.
"""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter


class SharpDrawer:
    """축소본을 기억해 두었다가 다시 쓴다 (매번 줄이면 느리다)."""

    def __init__(self):
        self._key = None
        self._small = None

    def draw(self, painter, image, width, height, dpr):
        """image 를 (0, 0) 에서 width x height (논리 픽셀) 크기로 그린다."""
        if image.isNull():
            return
        real_w = max(1, int(round(width * dpr)))
        real_h = max(1, int(round(height * dpr)))
        source, target = image, QRectF(0, 0, width, height)
        smooth = False
        if abs(real_w - image.width()) <= 1 and \
                abs(real_h - image.height()) <= 1:
            # 실제 크기 — 픽셀을 하나도 건드리지 않는다
            target = QRectF(0, 0, image.width() / dpr, image.height() / dpr)
        elif real_w < image.width():
            # 그리면서 줄이면 얇은 획이 끊긴다. 제대로 줄인 그림을 쓴다.
            key = (image.cacheKey(), real_w, real_h)
            if key != self._key:
                self._small = image.scaled(real_w, real_h,
                                           Qt.IgnoreAspectRatio,
                                           Qt.SmoothTransformation)
                self._key = key
            source = self._small
            target = QRectF(0, 0, real_w / dpr, real_h / dpr)
        else:
            # 크게 확대할 때는 픽셀이 보이게, 조금 키울 때는 매끄럽게
            smooth = real_w < image.width() * 2
        if source is image:
            self._key = self._small = None
        painter.setRenderHint(QPainter.SmoothPixmapTransform, smooth)
        painter.drawImage(target, source, QRectF(source.rect()))
