"""Morse alphabet, editor, and pinch state machine (independent of the camera)."""

from dataclasses import dataclass
from string import ascii_uppercase

CODES = dict(zip(ascii_uppercase,
                 ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. "
                 "--- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..".split()))
LETTERS = {code: letter for letter, code in CODES.items()}
TIPS = (8, 12, 16, 20)


@dataclass(frozen=True)
class Thresholds:
    # Khoảng cách tính theo đơn vị lòng bàn tay (cổ tay 0 đến khớp 9).
    # Tăng pinch nếu khó chạm. Luôn đặt release lớn hơn pinch để tránh rung.
    pinch: float = 0.25
    release: float = 0.35
    cooldown: float = 0.25  # Thời gian tối thiểu giữa hai lần bắt đầu chạm.
    hold: float = 1.0       # Số giây giữ ngón út trước khi xóa toàn bộ.

    def __post_init__(self):
        if not (0 < self.pinch < self.release and self.cooldown >= 0 and self.hold > 0):
            raise ValueError("Require 0 < pinch < release, cooldown >= 0 and hold > 0")


class Warmup:
    """Count only tracked time. Exercise the live reader without editing text."""

    def __init__(self):
        self.elapsed = 0.0
        self.last = None
        self.counts = {8: 0, 12: 0}

    @property
    def target(self):
        if self.elapsed < 3:
            return None
        return 8 if self.elapsed < 9 else 12

    def step(self, now, tracked, action):
        if not tracked:
            self.last = None
            return
        if self.last is not None:
            self.elapsed += now - self.last
        self.last = now
        if (self.target, action) in ((8, "dot"), (12, "dash")):
            self.counts[self.target] += 1


class PinchReader:
    separation = 0.08  # Đơn vị chiều dài lòng bàn tay.
    settle = 0.055     # Cặp trỏ/giữa phải có cùng ứng viên trong 55 ms.

    def __init__(self, thresholds):
        self.thresholds = thresholds
        self.active = None
        self.candidate = None
        self.since = 0.0
        self.started = float("-inf")
        self.cleared = False
        self.wait_open = False
        self.ambiguous = False
        self.releasing_pair = False
        self.released = None
        self.release_time = float("-inf")

    def update(self, distances, now, bent=TIPS):
        t = self.thresholds
        self.ambiguous = False
        if distances is None:
            self.wait_open |= self.active is not None or self.candidate is not None
            self.active = self.candidate = None
            return None
        if self.wait_open:
            if min(distances.values()) > t.release:
                self.wait_open = False
            return None
        if self.active is not None:
            tip = self.active
            if distances[tip] > t.release:
                self.active = None
                self.released, self.release_time = tip, now
                self.releasing_pair = tip in (8, 12) and min(distances[8], distances[12]) <= t.release
                if tip == 20 and not self.cleared:
                    return "clear" if now - self.started > t.hold else "delete"
            elif tip == 20 and not self.cleared and now - self.started > t.hold:
                self.cleared = True
                return "clear"
            return None
        pair_gap = abs(distances[8] - distances[12])
        if self.releasing_pair and min(distances[8], distances[12]) > t.release:
            self.releasing_pair = False
        tip = min(bent, key=distances.get) if bent else None
        if tip is None or distances[tip] >= t.pinch:
            self.candidate = None
            return None
        if tip in (8, 12):
            other = 12 if tip == 8 else 8
            # Even a straight neighbouring finger can occlude the intended tip.
            self.ambiguous = distances[other] < t.release and (
                pair_gap < self.separation or distances[other] <= distances[tip])
            if self.releasing_pair or self.ambiguous:
                self.candidate = None
                return None
            if self.candidate != tip:
                self.candidate, self.since = tip, now
                return None
            if now - self.since < self.settle:
                return None
        if now - self.started < t.cooldown:
            return None
        self.active = tip
        self.candidate = None
        self.started = now
        self.cleared = False
        return {8: "dot", 12: "dash", 16: "confirm"}.get(tip)


class Editor:
    def __init__(self):
        self.message = ""
        self.current_morse = ""

    def apply(self, action):
        if action in ("dot", "dash"):
            self.current_morse += "." if action == "dot" else "-"
        elif action == "confirm":
            if not self.current_morse:
                self.message += " "
                return "SPACE"
            letter = LETTERS.get(self.current_morse)
            if letter is None:
                return "Invalid code"  # Giữ mã để có thể sửa bằng ngón út.
            self.message += letter
            self.current_morse = ""
            return letter
        elif action == "delete":
            if self.current_morse:
                self.current_morse = self.current_morse[:-1]
            else:
                self.message = self.message[:-1]
        elif action == "clear":
            self.message = self.current_morse = ""
