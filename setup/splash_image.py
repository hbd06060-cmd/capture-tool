# -*- coding: utf-8 -*-
"""'설치를 준비하고 있어요' 카드의 그림을 만든다. (build.py 가 부른다)

설치 화면과 같은 부품으로 그려서, 이어서 뜨는 창과 똑같이 보인다.
쓰는 법: splash_image.py <그림.png>  — 진행 막대의 자리(x y w h)를 찍는다.
"""
import importlib.machinery
import importlib.util
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "2"
sys.dont_write_bytecode = True

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

loader = importlib.machinery.SourceFileLoader(
    "setupui", str(Path(__file__).resolve().parent / "setup.pyw"))
ui = importlib.util.module_from_spec(
    importlib.util.spec_from_loader("setupui", loader))
loader.exec_module(ui)

app = QApplication([])
ui.theme.apply(app, "light")
ui.Setup.scan_page = lambda self, thorough=False: None
card = ui.Setup()
card._fresh_page("설치를 준비하고 있어요")
card._say("필요한 파일을 풀고 있어요. 잠깐이면 돼요.")
card.lines.addSpacing(6)
bar = ui.sheet.Bar(card.page)
bar.set_part(0)
card.lines.addWidget(bar)
card.lines.addSpacing(8)
card.closer.hide()
card.show()
card._settle()
card._behind = None
card._fade.stop()
card.setWindowOpacity(1)
app.processEvents()
card.grab().save(sys.argv[1])
spot = bar.mapTo(card, QPoint(0, 0))
print(spot.x(), spot.y(), bar.width(), bar.height())
os._exit(0)
