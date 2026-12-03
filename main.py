"""Morse Hand — nhập mã Morse bằng webcam."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import argparse
import os
import sys
import time

import cv2
import mediapipe as mp
import numpy as np

from per_finger_pinch_detector import FINGER_CONFIG, PerFingerPinchDetector
from hud import BUTTONS, H, TITLE, W, MorseHUD
from morse_input import Editor, Warmup
from virtual_keyboard import VirtualKeyboard


def open_camera(device):
    windows = sys.platform == "win32"
    camera = cv2.VideoCapture(device, cv2.CAP_DSHOW if windows else cv2.CAP_ANY)
    if not camera.isOpened():
        camera.release()
        raise RuntimeError(f"Không mở được webcam {device}. Kiểm tra quyền camera hoặc chọn --camera N.")
    if windows:
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    camera.set(cv2.CAP_PROP_FPS, 30)
    width = int(camera.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(camera.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = camera.get(cv2.CAP_PROP_FPS)
    print(f"{camera.getBackendName()}: {width}×{height}, driver reports {fps:g} FPS")
    return camera


def prepare_frame(frame):
    height, width = frame.shape[:2]
    scale = min(width/W, height/H)
    cw, ch = max(1, round(W*scale)), max(1, round(H*scale))
    x, y = (width-cw)//2, (height-ch)//2
    cropped = frame[y:y+ch, x:x+cw]
    if (cw, ch) != (W, H):
        cropped = cv2.resize(cropped, (W, H))
    return cv2.cvtColor(cv2.flip(cropped, 1), cv2.COLOR_BGR2RGB)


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


class MorseHand:
    def __init__(self, thresholds=None, config=FINGER_CONFIG):
        self.config = config
        self.editor = Editor()
        self.reader = PerFingerPinchDetector(thresholds, self.config)
        self.warmup = Warmup()
        self.hud = MorseHUD()
        self.keyboard = VirtualKeyboard()
        self.echo = ""
        self.echo_until = 0.0
        self.sound = Sound()

    def control(self, key):
        if key == "k":
            if self.hud.mini:
                self.hud.toggle_mini()
            self.warmup = None if self.warmup else Warmup()
            self.reader = PerFingerPinchDetector(self.reader.thresholds, self.config)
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
            self.reader = PerFingerPinchDetector(self.reader.thresholds, self.config)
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

    def process_hand(self, action, tracked, now):
        if self.warmup:
            self.warmup.step(now, tracked, action)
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
        camera = open_camera(device)
        try:
            if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
                raise RuntimeError("Cần phiên đồ họa để mở cửa sổ webcam.")
            cv2.namedWindow(TITLE, cv2.WINDOW_AUTOSIZE | cv2.WINDOW_GUI_NORMAL)
            cv2.setMouseCallback(TITLE, self.click)
            last, frames, fps = time.monotonic(), 0, 0.0
            with mp.solutions.hands.Hands(max_num_hands=1, model_complexity=0, min_detection_confidence=0.75,
                                          min_tracking_confidence=0.75) as hands, ThreadPoolExecutor(max_workers=1) as capture:
                # Only this worker reads the camera. Keep at most one frame in flight.
                pending = capture.submit(camera.read)
                while True:
                    ok, frame = pending.result()
                    if not ok:
                        raise RuntimeError("Webcam đã ngừng gửi khung hình.")
                    pending = capture.submit(camera.read)
                    rgb = prepare_frame(frame)
                    inference = cv2.resize(rgb, (640, 360), interpolation=cv2.INTER_AREA)
                    inference.flags.writeable = False
                    result = hands.process(inference)
                    now = time.monotonic()
                    points, action = self.reader.process(result, W, H, now)
                    self.process_hand(action, points is not None, now)
                    frames += 1
                    if now - last >= 0.5:
                        fps = frames / (now - last)
                        last, frames = now, 0
                    display = self.hud.render(rgb, points, self.editor, self.reader, self.sound, self.keyboard, fps, now, self.warmup)
                    if not self.hud.mini:
                        self.reader.draw_debug(display)
                    cv2.imshow(TITLE, display)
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
    parser.add_argument("--pinch", type=float, help="Ngưỡng bắt đầu chạm")
    parser.add_argument("--release", type=float, help="Ngưỡng nhả")
    args = parser.parse_args()
    try:
        config = {
            tip: replace(finger,
                         pinch_threshold=finger.pinch_threshold if args.pinch is None else args.pinch,
                         release_threshold=finger.release_threshold if args.release is None else args.release)
            for tip, finger in FINGER_CONFIG.items()
        }
    except ValueError as exc:
        parser.error(str(exc))
    try:
        MorseHand(config=config).run(args.camera)
    except (RuntimeError, cv2.error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
