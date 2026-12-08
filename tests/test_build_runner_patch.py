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
            self.assertIn(
                "target_compile_options(nds_banks PRIVATE -g0 "
                "-Wno-unused-label)",
                text,
            )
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

    def test_savestate_hooks_are_added_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            framework = Path(folder)
            src = framework / "runner" / "src"
            src.mkdir(parents=True)
            (framework / "runner" / "CMakeLists.txt").write_text(
                "add_executable(nds_runner main.cpp)\n", encoding="utf-8"
            )
            (src / "io.cpp").write_text(
                '#include "io.h"\nvoid tick() { ++g_counts.vblank9; }\n',
                encoding="utf-8",
            )
            frontend = src / "frontend.cpp"
            frontend.write_text(
                '#include "savestate_slots.h"\n'
                "void loop(bool result, NdsSavestateSlotCommand state_command) {\n"
                "                    if (result.success &&\n"
                "                        state_command.action ==\n"
                "                            NdsSavestateSlotAction::Load) {\n"
                "            present();\n"
                "        }\n"
                "}\n",
                encoding="utf-8",
            )
            debug = src / "debug_server.cpp"
            debug.write_text(
                '#include "savestate.h"\n'
                "std::string handle(const std::string& cmd) {\n"
                "        const bool ok = load();\n"
                '        if (!ok) return "{\\"error\\":\\"" + json_escape(error) + "\\"}";\n'
                '        return "{\\"ok\\":true}";\n'
                "}\n",
                encoding="utf-8",
            )

            build_runner.apply_achievements_patch(framework)

            cmake_text = (framework / "runner" / "CMakeLists.txt").read_text(
                encoding="utf-8"
            )
            self.assertIn(
                "target_compile_definitions(nds_runner PRIVATE KMA_ACHIEVEMENTS=1)",
                cmake_text,
            )
            frontend_text = frontend.read_text(encoding="utf-8")
            self.assertIn('#include "kma_achievements.h"', frontend_text)
            self.assertEqual(
                frontend_text.count("kma_achievements_state_loaded();"), 1
            )
            debug_text = debug.read_text(encoding="utf-8")
            self.assertIn('#include "kma_achievements.h"', debug_text)
            self.assertEqual(
                debug_text.count("kma_achievements_state_loaded();"), 1
            )

            # Re-running must not duplicate the includes or hook calls.
            build_runner.apply_achievements_patch(framework)
            self.assertEqual(
                frontend.read_text(encoding="utf-8").count(
                    "kma_achievements_state_loaded();"
                ),
                1,
            )
            self.assertEqual(
                debug.read_text(encoding="utf-8").count(
                    "kma_achievements_state_loaded();"
                ),
                1,
            )
            self.assertEqual(
                frontend.read_text(encoding="utf-8").count(
                    '#include "kma_achievements.h"'
                ),
                1,
            )
            self.assertEqual(
                debug.read_text(encoding="utf-8").count(
                    '#include "kma_achievements.h"'
                ),
                1,
            )

    def test_backup_read_signal_is_added_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            framework = Path(folder)
            src = framework / "runner" / "src"
            src.mkdir(parents=True)
            (framework / "runner" / "CMakeLists.txt").write_text(
                "add_executable(nds_runner main.cpp)\n", encoding="utf-8"
            )
            header = src / "cart_backup.h"
            header.write_text(
                "#pragma once\n"
                "struct NdsCartBackup {};\n"
                "uint8_t nds_cart_backup_spi_write(NdsCartBackup& chip, "
                "uint8_t value,\n"
                "                                  uint32_t pos, bool last);\n"
                "void nds_cart_backup_reset_command(NdsCartBackup& chip);\n",
                encoding="utf-8",
            )
            source = src / "cart_backup.cpp"
            source.write_text(
                "namespace {\n"
                "void helper() {}\n"
                "}  // namespace\n"
                "uint8_t nds_cart_backup_spi_write(NdsCartBackup& chip, "
                "uint8_t value,\n"
                "                                  uint32_t pos, bool last) {\n"
                "    switch (value) {\n"
                "        case 0x04: return 0;\n"
                "        case 0x06: return 0;\n"
                "            default: chip.cmd = value; chip.addr = 0; break;\n"
                "    }\n"
                "    return 0xFF;\n"
                "}\n"
                "void nds_cart_backup_reset_command(NdsCartBackup& chip) {\n"
                "    chip.cmd = 0;\n"
                "    chip.status = 0;\n"
                "    chip.addr = 0;\n"
                "}\n",
                encoding="utf-8",
            )

            build_runner.apply_achievements_patch(framework)

            header_text = header.read_text(encoding="utf-8")
            self.assertIn("nds_cart_backup_read_serial", header_text)
            source_text = source.read_text(encoding="utf-8")
            self.assertIn("g_backup_read_serial = 0", source_text)
            self.assertIn("++g_backup_read_serial", source_text)
            self.assertIn("uint64_t nds_cart_backup_read_serial()", source_text)
            self.assertNotIn(
                "default: chip.cmd = value; chip.addr = 0; break;",
                source_text,
            )

            # Re-running must not duplicate the counter, increment, or getter.
            build_runner.apply_achievements_patch(framework)
            source_text = source.read_text(encoding="utf-8")
            self.assertEqual(source_text.count("g_backup_read_serial = 0"), 1)
            self.assertEqual(source_text.count("++g_backup_read_serial"), 1)
            self.assertEqual(
                source_text.count("uint64_t nds_cart_backup_read_serial()"), 1
            )
            self.assertEqual(
                header.read_text(encoding="utf-8").count(
                    "nds_cart_backup_read_serial"
                ),
                1,
            )


if __name__ == "__main__":
    unittest.main()
