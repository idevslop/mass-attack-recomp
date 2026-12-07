#!/usr/bin/env python3
"""Tests for trimming the Windows release toolchain."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import package_release  # noqa: E402


class ToolchainTrimTests(unittest.TestCase):
    def test_preserve_toolchain_licenses_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            toolchain = Path(folder) / "toolchain"
            files = {
                "llvm-mingw/LICENSE.TXT": "llvm",
                "cmake/doc/cmake/LICENSE.rst": "cmake",
                "cmake/doc/cmake/cmzstd/LICENSE": "zstd",
                "SDL3/LICENSE.txt": "sdl",
            }
            for relative, text in files.items():
                path = toolchain / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")

            copied = package_release.preserve_toolchain_licenses(toolchain)
            self.assertEqual(copied, len(files))
            for relative in files:
                self.assertTrue(
                    (toolchain / "licenses" / relative).is_file(), relative
                )
            # A second packaging pass must not duplicate work.
            self.assertEqual(
                package_release.preserve_toolchain_licenses(toolchain), 0
            )

    def test_trim_keeps_core_and_removes_extras(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            toolchain = Path(folder) / "toolchain"
            llvm = toolchain / "llvm-mingw"
            (llvm / "bin").mkdir(parents=True)
            for name in (
                "clang++.exe",
                "clang.exe",
                "ld.lld.exe",
                "libLLVM-23.dll",
                "libclang-cpp.dll",
                "clangd.exe",
                "aarch64-w64-mingw32-clang.exe",
                "libpython3.14.dll",
                "libclang_rt.asan_dynamic-x86_64.dll",
            ):
                (llvm / "bin" / name).write_text("x", encoding="utf-8")
            (llvm / "include").mkdir()
            (llvm / "include" / "windows.h").write_text("x", encoding="utf-8")
            (llvm / "include" / "ddk").mkdir()
            (llvm / "include" / "ddk" / "ntddk.h").write_text("x", encoding="utf-8")
            for target in ("aarch64-w64-mingw32", "x86_64-w64-mingw32"):
                (llvm / target).mkdir()
                (llvm / target / "libfoo.a").write_text("x", encoding="utf-8")
            windows_libs = llvm / "lib" / "clang" / "23" / "lib" / "windows"
            windows_libs.mkdir(parents=True)
            (windows_libs / "libclang_rt.builtins-x86_64.a").write_text(
                "x", encoding="utf-8"
            )
            (windows_libs / "libclang_rt.asan-x86_64.a").write_text(
                "x", encoding="utf-8"
            )
            (llvm / "python").mkdir()
            (llvm / "python" / "python.exe").write_text("x", encoding="utf-8")

            cmake = toolchain / "cmake"
            (cmake / "bin").mkdir(parents=True)
            for name in ("cmake.exe", "cmake-gui.exe", "cpack.exe", "ctest.exe"):
                (cmake / "bin" / name).write_text("x", encoding="utf-8")
            (cmake / "doc").mkdir()
            (cmake / "doc" / "index.html").write_text("x", encoding="utf-8")
            (cmake / "share" / "cmake-4.5" / "Modules").mkdir(parents=True)
            (cmake / "share" / "cmake-4.5" / "Modules" / "module.cmake").write_text(
                "x", encoding="utf-8"
            )
            (cmake / "share" / "cmake-4.5" / "Help").mkdir()
            (cmake / "share" / "cmake-4.5" / "Help" / "help.rst").write_text(
                "x", encoding="utf-8"
            )

            sdl = toolchain / "SDL3"
            for target in ("x86_64-w64-mingw32", "i686-w64-mingw32"):
                (sdl / target).mkdir(parents=True)
                (sdl / target / "libSDL3.a").write_text("x", encoding="utf-8")

            removed = package_release.trim_windows_toolchain(toolchain)

            self.assertGreater(removed, 0)
            self.assertTrue((llvm / "bin" / "clang++.exe").is_file())
            self.assertTrue((llvm / "bin" / "libLLVM-23.dll").is_file())
            self.assertTrue((llvm / "x86_64-w64-mingw32" / "libfoo.a").is_file())
            self.assertTrue(
                (windows_libs / "libclang_rt.builtins-x86_64.a").is_file()
            )
            self.assertTrue((cmake / "bin" / "cmake.exe").is_file())
            self.assertTrue(
                (cmake / "share" / "cmake-4.5" / "Modules" / "module.cmake").is_file()
            )
            self.assertTrue((sdl / "x86_64-w64-mingw32" / "libSDL3.a").is_file())

            self.assertFalse((llvm / "bin" / "clangd.exe").exists())
            self.assertFalse((llvm / "bin" / "aarch64-w64-mingw32-clang.exe").exists())
            self.assertFalse((llvm / "bin" / "libpython3.14.dll").exists())
            self.assertFalse(
                (llvm / "bin" / "libclang_rt.asan_dynamic-x86_64.dll").exists()
            )
            self.assertFalse((llvm / "aarch64-w64-mingw32").exists())
            self.assertFalse((llvm / "python").exists())
            self.assertFalse((llvm / "include" / "ddk").exists())
            self.assertFalse(
                (windows_libs / "libclang_rt.asan-x86_64.a").exists()
            )
            self.assertFalse((cmake / "bin" / "cmake-gui.exe").exists())
            self.assertFalse((cmake / "bin" / "cpack.exe").exists())
            self.assertFalse((cmake / "bin" / "ctest.exe").exists())
            self.assertFalse((cmake / "doc").exists())
            self.assertFalse((cmake / "share" / "cmake-4.5" / "Help").exists())
            self.assertFalse((sdl / "i686-w64-mingw32").exists())


if __name__ == "__main__":
    unittest.main()
