"""Run with python -m unittest. No webcam or display required."""

import unittest
from types import SimpleNamespace
from unittest.mock import call, patch

import cv2

from autocomplete import AutocompleteTrie
from main import open_camera

from hand_tracker import HandTracker3D
from morse_input import CODES, TIPS, Warmup
from smart_pinch_detector import SmartPinchDetector
from per_finger_pinch_detector import PerFingerPinchDetector


def hand(depth=0.0, straight=False, scale=1.0):
    coords = [(0, 0, 0)] * 21
    coords[9] = (0, 1, 0)
    coords[5:9] = [(0, 1, 0), (0, 2, 0), (0 if straight else 1, 3, 0), (0 if straight else 1, 4, depth)]
    coords[4] = (0 if straight else 1, 4, 0)
    return [SimpleNamespace(x=x*scale, y=y*scale, z=z*scale) for x, y, z in coords]


class DesktopTests(unittest.TestCase):
    def test_windows_camera_mode_order(self):
        with patch("main.sys.platform", "win32"), patch("main.cv2.VideoCapture") as capture:
            camera = capture.return_value
            camera.get.return_value = 30.0
            self.assertIs(open_camera(2), camera)
        capture.assert_called_once_with(2, cv2.CAP_DSHOW)
        self.assertEqual(camera.set.call_args_list, [
            call(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG")),
            call(cv2.CAP_PROP_FRAME_WIDTH, 1280),
            call(cv2.CAP_PROP_FRAME_HEIGHT, 720),
            call(cv2.CAP_PROP_FPS, 30),
        ])

    def test_chart_prefixes(self):
        trie = AutocompleteTrie(CODES.items())
        for prefix in ("", *CODES.values(), "-----"):
            expected = tuple(entry for entry in CODES.items() if entry[1].startswith(prefix))
            self.assertEqual(trie.suggest(prefix), expected)


class PerFingerTests(unittest.TestCase):
    def test_individual_limits_and_exclusive_lock(self):
        for tip, pinch, release in ((8, .23, .33), (12, .24, .34),
                                    (16, .27, .37), (20, .31, .41)):
            with self.subTest(tip=tip):
                detector = PerFingerPinchDetector()
                dist = dict.fromkeys(TIPS, 1.)
                angle = dict.fromkeys(TIPS, 45.)
                dist[tip] = pinch
                detector.update(dist, angle, 0)
                self.assertIsNone(detector.active_finger)
                dist[tip] -= .001
                detector.update(dist, angle, .1)
                self.assertEqual(detector.active_finger, tip)
                dist[tip] = release
                other = next(i for i in TIPS if i != tip)
                dist[other] = .01
                detector.update(dist, angle, .4)
                self.assertEqual(detector.active_finger, tip)
                dist[tip] += .001
                detector.update(dist, angle, .5)
                self.assertIsNone(detector.active_finger)

    def test_candidate_filter_and_margin_boundaries(self):
        cases = [
            # Closer but straight Index is ineligible. Pinky alone qualifies.
            ((.22,.33,.32,.30), (22,60,60,23), 20),
            ((.15,.20,.8,.8), (30,60,35,35), 8),
            ((.15,.199,.8,.8), (30,60,35,35), None),
            ((.15,.16,.8,.8), (40,30,35,35), 8),
            ((.15,.16,.8,.8), (39.9,30,35,35), None),
            ((.15,.15,.8,.8), (30,40,35,35), 12),
        ]
        for dist, angle, expected in cases:
            with self.subTest(dist=dist, angle=angle):
                detector = PerFingerPinchDetector()
                detector.update(dict(zip(TIPS, dist)), dict(zip(TIPS, angle)), 0)
                self.assertEqual(detector.active_finger, expected)


class GestureTests(unittest.TestCase):
    def test_depth_scale_angle_and_smoothing(self):
        tracker = HandTracker3D()
        distances, angles = tracker.measure(hand(0.4))
        self.assertAlmostEqual(distances[8], 0.4)
        self.assertGreater(angles[8], 25)
        distances, _ = tracker.measure(hand(0))
        self.assertAlmostEqual(distances[8], 0.16)
        tracker.measure(None)
        distances, angles = tracker.measure(hand(0.4, straight=True, scale=0.08))
        self.assertLess(angles[8], 25)
        self.assertAlmostEqual(distances[8], 0.4)

    def test_margin_angle_override_and_all_finger_lock(self):
        for tip in TIPS:
            reader = SmartPinchDetector()
            second = next(i for i in TIPS if i != tip)
            distances = dict.fromkeys(TIPS, .7)
            angles = dict.fromkeys(TIPS, 30.)
            distances[tip], distances[second] = .12, .14
            reader.update(distances, angles, 0.)
            self.assertIsNone(reader.active_finger)
            angles[tip] = 42.
            reader.update(distances, angles, .1)
            self.assertEqual(reader.active_finger, tip)
            distances[tip], distances[second] = .36, .01
            self.assertIsNone(reader.update(distances, angles, .5))
            self.assertEqual(reader.active_finger, tip)
            distances[tip] = .361
            reader.update(distances, angles, .6)
            self.assertIsNone(reader.active_finger)

    def test_activation_boundaries_and_cooldown(self):
        reader = SmartPinchDetector()
        distances = {8: .25, 12: .4, 16: .5, 20: .6}
        angles = dict.fromkeys(TIPS, 55.)
        self.assertIsNone(reader.update(distances, angles, 0.))
        distances[8], angles[8] = .22, 25.
        self.assertIsNone(reader.update(distances, angles, .01))
        angles[8] = 26.
        self.assertEqual(reader.update(distances, angles, .1), "dot")
        distances[8], distances[12] = .4, .11
        reader.update(distances, angles, .2)
        self.assertIsNone(reader.update(distances, angles, .3))
        self.assertEqual(reader.update(distances, angles, .36), "dash")

    def test_occluded_pinky_does_not_clear_or_delete(self):
        reader = SmartPinchDetector()
        angles = dict.fromkeys(TIPS, 50.)
        distances = {8: .6, 12: .7, 16: .8, 20: .1}
        reader.update(distances, angles, 0)
        reader.update(None, {}, .3)
        self.assertIsNone(reader.update(distances, angles, 2))
        self.assertEqual(reader.active_finger, 20)
        distances[20] = .4
        self.assertIsNone(reader.update(distances, angles, 3))
        self.assertIsNone(reader.active_finger)

    def test_warmup_counts_only_prompted_contacts_and_tracked_time(self):
        warmup = Warmup()
        warmup.step(0, True, None)
        warmup.step(3.1, True, "dot")
        warmup.step(4, True, "dash")
        warmup.step(5, False, None)
        warmup.step(20, True, None)
        self.assertEqual(warmup.elapsed, 4)
        warmup.step(26, True, "dash")
        self.assertEqual(warmup.counts, {8: 1, 12: 1})


if __name__ == "__main__":
    unittest.main()
