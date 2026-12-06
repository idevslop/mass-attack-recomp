#!/usr/bin/env python3
"""Make the Recomp Achievements events list for the in-game Checklist.

    python tools/make_rla_list.py

The game fires checklist_01..checklist_35 from the runner. RecompLauncher hosts
the list; this tool writes the submitted JSON and a readable table.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "recomp-achievements"
GAME_ID = "mass-attack-recomp"
# The hub only accepts the spec's consoles today; events lists don't use it.
CONSOLE = "gba"
VERSIONS = ">=0.0.19"

# (title, description, points, type, event)
TASKS = [
    ("10-Kirby Master", "Clear Green Grounds 8 with ten Kirbys, without the shortcut.", 50, "", "checklist_01"),
    ("Fruit Gatherer", "Collect every fruit in Green Grounds 3, then clear the stage.", 10, "", "checklist_02"),
    ("Beanbon Basher", "Defeat 50 Beanbons, then clear a stage after the 50th defeat.", 25, "", "checklist_03"),
    ("10-Kirby First Timer", "Clear a stage with ten Kirbys.", 25, "", "checklist_04"),
    ("Gold Grappler", "Defeat the Gold Beanbon in Green Grounds 4, then clear that stage.", 25, "", "checklist_05"),
    ("Gold-Star Starter", "Earn your first gold star.", 5, "", "checklist_06"),
    ("Jumbo Newbie", "Eat Jumbo Candy for the first time, then clear the stage.", 5, "", "checklist_07"),
    ("Fruit Shaker", "Collect every fruit in Dedede Resort 11, then clear the stage.", 10, "", "checklist_08"),
    ("Canyon Master", "Defeat the Sandy Canyon boss with ten Kirbys.", 50, "", "checklist_09"),
    ("Grounds Master", "Defeat the Green Grounds boss with ten Kirbys.", 25, "", "checklist_10"),
    ("Fruit Blocker", "Break the fruit block in Sandy Canyon 7, then clear the stage.", 25, "", "checklist_11"),
    ("Panel Whacker", "Hit every goal panel in Green Grounds 7 without a wrong hit.", 25, "", "checklist_12"),
    ("Balloon Master", "Collect every ? in Sandy Canyon 5 while floating, then clear.", 25, "", "checklist_13"),
    ("Skully Evader", "Open the skull chest without being caught, then clear the stage.", 25, "", "checklist_14"),
    ("One-on-One Victor", "Defeat the Dedede Resort boss with one Kirby.", 50, "", "checklist_15"),
    ("Bronze Avoider", "Earn at least a silver star in every stage.", 50, "", "checklist_16"),
    ("Fruit Stocker", "Collect every fruit in Dedede Resort 9, then clear the stage.", 25, "", "checklist_17"),
    ("Star Shopper", "Collect every fruit on the Dedede Resort 3 star slide, then clear.", 25, "", "checklist_18"),
    ("Catch Master", "Catch every non-bomb bubble in Dedede Resort 1, then clear.", 25, "", "checklist_19"),
    ("Panel Sniper", "Collect every fruit from the panels and Soarars in Dedede Resort 4.", 25, "", "checklist_20"),
    ("Pinball Dominator", "Put a Kirby in every pocket in the Dedede Resort 2 pinball game.", 25, "", "checklist_21"),
    ("Piggy Takedown", "Defeat the Volcano Valley boss with ten Kirbys.", 50, "", "checklist_22"),
    ("Burn-Free Kirby", "Clear Volcano Valley 1 without getting burned or using the shortcut.", 25, "", "checklist_23"),
    ("Safe Driver", "Clear Volcano Valley 2 with the tank intact and without the shortcut.", 25, "", "checklist_24"),
    ("Volcano Survivor", "Clear Volcano Valley 9 with ten Kirbys and without the shortcut.", 25, "", "checklist_25"),
    ("Superb Torcher", "Light every candle in Volcano Valley 6, then clear the stage.", 25, "", "checklist_26"),
    ("Forward Mover", "Evade every Banishback in Volcano Valley 4, without the shortcut.", 25, "", "checklist_27"),
    ("Spaceship Assembler", "Recover the blueprint in Volcano Valley 10 without taking damage.", 25, "", "checklist_28"),
    ("Gold Thrasher", "Defeat the Gold Waddle Dee, then clear that stage.", 25, "", "checklist_29"),
    ("Shortcut Scout", "Find 30 hidden shortcut doors, then clear a stage.", 10, "", "checklist_30"),
    ("Jumbo Rampager", "Defeat 10 enemies after eating Jumbo Candy, then clear the stage.", 10, "", "checklist_31"),
    ("Stage Sweeper", "Clear every stage.", 50, "", "checklist_32"),
    ("Ultimate-Boss Master", "Defeat the final island's ultimate boss with ten Kirbys.", 50, "win", "checklist_33"),
    ("Gold-Star Champion", "Earn a gold star in every stage.", 50, "", "checklist_34"),
    ("Medal Master", "Collect every medal.", 50, "", "checklist_35"),
]


def build() -> dict:
    achievements = []
    for index, (title, description, points, kind, event) in enumerate(TASKS, 1):
        if points not in (5, 10, 25, 50):
            raise SystemExit(f"{title}: bad points {points}")
        entry = {
            "id": index,
            "title": title,
            "description": description,
            "points": points,
            "event": event,
        }
        if kind:
            entry["type"] = kind
        achievements.append(entry)
    total = sum(item["points"] for item in achievements)
    if len(achievements) != 35:
        raise SystemExit(f"expected 35 tasks, got {len(achievements)}")
    if total != 1000:
        raise SystemExit(f"expected 1000 points, got {total}")
    return {
        "format": 1,
        "game": GAME_ID,
        "source": "events",
        "console": CONSOLE,
        "versions": VERSIONS,
        "achievements": achievements,
    }


def markdown(data: dict) -> str:
    lines = [
        "# Recomp Achievements: Mass Attack Recomp",
        "",
        "Made by `tools/make_rla_list.py`. The runner fires `checklist_01` …",
        "`checklist_35` from the in-game Checklist; RecompLauncher maps each event",
        "to the achievement below. The list is hosted by RecompLauncher and is not",
        "part of the game build.",
        "",
        f"{len(data['achievements'])} achievements, "
        f"{sum(item['points'] for item in data['achievements'])} points.",
        "",
        "| id | Title | Description | Points | Type | Event |",
        "|---|---|---|---|---|---|",
    ]
    for item in data["achievements"]:
        lines.append(
            f"| {item['id']} | {item['title']} | {item['description']} | "
            f"{item['points']} | {item.get('type', '')} | `{item['event']}` |"
        )
    lines += [
        "",
        "Beaten when the final boss is defeated (`Ultimate-Boss Master` is the",
        "only *win*). Mastered when every one of the 35 Checklist tasks is done.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    data = build()
    (OUT / f"{GAME_ID}.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )
    (OUT / "LISTS.md").write_text(markdown(data), encoding="utf-8")
    print(f"wrote {OUT / f'{GAME_ID}.json'}")
    print(f"wrote {OUT / 'LISTS.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
