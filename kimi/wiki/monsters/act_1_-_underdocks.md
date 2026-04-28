# Monsters: Act 1 - Underdocks

> 22 monsters

## Calcified Cultist
- HP 38-41, Type: Normal
- Pattern: Always uses Incantation
- Moves:
  - Incantation (Buff)
  - Dark Strike (Attack)

## Corpse Slug
- HP 25-27, Type: Normal
- Pattern: Cycle: WHIP_SLAP → GLOMP → GOOP
- Moves:
  - Whip Slap (Attack)
  - Glomp (Attack)
  - Goop (Debuff)
- Innate: [{'power_id': 'RAVENOUS', 'amount': 4, 'amount_ascension': 5}]

## Damp Cultist
- HP 51-53, Type: Normal
- Pattern: Always uses Incantation
- Moves:
  - Incantation (Buff)
  - Dark Strike (Attack)

## Fat Gremlin
- HP 13-17, Type: Normal
- Pattern: Always uses Spawned
- Moves:
  - Spawned (Stun)
  - Flee (Escape)

## Fossil Stalker
- HP 51-53, Type: Normal
- Pattern: Starts with Latch
- Moves:
  - Tackle (Attack + Debuff)
  - Latch (Attack)
  - Lash (Attack)

## Gas Bomb
- HP 7-None, Type: Normal
- Pattern: Always uses Explode
- Moves:
  - Explode (Special)

## Gremlin Merc
- HP 47-49, Type: Normal
- Pattern: Gimme → Double Smash → Hehe → repeat
- Moves:
  - Gimme (Attack)
  - Double Smash (Attack + Debuff)
  - Hehe (Attack + Buff)

## Haunted Ship
- HP 63-None, Type: Normal
- Pattern: Starts with Haunt
- Moves:
  - Ramming Speed (Attack + Debuff)
  - Swipe (Attack)
  - Stomp (Attack)
  - Haunt (Status)

## Lagavulin Matriarch
- HP 222-None, Type: Boss
- Pattern: Starts with Sleep
- Moves:
  - Sleep (Sleep)
  - Slash (Attack)
  - Slash2 (Attack + Defend)
  - Disembowel (Attack)
  - Soul Siphon (Debuff + Buff)

## Living Fog
- HP 80-None, Type: Normal
- Pattern: Advanced Gas → Bloat → Super Gas Blast → repeat
- Moves:
  - Advanced Gas (Attack + Debuff)
  - Bloat (Attack + Summon)
  - Super Gas Blast (Attack)

## Phantasmal Gardener
- HP 26-31, Type: Elite
- Pattern: then conditional: Flail (if base.Creature.SlotName == "first") / Bite (if base.Creature.SlotName == "second") / Lash (if base.Creature.SlotName == "third") / Enlarge (if base.Creature.SlotName == "fourth")
- Moves:
  - Bite (Attack)
  - Lash (Attack)
  - Flail (Attack)
  - Enlarge (Buff)
- Innate: [{'power_id': 'SKITTISH', 'amount': 6, 'amount_ascension': 7}]

## Punch Construct
- HP 55-None, Type: Normal
- Pattern: Cycle: READY → STRONG_PUNCH → FAST_PUNCH
- Moves:
  - READY (Defend)
  - Strong Punch (Attack)
  - Fast Punch (Attack + Debuff)

## Seapunk
- HP 44-46, Type: Normal
- Pattern: Sea Kick → Spinning Kick → Bubble Burp → repeat
- Moves:
  - Sea Kick (Attack)
  - Spinning Kick (Attack)
  - Bubble Burp (Buff + Defend)

## Sewer Clam
- HP 56-None, Type: Normal
- Pattern: Cycle: PRESSURIZE → JET
- Moves:
  - Pressurize (Buff)
  - Jet (Attack)

## Skulking Colony
- HP 70-None, Type: Elite
- Pattern: Smash → Zoom → Inertia → Piercing Stabs → repeat
- Moves:
  - Smash (Attack)
  - Zoom (Attack + Defend)
  - Inertia (Attack + Buff)
  - Piercing Stabs (Attack)

## Sludge Spinner
- HP 37-39, Type: Normal
- Pattern: Starts with Oil Spray
- Moves:
  - Oil Spray (Attack + Debuff)
  - Slam (Attack)
  - Rage (Attack + Buff)

## Sneaky Gremlin
- HP 10-14, Type: Normal
- Pattern: Always uses Spawned
- Moves:
  - Spawned (Stun)
  - Tackle (Attack)

## Soul Fysh
- HP 211-None, Type: Boss
- Pattern: Beckon → De-Gas → Gaze → Fade → Scream → repeat
- Moves:
  - Beckon (Status)
  - De-Gas (Attack)
  - Gaze (Attack + Status)
  - Fade (Buff)
  - Scream (Attack + Debuff)

## Terror Eel
- HP 140-None, Type: Elite
- Pattern: Crash → Thrashmove → repeat
- Moves:
  - Crash (Attack)
  - Thrashmove (Attack + Buff)
  - Stun (Stun)
  - Terror (Debuff)
- Innate: [{'power_id': 'SHRIEK', 'amount': 70, 'amount_ascension': 75}]

## Toadpole
- HP 21-25, Type: Normal
- Pattern: then conditional: Whirl (if !((Toadpole) / Spiken (if ((Toadpole)
- Moves:
  - Spike Spit (Attack)
  - Whirl (Attack)
  - Spiken (Buff)

## Two-Tailed Rat
- HP 17-21, Type: Normal
- Pattern: Random move selection
- Moves:
  - Scratch (Attack)
  - Disease Bite (Attack)
  - Screech (Debuff)
  - Call for Backup (Summon)

## Waterfall Giant
- HP 240-None, Type: Boss
- Pattern: Pressurize → Stomp → Ram → Siphon → Pressure Gun → Pressure Up → repeat
- Moves:
  - Pressurize (Buff)
  - Stomp (Attack + Debuff + Buff)
  - Ram (Attack + Buff)
  - Siphon (Heal + Buff)
  - Pressure Gun (Attack + Buff)
  - Pressure Up (Attack + Buff)
  - About To Blow (Stun)
  - Explode (Special)
