# Simulation Plan

Goal: improve the autopilot with measured replay and evaluation, not subjective strategy tweaks.

## Scope

Build the simulator in layers.

1. **Combat decision replay**
   - Input: real bridge combat states captured in `logs/autopilot-*.jsonl`.
   - Output: what action the current policy would choose, compared with what the old run chose.
   - This does not try to advance the full game state. It scores local decisions and labels likely mistakes.

2. **One-turn tactical simulator**
   - Simulate a single player turn from a captured state.
   - Model energy, card costs, block, damage, vulnerable/weak/strength, obvious cost changes, potions.
   - Use it to search card sequences and estimate missed lethal/avoidable damage.
   - Implemented entry point: `npm run autopilot:simulate -- --latest 10`.

3. **Combat rollout model**
   - Learn transition estimates from real logs: HP deltas after actions, enemy HP deltas, turn changes, reward outcomes.
   - This is approximate and should be used to rank policies, not as truth.

4. **Run-segment evaluator**
   - Evaluate route + rewards over a segment, for example from floor 1 to Act 1 boss.
   - This needs long-term resource accounting: deck changes, relics, potions, HP, gold, rests, shops.

## Open Questions

### How should state be simulated?

Use two state classes:

- **ObservedState**: exact bridge JSON from a real run. This is ground truth.
- **EstimatedState**: a simplified projection used only for ranking choices.

Do not pretend the estimated state is exact. For combat, start with:

- player HP/block/energy
- hand/draw/discard/exhaust counts and known cards
- enemy HP/block/intents/status
- potions
- simple buffs/debuffs

For long-term state:

- deck list
- relic list
- potion inventory
- current HP/max HP
- gold
- act/floor/path context

Potion consumption is long-term. The evaluator should track:

- potion used in combat
- potion held at death
- estimated potion value saved
- whether a potion slot was full before a reward/shop

### What should the first useful simulator include?

Start with combat-only replay. It gives immediate signal without brittle full-game emulation.

Then add reward and route evaluation as separate modules:

- **Combat**: local tactical quality.
- **Reward**: did the deck need frontload/block/draw/scaling/AoE?
- **Route**: did HP/deck power justify elites and hard fights?

Do not mix them too early. A bad combat choice and a bad route choice need different fixes.

## Quantitative Gates

For each policy change, compare against previous logs:

- average max floor
- Act 1 boss reach rate
- Act 2 reach rate
- elite survival rate
- HP lost per combat
- missed lethal count
- avoidable damage estimate
- potion held at death
- reward loops/control failures

## Current Tools

- `npm run autopilot:analyze -- --latest N`: aggregate run progress, control failures, HP loss, negative plans, and recommendations.
- `npm run autopilot:replay -- --latest N`: compare old logged first-card choices against the current heuristic scorer.
- `npm run autopilot:simulate -- --latest N`: run an approximate one-turn tactical search from recorded combat states.
- `npm run autopilot:batch -- --runs N --max-steps M --auto-continue-after-reflect`: gather comparable live bridge runs for baseline/candidate measurement.

A change is only accepted as better if it improves progress metrics or reduces mistake metrics without increasing early deaths.
