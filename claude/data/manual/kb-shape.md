# KB shape and limits

The KB is rebuilt from the **spire-codex** project
(https://github.com/ptrlrd/spire-codex), which decompiles the STS2 .NET DLL
and publishes structured JSON. Each chunk in retrieval is one entity from
that decompile.

## What the corpus contains

- **Cards** (~576): name, color (character), cost, type, rarity, full
  effect text with resolved numbers (damage, block, hit count, powers
  applied, draw, energy gain, hp loss), keywords, tags, upgrade
  differential.
- **Relics**: name, rarity, pool (which character can find it), full
  effect text, shop price band.
- **Potions**: name, rarity, pool, full effect text.
- **Monsters** (~115): name, HP range, ascension HP, full move list with
  intents, damage and block values per move, attack pattern (cycle /
  random / conditional / mixed) with description, innate powers, and
  which encounters they appear in.
- **Encounters**: name, room type (Monster / Elite / Boss), act, monster
  composition, loss text.
- **Events**: name, act, narrative description, preconditions, full
  option list with outcomes.
- **Powers** (buffs / debuffs / counters): name, type, stack rule, effect.
- **Characters**: starting HP, gold, energy, orb slots, starting deck and
  relics, unlock chain.
- **Acts / intents / keywords / orbs / afflictions / enchantments / epochs**:
  small reference tables.

## What the corpus does NOT contain

- Strategy commentary, tier rankings, or matchup advice. The codex is the
  game's own data — meta-strategy is up to you (reason from base mechanics)
  and the hand-curated `data/manual/*.md` notes.
- Patch deltas across versions. The codex is regenerated from a single
  game build at a time.
- Map / route topology beyond per-act room counts.

## Implication for coaching

Trust retrieved chunks for numbers — they came from the DLL itself.
Where retrieval comes back empty for the entity in question, say so and
ask the player. Do not guess from STS1 memory.

## Refresh

```
python -m ingest.fetch       # re-pull JSON from spire-codex (eng default)
python -m ingest.chunk
python -m ingest.embed
```

Pass `--lang deu` (or jpn / fra / spa / kor / etc.) to fetch a different
shipped language.
