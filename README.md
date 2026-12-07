<p align="center">
  <img src="assets/readme/hero.png" alt="Mass Attack Recomp" width="100%">
</p>

<p align="center">
  <img src="assets/readme/rule.svg" alt="" width="72%">
</p>

<p align="center">
  <a href="#status"><img src="https://img.shields.io/badge/STATUS-PLAYABLE%2060%20FPS-111111?style=for-the-badge" alt="Playable at 60 FPS"></a>
  <img src="https://img.shields.io/badge/PLATFORM-WINDOWS%20%7C%20LINUX%20%7C%20MACOS-111111?style=for-the-badge" alt="Windows, Linux and macOS">
  <img src="https://img.shields.io/badge/LICENSE-MIT-111111?style=for-the-badge" alt="MIT License">
  <a href="../../releases"><img src="https://img.shields.io/badge/DOWNLOAD-RELEASES-111111?style=for-the-badge" alt="Download releases"></a>
</p>

<p align="center">
  <a href="https://recomplauncher.com/game/mass-attack-recomp"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>
</p>

> **Platform testing notice:** Windows x64, Linux x64 and macOS are tested and
> confirmed to run at a stable 60 FPS in tested routes. Please report any
> remaining cutscene slowdown with the launcher log.

# Mass Attack Recomp

A native PC port of **Kirby Mass Attack** (Nintendo DS), built with
[ndsrecomp](https://github.com/RetroPortingToolKit/ndsrecomp). The game's ARM9
and ARM7 code is statically recompiled and runs natively on Windows, Linux and
macOS — no emulator at runtime.

Bring your own USA (`TADE`) ROM. No BIOS or firmware dump is required.

> **Unofficial fan project.** Not affiliated with or endorsed by Nintendo or
> HAL Laboratory. No ROMs, BIOS/firmware dumps, game assets, saves or keys are
> included in this repository or its releases.

## Recompilation coverage

<p align="center">
  <img src="docs/recomp-coverage-mono.png" alt="Recompilation coverage: 657 squares, each 100 recompiled functions" width="82%">
</p>

Every square represents **100 functions**: 657 squares covering the **65,688
functions** statically recompiled into the **56 banks** from the player's own
ROM. Interpreted entries fell from **29,411,340** to **517,458** (98.2%); about
510k of the remainder is the game's runtime ITCM IRQ handler. On Windows the
launcher bundles a small TCC shard compiler that compiles that page (and the
shared-base pages) into cached native DLLs after the first session; a warm
cache measures **~9k** remaining entries. No game code is shipped — the
compiler reads the player's own RAM. Linux and macOS currently use the
interpreter fallback for those runtime-written pages, so their steady-state
number is higher than the Windows warm-cache figure.

## Play

1. Download the build for your platform from [Releases](../../releases):
   **Windows** (`-Setup.exe`), **Linux** (`.run`), **macOS** (`.pkg`), or
   **Android arm64** (`.apk`).
2. Install or open it:
   - **Windows:** run the setup program. It installs for the current user.
   - **Linux:** `chmod +x MassAttackRecomp-*.run && ./MassAttackRecomp-*.run`.
   - **macOS:** open the `.pkg` and follow the installer.
   - **Android:** open the `.apk` and allow installs from this source when
     prompted. Android 9 or newer on arm64 is required.
3. Launch **Mass Attack Recomp** from the Start Menu, Applications,
   `~/.local/bin`, or the Android app drawer.
4. Select your Mass Attack ROM (USA).
5. Press **Build** once. The first build takes a few minutes.
6. Press **Play**. Later launches start immediately.

The installers are unsigned. Windows SmartScreen may need **More info → Run
anyway**, and macOS Gatekeeper may need the steps below. The default install
locations are `%LOCALAPPDATA%\Programs\Mass Attack Recomp` on Windows,
`~/.local/share/kirby-mass-attack-recomp` on Linux, and
`/Applications/Mass Attack Recomp.app` on macOS.

### Android

The APK is fully in-app: the phone extracts, recompiles and compiles the game
from your own USA ROM. There is no PC step and no game data in the APK.

1. Open `MassAttackRecomp-<version>-Android-arm64.apk` on the phone and allow
   installs from the browser or file manager if Android asks.
2. Launch **KMA Recomp**, tap **SELECT USA ROM**, and choose your own
   `TADE` ROM (`.nds` or `.zip`).
3. Tap **BUILD GAME DATA**. Extraction, on-device recompilation, TCC compilation
   and linking take a few minutes; keep the screen on and leave about
   **1.5 GB** free. The build screen is skipped on later launches.
4. Tap **PLAY**.

- The small translucent **MENU** button above the top screen opens display,
  layout, controls, rebuild, licenses and resume.
- **SCREEN LAYOUT** follows the device rotation by default: portrait uses
  stacked screens, landscape uses side-by-side. **LOCK** pins the current layout.
- On-screen directional/button controls are **off by default** because the game
  is stylus-driven. They can be enabled opt-in and are stacked-only.
- The Android build includes the same monochrome theme, branding and
  **LICENSES** view as the desktop app.

#### macOS: if Gatekeeper blocks the installer

The `.pkg` and app are not signed or notarized by Apple, so macOS may say
**“Apple could not verify…”** and only offer **Done** / **Move to Trash**.

1. Try to open the `.pkg` once. Then open **System Settings → Privacy &
   Security**, scroll down to the security section, and click **Open Anyway**
   next to the blocked installer. Confirm, then run the installer again.
2. If that button is not shown, remove the download quarantine flag from the
   package and open it again:
   ```sh
   xattr -d com.apple.quarantine ~/Downloads/MassAttackRecomp-*.pkg
   open ~/Downloads/MassAttackRecomp-*.pkg
   ```
3. If the installed app is blocked, clear the quarantine flag on the app:
   ```sh
   sudo xattr -dr com.apple.quarantine "/Applications/Mass Attack Recomp.app"
   open "/Applications/Mass Attack Recomp.app"
   ```
   If it installed under your user folder instead, omit `sudo` and use
   `~/Applications/Mass Attack Recomp.app`.

Only do this for an installer you trust from this project’s Releases page.
These commands bypass Gatekeeper for this one unsigned build; they do not
change the system-wide security setting.

<p align="center">
  <img src="assets/readme/screenshot-launcher.png" alt="Mass Attack Recomp launcher" width="80%">
</p>

The desktop installer bundles the Windows compiler and SDL3. Linux and macOS
use the host compiler for the first build; CMake and Ninja are bundled. The
launcher finds the toolchain, SDL3 and recompiler automatically — there are no
compiler or SDL path fields to fill in. The Android APK bundles the on-device
recompiler and TCC compiler and needs no PC toolchain.

The default build folder is `C:\Users\<you>\Games\Kirby Mass Attack`. Pick a
different folder in the launcher if you prefer.

## Recomp Achievements

Mass Attack Recomp includes the game's **35-task Checklist** as a
**1000-point** RecompLauncher achievement set. The runner reports each task as
it is completed; the list is hosted on RecompLauncher and is not bundled with
the game. The runner mirrors the game's own task flags in the save buffer; it
does not independently re-verify the underlying gameplay condition.

[View Mass Attack Recomp on RecompLauncher](https://recomplauncher.com/game/mass-attack-recomp)

- 35 achievements, 1000 points, one completion (`Ultimate-Boss Master`).
- Loading a save or a save state takes a fresh baseline, so completed tasks do
  not unlock again. Save switches are re-baselined instead of counted as live
  unlocks.

## Status

| | |
|---|---|
| Story Mode, bosses and sub-games | Playable at 60 FPS in tested routes |
| Windows x64 | Playable at 60 FPS in tested routes |
| Linux x64 | Playable at 60 FPS in tested routes |
| macOS x64 and arm64 | Playable at 60 FPS in tested routes |
| Android arm64 | Playable; builds from your ROM on the phone |
| Touch, audio and saves | Working |
| Recomp Achievements | 35-task Checklist, 1000 points |
| 100% completion and medal sweep | Not exhaustively tested |
| Platforms | Windows x64, Linux x64, macOS x64/arm64, Android arm64 |

## Features

- Native static recompilation: the game's own ARM9 and ARM7 code runs natively,
  with no emulator at runtime.
- **All-in-app Android build**: pick your own USA ROM and the phone extracts,
  recompiles, compiles and links the game on-device. No PC step and no game
  data in the APK.
- Recomp Achievements: the game's 35-task Checklist as a 1000-point
  RecompLauncher set, with save-safe unlock tracking.
- All five islands, story bosses and unlockable sub-games.
- Dual-screen rendering at a stable 60 FPS during gameplay in tested routes.
  v0.0.14 fixed shared ARM7 alias audio and pacing; v0.0.15 coalesced
  straight-line fall-throughs, removing the native dispatcher cost that held
  heavy cutscenes near 40 FPS.
- One-build fresh installs: v0.0.16 decoded the game's runtime-expanded ARM9
  boot block from your own ROM; v0.0.17 also materialized the static overlay 26
  cinematic lane, the low ARM9 stub, and every observed overlay entry from
  ROM-relative address bundles. A coverage playthrough is no longer needed, and
  interpreted entries fell from 29.4M to 517k.
- v0.0.18 keeps the launcher as a single exe. The Windows build now uses
  Nuitka and unpacks once into a persistent per-user cache instead of `%TEMP%`,
  fixing the "Failed to load Python DLL" crash after an in-app update. The
  Windows build also bundles the runtime shard compiler.
- Windows ships a small TCC/Python shard compiler beside the runner. It
  compiles the game's runtime-written ITCM IRQ handler and shared-base pages
  into a persistent cache after the first session; later launches load those
  shards, dropping the measured remainder to ~9k. The compiler reads the
  player's own RAM — no game bytes ship.
- The in-app updater reports download progress correctly and uses a bundled CA
  store on macOS.
- Mouse/stylus touch input, a keyboard-driven virtual stylus and controller
  support.
- Fullscreen or fixed-size window scaling, including separate top and bottom
  scales when the screens are separated.
- A mobile-style stacked-card settings menu on `Esc`, with changes applied live.
- L/R/Start remapping, plus keyboard and controller layout presets.
- 256 KiB flash saves with backup, raw/DeSmuME `.dsv` export, and raw/`.dsv`/Action Replay `.duc` import.
- ROM patch mods: IPS/BPS patches in the data folder's `mods` directory, applied
  to a clean copy of your ROM before the rebuild. Use **MODS** in the launcher
  footer or RecompLauncher's **Open Mods Folder**.
- Build progress and an ETA in the launcher.
- Automatic update check on launch, with an in-app toast that downloads the
  correct installer for Windows, Linux, macOS (Intel or Apple silicon), or
  Android arm64.
- Windows, Linux, macOS and Android releases.

## Requirements

### System

- Windows 10/11 x64, Linux x64 (glibc 2.35+), macOS 13+ (Intel or Apple
  silicon), or Android 9+ arm64.
- On macOS, the Xcode Command Line Tools (`xcode-select --install`). On Linux,
  `clang++` or `g++` plus the usual SDL3/X11/Wayland/ALSA development packages.
- About 2 GB free for the first desktop build, or about 1.5 GB on Android.
- A GPU with working SDL3 rendering (Direct3D, OpenGL or Metal); SDL's software
  renderer is available as a fallback.

### Game data

- Kirby Mass Attack (USA, `TADE`) with SHA-1
  `90052239cb1598da0a44ce70d516fb82bd1a83d5`.
- A 128 MiB `.nds` dump, or a `.zip` containing one.
- No BIOS or firmware dump is required.

The launcher verifies the ROM region and warns if the dump does not match the
known release, but it will still attempt a build. The Europe version (`TADP`)
is not supported and will not run correctly; use the USA version instead.

## Controls

Kirby Mass Attack is controlled with the touch screen during normal Story Mode
play. The game only reads a small number of physical buttons.

| Input | Action |
|---|---|
| Mouse over the bottom screen | Stylus / touch |
| `Enter` or controller **Start** | Pause menu |
| `Q` / `W` or controller **LB** / **RB** | L / R in sub-games |
| `Esc` | In-game settings |
| Android touch screen | Stylus / touch |
| Android **MENU** | In-game settings |
| Launcher → **Remap Controls** | Rebind L, R and Start |

The D-pad and face buttons are not used during normal Story Mode play. Keyboard
and controller presets are available in the launcher.

## Settings

The launcher and the in-game `Esc` menu expose the same display and control
settings:

- Screen layout: stacked or separate windows.
- Window scale for the stacked layout; independent top and bottom scales for
  the separate layout.
- Fullscreen: windowed, borderless or exclusive. In separate-window mode the
  bottom touch screen becomes the fullscreen, focused window; the top screen
  stays windowed.
- Supersampling, texture upscaling and anti-aliasing.
- Virtual stylus, relative-mouse touch and pointer sensitivity.
- Keyboard and controller layout presets.

The game windows are fixed-size; use fullscreen or the scale options instead of
dragging a window edge. The Esc menu is available during play and applies most
changes immediately.

On Android, the in-game **MENU** panel exposes display scaling, automatic
stacked/side-by-side layout with **LOCK**, opt-in on-screen controls, rebuild,
return to menu, modes, licenses and resume. The mobile-style card is also used
by the desktop Esc menu.

## Save data

The game writes a raw 256 KiB flash save.

- Standalone release: `C:\Users\<you>\Games\Kirby Mass Attack\state\kirby.sav`.
- Source checkout: `work/launcher/state/kirby.sav`.
- Android: the 256 KiB save stays in the app's private storage.

The launcher can back up and import saves. Imports accept raw `.sav`,
DeSmuME/DraStic `.dsv` and Action Replay Max `.duc` files; the previous save is
backed up first. `tools/save_tool.py export --out kirby.dsv --format dsv` writes
a DeSmuME-compatible save.

## Mods

ROM patch mods live in `<data>/mods`, one folder per mod, with optional
`mod.toml` metadata and `.ips`/`.bps` patches. The launcher keeps a clean copy
of your ROM and applies enabled mods to the build copy, so changing mods forces
a rebuild and never modifies your original file. After adding or removing a
mod, press **Build** again; in RecompLauncher, run its **Setup Step** again
before **Play**. There are no official mods yet. See
[docs/mods.md](docs/mods.md) for the folder format, ordering, enable/disable
rules and patch-format limits. Mods are desktop-only for now.

## Troubleshooting

- **The first build is slow.** The game is recompiled from your ROM on first
  launch. The launcher shows progress and an ETA; later launches start
  immediately. On Android the same build runs on the phone and the build screen
  is skipped once the banks are ready.
- **Android blocks the APK install.** Allow installs from the browser or file
  manager used to open the APK. The build is unsigned; Play Protect may ask for
  confirmation.
- **Android shows the build screen again.** It appears when the ROM, generated
  banks or bank-format stamp are missing or stale. Select the USA ROM and build
  again; ordinary app updates keep a valid build.
- **The launcher cannot find build tools.** Use the installer package, where the
  tools are bundled, or install CMake, Ninja and a supported compiler. Linux and
  macOS use the host compiler; Windows needs LLVM-MinGW. See
  [Building from source](#building-from-source).
- **The window is fixed-size.** Use Fullscreen or the scale options in the
  launcher or the in-game `Esc` menu.
- **macOS says the installer cannot be verified.** See
  [macOS: if Gatekeeper blocks the installer](#macos-if-gatekeeper-blocks-the-installer).
- **"Failed to load Python DLL ...\python312.dll" after updating.** v0.0.17
  used a one-file launcher that extracted Python into `%TEMP%`; antivirus or a
  temp cleaner could delete the DLL mid-extraction. v0.0.18 is still a single
  exe, but unpacks once into
  `%LOCALAPPDATA%\idevslop\Mass Attack Recomp\` and reuses that cache.
  Reinstall v0.0.18 from [Releases](../../releases), delete the stale
  `%TEMP%\_MEI*` folders, and add the install folder to your antivirus
  exclusions if it still appears. If the new cache is damaged, delete
  `%LOCALAPPDATA%\idevslop\Mass Attack Recomp` and launch again. Saves
  and ROM builds are unaffected.
- **Cutscene performance.** v0.0.15 coalesces fall-through dispatches; v0.0.16
  builds the runtime-expanded boot block from the ROM; v0.0.17 materializes the
  static overlay 26 cinematic lane and the low ARM9 stub. A fresh install now
  compiles **65,688 functions in 56 banks** with no coverage run. If a cutscene
  still falls below 60 FPS or audio still crackles, report it with the launcher
  log and your platform.
- **The first Windows session warms runtime shards.** The bundled shard
  compiler starts after about 30 seconds and caches runtime-written ITCM and
  shared-base pages under the build folder. Later launches load them
  automatically. Set `KMA_LIVE_OVERLAY=0` before launching to disable it.
- **In-app updates.** v0.0.16 fixes the Windows progress bar and the macOS
  HTTPS check. If an update still does not appear, include
  `<work>/logs/launcher.log` with the report.
- **100% completion.** The full completion and medal sweep has not been
  exhaustively tested.
- **macOS build fails at `clang++ --version`.** Install the Xcode Command Line
  Tools with `xcode-select --install`, then verify `/usr/bin/clang++ --version`.
  If Xcode is installed but selected incorrectly, run
  `sudo xcode-select --reset` or
  `sudo xcode-select -s /Library/Developer/CommandLineTools`.
- **Reporting a bug.** Include your platform and the launcher log at
  `<build folder>/logs/launcher.log`.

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

Manual bank and runner builds, optional coverage diagnostics, packaging and
developer tools are documented in [docs/BUILDING.md](docs/BUILDING.md).

## Credits

- [ndsrecomp](https://github.com/RetroPortingToolKit/ndsrecomp) and
  [recomp-ui](https://github.com/RetroPortingToolKit/recomp-ui) for the
  static-recompilation runtime.
- The melonDS team for the DS hardware models.
- [FreeBIOS](https://github.com/mstan/freebios) for the optional no-dump BIOS
  path.
- Python (PSF license) and TinyCC (LGPL-2.1) for the optional Windows runtime
  shard compiler. Their license texts ship in `overlay_toolchain/LICENSES`.
- The Recomp Achievements SDK (Recomp Achievements License 1.0) and rcheevos
  (MIT) for the optional RecompLauncher achievement events.
- HAL Laboratory and Nintendo for the original game.

## Legal

This is an unofficial fan project. It is not affiliated with or endorsed by
Nintendo, HAL Laboratory or any original developer. Kirby and Nintendo DS are
trademarks of their respective owners.

No ROMs, game code, extracted assets, keys, BIOS dumps, firmware images or save
files are included. You must own and dump your own copy of the game. Do not
commit or share extracted game data.

The Windows installer bundles portable Python and TinyCC so the launcher can
compile the player's own runtime-written code pages into local native DLLs.
Those tools and their licenses are separate from the game; no game bytes are
shipped.

## License and notices

The original code in this repository is released under the
[MIT License](LICENSE). That license covers only original code.

The shipped desktop runner and Android `libmain.so` are a **GPL-3.0-or-later**
combined work because they link vendored melonDS code. The ndsrecomp recompiler,
finder and build tooling are **PolyForm Noncommercial 1.0.0**; this project is
distributed free of charge for noncommercial use. The recompiler runs as a
separate build step/library and is not linked into the GPL runner.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the full component
inventory, the exact GPL/PolyForm boundary, source links and the Android source
snapshot. License texts are in [licenses/](licenses/). The desktop launcher has
a **LICENSES** button in its footer; the Android build screen and in-game
settings menu have the same entry. Commercial use of the PolyForm-covered
recompiler/tooling requires a separate license from its copyright holder.
