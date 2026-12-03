"""Landmarks, HUD colours and normalized contact distances for the four fingers."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FingerConfig:
    tip: int
    pip: int
    mcp: int
    color: str
    pinch_threshold: float
    release_threshold: float

    def __post_init__(self):
        if not 0 < self.pinch_threshold < self.release_threshold:
            raise ValueError("Require 0 < pinch_threshold < release_threshold")


FINGER_CONFIG = {
    8: FingerConfig(8, 6, 5, "#70baff", 0.23, 0.33),
    12: FingerConfig(12, 10, 9, "#ff995e", 0.24, 0.34),
    16: FingerConfig(16, 14, 13, "#ffda71", 0.27, 0.37),
    20: FingerConfig(20, 18, 17, "#ff83af", 0.31, 0.41),
}
