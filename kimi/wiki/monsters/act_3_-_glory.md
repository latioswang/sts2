# Monsters: Act 3 - Glory

> 23 monsters

## Axebot
- HP 40-44, Type: Normal
- Pattern: Starts with Boot Up
- Moves:
  - Boot Up (Defend + Buff)
  - The One-Two (Attack)
  - Sharpen (Buff)
  - Hammer Uppercut (Attack + Debuff)

## Cubex Construct
- HP 65-None, Type: Normal
- Pattern: Charge Up → Repeater → Repeater Move 2 → Expel Blast → repeat
- Moves:
  - Charge Up (Buff)
  - Repeater (Attack + Buff)
  - Repeater Move 2 (Attack + Buff)
  - Expel Blast (Attack)
  - Submerge (Defend)

## Devoted Sculptor
- HP 162-None, Type: Normal
- Pattern: Always uses Forbidden Incantation
- Moves:
  - Forbidden Incantation (Buff)
  - Savage (Attack)

## Doormaker
- HP 489-None, Type: Boss
- Pattern: Dramatic Open → Hunger → Scrutiny → Grasp → repeat
- Moves:
  - Dramatic Open (Summon)
  - Hunger (Attack)
  - Scrutiny (Attack)
  - Grasp (Attack + Buff)

## Fabricator
- HP 150-None, Type: Normal
- Pattern: then random: Fabricate, Fabricating Strike; then conditional: Rand (if CanFabricate) / Disintegrate (if !CanFabricate)
- Moves:
  - Fabricate (Summon)
  - Fabricating Strike (Attack + Summon)
  - Disintegrate (Attack)

## Flail Knight
- HP 101-None, Type: Elite
- Pattern: Starts with Ram
- Moves:
  - War Chant (Buff)
  - Flail (Attack)
  - Ram (Attack)

## Frog Knight
- HP 191-None, Type: Normal
- Pattern: Starts: Tongue Lash → Strike Down Evil → For the Queen; then conditional: Tongue Lash (if HasBeetleCharged || base.Creature.CurrentHp >= base.Creature.MaxHp / 2) / Beetle Charge (if !HasBeetleCharged && base.Creature.CurrentHp < base.Creature.MaxHp / 2)
- Moves:
  - For the Queen (Buff)
  - Strike Down Evil (Attack)
  - Tongue Lash (Attack + Debuff)
  - Beetle Charge (Attack)
- Innate: [{'power_id': 'PLATING', 'amount': 15, 'amount_ascension': 19}]

## Globe Head
- HP 148-None, Type: Normal
- Pattern: Shocking Slap → Thunder Strike → Galvanic Burst → repeat
- Moves:
  - Thunder Strike (Attack)
  - Shocking Slap (Attack + Debuff)
  - Galvanic Burst (Attack + Buff)

## Living Shield
- HP 55-None, Type: Normal
- Pattern: Starts with Shield Slam; then conditional: Shield Slam (if GetAllyCount() / Smash (if GetAllyCount()
- Moves:
  - Shield Slam (Attack)
  - Smash (Attack + Buff)

## Magi Knight
- HP 82-None, Type: Elite
- Pattern: First Power Shield → Dampen → Ram → Prep → Magic Bomb → repeat
- Moves:
  - First Power Shield (Attack + Defend)
  - Dampen (Debuff)
  - Prep (Defend)
  - Magic Bomb (Attack)
  - Ram (Attack)

## Mecha Knight
- HP 300-None, Type: Elite
- Pattern: Charge → Flamethrower → Windup → Heavy Cleave → repeat
- Moves:
  - Charge (Attack)
  - Flamethrower (Status)
  - Windup (Defend + Buff)
  - Heavy Cleave (Attack)

## Owl Magistrate
- HP 234-None, Type: Normal
- Pattern: Magistrate Scrutiny → Peck Assault → Judicial Flight → Verdict → repeat
- Moves:
  - Magistrate Scrutiny (Attack)
  - Peck Assault (Attack)
  - Judicial Flight (Buff)
  - Verdict (Attack + Debuff)

## Punch Construct
- HP 55-None, Type: Normal
- Pattern: Cycle: READY → STRONG_PUNCH → FAST_PUNCH
- Moves:
  - READY (Defend)
  - Strong Punch (Attack)
  - Fast Punch (Attack + Debuff)

## Queen
- HP 400-None, Type: Boss
- Pattern: Starts: Puppet Strings → Your Mine; then conditional: Burn Bright for Me (if !HasAmalgamDied) / Off with Your Head (if HasAmalgamDied); then conditional: Burn Bright for Me (if !HasAmalgamDied) / Off with Your Head (if HasAmalgamDied)
- Moves:
  - Puppet Strings (Debuff)
  - Your Mine (Debuff)
  - Burn Bright for Me (Buff + Defend)
  - Off with Your Head (Attack)
  - Execution (Attack)
  - Enrage (Buff)

## Scroll of Biting
- HP 31-38, Type: Normal
- Pattern: Random move selection
- Moves:
  - Chomp (Attack)
  - Chew (Attack)
  - More Teeth (Buff)

## Slimed Berserker
- HP 266-None, Type: Normal
- Pattern: Always uses Vomit Ichor
- Moves:
  - Vomit Ichor (Status)
  - Leeching Hug (Debuff + Buff)
  - Smother (Attack)
  - Furious Pummeling (Attack)

## Soul Nexus
- HP 234-None, Type: Elite
- Pattern: Starts with Soul Burn; then random: Soul Burn (no repeat), Maelstrom (no repeat), Drain Life (no repeat)
- Moves:
  - Soul Burn (Attack)
  - Maelstrom (Attack)
  - Drain Life (Attack + Debuff)

## Spectral Knight
- HP 93-None, Type: Elite
- Pattern: Starts: Hex → Soul Slash
- Moves:
  - Hex (Debuff)
  - Soul Slash (Attack)
  - Soul Flame (Attack)

## Test Subject #C14
- HP None, Type: Boss
- Pattern: Starts: Bite → Skull Bash; then conditional: Multi Claw (if Respawns < 2) / Phase3 Lacerate (if Respawns >= 2)
- Moves:
  - Respawn (Heal + Buff)
  - Bite (Attack)
  - Skull Bash (Attack + Debuff)
  - Multi Claw (Attack)
  - Phase3 Lacerate (Attack)
  - Big Pounce (Attack)
  - Burning Growl (Status + Buff)
- Innate: [{'power_id': 'ENRAGE', 'amount': 2, 'amount_ascension': 3}]

## The Forgotten
- HP 106-None, Type: Normal
- Pattern: Always uses Miasma
- Moves:
  - Miasma (Debuff + Defend + Buff)
  - Dread (Attack)

## The Lost
- HP 93-None, Type: Normal
- Pattern: Always uses Debilitating Smog
- Moves:
  - Debilitating Smog (Debuff + Buff)
  - Eye Lasers (Attack)

## Torch Head Amalgam
- HP 199-None, Type: Boss
- Pattern: Tackle 1 → Tackle 2 → Beam → Tackle 3 → Tackle 4 → repeat
- Moves:
  - Tackle 1 (Attack)
  - Tackle 2 (Attack)
  - Beam (Attack)
  - Tackle 3 (Attack)
  - Tackle 4 (Attack)

## Turret Operator
- HP 41-None, Type: Normal
- Pattern: Unload Move 1 → Unload Move 2 → Reload → repeat
- Moves:
  - Unload Move 1 (Attack)
  - Unload Move 2 (Attack)
  - Reload (Buff)
