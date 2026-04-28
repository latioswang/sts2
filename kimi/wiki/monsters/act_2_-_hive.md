# Monsters: Act 2 - Hive

> 25 monsters

## Bowlbug (Egg)
- HP 21-22, Type: Normal
- Pattern: Always uses Bite
- Moves:
  - Bite (Attack + Defend)

## Bowlbug (Nectar)
- HP 35-38, Type: Normal
- Pattern: Thrash → Buff → Thrash → repeat
- Moves:
  - Thrash (Attack)
  - Buff (Buff)
  - Thrash (Attack)

## Bowlbug (Rock)
- HP 45-48, Type: Normal
- Pattern: Starts with Headbutt
- Moves:
  - Headbutt (Attack)
  - Dizzy (Stun)

## Bowlbug (Silk)
- HP 40-43, Type: Normal
- Pattern: Cycle: TRASH → TOXIC_SPIT
- Moves:
  - Trash (Attack)
  - Toxic Spit (Debuff)

## Chomper
- HP 60-64, Type: Normal
- Pattern: Cycle: CLAMP → SCREECH
- Moves:
  - Clamp (Attack)
  - Screech (Status)

## Crusher
- HP 209-None, Type: Boss
- Pattern: Thrash → Enlarging Strike → Bug Sting → Adapt → Guarded Strike → repeat
- Moves:
  - Thrash (Attack)
  - Enlarging Strike (Attack)
  - Bug Sting (Attack + Debuff)
  - Adapt (Buff)
  - Guarded Strike (Attack + Defend)

## Decimillipede Segment (Back)
- HP 40-46, Type: Elite
- Pattern: Unknown pattern
- Moves:
  - Writhe (Attack)
  - Bulk (Attack + Buff)
  - Constrict (Attack + Debuff)
  - Dead (Unknown)
  - Reattach (Heal)

## Decimillipede Segment (Front)
- HP 40-46, Type: Elite
- Pattern: Unknown pattern
- Moves:
  - Writhe (Attack)
  - Bulk (Attack + Buff)
  - Constrict (Attack + Debuff)
  - Dead (Unknown)
  - Reattach (Heal)

## Decimillipede Segment (Middle)
- HP 40-46, Type: Elite
- Pattern: Unknown pattern
- Moves:
  - Writhe (Attack)
  - Bulk (Attack + Buff)
  - Constrict (Attack + Debuff)
  - Dead (Unknown)
  - Reattach (Heal)

## Entomancer
- HP 145-None, Type: Elite
- Pattern: Always uses Beeeees!
- Moves:
  - Pheromone Spit (Buff)
  - Beeeees! (Attack)
  - Spear! (Attack)

## Exoskeleton
- HP 24-28, Type: Normal
- Pattern: then random: Skitter (no repeat), Mandible (no repeat); then conditional: Skitter (if base.Creature.SlotName == "first") / Mandible (if base.Creature.SlotName == "second") / Enrage (if base.Creature.SlotName == "third") / Rand (if base.Creature.SlotName == "fourth")
- Moves:
  - Skitter (Attack)
  - Mandible (Attack)
  - Enrage (Buff)

## Hunter Killer
- HP 121-None, Type: Normal
- Pattern: Starts with Tenderizing Goop
- Moves:
  - Tenderizing Goop (Debuff)
  - Bite (Attack)
  - Puncture (Attack)

## Infested Prism
- HP 200-None, Type: Elite
- Pattern: Jab → Radiate → Whirlwind → Pulsate → repeat
- Moves:
  - Jab (Attack)
  - Radiate (Attack + Defend)
  - Whirlwind (Attack)
  - Pulsate (Buff + Defend)

## Knowledge Demon
- HP 379-None, Type: Boss
- Pattern: Starts: Curse of Knowledge → Slap → Knowledge Overwhelming → Ponder; then conditional: Curse of Knowledge (if _curseOfKnowledgeCounter < 3) / Slap (if _curseOfKnowledgeCounter >= 3)
- Moves:
  - Curse of Knowledge (Debuff)
  - Slap (Attack)
  - Knowledge Overwhelming (Attack)
  - Ponder (Attack + Heal + Buff)

## Louse Progenitor
- HP 134-136, Type: Normal
- Pattern: Always uses Web Cannon
- Moves:
  - Web Cannon (Attack + Debuff)
  - Pounce (Attack)
  - Curl and Grow (Defend + Buff)
- Innate: [{'power_id': 'CURL_UP', 'amount': 14, 'amount_ascension': 18}]

## Myte
- HP 61-67, Type: Normal
- Pattern: then conditional: Toxic Cornucopia (if base.Creature.SlotName == "first") / Suck (if base.Creature.SlotName == "second")
- Moves:
  - Toxic Cornucopia (Status)
  - Bite (Attack)
  - Suck (Attack + Buff)

## Ovicopter
- HP 124-130, Type: Normal
- Pattern: Starts: Lay Eggs → Smash → Tenderizer; then conditional: Lay Eggs (if CanLay) / Nutritional Paste (if !CanLay)
- Moves:
  - Lay Eggs (Summon)
  - Smash (Attack)
  - Tenderizer (Attack + Debuff)
  - Nutritional Paste (Buff)

## Rocket
- HP 199-None, Type: Boss
- Pattern: Targeting Reticle → Precision Beam → Charge Up → Laser → Recharge → repeat
- Moves:
  - Targeting Reticle (Attack)
  - Precision Beam (Attack)
  - Charge Up (Buff)
  - Laser (Attack)
  - Recharge (Sleep)

## Slumbering Beetle
- HP 86-None, Type: Normal
- Pattern: Starts with Snore
- Moves:
  - Snore (Sleep)
  - Roll Out (Attack + Buff)
- Innate: [{'power_id': 'PLATING', 'amount': 15, 'amount_ascension': 18}]

## Spiny Toad
- HP 116-119, Type: Normal
- Pattern: Protruding Spikes → Spike Explosion → Tongue Lash → repeat
- Moves:
  - Protruding Spikes (Buff)
  - Spike Explosion (Attack)
  - Tongue Lash (Attack)

## The Insatiable
- HP 321-None, Type: Boss
- Pattern: Liquify Ground → Thrash Move 1 → Lunging Bite → Salivate → Thrash Move 2 → repeat
- Moves:
  - Liquify Ground (Buff + Status)
  - Thrash Move 1 (Attack)
  - Thrash Move 2 (Attack)
  - Lunging Bite (Attack)
  - Salivate (Buff)

## The Obscura
- HP 123-None, Type: Normal
- Pattern: Starts with Illusion
- Moves:
  - Illusion (Summon)
  - Piercing Gaze (Attack)
  - Sail (Buff)
  - Hardening Strike (Attack + Defend)

## Thieving Hopper
- HP 79-None, Type: Normal
- Pattern: Thievery → Flutter → Hat Trick → Nab → Escape → repeat
- Moves:
  - Thievery (Attack + Debuff)
  - Nab (Attack)
  - Hat Trick (Attack)
  - Flutter (Buff)
  - Escape (Escape)

## Tough Egg
- HP 14-18, Type: Normal
- Pattern: Always uses HATCH
- Moves:
  - HATCH (Summon)
  - Nibble (Attack)

## Tunneler
- HP 87-None, Type: Normal
- Pattern: Bite → Burrow → Below Move 1 → repeat
- Moves:
  - Bite (Attack)
  - Burrow (Buff + Defend)
  - Below Move 1 (Attack)
  - Dizzy (Stun)
