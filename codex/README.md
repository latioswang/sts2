# Spiremind

Spiremind is a standalone, local-first Slay the Spire 2 coach. It resolves your run state against the synced fact KB in `data/*.json`, scores the decision locally, and can then hand the evidence bundle to the local `codex` CLI for a second-pass answer. The browser never talks to an external API directly.

## What ships

- A local web app with no build step and no package install.
- A left-panel run-state editor for character, act, floor, HP, gold, threat, deck, relics, potions, map branches, and current decision.
- Tag-chip typeahead inputs for `Choices + screenshots`, `Deck`, `Relics / inventory`, and `Potions`, all backed by the synced Spire Codex snapshot.
- A merged `Choices + screenshots` block so you can type options and paste or pick screenshots in one place.
- A realtime `Codex trace` panel that streams server status plus Codex stdout and stderr while a live run is in flight.
- A right-panel coach that answers with the best move now, why, what would change the answer, fallback, confidence, and grounding notes.
- A reasoning tab that shows the KB-first evidence bundle, solver trace, scored options, and the exact prompt packet sent to Codex.
- A KB atoms tab for the editable strategy notes in `data/strategy/`.
- A patch desk for the Spire Codex sync workflow and note-status tracking.
- A tiny local Node server that serves the app and streams `codex exec` responses over `/api/advice`.

## Codex Setup

1. Make sure the local `codex` CLI works in the terminal where you will start the server.
   The important part is that `codex` is installed and already authenticated in that shell.

2. Copy the example env file:

```bash
cd /Users/shuojie/Projects/sts2/codex
cp .env.example .env
```

3. Optionally set the local runner config in `.env`:

```bash
CODEX_COMMAND=codex
CODEX_MODEL=gpt-5.5
CODEX_TIMEOUT_MS=180000
PORT=4173
```

4. Start the local server:

```bash
cd /Users/shuojie/Projects/sts2/codex
node server.js
```

5. Open `http://127.0.0.1:4173`.

6. In the app:
- Leave `Codex live on` enabled if you want the live second-pass answer.
- Fill in your run state.
- Use `Choices + screenshots` as the fast path for reward screens, maps, shops, and inventory panels.
- Click one of the analysis buttons and watch `Codex trace` for live progress.

If the top-right `Codex` chip shows a model name, the live path is connected. If it shows `Not configured` or `Serve over http`, the app falls back to the local deterministic coach.

## Local-Only Mode

You can still run the same server without live Codex synthesis.

```bash
cd /Users/shuojie/Projects/sts2/codex
node server.js
```

Then turn `Codex live` off in the UI. The app will stay fully local and use only the KB-first deterministic advisor.

## How To Enter Run Data

- `Choices + screenshots`, `Deck`, `Relics / inventory`, and `Potions` are tag-chip fields with autocomplete.
- Press `Enter` to commit the literal text you typed.
- Use arrow keys or click to explicitly pick a suggestion from the dropdown.
- Unknown items can still be tagged manually with bracket syntax:

```text
Arc Lattice [orb, focus, scaling]
Emergency Plating [block, stability]
Skip
```

- Map branches should be one per line:

```text
Safe: hallway, event, rest, boss
Greedy: elite, hallway, elite, rest, boss
```

- Screenshots are attached to the live Codex run. After a live run finishes, any clearly visible fields that Codex can read are synced back into the form.

## Files

- `index.html`: app shell and layout.
- `styles.css`: visual system and responsive layout.
- `data/knowledge.js`: async loader that combines the synced fact layer with the local strategy overlay.
- `data/spire-codex/`: synced ground-truth JSON snapshot for cards, characters, relics, potions, monsters, encounters, and related entities.
- `data/strategy/`: local editable strategy notes, character overlays, mechanic overlays, and sample runs.
- `scripts/sync-spire-codex.mjs`: refreshes the local fact snapshot from the Spire Codex source.
- `engine.js`: state parsing, retrieval, scoring, and recommendation logic.
- `app.js`: UI glue, persistence, screenshot handling, streamed Codex trace rendering, and prompt packet export.
- `server.js`: static server plus `/api/health` and streamed `/api/advice`, backed by local `codex exec`.
- `.env.example`: configuration template for the local Codex runner.

## Refresh Workflow

The fact layer and strategy layer are intentionally separate.

1. Run `node scripts/sync-spire-codex.mjs`.
2. Review the files under `data/spire-codex/` if you want to inspect what changed.
3. Edit `data/strategy/` if any strategic notes need re-ranking or new caveats.
4. Mark affected notes as `needs_review` in the patch desk.
5. Load sample runs and inspect the solver trace plus Codex-backed output.

## Limits

- The deterministic solver is still heuristic. Codex improves explanation and edge-case reasoning, but it is not a perfect run solver.
- Screenshot sync is conservative: Codex only overwrites fields that are directly visible with high confidence.
- The live trace only shows process output and server status. It does not expose hidden model reasoning.
- Advice quality still depends on the local strategy notes in `data/strategy/`, especially for patch-sensitive rankings and character-specific heuristics.

## What You Need To Do

1. Make sure `codex` works in the terminal where you run the server.
2. Copy `.env.example` to `.env` if you want explicit model or timeout settings.
3. Run `node server.js`.
4. Open `http://127.0.0.1:4173` instead of opening `index.html` directly.
5. Reload the browser tab if it still shows an older cached UI.
6. Keep `Codex live on` enabled and use `Choices + screenshots` plus `Codex trace` during each query.
