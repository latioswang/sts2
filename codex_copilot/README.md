# codex_copilot

Agent-first Slay the Spire 2 copilot workspace.

This project intentionally starts clean. It does not depend on the legacy `../codex` web app or JSON/data app architecture. The preferred interface is the CLI-Anything Slay the Spire II bridge: a real in-game `STS2_Bridge` mod plus `.venv/bin/cli-anything-sts2`, backed by a Markdown knowledge base in `kb/`. Codex can still fall back to Computer Use when bridge state is unavailable or incomplete.

## Layout

- `AGENTS.md`: operating prompt for autonomous play.
- `game_bridge/`: local notes for the CLI-Anything bridge workflow.
- `vendor/cli-anything-sts2/`: vendored CLI-Anything Slay the Spire II harness and bridge mod installer.
- `kb/manual/`: stable play policy and decision guidance.
- `kb/wiki/current/`: latest Markdown pages fetched from `https://slaythespire.wiki.gg/`.
- `kb/wiki/history/`: dated page snapshots when wiki content changes.
- `kb/lessons/pending/`: drafted learnings from user-resolved ambiguities.
- `kb/lessons/applied/`: accepted learned rules.
- `logs/`: run logs and decision records.
- `scripts/`: maintenance helpers for sync, lookup, logging, and lesson drafting.

## Common Commands

```bash
npm run bridge:install-mod
npm run bridge:state
npm run bridge:raw-state
npm run sts2 -- --help
npm run sts2 -- continue-game
npm run sts2 -- start-game --character IRONCLAD --ascension 0
npm run sts2 -- play-card 0 --target ENEMY_0
npm run sts2 -- end-turn
npm run autopilot
npm run autopilot:analyze -- --latest 10
npm run autopilot:regress -- --json-out logs/regression-latest.json
npm run autopilot:simulate -- --latest 10
npm run autopilot:climb -- --target-ascension 0
node scripts/sync_wiki_kb.mjs
node scripts/rebuild_catalog.mjs
node scripts/find_kb.mjs "Ironclad"
node scripts/new_run_log.mjs --character Ironclad
node scripts/draft_lesson.mjs --title "Low HP route safety" --question "Which route?" --answer "Take the rest route unless elite damage is solved."
```

`sync_wiki_kb.mjs` uses the public wiki.gg MediaWiki API and writes normalized Markdown into `kb/wiki/`.

## Verified Bridge Status

The CLI-Anything bridge has been installed and proven live on this machine. The working install uses flat mod files in:

```text
~/Library/Application Support/Steam/steamapps/common/Slay the Spire 2/SlayTheSpire2.app/Contents/MacOS/mods/STS2_Bridge.dll
~/Library/Application Support/Steam/steamapps/common/Slay the Spire 2/SlayTheSpire2.app/Contents/MacOS/mods/STS2_Bridge.json
```

When the game is running with the bridge loaded, `npm run bridge:state` returns textual game state, and `npm run sts2 -- <command>` controls the game through `http://localhost:15526/api/v1/singleplayer`.

See `kb/manual/bridge-control.md` before modifying bridge setup.

## Memory Model

The copilot improves by writing local project memory, not by assuming model memory persists.

1. During a run, uncertain decisions go into the run log.
2. When the user answers an ambiguity, the agent uses the answer immediately.
3. The agent drafts a reusable lesson in `kb/lessons/pending/`.
4. After review, accepted lessons move to `kb/lessons/applied/` or get folded into `kb/manual/`.

Core prompt changes should be rare. `AGENTS.md` stays focused on global behavior; gameplay specifics belong in the KB.
