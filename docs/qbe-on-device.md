# QBE on-device build pipeline

Status: integrated into `libbuild.so`, validated on the A16, kept behind a
memory cap with a TCC fallback. Performance summary at the bottom.

## Why

The on-device rebuild path (player supplies their own ROM) compiled the
generated banks with TinyCC only. TCC code quality is far below clang, so the
rebuilt banks were roughly twice as slow as the clang-relinked development
banks. QBE (with the cproc front end) is a much better code generator while
still being a small, self-contained C toolchain that can run on the phone.

## Pipeline

```
bank .c --ucpp--> .i --cproc-qbe--> .qbe --qbe13 -t arm64--> .s --libtcc--> .o
```

All stages run inside the app process:

* `libbuild.so` links `ucpp`, `cproc` and `qbe13` as PIC objects. Each tool's
  `main` is renamed (`ucpp_main`, `cproc_main`, `qbe_main`) so the three can
  share one shared library (`work/android/build_qbe_libs.ps1`).
* Every stage runs in a forked child. The child inherits a fresh copy of the
  address space, so each invocation starts with the same global state as a
  standalone tool run, without executing anything from app storage. The
  child's stdout is redirected to the intermediate file where the tool lacks
  an `-o` option (ucpp).
* The resulting `.s` is assembled and the banks linked by the bundled
  `libtcc.so`, which must be rebuilt from `work/android/tcc-src/tinycc-mob`
  (the QBE output needs the assembler extensions below).
* If any stage fails, the file falls back to compiling the C directly with
  TCC, so a build never fails because of the QBE path.

### Build-time reuse

`build_jni.cpp` keeps four persistent acceleration artifacts:

* a recompiler stamp per bank (`banks_c/.<bank>.recompile`) keyed by the ROM
  SHA-1, the bank config contents and the `libnds_recompile.so` identity;
  unchanged banks skip `nds_recompile` entirely;
* one cached object per shard (`obj/*.o`), reused when newer than the source,
  its generated header and the shared include headers;
* `qbe-cap-skip.txt`, a size+name+SHA-1 denylist for shards whose QBE stage
  exceeded the per-child cap, so later builds compile them with TCC directly;
* two compile workers, each advancing an independent shard through
  ucpp/cproc/qbe/tcc, with a lower per-child cap.

### Memory cap

QBE is memory-hungry on very large functions: the largest boot shard peaks at
~1.6 GB RSS, more than a 3.5 GB phone can give the app. The parent therefore
watches each forked stage's RSS growth over its fork baseline and kills it
after 350 MB (`kToolRssLimitKb` in `work/android/build_jni.cpp`), with two
stages allowed to run at once. Killed files fall back to TCC. Without the cap
the low-memory killer takes down the whole app mid-build.

## TCC assembler extensions required by QBE output

`work/android/tcc-src/tinycc-mob/arm64-asm.c` (and `arm64-tok.h`,
`arm64-link.c`):

* `mul` was encoded as `madd` with `Ra = x0` instead of `xzr`
  (`ARM64_MUL_REG` now carries the `Ra = 31` field). This was the root cause
  of the QBE banks crashing at boot - TCC's own code generator does not use
  the assembler, so only QBE output was affected.
* `csel`/`csinc`/`csinv`/`csneg` (the `cset` alias existed already).
* Shifted register operands (`add x8, x8, x9, lsl #5`) for data-processing
  instructions and `cmp`.
* Register-offset addressing (`ldr w8, [x8, x9, lsl #2]`, `uxtw`/`sxtw`).
* `tbz`/`tbnz` (with `R_AARCH64_TSTBR14`), `adr`
  (`R_AARCH64_ADR_PREL_LO21`), `ldrsw`, `bic`, `mvn`, and `stp`/`ldp` for
  w and q register pairs.

## Rebuilding

```
powershell -File work/android/build_tcc.ps1       # standalone tcc CLI
# libtcc.so: same NDK clang, -shared -fPIC -I. libtcc.c -o tcc-build/libtcc.so -lm -ldl
powershell -File work/android/build_qbe_libs.ps1  # ucpp/cproc/qbe PIC objects
# libbuild.so: NDK clang++ -shared -fPIC -static-libstdc++ build_jni.cpp
#   rom_extract.cpp <tool objects> -ltcc -lnds_recompile -llog -landroid -lm -ldl
python work/android/dev.py install <version-code> --name <version-name>
```

## Measurements (A16, heavy cutscene window)

| config | mean | p50 |
|---|---|---|
| clang-relinked banks | 17.8 ms | 16.7 ms |
| QBE hot banks (main/ov34/boot/arm7 runtime) | 22.0 ms | 17.9 ms |
| TCC-rebuilt banks | 38.0 ms | - |

QBE closes most of the gap between TCC and clang: a ~42% frame-time
reduction over the TCC baseline. It does not beat the clang development
banks. The capped in-app build is a mix (big files fall back to TCC); its
end-to-end number has not been cleanly measurable on the loaded test device
yet, so it should be assumed to sit between the QBE and TCC rows until a
quiet-device run is recorded.

Measurement files: `work/android/measurements/qbe_hot_fixed.json`,
`waitskip_final.json`.

## On-device build time (0.1.6)

Measured on the Galaxy A16 (SM-A166U, Exynos 1330, 3.5 GB, Android 16) with the
same USA ROM and app data. These are one run per configuration, not a
benchmark matrix; the first two rows ended with the pre-existing 0-byte
`kma_arm9_boot` link failure, which the boot-bank skip fixes in the later rows.

| configuration | wall time | internal total |
| --- | --- | --- |
| 0.1.6-final baseline: serial, 400 MB cap, boot bank | 16.0 min | - |
| two workers, 350 MB cap, boot bank | 10.6 min | 624.5 s |
| true first build: boot-bank skip, empty QBE denylist | 8.0 min | 476.2 s |
| next build: boot-bank skip + persisted QBE denylist | 3.3 min | 192.7 s |
| cached rebuild: recompile + object cache | 0.15 min | 4.5 s |

The cached rebuild reported `recompile-cache=55` and `object-cache=269`: every
bank skipped `nds_recompile`, every shard reused its object, and only the bank
links remained. The QBE denylist skipped the 67 non-boot shards that had
exceeded the cap on the previous build.

## clang on device (evaluated, not shipped)

Termux's aarch64 clang 21.1.8 was fetched and run on the phone to test whether
clang could serve the on-device build path:

* It runs (with `libLLVM.so`, `libclang-cpp.so`, `libc++_shared.so`,
  `libxml2`, `libiconv`, `libzstd`, `libffi`, `libz` alongside it).
* `clang -c -O2` on `kma_arm9_main_00.c` takes ~10 s and produces a standard
  ARM64 object; the TCC linker links it into the bank and the game boots at
  60 fps.
* The footprint is ~205 MB (`libLLVM.so` 133 MB + `libclang-cpp.so` 63 MB)
  against a 6 MB APK.

A download-on-first-build variant was then implemented: the app fetches the
pinned Termux `.deb` packages (SHA-256 verified), unpacks `data.tar.xz` with a
vendored pure-Java XZ decoder and extracts the toolchain into app storage.
It worked as a downloader, but **executing the toolchain from app storage is
denied to the app process** by the Android sandbox (`execv` returns EACCES;
`run-as` can execute the same binary, the app cannot). The only permitted
route would be `dlopen` of a clang shared library with a callable driver
entry point, which cannot be produced without the LLVM sources. The download
variant was dropped and the on-device path stays on in-process QBE.

## Notes

* ARM7 runtime banks built through QBE boot correctly after the `mul` fix.
* The hybrid QBE/clang function-swap tooling used while bisecting
  (`work/android/mainfunc/hybrid.py`) is a debugging aid only.
