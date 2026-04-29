from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from typing import Any, Callable


Json = dict[str, Any]
CardScore = Callable[[Json], float]
CardFilter = Callable[[Json], bool]


@dataclass
class EnemySim:
    id: str
    name: str
    hp: int
    block: int = 0
    incoming: int = 0
    attack_hits: int = 0
    poison: int = 0
    vulnerable: bool = False
    weak: bool = False
    death_explosion: int = 0

    @property
    def alive(self) -> bool:
        return self.hp > 0


@dataclass
class TurnSim:
    hp: int
    max_hp: int
    block: int
    energy: int
    incoming: int
    room_type: str
    enemies: list[EnemySim]
    strength: int = 0
    cards_played: list[str] = field(default_factory=list)
    card_indexes: list[Any] = field(default_factory=list)
    damage_done: int = 0
    block_gained: int = 0
    utility: float = 0.0
    end_turn_hp_loss: int = 0
    draw_poison: int = 0
    free_skill_charges: int = 0
    duplicate_skill_charges: int = 0
    discard_payoff_energy: int = 0
    discard_payoff_utility: float = 0.0
    skill_limit: int = 0
    skills_played: int = 0
    future_block_ceiling: int = 0
    death_explosion_pending: int = 0

    def clone(self) -> "TurnSim":
        return TurnSim(
            hp=self.hp,
            max_hp=self.max_hp,
            block=self.block,
            energy=self.energy,
            incoming=self.incoming,
            room_type=self.room_type,
            enemies=[EnemySim(**enemy.__dict__) for enemy in self.enemies],
            strength=self.strength,
            cards_played=list(self.cards_played),
            card_indexes=list(self.card_indexes),
            damage_done=self.damage_done,
            block_gained=self.block_gained,
            utility=self.utility,
            end_turn_hp_loss=self.end_turn_hp_loss,
            draw_poison=self.draw_poison,
            free_skill_charges=self.free_skill_charges,
            duplicate_skill_charges=self.duplicate_skill_charges,
            discard_payoff_energy=self.discard_payoff_energy,
            discard_payoff_utility=self.discard_payoff_utility,
            skill_limit=self.skill_limit,
            skills_played=self.skills_played,
            future_block_ceiling=self.future_block_ceiling,
            death_explosion_pending=self.death_explosion_pending,
        )

    @property
    def live_enemies(self) -> list[EnemySim]:
        return [enemy for enemy in self.enemies if enemy.alive]


def card_text(card: Json) -> str:
    return str(card.get("text") or card.get("description") or "").lower()


def card_name(card: Json) -> str:
    return str(card.get("name") or "").lower()


KNOWN_CARD_DAMAGE = {
    "strike": 6,
    "bash": 8,
    "neutralize": 3,
    "slice": 6,
    "quick slash": 8,
    "dash": 10,
    "predator": 15,
    "glass knife": 24,
    "eviscerate": 21,
    "die die die": 13,
    "dagger spray": 8,
    "all-out attack": 10,
    "sucker punch": 7,
}

KNOWN_CARD_BLOCK = {
    "defend": 5,
    "survivor": 8,
    "backflip": 5,
    "leg sweep": 11,
    "cloak and dagger": 6,
    "dodge and roll": 4,
    "deflect": 4,
    "dash": 10,
    "blur": 5,
    "escape plan": 3,
    "shrug it off": 8,
    "flame barrier": 12,
    "impervious": 30,
    "iron wave": 5,
    "true grit": 7,
    "power through": 15,
}


def card_cost(card: Json) -> int:
    raw = card.get("cost")
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        text = str(raw or "").strip()
        if text in {"", "x", "X"}:
            return 0
        return 99


NATIVE_CARD_COSTS = {
    "backflip": 1,
    "blade dance": 1,
    "blur": 1,
    "cloak and dagger": 1,
    "defend": 1,
    "dodge and roll": 1,
    "haze": 1,
    "leg sweep": 2,
    "survivor": 1,
    "well-laid plans": 1,
}


def native_card_cost(card: Json) -> int:
    cost = card_cost(card)
    if cost > 0:
        return cost
    name = card_name(card).replace("+", "").strip()
    return NATIVE_CARD_COSTS.get(name, cost)


def is_temporary_free_skill(card: Json) -> bool:
    ctype = str(card.get("type") or card.get("card_type") or "").strip().lower()
    return ctype == "skill" and card_cost(card) == 0 and native_card_cost(card) > 0


def current_card_cost(sim: TurnSim, card: Json) -> int:
    if is_x_cost(card):
        return sim.energy
    cost = card_cost(card)
    if is_temporary_free_skill(card) and sim.free_skill_charges <= 0:
        return native_card_cost(card)
    return cost


def is_x_cost(card: Json) -> bool:
    return str(card.get("cost") or "").strip().lower() == "x"


def replay_multiplier(card: Json) -> int:
    match = re.search(r"\breplay\s+(\d+)", card_text(card))
    return 1 + int(match.group(1)) if match else 1


def generated_shiv_damage(card: Json) -> int:
    match = re.search(r"add\s+(\d+)\s+shivs?", card_text(card))
    if not match:
        return 0
    return int(match.group(1)) * 4


def numbers(text: str) -> list[int]:
    return [int(match) for match in re.findall(r"-?\d+", text)]


def first_number(text: str, default: int = 0) -> int:
    nums = numbers(text)
    return nums[0] if nums else default


def energy_gain(card: Json) -> int:
    text = card_text(card)
    name = card_name(card).rstrip("+").strip()
    raw_name = card_name(card)
    icon_gain = len(re.findall(r"\[[^\]]*energy_icon[^\]]*\]", text))
    if icon_gain:
        return icon_gain
    if name == "tactician" and ("+" in raw_name or re.search(r"\b2\b", text)):
        return 2
    if name == "production":
        return 2
    if "energy" not in text:
        return 0
    if "gain" not in text and name not in {"adrenaline", "tactician", "concentrate", "outmaneuver"}:
        return 0
    match = re.search(r"gain\s+(\d+)\s+(?:\[[^\]]*energy_icon[^\]]*\]\s*)?energy", text)
    if match:
        return int(match.group(1))
    nums = numbers(text)
    if nums and "gain" in text:
        return max(1, nums[0])
    known = {
        "adrenaline": 1,
        "tactician": 2 if "+" in raw_name else 1,
        "concentrate": 2,
        "outmaneuver": 2,
    }
    return known.get(name, 1 if "gain" in text else 0)


def draw_card_count(card: Json) -> int:
    text = card_text(card)
    if "draw" not in text or "whenever you draw" in text:
        return 0
    match = re.search(r"\bdraw\s+(\d+)\s+cards?\b", text)
    if match:
        return int(match.group(1))
    if re.search(r"\bdraw\s+a\s+cards?\b", text) or "draw a card" in text:
        return 1
    return first_number(text, 1)


def poison_amount(card: Json) -> int:
    text = card_text(card)
    if "poison" not in text or "apply" not in text:
        return 0
    return max(1, first_number(text, 1))


def is_burst_card(card: Json) -> bool:
    name = card_name(card).rstrip("+").strip()
    text = card_text(card)
    return name == "burst" or ("next" in text and "skill" in text and ("twice" in text or "played 2 times" in text))


def is_unplayable_card(card: Json) -> bool:
    return "unplayable" in card_text(card)


def burst_skill_charge_count(card: Json) -> int:
    if not is_burst_card(card):
        return 0
    text = card_text(card)
    if "+" in card_name(card) or re.search(r"\bnext\s+(?:2|two)\s+skills?\b", text):
        return 2
    return 1


def is_immediate_discard_enabler(card: Json) -> bool:
    text = card_text(card)
    if "discard" not in text or "discarded" in text or "discard pile" in text:
        return False
    ctype = str(card.get("type") or card.get("card_type") or "").strip().lower()
    return ctype != "power"


def discard_payoff_from_hand(cards: list[Json]) -> tuple[int, float]:
    energy = 0
    utility = 0.0
    for card in cards:
        name = card_name(card).rstrip("+").strip()
        text = card_text(card)
        if name == "tactician" or ("if this card is discarded" in text and "energy" in text):
            energy = max(energy, energy_gain(card))
        if name == "reflex" or ("if this card is discarded" in text and "draw" in text):
            utility = max(utility, 34.0)
        hand_loss = end_turn_hand_hp_loss(card)
        if hand_loss:
            utility = max(utility, 18.0 + hand_loss * 4)
    return energy, utility


def requires_poisoned_enemy(card: Json) -> bool:
    text = card_text(card)
    return (
        "if the enemy has poison" in text
        or "if enemy has poison" in text
        or "if the target has poison" in text
        or "if target has poison" in text
    )


def enemy_status_amount(enemy: Json, status_name: str) -> int:
    wanted = status_name.lower()
    for status in enemy.get("status", []) or []:
        name = str(status.get("name") or status.get("id") or "").lower()
        if wanted in name:
            try:
                return int(status.get("amount") or 0)
            except (TypeError, ValueError):
                return 0
    return 0


def death_explosion_amount(enemy: Json) -> int:
    explicit = enemy.get("death_explosion") or enemy.get("deathblow") or enemy.get("death_blow")
    try:
        if explicit:
            return int(explicit)
    except (TypeError, ValueError):
        pass
    status_amount = max(
        enemy_status_amount(enemy, "steam eruption"),
        enemy_status_amount(enemy, "death blow"),
        enemy_status_amount(enemy, "deathblow"),
    )
    if status_amount > 0:
        return status_amount
    for intent in enemy.get("intents", []) or []:
        text = " ".join(str(intent.get(key) or "") for key in ("label", "title", "description", "type"))
        if "deathblow" in text.lower() or "death blow" in text.lower():
            return max(numbers(text) or [0])
    return 0


def intent_attack_damage(enemy: Json) -> int:
    total = 0
    for intent in enemy.get("intents", []) or []:
        text = " ".join(str(intent.get(key) or "") for key in ("label", "title", "description", "type"))
        lower = text.lower()
        if "attack" not in lower and not re.search(r"\b\d+\b", lower):
            continue
        multi = re.search(r"(\d+)\s*x\s*(\d+)", lower)
        if multi:
            total += int(multi.group(1)) * int(multi.group(2))
            continue
        nums = numbers(text)
        total += max(nums) if nums else 0
    return total


def intent_attack_hits(enemy: Json) -> int:
    hits = 0
    for intent in enemy.get("intents", []) or []:
        text = " ".join(str(intent.get(key) or "") for key in ("label", "title", "description", "type"))
        lower = text.lower()
        if "attack" not in lower and not re.search(r"\b\d+\b", lower):
            continue
        multi = re.search(r"(\d+)\s*x\s*(\d+)", lower)
        if multi:
            hits += int(multi.group(2))
            continue
        if numbers(text):
            hits += 1
    return max(1, hits) if intent_attack_damage(enemy) > 0 else 0


def damage(card: Json) -> int:
    text = card_text(card)
    name = card_name(card).rstrip("+").strip()
    if name in {"outbreak", "noxious fumes", "tools of the trade", "fan of knives", "footwork", "well-laid plans"}:
        return 0
    ctype = str(card.get("type") or card.get("card_type") or "").strip().lower()
    if ctype == "power" and not re.search(r"\bwhen played\b", text):
        return 0
    match = re.search(r"(?:deal|deals)\s+(-?\d+)\s+damage", text)
    if match:
        base = int(match.group(1))
    elif "deal" in text and "damage" in text:
        base = first_number(text)
    else:
        try:
            value = int(card.get("damage") or 0)
        except (TypeError, ValueError):
            value = 0
        base = value or KNOWN_CARD_DAMAGE.get(card_name(card).rstrip("+").strip(), 0)
    if "twice" in text:
        base *= 2
    if "3 times" in text:
        base *= 3
    if "4 times" in text:
        base *= 4
    base *= replay_multiplier(card)
    base += generated_shiv_damage(card)
    return base


def block(card: Json) -> int:
    text = card_text(card)
    match = re.search(r"(?:gain|gains)\s+(-?\d+)\s+block", text)
    if match:
        return int(match.group(1)) * replay_multiplier(card)
    match = re.search(r"(-?\d+)\s+block", text)
    if match:
        return int(match.group(1)) * replay_multiplier(card)
    try:
        value = int(card.get("block") or 0)
    except (TypeError, ValueError):
        value = 0
    return (value or KNOWN_CARD_BLOCK.get(card_name(card).rstrip("+").strip(), 0)) * replay_multiplier(card)


def end_turn_hand_hp_loss(card: Json) -> int:
    raw = card.get("end_turn_hp_loss")
    try:
        parsed = int(raw or 0)
    except (TypeError, ValueError):
        parsed = 0
    if parsed > 0:
        return parsed
    text = card_text(card)
    if "at the end of your turn" not in text:
        return 0
    if "in your hand" not in text:
        return 0
    hp_match = re.search(r"(?:lose|take)\s+(\d+)\s+(?:hp|damage)", text)
    if hp_match:
        return int(hp_match.group(1))
    if "lose" in text and "hp" in text:
        return first_number(text)
    return 0


def is_aoe(card: Json) -> bool:
    text = card_text(card)
    return "all enemies" in text or "all enemy" in text or "aoe" in text


def strength_loss_amount(card: Json, energy: int = 0) -> int:
    text = card_text(card)
    name = card_name(card)
    if "lose" not in text or "strength" not in text or "this turn" not in text:
        return 0
    if is_x_cost(card):
        amount = max(0, energy)
        if "+" in name or "x+1" in text.replace(" ", ""):
            amount += 1
        return amount
    return max(1, first_number(text, 1))


def initial_sim(summary: Json) -> TurnSim:
    enemies = [
        EnemySim(
            id=str(enemy.get("id") or enemy.get("entity_id") or enemy.get("name") or idx),
            name=str(enemy.get("name") or "?"),
            hp=int(enemy.get("hp") or 0),
            block=int(enemy.get("block") or 0),
            incoming=int(enemy.get("incoming") or intent_attack_damage(enemy)),
            attack_hits=int(enemy.get("attack_hits") or intent_attack_hits(enemy)),
            poison=enemy_status_amount(enemy, "poison"),
            vulnerable=enemy_status_amount(enemy, "vulnerable") > 0,
            weak=enemy_status_amount(enemy, "weak") > 0,
            death_explosion=death_explosion_amount(enemy),
        )
        for idx, enemy in enumerate(summary.get("enemies", []))
    ]
    incoming = int(summary.get("incoming") or 0)
    if incoming <= 0:
        incoming = sum(enemy.incoming for enemy in enemies if enemy.alive)
    status_text = str(summary.get("player_status") or "").lower()
    skill_limit = 1 if summary.get("skill_limited") or "smoggy" in status_text or "can only play 1 skill" in status_text else 0
    free_skill_charges = 0
    if "bullet time" in status_text or "no draw" in status_text or "cannot draw" in status_text:
        free_skill_charges = 99
    elif "next skill" in status_text and ("free" in status_text or "0" in status_text):
        free_skill_charges = 1
    elif int(summary.get("energy") or 0) == 0:
        free_skill_cards = [
            card
            for card in summary.get("hand", [])
            if card.get("can_play") and is_temporary_free_skill(card)
        ]
        if free_skill_cards:
            free_skill_charges = 1
    discard_energy, discard_utility = discard_payoff_from_hand(summary.get("hand", []) or [])
    return TurnSim(
        hp=int(summary.get("hp") or 0),
        max_hp=max(1, int(summary.get("max_hp") or 1)),
        block=int(summary.get("block") or 0),
        energy=int(summary.get("energy") or 0),
        incoming=incoming,
        room_type=str(summary.get("room_type") or "").lower(),
        enemies=enemies,
        end_turn_hp_loss=sum(end_turn_hand_hp_loss(card) for card in summary.get("hand", [])),
        free_skill_charges=free_skill_charges,
        discard_payoff_energy=discard_energy,
        discard_payoff_utility=discard_utility,
        skill_limit=skill_limit,
        future_block_ceiling=int(summary.get("future_block_ceiling") or 0),
    )


def target_enemy(sim: TurnSim) -> EnemySim | None:
    if not sim.live_enemies:
        return None
    def priority(enemy: EnemySim) -> float:
        name = enemy.name.lower()
        if "parafright" in name:
            return 105
        if "tough egg" in name:
            return 95
        if "hatchling" in name:
            return 85
        return 0

    urgent = [enemy for enemy in sim.live_enemies if priority(enemy) > 0]
    if urgent:
        return max(urgent, key=lambda enemy: priority(enemy) * 10 + enemy.incoming * 3 - (enemy.hp + enemy.block) * 0.8)
    return min(sim.live_enemies, key=lambda enemy: enemy.hp + enemy.block)


def target_enemy_for_card(sim: TurnSim, card: Json) -> EnemySim | None:
    if requires_poisoned_enemy(card):
        poisoned = [enemy for enemy in sim.live_enemies if enemy.poison > 0]
        if poisoned:
            return min(poisoned, key=lambda enemy: enemy.hp + enemy.block)
    return target_enemy(sim)


def apply_damage(sim: TurnSim, enemy: EnemySim, raw_damage: int) -> int:
    was_alive = enemy.alive
    effective = max(0, raw_damage)
    blocked = min(enemy.block, effective)
    enemy.block -= blocked
    effective -= blocked
    enemy.hp = max(0, enemy.hp - effective)
    if was_alive and not enemy.alive and enemy.death_explosion:
        sim.death_explosion_pending = max(sim.death_explosion_pending, enemy.death_explosion)
    if was_alive and not enemy.alive and enemy.incoming:
        sim.incoming = max(0, sim.incoming - enemy.incoming)
    return effective


def apply_hp_loss(sim: TurnSim, enemy: EnemySim, amount: int) -> int:
    was_alive = enemy.alive
    effective = max(0, amount)
    enemy.hp = max(0, enemy.hp - effective)
    if was_alive and not enemy.alive and enemy.death_explosion:
        sim.death_explosion_pending = max(sim.death_explosion_pending, enemy.death_explosion)
    if was_alive and not enemy.alive and enemy.incoming:
        sim.incoming = max(0, sim.incoming - enemy.incoming)
    return effective


def apply_card(sim: TurnSim, card: Json) -> TurnSim | None:
    if is_x_cost(card):
        if sim.energy <= 0:
            return None
        cost = sim.energy
    else:
        cost = current_card_cost(sim, card)
    if cost > sim.energy:
        return None
    nxt = sim.clone()
    text = card_text(card)
    name = card_name(card)
    ctype = str(card.get("type") or card.get("card_type") or "").strip().lower()
    if ctype == "skill" and sim.skill_limit and sim.skills_played >= sim.skill_limit:
        return None
    nxt.energy -= cost
    duplicate_skill = ctype == "skill" and not is_burst_card(card) and sim.duplicate_skill_charges > 0
    skill_multiplier = 2 if duplicate_skill else 1
    if duplicate_skill:
        nxt.duplicate_skill_charges = max(0, nxt.duplicate_skill_charges - 1)
    if ctype == "skill":
        nxt.skills_played += 1
    if is_temporary_free_skill(card) and card_cost(card) == 0 and sim.free_skill_charges > 0:
        nxt.free_skill_charges = max(0, nxt.free_skill_charges - 1)
    nxt.cards_played.append(str(card.get("name") or "?"))
    nxt.card_indexes.append(card.get("index"))
    removed_hand_loss = end_turn_hand_hp_loss(card)
    if removed_hand_loss:
        nxt.end_turn_hp_loss = max(0, nxt.end_turn_hp_loss - removed_hand_loss)
        nxt.utility += 12 + removed_hand_loss * 6

    gained_block = block(card) * skill_multiplier
    if gained_block:
        nxt.block += gained_block
        nxt.block_gained += gained_block

    base_damage = damage(card) * skill_multiplier
    if base_damage > 0:
        targets = nxt.live_enemies if is_aoe(card) else [target_enemy(nxt)]
        for enemy in targets:
            if enemy is None:
                continue
            dmg = base_damage + nxt.strength
            if enemy.vulnerable:
                dmg = int(dmg * 1.5)
            nxt.damage_done += apply_damage(nxt, enemy, dmg)

    status_targets = nxt.live_enemies if is_aoe(card) else [target_enemy_for_card(nxt, card)]
    if "vulnerable" in text:
        for enemy in status_targets:
            if enemy is not None:
                enemy.vulnerable = True
    if "weak" in text:
        for enemy in status_targets:
            if enemy is not None:
                if not enemy.weak and enemy.incoming:
                    reduced = int(enemy.incoming * 0.75)
                    nxt.incoming = max(0, nxt.incoming - (enemy.incoming - reduced))
                    enemy.incoming = reduced
                enemy.weak = True
    poison = poison_amount(card) * skill_multiplier
    if poison:
        if requires_poisoned_enemy(card):
            status_targets = [enemy for enemy in status_targets if enemy is not None and enemy.poison > 0]
        if "whenever you draw" in text:
            nxt.draw_poison += poison
            nxt.utility += poison * max(1, len(nxt.live_enemies)) * 2
        else:
            for enemy in status_targets:
                if enemy is not None:
                    enemy.poison += poison
                    nxt.damage_done += apply_hp_loss(nxt, enemy, poison)
                    nxt.utility += poison * 2
    strength_loss = strength_loss_amount(card, sim.energy if is_x_cost(card) else cost) * skill_multiplier
    if strength_loss:
        prevented = 0
        for enemy in status_targets:
            if enemy is None or enemy.incoming <= 0:
                continue
            saved = min(enemy.incoming, strength_loss * max(1, enemy.attack_hits))
            enemy.incoming -= saved
            prevented += saved
        if prevented:
            nxt.incoming = max(0, nxt.incoming - prevented)
            nxt.utility += prevented * 4
    if "strength" in text and ("gain" in text or name in {"inflame", "demon form"}):
        nxt.strength += max(numbers(text) or [0])

    draws = draw_card_count(card) * skill_multiplier
    if draws:
        nxt.utility += 8 + min(10, draws * 3)
        if nxt.draw_poison:
            for enemy in list(nxt.live_enemies):
                applied = nxt.draw_poison * draws
                nxt.damage_done += apply_hp_loss(nxt, enemy, applied)
                nxt.utility += applied * 2
    gained_energy = energy_gain(card) * skill_multiplier
    if gained_energy:
        nxt.energy += gained_energy
        nxt.utility += 8 + gained_energy * 6
    if is_immediate_discard_enabler(card) and sim.discard_payoff_energy + sim.discard_payoff_utility > 0:
        nxt.energy += sim.discard_payoff_energy
        nxt.utility += sim.discard_payoff_energy * 16 + sim.discard_payoff_utility
        nxt.discard_payoff_energy = 0
        nxt.discard_payoff_utility = 0.0
    if "next skill" in text and ("costs 0" in text or "free" in text):
        nxt.free_skill_charges += 1
        nxt.utility += 7
    if is_burst_card(card):
        nxt.duplicate_skill_charges += burst_skill_charge_count(card)
        nxt.utility += 6
    if ctype == "power":
        nxt.utility += 48
        if name.rstrip("+").strip() == "noxious fumes":
            nxt.utility += 18 * max(1, len(nxt.live_enemies))
        if name.rstrip("+").strip() in {"footwork", "well-laid plans", "after image", "tools of the trade"}:
            nxt.utility += 30
    if "exhaust" in text and "random" not in text:
        nxt.utility += 5
    if "retain" in text:
        nxt.utility += 3
    return nxt


def pending_explosion_leak(sim: TurnSim) -> int:
    if sim.death_explosion_pending <= 0:
        return 0
    return max(0, sim.death_explosion_pending - sim.future_block_ceiling)


def terminal_success(sim: TurnSim) -> bool:
    if sim.live_enemies:
        return False
    return pending_explosion_leak(sim) < sim.hp


def score_state(sim: TurnSim) -> float:
    live_hp = sum(enemy.hp + enemy.block for enemy in sim.live_enemies)
    lethal = terminal_success(sim)
    pending_leak = pending_explosion_leak(sim)
    incoming_leak = 0 if not sim.live_enemies else max(0, sim.incoming - sim.block)
    hand_hp_loss = 0 if not sim.live_enemies else sim.end_turn_hp_loss
    leak = incoming_leak + hand_hp_loss + pending_leak
    hp_ratio = sim.hp / max(1, sim.max_hp)
    serious = sim.room_type in {"boss", "elite"}
    leak_penalty = 48.0 if hp_ratio < 0.35 else 34.0 if hp_ratio < 0.55 else 22.0 if serious else 13.0
    hand_loss_penalty = 82.0 if hp_ratio < 0.35 else 58.0 if hp_ratio < 0.55 else 38.0 if serious else 24.0
    damage_weight = 2.7 if serious and leak > 0 and not lethal else 3.2 if leak > 0 and not lethal else 4.0
    overblock = max(0, sim.block - sim.incoming - 8)
    death_penalty = 10000.0 if leak >= sim.hp and not lethal else 0.0
    return (
        (1000 if lethal else 0)
        + sim.damage_done * damage_weight
        - live_hp * 1.6
        + min(sim.block, sim.incoming) * 5.0
        + sim.block_gained * 1.2
        + sim.utility
        - incoming_leak * leak_penalty
        - hand_hp_loss * hand_loss_penalty
        - pending_leak * (60.0 if serious else 42.0)
        - (max(0, leak - sim.hp * 0.35) * 28.0 if serious and not lethal else 0)
        - overblock * 0.8
        - death_penalty
        - (0 if lethal else sim.duplicate_skill_charges * 55.0)
        + sim.energy * 1.0
    )


def default_card_score(card: Json) -> float:
    return damage(card) * 4 + block(card) * 2 + energy_gain(card) * 14 - card_cost(card)


def simulate_best_sequence(
    summary: Json,
    *,
    card_score: CardScore | None = None,
    card_filter: CardFilter | None = None,
    max_cards: int = 5,
    candidate_limit: int = 8,
) -> Json:
    base = initial_sim(summary)
    hand = summary.get("hand", []) or []
    max_energy_gain = max((energy_gain(card) for card in hand if card.get("can_play", True)), default=0)

    def can_be_sequence_candidate(card: Json) -> bool:
        if is_unplayable_card(card):
            return False
        if card_filter and not card_filter(card):
            return False
        if card.get("can_play", True):
            return True
        cost = base.energy if is_x_cost(card) else current_card_cost(base, card)
        return max_energy_gain > 0 and cost <= base.energy + max_energy_gain

    playable = [
        card
        for card in hand
        if can_be_sequence_candidate(card)
    ]
    if summary.get("ringing") or (playable and all("ringing" in card_text(card) for card in playable)):
        max_cards = min(max_cards, 1)
    if not playable:
        sim = initial_sim(summary)
        incoming_leak = max(0, sim.incoming - sim.block)
        explosion_leak = pending_explosion_leak(sim)
        return {
            "sequence": [],
            "card_indexes": [],
            "score": round(score_state(sim), 2),
            "leak": incoming_leak + sim.end_turn_hp_loss + explosion_leak,
            "incoming_leak": incoming_leak,
            "end_turn_hp_loss": sim.end_turn_hp_loss,
            "death_explosion_pending": sim.death_explosion_pending,
            "death_explosion_leak": explosion_leak,
            "future_block_ceiling": sim.future_block_ceiling,
            "lethal": terminal_success(sim),
        }

    scorer = card_score or default_card_score
    candidates = sorted(playable, key=scorer, reverse=True)[:candidate_limit]
    best: tuple[float, TurnSim] | None = (score_state(base), base)
    for length in range(1, min(max_cards, len(candidates)) + 1):
        for sequence in itertools.permutations(candidates, length):
            sim = initial_sim(summary)
            valid = True
            for card in sequence:
                sim_next = apply_card(sim, card)
                if sim_next is None:
                    valid = False
                    break
                sim = sim_next
                if not sim.live_enemies:
                    break
            if not valid:
                continue
            scored = score_state(sim)
            if best is None or scored > best[0]:
                best = (scored, sim)

    if best is None:
        sim = initial_sim(summary)
        incoming_leak = max(0, sim.incoming - sim.block)
        explosion_leak = pending_explosion_leak(sim)
        return {
            "sequence": [],
            "card_indexes": [],
            "score": round(score_state(sim), 2),
            "leak": incoming_leak + sim.end_turn_hp_loss + explosion_leak,
            "incoming_leak": incoming_leak,
            "end_turn_hp_loss": sim.end_turn_hp_loss,
            "death_explosion_pending": sim.death_explosion_pending,
            "death_explosion_leak": explosion_leak,
            "future_block_ceiling": sim.future_block_ceiling,
            "lethal": terminal_success(sim),
        }

    score, sim = best
    incoming_leak = 0 if not sim.live_enemies else max(0, sim.incoming - sim.block)
    hand_hp_loss = 0 if not sim.live_enemies else sim.end_turn_hp_loss
    explosion_leak = pending_explosion_leak(sim)
    return {
        "sequence": sim.cards_played,
        "card_indexes": sim.card_indexes,
        "score": round(score, 2),
        "damage_done": sim.damage_done,
        "block": sim.block,
        "leak": incoming_leak + hand_hp_loss + explosion_leak,
        "incoming_leak": incoming_leak,
        "end_turn_hp_loss": hand_hp_loss,
        "death_explosion_pending": sim.death_explosion_pending,
        "death_explosion_leak": explosion_leak,
        "future_block_ceiling": sim.future_block_ceiling,
        "lethal": terminal_success(sim),
        "remaining_energy": sim.energy,
    }
