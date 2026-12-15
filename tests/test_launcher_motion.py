#!/usr/bin/env python3
"""Tests for the launcher motion helpers that do not need a display."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import launcher_motion  # noqa: E402


class MotionMathTests(unittest.TestCase):
    def test_lerp_color_hits_both_ends_and_midpoint(self) -> None:
        self.assertEqual(launcher_motion.lerp_color("#000000", "#ffffff", 0.0), "#000000")
        self.assertEqual(launcher_motion.lerp_color("#000000", "#ffffff", 1.0), "#ffffff")
        self.assertEqual(launcher_motion.lerp_color("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(launcher_motion.lerp_color("#000000", "#ffffff", 2.0), "#ffffff")

    def test_approach_converges_and_snaps(self) -> None:
        value = 0.0
        for _ in range(200):
            value = launcher_motion.approach(value, 1.0, 1 / 60, 10.0)
        self.assertEqual(value, 1.0)

    def test_approach_is_frame_rate_independent(self) -> None:
        coarse = launcher_motion.approach(0.0, 1.0, 0.1, 8.0)
        fine = 0.0
        for _ in range(10):
            fine = launcher_motion.approach(fine, 1.0, 0.01, 8.0)
        self.assertAlmostEqual(coarse, fine, places=6)


if __name__ == "__main__":
    unittest.main()
