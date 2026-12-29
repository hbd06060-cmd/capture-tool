# -*- coding: utf-8 -*-
"""설정 창."""
import copy
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QKeySequence, QPainter, QPainterPath,
                           QPen)
from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget)

import theme
import winutil
from config import CONFIG, DEFAULTS, HOTKEY_LABELS, default_save_dir
import sheet
from sheet import MessageBox

NAME_PRESETS = [
    ("캡처_%Y%m%d_%H%M%S", "캡처_20260825_143012"),
    ("%Y-%m-%d_%H%M%S", "2026-08-25_143012"),
    ("screenshot_%Y%m%d_%H%M%S", "screenshot_20260825_143012"),
    ("캡처 %m월%d일 %H시%M분%S초", "캡처 08월25일 14시30분12초"),
    ("%W_%Y%m%d_%H%M%S", "카카오톡_20260825_143012"),
    ("캡처_%W_%Y%m%d", "캡처_카카오톡_20260825"),
]

# 파일 이름 미리보기에 쓸 가짜 창 제목
PREVIEW_WINDOW = "카카오톡"

_MOD_KEYS = (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta,
             Qt.Key_unknown)


class HotkeyEdit(QLineEdit):
    """단축키를 눌러서 지정하는 입력칸."""

    def __init__(self, value="", parent=None):
        super().__init__(value, parent)
        self.setReadOnly(True)
        self.setPlaceholderText("여기를 클릭하고 원하는 키를 누르세요")
        self.setCursor(Qt.PointingHandCursor)
        self.setClearButtonEnabled(True)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Escape,):
            self.clearFocus()
            return
        if key in (Qt.Key_Backspace, Qt.Key_Delete):
            self.setText("")
            return
        if key in _MOD_KEYS:
            return
        modifiers = event.modifiers()
        sequence = QKeySequence(int(modifiers.value) | int(key))
        text = sequence.toString(QKeySequence.PortableText)
        if text:
            self.setText(text)

    def keyReleaseEvent(self, event):
        pass


class ThemeCard(QAbstractButton):
    """테마 하나를 작은 편집창 그림으로 보여 주는 카드."""

    def __init__(self, name, label, parent=None):
        super().__init__(parent)
        self.colors = theme.THEMES[name]
        self.setText(label)
        self.setCheckable(True)
        self.setFixedSize(230, 176)
        self.setCursor(Qt.PointingHandCursor)

    def nextCheckState(self):
        pass                                # 고른 표시는 설정 창이 정한다

    def paintEvent(self, event):
        c = {k: QColor(v) for k, v in self.colors.items() if v[0] == "#"}
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        box = QRectF(3, 3, self.width() - 6, 140)
        path = QPainterPath()
        path.addRoundedRect(box, 16, 16)
        p.save()
        p.setClipPath(path)
        p.fillRect(box, c["stage"])
        p.fillRect(QRectF(3, 3, box.width(), 26), c["bg"])
        p.setPen(Qt.NoPen)
        p.setBrush(c["accent"])
        p.drawRoundedRect(QRectF(182, 9, 36, 14), 7, 7)
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(55, 40, 120, 58), 3, 3)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#e53935"), 2))
        p.drawRoundedRect(QRectF(70, 52, 52, 26), 2, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(c["dock"])
        p.drawRoundedRect(QRectF(47, 108, 136, 26), 11, 11)
        for number in range(5):
            spot = QRectF(54 + number * 26, 113, 18, 16)
            p.setBrush(c["dock_on"] if number == 1 else c["dock_hover"])
            p.drawRoundedRect(spot, 6, 6)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.color("accent"), 3) if self.isChecked()
                 else QPen(theme.color("line"), 1))
        p.drawRoundedRect(box.adjusted(-1, -1, 1, 1), 17, 17)
        font = self.font()
        font.setBold(self.isChecked())
        p.setFont(font)
        p.setPen(theme.color("text"))
        p.drawText(QRectF(0, 148, self.width(), 24), Qt.AlignCenter, self.text())
        p.end()


# 모든 탭이 함께 쓰는 치수. 탭을 옮겨도 제목·칸의 자리가 똑같도록
# 화면마다 따로 정하지 않고 여기 값만 쓴다.
PAGE_WIDTH = 650
LABEL_WIDTH = 116            # 칸 이름이 차지하는 너비
FIELD_HEIGHT = 32
SPIN_WIDTH = 120


class _WheelGuard(QObject):
    """화면을 굴리다가 숫자나 목록 값이 바뀌지 않게 한다."""

    def eventFilter(self, target, event):
        if event.type() == QEvent.Wheel and not target.hasFocus():
            event.ignore()
            return True
        return False


class SettingsDialog(QDialog):
    applied = Signal()
    check_update_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("캡처도구 설정")
        sheet.let_capture(self)
        self._guard = _WheelGuard(self)
        self._build()
        self._load()
        # 어느 탭에서나 창 크기가 같게 고정한다. 넘치는 탭은 굴려서 본다
        screen = self.screen()
        room = screen.availableGeometry().height() - 60 if screen else 700
        self.setFixedSize(PAGE_WIDTH + 34, max(420, min(720, room)))

    # ---------------------------------------------------------- 화면 구성
    def _build(self):
        layout = QVBoxLayout(self)
        tabs = QTabWidget(self)
        tabs.addTab(self._tab_look(), "화면")
        tabs.addTab(self._tab_general(), "저장 · 동작")
        tabs.addTab(self._tab_recent(), "목록 · 정리")
        tabs.addTab(self._tab_hotkeys(), "단축키")
        tabs.addTab(self._tab_etc(), "기타")
        layout.addWidget(tabs)
        for field in (self.findChildren(QSpinBox)
                      + self.findChildren(QComboBox)):
            field.setFocusPolicy(Qt.StrongFocus)
            field.installEventFilter(self._guard)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel |
            QDialogButtonBox.RestoreDefaults, self)
        buttons.button(QDialogButtonBox.Ok).setText("확인")
        buttons.button(QDialogButtonBox.Cancel).setText("취소")
        buttons.button(QDialogButtonBox.RestoreDefaults).setText("기본값으로")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(
            self._restore_defaults)
        layout.addWidget(buttons)

    # 탭들이 함께 쓰는 틀
    def _page(self):
        """(탭에 넣을 위젯, 구역을 쌓을 세로줄)"""
        area = QScrollArea(self)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = QWidget(area)
        page.setFixedWidth(PAGE_WIDTH)
        column = QVBoxLayout(page)
        column.setContentsMargins(16, 16, 4, 12)
        column.setSpacing(0)
        column.setSizeConstraint(QLayout.SetMinimumSize)
        area.setWidget(page)
        area.setWidgetResizable(True)
        area.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        return area, column

    def _section(self, column, title):
        """제목과 그 아래 카드. 카드를 돌려준다."""
        head = QLabel(title, self)
        head.setObjectName("section")
        head.setFixedHeight(24)
        head.setStyleSheet("font-weight: 700;")
        column.addWidget(head)
        column.addSpacing(6)
        card = QFrame(self)
        card.setObjectName("card")
        column.addWidget(card)
        column.addSpacing(18)
        return card

    def _stack(self, card):
        """카드 안에 줄을 쌓는 세로줄."""
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        return layout

    def _line(self, layout, label, *fields, stretch=None):
        """[이름] [칸] … 한 줄. stretch 는 남는 너비를 채울 칸."""
        row = QHBoxLayout()
        row.setSpacing(8)
        name = QLabel(label, self)
        name.setFixedSize(LABEL_WIDTH, FIELD_HEIGHT)
        row.addWidget(name)
        for field in fields:
            if isinstance(field, QSpinBox):
                field.setFixedWidth(SPIN_WIDTH)
            if isinstance(field, (QSpinBox, QComboBox, QLineEdit,
                                  QPushButton)):
                field.setFixedHeight(FIELD_HEIGHT)
            row.addWidget(field, 1 if field is stretch else 0)
        if stretch is None:
            row.addStretch(1)
        layout.addLayout(row)
        return row

    def _note(self, text, parent, token="sub"):
        note = QLabel(text, parent)
        note.setWordWrap(True)
        note.setStyleSheet(theme.css("color: @%s; font-size: 12px;" % token))
        return note

    def _indent(self, layout, widget):
        """칸이 시작하는 자리에 맞춰 넣는다."""
        row = QHBoxLayout()
        row.addSpacing(LABEL_WIDTH + 8)
        row.addWidget(widget, 1)
        layout.addLayout(row)

    def _tab_look(self):
        page, column = self._page()

        theme_box = self._section(column, "테마")
        layout = self._stack(theme_box)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.theme_cards = {}
        for name, label in theme.LABELS.items():
            card = ThemeCard(name, label, theme_box)
            card.clicked.connect(lambda _=False, n=name: self._pick_theme(n))
            row.addWidget(card)
            self.theme_cards[name] = card
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self._note(
            "확인을 누르면 열려 있는 창에도 바로 적용됩니다.", theme_box))

        hint_box = self._section(column, "캡처할 때 단축키 안내")
        layout = self._stack(hint_box)
        self.hint_combo = QComboBox(hint_box)
        self.hint_combo.addItem("잠시 뒤 흐려지게 (권장)", "fade")
        self.hint_combo.addItem("항상 진하게 표시", "always")
        self.hint_combo.addItem("처음 몇 번만 표시", "count")
        self.hint_combo.addItem("표시하지 않음", "off")
        self._line(layout, "표시 방식", self.hint_combo,
                   stretch=self.hint_combo)
        self.hint_count_spin = QSpinBox(hint_box)
        self.hint_count_spin.setRange(1, 200)
        self.hint_count_spin.setSuffix(" 번")
        self._line(layout, "표시 횟수", self.hint_count_spin)
        layout.addWidget(self._note(
            "캡처할 때 화면 구석에 단축키 목록을 보여줍니다. "
            "캡처 중 F1 을 누르면 켜고 끌 수 있습니다.", hint_box))
        column.addStretch(1)
        return page

    def _pick_theme(self, name):
        name = theme.known(name)
        for key, card in self.theme_cards.items():
            card.setChecked(key == name)

    def _tab_general(self):
        page, column = self._page()

        save_box = self._section(column, "저장")
        layout = self._stack(save_box)
        self.dir_edit = QLineEdit(save_box)
        self.dir_edit.setPlaceholderText(str(default_save_dir()))
        browse = QPushButton("찾아보기", save_box)
        browse.clicked.connect(self._browse_dir)
        open_btn = QPushButton("폴더 열기", save_box)
        open_btn.clicked.connect(lambda: open_folder(CONFIG.save_dir()))
        self._line(layout, "저장 폴더", self.dir_edit, browse, open_btn,
                   stretch=self.dir_edit)

        self.pattern_combo = QComboBox(save_box)
        self.pattern_combo.setEditable(True)
        for pattern, _example in NAME_PRESETS:
            self.pattern_combo.addItem(pattern)
        self.pattern_combo.currentTextChanged.connect(self._update_preview)
        self._line(layout, "파일 이름", self.pattern_combo,
                   stretch=self.pattern_combo)

        self.preview_label = QLabel("", save_box)
        self.preview_label.setStyleSheet(theme.css("color: @sub;"))
        self._indent(layout, self.preview_label)

        self._indent(layout, self._note(
            "%Y 년 · %m 월 · %d 일 · %H 시 · %M 분 · %S 초 · "
            "%W 캡처한 창 이름", save_box, "hint"))

        self.split_combo = QComboBox(save_box)
        self.split_combo.addItem("안 함 — 한 폴더에 모두 저장", "")
        self.split_combo.addItem("월별 폴더 (2026-08)", "%Y-%m")
        self.split_combo.addItem("일별 폴더 (2026-08-25)", "%Y-%m-%d")
        self._line(layout, "폴더 분류", self.split_combo,
                   stretch=self.split_combo)

        self.format_combo = QComboBox(save_box)
        self.format_combo.addItem("PNG — 화질 그대로, 글자가 선명함", "png")
        self.format_combo.addItem("JPG — 용량이 작음", "jpg")
        self.format_combo.currentIndexChanged.connect(self._update_preview)
        self.quality_spin = QSpinBox(save_box)
        self.quality_spin.setRange(40, 100)
        self.quality_spin.setSuffix(" 품질")
        self._line(layout, "이미지 형식", self.format_combo,
                   self.quality_spin, stretch=self.format_combo)

        after_box = self._section(column, "캡처한 뒤 할 일")
        after_layout = self._stack(after_box)
        self.copy_check = QCheckBox("클립보드에 복사", after_box)
        self.save_check = QCheckBox("저장 폴더에 자동 저장", after_box)
        self.edit_check = QCheckBox("편집창 열기", after_box)
        self.bar_check = QCheckBox(
            "영역을 정하면 버튼 막대 보여주기 (편집·핀·글자 추출·저장 …)",
            after_box)
        for widget in (self.copy_check, self.save_check, self.edit_check,
                       self.bar_check):
            after_layout.addWidget(widget)
        after_layout.addWidget(self._note(
            "버튼 막대에서 고르지 않고 Enter 를 누르면 위에서 켠 것만 합니다.",
            after_box))
        self.quick_check = QCheckBox(
            "편집창을 열지 않을 때 구석에 작은 미리보기 띄우기", after_box)
        self.quick_check.setToolTip("끌어서 카톡·메일에 바로 놓을 수 있습니다")
        self.quick_spin = QSpinBox(after_box)
        self.quick_spin.setRange(2, 60)
        self.quick_spin.setSuffix(" 초")
        self.quick_check.toggled.connect(self.quick_spin.setEnabled)
        after_layout.addWidget(self.quick_check)
        self._line(after_layout, "미리보기 시간", self.quick_spin)

        self.delay_spin = QSpinBox(after_box)
        self.delay_spin.setRange(1, 60)
        self.delay_spin.setSuffix(" 초")
        self._line(after_layout, "지연 캡처 대기", self.delay_spin)
        column.addStretch(1)
        return page

    def _tab_recent(self):
        page, column = self._page()

        list_box = self._section(column, "최근 캡처 목록")
        layout = self._stack(list_box)
        self.recent_spin = QSpinBox(list_box)
        self.recent_spin.setRange(20, 1000)
        self.recent_spin.setSuffix(" 개")
        self._line(layout, "목록에 남길 개수", self.recent_spin)
        self.keep_unsaved_check = QCheckBox(
            "저장하지 않고 복사만 한 캡처도 목록에 남기기", list_box)
        self.keep_unsaved_check.setToolTip(
            "다른 것을 복사해서 클립보드가 덮여도 되찾을 수 있습니다")
        layout.addWidget(self.keep_unsaved_check)
        self.unsaved_spin = QSpinBox(list_box)
        self.unsaved_spin.setRange(5, 100)
        self.unsaved_spin.setSuffix(" 장")
        self._line(layout, "임시 보관 개수", self.unsaved_spin)

        clean_box = self._section(column, "오래된 캡처 자동 정리")
        clean_layout = self._stack(clean_box)
        self.cleanup_check = QCheckBox("자동 정리 사용", clean_box)
        clean_layout.addWidget(self.cleanup_check)

        self.cleanup_mode = QComboBox(clean_box)
        self.cleanup_mode.addItem("일정 기간이 지나면", "days")
        self.cleanup_mode.addItem("폴더 용량이 넘으면", "size")
        self.cleanup_days = QSpinBox(clean_box)
        self.cleanup_days.setRange(1, 3650)
        self.cleanup_days.setSuffix(" 일")
        self.cleanup_size = QSpinBox(clean_box)
        self.cleanup_size.setRange(1, 500)
        self.cleanup_size.setSuffix(" GB")
        self._line(clean_layout, "정리 기준", self.cleanup_mode,
                   self.cleanup_days, self.cleanup_size,
                   stretch=self.cleanup_mode)

        clean_layout.addWidget(self._note(
            "· 파일을 지우지 않고 <b>휴지통으로</b> 보냅니다. 되살릴 수 있습니다.<br>"
            "· 캡처도구가 만든 날짜 폴더와 목록에 있는 파일만 건드립니다. "
            "저장 폴더에 직접 넣어 두신 자료는 손대지 않습니다.<br>"
            "· 처음 한 번은 몇 개가 대상인지 알려 드리고 확인을 받습니다.", clean_box))
        self.cleanup_preview = QPushButton("지금 대상 확인해 보기", clean_box)
        self.cleanup_preview.clicked.connect(self._preview_cleanup)
        clean_layout.addWidget(self.cleanup_preview, 0, Qt.AlignLeft)

        self.cleanup_mode.currentIndexChanged.connect(self._sync_cleanup)
        self.cleanup_check.toggled.connect(self._sync_cleanup)
        self.keep_unsaved_check.toggled.connect(
            lambda on: self.unsaved_spin.setEnabled(on))
        column.addStretch(1)
        return page

    def _sync_cleanup(self):
        on = self.cleanup_check.isChecked()
        by_days = self.cleanup_mode.currentData() == "days"
        for widget in (self.cleanup_mode, self.cleanup_preview):
            widget.setEnabled(on)
        self.cleanup_days.setEnabled(on and by_days)
        self.cleanup_size.setEnabled(on and not by_days)

    def _preview_cleanup(self):
        import cleanup
        saved = (CONFIG["cleanup_enabled"], CONFIG["cleanup_mode"],
                 CONFIG["cleanup_days"], CONFIG["cleanup_size_gb"])
        CONFIG["cleanup_enabled"] = True
        CONFIG["cleanup_mode"] = self.cleanup_mode.currentData()
        CONFIG["cleanup_days"] = self.cleanup_days.value()
        CONFIG["cleanup_size_gb"] = self.cleanup_size.value()
        try:
            targets, _ = cleanup.find_targets()
        except Exception:
            targets = []
        (CONFIG["cleanup_enabled"], CONFIG["cleanup_mode"],
         CONFIG["cleanup_days"], CONFIG["cleanup_size_gb"]) = saved
        if not targets:
            MessageBox.information(self, "자동 정리",
                                    "지금 조건에 해당하는 파일이 없습니다.")
            return
        sample = "\n".join(os.path.basename(str(p)) for p in targets[:8])
        more = "\n… 외 %d개" % (len(targets) - 8) if len(targets) > 8 else ""
        MessageBox.information(
            self, "자동 정리",
            "지금 조건이면 %d개가 휴지통으로 갑니다.\n\n%s%s"
            % (len(targets), sample, more))

    def _tab_hotkeys(self):
        page, column = self._page()
        card = self._section(column, "전역 단축키")
        layout = self._stack(card)
        layout.addWidget(self._note(
            "칸을 클릭한 뒤 원하는 키 조합을 누르세요. "
            "Delete 키를 누르면 해제됩니다.", card))
        self.hotkey_edits = {}
        for action, label in HOTKEY_LABELS.items():
            edit = HotkeyEdit("", card)
            edit.setFixedWidth(230)
            self.hotkey_edits[action] = edit
            row = self._line(layout, label, edit)
            row.itemAt(0).widget().setFixedWidth(300)
        self.hotkey_warning = QLabel("", card)
        self.hotkey_warning.setWordWrap(True)
        self.hotkey_warning.setStyleSheet(theme.css("color: @warn;"))
        layout.addWidget(self.hotkey_warning)
        column.addStretch(1)
        return page

    def _tab_etc(self):
        page, column = self._page()

        helper_box = self._section(column, "영역 잡기 도우미")
        helper_layout = self._stack(helper_box)
        self.snap_check = QCheckBox(
            "드래그할 때 화면의 경계선에 붙기 (Alt 를 누르면 잠깐 해제)",
            helper_box)
        self.auto_region_check = QCheckBox(
            "마우스를 올린 칸을 자동으로 잡아 주기 (Ctrl 로 칸 → 창 → 모니터)",
            helper_box)
        helper_layout.addWidget(self.snap_check)
        helper_layout.addWidget(self.auto_region_check)
        helper_layout.addWidget(self._note(
            "표나 서류처럼 테두리가 뚜렷한 화면에서 잘 동작합니다. "
            "사진처럼 경계가 흐릿하면 아무 일도 일어나지 않습니다.", helper_box))

        preset_box = self._section(column, "크기지정 캡처에 쓸 크기")
        preset_layout = self._stack(preset_box)
        self.preset_list = QListWidget(preset_box)
        self.preset_list.setMaximumHeight(120)
        preset_layout.addWidget(self.preset_list)
        self.preset_w = QSpinBox(preset_box)
        self.preset_w.setRange(10, 40000)
        self.preset_w.setValue(1280)
        self.preset_h = QSpinBox(preset_box)
        self.preset_h.setRange(10, 40000)
        self.preset_h.setValue(720)
        add_btn = QPushButton("추가", preset_box)
        add_btn.clicked.connect(self._add_preset)
        del_btn = QPushButton("선택 삭제", preset_box)
        del_btn.clicked.connect(self._remove_preset)
        self._line(preset_layout, "가로 × 세로", self.preset_w, self.preset_h,
                   add_btn, del_btn)

        update_box = self._section(column, "업데이트")
        update_layout = self._stack(update_box)
        self.update_check = QCheckBox(
            "새 버전이 나왔는지 자동으로 확인하기", update_box)
        update_layout.addWidget(self.update_check)
        self.update_auto = QCheckBox(
            "새 버전을 미리 내려받아 두기 (누르면 바로 적용됩니다)", update_box)
        update_layout.addWidget(self.update_auto)

        self.update_hours = QSpinBox(update_box)
        self.update_hours.setRange(1, 24 * 14)
        self.update_hours.setSuffix(" 시간마다")
        self.update_now_btn = QPushButton("지금 확인", update_box)
        self.update_now_btn.clicked.connect(self._check_update_now)
        self._line(update_layout, "확인 주기", self.update_hours,
                   self.update_now_btn)

        self.update_check.toggled.connect(self.update_auto.setEnabled)
        self.update_check.toggled.connect(self.update_hours.setEnabled)

        self.update_note = QLabel("", update_box)
        self.update_note.setWordWrap(True)
        self.update_note.setStyleSheet(theme.css("color: @hint; font-size: 12px;"))
        update_layout.addWidget(self.update_note)

        start_box = self._section(column, "실행과 알림")
        layout = self._stack(start_box)
        self.autostart_check = QCheckBox("Windows 시작할 때 자동 실행",
                                         start_box)
        layout.addWidget(self.autostart_check)
        self.autostart_note = QLabel("", start_box)
        self.autostart_note.setStyleSheet(theme.css("color: @hint; font-size: 12px;"))
        self.autostart_note.setWordWrap(True)
        layout.addWidget(self.autostart_note)
        self.autostart_check.toggled.connect(
            lambda _=False: self._show_autostart_note())
        self.start_menu_check = QCheckBox(
            "시작 메뉴에 등록 (윈도우 검색에서 '캡처'로 찾기)", start_box)
        layout.addWidget(self.start_menu_check)
        self.tray_msg_check = QCheckBox("저장·복사했을 때 알림 보여주기",
                                        start_box)
        layout.addWidget(self.tray_msg_check)

        ocr_box = self._section(column, "글자 추출")
        layout = self._stack(ocr_box)
        self.ocr_combo = QComboBox(ocr_box)
        self.ocr_combo.addItem("시스템 기본", "")
        self._line(layout, "읽을 언어", self.ocr_combo, stretch=self.ocr_combo)

        self.ocr_note = QLabel("", ocr_box)
        self.ocr_note.setWordWrap(True)
        self.ocr_note.setStyleSheet(theme.css("color: @sub;"))
        layout.addWidget(self.ocr_note)

        column.addWidget(self._note("설정 파일 위치: %s" % CONFIG.path, page,
                                    "hint"))
        column.addStretch(1)
        return page

    def _add_preset(self):
        width, height = self.preset_w.value(), self.preset_h.value()
        label = "%d × %d" % (width, height)
        for index in range(self.preset_list.count()):
            if self.preset_list.item(index).text() == label:
                return
        item = QListWidgetItem(label)
        item.setData(Qt.UserRole, [width, height])
        self.preset_list.addItem(item)

    def _remove_preset(self):
        for item in self.preset_list.selectedItems():
            self.preset_list.takeItem(self.preset_list.row(item))

    # ------------------------------------------------------------- 값
    def _load(self):
        self._pick_theme(CONFIG["theme"])
        self.dir_edit.setText(CONFIG["save_dir"] or "")
        self.pattern_combo.setCurrentText(CONFIG["file_pattern"])
        index = self.format_combo.findData(
            "jpg" if str(CONFIG["image_format"]).lower() in ("jpg", "jpeg")
            else "png")
        self.format_combo.setCurrentIndex(max(0, index))
        self.quality_spin.setValue(int(CONFIG["jpeg_quality"]))
        self.copy_check.setChecked(bool(CONFIG["after_copy"]))
        self.save_check.setChecked(bool(CONFIG["after_save"]))
        self.edit_check.setChecked(bool(CONFIG["after_edit"]))
        self.bar_check.setChecked(bool(CONFIG["show_action_bar"]))
        self.quick_check.setChecked(bool(CONFIG["quick_preview"]))
        self.quick_spin.setValue(int(CONFIG["quick_preview_seconds"] or 6))
        self.quick_spin.setEnabled(bool(CONFIG["quick_preview"]))
        self.delay_spin.setValue(int(CONFIG["delay_seconds"]))
        index = self.split_combo.findData(CONFIG["folder_split"] or "")
        self.split_combo.setCurrentIndex(max(0, index))
        index = self.hint_combo.findData(CONFIG["hint_mode"] or "fade")
        self.hint_combo.setCurrentIndex(max(0, index))
        self.hint_count_spin.setValue(int(CONFIG["hint_count_limit"]))
        self.recent_spin.setValue(int(CONFIG["recent_limit"]))
        self.keep_unsaved_check.setChecked(bool(CONFIG["keep_unsaved"]))
        self.unsaved_spin.setValue(int(CONFIG["unsaved_limit"]))
        self.unsaved_spin.setEnabled(bool(CONFIG["keep_unsaved"]))
        self.cleanup_check.setChecked(bool(CONFIG["cleanup_enabled"]))
        index = self.cleanup_mode.findData(CONFIG["cleanup_mode"] or "days")
        self.cleanup_mode.setCurrentIndex(max(0, index))
        self.cleanup_days.setValue(int(CONFIG["cleanup_days"]))
        self.cleanup_size.setValue(int(CONFIG["cleanup_size_gb"]))
        self._sync_cleanup()
        for action, edit in self.hotkey_edits.items():
            edit.setText(CONFIG.hotkey(action))
        self.autostart_check.setChecked(
            winutil.get_autostart("캡처도구") if winutil.IS_WIN
            else bool(CONFIG["autostart"]))
        self.start_menu_check.setChecked(bool(CONFIG["start_menu"]))
        self._show_autostart_note()
        self.update_check.setChecked(bool(CONFIG.get("update_check_enabled", True)))
        self.update_auto.setChecked(bool(CONFIG.get("update_auto_download", True)))
        self.update_hours.setValue(
            max(1, int(CONFIG.get("update_check_hours", 24) or 24)))
        self.update_auto.setEnabled(self.update_check.isChecked())
        self.update_hours.setEnabled(self.update_check.isChecked())
        self._show_update_note()
        self.tray_msg_check.setChecked(bool(CONFIG["show_tray_message"]))
        self.snap_check.setChecked(bool(CONFIG["snap_edges"]))
        self.auto_region_check.setChecked(bool(CONFIG["auto_region"]))
        self.preset_list.clear()
        for entry in (CONFIG["size_presets"] or []):
            try:
                width, height = int(entry[0]), int(entry[1])
            except Exception:
                continue
            item = QListWidgetItem("%d × %d" % (width, height))
            item.setData(Qt.UserRole, [width, height])
            self.preset_list.addItem(item)
        self._load_ocr_languages()
        self._update_preview()

    def _show_autostart_note(self):
        """자동 실행이 어떤 방식으로 등록돼 있는지 알려 준다."""
        if not winutil.IS_WIN:
            self.autostart_note.setText("(Windows 에서만 동작합니다)")
            return
        if not self.autostart_check.isChecked():
            self.autostart_note.setText(
                "켜 두면 컴퓨터를 켤 때 창 없이 조용히 시작됩니다.")
            return
        problem = winutil.autostart_problem("캡처도구")
        if problem == "console":
            self.autostart_note.setText(
                "지금은 옛 방식으로 등록돼 있어 컴퓨터를 켤 때 검은 창이 "
                "뜹니다. [적용]을 누르면 창이 뜨지 않는 방식으로 고쳐집니다.")
        elif problem == "moved":
            self.autostart_note.setText(
                "등록된 위치에 프로그램이 없습니다 (폴더를 옮기신 것 같습니다). "
                "[적용]을 누르면 지금 위치로 다시 맞춥니다.")
        else:
            self.autostart_note.setText(
                "창 없이 조용히 시작하도록 올바르게 등록돼 있습니다.")

    def _show_update_note(self):
        """마지막으로 확인한 때와 건너뛰기로 한 버전."""
        parts = []
        last = str(CONFIG.get("update_last_check") or "")
        if last:
            parts.append("마지막 확인: %s" % last.replace("T", " "))
        else:
            parts.append("아직 확인한 적이 없습니다.")
        skipped = str(CONFIG.get("update_skip_version") or "")
        if skipped:
            parts.append("v%s 는 건너뛰기로 해 두셨습니다." % skipped)
        # 토큰 안내는 여기서 늘 띄우지 않는다. 저장소가 공개라 필요 없고,
        # 비공개로 바뀌어 막히면 확인할 때 오류 메시지가 따로 알려 준다.
        self.update_note.setText("\n".join(parts))

    def _check_update_now(self):
        """[지금 확인] — 설정 창을 닫고 본체가 확인하게 한다."""
        self.reject()
        self.check_update_requested.emit()

    def _load_ocr_languages(self):
        """인식 가능한 언어를 별도 스레드에서 알아본다.

        본 스레드에서 바로 물어보면 프로그램이 멈출 수 있어서
        (v1.3 까지 글자 추출이 멈추던 것과 같은 이유) 반드시 떼어 놓는다.
        """
        self.ocr_note.setText("인식 가능한 언어를 확인하는 중입니다…")
        try:
            import ocr
        except Exception:
            self.ocr_note.setText("글자 인식 기능을 쓸 수 없습니다.")
            return
        task = ocr.CheckTask()
        task.finished.connect(self._ocr_languages_ready)
        self._ocr_check = task           # 끝날 때까지 살려 둔다
        task.start()

    def _ocr_languages_ready(self, report):
        languages = list(report.get("languages") or [])
        for tag in languages:
            self.ocr_combo.addItem(tag, tag)
        current = CONFIG["ocr_language"] or ""
        index = self.ocr_combo.findData(current)
        self.ocr_combo.setCurrentIndex(max(0, index))
        if report.get("korean"):
            self.ocr_note.setText("한국어 인식 준비됨 — 가능한 언어: %s"
                                  % ", ".join(languages))
        elif languages:
            self.ocr_note.setText(
                "한국어만 빠져 있습니다 (가능한 언어: %s).\n"
                "트레이 메뉴 → [글자 추출 진단] 에서 설치 방법을 안내합니다."
                % ", ".join(languages))
        else:
            self.ocr_note.setText(
                "인식 가능한 언어를 찾지 못했습니다.\n"
                "트레이 메뉴 → [글자 추출 진단] 을 눌러 확인해 주세요.")

    def _update_preview(self):
        import saver
        pattern = self.pattern_combo.currentText() or "캡처_%Y%m%d_%H%M%S"
        try:
            name = saver.safe_name(saver.format_name(pattern, None,
                                                    PREVIEW_WINDOW))
        except Exception:
            name = "(이름 규칙이 올바르지 않습니다)"
        ext = self.format_combo.currentData() or "png"
        extra = ""
        if "%W" in pattern:
            extra = "   (창 이름을 모를 때는 그 자리가 빠집니다)"
        self.preview_label.setText("예시:  %s.%s%s" % (name, ext, extra))
        self.quality_spin.setEnabled(ext == "jpg")

    def _browse_dir(self):
        start = self.dir_edit.text() or str(default_save_dir())
        folder = QFileDialog.getExistingDirectory(self, "저장 폴더 선택", start)
        if folder:
            self.dir_edit.setText(folder)

    def _restore_defaults(self):
        answer = MessageBox.question(
            self, "기본값으로", "모든 설정을 처음 상태로 되돌릴까요?",
            MessageBox.Yes | MessageBox.No, MessageBox.No)
        if answer != MessageBox.Yes:
            return
        CONFIG.data = copy.deepcopy(DEFAULTS)
        self._load()

    # ------------------------------------------------------------ 저장
    def _accept(self):
        values = {edit.text().strip() for edit in self.hotkey_edits.values()
                  if edit.text().strip()}
        entered = [edit.text().strip() for edit in self.hotkey_edits.values()
                   if edit.text().strip()]
        if len(values) != len(entered):
            MessageBox.warning(self, "단축키 중복",
                                "같은 단축키를 두 곳에 지정할 수 없습니다.")
            return

        folder = self.dir_edit.text().strip()
        if folder:
            try:
                Path(folder).mkdir(parents=True, exist_ok=True)
            except Exception:
                MessageBox.warning(
                    self, "폴더 오류",
                    "지정한 폴더를 사용할 수 없습니다.\n다른 폴더를 골라 주세요.")
                return

        CONFIG["theme"] = next(name for name, card in self.theme_cards.items()
                               if card.isChecked())
        CONFIG["save_dir"] = folder
        CONFIG["file_pattern"] = self.pattern_combo.currentText().strip() or \
            DEFAULTS["file_pattern"]
        CONFIG["image_format"] = self.format_combo.currentData() or "png"
        CONFIG["jpeg_quality"] = self.quality_spin.value()
        CONFIG["after_copy"] = self.copy_check.isChecked()
        CONFIG["after_save"] = self.save_check.isChecked()
        CONFIG["after_edit"] = self.edit_check.isChecked()
        CONFIG["show_action_bar"] = self.bar_check.isChecked()
        CONFIG["quick_preview"] = self.quick_check.isChecked()
        CONFIG["quick_preview_seconds"] = self.quick_spin.value()
        CONFIG["delay_seconds"] = self.delay_spin.value()
        CONFIG["folder_split"] = self.split_combo.currentData() or ""
        CONFIG["hint_mode"] = self.hint_combo.currentData() or "fade"
        CONFIG["hint_count_limit"] = self.hint_count_spin.value()
        CONFIG["recent_limit"] = self.recent_spin.value()
        CONFIG["keep_unsaved"] = self.keep_unsaved_check.isChecked()
        CONFIG["unsaved_limit"] = self.unsaved_spin.value()
        was_on = bool(CONFIG["cleanup_enabled"])
        CONFIG["cleanup_enabled"] = self.cleanup_check.isChecked()
        CONFIG["cleanup_mode"] = self.cleanup_mode.currentData() or "days"
        CONFIG["cleanup_days"] = self.cleanup_days.value()
        CONFIG["cleanup_size_gb"] = self.cleanup_size.value()
        if not was_on and CONFIG["cleanup_enabled"]:
            CONFIG["cleanup_confirmed"] = False   # 처음 한 번은 다시 확인
        CONFIG["update_check_enabled"] = self.update_check.isChecked()
        CONFIG["update_auto_download"] = self.update_auto.isChecked()
        CONFIG["update_check_hours"] = self.update_hours.value()
        CONFIG["show_tray_message"] = self.tray_msg_check.isChecked()
        CONFIG["snap_edges"] = self.snap_check.isChecked()
        CONFIG["auto_region"] = self.auto_region_check.isChecked()
        CONFIG["size_presets"] = [
            self.preset_list.item(i).data(Qt.UserRole)
            for i in range(self.preset_list.count())]
        CONFIG["ocr_language"] = self.ocr_combo.currentData() or ""
        CONFIG["hotkeys"] = {action: edit.text().strip()
                             for action, edit in self.hotkey_edits.items()}
        CONFIG["autostart"] = self.autostart_check.isChecked()
        wanted = self.start_menu_check.isChecked()
        if wanted != bool(CONFIG["start_menu"]):
            CONFIG["start_menu"] = wanted
            CONFIG["start_menu_target"] = ""
            if winutil.IS_WIN:
                import updater
                launcher = str(updater.program_dir() / "캡처도구.exe")
                if winutil.set_start_menu(wanted, launcher) and wanted:
                    CONFIG["start_menu_target"] = launcher
        if winutil.IS_WIN:
            winutil.set_autostart(self.autostart_check.isChecked(), "캡처도구",
                                  winutil.startup_command())
        CONFIG.save()
        self.applied.emit()
        self.accept()


def open_folder(path):
    path = str(path)
    try:
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass
