# STS2 Interactive KB — Karpathy Style

An [Andrej Karpathy LLM Knowledge Base](https://gist.github.com/karpathy/xyz) adaptation for **Slay the Spire 2** (Early Access v0.103.2).  
The goal: the LLM reads your **current run state** and guides you step-by-step through card picks, pathing, and combat — consulting a self-maintained markdown wiki instead of raw game data.

## Why this beats static reference files

Static card lists tell you what *Starlight* does. This KB tells you whether to **take** Starlight on floor 8 when you're playing Regent, have 0 Star generation, and the Act 1 boss is 4 floors away.  
Knowledge is **compiled, situational, and linked** — not just catalogued.

## Folder layout

```
kimi/
├── index.md           # Master map. Always load this first. Fits in one context window.
├── session.md         # Current run snapshot. The "game state" the LLM reasons over.
├── raw/               # Unprocessed source material
│   └── sts2guide/     # markitdown dumps from sts2guide.com
├── wiki/              # LLM-compiled, encyclopedia-style articles with backlinks
│   ├── characters/    # Ironclad, Silent, Necrobinder, The Regent, Defect
│   ├── mechanics/     # Sly, Doom, Stars, Forge, Minions, Souls, Osty, Enchantments...
│   ├── archetypes/    # Strength Scaling, Sly Discard, Doom Control, Stars Accumulation...
│   └── acts/          # Act 1–4 routing and boss guides
└── .kimi/
    └── AGENTS.md      # Instructions for the LLM on how to use this KB
```

## The three-stage loop (Karpathy pattern)

### 1. Ingest (`raw/`)
Dump anything: wiki exports, stream transcripts, your own run notes, screenshots with OCR, patch notes.  
**Rule:** do not organize `raw/`. It is a landfill. The LLM sorts it later.

We have already ingested `sts2guide.com` via `markitdown`:
- `raw/sts2guide/guides-main-markitdown.md` — Build archetypes
- `raw/sts2guide/relics-markitdown.md` — Full relic database
- `raw/sts2guide/char-*.md` — Character pages
- `raw/sts2guide/mechanics-markitdown.md` — Core mechanics

### 2. Compile (`wiki/`)
Periodically ask the LLM to read `raw/` and write/update articles in `wiki/`.  
Each article should:
- Have a clear scope (one archetype, one mechanic, one act)
- Link to related articles with `[[WikiLink]]` syntax
- Contain a **TL;DR** (one-line heuristic)
- Contain a **Decision tree** (if-then for the LLM to follow)
- Tag itself: `#regent #act2 #elite #stars`

### 3. Consult (`index.md` + `session.md`)
During a live run, the LLM does not search `raw/`. It:
1. Reads `session.md` (current state)
2. Reads `index.md` (the map)
3. Picks 2–4 relevant `wiki/` articles based on current floor, enemies, and deck shape
4. Loads those articles
5. Outputs **one** recommendation + updates `session.md`

This is faster and more grounded than RAG because the knowledge is *pre-synthesized*.

## Context-window budgeting

| File | Purpose | Approx tokens |
|---|---|---|
| `session.md` | Run state | 1,000 |
| `index.md` | Master map | 1,500 |
| `wiki/...` | 3–4 articles | 4,000–6,000 |
| **Total** | One consult turn | **~8,000** |

At this scale you do not need vector search. Just point the LLM at the files.

## Maintenance (linting)

Every few runs, run a "health check":
> "Scan `wiki/` for contradictions. Is `[[Doom Control]]` advice consistent with `[[Osty Tank]]`? Are there orphaned articles with no backlinks? Suggest 3 new articles based on gaps."

The LLM repairs its own knowledge base.

## What's already compiled

### Characters
- [[Ironclad]] — Strength / Exhaust / Self-damage
- [[Silent]] — Sly / Poison / Shivs
- [[Necrobinder]] — Doom / Osty / Souls
- [[The Regent]] — Stars / Forge / Minions
- [[Defect]] — Orbs / Focus / Sequencing

### Mechanics
- [[Sly]], [[Doom]], [[Stars]], [[Forge]], [[Minions]], [[Souls]], [[Osty]]
- [[Enchantments]], [[Ancients System]], [[Alternate Acts]]
- [[Exhaust Mechanic]], [[Drawpile Mechanic]]

### Archetypes
- [[Strength Scaling]], [[Exhaust Engine]], [[Barricade Tank]]
- [[Sly Discard]], [[Poison Stack]], [[Shiv Spam]]
- [[Doom Control]], [[Osty Tank]], [[Soul Engine]]
- [[Stars Accumulation]], [[Forge Artifacts]], [[Minion Swarm]]

### Acts
- [[Act 1 Route Priority]]

## Next steps

1. **Live test:** Update `session.md` with a real run state and ask for a recommendation.
2. **Compile more:** Ask the LLM to read `raw/sts2guide/` and write missing articles (e.g., `Act 2 Elites`, `Act 3 Bosses`, `Shop Valuation`, `Smith Priority`).
3. **Add your own notes:** Dump personal run observations into `raw/` and compile them into the wiki.
