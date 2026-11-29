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


COMMON_WORDS = """
the to and that have hello help here her he how home house hand happy hope hear
there this they then their these them time thank thanks today tomorrow together
you your yes year yesterday young we with what when where which who will want
would work world word water way well were was why write one only other out our
of on or over open once own people please play place point problem put person
be but by back because before best better big book both bring build can come
call could come count change child city close code day do down did does done
during each early easy end enough even ever every example eye family far fast
feel few find first follow food for form free friend from full game get give go
good great group grow had has head high hold hot hour idea if in into is it its
just keep kind know last late later learn leave left less let letter life light
like line list little live long look love low made make man many may me mean
meet might mind minute more morning most mother move much must my name near
need never new next nice night no north now number off often old online order
part pass past plan power pretty public question quick read ready real really
reason remember rest right room run said same say school second see seem send
sentence set several she short should show side since small so some something
sometimes soon sound space speak special stand start state stay still stop
story study such sure system take talk tell than thing think those though three
through too top touch town try turn two under understand until up upon us use
very wait walk warm watch week while white whole without woman wonder write
wrong yet yourself
""".upper().split()


class AutocompleteTrie:
    """Each path caches its first three longer words in dictionary priority order."""

    class Node:
        def __init__(self):
            self.children = {}
            self.matches = []

    def __init__(self, words=COMMON_WORDS):
        self.root = self.Node()
        for word in dict.fromkeys(word.upper() for word in words):
            node = self.root
            for ch in word:
                if node is not self.root and len(node.matches) < 3:
                    node.matches.append(word)
                if ch not in node.children:
                    node.children[ch] = self.Node()
                node = node.children[ch]

    def suggest(self, prefix):
        node = self.root
        for ch in prefix.upper():
            node = node.children.get(ch)
            if node is None:
                return ()
        return tuple(node.matches)


class PinchReader:
    def __init__(self, thresholds):
        self.thresholds = thresholds
        self.active = None
        self.started = float("-inf")
        self.cleared = False
        self.wait_open = False
        self.pending_symbol = False

    def update(self, distances, now, bent=TIPS, can_complete=False):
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
        # Delay a possible dot/dash until release when a word can be accepted.
        # This also recognises a chord when the fingers arrive on adjacent frames.
        if (can_complete and self.active in (None, 8, 12)
                and (self.active is not None or now - self.started >= t.cooldown)
                and all(i in bent and distances[i] < t.pinch for i in (8, 12))):
            self.active = None
            self.wait_open = True
            self.started = now
            return "complete"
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
                if self.active in (8, 12) and self.pending_symbol:
                    action = "dot" if self.active == 8 else "dash"
                self.active = None
            return action
        if not bent:
            return None
        tip = min(bent, key=distances.get)
        if distances[tip] < t.pinch and now - self.started >= t.cooldown:
            self.active = tip
            self.started = now
            self.cleared = False
            self.pending_symbol = can_complete and tip in (8, 12)
            if self.pending_symbol:
                return None
            return {8: "dot", 12: "dash", 16: "confirm"}.get(tip)
        return None


class Editor:
    def __init__(self):
        self.trie = AutocompleteTrie()
        self.message = ""
        self.current_morse = ""

    @property
    def suggestions(self):
        if self.current_morse:
            return ()
        return self.trie.suggest(self.message.rpartition(" ")[2])

    def apply(self, action):
        if action == "complete" and self.suggestions:
            word = self.suggestions[0]
            prefix = self.message.rpartition(" ")[2]
            self.message += word[len(prefix):] + " "
            return word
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
