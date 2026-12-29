# -*- coding: utf-8 -*-
"""앱 전체의 색과 모양을 한곳에서 정한다.

색을 바꾸고 싶으면 THEMES 만 고치면 된다. 각 창은 색을 직접 적지 않고
theme.css("color: @sub;") 나 theme.color("accent") 처럼 이름으로 부른다.
"""
import re
import tempfile
import weakref
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QIcon, QImage,
                           QPainter, QPalette, QPen)
from PySide6.QtWidgets import QWidget

THEMES = {
    # 밝게 — 흰 바탕, 검은 알약 단추, 떠 있는 짙은 회색 막대
    "light": {
        "bg": "#ffffff",           # 창 바탕
        "surface": "#ffffff",      # 카드·메뉴
        "raised": "#f0f0f0",       # 버튼·입력칸
        "hover": "#e4e4e4",
        "line": "#ececec",         # 구분선·테두리
        "stage": "#f3f3f3",        # 편집 그림 뒤 배경
        "text": "#141414",
        "sub": "#707070",          # 설명 글
        "hint": "#787878",         # 더 흐린 안내
        "disabled": "#b4b4b4",
        "accent": "#141414",       # 주요 버튼·선택 테두리
        "accent_hover": "#3a3a3a",
        "on_accent": "#ffffff",    # 강조색 위의 글자
        "edge": "#0077ff",         # 그림 위 조절점 (어떤 그림에서도 보이게)
        "mark": "#ffffff",         # 어두워진 화면 위 캡처 테두리
        "on_mark": "#141414",
        "dock": "#404040",         # 떠 있는 막대·알림
        "dock_hover": "#525252",
        "dock_line": "#565656",
        "on_dock": "#ffffff",
        "dock_sub": "#c4c4c4",
        "dock_on": "#ffffff",      # 막대에서 고른 것
        "track": "#f0f0f0", "track_on": "#ffffff",   # 묶음 선택
        "dock_good": "#5fd98a", "dock_bad": "#ff9592",
        "on_dock_on": "#141414",
        "good": "#12a150", "warn": "#b45309", "bad": "#e5484d",
        "switch": "#141414", "switch_off": "#d2d2d2",
        "switch_dim": "#a6a6a6", "switch_off_dim": "#e6e6e6",
        "r_button": "15", "r_field": "10", "r_card": "20",
    },
    # 어둡게 — 거의 검은 바탕에 초록 강조색
    "dark": {
        "bg": "#131517", "surface": "#1c1e1f", "raised": "#2e3034",
        "hover": "#3b3e43", "line": "#2b2e32", "stage": "#0a0b0c",
        "text": "#e5e8f0", "sub": "#a9aeb8", "hint": "#868b95",
        "disabled": "#5b5f67",
        "accent": "#00ffa3", "accent_hover": "#76fcaa",
        "on_accent": "#0d0d0d",
        "edge": "#00b377", "mark": "#00ffa3", "on_mark": "#0d0d0d",
        "dock": "#25282b", "dock_hover": "#3b3e43", "dock_line": "#3b3e43",
        "on_dock": "#e5e8f0", "dock_sub": "#a9aeb8",
        "track": "#2e3034", "track_on": "#e5e8f0",
        "dock_good": "#00ffa3", "dock_bad": "#ff7b7b",
        "dock_on": "#00ffa3", "on_dock_on": "#0d0d0d",
        "good": "#00ffa3", "warn": "#ffb454", "bad": "#ff5c5c",
        "switch": "#4e40db", "switch_off": "#45484e",
        "switch_dim": "#2c2857", "switch_off_dim": "#25272a",
        "r_button": "7", "r_field": "7", "r_card": "12",
    },
}
LABELS = {"light": "밝게 (회색)", "dark": "어둡게 (초록색)"}
DARK = {"dark"}
DEFAULT = "light"
OLD_NAMES = {"mobbin": "light", "chzzk": "dark"}     # v1.13.0 의 이름

FONT = "Noto Sans KR"
FONT_SIZE = 10

COLORS = dict(THEMES[DEFAULT])     # 지금 쓰는 색
_name = DEFAULT
_styled = weakref.WeakKeyDictionary()   # 테마를 바꾸면 다시 칠할 것들


def current():
    return _name


def known(name):
    """설정에 적힌 이름을 지금 쓰는 테마 이름으로."""
    name = OLD_NAMES.get(name, name)
    return name if name in THEMES else DEFAULT


def style(widget, text):
    """@이름 이 든 스타일을 입힌다. 테마를 바꾸면 알아서 다시 입혀진다."""
    _styled[widget] = text
    widget.setStyleSheet(css(text))


_TOKEN = re.compile(r"@(r_[a-z]+?(?=px)|[a-z_]+)")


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
    border-radius: @r_buttonpx; padding: 7px 15px; font-weight: 600;
    min-height: 17px;
}
QPushButton:hover { background: @hover; border-color: @hover; }
QPushButton:pressed { background: @line; }
QPushButton:focus { border-color: @edge; }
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
    border-radius: @r_fieldpx; padding: 5px 10px;
    selection-background-color: @accent; selection-color: @on_accent;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border-color: @accent;
}
QLineEdit:disabled { color: @disabled; }

QFrame#card { background: @surface; border: 1px solid @line;
               border-radius: @r_cardpx; }

QGroupBox {
    background: @surface; border: 1px solid @line; border-radius: @r_cardpx;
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
QTabBar::tab:selected { color: @accent; border-bottom-color: @accent; }

QListWidget {
    background: @surface; border: 1px solid @line; border-radius: @r_cardpx;
    outline: none; padding: 4px;
}
QListWidget::item { color: @text; border-radius: 8px; padding: 4px;
                    border: 2px solid transparent; }
QListWidget::item:hover { background: @raised; }
QListWidget::item:selected { background: @raised; color: @accent;
                             border-color: @accent; }

QMenu { color: @text; background: @surface; border: 1px solid @line;
        border-radius: 14px; padding: 6px; }
QMenu::item { padding: 8px 28px 8px 14px; border-radius: 9px; }
QMenu::item:selected { color: @accent; background: @raised; }
QMenu::item:disabled { color: @disabled; background: transparent; }
QMenu::separator { height: 1px; background: @line; margin: 5px 8px; }

QSlider::groove:horizontal { height: 4px; border-radius: 2px;
                             background: @hover; }
QSlider::sub-page:horizontal { border-radius: 2px; background: @accent; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0;
                             border-radius: 7px; background: @accent; }

QProgressBar { color: @text; background: @raised; border: none;
               border-radius: 6px; min-height: 12px; text-align: center; }
QProgressBar::chunk { background: @edge; border-radius: 6px; }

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
    border-radius: @r_fieldpx; padding: 5px 10px; min-height: 18px;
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
        "toggle_on": _toggle(COLORS["switch"], "#ffffff", True),
        "toggle_off": _toggle(COLORS["switch_off"], "#ffffff", False),
        "dim_on": _toggle(COLORS["switch_dim"], "#ffffff", True),
        "dim_off": _toggle(COLORS["switch_off_dim"], "#ffffff", False),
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
                path = folder / ("%s_%s%s.png" % (_name, name, suffix))
                if not image.save(str(path), "PNG"):
                    return ""
            paths[name] = (folder / ("%s_%s.png" % (_name, name))).as_posix()
        return IMAGE_STYLE % paths
    except Exception:
        return ""


def soften_menu(menu):
    """메뉴 모서리를 둥글게 (바깥 네모를 투명하게 한다)."""
    menu.setWindowFlag(Qt.FramelessWindowHint, True)
    menu.setWindowFlag(Qt.NoDropShadowWindowHint, True)
    menu.setAttribute(Qt.WA_TranslucentBackground, True)
    return menu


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


def _title_bar(window):
    """제목 표시줄도 테마 색으로 (지원하지 않는 버전이면 그대로)."""
    if window is None:
        return
    try:
        import winutil
        winutil.title_bar(int(window.winId()), _name in DARK, COLORS["bg"])
    except Exception:
        pass


def _paint(app):
    try:
        app.styleHints().setColorScheme(                       # Qt 6.8 부터
            Qt.ColorScheme.Dark if _name in DARK else Qt.ColorScheme.Light)
    except Exception:
        pass
    app.setPalette(_palette())
    app.setStyleSheet(css(APP_STYLE + _image_style()))


def switch(app, name):
    """테마를 바꾼다. 열려 있는 창에도 바로 적용된다."""
    global _name
    name = known(name)
    if name == _name:
        return
    _name = name
    COLORS.clear()
    COLORS.update(THEMES[name])
    _paint(app)
    for widget, text in list(_styled.items()):
        try:
            widget.setStyleSheet(css(text))
        except RuntimeError:               # 이미 닫힌 창
            pass
    for window in app.topLevelWidgets():
        if window.isVisible():
            _title_bar(window.windowHandle())
        for child in window.findChildren(QWidget):
            child.update()                 # 직접 그리는 단추들
        window.update()


def _load_font(app):
    """글꼴을 앱에 담아 둔 Noto Sans KR 로. 안 되면 원래 글꼴을 쓴다."""
    try:
        import fontdata
        for data in fontdata.load():
            if QFontDatabase.addApplicationFontFromData(QByteArray(data)) < 0:
                return
        font = QFont(FONT)
        font.setPointSizeF(FONT_SIZE)
        font.setHintingPreference(QFont.PreferNoHinting)
        app.setFont(font)
    except Exception:
        pass


def apply(app, name=DEFAULT):
    """프로그램을 켤 때 한 번 부른다."""
    app.setStyle("Fusion")
    _load_font(app)
    switch(app, name)
    _paint(app)
    app.focusWindowChanged.connect(_title_bar)
