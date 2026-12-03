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
    release: float = 0.36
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
