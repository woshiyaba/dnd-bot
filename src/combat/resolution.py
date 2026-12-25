"""按受信武器和技能定义生成掷骰请求。收齐骰子前不改写人物。"""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass

from src.combat.dice import RollResult, parse_dice
from src.combat.rules import check_success, resolve_attack, saving_throw_bonus
from src.model.attack import Attack
from src.model.combatant import Character
from src.model.enums import Ability
from src.model.rule_action import ActionDefinition

# 掷骰者、用途和公式全部来自引擎。客户端只需回送这次检定的请求编号。
type Roll = tuple[str, str, str]


@dataclass(frozen=True, slots=True)
class Effect:
    target_id: str
    kind: str
    amount: int


def _formula(dice: str, *, bonus: int = 0, critical: bool = False) -> str:
    count, sides, modifier = parse_dice(dice)
    if critical:
        count *= 2
    total = modifier + bonus
    if count == 0:
        return str(total)
    return f"{count}d{sides}" + (f"{total:+d}" if total else "")


def _spell_bonus(actor: Character) -> int:
    ability = {
        "cleric": Ability.WISDOM,
        "bard": Ability.CHARISMA,
        "paladin": Ability.CHARISMA,
    }[actor.class_id]
    return actor.modifier(ability)


def _hit(
    actor: Character, target: Character, bonus: int, name: str
) -> Generator[Roll, RollResult, str]:
    rolled = yield actor.id, f"{name}命中", _formula("1d20", bonus=bonus)
    result = resolve_attack(rolled.rolls[0], bonus, target.ac)
    if result.crit:
        return "critical"
    return "hit" if result.hit else "miss"


def weapon_effects(
    actor: Character, target: Character, weapon: Attack
) -> Generator[Roll, RollResult, tuple[str, list[Effect]]]:
    """命中和伤害分别掷骰，重击不翻倍固定加值。"""
    outcome = yield from _hit(actor, target, weapon.attack_bonus, weapon.name)
    if outcome == "miss":
        return outcome, []
    formula = _formula(weapon.damage_dice, critical=outcome == "critical")
    if "d" in formula:
        damage = yield actor.id, f"{weapon.name}伤害", formula
        amount = damage.total
    else:
        amount = int(formula)
    return outcome, [Effect(target.id, "damage", amount)]


def skill_effects(
    actor: Character, targets: list[Character], definition: ActionDefinition
) -> Generator[Roll, RollResult, tuple[str, list[Effect]]]:
    """只执行定义中的命中、豁免、伤害和治疗分支。多目标共用一次释放。"""
    # 已建模的攻击和豁免都只选一人，群体治疗无前置检定。
    outcome = "always"
    for check in definition.contract["check_templates"]:
        target = targets[0]
        if check["kind"] == "attack_roll":
            if check["bonus_source"] == "weapon_attack":
                weapon = next(w for w in actor.attacks if not w.is_ranged)
                bonus = weapon.attack_bonus
            else:
                bonus = actor.proficiency_bonus + _spell_bonus(actor)
            outcome = yield from _hit(actor, target, bonus, definition.name)
        else:
            bonus = saving_throw_bonus(target, Ability(check["ability"]))
            dc = 8 + actor.proficiency_bonus + _spell_bonus(actor)
            rolled = (
                yield target.id,
                f"{definition.name}豁免",
                _formula("1d20", bonus=bonus),
            )
            outcome = (
                "success" if check_success(rolled.rolls[0], bonus, dc) else "failure"
            )

    effects = []
    for template in definition.contract["effect_templates"]:
        if outcome not in template["when"]["outcomes"]:
            continue
        kind = template["kind"]
        for target in targets:
            if "amount" in template:
                amount = template["amount"]
            else:
                bonus = (
                    _spell_bonus(actor)
                    if template.get("amount_bonus_source") == "spellcasting_modifier"
                    else 0
                )
                formula = _formula(
                    template["dice"], bonus=bonus, critical=outcome == "critical"
                )
                purpose = "伤害" if kind == "damage" else "治疗"
                rolled = yield actor.id, f"{definition.name}{purpose}", formula
                amount = int(rolled.total * template.get("multiplier", 1))
            effects.append(Effect(target.id, kind, amount))
    return outcome, effects
