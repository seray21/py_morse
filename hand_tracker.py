"""Geometry in MediaPipe world coordinates (metres); pixels are for drawing only."""

import math

import numpy as np

from finger_config import FINGER_CONFIG


class HandTracker3D:
    def __init__(self, alpha=0.6):
        self.alpha = alpha
        self.previous = None

    def measure(self, world):
        if world is None:
            self.previous = None
            return None, {}
        points = np.array([(p.x, p.y, p.z) for p in world], dtype=float)
        if points.shape != (21, 3) or not np.isfinite(points).all():
            return self.measure(None)
        palm = np.linalg.norm(points[0] - points[9])
        if palm < 1e-6:
            return self.measure(None)
        # Smooth the joints as well as the tips, so angle and distance share a frame.
        if self.previous is not None:
            points = self.alpha * points + (1 - self.alpha) * self.previous
        self.previous = points
        palm = np.linalg.norm(points[0] - points[9])
        if palm < 1e-6:
            return self.measure(None)
        distances = {}
        angles = {}
        for tip, config in FINGER_CONFIG.items():
            distances[tip] = np.linalg.norm(points[4] - points[tip]) / palm
            # Use MCP → PIP and TIP → PIP; zero degrees means straight.
            a = points[config.pip] - points[config.mcp]
            b = points[config.pip] - points[tip]
            norm = np.linalg.norm(a) * np.linalg.norm(b)
            angles[tip] = float("nan")
            if norm > 1e-12:
                angle = math.degrees(math.acos(np.clip(np.dot(a, b) / norm, -1, 1)))
                angles[tip] = 180.0 - angle
        return distances, angles

    def read(self, result, width, height):
        if (result.multi_hand_landmarks and result.multi_hand_world_landmarks
                and result.multi_handedness[0].classification[0].label == "Right"):
            pixels = [(p.x*width, p.y*height) for p in result.multi_hand_landmarks[0].landmark]
            distances, angles = self.measure(result.multi_hand_world_landmarks[0].landmark)
            if distances is not None:
                return pixels, distances, angles
        self.measure(None)
        return None, None, {}
