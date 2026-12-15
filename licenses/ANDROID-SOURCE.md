# Android corresponding source

The Android APK is built from the project's own Java/JNI sources and build
scripts, the ndsrecomp source tree, TinyCC, and the ucpp/cproc/QBE on-device
build tools. Those exact sources are published with each Android release as:

`MassAttackRecomp-<version>-Android-source.tar.gz`

The snapshot contains:

- the Android Java, JNI, ROM extractor and APK build scripts;
- the ndsrecomp source tree used for `libmain.so` and `libnds_recompile.so`,
  including `LICENSE`, `LICENSE-GPL`, `LICENSE-MIT` and
  `THIRD_PARTY_ATTRIBUTION.md`;
- the TinyCC source tree used for `libtcc.so`;
- the ucpp, cproc and QBE sources linked into `libbuild.so` for the on-device
  bank pipeline;
- this notice set, the project `LICENSE`, the ndsrecomp patches, and the
  verification and QBE build notes.

SDL3 is zlib-licensed and is not included in the snapshot; use the exact
upstream release named in the snapshot README. The Android SDK and NDK are
toolchain components and are not part of the corresponding source.

The project repository is <https://github.com/idevslop/mass-attack-recomp>.
The ndsrecomp upstream is
<https://github.com/RetroPortingToolKit/ndsrecomp>.
