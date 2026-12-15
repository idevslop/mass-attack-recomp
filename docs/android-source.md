# Android corresponding source

The Android APK is assembled from the work tree, not from the pinned desktop
submodule. The release archive includes:

- `work/android/java/` — activities, settings, notices, log export
- `work/android/build_jni.cpp` — on-device recompiler/TCC build service
- `work/decov5/framework/ndsrecomp/` — the runner used for `libmain.so`
- `work/android/tcc-src/tinycc-mob/` — TinyCC
- `work/android/build_apk.py`, `rom_extract.cpp`, notices and licenses

## Runner entry and bank loader

Two files were missing from the v0.1.1 archive because they were untracked in
the work copy:

- `runner/src/android_entry.cpp` — `SDL_main`, Android paths, `kma-log.txt`,
  runner arguments, frontend FPS monitor, JNI setters
- `runner/src/bank_module.cpp` — manifest loader for the generated bank
  modules

They are now part of the work tree and `runner/CMakeLists.txt` adds them only
for `ANDROID`. On Android the generated desktop `title_bank_registry.cpp` is
not compiled; `bank_module.cpp` registers the on-device `g_dispatch_<bank>`
tables after `dlopen`.

The loader deliberately does not use `nds_bank_module_register`: the current
recompiler output exports `g_dispatch_<bank>` / `g_dispatch_<bank>_len`, not
that older entry point. Using the dispatch tables is also what makes the
on-device banks load at all.

## v0.1.1 source gap (resolved for 0.1.2)

The v0.1.1 `libmain.so` was built from a `frontend.cpp` that contained Android
touch controls, display-mode handling and live screen-layout code
(`g_android_display_mode`, `g_android_side_by_side`, `g_android_touch_controls`,
`android_touch::*`). That code is present in the compiled object but not in the
current `work/decov5` source or the source archive.

Adding `android_entry.cpp` and `bank_module.cpp` makes the next build's source
tree self-contained for the entry and bank path, but it does **not** make the
already-published v0.1.1 binary byte-reproducible. The current source rebuild
therefore:

- keeps the startup screen layout (`--screen-layout stacked|side_by_side`)
  and applies layout changes live after the surface rotates;
- removes the old display-mode and on-screen-controls rows, because their
  native implementation is not in the source tree;
- keeps stylus/touch input (the normal Mass Attack control path) unchanged.

The old v0.1.1 APK still has those native controls. If they must be restored in
a later build, recover the frontend block from the v0.1.1 binary or reimplement
it before release.

The current source also contains the GLES 3D compute backend, the Android
EGL pbuffer readback path and `--screen-scale fit|integer`. Build the release
runner with `-DNDS_ENABLE_COMPUTE_RENDERER=ON
-DNDS_ACCELERATED_RENDERER=COMPUTE -DNDS_USE_GLES=ON
-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON`; the resulting
`libmain.so` links `libGLESv3.so` and `libEGL.so`. The 0.1.2 build reconfigured
CMake and rebuilt `libmain.so` and `libbuild.so` from this source tree. LTO is
enabled for release Android builds because the software 3D fallback is CPU
bound on lower-end devices.

`build_libbuild.ps1` rebuilds the in-process build service from
`build_jni.cpp`, `rom_extract.cpp`, the SHA-1 helper and the QBE tool objects.

## On-device build cache

`build_jni.cpp` keeps four persistent acceleration artifacts in the app's
private `files/` directory:

- `qbe-cap-skip.txt`: bank shards whose QBE stage exceeded the per-child RSS
  cap, with their size and SHA-1. Matching shards go straight to TCC next time.
- `obj/`: one object per generated shard, reused when it is newer than the
  source, its generated header and the shared include headers. The
  `obj/.cache-key` stamp invalidates the cache when the compiler inputs change.
- `banks_c/.<bank>.recompile`: the recompiler output stamp for that bank,
  keyed by ROM SHA-1, config contents and the `libnds_recompile.so` identity.
  A matching stamp skips `nds_recompile` and keeps the existing shards.
- `banks/`: the linked, read-only bank modules.

The driver compiles independent shards with two forked workers and a 350 MB
per-child cap. On Android's direct-boot path it also skips the ROM boot-block
bank (`kma_arm9_boot`), which is never executed and cannot be linked by TCC;
the manifest keeps a zero-byte placeholder for compatibility. Deleting
`banks/`, `banks_c/`, `obj/`, `images/` and `qbe-cap-skip.txt` forces a clean
first build.
