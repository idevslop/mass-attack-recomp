# Recomp Achievements

RecompLauncher's achievements for **Mass Attack Recomp**, built for Recomp
Achievements. The set is the game's own **35-task Checklist**, one achievement
per task, worth **1000 points**.

The runner fires `checklist_01` … `checklist_35` as the game completes tasks.
The list is hosted by RecompLauncher (the hub), not shipped in the game; this
folder keeps the submitted JSON and a readable copy.

- `mass-attack-recomp.json` — the submitted events list.
- `LISTS.md` — the same list as a table.
- `tools/make_rla_list.py` — edit titles/descriptions/points and run it again.

## Integration

The runner links the Recomp Achievements SDK
(`third_party/rl_achievements`) and calls:

- `rl_ach_set_info("mass-attack-recomp", "0.0.19")`
- `rl_ach_init("", nullptr, nullptr)` (events; the SDK no-ops without
  `RL_SESSION`)
- `rl_ach_frame()` every vblank
- `rl_ach_save_loaded()` when a save is decoded, switched, or a save state is
  loaded
- `rl_ach_casual("save_state")` after a runner save-state load
- `rl_ach_event("checklist_NN")` on a stable 0→1 checklist transition

The checklist state is the decoded ARM9 save buffer. The five Checklist pages
are stored as five 9-byte groups at `0x022FB919`: seven task flags followed by
two status bytes. The seven flags in each group are in the reverse of the
Checklist display order, so save bit 1 is Gold-Star Starter (display task 6).
Before a save is decoded the buffer is `0xFF`, which is ignored. Loading a
completed save takes a baseline, so it unlocks nothing.
A backup-chip data read marks a save-file load and re-baselines the next changed
snapshot; a snapshot that clears bits is a whole-file replacement and is also
re-baselined. Small additive changes fire every added bit, so several tasks
completed at once (for example on a stage results screen) all unlock; a large
additive jump is treated as the display copy or a missed load and re-baselined.
A new state must hold for 15 frames before it counts, which rejects the
Checklist screen's transient all-ones display initialisation.

## Console

The hub currently accepts only the SPEC's consoles and none is the DS. Events
lists do not use the field, so the list says `"console": "gba"` as a stand-in
until RecompLauncher adds `nds`.

## Beaten / Mastered

`Ultimate-Boss Master` is the only `win`. A game is Beaten when the final boss
is defeated, and Mastered when all 35 Checklist tasks are complete.
