# Android performance notes

This is a static code review of the Android path after a report that the game
ran poorly on a Xiaomi 25053PC47G (SM8735, 11 GB, Android 16). No benchmark or
gameplay matrices were run; the project policy treats those as owner-requested
validation, not routine checks. The exported log is the evidence that confirms
or rejects each item.

## 1. Generated banks were writable (most likely cause)

`work/android/build_jni.cpp` compiles each bank with TCC and links a shared
module under the app's private `files/banks` directory. Android 14+ requires
dynamically loaded code to be **read-only**, but TCC creates the files writable.

If the linker refuses them, `bank_module.cpp` logs:

```
[banks] dlopen(...) failed: ...
[banks] manifest registered=0 failures=56
```

and the game runs from the Tier-3 interpreter. That is a large, device-wide
slowdown, not a small frame-time regression.

There was a second loader bug: the old `bank_module.cpp` looked for an
`nds_bank_module_register` export that the recompiler does not emit. The
generated modules export `g_dispatch_<bank>` and `g_dispatch_<bank>_len`
instead, so every bank was rejected even when the file permission was right.
The reconstructed loader registers those tables directly.

Fix:

- `build_jni.cpp` removes the old module before linking and `chmod`s the new
  module to `0444`.
- `KmaBanks` marks existing modules read-only before either activity starts a
  native session, so an already-built v0.1.1 installation is repaired on the
  next PLAY without rebuilding.
- A rebuild can still replace the module because it is removed first.
- `bank_module.cpp` registers `g_dispatch_<bank>` + length directly.

The exported report lists every bank module as `writable` or `read-only`; a
correct build shows `read-only` and `[banks] manifest registered=56 failures=0`
on a 56-bank USA build.

## 2. Renderer selection

`create_renderer()` used to try `direct3d`, then SDL's default, then software.
On Android there is no Direct3D, and if the default landed on the software
renderer every present ran on the CPU. The Android path now tries `opengles2`
and SDL's `gpu` renderer explicitly before the default, and logs failures.

The runtime log line to check is:

```
[sdl] render driver: ...
```

A hardware driver (`opengles2`, `gpu`, `vulkan`) is expected. `software` is a
confirmed present-path problem.

## 3. 3D renderer

Before 0.1.2, the Android build set `NDS_ENABLE_COMPUTE_RENDERER=OFF`, so the
melonDS threaded software rasterizer handled 3D. Most of Mass Attack is 2D, but
3D minigames can be CPU-bound. The old startup log said:

```
[gpu3d] OpenGL renderer not built; automatic fallback to threaded soft
```

The 3D worker now requests a high-priority thread before it starts; the soft
renderer was already threaded. If the bank count is correct and 3D scenes still
fall below 60 FPS, the real fix is a GLES hardware backend.

An opt-in GLES build of the existing compute renderer is now available:

```sh
cmake -S work/decov5/framework/ndsrecomp/runner -B work/android/runner-gles-build \
  -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=.../android.toolchain.cmake \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-28 \
  -DANDROID_STL=c++_static -DCMAKE_BUILD_TYPE=Release \
  -DNDS_SDL_BACKEND=SDL3 -DSDL3_DIR=.../sdl3-install/lib/cmake/SDL3 \
  -DNDS_ENABLE_COMPUTE_RENDERER=ON \
  -DNDS_ACCELERATED_RENDERER=COMPUTE \
  -DNDS_USE_GLES=ON
```

What the first port covers:

- `PlatformOGL.h` selects `<GLES3/gl32.h>` for the accelerated renderer.
- On Android the compute renderer uses an offscreen EGL pbuffer context, since
  SDL's renderer already owns the app's only native window. Frames are read back
  and presented through the existing software path.
- `ComputeHost` requests an ES 3.2 context and verifies both the version and
  `GL_EXT_shader_implicit_conversions`; without either it falls back to the
  software renderer instead of failing shader by shader.
- Shader sources authored for `#version 430 core` are rewritten to
  `#version 320 es` with the precision qualifiers and implicit-conversion
  extension the desktop compiler applied by default. Presenter, upscale, and
  compute shaders all go through the same rewrite.
- Desktop-only `glMapBuffer`/`glGetTexImage` paths use
  `glMapBufferRange`/`glReadPixels`.
- `glBindFragDataLocation` and `GL_BGRA_INTEGER` have GLES alternatives; the
  presenter declares its fragment output location explicitly.

The build produces a `libmain.so` that links `libGLESv3.so` and `libEGL.so`.
To package that variant without touching the default build, pass it explicitly:

```sh
python work/android/build_apk.py --runner-lib work/android/runner-gles-build/libmain.so ...
```

The 0.1.2 release APK uses this GLES backend and was validated on a Snapdragon
Adreno 840 device. The software renderer remains the fallback for devices
without ES 3.2, `GL_EXT_shader_implicit_conversions`, or enough shader storage
buffer bindings.

## 4. Other runtime signals

The exported `kma-log.txt` also contains:

- `[fps] ... ms/frame ... underruns=...` for sustained pacing and audio health
- `[governor]` and `perf_governor` fields if the automatic quality governor
  engages
- `[sdl] audio driver: ...` and device setup lines

If the bank count and renderer are correct but the FPS lines still show a low
frame rate, the next step is to identify the scene and whether it is 3D-heavy
or sustained-load throttling.

## Reporting

Use **SHARE LOGS** in the in-game **?** or on the build screen. The report
includes device/ABI information, bank permissions, `kma-log.txt`, `build.log`,
and the bank manifest. See [android-logs.md](android-logs.md).
