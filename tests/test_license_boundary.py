#!/usr/bin/env python3
"""Guard the GPL/PolyForm boundary between the runner and recompiler.

The runner is a GPL-3.0-or-later combined work because it links vendored
melonDS code. The recompiler tree is PolyForm Noncommercial 1.0.0, except for
the MIT-licensed ``recompiler/armv4t`` and ``recompiler/support`` helpers.
PolyForm source must not be compiled into the runner.
"""

from __future__ import annotations

import io
import re
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NDSRECOMP = ROOT / "third_party" / "ndsrecomp"
RECOMPILER_HEADER = NDSRECOMP / "recompiler" / "src" / "codegen_identity.h"
RUNNER_SRC = NDSRECOMP / "runner" / "src"
BOUNDARY_PATCH = (
    ROOT / "patches" / "ndsrecomp" / "0003-runner-mit-codegen-identity.patch"
)
POLYFORM_DIRS = ("recompiler/src", "recompiler/finder")
MIT_DIRS = ("recompiler/armv4t", "recompiler/support")


def has_boundary_fix(runner_src: Path) -> bool:
    """True when the runner already carries the local MIT identity header."""
    header = runner_src / "codegen_identity.h"
    overlay = runner_src / "live_overlay.cpp"
    if not header.is_file() or not overlay.is_file():
        return False
    text = overlay.read_text(encoding="utf-8", errors="replace")
    local_include = re.search(
        r'^\s*#\s*include\s+"codegen_identity\.h"', text, re.MULTILINE)
    old_include = re.search(
        r'^\s*#\s*include\s*[<"][^>"]*'
        r'recompiler/src/codegen_identity\.h[>"]',
        text,
        re.MULTILINE,
    )
    return bool(local_include and not old_include)


def patched_runner_src(destination: Path) -> Path:
    """Export the pinned runner sources and ensure the MIT boundary fix exists.

    Older submodule revisions needed ``0003`` applied by the build tooling;
    the current pinned revision already carries it. Accept either and always
    test a tree with the boundary fix present.
    """
    archive = subprocess.run(
        ["git", "-C", str(NDSRECOMP), "archive", "HEAD", "runner/src"],
        check=True,
        capture_output=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        try:
            tar.extractall(destination, filter="data")
        except TypeError:  # Python < 3.12
            tar.extractall(destination)
    source = destination / "runner" / "src"
    if not has_boundary_fix(source):
        subprocess.run(["git", "init", "-q"], cwd=destination, check=True)
        subprocess.run(["git", "apply", str(BOUNDARY_PATCH)],
                       cwd=destination, check=True)
    return source


def read_identity(path: Path) -> tuple[int, str]:
    text = path.read_text(encoding="utf-8")
    version = re.search(r"kCodegenVersion\s*=\s*(\d+)\s*;", text)
    prefix = re.search(r'kCodegenIdentityPrefix\s*=\s*"([^"]+)"\s*;', text)
    if version is None or prefix is None:
        raise AssertionError(f"cannot read codegen identity from {path}")
    return int(version.group(1)), prefix.group(1)


@unittest.skipUnless(
    (NDSRECOMP / "runner" / "src" / "live_overlay.cpp").is_file(),
    "ndsrecomp submodule not checked out",
)
class LicenseBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._folder = tempfile.TemporaryDirectory()
        cls.runner_src = patched_runner_src(Path(cls._folder.name))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._folder.cleanup()

    def test_runner_identity_matches_recompiler(self) -> None:
        self.assertEqual(
            read_identity(self.runner_src / "codegen_identity.h"),
            read_identity(RECOMPILER_HEADER))

    def test_runner_identity_header_is_mit(self) -> None:
        text = (self.runner_src / "codegen_identity.h").read_text(
            encoding="utf-8")
        self.assertIn("SPDX-License-Identifier: MIT", text)

    def test_runner_does_not_include_polyform_source(self) -> None:
        offenders: list[str] = []
        include = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]')
        for source in sorted(self.runner_src.rglob("*")):
            if source.suffix not in {".c", ".cc", ".cpp", ".h", ".hpp"}:
                continue
            for number, line in enumerate(
                    source.read_text(encoding="utf-8", errors="replace")
                    .splitlines(), 1):
                match = include.match(line)
                if not match:
                    continue
                target = match.group(1).replace("\\", "/")
                if any(fragment in target for fragment in POLYFORM_DIRS):
                    offenders.append(
                        f"{source.relative_to(self.runner_src)}:"
                        f"{number}: {target}")
        self.assertEqual(offenders, [], "PolyForm source included by the runner")

    def test_live_overlay_uses_runner_local_header(self) -> None:
        text = (self.runner_src / "live_overlay.cpp").read_text(
            encoding="utf-8")
        self.assertIn('#include "codegen_identity.h"', text)
        self.assertIsNone(
            re.search(r'^\s*#\s*include\s*[<"][^>"]*'
                      r'recompiler/src/codegen_identity\.h[>"]',
                      text, re.MULTILINE))

    def test_upstream_license_boundary_files_exist(self) -> None:
        for name in ("LICENSE", "LICENSE-GPL", "LICENSE-MIT"):
            self.assertTrue((NDSRECOMP / name).is_file(), name)
        self.assertIn("PolyForm Noncommercial License 1.0.0",
                      (NDSRECOMP / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("GNU GENERAL PUBLIC LICENSE",
                      (NDSRECOMP / "LICENSE-GPL").read_text(encoding="utf-8"))

    def test_license_patch_applies_to_pristine_runner(self) -> None:
        patch = ROOT / "patches" / "ndsrecomp" / "0003-runner-mit-codegen-identity.patch"
        self.assertTrue(patch.is_file())
        original = subprocess.run(
            ["git", "-C", str(NDSRECOMP), "show",
             "HEAD:runner/src/live_overlay.cpp"],
            check=True, capture_output=True,
        ).stdout
        pristine = original.replace(
            b'#include "codegen_identity.h"',
            b'#include "../../recompiler/src/codegen_identity.h"',
            1,
        )
        self.assertNotEqual(pristine, original)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "runner" / "src").mkdir(parents=True)
            (root / "runner" / "src" / "live_overlay.cpp").write_bytes(pristine)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(
                ["git", "apply", str(patch)], cwd=root, check=True)
            overlay = (root / "runner" / "src" / "live_overlay.cpp").read_text(
                encoding="utf-8")
            self.assertIn('#include "codegen_identity.h"', overlay)
            self.assertTrue(
                (root / "runner" / "src" / "codegen_identity.h").is_file())

    def test_android_work_copy_has_the_same_boundary_fix(self) -> None:
        work = ROOT / "work" / "decov5" / "framework" / "ndsrecomp"
        if not work.is_dir():
            self.skipTest("Android work copy is not present")
        local_header = work / "runner" / "src" / "codegen_identity.h"
        self.assertTrue(local_header.is_file())
        self.assertEqual(read_identity(local_header),
                         read_identity(RECOMPILER_HEADER))
        overlay = (work / "runner" / "src" / "live_overlay.cpp").read_text(
            encoding="utf-8")
        self.assertIn('#include "codegen_identity.h"', overlay)
        self.assertIsNone(
            re.search(r'^\s*#\s*include\s*[<"][^>"]*'
                      r'recompiler/src/codegen_identity\.h[>"]',
                      overlay, re.MULTILINE))


if __name__ == "__main__":
    unittest.main()
