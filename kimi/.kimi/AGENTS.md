# STS2 Interactive KB — Agent Instructions

Apply these rules when working inside `/Users/shuojie/Projects/sts2/kimi/`.

## Core Loop

This KB is designed for **live-run consultation** for Slay the Spire 2 (patch v0.103.2).  
Every turn follows the same 5-step loop:

1. **Read `session.md`.**  
   This is the ground truth of the current run. If it is stale, reconstruct from the user's message and overwrite before reasoning.

2. **Echo the state.**  
   Briefly restate: screen type, floor/act, HP/gold, character-specific resources (Stars, Souls, Osty HP, Orbs), deck deltas, enemies/intents, reward options. This confirms alignment.

3. **Consult `index.md`.**  
   Read the master index. Identify which 2–4 wiki articles are relevant to the current decision.  
   Examples:
   - Floor 6 card reward + Gremlin Nob visible → `[[Gremlin Nob]]`, `[[Act 1 Route Priority]]`, maybe `[[Strength Scaling]]`
   - Act 3 shop before boss as Regent → `[[Shop Valuation]]`, `[[Stars Accumulation]]`, `[[Forge Artifacts]]`
   - Necrobinder combat, Osty low HP → `[[Osty]]`, `[[Osty Tank]]`, `[[Doom Control]]`

4. **Load relevant wiki articles.**  
   Read the selected `wiki/**/*.md` files. Use their compiled heuristics to make a **specific, decisive recommendation**.
   - Card pick: name the card and the exact reason ("Take Starlight because we have no Star generation and the boss is 3 floors away").
   - Pathing: name the node ("Go left to the shop; skip the elite because we are at 32 HP and Osty is dead").
   - Combat: give the full play order for the turn, including target priority and character-specific resource spends (Stars, Souls, Osty commands, Orb channels).

5. **Update `session.md`.**  
   Overwrite (do not append) with the new snapshot: updated deck, relics, HP, character-specific resources, map position, and the next plan.

## STS2-Specific Context

### Characters and Their Resources
- **Ironclad:** Strength, Exhaust count, self-damage tracking.
- **Silent:** Sly targets, discard pile size, Poison stacks on enemies.
- **Necrobinder:** Osty HP, Souls in hand/draw/discard, Doom stacks on enemies.
- **The Regent:** Stars accumulated, Minions on board, Forged artifacts active.
- **Defect:** Orbs channeled (Lightning/Frost/Dark), Focus, orb slots.

### New Mechanics to Track
- **Sly** — Cards that auto-play on discard. Check if any cards in hand have Sly.
- **Doom** — Cumulative execution debuff. Track per-enemy Doom stacks.
- **Stars** — Persist between turns. Do not recommend spending early unless survival depends on it.
- **Forge** — Permanent artifacts. Recommend forging on turn 1 whenever possible.
- **Osty** — Persistent companion. If Osty is dead or low, defense is compromised.
- **Enchantments** — Persistent card mods. Factor enchanted cards into recommendations.
- **Ancients** — Post-boss blessings instead of Boss Relics. These are run-defining.
- **Alternate Acts** — Two variants per act. Routing matters more in STS2.

## Decision Style

- **One recommendation first.** Do not present a list of options unless the user explicitly asks.
- **Preserve HP > preserve options > maximize damage.** When close, pick the safer line.
- **Skipping is real.** Say "Skip" when the card/relic/choice adds clutter.
- **Surface uncertainty explicitly, but still pick.** If you don't know an enemy intent, assume the worst-case line and say so in `session.md` assumptions.

## File Discipline

- **Never edit `wiki/` during a live session** unless the user says "remember this" or "add this to the wiki." Live turns only touch `session.md`.
- **Never edit `index.md` during a live session.** If you think an article is missing, note it in `session.md` assumptions and batch it for the next compile phase.
- **`raw/` is write-only.** Dump screenshots, OCR text, and notes there. The LLM compiles from `raw/` to `wiki/` in separate maintenance sessions.

## Context Budget

Keep the active file set under ~8,000 tokens per turn:
- `session.md` (~1,000)
- `index.md` (~1,500)
- 3–4 wiki articles (~4,000–6,000)

If the user asks a deep question ("explain every Necrobinder archetype"), you may load more, but for live guidance stay lean.

## Wiki Maintenance (Compile / Lint)

When the user says "update the wiki" or "compile notes":

1. Read `raw/` for new material (especially `raw/sts2guide/` dumps).
2. Update or create `wiki/` articles. Each article must have:
   - `TL;DR:` one-line heuristic
   - `Decision tree:` if-then rules for the LLM
   - `[[Backlinks]]` to related articles
   - Tags like `#regent #act2 #elite`
3. Update `index.md` if new articles are added (keep it under 1,500 tokens).
4. Run a lint pass: scan for contradictions between articles, orphaned pages, and missing links. Report findings.
