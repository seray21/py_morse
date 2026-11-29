"""Write confirmed text to the focused application. No keyboard listener."""

import os
import shutil
import subprocess
import sys


class VirtualKeyboard:
    def __init__(self):
        self.controller = None
        self.ydotool = None
        self.error = ""

    @property
    def enabled(self):
        return bool(self.controller or self.ydotool)

    def toggle(self):
        self.error = ""
        if self.enabled:
            self.controller = self.ydotool = None
            return
        wayland = os.getenv("WAYLAND_DISPLAY") or os.getenv("XDG_SESSION_TYPE") == "wayland"
        # XWayland controllers only reach X11 clients. ydotool uses kernel uinput.
        if sys.platform.startswith("linux") and wayland:
            self.ydotool = shutil.which("ydotool")
            if not self.ydotool:
                self.error = "Install ydotool and start ydotoold"
            return
        try:
            from pynput.keyboard import Controller
            self.controller = Controller()
        except (ImportError, OSError, RuntimeError) as exc:
            if sys.platform.startswith("linux"):
                self.ydotool = shutil.which("ydotool")
            if not self.enabled:
                self.error = f"Keyboard unavailable: {exc}"

    def send(self, text):
        if not self.enabled or not text:
            return
        try:
            if self.controller:
                self.controller.type(text)
            else:
                subprocess.run([self.ydotool, "type", text], check=True, timeout=3,
                               capture_output=True)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            self.controller = self.ydotool = None
            self.error = f"Keyboard output failed: {exc}"
            print(self.error, file=sys.stderr)
