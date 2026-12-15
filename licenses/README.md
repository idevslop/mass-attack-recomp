# License texts

These are the license texts referenced by `THIRD_PARTY_NOTICES.md`. They are
copied from the corresponding upstream trees at the pinned versions used by this
release. Nothing here relicenses third-party code.

| File | Covers |
| --- | --- |
| `MIT.txt` | Original Mass Attack Recomp code (see `LICENSE`). |
| `PolyForm-Noncommercial-1.0.0.txt` | ndsrecomp recompiler, function finder and build/analysis tooling. Includes the upstream scope note. |
| `GPL-3.0-or-later.txt` | `nds_runner` / Android `libmain.so` as a combined work, vendored melonDS, and melonDS-derived files. |
| `MIT-ndsrecomp.txt` | ndsrecomp's MIT-licensed runner/oracle source portions. |
| `MIT-arm-recomp-core.txt` | `external/arm-recomp-core`. |
| `MIT-recomp-ui.txt` | recomp-ui. |
| `MIT-imgui.txt` | Dear ImGui, vendored by recomp-ui. |
| `Recomp-Achievements-1.0.txt` | Recomp Achievements SDK (`rl_achievements`). |
| `MIT-rcheevos.txt` | rcheevos, vendored by `rl_achievements`. |
| `MIT-cJSON.txt` | cJSON, vendored by `rl_achievements`. |
| `BSD-2-Clause-FreeBIOS.txt` | FreeBIOS. |
| `BSD-2-Clause-xxHash.txt` | xxHash, vendored by the melonDS GPU3D tree. |
| `BSD-3-Clause-libslirp.txt` | libslirp, vendored by the melonDS network tree. |
| `Zlib-SDL3.txt` | SDL3. |
| `Apache-2.0.txt` | Ninja; LLVM's Apache-2.0 base text (the LLVM exception ships in the toolchain's own `LICENSE.TXT`). |
| `LGPL-2.1.txt` and `TCC-NOTICE.txt` | TinyCC. |
| `BSD-2-Clause-ucpp.txt` | ucpp preprocessor, linked into Android `libbuild.so`. |
| `ISC-cproc.txt` | cproc C front end, linked into Android `libbuild.so`. |
| `MIT-QBE.txt` | QBE ARM64 code generator, linked into Android `libbuild.so`. |
| `Python-PSF.txt` | Bundled Python runtime (Windows overlay toolchain / launcher). |
| `NOTICE-fonts.md`, `NOTICE-images.md` | Fonts and images used by recomp-ui. |

The LLVM-MinGW, CMake and Ninja license files ship inside their respective
`toolchain/` folders in the desktop release. The Android source archive contains
the exact ndsrecomp/TinyCC/ucpp/cproc/QBE/Android sources used for the APK.
