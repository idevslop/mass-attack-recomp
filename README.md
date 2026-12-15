<p align="center">
  <img src="assets/readme/hero.png" alt="Mass Attack Recomp" width="100%">
</p>

<p align="center">
  <img src="assets/readme/rule.svg" alt="" width="72%">
</p>

<p align="center">
  <a href="#status"><img src="https://img.shields.io/badge/STATUS-PLAYABLE%2060%20FPS-111111?style=for-the-badge" alt="Playable at 60 FPS"></a>
  <img src="https://img.shields.io/badge/PLATFORM-WINDOWS%20%7C%20LINUX%20%7C%20MACOS%20%7C%20ANDROID-111111?style=for-the-badge" alt="Windows, Linux, macOS and Android">
  <img src="https://img.shields.io/badge/LICENSE-MIT-111111?style=for-the-badge" alt="MIT License">
  <a href="../../releases"><img src="https://img.shields.io/badge/DOWNLOAD-RELEASES-111111?style=for-the-badge" alt="Download releases"></a>
</p>

<p align="center">
  <a href="https://recomplauncher.com/game/mass-attack-recomp"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>
</p>

# Mass Attack Recomp

A native PC port of **Kirby Mass Attack** (Nintendo DS), built with
[ndsrecomp](https://github.com/RetroPortingToolKit/ndsrecomp). The game's ARM9
and ARM7 code is statically recompiled and runs natively on Windows, Linux,
macOS and Android — no emulator at runtime.

Bring your own USA (`TADE`) ROM. No BIOS or firmware dump is required.

> **Unofficial fan project.** Not affiliated with or endorsed by Nintendo or
> HAL Laboratory. No ROMs, BIOS/firmware dumps, game assets, saves or keys are
> included in this repository or its releases.

<p align="center">
  <img src="assets/readme/screenshot-launcher.png" alt="Mass Attack Recomp launcher" width="80%">
</p>

## Play

1. Download the build for your platform from [Releases](../../releases):
   **Windows** (`-Setup.exe`), **Linux** (`.run`), **macOS** (`.pkg`) or
   **Android arm64** (`.apk`).
2. Install and launch **Mass Attack Recomp**.
3. Select your USA ROM, press **Build** once, then **Play**. The first build
   usually takes about two minutes on desktop (a few minutes on Android);
   later launches start immediately.

The installers are unsigned. Windows SmartScreen may need **More info → Run
anyway**, and macOS may need the Gatekeeper steps below.

Default install locations: `%LOCALAPPDATA%\Programs\Mass Attack Recomp` on
Windows, `~/.local/share/kirby-mass-attack-recomp` on Linux, and
`/Applications/Mass Attack Recomp.app` on macOS.

### Android

The APK is fully in-app: the phone extracts, recompiles and compiles the game
from your own USA ROM. There is no PC step and no game data in the APK.

1. Open the `.apk` on the phone and allow installs from this source if prompted.
   Android 9 or newer on arm64 is required.
2. Launch **KMA Recomp**, tap **SELECT USA ROM**, and choose your own `TADE`
   ROM (`.nds` or `.zip`).
3. Tap **BUILD GAME DATA** and keep the screen on. Leave about **1.5 GB** free;
   the build screen is skipped on later launches.
4. Tap **PLAY**.

The **☰** button opens the settings panel: layout, screen size, licenses,
rebuild and resume. **SCREEN LAYOUT** follows device rotation (stacked in
portrait, side-by-side in landscape) and the lock icon pins it. Changes apply
live without restarting the game. **SCREEN SIZE** switches between fit-to-screen
and integer scaling. On-screen controls are opt-in because the game is
stylus-driven. If something goes wrong, tap **SHARE LOGS** in the in-game
**OPTIONS** menu or on the build screen; see
[docs/android-logs.md](docs/android-logs.md).

### macOS: if Gatekeeper blocks the installer

The `.pkg` and app are not signed or notarized, so macOS may refuse to open
them. Only bypass Gatekeeper for a download you trust from this project's
Releases page.

1. Try to open the `.pkg` once, then go to **System Settings → Privacy &
   Security** and click **Open Anyway** next to the blocked installer.
2. If that button is missing, clear the quarantine flag and reopen:
   ```sh
   xattr -d com.apple.quarantine ~/Downloads/MassAttackRecomp-*.pkg
   open ~/Downloads/MassAttackRecomp-*.pkg
   ```
3. If the installed app is blocked:
   ```sh
   sudo xattr -dr com.apple.quarantine "/Applications/Mass Attack Recomp.app"
   open "/Applications/Mass Attack Recomp.app"
   ```
   If it installed under your user folder instead, omit `sudo` and use
   `~/Applications/Mass Attack Recomp.app`.

The launcher finds the toolchain, SDL3 and recompiler automatically; there are
no compiler or SDL paths to configure. Windows bundles the compiler and SDL3;
Linux and macOS use the host compiler with bundled CMake and Ninja. The default
build folder is `C:\Users\<you>\Games\Kirby Mass Attack`, and it can be changed
in the launcher.

## Requirements

- Windows 10/11 x64, Linux x64 (glibc 2.35+), macOS 13+ (Intel or Apple
  silicon), or Android 9+ arm64.
- Android memory and GPU envelope: the on-device ROM build has been validated
  on a 3.5 GB RAM phone; less memory has not been validated. The accelerated
  compute renderer needs OpenGL ES 3.2 with at least 8 shader-storage buffer
  bindings; other devices use the threaded software renderer.
- Desktop source builds need the Xcode Command Line Tools on macOS, or
  `clang++`/`g++` plus SDL3/X11/Wayland/ALSA development packages on Linux.
- About 2 GB free for the first desktop build, or about 1.5 GB on Android, and
  a GPU with working SDL3 rendering (Direct3D, OpenGL or Metal; software
  rendering is a fallback).
- Kirby Mass Attack (USA, `TADE`), SHA-1
  `90052239cb1598da0a44ce70d516fb82bd1a83d5`, as a 128 MiB `.nds` dump or a
  `.zip` containing one. No BIOS or firmware dump is required.

The launcher verifies the ROM region and warns on an unknown dump, but still
attempts a build. The Europe version (`TADP`) is not supported.

## Status

| | |
|---|---|
| Story Mode, bosses and sub-games | Playable at 60 FPS in tested routes |
| Windows x64, Linux x64, macOS x64/arm64 | Playable at 60 FPS in tested routes |
| Android arm64 | Playable; builds from your ROM on the phone |
| Touch, audio and saves | Working |
| Recomp Achievements | 35-task Checklist, 1000 points |
| 100% completion and medal sweep | Not exhaustively tested |

Please report any remaining cutscene slowdown with the launcher log.

## Features

- Native static recompilation of the game's own ARM9 and ARM7 code, with no
  emulator at runtime.
- All five islands, story bosses and unlockable sub-games, with dual-screen
  rendering at a stable 60 FPS during gameplay in tested routes.
- All-in-app Android build: recompile and link on-device with no PC step and no
  game data in the APK.
- Recomp Achievements: the game's 35-task Checklist as a 1000-point
  RecompLauncher set, with save-safe unlock tracking.
- Mouse/stylus touch input, a keyboard-driven virtual stylus and controller
  support.
- Stacked, one-window side-by-side, or separate game windows, fullscreen,
  per-screen scaling, supersampling, texture upscaling and anti-aliasing, all
  adjustable live from a mobile-style `Esc` menu. The compute renderer is used
  on Windows and Linux; macOS uses software 3D because its OpenGL support stops
  at 4.1.
- 256 KiB flash saves with backup, raw/DeSmuME `.dsv` export,
  raw/`.dsv`/Action Replay `.duc` import, and IPS/BPS ROM patch mods.
- Automatic update check with an in-app downloader.

## Controls

Kirby Mass Attack is controlled with the touch screen during normal Story Mode
play, and the game only reads a small number of physical buttons.

| Input | Action |
|---|---|
| Mouse over the bottom screen | Stylus / touch |
| `Enter` or controller **Start** | Pause menu |
| `Q` / `W` or controller **LB** / **RB** | L / R in sub-games |
| `Esc` | In-game settings |
| Android touch screen / **☰** | Stylus / touch / settings |
| Launcher → **Remap Controls** | Rebind L, R and Start |

The D-pad and face buttons are unused during normal Story Mode play. Keyboard
and controller presets are available in the launcher.

## Settings, saves and mods

The launcher and the in-game `Esc` menu share the same display and control
settings: screen layout, window/per-screen scale, fullscreen mode,
supersampling, texture upscaling, anti-aliasing, virtual stylus, pointer
sensitivity and input presets. Game windows are fixed-size; use fullscreen or
the scale options rather than dragging an edge.

Saves are raw 256 KiB flash files at `state/kirby.sav` inside the build folder
(`work/launcher/state/kirby.sav` in a source checkout; private app storage on
Android). The launcher can back up and import them; the previous save is backed
up before an import. `tools/save_tool.py export --out kirby.dsv --format dsv`
writes a DeSmuME-compatible save.

The `Esc` menu's **Saves** page shows a 5x2 grid like the Android build:
the read-only `AUTO` slot plus user slots 1-9, each with a thumbnail preview
when a state exists (stored in `slotNN.preview` next to `slotNN.nss`). Select a
tile and press Enter to choose **Save state** or **Load state** (AUTO only
offers **Load state**). Save files live beside the flash save, one per slot
under `state/<ROM SHA-1>/slotNN.nss`; `F1`-`F12` load and `Shift`+`F1`-`F12`
save without opening the menu. **Autosave on close** writes
the `Auto` slot when the game exits, **Autoload on open** restores it at
startup, and both choices persist in `launcher-settings.json`. Save states are
tied to the exact build and ROM, so rebuilds do not silently load stale states.
Loading a state starts the session with flash persistence detached, so quitting
without an in-game save cannot overwrite the canonical `kirby.sav` with a
rolled-back branch. The first in-game save (flash program/erase) after loading
reattaches persistence and writes the restored branch normally.

Mods live in `<data>/mods`, one folder per mod, with optional `mod.toml`
metadata and `.ips`/`.bps` patches. Changing mods forces a rebuild and never
modifies your original ROM. See [docs/mods.md](docs/mods.md) for the format and
ordering rules. Mods are desktop-only for now.

## Troubleshooting

- **The first build is slow.** The game is recompiled from your ROM on first
  launch; later launches are immediate. On Android the same build runs on the
  phone and is skipped once the banks are ready.
- **Android install or performance problems.** Allow installs from the app used
  to open the APK, and use **☰ → OPTIONS → SHARE LOGS** for performance or
  bank-loading issues. The report includes the render driver, bank counts, FPS
  lines and module permissions. See [docs/android-logs.md](docs/android-logs.md).
- **The launcher cannot find build tools.** Use the installer package, where
  the tools are bundled, or install CMake, Ninja and a supported compiler. See
  [Building from source](#building-from-source).
- **macOS says the installer cannot be verified.** See
  [macOS: if Gatekeeper blocks the installer](#macos-if-gatekeeper-blocks-the-installer).
- **The window cannot be resized.** Use fullscreen or the scale options in the
  launcher or the `Esc` menu.
- **"Failed to load Python DLL" after updating.** Delete the stale
  `%TEMP%\_MEI*` folders and `%LOCALAPPDATA%\idevslop\Mass Attack Recomp`, then
  reinstall from [Releases](../../releases). Saves and ROM builds are
  unaffected.
- **Cutscene slowdown or audio crackle.** Report it with your platform and the
  launcher log at `<build folder>/logs/launcher.log`.

## Building from source

You need Python 3.12, CMake, Ninja and a supported C++ compiler. Clone with the
pinned submodules:

```sh
git clone --recurse-submodules https://github.com/idevslop/mass-attack-recomp.git
cd mass-attack-recomp
```

Install the Python tooling and start the desktop launcher:

```sh
python -m venv .venv
# Windows
.venv\Scripts\python -m pip install -r requirements-dev.txt
# Linux / macOS
.venv/bin/python -m pip install -r requirements-dev.txt

python tools/launcher.py
```

Manual bank and runner builds, packaging and developer tools are documented in
[docs/BUILDING.md](docs/BUILDING.md).

## Recompilation coverage

<p align="center">
  <img src="docs/recomp-coverage-mono.png" alt="Recompilation coverage: 684 squares, each 100 recompiled functions" width="82%">
</p>

Each square represents 100 functions: 684 squares covering the **68,364
functions** statically recompiled into **56 banks** from the player's own ROM.
No coverage playthrough is needed, and interpreted entries fell from 29.4M to
517k. On Windows the launcher's bundled shard compiler caches the runtime ITCM
IRQ page and shared-base pages after the first session, bringing a warm cache
to roughly 9k interpreted entries. Linux and macOS use the interpreter fallback
for those runtime-written pages, so their steady-state number is higher. No
game code is shipped; the compiler reads the player's own RAM.

## Recomp Achievements

Mass Attack Recomp includes the game's **35-task Checklist** as a **1000-point**
RecompLauncher achievement set. The runner reports each task as it is completed
and mirrors the save buffer's task flags without re-verifying gameplay. Loading
a save or state takes a fresh baseline so completed tasks do not unlock again.

[View Mass Attack Recomp on RecompLauncher](https://recomplauncher.com/game/mass-attack-recomp)

## Credits

- [ndsrecomp](https://github.com/RetroPortingToolKit/ndsrecomp) and
  [recomp-ui](https://github.com/RetroPortingToolKit/recomp-ui) for the
  static-recompilation runtime.
- The melonDS team for the DS hardware models.
- [FreeBIOS](https://github.com/mstan/freebios) for the optional no-dump BIOS
  path.
- Python (PSF license) and TinyCC (LGPL-2.1) for the optional Windows runtime
  shard compiler; license texts ship in `overlay_toolchain/LICENSES`.
- The Recomp Achievements SDK (Recomp Achievements License 1.0) and rcheevos
  (MIT) for the optional RecompLauncher achievement events.
- HAL Laboratory and Nintendo for the original game.

## Legal

This is an unofficial fan project, not affiliated with or endorsed by Nintendo,
HAL Laboratory or any original developer. Kirby and Nintendo DS are trademarks
of their respective owners.

No ROMs, game code, extracted assets, keys, BIOS dumps, firmware images or save
files are included. You must own and dump your own copy of the game. Do not
commit or share extracted game data.

The Windows installer bundles portable Python and TinyCC so the launcher can
compile the player's own runtime-written code pages into local native DLLs.
Those tools and their licenses are separate from the game; no game bytes are
shipped.

## License and notices

Original code in this repository is released under the [MIT License](LICENSE),
which covers only original code.

The shipped desktop runner and Android `libmain.so` are a **GPL-3.0-or-later**
combined work because they link vendored melonDS code. The ndsrecomp
recompiler, finder and build tooling are **PolyForm Noncommercial 1.0.0**; this
project is distributed free of charge for noncommercial use. The recompiler
runs as a separate build step/library and is not linked into the GPL runner.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the component
inventory, the GPL/PolyForm boundary and source links. License texts are in
[licenses/](licenses/); the desktop launcher footer and the Android build/settings
screens also have a **LICENSES** entry. Commercial use of the
PolyForm-covered recompiler/tooling requires a separate license from its
copyright holder. Android corresponding-source status is tracked in
[docs/android-source.md](docs/android-source.md).
