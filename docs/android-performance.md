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
  -DNDS_USE_GLES=ON \
  -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON
```

What the first port covers:

- `PlatformOGL.h` selects `<GLES3/gl32.h>` for the accelerated renderer.
- On Android the compute renderer uses an offscreen EGL pbuffer context, since
  SDL's renderer already owns the app's only native window. Frames are read back
  and presented through the existing software path.
- `ComputeHost` requests an ES 3.2 context and verifies the version plus the
  shader-storage-buffer limits; if those are missing it falls back to the
  software renderer. `GL_EXT_shader_implicit_conversions` is no longer required:
  shader sources use explicit int/uint conversions, and a driver that still
  rejects a shader triggers the same automatic fallback.
- Shader sources authored for `#version 430 core` are rewritten to
  `#version 320 es` with the required precision qualifiers. Presenter, upscale,
  and compute shaders all go through the same rewrite.
- The compute shader uses portable 64-bit multiply/add helpers instead of
  `umulExtended`/`uaddCarry`, and the binning state uses flat scalar arrays
  rather than atomics on dynamically indexed `uvec4` components, because some
  GLES drivers miscompile those.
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
Adreno 840 device. It has also been validated on a Galaxy A16 (Mali-G68) that
lacks `GL_EXT_shader_implicit_conversions`: the compute backend now renders
correctly there instead of falling back. The software renderer remains the
fallback for devices without ES 3.2 or enough shader storage buffer bindings.

## 4. Other runtime signals

The exported `kma-log.txt` also contains:

- `[fps] ... ms/frame ... underruns=...` for sustained pacing and audio health
- `[governor]` and `perf_governor` fields if the automatic quality governor
  engages
- `[sdl] audio driver: ...` and device setup lines

If the bank count and renderer are correct but the FPS lines still show a low
frame rate, the next step is to identify the scene and whether it is 3D-heavy
or sustained-load throttling.

## 5. Measured on-device compiler ceiling (Galaxy A16, 2026-12-14)

One diagnostic run on a Galaxy A16 (Mali-G68, 3.5 GB) loaded the same
Green Grounds Stage 1 savestate each time. These are scene measurements, not a
benchmark matrix:

| Bank set | FPS | `tier3_arm9` | `exec_arm9` | `exec_arm7` |
| --- | ---: | ---: | ---: | ---: |
| On-device QBE/TCC, boot bank skipped | ~26 | 14.4 ms | 9.8 ms | 9.2 ms |
| On-device QBE/TCC, boot bank split in 4 | 19–21 | 0.9 ms | 32–36 ms | 9.5 ms |
| Host clang banks (development reference) | 48.8 | 0.7 ms | 11.8 ms | 4.2 ms |
| Host clang banks + big-core pinning | 56.6 | 0.7 ms | 10.1 ms | 3.6 ms |

The boot block is the deciding case. Its dense `arm9_boot` bank is 27,698
functions; TCC's ARM64 linker cannot emit it as one module (the BL to the PLT
overflows the ±128 MB range), so the build splits it into four modules. The
generated QBE/TCC boot code then runs the block **slower than the Tier-3
interpreter**: ~32 ms versus 14 ms. Raising the QBE cap to 600 MB only moved 13
of 32 boot shards from TCC to QBE and did not change the frame rate. The boot
bank is therefore skipped again; the interpreter runs that block correctly and
faster.

The A16's `energy_aware` governor was leaving the single-threaded emulator on
the 2.0 GHz little cores (cpu0–5). Pinning the emulation thread to the 2.4 GHz
prime cores (cpu6/7, selected from `cpu_capacity`) cut the same clang-bank
scene from 20.5 ms to 17.6 ms — **48.8 → 56.6 FPS**. The pin is applied after
SDL creates its audio/render threads, so only the emulation thread moves. It is
enabled by default on Android and can be disabled with
`NDS_CPU_AFFINITY=0` in `files/env`.

The remaining on-device cost is the in-app compiler, not the renderer or the
bank loader. `present` stays ~1.7 ms and `raster2d`/`gpu3d` stay under 1 ms in
all three runs. Closing the gap to the clang numbers requires a better
on-device backend (clang or a complete ARM64 JIT), not another bank-cache or
cap tweak. The remaining ~1–2 ms on the clang reference is the target for
`-O3`/LTO, the flat-execution performance model, and hot-function work.

The shipped bank format is `4` so an installation built against the previous
codegen rebuilds once; see section 6 for the current on-device build.

## 6. On-device clang and device PGO (2026-12-14)

The QBE/TCC ceiling above is a compiler-quality ceiling, not a loader or
renderer one. The app now carries a clang frontend that is `dlopen`ed, not
exec'd, and drives the same `-cc1` code generation as the host build:

- Toolchain: Termux clang 21.1.8 plus matching libc++/libLLVM, pinned by
  SHA-256. The ~65 MB toolchain is downloaded from the Termux repository on
  first use; the 56 KB driver (`libclangdrv.so`) is shipped in the APK because
  it is built against exactly those pinned libraries. `dlopen` is required
  because Android does not allow executing a compiler from app storage.
- Hot banks (the dense ARM9 boot bank, ARM9 main/overlays, ARM7 main and its
  runtime banks) compile through clang; the rest stay on QBE/TCC. A clang
  failure falls back to QBE/TCC for that shard.
- Flags: `-O2 -target-cpu cortex-a78 -fhalf-no-semantic-interposition` and
  `-DNDS_STATIC_CPU=0/1`. The static-CPU define folds the per-instruction
  `g_nds_active` test the host build always set. Device-built objects are
  byte-identical to a host LLVM 21.1.8 `-cc1` build with the same arguments.
- Device PGO: instrumented boot/ARM7 banks were run on the A16 in the heavy
  scene, the counters were merged with `llvm-profdata merge --sparse`
  (148 MB full -> 26.5 MB sparse -> 354 KB gzip), and the sparse profile is
  shipped as an APK asset and applied with
  `-fprofile-instrument-use-path`. It is a hotness map of the generated
  functions (names, CFG hashes, counters), not ROM content.

Same-scene, same-device measurements (Green Grounds Stage 1, 7-8 two-second
samples per run, alternating A/B with 25 s cool-downs). The A16's
`energy_aware` governor drifts between 2.0 and 2.4 GHz, so only runs from the
same session are comparable:

| Bank set | FPS (median) | `exec_arm9` | `exec_arm7` |
| --- | ---: | ---: | ---: |
| On-device QBE/TCC (0.2.0) | ~26 | 9.8 ms | 9.2 ms |
| On-device clang, first integration | 45-47 | 12.9 ms | 4.2 ms |
| + static CPU / A78 / interposition flags | 49.9-51.0 | 11.0 ms | 4.2 ms |
| + boot-bank PGO | 57.9 | 8.7 ms | 4.2 ms |
| + ARM7-bank PGO | **59.7-60.0** | 8.3 ms | 2.6 ms |

At 60 FPS the frame budget is 16.7 ms; the measured split is about 8.3 ms
ARM9, 2.6 ms ARM7, 1.6 ms present+swap, 1.5 ms raster/GPU/geometry and 1.0 ms
scheduler. When the governor holds 2.0 GHz instead of 2.4 GHz the same banks
report 40-44 FPS, which is why the governor state must be recorded with any
Android frame-rate claim.

Build time on the A16: a full first build now measures **38.9 minutes**
(every bank recompiled and compiled from scratch, including the cold QBE
banks), down from 47 minutes in the cached layout and about 57 minutes for an
equivalent full run of the old layout. The clang workers use a memory-aware
pool: concurrency is bounded by estimated child RSS (source size / 6, budget
1.5 GB of the 3.5 GB phone), so the 4.3 MB boot shards run two at a time while
smaller shards fill the leftover budget on the little cores; each worker is
pinned to its own core (prime cores first) and the longest body shards start
first. The boot and `overlay_00` bodies are split into 64 shards (previously
32), halving peak per-shard RSS and allowing four to five shards to compile
concurrently. The split costs nothing measurable at runtime: 59.8 FPS median
with `exec_arm9` 7.98 ms, same as the 32-shard build (7.9 ms).

Rejected build-time shortcuts: moving the ARM9 main/overlay banks back to
QBE/TCC drops the heavy scene to 52.4 FPS (`exec_arm9` 12.1 ms), so those
banks must stay on clang; precompiled headers cut compile time but change
codegen (12 profile-hashed functions diverge), so they are not used.
JIT remains disabled in shipped configurations.

## Reporting

Use **SHARE LOGS** in the in-game **☰ → OPTIONS** menu or on the build screen. The report
includes device/ABI information, bank permissions, `kma-log.txt`, `build.log`,
and the bank manifest. See [android-logs.md](android-logs.md).
