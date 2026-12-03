"""Run with python -m unittest. No webcam or display required."""

import unittest
from types import SimpleNamespace
from unittest.mock import call, patch

import cv2

from autocomplete import AutocompleteTrie
from main import open_camera

from hand_tracker import HandTracker3D
from morse_input import CODES, PinchReader, Thresholds, Warmup


def hand(depth=0.0, straight=False, scale=1.0):
    coords = [(0, 0, 0)] * 21
    coords[9] = (0, 1, 0)
    coords[5:9] = [(0, 1, 0), (0, 2, 0), (0 if straight else 1, 3, 0), (1, 4, depth)]
    coords[4] = (1, 4, 0)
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


class GestureTests(unittest.TestCase):
    def test_depth_scale_angle_and_smoothing(self):
        tracker = HandTracker3D()
        distances, bent = tracker.measure(hand(0.4))
        self.assertAlmostEqual(distances[8], 0.4)
        self.assertIn(8, bent)
        distances, _ = tracker.measure(hand(0))
        self.assertAlmostEqual(distances[8], 0.16)
        tracker.measure(None)
        distances, bent = tracker.measure(hand(0.4, straight=True, scale=0.08))
        self.assertNotIn(8, bent)
        self.assertAlmostEqual(distances[8], 0.4)

    def test_uncertain_then_stable_then_rollover(self):
        reader = PinchReader(Thresholds())

        def step(now, index, middle):
            return reader.update({8: index, 12: middle, 16: 1, 20: 1}, now, (8, 12))

        self.assertIsNone(step(0, .14, .15))
        self.assertTrue(reader.ambiguous)
        self.assertIsNone(step(.10, .15, .14))
        self.assertIsNone(step(.20, .10, .30))
        self.assertEqual(step(.27, .11, .29), "dot")
        self.assertIsNone(step(.50, .20, .10))
        self.assertEqual(reader.active, 8)
        self.assertIsNone(step(.6, .4, .10))
        self.assertIsNone(step(.8, .5, .10))
        self.assertIsNone(step(.9, .5, .5))
        self.assertIsNone(step(1, .5, .1))
        self.assertEqual(step(1.07, .5, .1), "dash")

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
