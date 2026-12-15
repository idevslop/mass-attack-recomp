# Android logs

The Android build writes a native runtime log and a build log in the app's
private files directory:

```
/data/user/0/com.idevslop.massattackrecomp/files/kma-log.txt
/data/user/0/com.idevslop.massattackrecomp/files/build.log
```

The release APK is not debuggable, so `adb shell run-as` cannot read that
directory on a normal device. Use the in-app exporter instead.

## Export from the app

1. Reproduce the problem.
2. Open the in-game **☰ → OPTIONS** menu and tap **SHARE LOGS**, or tap
   **SHARE LOGS** on the build screen.
3. The app writes `kma-logs-<date>-<time>.txt` to **Downloads** and opens the
   Android share sheet. Attach that file to the report. Exported reports are
   yours: the app never deletes them.
4. Old internal diagnostic artifacts (`compile-*.log`,
   `dispatch_candidates.log`, `dispatch_misses-*.log`, `performance-*.jsonl`
   and `hostprof-*.ndshp`) are pruned to the newest eight per folder when the
   app starts. `kma-log.txt` and `build.log` are overwritten in place and are
   not kept as history.

The report contains:

- app version, device model, Android release, and ABI list
- `kma-log.txt` (truncated on every launch, so export before restarting)
- `build.log`
- the bank manifest and every generated bank module's size, readability, and
  writable/read-only state
- the external and `state/` log copies when present

## What to look for

- `[sdl] render driver: ...` — should be a hardware driver (`opengles2`,
  `gpu`, `vulkan`, ...). `software` means every present is on the CPU.
- `[banks] manifest registered=<n> failures=<m>` — `registered` should match
  the number of generated banks. A high `failures` count means the game fell
  back to the interpreter.
- `[banks] dlopen(...) failed: ...` — the loader could not open a generated
  module.
- `[fps] ... ms/frame ... underruns=...` — sustained frame time and audio
  underruns.
- `[governor]` / `perf_governor` fields — automatic quality reductions.

## Android 14+ dynamic code loading

Android 14 and newer reject `dlopen()` of writable dynamically generated code.
The build now marks every generated bank module read-only (`0444`) after
linking, and the build screen marks existing modules read-only before starting
the game. A rebuild removes the old module before linking so it can be replaced.

If a report shows bank modules as `writable`, that device is running an older
build; rebuild the game data or update the app.

See [android-performance.md](android-performance.md) for the current
performance analysis and the expected bank/renderer log lines.

## Desktop logs

Desktop launchers write `<build folder>/logs/launcher.log`. Use the **LOGS**
button in the launcher footer to open the folder. The in-app `Esc` menu shares
the same display and control settings.
