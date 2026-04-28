---
title: Bridge Control
type: manual
status: active
---

# Bridge Control

Use the CLI-Anything Slay the Spire II bridge as the primary game interface. Do not drive normal gameplay through screenshots when bridge state and actions are available.

## Verified Working Setup

The working bridge is the real `STS2_Bridge` mod from CLI-Anything, not the old local file-backed stub.

Project-local CLI:

```bash
.venv/bin/cli-anything-sts2
npm run sts2 -- --help
```

Installed mod files:

```text
~/Library/Application Support/Steam/steamapps/common/Slay the Spire 2/SlayTheSpire2.app/Contents/MacOS/mods/STS2_Bridge.dll
~/Library/Application Support/Steam/steamapps/common/Slay the Spire 2/SlayTheSpire2.app/Contents/MacOS/mods/STS2_Bridge.json
```

The local mod loader uses this flat `mods/*.dll` and `mods/*.json` layout, matching `BetterSpire2` and `UnifiedSavePath`. Do not restore the nested `mods/STS2_Bridge/` install layout unless the loader behavior changes.

The game folder also has `steam_appid.txt` so direct app launch can initialize Steamworks:

```text
SlayTheSpire2.app/Contents/MacOS/steam_appid.txt
```

## Proof Of Success

The bridge was verified live on this machine:

- Game log showed: `[STS2 Bridge] v0.3.0 server started on http://localhost:15526/`
- `lsof` showed Slay the Spire 2 listening on `127.0.0.1:15526` and `[::1]:15526`.
- `npm run bridge:state` returned live textual combat state with `decision: combat_play`, hand, enemies, relics, piles, energy, HP, and intents.
- `npm run sts2 -- continue-game` returned `status: ok` and moved the game from main menu into the saved run.

## Normal Operation

Read state first:

```bash
npm run bridge:state
```

Inspect raw bridge state when debugging:

```bash
npm run bridge:raw-state
```

Control the game through textual commands:

```bash
npm run sts2 -- continue-game
npm run sts2 -- play-card 1 --target SHRINKER_BEETLE_0
npm run sts2 -- end-turn
npm run sts2 -- choose-map 0
npm run sts2 -- pick-card-reward 1
npm run sts2 -- skip-card-reward
```

For commands requiring a target, prefer exact `entity_id` values from `npm run bridge:state`.

## Troubleshooting

If `npm run bridge:state` cannot connect:

1. Confirm Slay the Spire 2 is running and modded.
2. Check `~/Library/Application Support/SlayTheSpire2/logs/godot.log` for `STS2 Bridge`.
3. Confirm the flat `STS2_Bridge.dll` and `STS2_Bridge.json` files exist in the game `mods/` directory.
4. Confirm `settings.save` has exactly one enabled `STS2_Bridge` entry if the game rewrites mod settings.
5. Relaunch the game after reinstalling the bridge.

In the Codex sandbox, localhost requests may require escalated execution even when the bridge is correctly listening.

