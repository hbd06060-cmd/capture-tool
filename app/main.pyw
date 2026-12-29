# -*- coding: utf-8 -*-
"""캡처도구 시작 지점."""
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SERVER_NAME = "CaptureTool-udcenter-single-instance"

# 로그가 한글이어도 깨지거나 예외가 나지 않도록
for _stream in ("stdout", "stderr"):
    try:
        getattr(sys, _stream).reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _log_path():
    try:
        base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) \
            else Path(__file__).resolve().parent.parent
        probe = base / "오류기록.txt"
        with open(probe, "a", encoding="utf-8"):
            pass
        return probe
    except Exception:
        return Path(os.environ.get("TEMP", ".")) / "capturetool_error.txt"


_trace = None         # 갑자기 꺼졌을 때 마지막 위치가 적힐 파일


def _note(text):
    """실행기록에 한 줄 남긴다."""
    if _trace is None:
        return
    try:
        import time
        _trace.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        _trace.flush()
    except Exception:
        pass


def _keep_trace():
    """파이썬 밖에서 죽어도 어디서 죽었는지 남긴다 (자료/실행기록.txt).

    실행기(캡처도구.exe)가 만드는 기록은 다시 켜는 순간 지워져서,
    문제가 생긴 뒤에는 볼 수가 없다. 그래서 따로 이어 쓴다.
    """
    global _trace
    try:
        import faulthandler
        folder = Path(__file__).resolve().parent.parent / "자료"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "실행기록.txt"
        if path.exists() and path.stat().st_size > 200000:
            path.write_bytes(path.read_bytes()[-50000:])
        _trace = open(path, "a", encoding="utf-8", errors="replace")
        faulthandler.enable(_trace)
    except Exception:
        pass
    try:
        from PySide6.QtCore import QtMsgType, qInstallMessageHandler

        def heard(kind, _where, text):
            if kind in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
                _note("Qt: %s" % text)
            try:
                sys.stderr.write(text + "\n")
            except Exception:
                pass
        qInstallMessageHandler(heard)
    except Exception:
        pass


def _leave(code):
    """할 일을 다 마쳤으니 바로 끝낸다.

    그냥 돌아가면 파이썬과 Qt 가 남은 창·스레드를 아무 순서로나 치우다가
    죽는 일이 있고, 그러면 실행기가 '예상치 못하게 종료' 창을 띄운다.
    """
    if os.name == "nt":
        import ctypes
        try:                 # 복사해 둔 것이 프로그램을 꺼도 남아 있게
            ctypes.windll.ole32.OleFlushClipboard()
        except Exception:
            pass
    _note("정상 종료 (%s)" % code)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
    if os.name == "nt":
        # os._exit 도 DLL 들의 뒷정리는 돌린다. 창과 스레드가 남은 채로 Qt 가
        # 스스로를 치우다 죽으면 '예상치 못하게 종료' 로 보인다. 저장은 모두
        # 끝났으니 뒷정리 없이 그 자리에서 끝낸다.
        try:
            ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1),
                                                    int(code or 0))
        except Exception:
            pass
    os._exit(int(code or 0))


def _install_excepthook():
    def hook(exc_type, exc_value, exc_tb):
        message = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            with open(_log_path(), "a", encoding="utf-8") as handle:
                handle.write(message + "\n" + "-" * 60 + "\n")
        except Exception:
            pass
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None, "캡처도구 오류",
                    "예상치 못한 문제가 발생했습니다.\n\n%s\n\n"
                    "자세한 내용은 '오류기록.txt' 에 저장했습니다."
                    % str(exc_value)[:400])
            elif os.name == "nt":
                # 켜지는 도중이라 창을 못 그릴 때도 이유는 보여 준다
                import ctypes
                ctypes.windll.user32.MessageBoxW(
                    None, "켜는 중에 문제가 생겼습니다.\n\n%s\n\n"
                    "자세한 내용은 아래 파일에 있습니다.\n%s"
                    % (str(exc_value)[:400], _log_path()),
                    "캡처도구 오류", 0x10)
        except Exception:
            pass
    sys.excepthook = hook


def _ask_to_quit():
    """이미 떠 있는 캡처도구에게 끄라고 하고, 꺼질 때까지 기다린다.

    설치·제거 프로그램이 쓴다. 꺼졌거나 원래 없었으면 0, 아직 떠 있으면 1.
    (저장하지 않은 편집창이 있으면 그쪽에서 먼저 물어본다)
    """
    import time
    from PySide6.QtNetwork import QLocalSocket
    asked = False
    until = time.time() + 60
    while time.time() < until:
        socket = QLocalSocket()
        socket.connectToServer(SERVER_NAME)
        if not socket.waitForConnected(300):
            return 0
        if not asked:
            asked = True
            socket.write(b"quit")
            socket.flush()
            socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
        time.sleep(0.4)
    return 1


def main():
    if "--quit" in sys.argv:
        return _ask_to_quit()
    _install_excepthook()
    _keep_trace()

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass

    from PySide6.QtNetwork import QLocalServer, QLocalSocket

    # 이미 실행 중이면 그쪽에서 영역 캡처를 시작하고 종료
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if socket.waitForConnected(300):
        socket.write(b"capture")
        socket.flush()
        socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
        return 0

    QLocalServer.removeServer(SERVER_NAME)

    # 먼저 자리를 잡아 둔다. CaptureApp 을 만드는 동안(단축키 등록 포함)
    # 두 번째 복사본이 끼어들어 같은 단축키를 두고 다투지 않게 하기 위해서다.
    guard = QLocalServer()
    guard.listen(SERVER_NAME)

    from app import CaptureApp
    from config import VERSION
    _note("시작 v%s" % VERSION)
    application = CaptureApp(sys.argv)

    # Qt 기본 대화상자를 한국어로
    try:
        from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
        for name in ("qtbase", "qt"):
            translator = QTranslator(application.qt_app)
            if translator.load(QLocale("ko_KR"), name, "_",
                               QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
                application.qt_app.installTranslator(translator)
                application.translators = getattr(
                    application, "translators", []) + [translator]
    except Exception:
        pass

    server = guard
    if not server.isListening():
        server.listen(SERVER_NAME)

    def on_new_connection():
        conn = server.nextPendingConnection()
        if conn is None:
            return

        def on_ready():
            data = bytes(conn.readAll())
            conn.disconnectFromServer()
            if b"capture" in data:
                application.capture_region()
            elif data == b"quit":
                application.quit()

        conn.readyRead.connect(on_ready)

    server.newConnection.connect(on_new_connection)

    if "--selftest" in sys.argv:
        # 배포본이 실제로 뜨는지 확인하기 위한 점검 모드
        from PySide6.QtCore import QTimer
        from config import CONFIG

        def selftest():
            print("[selftest] 트레이 아이콘:",
                  application.tray.isSystemTrayAvailable())
            print("[selftest] 설정 파일:", CONFIG.path)
            print("[selftest] 저장 폴더:", CONFIG.save_dir())
            application.capture_fullscreen()

        def overlay_test():
            application.capture_region()

        def check_overlay():
            # v1.9 부터 캡처 화면은 모니터마다 창을 띄우는 묶음(OverlayGroup)이다
            group = application.overlay
            overlays = getattr(group, "overlays", None)
            ov = overlays[0] if overlays else group
            print("[selftest] 오버레이 표시:", ov is not None and ov.isVisible(),
                  "geometry =", None if ov is None else ov.geometry())
            if ov is not None:
                from PySide6.QtCore import QRect
                ov.selection = QRect(30, 30, 240, 180)
                ov._finish_selection()
                ov._emit("copy")

        def finish():
            from PySide6.QtGui import QGuiApplication as _G
            print("[selftest] 클립보드 이미지:",
                  _G.clipboard().image().size())
            print("[selftest] 마지막 캡처:",
                  None if application.last_image is None
                  else application.last_image.size())
            print("[selftest] 편집창 수:", len(application.editors))
            print("[selftest] 정상 종료")
            application.quit()

        QTimer.singleShot(1500, selftest)
        QTimer.singleShot(4000, overlay_test)
        QTimer.singleShot(5500, check_overlay)
        QTimer.singleShot(7000, finish)

    code = application.run()
    server.close()
    QLocalServer.removeServer(SERVER_NAME)

    # 업데이트를 적용하고 '다시 시작'을 고른 경우. 자리(중복 실행 방지)를
    # 완전히 놓은 지금에야 새로 띄울 수 있다. 먼저 띄우면 새로 뜬 쪽이
    # '이미 실행 중'으로 보고 그냥 꺼져 버린다.
    if getattr(application, "_relaunch_after_quit", False):
        try:
            import updater
            updater.relaunch()
            _note("새 버전으로 다시 띄움")
        except Exception:
            traceback.print_exc()
            _note(traceback.format_exc())
    _leave(code)


if __name__ == "__main__":
    sys.exit(main())
