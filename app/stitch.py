# -*- coding: utf-8 -*-
"""여러 장의 캡처를 세로로 이어붙인다 (스크롤 캡처용). 외부 라이브러리 없이 동작한다.

v1.12 에서 비교 방식을 바꿨다.
  예전에는 '줄 전체' 를 지문 하나로 만들어 비교했다. 그래서 고정된 옆
  메뉴나 움직이는 광고가 한쪽에 조금만 있어도 모든 줄이 어긋난 것으로
  보여 이어붙이기가 통째로 실패했다.
  이제는 한 줄을 여러 칸으로 나눠 칸마다 지문을 만들고, 각 칸이
  "나는 몇 픽셀 내려갔다" 고 투표하게 한다. 제자리인 칸(옆 메뉴)과
  제멋대로 바뀌는 칸(광고)은 투표에 영향을 주지 못한다.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter

CELL_WIDTH = 40           # 칸 하나의 대략적인 너비 (px)
MIN_CELLS, MAX_CELLS = 4, 24
MIN_OVERLAP_ROWS = 16     # 두 장이 최소 이만큼은 겹쳐야 한다
MIN_OVERLAP_RATIO = 0.06
MIN_EVIDENCE = 16         # '같이 내려갔다' 는 칸이 최소 이만큼
MIN_EVIDENCE_RATIO = 0.08 # 무늬 있는 칸 가운데 이 비율 이상
MIN_AGREE = 0.5           # 움직인 칸 가운데 이 비율 이상이 같은 폭이어야
MIN_VARIETY = 5           # 맞은 칸들의 종류 (빈 화면 오인 방지)
CANDIDATES = 10           # 투표 상위 몇 개를 꼼꼼히 확인할지
SAME_RATIO = 0.9          # 이만큼 제자리면 '안 내려감'
STILL_RATIO = 0.985       # 이만큼 같으면 화면이 멈춘 것으로 본다
MAX_HEIGHT = 32000        # 결과 그림의 최대 높이 (Qt 가 그릴 수 있는 한계)

_QUANT_TABLE = bytes(i & 0xF8 for i in range(256))   # 미세한 색 차이는 무시


class Signature:
    """그림 한 장의 지문. cells[칸][줄] = 그 자리 픽셀들의 해시."""

    __slots__ = ("height", "cells", "marks")

    def __init__(self, height, cells):
        self.height = height
        self.cells = cells
        # 바로 윗줄과 달라지는 줄만 단서가 된다 (민무늬 배경은 어디에나 맞는다)
        self.marks = [[r for r in range(1, height) if col[r] != col[r - 1]]
                      for col in cells]


def signature(image: QImage) -> Signature:
    if image.isNull():
        return Signature(0, [])
    img = image.convertToFormat(QImage.Format_RGB32)
    width, height, bpl = img.width(), img.height(), img.bytesPerLine()
    data = bytes(img.constBits()).translate(_QUANT_TABLE)
    count = max(1, min(width, max(MIN_CELLS,
                                  min(MAX_CELLS, width // CELL_WIDTH))))
    cells = []
    for c in range(count):
        start = width * c // count * 4
        end = width * (c + 1) // count * 4
        cells.append([hash(data[o + start:o + end])
                      for o in range(0, bpl * height, bpl)])
    return Signature(height, cells)


def similarity(a: Signature, b: Signature) -> float:
    """두 장이 제자리에서 얼마나 같은지 (0~1). 화면이 멈췄는지 볼 때 쓴다.

    무늬가 있는 자리만 센다. 배경까지 세면 글자가 드문 화면에서는
    아직 움직이는 중인데도 멈춘 것처럼 보인다.
    """
    if a.height != b.height or len(a.cells) != len(b.cells):
        return 0.0
    total = hit = 0
    for ca, cb, ma, mb in zip(a.cells, b.cells, a.marks, b.marks):
        for marks in (ma, mb):
            total += len(marks)
            for r in marks:
                if ca[r] == cb[r]:
                    hit += 1
    if total:
        return hit / float(total)
    return 1.0 if a.cells == b.cells else 0.0


def still_except_motion(prev, first, second):
    """굴리지 않고 연달아 찍은 두 장(first, second)에서 저절로 바뀌는 자리
    (광고·동영상)를 빼면 prev 와 같은 화면인지. 바닥에 닿았는지 볼 때 쓴다."""
    if not prev.height == first.height == second.height:
        return False
    total = hit = 0
    for cp, ca, cb, marks in zip(prev.cells, first.cells, second.cells,
                                 second.marks):
        for r in marks:
            if ca[r] == cb[r]:
                total += 1
                hit += cp[r] == cb[r]
    return total >= MIN_EVIDENCE and hit >= total * SAME_RATIO


def _vote(prev, cur, cap):
    """칸마다 같은 무늬를 찾아 이동폭에 투표한다. 흔한 무늬는 뺀다."""
    votes = {}
    for cp, cc, mp, mc in zip(prev.cells, cur.cells, prev.marks, cur.marks):
        where = {}
        for r in mp:
            where.setdefault(cp[r], []).append(r)
        for r in mc:
            spots = where.get(cc[r])
            if not spots or len(spots) > cap:
                continue
            weight = 1.0 / len(spots)
            for p in spots:
                votes[p - r] = votes.get(p - r, 0.0) + weight
    votes.pop(0, None)
    return votes


def _evaluate(prev, cur, shift):
    """shift 만큼 내려갔다고 볼 때 (맞는 칸, 안 맞는 칸, 전체 칸, 종류)."""
    height = cur.height
    good = bad = total = 0
    seen = set()
    for cp, cc, marks in zip(prev.cells, cur.cells, cur.marks):
        for r in marks:
            p = r + shift
            if not 0 <= p < height:
                continue
            total += 1
            value = cc[r]
            moved = cp[p] == value
            if cp[r] == value:
                continue              # 제자리인 칸은 이동의 증거도 반증도 아니다
            if moved:
                good += 1
                if len(seen) < MIN_VARIETY:
                    seen.add(value)
            else:
                bad += 1
    return good, bad, total, len(seen)


def _fits_exactly(prev, cur, shift):
    """겹치는 자리가 (민무늬까지 포함해) 거의 전부 같은지."""
    rows = cur.height - shift
    if shift <= 0 or rows < MIN_OVERLAP_ROWS:
        return False
    miss = sum(1 for cp, cc in zip(prev.cells, cur.cells)
               for r in range(rows) if cp[r + shift] != cc[r])
    return miss <= rows * len(cur.cells) * 0.002


def find_shift(prev, cur, hint=None):
    """prev 대비 cur 가 내려간 픽셀. 위로 올라갔으면 음수, 그대로면 0,
    알 수 없으면 None. hint 는 이만큼 내려갔으리라는 짐작이다."""
    height = cur.height
    if height != prev.height or len(cur.cells) != len(prev.cells):
        return None
    still = similarity(prev, cur)
    if still >= 0.9999:
        return 0
    limit = height - max(MIN_OVERLAP_ROWS, int(height * MIN_OVERLAP_RATIO))
    votes = _vote(prev, cur, 4)
    if sum(votes.values()) < MIN_EVIDENCE:
        votes = _vote(prev, cur, 40)       # 같은 모양이 반복되는 화면
    ranked = sorted((s for s in votes if abs(s) <= limit),
                    key=lambda s: -votes[s])[:CANDIDATES]
    if hint and 0 < hint <= limit and hint not in ranked:
        ranked.append(hint)
    found = []
    for shift in ranked:
        good, bad, total, variety = _evaluate(prev, cur, shift)
        if good < MIN_EVIDENCE or variety < MIN_VARIETY or \
                good < total * MIN_EVIDENCE_RATIO:
            continue
        agree = good / float(good + bad)
        if agree >= MIN_AGREE:
            found.append((good - bad, agree, shift))
    if found:
        best = max(found)
        if hint:
            # 똑같은 모양이 반복되면 여러 폭이 다 맞는다 — 짐작에 가까운 쪽
            equal = [f for f in found if f[1] >= max(0.98, best[1] - 0.005)]
            if len(equal) > 1:
                best = min(equal, key=lambda f: abs(f[2] - hint))
        return best[2]
    if still >= SAME_RATIO:
        return 0
    # 겹친 부분이 전부 여백이라 단서가 없을 때 — 짐작한 폭이 들어맞으면 믿는다
    if hint and _fits_exactly(prev, cur, hint):
        return hint
    return None


def _fixed_bands(prev, cur, shift):
    """스크롤을 따라오지 않은 위/아래 띠의 높이 (고정 메뉴바·쿠키 안내).

    shift 만큼 내려갔다면 새 장의 r 번째 줄은 앞 장의 r + shift 번째 줄과
    같아야 한다. 그렇지 않은 줄은 고정 띠다. 옆 메뉴가 끼어들지 않게
    실제로 움직인 칸들만 본다.
    """
    height = cur.height
    moving = []
    for cp, cc, marks in zip(prev.cells, cur.cells, cur.marks):
        good = bad = 0
        for r in marks:
            if r + shift < height and cp[r] != cc[r]:
                if cp[r + shift] == cc[r]:
                    good += 1
                else:
                    bad += 1
        if good > 8 and good > bad * 2:
            moving.append((cp, cc))
    if not moving:
        return 0, 0

    limit = min(height // 2, height - shift)

    def scan(pairs_at):
        last = run = 0
        for i in range(limit):
            if any(a != b for a, b in pairs_at(i)):
                last, run = i + 1, 0
            else:
                run += 1
                if run >= 24:         # 한참 맞으면 거기부터는 내용이다
                    break
        return last if last >= 3 else 0

    top = scan(lambda i: ((cc[i], cp[i + shift]) for cp, cc in moving))
    end = height - 1
    bottom = scan(lambda i: ((cp[end - i], cc[end - i - shift])
                             for cp, cc in moving))
    return top, bottom


def compose(frames, shifts, top=0, bottom=0) -> QImage:
    """frames[0] 을 기준으로 shifts 만큼씩 내려 이어붙인다."""
    if not frames:
        return QImage()
    if len(frames) == 1:
        return frames[0]
    width, height = frames[0].width(), frames[0].height()
    total = min(height + sum(shifts), MAX_HEIGHT)
    out = QImage(width, total, QImage.Format_RGB32)
    out.fill(Qt.white)
    painter = QPainter(out)
    painter.drawImage(0, 0, frames[0])
    y = 0
    for frame, shift in zip(frames[1:], shifts):
        y += shift
        # 고정된 위쪽 띠는 다시 그리지 않는다. 다만 앞 장의 내용이 끝나는
        # 곳보다 아래에서 시작하면 틈이 생기므로 그만큼은 양보한다.
        skip = max(0, min(top, height - bottom - shift))
        if y + skip >= total:
            break
        painter.drawImage(0, y + skip, frame, 0, skip, width,
                          min(height - skip, total - y - skip))
    painter.end()
    return out


class Stitcher:
    """한 장 찍을 때마다 바로 맞춰 보며 이어붙인다.

    맞지 않는 장은 붙이지 않고 그 자리에서 알려 주므로, 찍는 쪽이
    덜 굴려서 다시 찍을 수 있다.
    """

    FIRST, OK, SAME, BACK, FAIL = "first", "ok", "same", "back", "fail"

    def __init__(self):
        self.frames = []          # 이어붙이기에 쓰는 장들
        self.shifts = []          # frames[i+1] 이 frames[i] 보다 내려간 픽셀
        self.last = None          # 마지막으로 붙인 장의 지문
        self.top = 0              # 고정 띠 (위 / 아래)
        self.bottom = 0
        self.failures = 0

    def __len__(self):
        return len(self.frames)

    def usable_height(self):
        if not self.frames:
            return 0
        height = self.frames[-1].height()
        return max(height // 4, height - self.top - self.bottom)

    def total_height(self):
        if not self.frames:
            return 0
        return self.frames[0].height() + sum(self.shifts)

    def compare(self, image, sig=None, hint=None):
        """마지막 장과 비교만 한다. (상태, 이동폭, 지문)"""
        sig = sig if sig is not None else signature(image)
        if not self.frames:
            return self.FIRST, 0, sig
        shift = find_shift(self.last, sig, hint)
        if shift is None:
            return self.FAIL, None, sig
        if shift == 0:
            return self.SAME, 0, sig
        return (self.OK if shift > 0 else self.BACK), shift, sig

    def commit(self, image, status, shift, sig):
        """compare 결과를 받아들여 실제로 붙인다."""
        if status == self.OK:
            top, bottom = _fixed_bands(self.last, sig, shift)
            self.top = max(self.top, top)
            self.bottom = max(self.bottom, bottom)
            self.shifts.append(shift)
        elif status == self.FAIL:
            self.failures += 1
        if status in (self.FIRST, self.OK):
            self.frames.append(image)
            self.last = sig

    def add(self, image, sig=None, hint=None):
        """맞으면 붙이고 (상태, 이동폭) 을 돌려준다."""
        status, shift, sig = self.compare(image, sig, hint)
        self.commit(image, status, shift, sig)
        return status, shift

    def offset_of_last(self):
        return sum(self.shifts)

    def result(self):
        image = compose(self.frames, self.shifts, self.top, self.bottom)
        return image, {"frames": len(self.frames),
                       "shifts": list(self.shifts), "top": self.top,
                       "bottom": self.bottom, "failures": self.failures}


def stitch(frames):
    """캡처 목록을 이어붙인 이미지와 진단 정보를 돌려준다."""
    stitcher = Stitcher()
    for frame in frames:
        if frame is not None and not frame.isNull():
            stitcher.add(frame)
    return stitcher.result()
