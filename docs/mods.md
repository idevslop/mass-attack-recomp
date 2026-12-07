# Mods

Mass Attack Recomp supports **ROM patch mods** from a folder the launcher
controls. There are no official mods yet. The folder is ready for ROM hacks,
translation patches and similar changes that are distributed as IPS or BPS
patches.

## Where mods live

- Standalone launcher: `<data>/mods` beside the build folder. In the desktop
  launcher, use **MODS** in the footer. In RecompLauncher, use
  **Open Mods Folder** on the game's page.
- The folder is created on first use and contains a `README.txt` with the
  format reminder.

Do not put a ROM or a pre-patched game copy in this folder. A mod is a patch
that is applied to the clean copy the launcher already made from your own ROM.

## Mod folder format

One folder per mod:

```
mods/
  My Mod/
    mod.toml          # optional
    rom.bps           # one or more .ips / .bps patches
```

`mod.toml` is optional:

```toml
[mod]
name = "My Mod"
version = "1.0"
enabled = true
order = 0
# Optional explicit order; otherwise every .ips/.bps in the folder is used
# in name order.
# patches = ["rom.bps"]
```

Without `mod.toml`, the folder name is the mod name, every `.ips`/`.bps` in it
is applied in name order, and the mod is enabled unless a file named
`.disabled` exists. Set `enabled = false` or add `.disabled` to turn a mod off
without deleting it.

Mods are applied in `order`, then name. Use `order` when two patches must be
layered in a specific sequence. Changing the enabled mods changes the patched
ROM, so the game must be built again from the new copy. In the standalone
launcher press **Build**. In RecompLauncher run its **Setup Step** again before
**Play**; adding files to the mods folder is not something RecompLauncher can
detect on its own.

## Supported patch formats

- **BPS** (recommended): supports large ROMs and includes source/target/patch
  CRC checks. Volume patches for 128 MiB NDS ROMs normally use BPS.
- **IPS**: supported for small patches. Classic IPS records have a 16 MiB
  offset limit, so a full-ROM hack usually needs BPS.

Xdelta and UPS are not supported directly. Convert the patch to BPS/IPS first;
the mod loader reports an actionable error if it finds `.xdelta` or `.ups`
without a supported patch.

## Safety and saves

- The launcher keeps a clean `input-base.nds` and writes the patched
  `input.nds` used for the build. Your original ROM file is never modified.
- A mod can change the ROM SHA-1, so the build stamp follows the patched ROM.
  Removing or changing a mod forces a rebuild.
- Save compatibility is the mod author's responsibility. Back up your save
  before switching a heavily modified build; the launcher's save backup and
  import tools are in the Saves section.
- The game data is still built from the player's own ROM. No game bytes are
  shipped in the repo or in a mod.
