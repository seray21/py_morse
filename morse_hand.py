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

from hand_tracker import HandTracker3D
from virtual_keyboard import VirtualKeyboard
from morse_input import CODES, LETTERS, TIPS, Editor, PinchReader, Thresholds, Warmup

W, H = 1120, 720
TITLE = "Morse Hand"
COLORS = {8: "#70baff", 12: "#ff995e", 16: "#ffda71", 20: "#ff83af"}
WHITE, MUTED, MINT = "#f4f8fc", "#adc2ce", "#75efd2"
BUTTONS = {
    "v": (766, 453, 946, 495), "m": (954, 453, 1099, 495),
    "c": (668, 543, 792, 583), "s": (802, 543, 948, 583), "r": (958, 543, 1080, 583),
}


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
        if sys.platform == "win32":
            filename = ("consolab" if bold else "consola") if mono else ("segoeuib" if bold else "segoeui")
            return ImageFont.truetype(filename + ".ttf", size)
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


FINGERS = {8: "Trỏ", 12: "Giữa", 16: "Áp út", 20: "Út"}


@lru_cache(maxsize=32)
def glass_surface(width, height):
    mask = Image.new("L", (width, height))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width-1, height-1), 19, fill=255)
    # A cool specular reflection fades diagonally across the frosted pane.
    y, x = np.ogrid[:height, :width]
    shine = np.exp(-((x/width + y/height*0.65 - 0.3)/0.34)**2)
    tint = np.stack([14 + 20*shine, 27 + 32*shine, 43 + 38*shine], axis=2)
    return mask, Image.fromarray(tint.astype(np.uint8))


class MorseHUD:
    def __init__(self):
        self.mini = False
        self.chart = True
        self.flash = ""
        self.flash_time = 0.0

    def toggle_mini(self):
        self.mini = not self.mini
        try:
            cv2.setWindowProperty(TITLE, cv2.WND_PROP_TOPMOST, int(self.mini))
            if cv2.getWindowProperty(TITLE, cv2.WND_PROP_TOPMOST) == int(self.mini):
                return
        except cv2.error:
            pass
        if sys.platform.startswith("linux") and os.getenv("DISPLAY"):
            if self._x11_topmost():
                return
        if self.mini:
            print("This desktop may require pinning Morse Hand via its window menu.", file=sys.stderr)

    def _x11_topmost(self):
        # Qt HighGUI on Linux has no TOPMOST setter; request the standard EWMH state.
        try:
            from Xlib import X, display, error, protocol
        except ImportError:
            return False
        connection = None
        try:
            connection = display.Display()
            root = connection.screen().root
            atom = connection.intern_atom
            clients = root.get_full_property(atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
            if clients is None:
                return False
            for xid in clients.value:
                window = connection.create_resource_object("window", xid)
                owner = window.get_full_property(atom("_NET_WM_PID"), X.AnyPropertyType)
                if owner and owner.value[0] == os.getpid() and window.get_wm_name() == TITLE:
                    event = protocol.event.ClientMessage(
                        window=window, client_type=atom("_NET_WM_STATE"),
                        data=(32, [int(self.mini), atom("_NET_WM_STATE_ABOVE"), 0, 1, 0]))
                    root.send_event(event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
                    connection.sync()
                    return True
        except (OSError, error.XError, error.DisplayError):
            pass
        finally:
            if connection:
                connection.close()
        return False

    def render(self, rgb, points, editor, reader, sound, keyboard, fps, now, warmup=None):
        if self.mini and warmup is None:
            # Render natively at 280×210 so that type stays legible.
            frame = cv2.resize(rgb, (280, 210), interpolation=cv2.INTER_AREA)
            canvas = Image.fromarray(cv2.convertScaleAbs(frame, alpha=0.35))
            d = ImageDraw.Draw(canvas)
            d.ellipse((15, 18, 25, 28), fill=MINT if points else COLORS[20])
            d.text((34, 23), "Right hand tracked" if points else "No hand detected",
                   anchor="lm", font=font(16), fill=WHITE)
            d.text((15, 107), tail(editor.current_morse or "…", font(29, True), 248),
                   anchor="lm", font=font(29, True), fill=MINT)
            d.text((16, 156), tail(editor.message, font(21), 248),
                   anchor="lm", font=font(21), fill=WHITE)
            return cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
        canvas = Image.fromarray(cv2.convertScaleAbs(rgb, alpha=0.6))
        d = ImageDraw.Draw(canvas, "RGBA")

        def label(x, y, value, size=16, color=WHITE, bold=False, mono=False, anchor="lm"):
            d.text((x, y), value, font=font(size, bold, mono), fill=color, anchor=anchor)

        small = cv2.resize(rgb, (W//8, H//8), interpolation=cv2.INTER_AREA)
        frost = Image.fromarray(cv2.resize(cv2.GaussianBlur(small, (7, 7), 0), (W, H)))

        def panel(box):
            left, top, right, bottom = box
            mask, tint = glass_surface(right-left, bottom-top)
            canvas.paste(Image.blend(frost.crop(box), tint, 0.76), (left, top), mask)
            d.rounded_rectangle(box, 19, outline=(200, 238, 255, 145))
            d.line((left+20, top+1, (left+right)//2, top+1), fill=(241, 255, 255, 175))

        if points:
            for a, b in mp.solutions.hands.HAND_CONNECTIONS:
                d.line((points[a], points[b]), fill=(250, 252, 255, 205), width=2)
            for tip in TIPS:
                x, y = points[tip]
                active = reader.active == tip
                uncertain = reader.ambiguous and tip in (8, 12)
                glow = 1.55 if active else 1.20 if uncertain or reader.candidate == tip else 1.0
                for radius, opacity in ((22, 42), (17, 67), (12, 130), (8, 255)):
                    r = radius * glow
                    d.ellipse((x-r, y-r, x+r, y+r), fill=COLORS[tip] + f"{opacity:02x}")
                r = 6 if active else 3
                d.ellipse((x-r, y-r, x+r, y+r), fill="white")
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

        if warmup:
            panel((20, 351, 754, 501))
            target = warmup.target
            prompt = "Mở bàn tay phải" if target is None else f"Chạm rồi nhả ngón {FINGERS[target].lower()} 3 lần"
            label(40, 376, "KHỞI ĐỘNG", 14, MINT, bold=True)
            label(730, 376, f"{max(0, 15-int(warmup.elapsed))} s   ·   [K] Bỏ qua", 14, MUTED, anchor="rm")
            label(40, 411, prompt, 25, bold=True)
            label(730, 411, f"Trỏ {warmup.counts[8]}   ·   Giữa {warmup.counts[12]}", 16, anchor="rm")
            if not points:
                feedback = "Đưa tay phải vào khung hình"
            elif reader.active:
                feedback = "Đang giữ · " + FINGERS[reader.active]
            elif reader.ambiguous:
                feedback = "Trỏ và giữa quá gần nhau · tách nhẹ hai ngón"
            elif reader.candidate:
                feedback = "Đang chạm · " + FINGERS[reader.candidate]
            elif now - reader.release_time < 0.65:
                feedback = "Đã nhả · " + FINGERS[reader.released]
            else:
                feedback = "Đang chờ chạm"
            label(40, 451, feedback, 18)
            d.rounded_rectangle((40, 480, 730, 485), 2, fill=(190, 223, 240, 80))
            d.line((40, 482, 40+690*min(1,warmup.elapsed/15), 482), fill=MINT, width=4)
        elif keyboard.error or reader.ambiguous:
            panel((20, 447, 754, 499))
            label(40, 473, tail(keyboard.error or "Tách nhẹ ngón trỏ và ngón giữa", font(16), 690), 16)

        panel((20, 509, 1100, 600))
        label(40, 533, "CURRENT LETTER", 14, MUTED, bold=True)
        label(40, 567, tail(editor.current_morse or "…", font(31, True, True), 280),
              31, MINT, True, True)
        label(350, 567, LETTERS.get(editor.current_morse, "—"), 29, bold=True)
        label(398, 567, "ring to confirm", 15, MUTED)
        for key, title, active in (("c", "[C] Chart", self.chart),
                                   ("s", "[S] Sound" if sound.player else "[S] No audio", sound.enabled),
                                   ("r", "[R] Reset", False),
                                   ("v", "[V] Keyboard " + ("ON" if keyboard.enabled else "OFF"), keyboard.enabled),
                                   ("m", "[M] Mini Mode", False)):
            box = BUTTONS[key]
            d.rounded_rectangle(box, 10, fill=(53, 96, 95, 190) if active else (66, 83, 94, 185))
            label((box[0]+box[2])/2, (box[1]+box[3])/2, title, 15, anchor="mm")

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
        self.warmup = Warmup()
        self.hud = MorseHUD()
        self.tracker = HandTracker3D()
        self.keyboard = VirtualKeyboard()
        self.echo = ""
        self.echo_until = 0.0
        self.sound = Sound()

    def control(self, key):
        if key == "k":
            if self.hud.mini:
                self.hud.toggle_mini()
            self.warmup = None if self.warmup else Warmup()
            self.reader = PinchReader(self.reader.thresholds)
            self.reader.wait_open = True
        elif key == "c":
            self.hud.chart = not self.hud.chart
        elif key == "s" and self.sound.player:
            self.sound.enabled = not self.sound.enabled
        elif key == "v":
            self.keyboard.toggle()
        elif key == "m" and self.warmup is None:
            self.hud.toggle_mini()
        elif key == "r":
            self.editor.apply("clear")
            self.reader.active = None
            self.reader.wait_open = True
            self.hud.flash = ""

    def click(self, event, x, y, flags, userdata):
        if self.hud.mini:
            if event == cv2.EVENT_LBUTTONDBLCLK:
                self.control("m")
            return
        if event == cv2.EVENT_LBUTTONDOWN:
            for key, (left, top, right, bottom) in BUTTONS.items():
                if left <= x <= right and top <= y <= bottom:
                    self.control(key)

    def process_hand(self, distances, bent, now):
        action = self.reader.update(distances, now, bent)
        if self.warmup:
            self.warmup.step(now, distances is not None, action)
            if self.warmup.elapsed >= 15:
                self.control("k")
        elif action:
            self.apply_gesture(action, now)

    def apply_gesture(self, action, now):
        previous_length = len(self.editor.message)
        notice = self.editor.apply(action)
        if notice:
            self.hud.flash, self.hud.flash_time = notice, now
        if self.keyboard.enabled and len(self.editor.message) > previous_length:
            added = self.editor.message[previous_length:]
            # HighGUI may receive our injected text when its own window has focus.
            self.keyboard.send(added)
            self.echo = added.lower()
            self.echo_until = time.monotonic() + 0.6
        self.sound.play(action)

    def is_output_echo(self, key):
        if time.monotonic() <= self.echo_until and key in self.echo:
            self.echo = self.echo.partition(key)[2]
            return True
        return False

    def run(self, device):
        camera = cv2.VideoCapture(device)
        try:
            if not camera.isOpened():
                raise RuntimeError(f"Không mở được webcam {device}. Kiểm tra quyền camera hoặc chọn --camera N.")
            if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
                raise RuntimeError("Cần phiên đồ họa để mở cửa sổ webcam.")
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            cv2.namedWindow(TITLE, cv2.WINDOW_AUTOSIZE | cv2.WINDOW_GUI_NORMAL)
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
                    points, distances, bent = self.tracker.read(result, W, H)
                    now = time.monotonic()
                    self.process_hand(distances, bent, now)
                    instant = 1/max(now-last, 1e-6)
                    fps = 0.9*fps + 0.1*instant if fps else instant
                    last = now
                    cv2.imshow(TITLE, self.hud.render(rgb, points, self.editor, self.reader, self.sound, self.keyboard, fps, now, self.warmup))
                    key = cv2.waitKey(1) & 255
                    if cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1:
                        break
                    key = chr(key).lower()
                    if not self.is_output_echo(key):
                        if key in ("q", "\x1b"):
                            break
                        self.control(key)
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
