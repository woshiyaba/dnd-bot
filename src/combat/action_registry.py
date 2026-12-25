"""职业技能与规则模板。模板只能由角色已学技能生成。"""

from __future__ import annotations

from typing import Any

from src.character.skills import skill_definition
from src.model.combatant import Character
from src.model.rule_action import ActionDefinition

_SUPPORTED_SKILL_IDS = frozenset(
    {
        "feature_divine_smite",
        "sacred_flame",
        "cure_wounds",
        "revivify",
        "healing_word",
        "inflict_wounds",
        "mass_cure_wounds",
        "mass_healing_word",
        "harm",
        "heal",
    }
)


def skill_action_definition(
    actor: Character, skill_id: str
) -> tuple[ActionDefinition | None, str | None]:
    """把规则已完整建模的技能转换成行动定义。

    白名单外的技能仍保留在角色卡中，无法生成行动。
    """
    raw = skill_definition(skill_id)
    if raw is None:
        return None, "技能目录不存在"
    learned = next((item for item in actor.skills if item.skill_id == skill_id), None)
    if learned is None:
        return None, "角色未掌握该技能"
    if skill_id not in _SUPPORTED_SKILL_IDS:
        return None, "该技能尚未完成规则建模"

    targeting, checks, effects = _skill_action_contract(actor, skill_id)
    return (
        ActionDefinition.from_dict(
            {
                "id": f"skill.{skill_id}",
                "name": learned.name or raw["name_zh"],
                "source_kind": "skill",
                "source_ref": skill_id,
                "scopes": ["combat"],
                "description": raw["rules_text"],
                "targeting": targeting,
                "usage": {"kind": "skill_resource"},
                "contract": {
                    "check_templates": checks,
                    "effect_templates": effects,
                    "concentration": raw["concentration"],
                },
            }
        ),
        None,
    )


def _skill_action_contract(
    actor: Character, skill_id: str
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """给出已建模技能的目标、检定和效果。"""
    ally_one = {
        "faction": "ally",
        "life_state": "any",
        "range": "any",
        "min_targets": 1,
        "max_targets": 1,
    }
    ally_six = {**ally_one, "max_targets": 6}
    enemy_one = {
        "faction": "enemy",
        "life_state": "alive",
        "range": "any",
        "min_targets": 1,
        "max_targets": 1,
    }
    always = {"outcomes": ["always"]}

    if skill_id == "feature_divine_smite":
        checks = [
            {
                "id": "weapon_hit",
                "kind": "attack_roll",
                "roller": "actor",
                "target_mode": "selected_one",
                "bonus_source": "weapon_attack",
            }
        ]
        effects = [
            {
                "id": "radiant_damage",
                "kind": "damage",
                "target_mode": "selected_one",
                "dice": "2d8",
                "damage_type": "radiant",
                "when": {
                    "check_template_id": "weapon_hit",
                    "outcomes": ["hit", "critical"],
                },
            }
        ]
        if actor.level > 1:
            effects.append(
                {
                    **effects[0],
                    "id": "level_damage",
                    "dice": f"{actor.level - 1}d4",
                }
            )
        return {**enemy_one, "range": "melee"}, checks, effects

    if skill_id == "revivify":
        return (
            {**ally_one, "life_state": "down", "range": "melee"},
            [],
            [
                {
                    "id": "revive",
                    "kind": "revive",
                    "target_mode": "selected_one",
                    "amount": 1,
                    "when": always,
                }
            ],
        )

    healing = {
        "cure_wounds": ("1d8", "melee", 1),
        "healing_word": ("1d4", "any", 1),
        "mass_cure_wounds": ("3d8", "any", 6),
        "mass_healing_word": ("1d4", "any", 6),
    }
    if skill_id in healing:
        dice, range_kind, maximum = healing[skill_id]
        return (
            {**(ally_six if maximum == 6 else ally_one), "range": range_kind},
            [],
            [
                {
                    "id": "healing",
                    "kind": "healing",
                    "target_mode": "selected_each",
                    "dice": dice,
                    "amount_bonus_source": "spellcasting_modifier",
                    "when": always,
                }
            ],
        )

    if skill_id == "heal":
        return (
            ally_one,
            [],
            [
                {
                    "id": "healing",
                    "kind": "healing",
                    "target_mode": "selected_one",
                    "amount": 70,
                    "when": always,
                }
            ],
        )

    if skill_id == "inflict_wounds":
        return (
            {**enemy_one, "range": "melee"},
            [
                {
                    "id": "spell_hit",
                    "kind": "attack_roll",
                    "roller": "actor",
                    "target_mode": "selected_one",
                    "bonus_source": "spell_attack",
                }
            ],
            [
                {
                    "id": "damage",
                    "kind": "damage",
                    "target_mode": "selected_one",
                    "dice": "3d10",
                    "damage_type": "necrotic",
                    "when": {
                        "check_template_id": "spell_hit",
                        "outcomes": ["hit", "critical"],
                    },
                }
            ],
        )

    assert skill_id in {"sacred_flame", "harm"}
    save_ability = "dexterity" if skill_id == "sacred_flame" else "constitution"
    dice = (
        f"{1 + (actor.level >= 5) + (actor.level >= 11) + (actor.level >= 17)}d8"
        if skill_id == "sacred_flame"
        else "14d6"
    )
    damage_type = "radiant" if skill_id == "sacred_flame" else "necrotic"
    checks = [
        {
            "id": "saving_throw",
            "kind": "saving_throw",
            "roller": "target",
            "target_mode": "selected_one",
            "ability": save_ability,
            "dc_source": "spell_save",
        }
    ]
    effects = [
        {
            "id": "damage",
            "kind": "damage",
            "target_mode": "selected_one",
            "dice": dice,
            "damage_type": damage_type,
            "when": {
                "check_template_id": "saving_throw",
                "outcomes": ["failure"],
            },
        }
    ]
    if skill_id == "harm":
        effects.append(
            {
                **effects[0],
                "id": "damage_on_save",
                "multiplier": 0.5,
                "when": {
                    "check_template_id": "saving_throw",
                    "outcomes": ["success"],
                },
            }
        )
    return enemy_one, checks, effects
