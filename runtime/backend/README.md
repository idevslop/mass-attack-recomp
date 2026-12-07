# Execution backend

This directory documents the boundary between `kma_core` and the static
recompilation backend.

## Current status

The backend is now integrated as two pinned dependencies:

- `third_party/ndsrecomp` at `v0.6.11`
  (`179ac63d9e4055e1218d61b3fd03c34a94880a6e`).
- `third_party/recomp-ui` at `a956157`.

The build pipeline lives in the tracked tools, not in hand-written CMake:

| Tool | Purpose |
|---|---|
| `tools/build_ndsrecomp.py` | extracts images, writes TOML configs, builds `nds_recompile`, emits title/BIOS/FreeBIOS banks |
| `tools/build_runner.py` | configures and builds the ndsrecomp runner with LLVM-MinGW; SDL3 optional |
| `tools/fetch_sdl3.py` | downloads the pinned SDL3 MinGW development package |
| `tools/play.py` | launches the interactive SDL3 runner with the generated manifest |

The runner boots the USA dump, plays the story intro, enters Green Grounds
Stage 1, and accepts stylus input. See [`docs/bringup.md`](../../docs/bringup.md)
for commands, hashes, the input path and the current gaps.

## What `kma_core` supplies

`kma_core` remains the native-side model and diagnostic layer:

- `kma::Rom` — NDS header, ARM9/ARM7 images, FAT, overlay table.
- `kma::Bus` — DS RAM/VRAM/PAL/OAM windows and image loads.
- `kma::plan_layout` — static load map for both CPUs and every overlay.

The current ndsrecomp runner has its own bus and scheduler; linking these two
memories directly is a later consolidation step, not a prerequisite for
bring-up. The config generator uses the same parsed image/overlay data, so the
bank layout stays consistent with `kma_core`.

## Local patches

`patches/ndsrecomp/` contains three local patches applied by the tools:

- `0001-arm-core-msvc-popcount.patch` — `__builtin_popcount` to
  `std::popcount`, required for the recompiler on MSVC.
- `0002-runner-include-arm9-native.patch` — unconditional `arm9_native.h`
  include for the headless runner.
- `0003-runner-mit-codegen-identity.patch` — keeps the GPL-covered runner out
  of the PolyForm `recompiler/src/codegen_identity.h` by giving it an
  MIT-licensed copy of the two values it needs.

They are local build compatibility and license-boundary patches against the
pinned upstream commit.

## Licensing

Upstream `ndsrecomp` uses the PolyForm Noncommercial License 1.0.0, and the
runner is a GPL-3.0-or-later combined work because it links vendored melonDS.
The MIT license in this repository covers only original code. The boundary,
notices, source links and Android source snapshot are recorded in
[`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md); license texts live in
[`licenses/`](../../licenses/). Distribution is noncommercial and must carry
the upstream notices. The runner no longer includes PolyForm recompiler source;
`tests/test_license_boundary.py` guards that boundary.
