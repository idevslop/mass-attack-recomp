# Third-Party Notices and License Boundaries

This is an engineering compliance summary, not legal advice. It records which
licenses cover which parts of the desktop and Android builds and where the
authoritative license texts and source live.

Mass Attack Recomp is a free, noncommercial fan project. It is not affiliated
with or endorsed by Nintendo, HAL Laboratory or any original developer. No
ROMs, game code, extracted assets, keys, BIOS dumps, firmware images or save
files are distributed. Every build uses the player's own legally obtained dump.

The MIT License in [`LICENSE`](LICENSE) covers **only original project code**.
It does not relicense the ndsrecomp, melonDS, SDL3, TinyCC, ucpp, cproc, QBE,
Python, LLVM, CMake, Ninja, recomp-ui, Recomp Achievements, rcheevos, cJSON,
FreeBIOS, xxHash or libslirp code described below.

## The two boundaries that matter

1. **The runner is GPL-3.0-or-later.** `nds_runner` on desktop and `libmain.so`
   in the Android APK link vendored melonDS code (GPU3D, Wi-Fi/net, savestate
   helpers and the associated adapters). They are combined works distributable
   only under GPL-3.0-or-later. GPL-3.0 does not permit an extra
   noncommercial field-of-use restriction on any part of that combined work.
2. **The recompiler and build tooling are PolyForm Noncommercial 1.0.0.**
   `nds_recompile`, the function finder, the bank/config tooling and the
   `recompiler/src` tree keep the upstream PolyForm terms. The app runs the
   recompiler as a separate build step/library and loads the banks it produces;
   it does not link PolyForm code into the GPL runner. Distribution must stay
   noncommercial and must include the upstream notices.

The only PolyForm file that previously crossed into the runner was
`recompiler/src/codegen_identity.h`. The runner now owns an MIT-licensed copy of
the two values it needs (`runner/src/codegen_identity.h`, inside the
MIT-licensed `runner/src` tree), and `tests/test_license_boundary.py` fails if
any `recompiler/src` or `recompiler/finder` include returns to the runner.

## Component inventory

| Component | Where it ships | License |
| --- | --- | --- |
| Original launcher, settings UI, Java/JNI, packaging scripts | Desktop release, Android APK | MIT |
| ndsrecomp runner (`nds_runner`, Android `libmain.so`) | Desktop runner, Android APK | GPL-3.0-or-later (combined work) |
| melonDS GPU3D/Wi-Fi/network/savestate code | Linked into the runner | GPL-3.0-or-later |
| ndsrecomp recompiler, finder, `recompiler/src`, build/analysis tools | Desktop tools, Android `libnds_recompile.so` | PolyForm Noncommercial 1.0.0 |
| `recompiler/armv4t`, `recompiler/support` | Linked into the runner | MIT |
| `external/arm-recomp-core` | Linked into the recompiler/runner | MIT |
| recomp-ui | Desktop UI | MIT |
| Dear ImGui (vendored by recomp-ui) | Desktop UI | MIT |
| FreeBIOS | Optional BIOS replacement in the runner | BSD-2-Clause |
| SDL3 | Desktop and Android frontend | zlib |
| TinyCC | Windows overlay compiler, Android on-device compiler | LGPL-2.1-or-later |
| ucpp | Android on-device build pipeline (`libbuild.so`) | BSD-2-Clause |
| cproc | Android on-device build pipeline (`libbuild.so`) | ISC |
| QBE | Android on-device build pipeline (ARM64 code generator, `libbuild.so`) | MIT |
| Python runtime | Windows overlay toolchain / launcher | PSF-2.0 |
| LLVM-MinGW + mingw-w64 runtime | Windows release toolchain | Apache-2.0 WITH LLVM-exception; mingw-w64 components keep their own permissive terms |
| CMake | Desktop release toolchain | BSD-3-Clause |
| Ninja | Desktop release toolchain | Apache-2.0 ([`licenses/Apache-2.0.txt`](licenses/Apache-2.0.txt)) |
| Recomp Achievements SDK (`rl_achievements`) | Desktop achievements events | Recomp Achievements License 1.0 |
| rcheevos / cJSON | Vendored by `rl_achievements` | MIT |
| xxHash | Vendored by melonDS GPU3D | BSD-2-Clause |
| libslirp | Vendored by melonDS networking | BSD-3-Clause |
| glad loader / Khronos headers | Vendored by melonDS GPU3D | Upstream MIT/Apache-2.0 notices retained in the files |

The full upstream attribution for the ndsrecomp tree is in
[`third_party/ndsrecomp/THIRD_PARTY_ATTRIBUTION.md`](third_party/ndsrecomp/THIRD_PARTY_ATTRIBUTION.md).
The license texts are in [`licenses/`](licenses/).

## Where the notices ship

Every distribution path carries these notices; they are not APK-only:

- **Desktop release folder and portable RecompLauncher archives**: `LICENSE`,
  `THIRD_PARTY_NOTICES.md`, `licenses/`, the full `third_party/` source trees,
  and `toolchain/licenses/` (CMake, LLVM, SDL3 and bundled notices preserved
  before any toolchain trimming).
- **Windows installer**: the license page shows the MIT text plus the
  third-party summary in `installer/LICENSE-AND-NOTICE.txt`; the installed
  folder gets the same notices and license texts as the portable release.
- **Linux `.run` and macOS `.pkg`/`.command` installers**: the installers package
  the release folder, including `THIRD_PARTY_NOTICES.md` and `licenses/`.
- **Desktop launcher**: `LICENSES` in the footer opens the bundled notice set.
- **Android APK**: `assets/licenses/` plus `LICENSES` on the build screen and in
  the in-game settings menu.
- **Android source snapshot**: `MassAttackRecomp-<version>-Android-source.tar.gz`
  includes the notices and license texts.

## Android APK

The APK contains original project code, the GPL-covered runner (`libmain.so`),
the PolyForm recompiler (`libnds_recompile.so`), TinyCC (`libtcc.so`), SDL3
(`libSDL3.so`), and ROM-independent USA config metadata. It contains no ROM,
BIOS, firmware, save or precompiled bank data. Banks are generated on the phone
from the player's own ROM.

Corresponding source for the APK is provided as:

- the repository at the release tag, including the `third_party/ndsrecomp`
  submodule and the local patches under `patches/ndsrecomp/`; and
- the release's `MassAttackRecomp-<version>-Android-source.tar.gz` snapshot,
  which contains the exact Android Java/JNI/build scripts, the ndsrecomp source
  tree used by the APK, the TinyCC source, and this notice set.

TinyCC is LGPL-2.1-or-later. The APK keeps it as a separable shared library
(`libtcc.so`) and the source snapshot includes the TinyCC source, so recipients
can replace or relink it. SDL3 is zlib-licensed; its notice is included.

The on-device build service also links the ucpp preprocessor (BSD-2-Clause),
the cproc front end (ISC) and the QBE ARM64 code generator (MIT) into
`libbuild.so`. Their texts are `licenses/BSD-2-Clause-ucpp.txt`,
`licenses/ISC-cproc.txt` and `licenses/MIT-QBE.txt`, and their sources are
included in the Android source snapshot under `work/android/tools/`.

## Desktop release

The desktop release folder includes the full ndsrecomp, recomp-ui and
rl_achievements source trees, the local ndsrecomp patches, the LLVM/CMake/SDL3
toolchains with their own license files, and the overlay toolchain's
`LICENSES/` directory (Python and TinyCC). The top-level `licenses/` directory
adds the notices that are easy to miss.

## Source and correspondence

- Project source: <https://github.com/idevslop/mass-attack-recomp>
- ndsrecomp upstream: <https://github.com/RetroPortingToolKit/ndsrecomp>
- Pinned ndsrecomp commit: `179ac63d9e4055e1218d61b3fd03c34a94880a6e`
  (plus the local patches listed in `patches/ndsrecomp/`)
- recomp-ui upstream: <https://github.com/RetroPortingToolKit/recomp-ui>
- melonDS upstream: <https://github.com/melonDS-emu/melonDS> (tag `1.0rc`)

The release notes and the repository's `LICENSE`/notices must travel with any
redistribution. Commercial use of the PolyForm-covered recompiler/tooling
requires a separate license from the ndsrecomp copyright holder; this project
does not grant one.

If you believe a notice is missing or incorrect, open an issue at the project
repository before redistributing.
