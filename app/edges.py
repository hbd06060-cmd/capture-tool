# -*- coding: utf-8 -*-
"""화면 그림에서 경계선을 찾아낸다.

두 가지 용도로 쓴다.
  1. 마우스를 올린 자리를 감싸는 상자 찾기 (단위영역 인식)
  2. 드래그하는 테두리를 가까운 경계선에 착 붙이기 (흡착)

창 구조를 읽지 않고 화면에 보이는 그림만 보기 때문에
크롬이든 전자문서든 프로그램 종류를 가리지 않는다.

상자 찾는 법: 마우스 자리에서 시작해 무늬가 있는 줄을 한 줄씩 먹으며
넓힌다. 사방이 빈 바탕이 되면 물체 하나를 다 담은 것이다. 거기서 더
넓힐 때는 가장 가까운 이웃부터 더하고, 칸막이(색이 바뀌는 선)는 사방이
모두 막힐 때까지 넘지 않는다. 줄은 늘 처음부터 끝까지 전부 본다. 그래서
사진 속 윤곽에 걸리거나 서로 다른 물체의 변이 한 상자로 엮이지 않는다.
"""
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage, QPainter, QTransform

DIFF = 16            # 경계로 볼 밝기 차이
AGREE = 0.72         # 이 비율 이상의 표본에서 경계가 보여야 진짜 경계선
SAMPLES = 9          # 한 번 판정할 때 훑어볼 줄 수
SPREAD = 26          # 표본을 흩뿌리는 너비
SNAP_RANGE = 9       # 흡착이 걸리는 거리

# ---------------------------------------------------------- 상자 찾기
STEP = 5             # 밝기가 이만큼 다르면 '색이 바뀌었다'
MIN_SIDE = 20        # 이보다 작은 상자는 무시
WALL = 0.9           # 칸막이: 변에서 색이 바뀌는 최소 비율
WALL_HOLE = 6        # 칸막이가 이만큼 이어서 끊기면 칸막이가 아니다
CORNER = 14          # 둥근 모서리로 봐 줄 최대 길이
CORNER_MATCH = 10    # 모서리에서 만나는 두 바탕은 이만큼 안에서 같아야 한다
FILLED = 0.6         # 물체: 상자 안이 이만큼은 바탕과 달라야 한다
FRAMED = 0.9         # 또는 네 변이 이만큼은 테두리여야 한다
TEXT_GAP = 11        # 글자끼리 이만큼 안에 있으면 한 덩어리
CARD_GAP = 26        # 사진과 설명이 이만큼 안에 있으면 한 묶음
SCROLLBAR = 22       # 스크롤 막대의 최대 폭
BLOCK_GAP = 6        # 창을 덩어리로 가를 때 빈 줄의 최소 폭
CLIMB = 90           # 바깥으로 넓혀 볼 횟수
MAX_STEPS = 6        # 휠로 고를 수 있는 상자 수
UNEVEN = 5           # 바탕 밝기가 이만큼 들쭉날쭉하면 사진 위다
PLAIN = 0.7          # 세 가지 색이 이만큼을 넘으면 사진이 아니라 판이다
FRAME = 3            # 테두리 두께로 봐 줄 최대 길이
SPECK = 0.3          # 사진의 이만큼도 안 되는 상자는 사진 속 무늬로 본다
BIG_SHARE = 0.4      # 창의 이만큼을 넘는 상자는 '배경 판' 으로 본다
HUGE_RATIO = 0.92    # 창의 이만큼을 넘으면 창과 다를 바 없다
_NEAR = [bytes(range(max(0, v - STEP), min(255, v + STEP) + 1))
         for v in range(256)]          # 'v 와 같은 색' 으로 볼 밝기들
_MARK = bytes(1 if value >= STEP else 0 for value in range(256))


class _Plane:
    """모니터 한 대의 흑백 화면 자료."""

    __slots__ = ("geo", "data", "bpl", "w", "h", "color", "maps")

    def __init__(self, geo, image: QImage):
        self.geo = geo
        gray = image
        if gray.width() != geo.width() or gray.height() != geo.height():
            gray = gray.scaled(max(1, geo.width()), max(1, geo.height()),
                               Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.color = gray
        self.maps = None
        gray = gray.convertToFormat(QImage.Format_Grayscale8)
        self.w = gray.width()
        self.h = gray.height()
        self.bpl = gray.bytesPerLine()
        try:
            self.data = bytes(gray.constBits())
        except Exception:
            self.data = bytes(gray.bits())

    def at(self, x, y):
        return self.data[y * self.bpl + x]


class _Maps:
    """한 줄을 통째로 물어볼 수 있게 정리해 둔 화면 자료.

    점을 하나하나 보면 너무 느려서 한 줄씩 잘라 bytes 의 기능으로 센다.
    세로줄도 한 번에 자를 수 있게 90도 돌린 것을 하나씩 더 둔다.
    좌표는 모니터 왼쪽 위가 (0, 0) 이고, 상자는 (왼쪽, 위, 오른쪽, 아래)
    로 네 끝 점을 모두 포함한다. 변 번호도 이 순서(0~3)다.
    """

    def __init__(self, plane):
        self.w, self.h = plane.w, plane.h
        self.data, self.bpl = plane.data, plane.bpl
        color = plane.color.convertToFormat(QImage.Format_RGB32)
        turn = QTransform().rotate(90)
        gray = color.convertToFormat(QImage.Format_Grayscale8)
        self.data_v, self.bpl_v = _raw(gray.transformed(turn))
        across = self._difference(color, 1, 0)
        down = self._difference(color, 0, 1)
        self.known = {}        # 한 번 찾아 둔 빈 줄 묶음
        # [가로줄용, 세로줄용]
        self.along = [self._marks(across), self._marks(down.transformed(turn))]
        self.over = [self._marks(down), self._marks(across.transformed(turn))]

    @staticmethod
    def _difference(color, dx, dy):
        """왼쪽(또는 위) 점과의 색 차이."""
        out = QImage(color)
        painter = QPainter(out)
        painter.setCompositionMode(QPainter.CompositionMode_Difference)
        painter.drawImage(dx, dy, color)
        painter.end()
        return out.convertToFormat(QImage.Format_Grayscale8)

    @staticmethod
    def _marks(image):
        data, bpl = _raw(image)
        return data.translate(_MARK), bpl

    # ------------------------------------------------------ 한 줄 묻기
    def _line(self, upright, at, low, high):
        """한 줄의 밝기들. upright 면 세로줄 (아래에서 위로)."""
        if upright:
            base = at * self.bpl_v + self.h - 1
            return self.data_v[base - high:base - low + 1]
        base = at * self.bpl
        return self.data[base + low:base + high + 1]

    def _ground(self, upright, at, low, high):
        """줄 전체가 한 바탕이면 그 밝기, 무늬가 있으면 None.

        그림 압축이나 화면 배율 때문에 테두리 옆이 살짝 번지는 일이 있어
        한두 점 튀는 것은 봐 준다.
        """
        line = self._line(upright, at, low, high)
        size = len(line)
        value = sorted((line[size // 4], line[size // 2],
                        line[size * 3 // 4]))[1]
        if len(line.translate(None, _NEAR[value])) <= min(2, size * 0.015):
            return value
        # 은은하게 번지는 바탕은 이웃한 점끼리만 비슷하면 된다
        marks, bpl = self.along[upright]
        if upright:
            base = at * bpl + self.h - 1
            busy = marks.find(1, base - high, base - low)
        else:
            base = at * bpl
            busy = marks.find(1, base + low + 1, base + high + 1)
        return value if busy < 0 else None

    def _is_wall(self, upright, at, low, high):
        """at-1 과 at 사이가 끝에서 끝까지 이어진 칸막이인지."""
        if high - low < MIN_SIDE:
            return False
        trim = min(CORNER, (high - low) // 5)            # 둥근 모서리
        low, high = low + trim, high - trim
        marks, bpl = self.over[upright]
        if upright:
            base = at * bpl + self.h - 1
            start, stop = base - high, base - low + 1
        else:
            start, stop = at * bpl + low, at * bpl + high + 1
        return marks.count(1, start, stop) >= WALL * (stop - start) and \
            marks.find(bytes(WALL_HOLE), start, stop) < 0

    def _blocked(self, side, inner, low, high):
        """빈 바탕(inner 줄)에서 이 변 쪽으로 나가려는데 칸막이가 있는지."""
        upright = side in (0, 2)
        if not self._is_wall(upright, inner if side < 2 else inner + 1,
                             low, high):
            return False
        trim = min(CORNER, (high - low) // 5)
        return self._ground(upright, inner, low + trim, high - trim) is not None

    def _value(self, x, y):
        return self.data[y * self.bpl + x]

    # ------------------------------------------------------ 넓히기
    def _absorb(self, box, limit):
        """사방이 빈 바탕이 될 때까지 무늬 있는 줄을 먹는다."""
        box = list(box)
        good, side = 0, 0
        while good < 4:
            step = -1 if side < 2 else 1
            upright = side in (0, 2)
            low, high = (box[1], box[3]) if upright else (box[0], box[2])
            moved = False
            while box[side] != limit[side]:
                outer = box[side] + step
                if self._ground(upright, outer, low, high) is not None:
                    break
                if self._blocked(side, box[side], low, high):
                    break                    # 바탕 → 칸막이: 여기까지가 이 칸
                box[side] = outer
                moved = True
            good = 1 if moved else good + 1
            side = (side + 1) % 4
        return tuple(box)

    def _grow(self, box, limit, sides=(0, 1, 2, 3)):
        """가장 가까운 이웃까지 넓힌다. (새 상자, 거리)

        이웃이 하나도 없이 사방이 칸막이로 막혔으면 거리는 0 이고,
        새 상자는 그 칸이다.
        """
        box = list(box)
        open_sides = [side for side in sides if box[side] != limit[side]]
        spans = [(side in (0, 2),) + ((box[1], box[3]) if side in (0, 2)
                                      else (box[0], box[2]))
                 for side in range(4)]
        last = [self._ground(spans[side][0], box[side], *spans[side][1:])
                for side in range(4)]
        ends = list(box)
        away = 0
        while open_sides:
            away += 1
            for side in list(open_sides):
                step = -1 if side < 2 else 1
                upright, low, high = spans[side]
                at = box[side] + step * away
                ground = self._ground(upright, at, low, high)
                if ground is None:
                    if self._blocked(side, at - step, low, high):
                        open_sides.remove(side)
                        continue
                    grown = list(box)
                    grown[side] = at
                    return tuple(grown), away
                if last[side] is not None and \
                        abs(ground - last[side]) >= STEP:
                    open_sides.remove(side)
                    continue
                last[side] = ground
                ends[side] = at
                if at == limit[side]:
                    open_sides.remove(side)
        return tuple(ends), 0

    # ------------------------------------------------------ 상자 판정
    def _alone(self, box, limit):
        """빈 바탕에 둘러싸인 '한 덩어리' 인지."""
        l, t, r, b = box
        if min(r - l, b - t) < MIN_SIDE - 1:
            return False
        grounds = []
        for side in range(4):
            if box[side] == limit[side]:
                grounds.append(None)
                continue
            upright = side in (0, 2)
            low, high = (t, b) if upright else (l, r)
            ground = self._ground(upright, box[side] + (-1 if side < 2 else 1),
                                  low, high)
            if ground is None:
                return False
            grounds.append(ground)
        real = [ground for ground in grounds if ground is not None]
        if len(real) < 2 or not self._matched(box, grounds):
            return False
        return self._one_piece(box, real) and self._has_body(box, grounds)

    def _matched(self, box, grounds):
        """네 변이 같은 바탕 위에 있는지."""
        return not self._mismatched(box, grounds)

    def _mismatched(self, box, grounds):
        """모서리에서 만나는 바탕이 서로 다른 변들.

        있으면 어떤 변은 물체 끝에 닿았고 어떤 변은 아직 물체 안에 있는 것이다.
        """
        l, t, r, b = box
        odd = set()
        for across, x, far in ((0, l, l - 1), (2, r, r + 1)):
            for updown, y, beyond in ((1, t, t - 1), (3, b, b + 1)):
                if grounds[across] is not None and \
                        grounds[updown] is not None and \
                        abs(self._value(x, beyond) -
                            self._value(far, y)) > CORNER_MATCH:
                    odd.update((across, updown))
        return odd

    def _outside(self, box, limit):
        """네 변 바로 바깥의 바탕 밝기 (화면 끝·무늬면 None)."""
        l, t, r, b = box
        return [None if box[side] == limit[side] else
                self._ground(side in (0, 2),
                             box[side] + (-1 if side < 2 else 1),
                             *((t, b) if side in (0, 2) else (l, r)))
                for side in range(4)]

    def _gaps(self, box, limit):
        """끝까지 이어진 칸막이가 아닌 변들. 하나도 없으면 온전한 '칸' 이다."""
        l, t, r, b = box
        gaps = []
        for side in range(4):
            if box[side] == limit[side]:
                continue
            upright = side in (0, 2)
            low, high = (t, b) if upright else (l, r)
            seam = box[side] if side < 2 else box[side] + 1
            if not self._is_wall(upright, seam, low, high):
                gaps.append(side)
        return gaps

    def _one_piece(self, box, grounds):
        """바깥 바탕이 상자를 가로지르지 않는지. 가로지르면 여럿이다."""
        l, t, r, b = box
        low, high = min(grounds), max(grounds)

        def leaks(x, y, far_x, far_y):
            """이 자리에서 안쪽과 바깥쪽이 같은 색으로 이어지는지."""
            value = self._value(x, y)
            if 0 <= far_x < self.w and 0 <= far_y < self.h:
                return abs(value - self._value(far_x, far_y)) < STEP
            return low - CORNER_MATCH * 2 < value < high + CORNER_MATCH * 2

        def crossed(upright, at, first, last, value):
            ground = self._ground(upright, at, first, last)
            return ground is not None and abs(ground - value) <= CORNER_MATCH

        # 가장자리 몇 줄은 테두리가 번진 것일 수 있어 보지 않는다
        for y in range(t + 4, b - 3):
            if leaks(l, y, l - 1, y) and leaks(r, y, r + 1, y) and \
                    crossed(False, y, l, r, self._value(l, y)):
                return False
        for x in range(l + 4, r - 3):
            if leaks(x, t, x, t - 1) and leaks(x, b, x, b + 1) and \
                    crossed(True, x, t, b, self._value(x, t)):
                return False
        return True

    def _framed(self, box, limit):
        """어떤 변은 얇은 테두리를 넘었고 어떤 변은 못 넘었으면 마저 넘긴다."""
        grounds = self._outside(box, limit)
        late = [side for side in range(4)
                if grounds[side] is None and box[side] != limit[side]]
        if not late or len(late) == 4:
            return None
        out = list(box)
        for side in late:
            out[side] += -FRAME if side < 2 else FRAME
            if (limit[side] - out[side]) * (-1 if side < 2 else 1) < 0:
                return None
        for side in late:                    # 넘긴 뒤 빈 줄은 도로 걷어 낸다
            upright = side in (0, 2)
            step = 1 if side < 2 else -1
            while out[side] != box[side] and self._ground(
                    upright, out[side],
                    *((out[1], out[3]) if upright else (out[0], out[2]))) \
                    is not None:
                out[side] += step
        out = tuple(out)
        return out if out != box and self._alone(out, limit) else None

    def _piece(self, box, x, y, limit):
        """box 를 가로지르는 빈 줄을 따라 잘라, (x, y) 가 든 조각을 준다."""
        whole = box
        for _ in range(4):
            before = box
            for upright in (False, True):
                near, far = (0, 2) if upright else (1, 3)     # 자를 변
                low, high = (box[1], box[3]) if upright else (box[0], box[2])
                spot = x if upright else y
                cut = list(box)
                for side, step in ((near, -1), (far, 1)):
                    at = spot
                    while (box[side] - at) * step >= 0:
                        if self._passes(upright, at, low, high):
                            cut[side] = at - step
                            break
                        at += step
                if cut[near] >= cut[far]:
                    return None              # 마우스가 빈 줄 위에 있다
                box = tuple(cut)
            if box == before:
                break
        return box if box != whole else None

    def _passes(self, upright, at, low, high):
        """이 줄이 바깥 바탕에서 바탕으로 그대로 지나가는 빈 줄인지."""
        ends = [(at, low), (at, high)] if upright else [(low, at), (high, at)]
        outs = [(at, low - 1), (at, high + 1)] if upright else \
            [(low - 1, at), (high + 1, at)]
        first, last = (self._value(*end) for end in ends)
        if abs(first - last) > CORNER_MATCH:
            return False
        for value, (ox, oy) in zip((first, last), outs):
            if 0 <= ox < self.w and 0 <= oy < self.h and \
                    abs(value - self._value(ox, oy)) >= STEP:
                return False
        ground = self._ground(upright, at, low, high)
        return ground is not None and abs(ground - first) <= CORNER_MATCH

    def _has_body(self, box, grounds):
        """속이 찼거나 테두리가 있는지. 글자 한 자 같은 것을 걸러 낸다."""
        l, t, r, b = box
        ground = next(value for value in grounds if value is not None)
        near = _NEAR[ground]
        rows = range(t, b + 1, max(1, (b - t) // 24))
        width = r - l + 1
        body = sum(len(self._line(False, y, l, r).translate(None, near))
                   for y in rows)
        if body >= FILLED * width * len(rows):
            return True
        # 테두리만 있는 것 (알약 모양 버튼도). 둥근 모서리 몫은 빼고 본다
        trim = min(r - l, b - t) // 2
        drawn = 0
        for side in range(4):
            upright = side in (0, 2)
            low, high = (t, b) if upright else (l, r)
            if grounds[side] is None or high - low - trim * 2 < 5:
                continue
            line = self._line(upright, box[side], low + trim, high - trim)
            if len(line.translate(None, _NEAR[grounds[side]])) < \
                    FRAMED * len(line):
                return False
            drawn += 1
        return drawn > 0

    def _plainness(self, box):
        """가장 흔한 세 밝기가 차지하는 비율. 사진은 낮고 판은 높다."""
        l, t, r, b = box
        counts = {}
        total = 0
        for y in range(t + 2, b - 1, max(1, (b - t) // 14)):
            for value in self._line(False, y, l, r)[2:-2:max(1, (r - l) // 20)]:
                counts[value] = counts.get(value, 0) + 1
                total += 1
        if not total:
            return 1.0
        share = 0
        for _ in range(3):                   # 화면 부품은 몇 가지 색뿐이다
            if not counts:
                break
            top = max(counts, key=counts.get)
            share += sum(counts.pop(top + near, 0) for near in range(-2, 3))
        return share / float(total)

    # ------------------------------------------------------ 묶음
    def _card(self, box, limit):
        """사진과 그 옆(또는 아래)의 설명을 한 묶음으로."""
        best = None
        for sides, fixed in (((0, 2), (1, 3)), ((1, 3), (0, 2))):
            wide = list(box)
            states = []                      # 조각을 하나 더할 때마다의 모습
            turn, good = 0, 0
            while good < 2:
                side = sides[turn % 2]
                step = -1 if side < 2 else 1
                upright = side in (0, 2)
                low, high = (box[1], box[3]) if upright else (box[0], box[2])
                good += 1
                for away in range(1, CARD_GAP + 1):
                    at = wide[side] + step * away
                    if at < 0 or (limit[side] - at) * step < 0:
                        break
                    if self._ground(upright, at, low, high) is None:
                        if away > 2 and tuple(wide) != box:
                            states.append(tuple(wide))
                        wide[side] = at
                        good = 0
                        break
                turn += 1
            states.append(tuple(wide))
            for wide in reversed(states[-12:]):      # 가장 넓은 것부터
                if wide == box or any(self._is_picture(part)
                                      for part in _rest(box, wide)):
                    continue                 # 설명이 아니라 옆 사진이다
                if self._absorb(wide, limit) != wide or \
                        not self._matched(wide, self._outside(wide, limit)):
                    continue                 # 옆 묶음과 겹치거나 판을 넘었다
                if best is None or _size(wide) < _size(best):
                    best = wide
                break
        return best

    def _blocks(self, x, y, limit):
        """창을 큰 빈 줄부터 갈라 내려가며 마우스가 든 덩어리를 모은다.

        '오른쪽 추천 목록' 처럼 테두리는 없지만 눈에는 한 덩어리인 것들이다.
        """
        found = []
        box = limit
        for _ in range(MAX_STEPS):
            rows, cols = self._runs(False, box), self._runs(True, box)
            widest = max((end - start + 1 for start, end in rows + cols),
                         default=0)
            if widest < BLOCK_GAP:
                break
            by_col = any(end - start + 1 == widest for start, end in cols)
            near, far = (0, 2) if by_col else (1, 3)
            spot = x if by_col else y
            cut = list(box)
            for start, end in cols if by_col else rows:
                if end - start + 1 < max(BLOCK_GAP, widest * 0.6):
                    continue
                if start <= spot <= end:
                    return found
                if end < spot:
                    cut[near] = max(cut[near], end + 1)
                else:
                    cut[far] = min(cut[far], start - 1)
            box = tuple(cut)
            trimmed = self._trim(box)
            if trimmed is None or not _holds(trimmed, x, y):
                break
            box = trimmed
            if self._matched(box, self._outside(box, limit)):
                found.append(box)            # 아니면 어떤 판의 토막이다
        return found

    def _without_scrollbar(self, limit):
        """오른쪽 끝 스크롤 막대를 뺀 범위. 막대가 빈 줄을 다 끊어 놓는다."""
        key = ("bar", limit)
        if key not in self.known:
            marks, bpl = self.along[True]
            edge = limit[2]
            most = max(12, (limit[3] - limit[1]) // 20)
            for x in range(limit[2], max(limit[0], limit[2] - SCROLLBAR), -1):
                base = x * bpl + self.h - 1
                if marks.count(1, base - limit[3], base - limit[1] + 1) > most:
                    break                    # 내용이 시작됐다
                if self._ground(True, x, limit[1], limit[3]) is None:
                    edge = x - 1
            self.known[key] = (limit[0], limit[1], edge, limit[3])
        return self.known[key]

    def _runs(self, upright, box):
        """box 를 가로지르는 빈 줄 묶음들 [(처음, 끝)] (양 끝 여백 제외)."""
        key = (upright, box)
        if key in self.known:
            return self.known[key]
        low, high = (box[1], box[3]) if upright else (box[0], box[2])
        first, last = (box[0], box[2]) if upright else (box[1], box[3])
        runs, start = [], None
        for at in range(first, last + 1):
            if self._ground(upright, at, low, high) is not None:
                if start is None:
                    start = at
            elif start is not None:
                runs.append((start, at - 1))
                start = None
        if start is not None:
            runs.append((start, last))
        if len(self.known) > 400:
            self.known.clear()
        self.known[key] = runs
        return runs

    # ------------------------------------------------------ 모두 모으기
    def boxes(self, x, y, limit):
        """(x, y) 를 감싸는 상자들을 작은 것부터. (목록, 기본 번호)"""
        inner = self._without_scrollbar(limit)
        if x <= inner[2]:
            limit = inner
        whole = _size(limit)
        found = []             # 물체와 칸
        cell = None            # 마지막으로 찾은 칸 (테두리 안쪽)
        near = True            # 아직 마우스 곁의 글자를 모으는 중인지
        text = None            # 글자 덩어리 (아직 물체가 아닌 것)
        box = self._absorb((x, y, x, y), limit)
        floor = self._value(x, y)     # 마우스가 놓인 바탕의 밝기
        for _ in range(CLIMB):
            if _size(box) >= whole * HUGE_RATIO or len(found) >= MAX_STEPS:
                break
            box = self._framed(box, limit) or box
            if self._alone(box, limit):
                if found and found[-1] == cell and _alike(cell, box):
                    found.pop()              # 테두리 안쪽보다 테두리까지가 낫다
                _add(found, box)
            elif not found:
                # 이웃까지 한꺼번에 담겼으면 마우스가 있는 조각만 떼어 낸다
                piece = self._piece(box, x, y, limit)
                if piece is not None and self._alone(piece, limit):
                    _add(found, piece)
            grounds = self._outside(box, limit)
            odd = self._mismatched(box, grounds)
            if odd:
                # 아직 물체 안에 있는 변(바탕이 처음과 같은 쪽)부터 넓힌다
                moved = None
                for side in sorted(odd, key=lambda s: abs(grounds[s] - floor)):
                    bigger, away = self._grow(box, limit, (side,))
                    if away:                 # 0 이면 그쪽엔 아무것도 없다
                        moved = self._absorb(bigger, limit)
                        break
                if moved is not None:
                    box = moved
                    continue
            elif not odd and min(box[2] - box[0], box[3] - box[1]) >= 3:
                real = [value for value in grounds if value is not None]
                floor = sum(real) / len(real) if real else floor
            bigger, away = self._grow(box, limit)
            if near and (away == 0 or away > TEXT_GAP):
                # 여기까지가 마우스 곁의 글자 덩어리다. 빈 곳에서 시작했으면
                # 멀리 있는 것들을 엮지 않고 비워 둔다
                near = False
                if not found and self._has_content(box, limit):
                    text = box
            if away == 0:
                wider = self._absorb(bigger, limit)
                if wider != bigger:              # 넓혀 보니 막힌 게 아니었다
                    box = wider
                    continue
                gaps = self._gaps(bigger, limit)
                if not gaps and sum(end != edge for end, edge in
                                                zip(bigger, limit)) >= 2:
                    core = self._trim(bigger)
                    if core is not None and core != bigger and \
                            _holds(core, x, y) and self._alone(core, limit):
                        _add(found, core)
                    _add(found, bigger)
                    cell = found[-1]
                # 칸이면 사방으로, 아니면 덜 막힌 쪽으로만 넘어간다
                bigger = tuple(
                    end + (-1 if side < 2 else 1)
                    if end != limit[side] and (not gaps or side in gaps)
                    else end for side, end in enumerate(bigger))
            box = self._absorb(bigger, limit)

        chain = []
        for box in ([text] if text else []) + found:
            if _size(box) < whole * HUGE_RATIO and \
                    (not chain or _size(box) > _size(chain[-1]) * 1.04):
                chain.append(box)
        if not chain:
            return [], 0
        index = self._best(chain, text, whole)
        card = self._card(chain[index], limit) \
            if self._is_picture(chain[index]) else None
        wider = [card] if card is not None else []
        wider += self._blocks(x, y, limit)
        for box in sorted(wider, key=_size):
            place = sum(_size(other) < _size(box) for other in chain)
            if index < place and _size(box) < whole * HUGE_RATIO and \
                    _inside(chain[place - 1], box) and \
                    not _alike(chain[place - 1], box) and \
                    (place == len(chain) or
                     _inside(box, chain[place]) and
                     not _alike(box, chain[place])):
                chain.insert(place, box)
        return chain, index

    def _on_picture(self, box):
        """상자 둘레의 바탕이 고르지 않은지. 화면 부품의 바탕은 한 색이다."""
        # 바로 옆 줄은 화면 배율 때문에 번져 있을 수 있어 조금 떨어져서 본다
        l, t, r, b = (box[0] - 3, box[1] - 3, box[2] + 3, box[3] + 3)
        if l < 0 or t < 0 or r >= self.w or b >= self.h:
            return False
        around = sorted(b"".join((
            self._line(False, t, l, r), self._line(False, b, l, r),
            self._line(True, l, t, b), self._line(True, r, t, b))))
        tenth = len(around) // 10
        return around[-1 - tenth] - around[tenth] >= UNEVEN

    def _parted(self, inner, outer):
        """outer 안에서 빈 줄 너머에 inner 말고 다른 것이 또 있는지."""
        for side in range(4):
            upright = side in (0, 2)
            low, high = (outer[1], outer[3]) if upright else \
                (outer[0], outer[2])
            step = -1 if side < 2 else 1
            blank = False
            for at in range(inner[side] + step, outer[side], step):
                if self._ground(upright, at, low, high) is None:
                    if blank:
                        return True
                elif not blank:
                    # 사진 속 밋밋한 줄 말고, 정말 한 색인 줄만 빈 줄로 친다
                    line = self._line(upright, at, low, high)
                    blank = max(line) - min(line) <= 2
        return False

    def _trim(self, box):
        """가장자리의 빈 줄을 걷어 낸 상자. 속이 비었으면 None."""
        box = list(box)
        for side in (1, 3, 0, 2):
            upright = side in (0, 2)
            step = 1 if side < 2 else -1
            low, high = (box[1], box[3]) if upright else (box[0], box[2])
            while box[side] != box[side ^ 2] and \
                    self._ground(upright, box[side], low, high) is not None:
                box[side] += step
            if box[side] == box[side ^ 2]:
                return None
        return tuple(box)

    def _is_picture(self, box):
        return min(box[2] - box[0], box[3] - box[1]) >= MIN_SIDE * 2 and \
            self._plainness(box) < PLAIN

    def _best(self, chain, text, whole):
        """기본으로 고를 것. 사진 속 작은 무늬보다 사진을 고른다."""
        index = 0
        if chain[0] == text and len(chain) > 1 and \
                _size(chain[1]) <= whole * BIG_SHARE:
            index = 1
        for outer in range(index + 1, len(chain)):
            if _size(chain[outer]) > whole * BIG_SHARE:
                break
            if _size(chain[index]) < _size(chain[outer]) * SPECK and \
                    (self._is_picture(chain[outer]) or
                     self._on_picture(chain[index])) and \
                    not self._parted(chain[index], chain[outer]):
                return outer
        return index

    def _has_content(self, box, limit):
        if min(box[2] - box[0], box[3] - box[1]) < 5:
            return False
        grounds = self._outside(box, limit)
        real = [ground for ground in grounds if ground is not None]
        return bool(real) and max(real) - min(real) <= CORNER_MATCH and \
            self._matched(box, grounds)


def _raw(image):
    return bytes(image.constBits()), image.bytesPerLine()


def _size(box):
    return (box[2] - box[0] + 1) * (box[3] - box[1] + 1)


def _rest(small, big):
    """big 에서 small 을 뺀 나머지 (한 방향으로 늘린 경우의 앞뒤 조각)."""
    parts = []
    if big[0] < small[0]:
        parts.append((big[0], big[1], small[0] - 1, big[3]))
    if big[2] > small[2]:
        parts.append((small[2] + 1, big[1], big[2], big[3]))
    if big[1] < small[1]:
        parts.append((big[0], big[1], big[2], small[1] - 1))
    if big[3] > small[3]:
        parts.append((big[0], small[3] + 1, big[2], big[3]))
    return parts


def _holds(box, x, y):
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _alike(one, other):
    return max(abs(a - b) for a, b in zip(one, other)) <= 6


def _add(found, box):
    """먼저 찾은 것과 몇 픽셀 차이뿐이면 (번진 그림자 등) 넣지 않는다."""
    if not found or not _alike(box, found[-1]):
        found.append(box)


def _inside(small, big):
    return small[0] >= big[0] and small[1] >= big[1] and \
        small[2] <= big[2] and small[3] <= big[3]


class ScreenEdges:
    """캡처해 둔 화면 전체에 대한 경계선 분석기."""

    def __init__(self, shot):
        self.planes = []
        for geo, image, _dpr in shot.shots:
            try:
                self.planes.append(_Plane(geo, image))
            except Exception:
                pass

    # -------------------------------------------------------------- 내부
    def _plane_at(self, point):
        for plane in self.planes:
            if plane.geo.contains(point):
                return plane
        return None

    @staticmethod
    def _samples(center, low, high, count=SAMPLES, spread=SPREAD):
        """center 주변에 표본 위치를 흩뿌린다 (화면 밖은 제외)."""
        if high - low <= 2:
            return []
        step = max(1, (spread * 2) // max(1, count - 1))
        out = []
        for index in range(count):
            value = center - spread + index * step
            if low <= value < high:
                out.append(value)
        return out or [max(low, min(center, high - 1))]

    def _column_score(self, plane, x, rows):
        """세로 경계선다움 — x 열에서 좌우 밝기가 튀는 표본의 비율."""
        if x <= plane.geo.x() or x >= plane.geo.x() + plane.w:
            return 0.0
        px = x - plane.geo.x()
        hit = 0
        for y in rows:
            py = y - plane.geo.y()
            base = py * plane.bpl
            if abs(plane.data[base + px] - plane.data[base + px - 1]) >= DIFF:
                hit += 1
        return hit / float(len(rows)) if rows else 0.0

    def _row_score(self, plane, y, cols):
        """가로 경계선다움."""
        if y <= plane.geo.y() or y >= plane.geo.y() + plane.h:
            return 0.0
        py = y - plane.geo.y()
        base = py * plane.bpl
        prev = base - plane.bpl
        hit = 0
        for x in cols:
            px = x - plane.geo.x()
            if abs(plane.data[base + px] - plane.data[prev + px]) >= DIFF:
                hit += 1
        return hit / float(len(cols)) if cols else 0.0

    # ------------------------------------------------- 1. 상자 자동 인식
    def boxes_at(self, point: QPoint, within=None):
        """point 를 감싸는 상자들을 작은 것부터. (목록, 기본으로 고를 번호)

        within 을 주면 그 사각형(보통 창) 밖으로는 나가지 않는다.
        """
        plane = self._plane_at(point)
        if plane is None:
            return [], 0
        if plane.maps is None:
            plane.maps = _Maps(plane)
        limit = plane.geo if within is None else within.intersected(plane.geo)
        if limit.width() < MIN_SIDE or limit.height() < MIN_SIDE or \
                not limit.contains(point):
            return [], 0
        dx, dy = plane.geo.x(), plane.geo.y()
        found, index = plane.maps.boxes(
            point.x() - dx, point.y() - dy,
            (limit.left() - dx, limit.top() - dy,
             limit.right() - dx, limit.bottom() - dy))
        return ([QRect(QPoint(l + dx, t + dy), QPoint(r + dx, b + dy))
                 for l, t, r, b in found], index)

    def box_at(self, point: QPoint, within=None):
        """기본으로 고를 상자 하나. 못 찾으면 None."""
        found, index = self.boxes_at(point, within)
        return found[index] if found else None

    # ---------------------------------------------------- 2. 테두리 흡착
    def snap_rect(self, rect: QRect, enabled=True) -> QRect:
        """선택 사각형의 네 변을 가까운 경계선에 붙인다."""
        if not enabled or rect.width() < 4 or rect.height() < 4:
            return rect
        plane = self._plane_at(rect.center())
        if plane is None:
            return rect
        geo = plane.geo
        rows = self._samples(rect.center().y(), max(geo.y() + 1, rect.top()),
                             min(geo.y() + plane.h - 1, rect.bottom()),
                             spread=max(6, rect.height() // 3))
        cols = self._samples(rect.center().x(), max(geo.x() + 1, rect.left()),
                             min(geo.x() + plane.w - 1, rect.right()),
                             spread=max(6, rect.width() // 3))
        if not rows or not cols:
            return rect

        left = self._best(lambda x: self._column_score(plane, x, rows),
                          rect.left(), geo.x() + 1, geo.x() + plane.w - 1)
        right = self._best(lambda x: self._column_score(plane, x, rows),
                           rect.right() + 1, geo.x() + 1,
                           geo.x() + plane.w - 1)
        top = self._best(lambda y: self._row_score(plane, y, cols),
                         rect.top(), geo.y() + 1, geo.y() + plane.h - 1)
        bottom = self._best(lambda y: self._row_score(plane, y, cols),
                            rect.bottom() + 1, geo.y() + 1,
                            geo.y() + plane.h - 1)
        new = QRect(QPoint(left if left is not None else rect.left(),
                           top if top is not None else rect.top()),
                    QPoint((right - 1) if right is not None else rect.right(),
                           (bottom - 1) if bottom is not None else rect.bottom()))
        if new.width() < 2 or new.height() < 2:
            return rect
        return new

    @staticmethod
    def _best(score, target, low, high):
        """target 근처에서 가장 뚜렷한 경계선 위치. 없으면 None."""
        best = None
        best_score = AGREE
        for offset in range(0, SNAP_RANGE + 1):
            for value in ({target - offset, target + offset}
                          if offset else {target}):
                if not (low <= value < high):
                    continue
                current = score(value)
                if current > best_score:
                    best_score = current
                    best = value
            if best is not None:
                return best          # 가까운 것을 우선한다
        return best
