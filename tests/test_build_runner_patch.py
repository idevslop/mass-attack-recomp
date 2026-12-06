#!/usr/bin/env python3
"""Tests for local framework patches applied by build_runner."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import build_runner  # noqa: E402


class DispatchCachePatchTests(unittest.TestCase):
    def test_guard_is_inserted_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            framework = Path(folder)
            source = framework / "runner" / "src" / "runtime_arm.cpp"
            source.parent.mkdir(parents=True)
            source.write_text(
                "const CachedStaticLookup* lookup() {\n"
                "    slot = {};\n"
                "    slot.pc = pc;\n"
                "    return nullptr;\n"
                "}\n",
                encoding="utf-8",
            )
            build_runner.apply_dispatch_cache_patch(framework)
            text = source.read_text(encoding="utf-8")
            self.assertEqual(
                text.count(build_runner.DISPATCH_CACHE_MARKER), 1
            )
            self.assertIn("if (!hit && inactive_candidate)", text)
            # Re-running must not insert a second guard.
            build_runner.apply_dispatch_cache_patch(framework)
            self.assertEqual(
                source.read_text(encoding="utf-8").count(
                    build_runner.DISPATCH_CACHE_MARKER
                ),
                1,
            )

    def test_bank_debug_trim_inserted_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            framework = Path(folder)
            cmake = framework / "runner" / "CMakeLists.txt"
            cmake.parent.mkdir(parents=True)
            cmake.write_text(
                "add_library(nds_banks STATIC a.c)\n"
                "ndsrecomp_limit_generated_compiles(nds_banks)\n"
                "target_link_libraries(nds_runner PRIVATE nds_banks)\n",
                encoding="utf-8",
            )
            build_runner.apply_bank_compile_patch(framework)
            text = cmake.read_text(encoding="utf-8")
            self.assertEqual(text.count(build_runner.BANK_DEBUG_MARKER), 1)
            self.assertIn("target_compile_options(nds_banks PRIVATE -g0)", text)
            build_runner.apply_bank_compile_patch(framework)
            self.assertEqual(
                cmake.read_text(encoding="utf-8").count(
                    build_runner.BANK_DEBUG_MARKER
                ),
                1,
            )


class LetterboxPatchTests(unittest.TestCase):
    def test_grey_letterbox_becomes_black(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            framework = Path(folder)
            source = framework / "runner" / "src" / "frontend.cpp"
            source.parent.mkdir(parents=True)
            source.write_text(
                "void present(SDL_Renderer* renderer) {\n"
                "    SDL_SetRenderDrawColor(renderer, 20, 20, 20, 255);\n"
                "    SDL_RenderClear(renderer);\n"
                "}\n",
                encoding="utf-8",
            )
            build_runner.apply_letterbox_patch(framework)
            text = source.read_text(encoding="utf-8")
            self.assertNotIn("20, 20, 20", text)
            self.assertIn(
                "SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);", text
            )
            # Re-running with an already-black clear is a no-op.
            build_runner.apply_letterbox_patch(framework)
            self.assertEqual(
                source.read_text(encoding="utf-8").count(
                    "SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);"
                ),
                1,
            )


class AchievementsPatchTests(unittest.TestCase):
    def test_sdk_and_vblank_hook_are_added_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            framework = Path(folder)
            src = framework / "runner" / "src"
            src.mkdir(parents=True)
            cmake = framework / "runner" / "CMakeLists.txt"
            cmake.write_text(
                "add_executable(nds_runner main.cpp)\n", encoding="utf-8"
            )
            io_source = src / "io.cpp"
            io_source.write_text(
                '#include "io.h"\nvoid tick() { ++g_counts.vblank9; }\n',
                encoding="utf-8",
            )
            build_runner.apply_achievements_patch(framework)
            text = cmake.read_text(encoding="utf-8")
            self.assertEqual(
                text.count(build_runner.ACHIEVEMENTS_MARKER), 1
            )
            self.assertIn("rl_achievements", text)
            io_text = io_source.read_text(encoding="utf-8")
            self.assertEqual(
                io_text.count('#include "kma_achievements.h"'), 1
            )
            self.assertEqual(
                io_text.count("kma_achievements_frame();"), 1
            )
            self.assertTrue((src / "kma_achievements.cpp").is_file())
            self.assertTrue((src / "kma_achievements.h").is_file())
            # Re-running must not add a second target block or vblank call.
            build_runner.apply_achievements_patch(framework)
            self.assertEqual(
                io_source.read_text(encoding="utf-8").count(
                    "kma_achievements_frame();"
                ),
                1,
            )
            self.assertEqual(
                cmake.read_text(encoding="utf-8").count(
                    build_runner.ACHIEVEMENTS_MARKER
                ),
                1,
            )


if __name__ == "__main__":
    unittest.main()
