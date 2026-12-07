# Plan

## Goal

A native PC port of *Kirby Mass Attack* (Nintendo DS, USA) that runs on Windows, macOS and Linux without an emulator. The game's ARM9 and ARM7 code is statically recompiled to C and linked against a small native runtime that replaces the DS hardware and services.

## Approach

The project targets the Nintendo DS static-recompilation path, using [ndsrecomp](https://github.com/RetroPortingToolKit/ndsrecomp) as the starting framework. The runtime needs to cover:

- ARM946E-S (ARM9) and ARM7TDMI (ARM7) execution
- 4 MB shared main RAM, TCM, CP15, caches
- IPC FIFO, IPCSYNC, IRQ, DMA, timers
- 2D PPU: backgrounds, sprites, affine layers, windows, blending, palettes
- Touchscreen, buttons, microphone where required
- Cartridge save device
- NitroSDK filesystem access from the user's dump
- Audio output

The game is 2D and touch-heavy, so the 3D pipeline is not on the critical path. The two known risks are the 51 overlays (some code is copied into RAM at runtime) and the minigames' touch/microphone behaviour.

## Inputs

The repository never contains game data. Two kinds of local inputs are used:

- The player's Kirby Mass Attack dump (USA).
- The ARM9/ARM7 BIOS dumps, and optionally the exact firmware image, under
  `bios/`. See [`bios/README.md`](../bios/README.md) for the expected hashes.

`tools/verify_inputs.py` checks the BIOS/firmware hashes without copying the
files anywhere else.

## Milestones

### 0. Research

- [x] Parse the NCSD/NDS header, ARM9/ARM7 images, FAT and overlay table.
- [x] Map the boot entry path and every overlay static-init table with the static tracer.
- [ ] Trace the title screen and first level in melonDS.
- [ ] Record the 2D PPU features each scene uses.

### 1. Runtime

- [x] Add the native ROM model, memory bus and overlay load plan with tests.
- [x] Link the ndsrecomp execution backend and run the ARM9/ARM7 images.
- [x] Bring up the memory map, IPC, IRQ, DMA and timers needed by the boot path (via ndsrecomp).
- [ ] Add a melonDS-based differential oracle for memory and frame comparisons.

### 2. Boot

- [x] Reach the Nintendo logo, health-and-safety screen and title screen.
- [x] Handle touch input and the first menu transitions.
- [x] Capture the first native frame.

The verified boot path still needs the exact `ae22de59...` firmware image; the
current bring-up uses an explicit `MACg` image. See
[`bringup.md`](bringup.md).

### 3. Renderer

- [x] Backgrounds, sprites and the HUD render through the first level.
- [x] Green Grounds Stages 1-2 render at a stable 60 FPS.
- [ ] Audit text, affine, extended affine and bitmap modes against the oracle.
- [ ] Verify blending, colour effects, windows and palettes.
- [ ] Dual-screen composition and a configurable window layout.

### 4. Input

- [x] Map the stylus to the bottom-screen level and menu flow.
- [x] Map buttons to the keyboard and detect SDL controllers.
- [ ] Add remapping, dead zones and a controller-friendly menu path.

### 5. Audio

- [x] Bring up the ARM7 sound path.
- [x] Run the ARM7 sound engine natively from its runtime load base.
- [ ] Verify music, effects and any microphone-driven minigames.

### 6. Save

- [x] Detect the cartridge save type and size (256 KiB flash).
- [x] Verify save read/write round-trip in-game (file survives relaunch).
- [x] Store saves in the work/state folder.
- [x] Add raw import/export and timestamped backups (`tools/save_tool.py`).
- [x] Add conversion for common emulator save formats.

### 7. Main game

- [x] Green Grounds Stages 1-2 and zone transitions play at a stable 60 FPS.
- [x] All five islands and the tested boss fights play at a stable 60 FPS.
- [ ] Full completion and medal sweep.
- [ ] Every menu, story transition and unlock edge case.

### 8. Minigames

- [x] All sub-games launch and play at a stable 60 FPS.
- [ ] Every mode, score condition and microphone feature.

### 9. Release

- [x] Launcher/builder (GUI, `--prepare`, `--play`) and `recomplauncher.json`.
- [x] Keyboard/controller layout presets and launcher logs.
- [x] Tag-driven Windows release packaging with LLVM-MinGW + SDL3.
- [x] Bundle the build toolchain and produce a portable Windows release zip.
- [x] Windows, macOS and Linux builds.
- [x] Launcher, settings, controller mapping and save management.
- [x] Packaging and legal notices.
- [x] Mods folder and IPS/BPS ROM patch loader.
- [x] Android arm64 APK with on-device extraction, recompilation, TCC compilation and play.

## Non-goals

- Shipping game data.
- Online play or StreetPass/Download Play in the first release.
- A matching decompilation. This is a static-recompilation port; a decomp can come later if preservation work needs it.

## Licensing note

`ndsrecomp` is released under the PolyForm Noncommercial License 1.0.0, and its combined runtime is GPL-3.0-or-later because it links vendored melonDS. Any code taken from it keeps those terms; the MIT license in this repository covers only original code.

The boundary is recorded in [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) and the license texts are in [`licenses/`](../licenses/). The runner no longer includes PolyForm recompiler source: `runner/src/codegen_identity.h` is an MIT-licensed copy of the two values the runner needs, and `tests/test_license_boundary.py` fails if a `recompiler/src` or `recompiler/finder` include returns. The Android APK ships the GPL runner and the PolyForm recompiler as separate shared libraries, plus a corresponding-source archive. Every desktop folder, portable archive and installer carries the same notices and license texts, including licenses preserved from trimmed toolchains. The desktop launcher and both Android screens expose a `LICENSES` view. Distribution stays noncommercial and includes the upstream notices.

This is an engineering compliance position, not legal advice. A legal review is still recommended before any commercial distribution; commercial use of the PolyForm-covered recompiler/tooling needs a separate license from the ndsrecomp copyright holder.

## Legal

No game code, assets, ROMs or keys are committed. Every build uses the player's own dump.
