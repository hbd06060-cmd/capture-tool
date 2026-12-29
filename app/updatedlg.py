# -*- coding: utf-8 -*-
"""업데이트 화면 — 확인 중 표시, 새 버전 안내, 내려받기 진행률, 바꿔 끼우기.

무거운 일(인터넷 연결, 파일 내려받기)은 모두 별도 스레드에서 한다.
확인하는 동안에도 캡처는 평소처럼 쓸 수 있어야 하기 때문이다.
"""
import html

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal

import sheet
import toast
import updater
from config import CONFIG, VERSION
from sheet import MessageBox


# ------------------------------------------------------- 뒤에서 도는 일꾼
_workers = []


def _launch(worker):
    """일꾼을 띄우고 완전히 끝날 때까지 붙들고 있는다.

    '다 했다'는 신호는 스레드가 끝나기 직전에 온다. 그때 놓아 버리면
    돌고 있는 스레드가 지워지면서 프로그램이 통째로 죽을 수 있다.
    """
    _workers[:] = [w for w in _workers if not w.isFinished()] + [worker]
    worker.start()
    return worker


class CheckWorker(QThread):
    """새 버전이 있는지 확인만 한다."""
    done = Signal(object)          # updater.Result

    def __init__(self, force=False, parent=None):
        super().__init__(parent)
        self.force = force

    def run(self):
        try:
            self.done.emit(updater.check(force=self.force))
        except Exception as exc:                      # 혹시 모를 예외까지
            self.done.emit(updater.Result("error", message=str(exc)))


class DownloadWorker(QThread):
    """새 버전을 내려받아 압축을 풀고 확인까지 한다 (아직 바꾸지는 않는다)."""
    progress = Signal(int, int)    # 받은 바이트, 전체 바이트
    done = Signal(bool, str, object)   # 성공?, 메시지, 풀어 놓은 폴더

    def run(self):
        try:
            zip_path = updater.download(
                lambda got, total: self.progress.emit(got, total))
            folder, found = updater.extract(zip_path)
            self.done.emit(True, found, folder)
        except updater.UpdateError as exc:
            self.done.emit(False, str(exc), None)
        except Exception as exc:
            self.done.emit(False, "내려받는 중 문제가 생겼습니다.\n(%s)" % exc,
                           None)


# ------------------------------------------------------------- 안내 창
class UpdateDialog(sheet.Sheet):
    """새 버전 안내 창. 받아 둔 게 있으면 바로 '지금 적용'으로 시작한다."""

    def __init__(self, result, ready_folder=None, parent=None):
        super().__init__("새 버전 v%s 가 나왔습니다" % result.version, parent)
        self.result = result
        self.folder = ready_folder        # 이미 받아 둔 폴더 (없으면 None)
        self.worker = None
        self.installed = False
        self.restart = False
        self._installing = False

        self.words("지금 쓰시는 버전은 v%s 입니다." % VERSION, "dock_sub")
        self.body.addSpacing(8)
        if result.title():
            title = self.words("", "on_dock")
            title.say("<b>%s</b>" % html.escape(result.title()), rich=True)
        for note in result.notes():
            self.words("· " + note, "on_dock")
        self.body.addSpacing(8)
        self.status = self.words("", "dock_sub")
        self.bar = sheet.Bar(self)
        keep = self.bar.sizePolicy()      # 막대가 나타나도 단추가 안 밀리게
        keep.setRetainSizeWhenHidden(True)
        self.bar.setSizePolicy(keep)
        self.bar.hide()
        self.body.addWidget(self.bar)

        self.skip_btn = self.button("이 버전 건너뛰기", self._skip, left=True)
        self.later_btn = self.button("나중에", self.reject)
        ready = self.folder is not None
        self.go_btn = self.button("지금 적용" if ready else "내려받고 적용",
                                  self._go, main=True)
        self._tell("내려받기가 끝났습니다. 바로 적용할 수 있습니다." if ready
                   else "아직 내려받지 않았습니다.")

    def _tell(self, text, token="dock_sub"):
        self.status.paint(token)
        self.status.say(text)
        if self.isVisible():
            self.fit()

    # ---------------------------------------------------------- 단추 동작
    def _skip(self):
        CONFIG["update_skip_version"] = self.result.version
        CONFIG.save()
        self.reject()

    def _go(self):
        if self.folder is not None:
            self._install()
            return
        self._busy(True)
        self.later_btn.setEnabled(True)   # 받는 동안에는 그만둘 수 있다
        self._tell("새 버전을 내려받는 중입니다…")
        self.bar.set_part(None)
        self.bar.show()
        self.worker = DownloadWorker()
        self.worker.progress.connect(self._on_progress)
        self.worker.done.connect(self._on_downloaded)
        _launch(self.worker)

    def _busy(self, busy):
        for button in (self.go_btn, self.skip_btn, self.later_btn):
            button.setEnabled(not busy)

    def _failed(self, message):
        self.bar.hide()
        self._busy(False)
        self._tell(message, "dock_bad")

    def _on_progress(self, got, total):
        got_mb = got / 1048576.0
        if total > 0:
            self.bar.set_part(got / float(total))
            self._tell("새 버전을 내려받는 중입니다…  %.1f / %.1f MB"
                       % (got_mb, total / 1048576.0))
        else:
            self._tell("새 버전을 내려받는 중입니다…  %.1f MB" % got_mb)

    def _on_downloaded(self, ok, message, folder):
        self.worker = None
        if not ok:
            self._failed(message)
            return
        self.folder = folder
        self._install()

    def _install(self):
        self._busy(True)
        self._installing = True
        self.closer.setEnabled(False)
        self.bar.set_part(None)
        self.bar.show()
        self._tell("파일을 바꿔 끼우는 중입니다…")
        # 화면이 멈춘 것처럼 보이지 않도록 한 박자 뒤에 실행한다
        QTimer.singleShot(60, self._do_install)

    def _do_install(self):
        try:
            count, backup, skipped = updater.install(self.folder)
        except Exception as exc:
            self._installing = False
            self.closer.setEnabled(True)
            self._failed(str(exc) if isinstance(exc, updater.UpdateError)
                         else "바꾸는 중 문제가 생겼습니다.\n(%s)" % exc)
            return

        self.installed = True
        self._installing = False
        CONFIG["update_skip_version"] = ""
        CONFIG.save()
        updater.cleanup_work()

        note = "파일 %d개를 새 것으로 바꿨습니다." % count
        if skipped:
            note += ("\n다만 %s 는 지금 쓰는 중이라 바꾸지 못했습니다. "
                     "프로그램 동작에는 지장이 없습니다." % ", ".join(skipped))
        note += "\n예전 파일은 여기에 백업해 두었습니다.\n%s" % backup
        self.hide()
        box = MessageBox()
        box.setWindowTitle("업데이트 완료")
        box.setText("다시 시작하면 새 버전으로 바뀝니다.")
        box.setInformativeText(note)
        again = box.addButton("지금 다시 시작", MessageBox.AcceptRole)
        box.addButton("나중에", MessageBox.RejectRole)
        box.exec()
        self.restart = box.clickedButton() is again
        self.accept()

    def reject(self):
        """Esc · × · 나중에. 파일을 바꾸는 도중에는 닫지 않는다."""
        if self._installing:
            return
        worker, self.worker = self.worker, None
        if worker is not None and worker.isRunning():
            # 받던 것은 버린다 (_launch 가 끝날 때까지 들고 있는다)
            worker.dropped = True
            worker.progress.disconnect(self._on_progress)
            worker.done.disconnect(self._on_downloaded)
        super().reject()


# ------------------------------------------------------------ 지휘자
class UpdateManager(QObject):
    """캡처도구 본체에 붙어 업데이트 흐름 전체를 맡는다."""

    def __init__(self, app):
        super().__init__()
        self.app = app                 # CaptureApp
        self.checker = None
        self.downloader = None
        self.quiet = True              # 조용히 확인하는 중인지
        self.pending = None            # 새 버전이 있을 때의 updater.Result
        self.ready_folder = None       # 받아서 풀어 둔 폴더
        self.dialog = None

    # -------------------------------------------------- 시작할 때 조용히
    def check_quietly(self):
        """프로그램을 켠 뒤 주기가 됐으면 조용히 확인한다."""
        if not updater.due_for_check():
            return
        self._start_check(force=False, quiet=True)

    # ---------------------------------------------- 메뉴에서 직접 눌렀을 때
    def check_now(self):
        """'업데이트 확인' 메뉴. 결과를 반드시 보여 준다."""
        if self.pending is not None:
            self.open_dialog()
            return
        if self.checker is not None and self.checker.isRunning():
            self.app.notify("업데이트", "이미 확인하고 있습니다. 잠시만요.")
            return
        self.app.notify("업데이트", "새 버전이 있는지 확인하고 있습니다…")
        self._start_check(force=True, quiet=False)

    def _start_check(self, force, quiet):
        self.quiet = quiet
        self.checker = CheckWorker(force)
        self.checker.done.connect(self._on_checked)
        _launch(self.checker)

    def _on_checked(self, result):
        self.checker = None
        if result.status != "error":
            updater.record_check_time()       # 주 스레드에서 기록

        if result.status == "error":
            if not self.quiet:
                MessageBox.warning(None, "업데이트 확인", result.message)
            return

        if result.status == "none":
            if not self.quiet:
                toast.notice("업데이트",
                             result.message or "이미 최신 버전입니다.")
            return

        self.pending = result
        self.app.refresh_update_menu()

        if CONFIG.get("update_auto_download", True):
            self._start_download()
        elif self.quiet:
            self.app.notify("새 버전 v%s 가 나왔습니다" % result.version,
                            "트레이 아이콘 메뉴에서 설치할 수 있습니다.")
        else:
            self.open_dialog()

    # -------------------------------------------------- 자동으로 받아 두기
    def _start_download(self):
        if self.downloader is not None and self.downloader.isRunning():
            return
        self.downloader = DownloadWorker()
        self.downloader.done.connect(self._on_downloaded)
        _launch(self.downloader)

    def _on_downloaded(self, ok, message, folder):
        self.downloader = None
        if not ok:
            # 자동으로 받다 실패해도 방해하지 않는다. 창에서 다시 받으면 된다.
            if not self.quiet:
                MessageBox.warning(None, "업데이트", message)
            return
        self.ready_folder = folder
        self.app.refresh_update_menu()
        if self.quiet:
            self.app.notify(
                "새 버전 v%s 를 받아 두었습니다" % self.pending.version,
                "트레이 아이콘 메뉴에서 '새 버전 설치'를 누르면 적용됩니다.")
        else:
            self.open_dialog()

    # ------------------------------------------------------------ 창 열기
    def open_dialog(self):
        if self.pending is None:
            self.check_now()
            return
        if self.dialog is not None and self.dialog.isVisible():
            self.dialog.raise_()
            self.dialog.activateWindow()
            return
        if self.downloader is not None and self.downloader.isRunning():
            # 뒤에서 이미 받고 있다. 창에서 또 받게 두면 같은 자리에 두 번
            # 쓰게 되므로, 끝날 때까지 기다리게 한다.
            self.app.notify(
                "새 버전 v%s 를 받는 중입니다" % self.pending.version,
                "다 받으면 알려 드립니다. 잠시만 기다려 주세요.")
            return
        if any(worker.isRunning() for worker in _workers
               if getattr(worker, "dropped", False)):
            self.app.notify("업데이트", "앞서 받던 것을 정리하고 있습니다. "
                                        "잠시 뒤에 다시 눌러 주세요.")
            return
        dialog = UpdateDialog(self.pending, self.ready_folder)
        dialog.setWindowIcon(self.app.icon)
        dialog.setAttribute(Qt.WA_DeleteOnClose, False)
        self.dialog = dialog
        dialog.exec()
        self.dialog = None

        if dialog.installed:
            self.pending = None
            self.ready_folder = None
            self.app.refresh_update_menu()
            if getattr(dialog, "restart", False):
                self.app.restart_for_update()
        else:
            # '건너뛰기'를 눌렀으면 메뉴에서도 치운다
            if self.pending is not None and \
                    CONFIG.get("update_skip_version") == self.pending.version:
                self.pending = None
                self.ready_folder = None
                self.app.refresh_update_menu()

    def stop(self):
        """프로그램을 끌 때 돌고 있는 일꾼을 정리한다."""
        for worker in _workers:
            if worker.isRunning():
                worker.wait(2000)
