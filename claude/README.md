# sts2-coach

A Karpathy-style interactive coach for Slay the Spire 2. Chat naturally
about your run; the coach derives recommendations from base mechanics,
shows the math, names failure modes, and cites the chunks it leaned on.

Game data is sourced from
[**spire-codex**](https://github.com/ptrlrd/spire-codex), which decompiles
the STS2 .NET DLL and publishes structured per-language JSON for cards,
relics, monsters, encounters, events, powers, and characters.

## Install

```bash
cd claude
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
brew install pngpaste            # only needed for clipboard screenshots

cp .env.example .env             # fill in ANTHROPIC_API_KEY (and OPENAI_API_KEY for ingest)
```

## Build the KB (one-shot per game patch)

```bash
python -m ingest.fetch           # pull JSON from spire-codex (eng default)
python -m ingest.chunk           # raw -> data/chunks.jsonl
python -m ingest.embed           # chunks -> data/embeddings.npy
```

Pass `--lang deu / fra / spa / jpn / kor / ...` to `ingest.fetch` for any
of the 14 languages spire-codex publishes. The runtime coach works without
a KB — retrieval degrades to "reason from first principles" — but you'll
get sharp, citation-backed answers with it built.

## Run the coach

Three modes — same backend (extract → vision → retrieve → coach), three surfaces.

```bash
python -m coach.web                        # web UI (recommended)
python -m coach                            # REPL
python -m coach --ask "your question"      # one-shot mode
```

### Web UI

```bash
python -m coach.web                # http://127.0.0.1:8765
python -m coach.web --port 9000    # custom port
```

The page has three regions:

- **Run state form** (right side) — character, act, floor, hp, gold, relics,
  deck, potions, notes. Edits are sent with the next turn. Pre-filled from
  `.run_state.json`.
- **Composer** (bottom) — freeform question textarea. **Paste a screenshot
  anywhere on the page** (`Cmd+V`) and it attaches to the next turn. Or
  click the dropzone to pick a file. `Cmd/Ctrl+Enter` sends.
- **Chat history** (left) — every prior turn replayed: state delta echoed,
  retrieved chunk IDs, the coach's full response in rendered markdown.

State and history persist server-side in `.run_state.json` and
`data/history.jsonl` — refresh the page anytime; you won't lose the run.
Click **reset** in the header to clear both.

You'll see a state header and a `you›` prompt. Talk normally:

```
[no run state yet — describe your run to get started]
you› I'm playing necrobinder, act 1 floor 7, 60/72 hp, just got Burning Blood
  Δ character -> necrobinder
  Δ act -> 1
  Δ floor -> 7
  Δ hp -> 60/72
  Δ +relic Burning Blood

[necrobinder · A1F7 · 60/72hp · 1 relics · 0 cards]
you› my deck is 4 strikes 4 defends bash and ascender's bane.
  Δ +deck Strike, Strike, Strike, Strike, Defend, Defend, Defend, Defend, Bash, AscendersBane

[necrobinder · A1F7 · 60/72hp · 1 relics · 10 cards]
you› elite ahead — what's gremlin nob about?
coach› (cites monster:gremlin_nob; lays out HP, intents, attack pattern;
        derives expected incoming damage; recommends preserving block on
        the right turns)
```

### Screenshots

Two ways:

**Drag-and-drop**: drag a screenshot file into the chat window. Most
modern terminals (iTerm2, Terminal.app, kitty) paste the path. The coach
detects the path, runs vision, merges deck/relics it finds.

**Clipboard**: take a clipboard screenshot (`Cmd+Shift+Ctrl+4`) and say
"read clipboard". Requires `pngpaste` (`brew install pngpaste`).

### Meta commands

- `:state` — print the current run state JSON
- `:reset` — clear the run state
- `:quit` / Ctrl+D — exit

## Adding your own notes

Add `## ` headed sections to `data/manual/archetypes.md` (or new files in
`data/manual/`). Re-run `python -m ingest.chunk && python -m ingest.embed`
and they'll surface in retrieval.

## Layout

```
coach/
  __main__.py    — chat REPL (also `--ask MSG` one-shot)
  web.py         — FastAPI server + SSE streaming
  static/        — single-page web UI (vanilla HTML/JS)
  state.py       — RunState + immutable merge_delta
  history.py     — append-only turn log (data/history.jsonl)
  extract.py     — chat text -> (delta, question, image hint)
  vision.py      — screenshot -> delta (drag-drop or clipboard)
  retrieve.py    — numpy cosine top-k
  header.py      — state header renderer
  prompts.py     — COACH + EXTRACTOR + VISION templates  ← the heart
ingest/
  fetch.py       — pull spire-codex JSON into data/raw/<lang>/
  chunk.py       — raw json -> chunks.jsonl
  embed.py       — chunks -> embeddings.npy
data/
  raw/           — fetched codex JSONs (gitignored)
  chunks.jsonl   — canonical chunks (gitignored)
  embeddings.npy — float32 [N, D] (gitignored)
  manual/        — hand-curated archetype notes + KB shape doc
tests/           — pytest
```

## Models

Configurable via env (defaults in `.env.example`):

| Var | Default | Used by |
|---|---|---|
| `STS2_COACH_MODEL` | `claude-opus-4-7` | the actual coaching turn |
| `STS2_EXTRACTOR_MODEL` | `claude-sonnet-4-6` | chat -> delta |
| `STS2_VISION_MODEL` | `claude-sonnet-4-6` | screenshot -> delta |
| `STS2_EMBED_MODEL` | `text-embedding-3-small` | ingest only |

## Tests

```bash
pytest -q
```
