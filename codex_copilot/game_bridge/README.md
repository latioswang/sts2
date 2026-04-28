# game_bridge

This project uses the CLI-Anything Slay the Spire II bridge, not a local stub.

The real bridge has two pieces:

- `vendor/cli-anything-sts2/`: vendored CLI-Anything harness source.
- `STS2_Bridge`: an in-game mod installed into the Steam game directory's flat
  `SlayTheSpire2.app/Contents/MacOS/mods/` directory.

The bridge mod runs inside Slay the Spire 2 and exposes:

```text
http://localhost:15526/api/v1/singleplayer
```

The CLI command is:

```bash
.venv/bin/cli-anything-sts2
```

## Setup

Install the mod into the local Steam game directory:

```bash
npm run bridge:install-mod
```

Then launch Slay the Spire 2 through Steam and enable `STS2_Bridge` in the mod manager.

## Agent Commands

Always read state first:

```bash
npm run bridge:state
```

Raw bridge JSON:

```bash
npm run bridge:raw-state
```

Run any CLI-Anything STS2 command:

```bash
npm run sts2 -- --help
npm run sts2 -- start-game --character IRONCLAD --ascension 3
npm run sts2 -- play-card 0 --target ENEMY_0
npm run sts2 -- end-turn
npm run sts2 -- choose-map 1
npm run sts2 -- pick-card-reward 2
npm run sts2 -- skip-card-reward
```

If `bridge:state` says it cannot connect, the game is not running with `STS2_Bridge` enabled.
