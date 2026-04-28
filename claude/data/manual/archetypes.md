# Hand-curated archetype notes

These are atomic notes written from first principles — the kind of thing a
patient teacher would derive on a whiteboard. Each `## ` heading becomes
one chunk in the KB. Add your own as you play.

The format is:
- claim in one or two sentences,
- the math or mechanic that makes it true,
- the failure mode that makes it false.

## Strike-density vs scaling tension

Every starter Strike does 6 damage. A scaling card that adds permanent +1
strength pays back after the third hit. So in a deck of 10 cards (5 attacks
that scale), a +1 strength gain is +5 damage *per turn it would have hit*,
amortized across the run. In a deck of 30 cards (10 attacks), the same
strength gain is worth 2x as much.
**Failure mode:** if the deck has scaling but no draw, you don't see the
scaled cards often enough to cash in.

## Energy curve as the binding constraint

You start with 3 energy/turn. A 0-cost card that draws nothing is just a
deck-thinning bet. A 0-cost card that does something is a free action and
should be valued at roughly the cost of an equivalent 1-cost card.
Conversely, a 3-cost card has to do at least 3x the work of a 1-cost card
to be worth playing — and locks out the rest of your turn.

## Skip a card pick when nothing is a +EV swap

A new card replaces an *expected draw* of an existing card. If your worst
card is a Strike and the offered card is "Strike+ but with a downside", the
swap is negative EV. Skipping costs nothing but the option value.
**Failure mode:** if you're scaling-starved on Act 2+, even a mediocre
scaler beats the option value of skipping.

## Block math on Act 1 elites

Most Act 1 elites deal ~10–14 over two turns. Defend gives 5 block. So
two Defends is exactly the bar to take 0–4 damage from the front-loaded
attacks. Anything that lets you skip a Defend (relics, draw, stalls) is
worth its weight in HP.

## Curse and status density penalty

A curse in a 12-card deck means each draw has an 8% chance to brick a
slot. By the time you cycle through, you've eaten ~1 dead draw per 12.
The cost compounds in long fights. Cards or relics that exhaust curses
(or convert them) should be priced at "removed curse worth" + "exhaust
synergy" — not just one of those.

## When to take a relic over HP at the shop

Gold is a fungible resource. HP is consumed at a known rate (~10/floor
in Act 1, ~15/floor in Act 2). A relic that prevents 5 HP/floor of
incidental damage pays back its cost in 2–3 floors. A relic that gives
+1 strength is worth roughly +1 damage × number of attacks played for
the rest of the run — usually a much bigger number than its gold cost.
**Failure mode:** if you're under 30% HP and the next floor is an elite,
HP is the right buy.
