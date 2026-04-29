from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import combat_simulator


def card(index: int, name: str, text: str, cost: str = "1", card_type: str = "attack") -> dict:
    return {
        "index": index,
        "name": name,
        "text": text,
        "cost": cost,
        "type": card_type,
        "can_play": True,
    }


def base_summary(*, hand: list[dict], enemies: list[dict], energy: int = 3, hp: int = 40, block: int = 0) -> dict:
    return {
        "hp": hp,
        "max_hp": 40,
        "block": block,
        "energy": energy,
        "incoming": sum(int(enemy.get("incoming") or 0) for enemy in enemies),
        "room_type": "monster",
        "hand": hand,
        "enemies": enemies,
    }


def test_simulator_uses_energy_gain_to_extend_sequence() -> None:
    summary = base_summary(
        hand=[
            card(0, "Tactician", "Gain 2 Energy.", cost="0", card_type="skill"),
            card(1, "Strike", "Deal 6 damage."),
            card(2, "Heavy Strike", "Deal 14 damage.", cost="2"),
        ],
        enemies=[{"id": "enemy", "name": "Enemy", "hp": 30, "block": 0, "incoming": 0}],
        energy=1,
    )

    plan = combat_simulator.simulate_best_sequence(summary, candidate_limit=3)

    assert plan["card_indexes"] == [0, 2, 1]
    assert plan["remaining_energy"] == 0
    assert plan["damage_done"] == 20


def test_simulator_accounts_for_death_explosion_leak() -> None:
    summary = base_summary(
        hand=[card(0, "Strike", "Deal 6 damage.")],
        enemies=[
            {
                "id": "giant",
                "name": "Waterfall Giant",
                "hp": 6,
                "block": 0,
                "incoming": 0,
                "death_explosion": 45,
            }
        ],
        energy=1,
        hp=20,
    )

    plan = combat_simulator.simulate_best_sequence(summary)

    assert plan["sequence"] == []
    assert plan["death_explosion_leak"] == 0
    assert plan["lethal"] is False


def test_simulator_prefers_safe_lethal_when_future_block_covers_explosion() -> None:
    summary = base_summary(
        hand=[card(0, "Strike", "Deal 6 damage.")],
        enemies=[
            {
                "id": "giant",
                "name": "Waterfall Giant",
                "hp": 6,
                "block": 0,
                "incoming": 0,
                "death_explosion": 45,
            }
        ],
        energy=1,
        hp=20,
    )
    summary["future_block_ceiling"] = 45

    plan = combat_simulator.simulate_best_sequence(summary)

    assert plan["card_indexes"] == [0]
    assert plan["death_explosion_leak"] == 0
    assert plan["lethal"] is True


def test_skill_limit_allows_only_one_skill() -> None:
    summary = base_summary(
        hand=[
            card(0, "Defend", "Gain 5 Block.", card_type="skill"),
            card(1, "Backflip", "Gain 5 Block. Draw 2 cards.", card_type="skill"),
            card(2, "Strike", "Deal 6 damage.", card_type="attack"),
        ],
        enemies=[{"id": "enemy", "name": "Enemy", "hp": 30, "block": 0, "incoming": 12}],
        energy=3,
        hp=30,
    )
    summary["skill_limited"] = True

    plan = combat_simulator.simulate_best_sequence(summary, candidate_limit=3)

    assert len([name for name in plan["sequence"] if name in {"Defend", "Backflip"}]) == 1
