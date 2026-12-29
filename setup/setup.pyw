# -*- coding: utf-8 -*-
"""캡처도구 설치 프로그램의 화면.

켜면 컴퓨터를 훑어 이미 깔린 것을 찾고, 있으면 '업데이트만' 과 '깨끗이
재설치' 중에 고르게 한다. 어느 쪽이든 GitHub 의 최신 버전을 받아서 깐다.
앱과 같은 부품(sheet, ui, theme)으로 그린다.
"""
import faulthandler
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE.parent                 # runtime · app · 캡처도구.exe 가 있는 곳
sys.path[:0] = [str(HERE), str(PAYLOAD / "app")]

from PySide6.QtCore import (QEventLoop, QLockFile, QPointF, QRectF, QSize,  # noqa
                            Qt, QThread, QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen  # noqa
from PySide6.QtWidgets import (QAbstractButton, QApplication,  # noqa
                               QFileDialog, QHBoxLayout, QLabel, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

import appicon  # noqa: E402
import engine  # noqa: E402
import sheet  # noqa: E402
import theme  # noqa: E402
import ui  # noqa: E402
import updater  # noqa: E402
import winutil  # noqa: E402

WIDE = 520
LOG = os.path.join(tempfile.gettempdir(), "캡처도구_설치기록.txt")
UPDATE, FRESH = "update", "fresh"


# ============================================================ 부품
class Choice(QAbstractButton):
    """고르는 줄. mark 는 'card'(큰 단추) · 'radio' · 'check'."""

    def __init__(self, title, note="", mark="card", badge="", parent=None):
        super().__init__(parent)
        self.title, self.note, self.mark, self.badge = title, note, mark, badge
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(76 if mark == "card" else 54 if note else 32)
        self.setAccessibleName(" ".join((title, badge, note)))

    def sizeHint(self):
        return QSize(120, self.height())

    def enterEvent(self, event):
        self.update()

    def leaveEvent(self, event):
        self.update()

    def _font(self, size, weight):
        font = QFont(self.font())
        font.setPixelSize(size)
        font.setWeight(weight)
        return font

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        on, card = self.isChecked(), self.mark == "card"
        white = QColor(255, 255, 255)
        strong = theme.color("dock_on")
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setOpacity(1.0 if self.isEnabled() else .45)
        if card or self.note:
            white.setAlpha(34 if on and card else
                           22 if self.underMouse() else 12)
            painter.setBrush(white)
            painter.setPen(QPen(strong, 1.6) if (on and card) or
                           self.hasFocus() else Qt.NoPen)
            painter.drawRoundedRect(box, 13, 13)
        left = 16.0
        if not card:
            side = 18
            spot = QRectF(12 if self.note else 2,
                          (self.height() - side) / 2, side, side)
            painter.setPen(Qt.NoPen if on else QPen(theme.color("dock_sub"),
                                                    1.6))
            painter.setBrush(strong if on else Qt.NoBrush)
            round_ = side / 2 if self.mark == "radio" else 5
            painter.drawRoundedRect(spot, round_, round_)
            if on and self.mark == "radio":
                painter.setBrush(theme.color("on_dock_on"))
                painter.drawEllipse(spot.center(), 3.6, 3.6)
            elif on:
                painter.setPen(QPen(theme.color("on_dock_on"), 2, Qt.SolidLine,
                                    Qt.RoundCap, Qt.RoundJoin))
                painter.drawPolyline([spot.topLeft() + p for p in (
                    self._at(4.6, 9.4), self._at(7.8, 12.6),
                    self._at(13.4, 6))])
            left = spot.right() + 11
        room = self.width() - left - 14
        painter.setPen(theme.color("on_dock"))
        painter.setFont(self._font(15 if card else 13,
                                   QFont.Bold if card else QFont.Medium))
        metrics = painter.fontMetrics()
        line = metrics.height()
        note_font = self._font(12, QFont.Normal)
        top = (self.height() - line) / 2
        if self.note:
            top = (self.height() - line - 18 - (3 if card else 1)) / 2
        painter.drawText(QRectF(left, top, room, line),
                         Qt.AlignLeft | Qt.AlignVCenter, self.title)
        if self.badge:
            x = left + metrics.horizontalAdvance(self.title) + 9
            painter.setFont(self._font(11, QFont.Medium))
            wide = painter.fontMetrics().horizontalAdvance(self.badge) + 14
            pill = QRectF(x, top + (line - 18) / 2, wide, 18)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 36))
            painter.drawRoundedRect(pill, 9, 9)
            painter.setPen(theme.color("on_dock"))
            painter.drawText(pill, Qt.AlignCenter, self.badge)
        if self.note:
            painter.setFont(note_font)
            painter.setPen(theme.color("dock_sub"))
            text = painter.fontMetrics().elidedText(
                self.note, Qt.ElideRight if card else Qt.ElideMiddle,
                int(room))
            painter.drawText(QRectF(left, top + line + (3 if card else 1),
                                    room, 18),
                             Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.end()

    @staticmethod
    def _at(x, y):
        return QPointF(x, y)


def used_text(stamp):
    if not stamp:
        return "쓴 기록 없음"
    days = int((time.time() - stamp) // 86400)
    if days <= 0:
        return "최근 하루 안에 씀"
    if days < 60:
        return "%d일 전에 씀" % days
    return "%s 에 마지막으로 씀" % time.strftime("%Y-%m-%d",
                                            time.localtime(stamp))


# ============================================================ 일꾼
class Scanner(QThread):
    seen = Signal(str, str, int, int)
    done = Signal(object, str)

    def __init__(self, roots=None, thorough=False):
        super().__init__()
        self.roots, self.enough = roots, False
        self.thorough = thorough

    def run(self):
        found, wrong = [], ""
        try:
            found = engine.scan(
                self.roots, lambda root, folder, count, got: self.seen.emit(
                    root, folder, count, len(got)),
                lambda: self.enough, ignore=[PAYLOAD],
                thorough=self.thorough)
        except Exception:
            wrong = traceback.format_exc()
        self.done.emit(found, wrong)


class Job(QThread):
    """받기부터 등록까지. plan 은 화면에서 고른 것."""
    step = Signal(str, object)         # 하는 일, 0~1 (모르면 None)
    done = Signal(str, object)         # "" 이면 성공 / 오류 글, 결과
    offline = Signal(str)

    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.answer = None             # 인터넷이 안 될 때 고른 것

    def run(self):
        try:
            self.done.emit("", self._work())
        except (engine.SetupError, updater.UpdateError) as exc:
            log(str(exc))
            self.done.emit(str(exc), None)
        except Exception as exc:
            log(traceback.format_exc())
            self.done.emit("예상하지 못한 문제가 생겼습니다.\n(%s: %s)"
                           % (type(exc).__name__, exc), None)

    def _latest(self):
        while True:
            try:
                self.step.emit("최신 버전을 받고 있어요", None)
                return engine.fetch_latest(
                    PAYLOAD, lambda got, whole: self.step.emit(
                        "최신 버전을 받고 있어요",
                        got / whole if whole else None))
            except updater.UpdateError as exc:
                log("받기 실패: %s" % exc)
                self.answer = None
                self.offline.emit(str(exc))
                while self.answer is None:
                    self.msleep(80)
                if self.answer == "bundled":
                    return PAYLOAD, updater._version_in(
                        PAYLOAD / "app" / "config.py")
                if self.answer != "again":
                    raise engine.SetupError("설치를 그만두었습니다. "
                                            "바뀐 것은 없습니다.") from exc

    def _work(self):
        plan = self.plan
        source, version = self._latest()
        log("깔 버전 v%s" % version)
        python = PAYLOAD / "runtime" / "python.exe"
        main = PAYLOAD / "app" / "main.pyw"
        remover = PAYLOAD / engine.REMOVER
        out = {"version": version, "notes": []}

        if plan["mode"] == UPDATE:
            item = plan["item"]
            self.step.emit("실행 중인 캡처도구를 끄고 있어요", None)
            gone = plan["remove"]
            engine.stop_running([item] + gone, python, main)
            self.step.emit("새 버전으로 바꾸고 있어요", None)
            engine.update(item, source, remover)
            try:                       # 치울 것이 자동 실행이면 넘겨받는다
                engine.hook_up(item.folder, version, True if any(
                    i.autostart for i in gone) else None)
            except Exception:
                log(traceback.format_exc())
            self._clear([(i, i.folder) for i in gone], item.folder, out)
            return out

        target = Path(plan["target"])
        engine.check_target(target, plan["found"])
        self.step.emit("새 캡처도구를 준비하고 있어요", 0)
        stage = engine.build(
            target, source, PAYLOAD / "runtime", remover,
            lambda part: self.step.emit("새 캡처도구를 준비하고 있어요", part))

        gone = [i for i in plan["remove"]]
        self.step.emit("실행 중인 캡처도구를 끄고 있어요", None)
        try:
            engine.stop_running(plan["found"], python, main)
        except Exception:
            engine.shutil.rmtree(stage, ignore_errors=True)
            raise
        source_of = plan["keep_from"].folder if plan["keep_from"] else \
            target if engine.leftover(target) and not plan["found"] else None
        if source_of is not None:
            self.step.emit("설정과 최근 기록을 옮기고 있어요", None)
            engine.carry_over(source_of, stage, target)
        spare = engine.leftover(target)
        aside = engine.swap_in(stage, target)
        if spare and aside is not None:
            engine.clear_out(aside)
        self.step.emit("윈도우에 등록하고 있어요", None)
        try:
            engine.hook_up(target, version, plan["autostart"],
                           plan["desktop"])
        except Exception:
            log(traceback.format_exc())
            out["notes"].append("윈도우 앱 목록에 올리지 못했어요. 쓰는 "
                                "데는 지장 없어요.")

        self._clear([(i, aside if engine.same(i.folder, target)
                      else i.folder) for i in gone], target, out)
        return out

    def _clear(self, gone, target, out):
        """예전 것들을 휴지통으로. [(찾은 것, 지금 있는 폴더)]

        새것이 이미 깔린 뒤라, 치우다 막혀도 쓰는 데 지장 없다.
        """
        saves = [engine._save_dir(target)]     # 앞으로도 쓸 저장 폴더는 남긴다
        for number, (item, folder) in enumerate(gone):
            if folder is None:
                continue
            self.step.emit("예전 것을 휴지통으로 보내고 있어요",
                           number / len(gone))
            try:
                clean, kept = engine.clear_out(folder, saves)
            except Exception:
                log(traceback.format_exc())
                clean, kept = False, []
            log("치움 %s: %s, 남김 %s" % (folder, clean, kept))
            if not clean:
                out["notes"].append("다 치우지 못했어요: %s" % folder)
            elif kept:
                out["notes"].append("캡처도구 것이 아닌 파일 %d개는 남겨 "
                                    "두었어요: %s" % (len(kept), folder))
        engine.fix_links([i.folder for i, _ in gone],
                         target / engine.LAUNCHER)
        out["target"] = target
        out["removed"] = len(gone)


# ============================================================ 창
class Setup(sheet.Sheet):
    """한 창 안에서 내용만 갈아 끼운다."""

    def __init__(self, roots=None):
        super().__init__("캡처도구 설치", None, WIDE)
        self.setWindowIcon(appicon.app_icon())
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.roots = roots
        self.found, self.rows = [], []
        self.worker = None
        self.looked = 0
        self.tidy = True                   # 업데이트할 때 중복도 치우기
        self.busy = False                  # 닫으면 안 되는 때
        self.page = None
        self.mode = FRESH
        self.target = engine.default_target()
        self.keep = self.auto = None
        self.desktop = True
        self.scan_page()

    # ------------------------------------------------------ 판 갈아 끼우기
    def _fresh_page(self, title):
        self.middle = self.geometry().center()    # 이 높이를 중심으로 바꾼다
        if self.page is not None:
            self.body.removeWidget(self.page)
            self.page.hide()
            self.page.deleteLater()
        for row in (self.row, self.left):
            for index in reversed(range(row.count())):
                widget = row.itemAt(index).widget()
                if widget is not None:
                    row.removeWidget(widget)
                    widget.hide()
                    widget.deleteLater()
        self.default = None
        self._gap.hide()
        self.setWindowTitle(title)
        self.page = QWidget(self)
        self.page.setFixedWidth(self.wide)
        self.lines = QVBoxLayout(self.page)
        self.lines.setContentsMargins(0, 0, 0, 0)
        self.lines.setSpacing(8)
        self.body.addWidget(self.page)

    def _say(self, text, token="dock_sub"):
        label = sheet.Words(text, token, self.page, self.wide)
        self.lines.addWidget(label)
        return label

    def _title(self, text):
        label = QLabel(text, self.page)
        label.setTextFormat(Qt.PlainText)
        label.setIndent(0)
        theme.style(label, "color: @on_dock; font-size: 13px;"
                           " font-weight: 700; padding-top: 8px;")
        self.lines.addWidget(label)
        return label

    def _settle(self):
        """바뀐 내용에 맞춰 크기를 다시 잡는다."""
        self.page.show()             # 숨은 것은 높이를 셀 때 빠진다
        self.lines.activate()
        self.page.setFixedHeight(self.lines.sizeHint().height())
        for row in (self.row, self.left):
            for index in range(row.count()):
                if row.itemAt(index).widget() is not None:
                    row.itemAt(index).widget().show()
        if self.default is not None:
            self.default.setFocus(Qt.OtherFocusReason)
        if not self.isVisible():
            return
        self.fit()
        room = self.screen().availableGeometry()
        self.move(self.x(), max(room.top() - sheet.EDGE,
                                min(self.middle.y() - self.height() // 2,
                                    room.bottom() + sheet.EDGE -
                                    self.height())))

    # ------------------------------------------------------ 1. 찾기
    def scan_page(self, thorough=False):
        self.skip = False
        self.thorough = thorough
        self._fresh_page("컴퓨터를 살펴보고 있어요")
        self._say("모든 폴더를 하나하나 열어 봅니다. 몇 분 걸릴 수 있어요."
                  if thorough else
                  "이미 깔린 캡처도구가 있는지 드라이브마다 찾아봅니다. "
                  "하나를 찾아도 멈추지 않아요.")
        self.lines.addSpacing(6)
        bar = sheet.Bar(self.page)
        bar.set_part(None)
        self.lines.addWidget(bar)
        self.where = QLabel(" ", self.page)
        self.where.setTextFormat(Qt.PlainText)
        theme.style(self.where, "color: @dock_sub; font-size: 12px;")
        self.lines.addWidget(self.where)
        self.count = self._say("아직 찾은 것이 없어요", "on_dock")
        self.button("그만 찾고 다음으로", self._enough)
        self._settle()
        # 창이 다 뜬 다음에 시작한다. 뜨는 도중에 내용이 바뀌면 안 보일 수 있다
        QTimer.singleShot(700, self._scan)

    def _scan(self):
        self.worker = Scanner(self.roots, self.thorough)
        self.worker.enough = self.skip
        self.worker.seen.connect(self._seen)
        self.worker.done.connect(self._scanned)
        self.worker.start()

    def _seen(self, root, folder, count, got):
        self.where.setText(self.where.fontMetrics().elidedText(
            folder or " ", Qt.ElideMiddle, self.wide - 4))
        self.looked = count
        name = "%s 드라이브" % root[0] if root[1:] == ":\\" else \
            "자주 쓰는 폴더"
        self.count.say("%s 확인 중  ·  찾은 캡처도구 %d개" % (name, got)
                       if root else "찾은 캡처도구 %d개" % got)

    def _looked(self):
        """어디까지 봤는지 한 줄."""
        names = "·".join(d[0] for d in engine.drives())
        if self.skip:
            return "찾기를 중간에 그만둬서, 못 찾은 것이 있을 수 있어요."
        return "%s폴더 %s개를 살펴봤어요.%s" % (
            names + " 드라이브의 " if names else "",
            format(self.looked, ","), "" if self.thorough else
            " 아주 깊은 곳은 건너뛰었어요.")

    def _enough(self):
        self.skip = True
        if self.worker is not None:
            self.worker.enough = True

    def _scanned(self, found, wrong):
        if wrong:
            log(wrong)
        for item in found:
            log("찾음 %s v%s 실행 %s 자동 %s" % (
                item.folder, item.version, item.running, item.autostart))
        self.found = found
        self.auto = any(i.autostart for i in found)
        self.chosen = [i for i in found if not i.source_copy]
        able = [i for i in found if i.can_update]
        self.pick = able[0] if able else None
        self.keep = found[0] if found else None
        self.mode = UPDATE if self.pick and len(found) == 1 else FRESH
        self.choose_page()

    # ------------------------------------------------------ 2. 고르기
    def choose_page(self):
        found = self.found
        if not found:
            self._fresh_page("캡처도구를 설치할게요")
            self._say("깔려 있는 캡처도구가 없어요. 최신 버전을 받아서 "
                      "설치합니다.")
        else:
            self._fresh_page("캡처도구를 %d개 찾았어요" % len(found))
            if len(found) > 1:
                self._say("여러 군데에 깔려 있어요. 서로 꼬이지 않게 모두 "
                          "치우고 하나로 다시 까는 것을 권해요.")
            else:
                self._say("어떻게 할까요? 어느 쪽이든 최신 버전으로 "
                          "바뀝니다.")
            pair = QHBoxLayout()
            pair.setSpacing(8)
            for mode, title, note in (
                    (UPDATE, "업데이트만", "그 자리에서 새 버전으로 바꿔요"),
                    (FRESH, "깨끗이 재설치", "예전 것을 치우고 새로 깔아요")):
                card = Choice(title, note, parent=self.page)
                card.setChecked(self.mode == mode)
                card.setEnabled(mode == FRESH or self.pick is not None)
                card.clicked.connect(lambda _=False, m=mode: self._mode(m))
                pair.addWidget(card, 1)
            self.lines.addLayout(pair)
            self._title("업데이트할 것" if self.mode == UPDATE
                        else "휴지통으로 보낼 것")
            self._list()
        if self.mode == FRESH:
            self._options()
        elif len(found) > 1:
            rest = self._tick("고르지 않은 나머지는 휴지통으로 보내기",
                              self.tidy, self.lines)
            rest.toggled.connect(lambda on: setattr(self, "tidy", on))
        if any(i.running for i in found):
            self._say("지금 켜져 있는 캡처도구는 자동으로 꺼집니다. 편집 중인 "
                      "그림이 있으면 먼저 저장해 주세요.", "on_dock")
        self._say(self._looked())
        if not self.thorough:
            self.button("더 샅샅이 찾기", lambda: QTimer.singleShot(
                0, lambda: self.scan_page(True)), left=True)
        self.button("취소", self.reject)
        self.button("업데이트" if self.mode == UPDATE else
                    "재설치" if found else "설치", self._go, main=True)
        self._settle()

    def _mode(self, mode):
        self.mode = mode
        # 누른 단추를 그 단추의 신호 안에서 지우지 않는다
        QTimer.singleShot(0, self.choose_page)

    def _list(self):
        holder = QWidget(self.page)
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.rows = []
        for item in self.found:
            badge = "실행 중" if item.running else \
                "코드 보관 폴더" if item.source_copy else ""
            row = Choice("v%s · %s" % (item.version or "?",
                                       used_text(item.used)),
                         str(item.folder),
                         "radio" if self.mode == UPDATE else "check", badge,
                         holder)
            row.setToolTip(str(item.folder))
            if self.mode == UPDATE:
                row.setChecked(item is self.pick)
                row.setEnabled(item.can_update)
            else:
                row.setChecked(item in self.chosen)
            row.clicked.connect(lambda on=False, i=item: self._toggle(i, on))
            column.addWidget(row)
            self.rows.append((item, row))
        tall = len(self.rows) * 60 - 6
        if len(self.rows) <= 4:
            holder.setFixedHeight(tall)
            self.lines.addWidget(holder)
            return
        area = QScrollArea(self.page)
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget"
                           " { background: transparent; }")
        area.setWidget(holder)
        area.setFixedHeight(4 * 60 + 20)
        self.lines.addWidget(area)

    def _toggle(self, item, on):
        if self.mode == UPDATE:
            self.pick = item
            for other, row in self.rows:
                row.setChecked(other is item)
        elif on:
            self.chosen.append(item)
        else:
            self.chosen = [i for i in self.chosen if i is not item]

    def _options(self):
        if self.found:
            self._title("옵션")
        self.ticks = QVBoxLayout()
        self.ticks.setSpacing(0)
        self.lines.addLayout(self.ticks)
        if self.found:
            keep = self._tick("내 설정과 최근 캡처 기록은 그대로 가져오기",
                              self.keep is not None)
            keep.toggled.connect(lambda on: setattr(
                self, "keep", self.found[0] if on else None))
        desktop = self._tick("바탕화면에 바로가기 만들기", self.desktop)
        desktop.toggled.connect(lambda on: setattr(self, "desktop", on))
        auto = self._tick("컴퓨터를 켤 때 함께 켜기", bool(self.auto))
        auto.toggled.connect(lambda on: setattr(self, "auto", on))
        self._title("설치할 곳")
        line = QHBoxLayout()
        line.setSpacing(8)
        self.place = QLabel(self.page)
        self.place.setTextFormat(Qt.PlainText)
        theme.style(self.place, "color: @dock_sub; font-size: 12px;")
        change = ui.IconButton("", "바꾸기", "glass", self.page, height=30)
        change.clicked.connect(lambda _=False: self._change())
        line.addWidget(self.place, 1)
        line.addWidget(change)
        self.lines.addLayout(line)
        self._show_place()
        self._say("저장한 캡처 그림은 건드리지 않아요. 치운 것은 휴지통에서 "
                  "되살릴 수 있어요." if self.found else
                  "시작 메뉴와 '설치된 앱' 목록에도 올라갑니다.")

    def _tick(self, text, on, where=None):
        row = Choice(text, mark="check", parent=self.page)
        row.setChecked(on)
        (where or self.ticks).addWidget(row)
        return row

    def _show_place(self):
        self.place.setToolTip(str(self.target))
        self.place.setText(self.place.fontMetrics().elidedText(
            str(self.target), Qt.ElideMiddle, self.wide - 90))

    def _change(self):
        picked = QFileDialog.getExistingDirectory(
            self, "어디에 설치할까요?", str(self.target.parent))
        if picked:
            folder = Path(picked)
            if folder.name != engine.NAME:
                folder = folder / engine.NAME
            self.target = folder
            self._show_place()

    # ------------------------------------------------------ 3. 하기
    def _go(self):
        if self.mode == UPDATE:
            # 코드 보관 폴더(.git 이 있는 것)는 여기서 치우지 않는다
            plan = {"mode": UPDATE, "item": self.pick, "found": self.found,
                    "remove": [i for i in self.found if self.tidy and
                               i is not self.pick and not i.source_copy]}
        else:
            remove = list(self.chosen)
            here = [i for i in self.found
                    if engine.same(i.folder, self.target)]
            remove += [i for i in here if i not in remove]
            try:
                engine.check_target(self.target, self.found)
            except engine.SetupError as exc:
                sheet.MessageBox.warning(self, "설치할 곳", str(exc))
                return
            plan = {"mode": FRESH, "target": self.target, "remove": remove,
                    "found": self.found, "keep_from": self.keep,
                    "desktop": self.desktop, "autostart": bool(self.auto)}
        self.busy = True
        self._doing_page()
        self.worker = Job(plan)
        self.worker.step.connect(self._step)
        self.worker.offline.connect(self._offline)
        self.worker.done.connect(self._finished)
        self.worker.start()

    def _doing_page(self):
        self._fresh_page("업데이트하고 있어요" if self.mode == UPDATE
                         else "설치하고 있어요")
        self.doing = self._say("준비하고 있어요", "on_dock")
        self.lines.addSpacing(4)
        self.bar = sheet.Bar(self.page)
        self.bar.set_part(None)
        self.lines.addWidget(self.bar)
        self.lines.addSpacing(4)
        self._say("끝날 때까지 이 창을 닫지 말아 주세요.")
        self.closer.hide()
        self._settle()

    def _step(self, text, part):
        self.doing.say(text)
        self.bar.set_part(part)

    def _offline(self, message):
        self._fresh_page("최신 버전을 받지 못했어요")
        self._say(message, "on_dock")
        self._say("인터넷 없이 하려면 설치 파일에 들어 있는 v%s 로 깔 수도 "
                  "있어요. 나중에 캡처도구가 새 버전을 알려 드립니다."
                  % updater._version_in(PAYLOAD / "app" / "config.py"))
        for text, answer in (("그만두기", "stop"),
                             ("들어 있는 것으로", "bundled"),
                             ("다시 시도", "again")):
            self.button(text, lambda a=answer: QTimer.singleShot(
                0, lambda: self._answer(a)), main=answer == "again")
        self._settle()

    def _answer(self, answer):
        if self.worker.answer is None:
            self._doing_page()
            self.worker.answer = answer

    # ------------------------------------------------------ 4. 끝
    def _finished(self, wrong, result):
        self.busy = False
        self.closer.show()
        if wrong:
            self._fresh_page("설치하지 못했어요")
            self._say(wrong, "on_dock")
            self._say("쓰시던 캡처도구는 그대로 있어요." if self.found
                      else "컴퓨터에 바뀐 것은 없어요.")
            self.button("닫기", self.reject)
            self.button("처음부터 다시", lambda: QTimer.singleShot(
                0, self.scan_page), main=True)
            self._settle()
            return
        self._fresh_page("다 됐어요")
        self._say("캡처도구 v%s 을 쓸 수 있어요." % result["version"],
                  "on_dock")
        if result.get("removed"):
            self._say("예전 것 %d개는 휴지통으로 보냈어요. 새것이 잘 되는지 "
                      "확인한 뒤 비우셔도 됩니다." % result["removed"])
        for note in result["notes"]:
            self._say(note)
        self._say("윈도우 검색창에 '캡처도구'를 치면 언제든 켤 수 있어요.")
        self.button("닫기", self.accept)
        self.button("캡처도구 켜기", lambda: self._launch(result["target"]),
                    main=True)
        self._settle()

    def _launch(self, target):
        try:
            engine.launch(target)
        except OSError as exc:
            log(traceback.format_exc())
            sheet.MessageBox.warning(self, "캡처도구 켜기",
                                     "켜지 못했습니다.\n%s" % exc)
            return
        self.accept()

    def reject(self):
        if self.busy:
            return
        self._enough()
        super().reject()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            return
        super().closeEvent(event)


# ============================================================ 시작
def log(text):
    """문제가 생겼을 때 살펴볼 기록 (%TEMP%\\캡처도구_설치기록.txt)."""
    try:
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                       text))
    except OSError:
        pass


def close_splash():
    """이 창이 떴으니 '준비하고 있어요' 카드(splash.exe)를 거두게 한다."""
    if os.name != "nt":
        return
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenEventW.restype = ctypes.c_void_p
    kernel32.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_int,
                                    ctypes.c_wchar_p]
    handle = kernel32.OpenEventW(2, 0, "Local\\CaptureToolSetupReady")
    if handle:
        kernel32.SetEvent(ctypes.c_void_p(handle))
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def main():
    global trace                       # 통째로 튕겨도 그 자리가 남게
    try:
        trace = open(LOG, "a", encoding="utf-8")
        faulthandler.enable(trace)
    except OSError:
        pass
    sys.excepthook = lambda *about: log(
        "".join(traceback.format_exception(*about)))
    winutil.set_dpi_aware()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(appicon.app_icon())
    theme.apply(app, "light")
    lock = QLockFile(os.path.join(tempfile.gettempdir(),
                                  "capture-tool-setup.lock"))
    lock.setStaleLockTime(0)          # 오래 켜 두어도 자리를 지킨다
    if not lock.tryLock(100):
        sheet.MessageBox.information(None, "캡처도구 설치",
                                     "설치 프로그램이 이미 떠 있습니다.")
        return 0
    log("설치 프로그램 시작 (들어 있는 버전 v%s)"
        % updater._version_in(PAYLOAD / "app" / "config.py"))
    window = Setup()
    QTimer.singleShot(30, close_splash)
    window.exec()
    worker = window.worker
    if worker is not None and worker.isRunning():
        wait = QEventLoop()
        worker.finished.connect(wait.quit)
        QTimer.singleShot(5000, wait.quit)
        wait.exec()
    lock.unlock()
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout and sys.stdout.flush()
    os._exit(code)
