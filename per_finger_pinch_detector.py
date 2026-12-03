"""Per-finger pinch detection using MediaPipe Hands world landmarks."""

from math import isclose

from finger_config import FINGER_CONFIG
from smart_pinch_detector import SmartPinchDetector


class PerFingerPinchDetector(SmartPinchDetector):
    MIN_MARGIN = 0.05
    MIN_BEND_ANGLE = 22.0
    BEND_ADVANTAGE = 10.0

    def __init__(self, thresholds=None, config=FINGER_CONFIG):
        super().__init__(thresholds)
        self.pinch_limits = {tip: finger.pinch_threshold for tip, finger in config.items()}
        self.release_limits = {tip: finger.release_threshold for tip, finger in config.items()}

    def select_finger(self, distances, angles):
        candidates = [
            tip for tip, limit in self.pinch_limits.items()
            if distances[tip] < limit and angles[tip] > self.MIN_BEND_ANGLE
        ]
        if not candidates:
            return None
        # For identical distances, give the more strongly bent finger first place.
        candidates.sort(key=lambda tip: (distances[tip], -angles[tip]))
        best = candidates[0]
        if len(candidates) > 1:
            second = candidates[1]
            gap = distances[second] - distances[best]
            # Subtracting two distances can round an exact 0.05 just below it.
            separated = gap >= self.MIN_MARGIN or isclose(gap, self.MIN_MARGIN, abs_tol=1e-12, rel_tol=0)
            if not separated and angles[best] - angles[second] < self.BEND_ADVANTAGE:
                self.ambiguous_pair = (best, second)
                return None
        return best
