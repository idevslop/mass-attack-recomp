#!/usr/bin/env python3
"""Checks for the Android diagnostics and bank-loading fixes.

These read the local Android work copy, which is not part of the source
checkout, so the test skips in a plain clone or CI.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID = ROOT / "work" / "android"
JAVA = ANDROID / "java" / "com" / "idevslop" / "massattackrecomp"


@unittest.skipUnless(ANDROID.is_dir(), "Android work copy is not present")
class AndroidDiagnosticsTests(unittest.TestCase):
    def test_share_logs_is_available_from_both_screens(self) -> None:
        self.assertTrue((JAVA / "KmaLogExport.java").is_file())
        game = (JAVA / "KmaSDLActivity.java").read_text(encoding="utf-8")
        build = (JAVA / "BuildActivity.java").read_text(encoding="utf-8")
        self.assertIn('"SHARE LOGS"', game)
        self.assertIn("KmaLogExport.share(this)", game)
        self.assertIn('"SHARE LOGS"', build)
        self.assertIn("KmaLogExport.share(this)", build)

    def test_exported_logs_are_not_deleted(self) -> None:
        export = (JAVA / "KmaLogExport.java").read_text(encoding="utf-8")
        self.assertNotIn("prune(activity)", export)
        self.assertNotIn("kma-logs-%.txt", export)
        self.assertNotIn("resolver.delete", export)

    def test_only_internal_diagnostic_logs_are_pruned(self) -> None:
        self.assertTrue((JAVA / "KmaInternalLogs.java").is_file())
        internal = (JAVA / "KmaInternalLogs.java").read_text(encoding="utf-8")
        self.assertIn("MAX_FILES_PER_FOLDER = 8", internal)
        self.assertIn("compile-", internal)
        self.assertIn("dispatch_candidates.log", internal)
        self.assertIn("performance-", internal)
        self.assertIn("isDiagnosticLog", internal)
        self.assertNotIn("kma-logs-", internal)
        game = (JAVA / "KmaSDLActivity.java").read_text(encoding="utf-8")
        build = (JAVA / "BuildActivity.java").read_text(encoding="utf-8")
        self.assertIn("KmaInternalLogs.prune(this)", game)
        self.assertIn("KmaInternalLogs.prune(this)", build)

    def test_build_driver_has_cached_parallel_levers(self) -> None:
        source = (ANDROID / "build_jni.cpp").read_text(encoding="utf-8")
        for marker in (
            "kCompileWorkers = 2",
            "kToolRssLimitKb",
            "qbe-cap-skip.txt",
            "recompile-cache",
            "object cache key changed",
            "qbe-cap recorded",
        ):
            self.assertIn(marker, source)
        self.assertTrue((ANDROID / "build_libbuild.ps1").is_file())

    def test_android_sources_are_reproducible(self) -> None:
        source = ROOT / "work" / "decov5" / "framework" / "ndsrecomp" / "runner"
        self.assertTrue((source / "src" / "android_entry.cpp").is_file())
        self.assertTrue((source / "src" / "bank_module.cpp").is_file())
        cmake = (source / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("src/android_entry.cpp", cmake)
        self.assertIn("src/bank_module.cpp", cmake)
        self.assertIn("add_library(nds_runner SHARED", cmake)
        self.assertIn('PREFIX "lib" OUTPUT_NAME "main"', cmake)
        bank = (source / "src" / "bank_module.cpp").read_text(encoding="utf-8")
        self.assertIn('"g_dispatch_" + bank', bank)
        self.assertIn("nds_register_dispatch", bank)

    def test_soft_3d_worker_requests_high_priority(self) -> None:
        gpu3d = (
            ROOT / "work" / "decov5" / "framework" / "ndsrecomp" / "runner"
            / "src" / "gpu3d.cpp"
        )
        if not gpu3d.is_file():
            self.skipTest("Android runner work copy is not present")
        text = gpu3d.read_text(encoding="utf-8")
        self.assertIn("SDL_SetCurrentThreadPriority", text)
        self.assertIn("SDL_THREAD_PRIORITY_HIGH", text)

    def test_gles_renderer_build_path_exists(self) -> None:
        runner = ROOT / "work" / "decov5" / "framework" / "ndsrecomp" / "runner"
        if not runner.is_dir():
            self.skipTest("Android runner work copy is not present")
        cmake = (runner / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("NDS_USE_GLES", cmake)
        self.assertIn("GLESv3", cmake)
        platform = (runner / "vendor" / "melonds" / "PlatformOGL.h").read_text(
            encoding="utf-8")
        self.assertIn("GLES3/gl32.h", platform)
        host = (runner / "src" / "melonds_compute" / "ComputeHost.cpp").read_text(
            encoding="utf-8")
        self.assertIn("SDL_GL_CONTEXT_PROFILE_ES", host)
        support = (runner / "vendor" / "melonds" / "OpenGLSupport.cpp").read_text(
            encoding="utf-8")
        self.assertIn("#version 320 es", support)
        self.assertIn("GL_EXT_shader_implicit_conversions", support)
        self.assertIn("AdaptShaderSource", support)
        self.assertIn("AdaptShaderSource", host)
        # Shader adaptation lives in OpenGLSupport; the host only calls it.
        self.assertIn("GL_MAX_SHADER_STORAGE_BUFFER_BINDINGS", host)
        upscale = (runner / "src" / "melonds_compute" / "TextureUpscale.cpp").read_text(
            encoding="utf-8")
        self.assertIn("AdaptShaderSource", upscale)
        present = (runner / "src" / "melonds_compute" / "PresentShaders.h").read_text(
            encoding="utf-8")
        self.assertIn("layout(location = 0) out vec4 outColor", present)
        self.assertIn("NDS_COMPUTE_EGL_PBUFFER", host)
        self.assertIn("eglCreatePbufferSurface", host)
        self.assertIn("SDL_GL_MakeCurrent(nullptr, nullptr)", host)
        gpu3d = (runner / "src" / "gpu3d.cpp").read_text(encoding="utf-8")
        self.assertIn("GL_MAP_READ_BIT", gpu3d)
        compute = (runner / "vendor" / "melonds" / "GPU3D_Compute.cpp").read_text(
            encoding="utf-8")
        self.assertIn("GL_MAP_READ_BIT", compute)
        shaders = (runner / "vendor" / "melonds" / "GPU3D_Compute_shaders.h").read_text(
            encoding="utf-8")
        self.assertIn("return uint(z0);", shaders)
        self.assertIn("const uint WorkDescsUnsortedStart = 0u;", shaders)

    def test_android_build_screen_is_vertically_centered(self) -> None:
        build = (JAVA / "BuildActivity.java").read_text(encoding="utf-8")
        self.assertIn("new ScrollView(this)", build)
        self.assertIn("setFillViewport(true)", build)
        self.assertIn("Gravity.CENTER_HORIZONTAL | Gravity.CENTER_VERTICAL", build)
        self.assertIn("setContentView(scroll)", build)

    def test_existing_banks_are_marked_read_only_before_play(self) -> None:
        self.assertTrue((JAVA / "KmaBanks.java").is_file())
        build = (JAVA / "BuildActivity.java").read_text(encoding="utf-8")
        play = build.split("private void play()", 1)[1]
        self.assertIn("KmaBanks.makeReadOnly(this);", play.split("}", 1)[0])
        start = build.split("private void startBuild()", 1)[1]
        self.assertIn("KmaBanks.makeWritable(this);", start.split("}", 1)[0])
        game = (JAVA / "KmaSDLActivity.java").read_text(encoding="utf-8")
        create = game.split("protected void onCreate(Bundle savedInstanceState)", 1)[1]
        self.assertLess(create.index("KmaBanks.makeReadOnly(this);"),
                        create.index("super.onCreate(savedInstanceState);"))

    def test_generated_modules_are_linked_read_only(self) -> None:
        source = (ANDROID / "build_jni.cpp").read_text(encoding="utf-8")
        self.assertIn("chmod(bank_path.c_str(), 0444)", source)
        self.assertIn("fs::remove(bank_path", source)

    def test_android_prefers_hardware_renderers(self) -> None:
        frontend = (
            ROOT / "work" / "decov5" / "framework" / "ndsrecomp" / "runner"
            / "src" / "frontend.cpp"
        )
        if not frontend.is_file():
            self.skipTest("Android runner work copy is not present")
        text = frontend.read_text(encoding="utf-8")
        self.assertIn('#if defined(__ANDROID__)', text)
        self.assertIn('SDL_CreateRenderer(window, "opengles2")', text)
        self.assertIn('SDL_CreateRenderer(window, "gpu")', text)

    def test_android_screen_controls_and_symbols(self) -> None:
        game = (JAVA / "KmaSDLActivity.java").read_text(encoding="utf-8")
        build = (JAVA / "BuildActivity.java").read_text(encoding="utf-8")
        self.assertIn("nativeSetScreenScale", game)
        self.assertIn("new LockIconView(this)", game)
        self.assertIn('setText("\\u2630")', game)
        self.assertIn("SCREEN SIZE: FIT TO SCREEN", game)
        self.assertIn("SCREEN SIZE: INTEGER SCALE", game)
        self.assertIn("setBackground(null)", game)
        self.assertNotIn("0x33111111", game)
        self.assertNotIn("restartGame", game)
        self.assertNotIn("recreate()", game)
        self.assertIn("overridePendingTransition(0, 0)", game)
        self.assertIn("overridePendingTransition(0, 0)", build)
        self.assertIn("SCREEN_ORIENTATION_UNSPECIFIED", build)
        self.assertNotIn("SCREEN_ORIENTATION_SENSOR_LANDSCAPE", build)
        open_build = game.split("private void openBuild", 1)[1].split(
            "private String readString", 1)[0]
        self.assertNotIn("FLAG_ACTIVITY_NEW_TASK", open_build)
        self.assertNotIn("FLAG_ACTIVITY_CLEAR_TASK", open_build)
        manifest = (ANDROID / "build_apk.py").read_text(encoding="utf-8")
        self.assertIn('android:launchMode="singleTask"', manifest)
        self.assertNotIn('android:launchMode="singleInstance"', manifest)
        build_activity = manifest.split(
            "com.idevslop.massattackrecomp.BuildActivity", 1)[1].split(
            "</activity>", 1)[0]
        self.assertIn('android:screenOrientation="unspecified"',
                      build_activity)
        change = game.split("public void onConfigurationChanged", 1)[1]
        self.assertIn("nativeSetScreenLayout(sideBySide ? 1 : 0);",
                      change.split("private void hideSystemBars", 1)[0])
        lock = game.split("class LockIconView", 1)[1]
        self.assertIn("KmaTheme.DIM", lock)
        runner = (ROOT / "work" / "decov5" / "framework" / "ndsrecomp"
                  / "runner")
        if not runner.is_dir():
            self.skipTest("Android runner work copy is not present")
        frontend = (runner / "src" / "frontend.cpp").read_text(encoding="utf-8")
        self.assertIn("NdsScreenLayout::SideBySide", frontend)
        self.assertIn("apply_presentation_logical_size", frontend)
        self.assertIn("runtime presentation", frontend)
        entry = (runner / "src" / "android_entry.cpp").read_text(encoding="utf-8")
        self.assertIn('"--screen-scale"', entry)
        main = (runner / "src" / "main.cpp").read_text(encoding="utf-8")
        self.assertIn('"--screen-scale"', main)

    def test_android_log_document_exists(self) -> None:
        self.assertTrue((ROOT / "docs" / "android-logs.md").is_file())


if __name__ == "__main__":
    unittest.main()
