"""Morse Hand — nhập mã Morse bằng webcam. Chạy python morse_hand.py --help."""

import argparse
import os
import sys
import time
from functools import lru_cache

import cv2
import mediapipe as mp
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from morse_input import CODES, LETTERS, TIPS, Editor, PinchReader, Thresholds, pinch_distances

W, H = 1120, 720
TITLE = "Morse Hand"
COLORS = {8: "#70baff", 12: "#ff995e", 16: "#ffda71", 20: "#ff83af"}
WHITE, MUTED, MINT = "#f4f8fc", "#adc2ce", "#75efd2"
BUTTONS = {"c": (668, 543, 792, 583), "s": (802, 543, 948, 583), "r": (958, 543, 1080, 583)}


class Sound:
    def __init__(self):
        self.enabled = False
        self.player = None
        try:
            import sounddevice as sd
            sd.check_output_settings(channels=1, samplerate=44100)
            self.player = sd
            self.enabled = True
        except (ImportError, OSError, ValueError, RuntimeError) as exc:
            print(f"Sound unavailable: {exc}", file=sys.stderr)
        self.tones = {}
        for action, seconds in (("dot", 0.1), ("dash", 0.3)):
            samples = int(44100 * seconds)
            t = np.arange(samples) / 44100
            envelope = np.clip(np.minimum(t, seconds - t) / 0.005, 0, 1)
            self.tones[action] = (0.18 * envelope * np.sin(2 * np.pi * 700 * t)).astype("float32")

    def play(self, action):
        if self.enabled and action in self.tones:
            try:
                self.player.play(self.tones[action], 44100, blocking=False)
            except (OSError, ValueError, RuntimeError) as exc:
                self.enabled = False
                self.player = None
                print(f"Sound unavailable: {exc}", file=sys.stderr)


@lru_cache(maxsize=56)
def font(size, bold=False, mono=False):
    family = "DejaVuSansMono" if mono else "DejaVuSans"
    try:
        return ImageFont.truetype(family + ("-Bold" if bold else "") + ".ttf", size)
    except OSError:
        return ImageFont.load_default(size=size)


def tail(text, face, width):
    # Chỉ cắt phần hiển thị. Editor giữ toàn bộ nội dung.
    suffix = text[-int(width):]
    if len(suffix) == len(text) and face.getlength(suffix) <= width:
        return suffix
    low, high = 0, len(suffix)
    while low < high:
        mid = (low + high) // 2
        if face.getlength("…" + suffix[mid:]) <= width:
            high = mid
        else:
            low = mid + 1
    return "…" + suffix[low:]


class HUD:
    def __init__(self):
        self.chart = True
        self.flash = ""
        self.flash_time = 0.0

    def render(self, rgb, points, editor, reader, sound, fps, now):
        canvas = Image.fromarray(cv2.convertScaleAbs(rgb, alpha=0.6))
        d = ImageDraw.Draw(canvas, "RGBA")

        def label(x, y, value, size=16, color=WHITE, bold=False, mono=False, anchor="lm"):
            d.text((x, y), value, font=font(size, bold, mono), fill=color, anchor=anchor)

        def panel(box):
            d.rounded_rectangle(box, 18, fill=(11, 25, 37, 214), outline=(211, 236, 247, 82))

        if points:
            for a, b in mp.solutions.hands.HAND_CONNECTIONS:
                d.line((points[a], points[b]), fill=(250, 252, 255, 205), width=2)
            for tip in TIPS:
                x, y = points[tip]
                if reader.active == tip:
                    for radius, alpha in ((25, 36), (17, 80)):
                        d.ellipse((x-radius, y-radius, x+radius, y+radius),
                                  fill=COLORS[tip] + f"{alpha:02x}")
                d.ellipse((x-6, y-6, x+6, y+6), fill=COLORS[tip], outline="white", width=2)
                if tip == 20 and reader.active == tip:
                    fraction = min(1, (now-reader.started)/reader.thresholds.hold)
                    box = (x-28, y-28, x+28, y+28)
                    d.arc(box, -90, 270, fill=(255, 255, 255, 70), width=4)
                    d.arc(box, -90, -90+360*fraction, fill=COLORS[20], width=5)

        panel((20, 20, 300, 240))
        label(40, 52, TITLE, 28, bold=True)
        d.ellipse((41, 82, 50, 91), fill="#64e7a3" if points else "#ff767e")
        label(60, 87, "Right hand tracked" if points else "No hand detected", 15, MUTED)
        for row, (tip, name, hint) in enumerate(zip(TIPS, ("Index", "Middle", "Ring", "Pinky"),
                                                     ("dot", "dash", "end / x2 space", "delete / hold clear"))):
            y = 123 + row*31
            label(40, y, name, 16, COLORS[tip], bold=True)
            label(114, y, hint, 15)

        matches = [(letter, code) for letter, code in CODES.items() if code.startswith(editor.current_morse)]
        rows = (len(matches)+2)//3
        panel((790, 20, 1100, 106+rows*26 if self.chart else 68))
        label(1080, 45, f"{fps:.0f} FPS", 15, MINT, mono=True, anchor="rm")
        if self.chart:
            label(810, 45, "Morse chart", 20, bold=True)
            label(810, 81, f"{len(matches)} matches", 15, MUTED)
            for i, (letter, code) in enumerate(matches):
                x, y = 810 + (i % 3)*96, 114 + (i//3)*26
                label(x, y, letter, 16, MINT if editor.current_morse else WHITE, bold=True)
                label(x+20, y, code, 15, MUTED, mono=True)

        panel((20, 509, 1100, 600))
        label(40, 533, "CURRENT LETTER", 14, MUTED, bold=True)
        label(40, 567, tail(editor.current_morse or "…", font(31, True, True), 280),
              31, MINT, True, True)
        label(350, 567, LETTERS.get(editor.current_morse, "—"), 29, bold=True)
        label(398, 567, "ring to confirm", 15, MUTED)
        for key, title, active in (("c", "[C] Chart", self.chart),
                                   ("s", "[S] Sound" if sound.player else "[S] No audio", sound.enabled),
                                   ("r", "[R] Reset", False)):
            box = BUTTONS[key]
            d.rounded_rectangle(box, 10, fill=(53, 96, 95, 190) if active else (66, 83, 94, 185))
            label((box[0]+box[2])/2, 563, title, 15, anchor="mm")

        panel((20, 610, 1100, 700))
        label(40, 634, "MESSAGE", 14, MUTED, bold=True)
        label(1080, 634, f"{len(editor.message)} chars", 15, MUTED, anchor="rm")
        shown = tail(editor.message, font(26), 1015)
        label(40, 669, shown, 26)
        if int(now*2) % 2 == 0:
            label(41+font(26).getlength(shown), 669, "|", 26, MINT)
        age = (now-self.flash_time)/0.8
        if self.flash and 0 <= age < 1:
            label(W/2, H/2, self.flash, int(48+18*age), (245, 255, 251, int(255*(1-age))),
                  bold=True, anchor="mm")
        return cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)


class MorseHand:
    def __init__(self, thresholds):
        self.editor = Editor()
        self.reader = PinchReader(thresholds)
        self.hud = HUD()
        self.sound = Sound()

    def control(self, key):
        if key == "c":
            self.hud.chart = not self.hud.chart
        elif key == "s" and self.sound.player:
            self.sound.enabled = not self.sound.enabled
        elif key == "r":
            self.editor.apply("clear")
            self.reader.active = None
            self.reader.wait_open = True
            self.hud.flash = ""

    def click(self, event, x, y, flags, userdata):
        if event == cv2.EVENT_LBUTTONDOWN:
            for key, (left, top, right, bottom) in BUTTONS.items():
                if left <= x <= right and top <= y <= bottom:
                    self.control(key)

    def run(self, device):
        camera = cv2.VideoCapture(device)
        try:
            if not camera.isOpened():
                raise RuntimeError(f"Không mở được webcam {device}. Kiểm tra quyền camera hoặc chọn --camera N.")
            if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
                raise RuntimeError("Cần phiên đồ họa để mở cửa sổ webcam.")
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            cv2.namedWindow(TITLE, cv2.WINDOW_AUTOSIZE)
            cv2.setMouseCallback(TITLE, self.click)
            last, fps = time.monotonic(), 0
            with mp.solutions.hands.Hands(max_num_hands=1, min_detection_confidence=0.75,
                                          min_tracking_confidence=0.75) as hands:
                while True:
                    ok, frame = camera.read()
                    if not ok:
                        raise RuntimeError("Webcam đã ngừng gửi khung hình.")
                    rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
                    height, width = rgb.shape[:2]
                    scale = min(width/W, height/H)
                    cw, ch = max(1, round(W*scale)), max(1, round(H*scale))
                    x, y = (width-cw)//2, (height-ch)//2
                    rgb = cv2.resize(rgb[y:y+ch, x:x+cw], (W, H))
                    result = hands.process(cv2.resize(rgb, (560, 360)))
                    points = None
                    if result.multi_hand_landmarks and result.multi_handedness[0].classification[0].label == "Right":
                        points = [(p.x*W, p.y*H) for p in result.multi_hand_landmarks[0].landmark]
                    now = time.monotonic()
                    action = self.reader.update(pinch_distances(points) if points else None, now)
                    if action:
                        notice = self.editor.apply(action)
                        if notice:
                            self.hud.flash, self.hud.flash_time = notice, now
                        self.sound.play(action)
                    instant = 1/max(now-last, 1e-6)
                    fps = 0.9*fps + 0.1*instant if fps else instant
                    last = now
                    cv2.imshow(TITLE, self.hud.render(rgb, points, self.editor, self.reader, self.sound, fps, now))
                    key = cv2.waitKey(1) & 255
                    if key in (27, ord("q"), ord("Q")) or cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1:
                        break
                    self.control(chr(key).lower())
        finally:
            camera.release()
            cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="Chỉ số webcam")
    parser.add_argument("--pinch", type=float, default=0.25, help="Ngưỡng bắt đầu chạm")
    parser.add_argument("--release", type=float, default=0.35, help="Ngưỡng nhả")
    args = parser.parse_args()
    try:
        thresholds = Thresholds(pinch=args.pinch, release=args.release)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        MorseHand(thresholds).run(args.camera)
    except (RuntimeError, cv2.error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
