# Iteration Plan

This project should improve by measured experiments.

## Baseline

Run batches with the current policy and keep the logs.

```bash
npm run autopilot:batch -- --runs 10 --max-steps 500 --auto-continue-after-reflect --label baseline
npm run autopilot:analyze -- --latest 10
npm run autopilot:replay -- --latest 10
npm run autopilot:simulate -- --latest 10
```

## Candidate Changes

Each strategy change needs a hypothesis:

- control reliability: fewer stale/repeat blocks
- combat tactics: fewer negative plans, less state HP loss
- reward drafting: higher Act 1 boss reach rate, fewer deck-deficit deaths
- route policy: better elite survival and Act 2 reach rate
- potion policy: fewer potion-held-at-death losses

Run the same batch size after each change.

## Acceptance Criteria

For small samples, accept a change only if it improves at least one primary metric without making early deaths worse.

Primary metrics:

- average max floor
- Act 1 boss clear or Act 2 reach rate
- Act 3 reach rate
- win rate

Secondary metrics:

- state HP lost
- negative combat plans
- end turns with energy/playable cards
- potion uses in costly fights
- bridge stale/repeat blocks

## Simulator Roadmap

1. Replay logged decisions and score policy mismatches.
2. Add one-turn search from observed combat states.
3. Add approximate combat rollouts learned from logs.
4. Add run-segment evaluation for route/reward/potion resource tradeoffs.

Do not optimize against the approximate simulator alone. Real bridge batch results are the source of truth.
