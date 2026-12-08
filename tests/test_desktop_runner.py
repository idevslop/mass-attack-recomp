#!/usr/bin/env python3
"""Static checks for the desktop runner build and presentation patches."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_runner  # noqa: E402


class DesktopRunnerBuildTests(unittest.TestCase):
    def test_build_script_exposes_renderer_policy(self) -> None:
        source = (ROOT / "tools" / "build_runner.py").read_text(
            encoding="utf-8")
        self.assertIn("--renderer", source)
        self.assertIn('choices=("auto", "software", "compute")', source)
        self.assertIn("compute_renderer = (", source)
        self.assertIn("not IS_MACOS", source)
        self.assertNotIn('"-DNDS_ENABLE_COMPUTE_RENDERER=OFF"', source)
        self.assertIn("NDS_ENABLE_COMPUTE_RENDERER=", source)

    def test_desktop_patch_steps_are_registered(self) -> None:
        source = (ROOT / "tools" / "build_runner.py").read_text(
            encoding="utf-8")
        for function in (
            "apply_worker_priority_patch",
            "apply_compute_shader_patch",
            "apply_side_by_side_patch",
        ):
            self.assertIn(f"def {function}(", source)
            self.assertIn(f"{function}(framework)", source)
        self.assertIn("SDL_SetCurrentThreadPriority", source)
        self.assertIn("return uint(z0);", source)
        self.assertIn("SideBySide", source)
        self.assertIn("stacked_bottom_touch", source)

    def test_side_by_side_is_available_to_launchers(self) -> None:
        manifest = (ROOT / "recomplauncher.json").read_text(encoding="utf-8")
        self.assertIn("side_by_side", manifest)
        self.assertIn("Side by side (one window)", manifest)
        ui = (ROOT / "tools" / "launcher_ui.py").read_text(encoding="utf-8")
        self.assertIn('"stacked", "side_by_side", "separate"', ui)
        menu = (ROOT / "patches" / "ndsrecomp" / "runtime_menu_core.inc"
                ).read_text(encoding="utf-8")
        self.assertIn("Side by side (one window)", menu)
        self.assertIn("NdsScreenLayout::SideBySide", menu)

    def test_builds_use_full_compile_parallelism(self) -> None:
        source = (ROOT / "tools" / "build_runner.py").read_text(
            encoding="utf-8")
        self.assertIn("NDSRECOMP_COMPILE_JOBS", source)
        self.assertIn("max(1, args.jobs)", source)
        self.assertIn("-Wno-unused-label", source)
        ci = (ROOT / "tools" / "ci_headless_runner.py").read_text(
            encoding="utf-8")
        self.assertIn("NDSRECOMP_COMPILE_JOBS", ci)
        launcher = (ROOT / "tools" / "launcher.py").read_text(
            encoding="utf-8")
        self.assertIn('"--bank-jobs"', launcher)

    def test_headless_runner_ci_exists(self) -> None:
        script = ROOT / "tools" / "ci_headless_runner.py"
        self.assertTrue(script.is_file())
        text = script.read_text(encoding="utf-8")
        self.assertIn("write_stub_banks", text)
        self.assertIn("NDS_ENABLE_COMPUTE_RENDERER", text)
        workflow = (ROOT / ".github" / "workflows" / "build.yml").read_text(
            encoding="utf-8")
        self.assertIn("desktop-runner", workflow)
        self.assertIn("ci_headless_runner.py", workflow)
        self.assertIn("fetch_sdl3.py", workflow)

    def test_sdl3_config_lookup_finds_mingw_sdk_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp)
            config = (prefix / "x86_64-w64-mingw32" / "lib" / "cmake"
                      / "SDL3" / "SDL3Config.cmake")
            config.parent.mkdir(parents=True)
            config.write_text("# test\n", encoding="utf-8")
            self.assertEqual(build_runner.sdl3_config_dir(prefix),
                             config.parent)

    def test_sdl3_config_lookup_prefers_platform_sdk(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp)
            platform = (prefix / "x86_64-w64-mingw32" / "lib" / "cmake"
                        / "SDL3")
            platform.mkdir(parents=True)
            (platform / "SDL3Config.cmake").write_text(
                "# platform\n", encoding="utf-8")
            root = prefix / "cmake"
            root.mkdir()
            (root / "SDL3Config.cmake").write_text(
                "# root\n", encoding="utf-8")
            self.assertEqual(build_runner.sdl3_config_dir(prefix), platform)


if __name__ == "__main__":
    unittest.main()
