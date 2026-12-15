# Verification: how "done" is decided

This project follows one rule above all others: a change is done only when a
machine can decide that it is correct. This page lists, per area, what is
compared, against what, and what has to pass. Anything not listed here is not
verified, and should be treated as untested rather than assumed working.

## Input identity

| What | Compared against | Gate |
| --- | --- | --- |
| Game ROM | Kirby Mass Attack (USA) SHA-1 `90052239cb1598da0a44ce70d516fb82bd1a83d5` | The Android build service and the runner refuse a different dump. |
| ARM9/ARM7 BIOS, firmware | Documented SHA-1 values in [BUILDING.md](BUILDING.md) | `python tools/verify_inputs.py --dir bios` |

## Bank generation

| What | Compared against | Gate |
| --- | --- | --- |
| Generated bank code | Live bytes of the running game | `--validate-live-bytes` in the recompiler; a bank whose bytes do not match is rejected. |
| Bank inventory | The 56-bank manifest for this title | `banks.txt` is written with every build; missing or extra modules are visible in `bank count` lines and the log. |
| Linked modules | Read-only requirement of Android's dynamic-code policy | Every bank is `chmod 0444` after linking; a failed chmod fails the build. |

## Runtime behaviour (differential)

The interpreter is the independent oracle. The same deterministic session is
run twice:

1. with the native banks;
2. with every non-BIOS dispatch forced through the Tier-3 interpreter
   (`NDS_FORCE_TIER3=1`).

Presented frames are recorded as digests (`NDS_FRAME_HASH=1`) and read back
through the debug server (`frame_digests`). The check passes only when both
legs produced the same number of digests and every frame matches on epoch,
top/bottom/HD hashes and widths.

```sh
python work/android/differential.py --frames 300 --label <name>
```

The result is written to `work/android/measurements/differential-<name>.json`.
A failure names the first frame that diverges, which is the frame to bisect
from. This is the gate any code-generation change (QBE, TCC, clang) must pass
before it is trusted.

Recorded results (600 frames, identical `frame_fnv` on both cores):

| Bank set | Result | File |
| --- | --- | --- |
| clang-relinked | PASS | `differential-main-clang-600.json` |
| QBE hot banks (main/ov34/boot) | PASS | `differential-qbe-hot-600.json` |

## Savestates

| What | Compared against | Gate |
| --- | --- | --- |
| Export/import round trip | The exported state itself | Byte-identical re-export after import; slot previews decode to the same image. |
| Cross-build identity | The same state exported by two builds | Byte comparison; used when a bank change must not alter emulation state. |
| Flash save reattach | Guest flash program/erase after a state load | A host flush on a loaded dirty state writes nothing; the next real flash write commits the restored branch and the new byte (serve-mode probe, 2026-12-14). |

## Performance

| What | Compared against | Gate |
| --- | --- | --- |
| Heavy cutscene window | The recorded baseline in `work/android/measurements/` | Mean frame time over the same sample range; see [android-performance.md](android-performance.md). |

Performance is a diagnostic, not a correctness gate: one measurement per
change, no matrices or repeated benchmark legs (workspace validation policy).

## Packaging and artefacts

| What | Compared against | Gate |
| --- | --- | --- |
| Unit and source tests | `tests/` | `python -m pytest tests` (159 tests). |
| Headless end-to-end smoke | Title to Green Grounds path | `python tools/smoke_test.py` on desktop. |
| Release APK | Signed by the release key, declared version | `apksigner verify --print-certs`, `aapt dump badging`. |
| Android source snapshot | The binaries in the APK | `tools/package_android_source.py` includes the exact toolchain and sources; notices in `licenses/`. |
| License boundary | `recompiler/src` must not leak into the runner | `tests/test_license_boundary.py`. |
| Android build cache | ROM SHA-1, bank config bytes, `libnds_recompile.so`/`libtcc.so` contents, generated-file lists | Recompile stamps and object-cache keys must match all inputs; the QBE denylist records name+size+SHA-1. A cache hit is only accepted after every listed generated file exists. |

## Compatibility matrix (Android build)

The states mean: **works** - exercised and observed passing; **scripted** -
only machine-driven runs, no human play; **not tested** - no evidence.

| Area | State | Evidence |
| --- | --- | --- |
| Boot to title / intro | works | 60 fps runs recorded in this workspace |
| Cutscene heavy window | works | 60 fps with the clang bank set |
| Bank vs interpreter differential | works | 600 frames identical for clang and for QBE hot banks |
| On-device ROM build (QBE + TCC fallback) | works | 56-bank build completes, banks load |
| Savestate save/load | works | Owner-confirmed run |
| ARM7 runtime banks | works | Boot verified after the `mul` assembler fix |
| Full campaign gameplay | not tested | Outside the validation budget |
| Multiplayer | not tested | Outside the validation budget |
| Other Android devices | not tested | Only the A16 test device is available |
| iOS / other platforms | not applicable | Not a target |

Update this matrix when evidence changes; an untested row is not a promise.

## Supported hardware envelope

| Platform | Validated envelope | Not validated |
| --- | --- | --- |
| Android | arm64, Android 9+; on-device build on a 3.5 GB RAM phone (Galaxy A16, Exynos 1330, Mali-G68, Android 16) | Less than 3.5 GB RAM; non-Mali/Adreno GPUs; 32-bit-only devices |
| Android 3D | OpenGL ES 3.2 compute renderer, including drivers without `GL_EXT_shader_implicit_conversions` (>= 8 SSBO bindings) | Devices falling back to threaded software 3D for 60 fps in 3D-heavy scenes |
| Desktop | Windows 10/11 x64, Linux x64, macOS 13+ | Other architectures |

The software 3D fallback keeps devices without ES 3.2 working, but 60 fps in
3D-heavy scenes is only demonstrated on the accelerated path.

