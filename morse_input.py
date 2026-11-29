"""Morse alphabet, editor, and pinch state machine (independent of the camera)."""

from dataclasses import dataclass
from math import dist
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


def pinch_distances(points):
    """Use pixel coordinates so rectangular frames preserve physical proportions."""
    palm = dist(points[0], points[9])
    if palm < 1:
        return None
    return {tip: dist(points[4], points[tip]) / palm for tip in TIPS}


class PinchReader:
    def __init__(self, thresholds):
        self.thresholds = thresholds
        self.active = None
        self.started = float("-inf")
        self.cleared = False
        self.wait_open = False

    def update(self, distances, now):
        t = self.thresholds
        if distances is None:
            if self.active is not None:
                self.wait_open = True
            self.active = None
            return None
        if self.wait_open:
            if min(distances.values()) > t.release:
                self.wait_open = False
            return None
        if self.active is not None:
            released = distances[self.active] > t.release
            action = None
            if self.active == 20 and not self.cleared:
                if now - self.started > t.hold:
                    action = "clear"
                    self.cleared = True
                elif released:
                    action = "delete"
            if released:
                self.active = None
            return action
        tip = min(distances, key=distances.get)
        if distances[tip] < t.pinch and now - self.started >= t.cooldown:
            self.active = tip
            self.started = now
            self.cleared = False
            return {8: "dot", 12: "dash", 16: "confirm"}.get(tip)
        return None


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
