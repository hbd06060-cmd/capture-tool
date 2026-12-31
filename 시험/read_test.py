# -*- coding: utf-8 -*-
import collections, difflib, html, itertools, os, re, subprocess, sys, time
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
    Path("set").mkdir(exist_ok=True); out = []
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
    print("   보기:", shown); print("   ", ex.most_common(22), flush=True)

FONTS = ["Malgun Gothic", "Noto Sans KR", "Nanum Gothic", "Nanum Myeongjo", "Gowun Dodum"]
def shots2(fonts):
    Path("set").mkdir(exist_ok=True); out = []
    for (ti, t), f, (px, sc, dark) in itertools.product(enumerate(T), fonts, ((13, 1, 1), (15, 1, 0), (18, 1, 1), (13, 1.25, 0), (15, 1.75, 1))):
        bg, fg, pl = ("#1b1b1b", "#ececec", "#333") if dark else ("#fff", "#111", "#eee")
        h = Path("set/%03d%s.html" % (len(out), f[:4].strip())).resolve(); g = h.with_suffix(".png")
        h.write_text("<meta charset=utf-8><link rel=stylesheet href='https://fonts.googleapis.com/css2?family=%s'><style>body{margin:14px;background:%s;color:%s;font:%dpx/1.6 '%s'}span{background:%s;border-radius:9px;padding:2px 8px;font-size:.85em}p{margin:0 0 14px}</style>" % (f.replace(" ", "+"), bg, fg, px, f, pl) + "".join("<p>%s</p>" % re.sub(r"\[(.*?)\]", r"<span>\1</span>", html.escape(x)) for x in t), encoding="utf-8")
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=4000", "--force-device-scale-factor=%s" % sc, "--window-size=740,320", "--screenshot=%s" % g, h.as_uri()], capture_output=True, timeout=60)
        out.append((str(g), f, "%dpx x%s" % (px, sc), " ".join(t).replace("[", "").replace("]", "")))
    return out
reader.download()
P = [str(reader.folder() / p[0]) for p in reader.PARTS]
font = sys.argv[1]
T = [["회의는 오후 3시 30분에 시작하니 10분 전까지 와 주세요.", "준비물: 노트북, 충전기, 신분증 (없으면 입장 불가)", "늦으면 02-987-6543 으로 연락 바랍니다."],
     ["설정 > 디스플레이 > 배율을 125%로 바꿔 보세요", "그래도 흐리면 그래픽 드라이버를 다시 설치하는 게 빨라요.", "자세한 건 [help.example.org] 를 참고하세요"],
     ["어제 산 의자 진짜 편하다 ㅋㅋㅋ 허리가 안 아파", "근데 조립하는 데 두 시간 걸림 ㅠㅠ", "배송비 포함 189,000원이면 괜찮은 듯?"],
     ["Python 3.12 설치 후 pip install requests 를 실행합니다.", "오류가 나면 C:\\Users 폴더의 권한을 확인하세요.", "Error 404: Page not found"]]
S = shots2([font])[:20 if font == "Malgun Gothic" else None]; R = reader.Reader(*P, letters.LETTERS)
grade(font, S, lambda f: reader.as_text(R.lines(QImage(f))))


from PySide6.QtCore import QCoreApplication, QTimer
import ocr
app = QCoreApplication([]); im = QImage(S[0][0])
def go(task, stop=None):
    out = []; t = time.time()
    task.finished.connect(lambda v: (out.append(v), app.quit())); task.failed.connect(lambda v: (out.append("실패: " + v), app.quit()))
    task.start(); QTimer.singleShot(30000, app.quit)
    if stop: QTimer.singleShot(stop, task.cancel); QTimer.singleShot(4000, app.quit)
    app.exec(); return "%.1f초" % (time.time() - t), task.sharp, out
if font == "Malgun Gothic":
    sys.executable = str(Path("rt/pythonw.exe").resolve())
    print("# 내장 파이썬", sys.executable, [p.name for p in Path("rt").rglob("msvcp140*")], Path("rt/python312._pth").read_text().split())
    print("글", go(ocr.OcrTask(im)))
    r = go(ocr.WordsTask(im)); print("단어", r[0], r[1], r[2][0][0][:4])
    print("그만두기", go(ocr.OcrTask(im), 300), [f for f in os.listdir(os.environ["TEMP"]) if f.startswith("capturetool_ocr")])
    import shutil
    shutil.copytree(reader.folder(), "bad"); Path("bad/onnxruntime.dll").write_bytes(bytes(reader.PARTS[0][1]))
    reader.folder = lambda: Path("bad").resolve()
    print("망가진 부품: 준비됨", reader.ready(), go(ocr.OcrTask(im)))
    try: reader.read_apart(S[0][0])
    except reader.ReaderError as e: print("까닭:", e)
