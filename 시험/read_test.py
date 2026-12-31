# -*- coding: utf-8 -*-
import collections, difflib, html, itertools, json, os, re, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "app")
import reader, letters
from PySide6.QtGui import QImage
T=[["3. 오래 끓여서 더 진한 듯해요",'국물이 식으면서 간이 달라지면 혀는 짠맛을 "감칠맛"으로 느껴요. 여기에 단맛까지 있으니 "달고, 고소하고, 구수하다 = 잘 끓였네" 하고 착각하는 거죠.',
"참고로 이 방법이 처음 나온 건 아니에요. 2024년 방송에 나온 영상 [youtube.com] 으로 다시 유명해졌는데, 2010년 블로그 [blog.naver.com] 에도 같은 방법이 있고 신문에도 소개됐다 [namu.wiki] 고 해요."],
["새 버전 v1.13.1 이 나왔습니다.","설정 탭을 옮겨도 제목과 칸의 자리가 그대로입니다. 테마 이름이 밝게 (회색) · 어둡게 (초록색) 으로 바뀌었습니다.","가격은 12,900원 → 9,800원(24% 할인), 문의: 010-1234-5678 / help@example.com","회의는 2026년 1월 7일(수) 오후 3:30, 본관 2층 211호에서 합니다."],
["안녕하세요 지난번에 말씀드린 자료 보내드립니다. 확인 부탁드려요!","이 기능은 Windows 10 이상에서만 동작하며, Chrome 확장 프로그램이 필요할 수 있습니다.","그 집 떡볶이 진짜 맛있는데 줄이 너무 길어서 못 먹고 왔어 ㅠㅠ 다음에 같이 가자","왜 이렇게 늦었어? 내일 다시 얘기해. 괜찮아, 별일 아니야.","조회수 17만회 · 2년 전 댓글 69개 정렬 기준"]]

EDGE = [p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe") if os.path.exists(p)][0]
def cer(a, b):
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        c = [i]
        for j, y in enumerate(b, 1): c.append(min(p[j]+1, c[-1]+1, p[j-1]+(x != y)))
        p = c
    return p[-1]
Q = str.maketrans("”“’‘", "\"\"''")
def shots():
    Path("set").mkdir(exist_ok=True); out = []; ps = []
    for (ti, t), (px, sc), (bg, fg, pl) in itertools.product(enumerate(T), ((12, 1), (14, 1), (16, 1), (14, 1.5)), (("#1b1b1b", "#ececec", "#333"), ("#fff", "#111", "#eee"))):
        n = len(out); f = Path("set/%03d.html" % n).resolve(); g = f.with_suffix(".png")
        f.write_text("<meta charset=utf-8><style>body{margin:14px;background:%s;color:%s;font:%dpx/1.6 'Malgun Gothic'}span{background:%s;border-radius:9px;padding:2px 8px;font-size:.85em}p{margin:0 0 14px}</style>" % (bg, fg, px, pl) + "".join("<p>%s</p>" % re.sub(r"\[(.*?)\]", r"<span>\1</span>", html.escape(x)) for x in t), encoding="utf-8")
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=%s" % sc, "--window-size=740,320", "--screenshot=%s" % g, f.as_uri()], capture_output=True, timeout=60)
        out.append((str(g), "%dpx x%s" % (px, sc), "어둡게" if bg != "#fff" else "밝게", " ".join(t).replace("[", "").replace("]", "")))
    return out
def grade(name, S, read):
    by = collections.defaultdict(lambda: [0, 0, 0, 0]); ex = collections.Counter(); t0 = time.time(); shown = ""
    for f, size, dark, text in S:
        got = " ".join(read(f).translate(Q).split()); a, b = text.replace(" ", ""), got.replace(" ", "")
        c = cer(a, b); m = cer(text, got)
        for k in ("전체", size, dark):
            v = by[k]; v[0] += c; v[1] += len(a); v[2] += m; v[3] += len(text)
        for op, i, j, k, l in difflib.SequenceMatcher(None, text, got, autojunk=False).get_opcodes():
            if op != "equal": ex[text[max(0, i-2):i] + "[" + text[i:j] + "→" + got[k:l] + "]" + text[j:j+2]] += 1
        shown = shown or got
    print("#", name, "%.1f초" % (time.time() - t0), " · ".join("%s %.2f%%(띄어쓰기 포함 %.2f%%)" % (k, 100*v[0]/v[1], 100*v[2]/v[3]) for k, v in by.items()))
    print("   보기:", shown); print("   ", ex.most_common(30), flush=True)
t = time.time(); print("받기", reader.download(), "%.1f초" % (time.time() - t), [(p.name, p.stat().st_size) for p in reader.folder().iterdir()])
S = shots(); print(len(S), "장", QImage(S[0][0]).size())
def apart(f): return reader.as_text(reader.read_apart(f))
t = time.time(); apart(S[0][0]); print("한 장 따로 읽기 %.1f초" % (time.time() - t))
P = [str(reader.folder() / p[0]) for p in reader.PARTS]
R = reader.Reader(*P, letters.LETTERS); grade("인쇄용", S, lambda f: reader.as_text(R.lines(QImage(f))))
hw = Path("hw/model")
if hw.exists():
    L = [""] + (hw / "ppocrv5_korean_dict.txt").read_text(encoding="utf-8").rstrip("\n").split("\n") + [" "]
    R2 = reader.Reader(P[0], P[1], str(hw / "rec_korean_hw.onnx"), L); grade("손글씨용", S, lambda f: reader.as_text(R2.lines(QImage(f))))
import ocr
if len(sys.argv) > 1:
    print("윈도우 언어", ocr.available_languages())
    def old(f): return ocr.recognize_bytes(ocr._png_bytes(ocr._prepare(QImage(f))), "ko")
    grade("윈도우 기본(지금)", S, old)
    from PySide6.QtCore import Qt
    def big(f):
        im = QImage(f); im = im.scaled(im.width()*3, im.height()*3, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        if reader._is_dark(im): im.invertPixels()
        return ocr.recognize_bytes(ocr._png_bytes(im), "ko")
    grade("윈도우 기본(3배 확대)", S, big)
