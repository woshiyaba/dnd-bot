"""原地战斗。遭遇仅持有先攻、敌对关系和本回合预算。"""

from __future__ import annotations

from collections import Counter
from collections.abc import Generator, Iterator
from dataclasses import dataclass, field
from itertools import combinations
from typing import TYPE_CHECKING
from uuid import uuid4

from src.character.features import extra_attack_budget_for, general_action_budget_for
from src.combat.action_registry import skill_action_definition
from src.combat.dice import RollResult
from src.combat.resolution import Roll, skill_effects, weapon_effects
from src.combat.rules import check_success, saving_throw_bonus
from src.model.attack import Attack
from src.model.enums import Ability, ConditionType
from src.model.rule_action import ActionDefinition
from src.world.spatial import can_heal, distance, visible

if TYPE_CHECKING:
    from src.world.state import World


@dataclass(slots=True)
class Encounter:
    order: list[str]
    initiative: dict[str, int]
    hostilities: set[frozenset[str]]
    current: str
    round: int = 1
    turn_id: str = field(init=False)
    moves: int = 0
    actions: int = 0
    extra_attacks: int = 0
    attack_started: bool = False


def _damage(w: World, aid: str, amount: int) -> int:
    """专注只对施法者自己的效果生效。倒下直接失去专注。"""
    target = w.actors[aid].card
    dealt = target.take_damage(amount)
    skill = target.concentration_skill_id
    if not skill or not dealt:
        return dealt
    bonus = saving_throw_bonus(target, Ability.CONSTITUTION)
    if target.is_alive and check_success(w.dice.d20(), bonus, max(10, dealt // 2)):
        return dealt
    target.concentration_skill_id = None
    for actor in w.actors.values():
        card = actor.card
        for condition in card.conditions.copy():
            if condition.source_skill_id != skill or condition.source_actor_id != aid:
                continue
            if condition.stat == "ac":
                card.ac -= condition.amount
            if condition.stat == "attack_bonus":
                for weapon in card.attacks:
                    weapon.attack_bonus -= condition.amount
            card.conditions.remove(condition)
    w.emit(aid, f"{target.name}失去专注。")
    return dealt


def _ongoing(w: World) -> bool:
    """只有能继续交战的对手仍在场，才保留遭遇。"""
    battle = w.encounter
    battle.hostilities = {
        pair
        for pair in battle.hostilities
        if all(w.actors[i].pos is not None and not w.actors[i].restrained for i in pair)
    }
    if any(all(w.actors[i].card.is_alive for i in pair) for pair in battle.hostilities):
        return True
    w.encounter = None
    return False


def _enter_turn(w: World, index: int) -> int:
    """跳过倒下、被突袭或眩晕者。每次跳过都会推进队列并消耗状态期限。"""
    battle = w.encounter
    previous_round = battle.round
    while _ongoing(w):
        if index == len(battle.order):
            index = 0
            battle.round += 1
        aid = battle.order[index]
        index += 1
        card = w.actors[aid].card
        if not card.is_alive:
            continue
        for skill in card.skills:
            skill.tick_cooldown()
        stunned = card.has_condition(ConditionType.STUNNED)
        surprised = battle.round == 1 and card.is_surprised
        card.is_surprised = False
        for condition in tuple(card.conditions):
            if (
                condition.kind == ConditionType.DAMAGE_OVER_TIME
                and not condition.is_expired
            ):
                damage = _damage(w, aid, condition.amount)
                w.emit(aid, f"{card.name}受到 {damage} 点持续伤害。")
                if not card.is_alive:
                    break
        card.tick_conditions()
        if not card.is_alive:
            continue
        if stunned or surprised:
            reason = "眩晕" if stunned else "被突袭"
            w.emit(aid, f"{card.name}{reason}，本回合无法行动。")
            continue
        battle.current = aid
        battle.turn_id = uuid4().hex
        battle.moves = int(card.speed.removesuffix("ft")) // 5
        battle.actions = general_action_budget_for(
            card.class_id, card.level, card.features
        )
        battle.extra_attacks = 0
        battle.attack_started = False
        break
    return battle.round - previous_round


def _start(w: World, aid: str, tid: str) -> int:
    """全图同时进入先攻，声明攻击者也必须等自己的回合。"""
    order = [i for i, actor in w.actors.items() if actor.pos is not None]
    initiative = {
        i: w.dice.d20() + w.actors[i].card.effective_initiative_bonus for i in order
    }
    rank = {
        i: (initiative[i], w.actors[i].card.modifier(Ability.DEXTERITY)) for i in order
    }
    ties = Counter(rank.values())
    order.sort(
        key=lambda i: (rank[i], w.dice.d20() if ties[rank[i]] > 1 else 0),
        reverse=True,
    )
    w.encounter = Encounter(order, initiative, {frozenset((aid, tid))}, order[0])
    w.emit(
        aid,
        f"{w.actors[aid].card.name}向{w.actors[tid].card.name}发起挑战，按先攻顺序行动。",
        target_id=tid,
        sound="争斗声",
        radius=8,
    )
    return _enter_turn(w, 0)


def end_turn(w: World) -> int:
    """轮换并返回已经完成的整轮数，游戏时钟由世界统一推进。"""
    battle = w.encounter
    return _enter_turn(w, battle.order.index(battle.current) + 1)


def reconcile(w: World) -> int:
    """行动与时钟结算后重查敌对关系、离场、倒下或投降。"""
    if w.encounter is None or not _ongoing(w):
        return 0
    battle = w.encounter
    current = w.actors[battle.current]
    old_index = battle.order.index(current.id)
    active = [i for i in battle.order if w.actors[i].pos is not None]
    if len(active) != len(battle.order):
        old_index = sum(i in active for i in battle.order[:old_index])
        battle.initiative = {i: battle.initiative[i] for i in active}
        battle.order = active
    if current.pos is None:
        return _enter_turn(w, old_index)
    if not current.card.is_alive:
        return end_turn(w)
    return 0


def _options(
    w: World, aid: str
) -> Iterator[tuple[dict, Attack | ActionDefinition, tuple[str, ...]]]:
    """枚举使用本人的视野、位置、武器、技能、资源和回合可提出的全部选择。"""
    battle = w.encounter
    caster = w.actors[aid]
    actor = caster.card
    if caster.pos is None or not actor.is_alive or caster.restrained:
        return
    if battle and battle.current != aid:
        return
    ranges = {
        other.id: distance(caster.pos, other.pos)
        for other in w.actors.values()
        if other.pos is not None and (other.id == aid or visible(w, aid, other.id))
    }
    opponents = {
        i
        for i in ranges
        if i != aid and w.actors[i].card.is_alive and not w.actors[i].restrained
    }
    if not battle or battle.actions or battle.extra_attacks:
        for index, weapon in enumerate(actor.attacks):
            for tid, steps in ranges.items():
                if tid not in opponents or steps > (6 if weapon.is_ranged else 1):
                    continue
                yield {
                    "kind": "attack",
                    "label": f"{weapon.name}攻击{w.actors[tid].card.name}",
                    "target_id": tid,
                    "action_id": f"weapon.{index}",
                }, weapon, (tid,)

    if battle and not battle.actions:
        return
    for learned in actor.skills:
        if not learned.is_available or actor.level < learned.unlock_level:
            continue
        skill, _ = skill_action_definition(actor, learned.skill_id)
        if skill is None:
            continue
        if learned.skill_id == "feature_divine_smite" and not any(
            not weapon.is_ranged for weapon in actor.attacks
        ):
            continue
        rule = skill.targeting
        hostile = rule["faction"] == "enemy"
        if not battle and not hostile:
            continue
        valid = []
        for tid, steps in ranges.items():
            if rule["range"] == "melee" and steps > 1:
                continue
            if rule["life_state"] == "down" and w.actors[tid].card.is_alive:
                continue
            if hostile:
                if tid not in opponents:
                    continue
            elif not can_heal(w, tid) or frozenset((aid, tid)) in battle.hostilities:
                continue
            valid.append(tid)

        for size in range(
            rule["min_targets"], min(len(valid), rule["max_targets"]) + 1
        ):
            for targets in combinations(valid, size):
                names = "、".join(w.actors[t].card.name for t in targets)
                command = {
                    "kind": "use",
                    "label": f"{skill.name} · {names}",
                    "action_id": skill.id,
                    "target_id": targets[0],
                }
                if size > 1:
                    command["target_ids"] = list(targets)
                yield command, skill, targets


def choices(w: World, aid: str) -> list[dict]:
    return [cmd for cmd, _, _ in _options(w, aid)]


def _select(
    w: World, aid: str, cmd: dict
) -> tuple[Attack | ActionDefinition, tuple[str, ...]]:
    for choice, source, targets in _options(w, aid):
        if all(
            cmd.get(field) == choice.get(field)
            for field in ("kind", "action_id", "target_id", "target_ids")
        ):
            return source, targets
    raise ValueError("当前回合、资源、视野或射程不允许这次行动")


def resolve(
    w: World, aid: str, cmd: dict
) -> Generator[Roll, RollResult, tuple[int, bool]]:
    """攻击和技能共用行动入口；掷骰后先复核目标再一次性提交费用与效果。"""
    source, ids = _select(w, aid, cmd)
    tid = ids[0]
    battle = w.encounter
    if battle is None:
        return _start(w, aid, tid), True

    actor = w.actors[aid].card
    target = w.actors[tid].card
    turn = battle.turn_id
    if isinstance(source, Attack):
        outcome, effects = yield from weapon_effects(actor, target, source)
    else:
        outcome, effects = yield from skill_effects(
            actor, [w.actors[i].card for i in ids], source
        )

    if w.encounter is not battle or turn != battle.turn_id:
        raise ValueError("本回合已经结束")
    _select(w, aid, cmd)
    if isinstance(source, Attack):
        if battle.extra_attacks:
            battle.extra_attacks -= 1
        else:
            battle.actions -= 1
            if not battle.attack_started:
                battle.attack_started = True
                battle.extra_attacks = extra_attack_budget_for(
                    actor.class_id, actor.level, actor.features
                )
    else:
        learned = next(s for s in actor.skills if s.skill_id == source.source_ref)
        learned.consume()
        battle.actions -= 1
    hostile = isinstance(source, Attack) or source.targeting["faction"] == "enemy"
    if hostile:
        battle.hostilities.add(frozenset((aid, tid)))
    detail = {
        "miss": "未命中",
        "hit": "命中",
        "critical": "重击",
        "success": "对方豁免成功",
        "failure": "对方豁免失败",
        "always": "生效",
    }[outcome]
    w.emit(
        aid,
        f"{actor.name}使用{source.name}，{detail}。",
        target_id=tid,
        sound="交战声",
        radius=8,
    )
    for effect in effects:
        recipient = w.actors[effect.target_id].card
        if effect.kind == "damage":
            dealt = _damage(w, recipient.id, effect.amount)
            result = (
                f"受到 {dealt} 点伤害"
                if recipient.is_alive
                else f"受到 {dealt} 点伤害，倒下了"
            )
        else:
            recovered = recipient.heal(effect.amount)
            result = f"恢复 {recovered} 点生命"
        w.emit(recipient.id, f"{recipient.name}{result}。")
    # success 指对手豁免成功，仍须支付施法成本和结算规定的减半伤害。
    return 0, outcome not in {"miss", "success"}
