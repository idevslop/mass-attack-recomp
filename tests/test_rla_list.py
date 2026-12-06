#!/usr/bin/env python3
"""Tests for the Recomp Achievements events list."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import make_rla_list  # noqa: E402


class AchievementListTests(unittest.TestCase):
    def test_list_has_all_checklist_tasks(self) -> None:
        data = make_rla_list.build()
        achievements = data["achievements"]
        self.assertEqual(len(achievements), 35)
        self.assertEqual(
            sum(item["points"] for item in achievements), 1000
        )
        self.assertEqual(
            {item["points"] for item in achievements}, {5, 10, 25, 50}
        )
        ids = {item["id"] for item in achievements}
        events = {item["event"] for item in achievements}
        self.assertEqual(len(ids), 35)
        self.assertEqual(len(events), 35)
        self.assertEqual(
            events, {f"checklist_{index:02d}" for index in range(1, 36)}
        )
        wins = [item for item in achievements if item.get("type") == "win"]
        self.assertEqual(len(wins), 1)
        self.assertEqual(wins[0]["title"], "Ultimate-Boss Master")


if __name__ == "__main__":
    unittest.main()
