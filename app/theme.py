# -*- coding: utf-8 -*-
"""앱 전체의 색과 모양을 한곳에서 정한다.

색을 바꾸고 싶으면 COLORS 만 고치면 된다. 각 창은 색을 직접 적지 않고
theme.css("color: @sub;") 나 theme.color("accent") 처럼 이름으로 부른다.
"""
import re
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPalette, QPen

COLORS = {
    # 치지직 앱 화면(wwit.design)에서 잰 색을 바탕으로 했다
    "bg": "#131517",           # 창 바탕
    "surface": "#1c1e1f",      # 카드·도구 모음·메뉴
    "raised": "#2e3034",       # 버튼·입력칸
    "hover": "#3b3e43",
    "line": "#2b2e32",         # 구분선·테두리
    "canvas": "#060606",       # 편집 그림 뒤 배경
    "text": "#e5e8f0",
    "sub": "#a9aeb8",          # 설명 글
    "hint": "#868b95",         # 더 흐린 안내
    "disabled": "#5b5f67",
    "accent": "#00ffa3",       # 주요 버튼·선택 테두리
    "accent_hover": "#76fcaa",
    "accent_deep": "#00b377",  # 흰 그림 위에서도 보이는 진한 강조색
    "on_accent": "#0d0d0d",    # 강조색 위의 글자
    "chip": "#e5e8f0",         # 고른 도구 (밝은 알약 모양)
    "on_chip": "#131517",
    "good": "#00ffa3",
    "warn": "#ffb454",
    "bad": "#ff5c5c",
}

_TOKEN = re.compile(r"@([a-z_]+)")


def css(text):
    """스타일 글 속의 @이름 을 실제 색으로 바꾼다."""
    return _TOKEN.sub(lambda m: COLORS.get(m.group(1), m.group(0)), text)


def color(name, alpha=255):
    value = QColor(COLORS[name])
    value.setAlpha(alpha)
    return value


APP_STYLE = """
QToolTip { color: @text; background: @raised; border: 1px solid @line;
           padding: 4px 6px; }

QPushButton {
    color: @text; background: @raised; border: 1px solid @raised;
    border-radius: 6px; padding: 7px 14px; font-weight: 600;
}
QPushButton:hover { background: @hover; border-color: @hover; }
QPushButton:pressed { background: @line; }
QPushButton:focus { border-color: @accent_deep; }
QPushButton:default {
    color: @on_accent; background: @accent; border-color: @accent;
    font-weight: 700;
}
QPushButton:default:hover { background: @accent_hover;
                            border-color: @accent_hover; }
QPushButton:disabled { color: @disabled; background: @surface;
                       border-color: @line; }

QLineEdit, QPlainTextEdit, QTextEdit {
    color: @text; background: @raised; border: 1px solid @line;
    border-radius: 6px; padding: 5px 8px;
    selection-background-color: @accent; selection-color: @on_accent;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border-color: @accent;
}
QLineEdit:disabled { color: @disabled; }

QGroupBox {
    background: @surface; border: 1px solid @line; border-radius: 10px;
    margin-top: 24px; padding: 10px 8px 8px 8px; font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 4px; top: 2px;
                   color: @text; }

QTabWidget::pane { border: none; border-top: 1px solid @line; }
QTabBar::tab {
    color: @hint; background: transparent; padding: 9px 16px;
    border-bottom: 2px solid transparent;
}
QTabBar::tab:hover { color: @text; }
QTabBar::tab:selected { color: @accent; border-bottom-color: @accent;
                        font-weight: 600; }

QListWidget {
    background: @surface; border: 1px solid @line; border-radius: 10px;
    outline: none; padding: 4px;
}
QListWidget::item { color: @text; border-radius: 8px; padding: 4px;
                    border: 2px solid transparent; }
QListWidget::item:hover { background: @raised; }
QListWidget::item:selected { background: @raised; color: @accent;
                             border-color: @accent; }

QMenu { color: @text; background: @surface; border: 1px solid @line;
        padding: 6px; }
QMenu::item { padding: 7px 26px 7px 14px; border-radius: 6px; }
QMenu::item:selected { color: @accent; background: @raised; }
QMenu::item:disabled { color: @disabled; background: transparent; }
QMenu::separator { height: 1px; background: @line; margin: 5px 8px; }

QToolBar { background: @surface; border: none;
           border-bottom: 1px solid @line; padding: 4px 6px; spacing: 0px; }
QToolBar::separator { width: 1px; background: @line; margin: 5px 6px; }
QToolBar QLabel { color: @sub; }
QToolButton { color: @text; background: transparent; border: none;
              border-radius: 13px; padding: 5px 8px; }
QToolButton::menu-indicator { image: none; }
QToolButton:hover { background: @raised; }
QToolButton:pressed { background: @hover; }
QToolButton:checked { color: @on_chip; background: @chip;
                      font-weight: 600; }
QToolButton#primary { color: @on_accent; background: @accent;
                      font-weight: 700; }
QToolButton#primary:hover { background: @accent_hover; }
QToolButton:disabled { color: @disabled; }

QStatusBar { color: @sub; background: @surface; border-top: 1px solid @line; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: @sub; }

QProgressBar { color: @text; background: @raised; border: none;
               border-radius: 6px; min-height: 12px; text-align: center; }
QProgressBar::chunk { background: @accent_deep; border-radius: 6px; }

QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle { background: @hover; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 32px; }
QScrollBar::handle:horizontal { min-width: 32px; }
QScrollBar::handle:hover { background: @disabled; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""

# 스위치와 화살표 모양. 스타일 글은 그림 '파일' 만 받으므로 켤 때마다 임시
# 폴더에 그려 둔다. (자동 업데이트는 코드 파일만 옮기므로 그림을 프로그램에
# 넣어 두면 전달되지 않는다) 그리지 못하면 기본 모양을 그대로 쓴다.
IMAGE_STYLE = """
QCheckBox { spacing: 7px; }
QCheckBox::indicator { width: 34px; height: 20px; }
QCheckBox::indicator:checked { image: url("%(toggle_on)s"); }
QCheckBox::indicator:unchecked { image: url("%(toggle_off)s"); }
QCheckBox::indicator:unchecked:disabled { image: url("%(dim_off)s"); }
QCheckBox::indicator:checked:disabled { image: url("%(dim_on)s"); }

QComboBox, QSpinBox {
    color: @text; background: @raised; border: 1px solid @raised;
    border-radius: 6px; padding: 5px 8px; min-height: 18px;
    selection-background-color: @accent; selection-color: @on_accent;
}
QComboBox:hover, QSpinBox:hover { border-color: @hover; }
QComboBox:focus, QSpinBox:focus { border-color: @accent; }
QComboBox:disabled, QSpinBox:disabled { color: @disabled;
                                        background: @surface; }
QComboBox QLineEdit { border: none; padding: 0; background: transparent; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url("%(down)s"); width: 12px; height: 12px; }
QComboBox QAbstractItemView {
    color: @text; background: @surface; border: 1px solid @line;
    outline: none; selection-background-color: @raised;
    selection-color: @accent;
}
QSpinBox { padding: 5px 2px 5px 8px; }
QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border; width: 18px; border: none;
    background: transparent;
}
QSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button { subcontrol-position: bottom right; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background: @hover; }
QSpinBox::up-arrow { image: url("%(up)s"); width: 10px; height: 10px; }
QSpinBox::down-arrow { image: url("%(down)s"); width: 10px; height: 10px; }
"""


def _toggle(back, knob, on):
    def draw(painter):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(back))
        painter.drawRoundedRect(QRectF(0, 0, 34, 20), 10, 10)
        painter.setBrush(QColor(knob))
        painter.drawEllipse(QRectF(16 if on else 2, 2, 16, 16))
    return 34, 20, draw


def _chevron(up):
    def draw(painter):
        edge, tip = (7.5, 4.5) if up else (4.5, 7.5)
        painter.setPen(QPen(color("sub"), 1.8, Qt.SolidLine, Qt.RoundCap,
                            Qt.RoundJoin))
        painter.drawPolyline([QPointF(2.5, edge), QPointF(6, tip),
                              QPointF(9.5, edge)])
    return 12, 12, draw


def _image_style():
    shapes = {
        "toggle_on": _toggle("#4e40db", "#ffffff", True),
        "toggle_off": _toggle("#45484e", "#ffffff", False),
        "dim_on": _toggle("#2c2857", "#868b95", True),
        "dim_off": _toggle("#25272a", "#5b5f67", False),
        "up": _chevron(True), "down": _chevron(False),
    }
    try:
        folder = Path(tempfile.gettempdir()) / "capture_tool_theme"
        folder.mkdir(parents=True, exist_ok=True)
        paths = {}
        for name, (width, height, draw) in shapes.items():
            for ratio, suffix in ((1, ""), (2, "@2x")):  # 고배율 화면용
                image = QImage(width * ratio, height * ratio,
                               QImage.Format_ARGB32_Premultiplied)
                image.fill(Qt.transparent)
                painter = QPainter(image)
                painter.setRenderHint(QPainter.Antialiasing, True)
                painter.scale(ratio, ratio)
                draw(painter)
                painter.end()
                path = folder / ("%s%s.png" % (name, suffix))
                if not image.save(str(path), "PNG"):
                    return ""
            paths[name] = (folder / (name + ".png")).as_posix()
        return IMAGE_STYLE % paths
    except Exception:
        return ""


def plain_icon(pixmap):
    """목록에서 골라도 그림에 강조색이 덧씌워지지 않는 아이콘."""
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Selected)
    return icon


def _palette():
    pal = QPalette()
    roles = (
        (QPalette.Window, "bg"), (QPalette.WindowText, "text"),
        (QPalette.Base, "raised"), (QPalette.AlternateBase, "surface"),
        (QPalette.Text, "text"), (QPalette.PlaceholderText, "hint"),
        (QPalette.Button, "raised"), (QPalette.ButtonText, "text"),
        (QPalette.BrightText, "bad"), (QPalette.Highlight, "accent"),
        (QPalette.HighlightedText, "on_accent"), (QPalette.Link, "accent"),
        (QPalette.LinkVisited, "accent"), (QPalette.ToolTipBase, "raised"),
        (QPalette.ToolTipText, "text"),
    )
    for role, name in roles:
        pal.setColor(role, color(name))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, color("disabled"))
    pal.setColor(QPalette.Disabled, QPalette.Highlight, color("hover"))
    if hasattr(QPalette, "Accent"):                   # Qt 6.6 부터
        pal.setColor(QPalette.Accent, color("accent"))
    return pal


def _dark_title(window):
    """윈도우 제목 표시줄도 어둡게 (지원하지 않는 버전이면 그대로)."""
    if window is None:
        return
    try:
        import winutil
        winutil.dark_title_bar(int(window.winId()))
    except Exception:
        pass


def apply(app):
    """프로그램을 켤 때 한 번 부른다."""
    app.setStyle("Fusion")
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)   # Qt 6.8 부터
    except Exception:
        pass
    app.setPalette(_palette())
    app.setStyleSheet(css(APP_STYLE + _image_style()))
    app.focusWindowChanged.connect(_dark_title)
