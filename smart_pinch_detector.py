"""Four-finger pinch arbitration for mirrored MediaPipe Hands results."""

import time

import cv2
import numpy as np

from hand_tracker import HandTracker3D
from morse_input import TIPS, Thresholds


class SmartPinchDetector:
    MIN_MARGIN = 0.06
    MIN_BEND_ANGLE = 25.0
    BEND_ADVANTAGE = 12.0
    NAMES = {8: "Index", 12: "Middle", 16: "Ring", 20: "Pinky"}

    def __init__(self, thresholds=None):
        self.thresholds = thresholds or Thresholds()
        self.pinch_limits = dict.fromkeys(TIPS, self.thresholds.pinch)
        self.release_limits = dict.fromkeys(TIPS, self.thresholds.release)
        self.tracker = HandTracker3D()
        self.active_finger = None
        self.started = self.release_time = float("-inf")
        self.released = None
        self.distances = None
        self.angles = {}
        self.ambiguous_pair = ()
        self.wait_open = self.cancelled = self.cleared = False

    def process(self, result, width=1280, height=720, now=None):
        """Consume hands.process(rgb) output; return display points and one Morse action."""
        points, distances, angles = self.tracker.read(result, width, height)
        action = self.update(distances, angles, time.monotonic() if now is None else now)
        return points, action

    def update(self, distances, angles, now):
        self.distances, self.angles = distances, angles
        self.ambiguous_pair = ()
        t = self.thresholds
        if distances is None:
            # An occlusion is not a release. Cancel destructive taps/holds until
            # the originally locked fingertip is visibly separated again.
            if self.active_finger is not None:
                self.cancelled = True
            return None
        if self.wait_open:
            if all(distances[i] > self.release_limits[i] for i in TIPS):
                self.wait_open = False
            return None

        tip = self.active_finger
        if tip is not None:
            held = now - self.started
            if distances[tip] > self.release_limits[tip]:
                self.active_finger = None
                self.released, self.release_time = tip, now
                if tip == 20 and not self.cancelled and not self.cleared:
                    return "clear" if held > t.hold else "delete"
            elif tip == 20 and not self.cancelled and not self.cleared and held > t.hold:
                self.cleared = True
                return "clear"
            return None

        if now - self.started < t.cooldown:
            return None
        best = self.select_finger(distances, angles)
        if best is None:
            return None
        self.active_finger = best
        self.started = now
        self.cancelled = self.cleared = False
        return {8: "dot", 12: "dash", 16: "confirm"}.get(best)

    def select_finger(self, distances, angles):
        best, second, *_ = sorted(TIPS, key=distances.get)
        if distances[best] >= self.pinch_limits[best]:
            return None
        gap = distances[second] - distances[best]
        if gap <= self.MIN_MARGIN:
            # Equal distances have no unique nearest finger. Compare their
            # angles rather than allowing landmark order to break an exact tie.
            if gap == 0:
                tied = [tip for tip in TIPS if distances[tip] == distances[best]]
                if not all(np.isfinite(angles[tip]) for tip in tied):
                    return None
                tied.sort(key=angles.get, reverse=True)
                best, second = tied[:2]
            if not angles[best] - angles[second] >= self.BEND_ADVANTAGE:
                self.ambiguous_pair = (best, second)
                return None

        if not angles[best] > self.MIN_BEND_ANGLE:
            return None
        return best

    def draw_debug(self, frame):
        """Overlay the same post-EMA measurements that drive the current lock."""
        cv2.rectangle(frame, (20, 245), (395, 346), (35, 26, 16), cv2.FILLED)
        def line(text, row, color):
            cv2.putText(frame, text, (32, 262 + 19*row), cv2.FONT_HERSHEY_SIMPLEX,
                        0.48, color, 1, cv2.LINE_AA)

        line("Finger       Dist / pinch          Ang", 0, (235, 238, 240))
        for row, tip in enumerate(TIPS, 1):
            locked = tip == self.active_finger
            dist = "--" if self.distances is None else f"{self.distances[tip]:.3f}"
            angle = self.angles.get(tip, np.nan)
            bend = f"{angle:.1f}" if np.isfinite(angle) else "--"
            line(f"{self.NAMES[tip]:8}   {dist:>5} / {self.pinch_limits[tip]:.2f}     {bend:>5}" + ("  [LOCKED]" if locked else ""),
                 row, (110, 255, 195) if locked else (215, 221, 230))
