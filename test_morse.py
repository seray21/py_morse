"""Run with python -m unittest. No webcam or display required."""

import unittest
from types import SimpleNamespace

from hand_tracker import HandTracker3D
from morse_input import Editor, PinchReader, Thresholds


def hand(depth=0.0, straight=False, scale=1.0):
    coords = [(0, 0, 0)] * 21
    coords[9] = (0, 1, 0)
    coords[5:9] = [(0, 1, 0), (0, 2, 0), (0 if straight else 1, 3, 0), (1, 4, depth)]
    coords[4] = (1, 4, 0)
    return [SimpleNamespace(x=x*scale, y=y*scale, z=z*scale) for x, y, z in coords]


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

    def test_staggered_chord_waits_for_release(self):
        reader = PinchReader(Thresholds())
        def step(now, index, middle):
            return reader.update({8: index, 12: middle, 16: 1, 20: 1}, now, (8, 12), True)

        self.assertIsNone(step(0, .1, 1))
        self.assertEqual(step(.05, .1, .1), "complete")
        self.assertIsNone(step(.4, .1, 1))
        self.assertIsNone(step(.5, 1, 1))
        self.assertIsNone(step(.6, 1, .1))
        self.assertEqual(step(.8, 1, 1), "dash")

    def test_completion_after_confirming_prefix(self):
        editor = Editor()
        for code in ("....", "."):
            for sign in code:
                editor.apply("dot")
                self.assertFalse(editor.suggestions)
            editor.apply("confirm")
        self.assertEqual(editor.suggestions, ("HELLO", "HELP", "HERE"))
        editor.apply("complete")
        self.assertEqual(editor.message, "HELLO ")
        self.assertFalse(editor.suggestions)


if __name__ == "__main__":
    unittest.main()
