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

FONTS = ["Malgun Gothic", "Noto Sans KR", "Nanum Gothic", "Nanum Myeongjo", "Gowun Dodum"]
def shots2(fonts):
    Path("set").mkdir(exist_ok=True); out = []
    for (ti, t), f, (px, sc, dark) in itertools.product(enumerate(T), fonts, ((12, 1, 0), (14, 1, 1), (16, 1, 0), (14, 1.5, 1))):
        bg, fg, pl = ("#1b1b1b", "#ececec", "#333") if dark else ("#fff", "#111", "#eee")
        h = Path("set/%03d%s.html" % (len(out), f[:4].strip())).resolve(); g = h.with_suffix(".png")
        h.write_text("<meta charset=utf-8><link rel=stylesheet href='https://fonts.googleapis.com/css2?family=%s'><style>body{margin:14px;background:%s;color:%s;font:%dpx/1.6 '%s'}span{background:%s;border-radius:9px;padding:2px 8px;font-size:.85em}p{margin:0 0 14px}</style>" % (f.replace(" ", "+"), bg, fg, px, f, pl) + "".join("<p>%s</p>" % re.sub(r"\[(.*?)\]", r"<span>\1</span>", html.escape(x)) for x in t), encoding="utf-8")
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=4000", "--force-device-scale-factor=%s" % sc, "--window-size=740,320", "--screenshot=%s" % g, h.as_uri()], capture_output=True, timeout=60)
        out.append((str(g), f, "%dpx x%s" % (px, sc), " ".join(t).replace("[", "").replace("]", "")))
    return out
reader.download()
P = [str(reader.folder() / p[0]) for p in reader.PARTS]
font = sys.argv[1]
S = shots2([font]); R = reader.Reader(*P, letters.LETTERS)
grade(font, S, lambda f: reader.as_text(R.lines(QImage(f))))
from math import log10
rows = []
for f, _a, _b, truth in S:
    im = QImage(f).convertToFormat(QImage.Format_RGB32); dark = reader._is_dark(im); L = []
    for rect in reader._find_lines(R.finder, im):
        found, hints, crop, scale = reader._read_line(R.reader, R.letters, im, rect, dark)
        gaps = reader._gaps(crop); blank = reader._gaps(crop.transformed(reader.QTransform().rotate(-90)))
        tall = max(20., 42. - sum(b - a for a, b in blank)); L.append((rect, [x for x in found if x[0].strip()], hints, gaps, tall))
    L = [l for l in reader._order(L)]
    A = [c for c in truth if c != " "]; Z = [i + 1 < len(truth) and truth[i + 1] == " " for i, c in enumerate(truth) if c != " "]
    B = [(x[0], l, n) for l in L for n, x in enumerate(l[1])]
    for m in difflib.SequenceMatcher(None, A, [b[0] for b in B], autojunk=False).get_matching_blocks():
        for j in range(m.size - 1):
            p, q = B[m.b + j], B[m.b + j + 1]
            if p[1] is not q[1]: continue
            l = p[1]; a, b = l[1][p[2]], l[1][q[2]]
            g = max([c - e for e, c in l[3] if a[1] - 2 <= (c + e) / 2 < b[1] + 2] or [0]) / l[4]
            rows.append([round(g, 3), round(log10(max(max(l[2][a[3]:b[3] + 1]), 1e-7)), 2), int(a[0] == "1") + int(b[0] == "1"), int(Z[m.a + j])])
c = collections.Counter(map(tuple, rows)); print("ROWS " + json.dumps([list(k) + [v] for k, v in c.items()], separators=(",", ":")))
