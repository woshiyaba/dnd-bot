"""键鼠选项、人物决策与最终执行共用的行动规则。"""

from collections.abc import Iterator

from src.adventures.snow_tavern import FEATURES
from src.character.inventory import HEALING_POTION
from src.combat import encounter
from src.combat.rules import ability_check_bonus
from src.model.enums import Ability
from src.world.spatial import (
    DIRECTIONS,
    audible,
    bearing,
    can_heal,
    distance,
    sight,
    step,
    visible,
    walkable,
)
from src.world.state import World, Item

DIRECTION_NAMES = {"up": "向北", "down": "向南", "left": "向西", "right": "向东"}


def _options(w: World, aid: str) -> Iterator[dict]:
    a = w.actors[aid]
    battle = w.encounter
    if (
        w.outcome
        or a.pos is None
        or not a.card.is_alive
        or (battle and battle.current != aid)
    ):
        return
    yield {"kind": "look", "label": "观察周围"}
    if battle:
        yield {"kind": "end_turn", "label": "结束回合"}
    else:
        yield {"kind": "wait", "label": "原地等候"}
    if not a.restrained and (not battle or battle.moves):
        for d in DIRECTIONS:
            if walkable(w, step(a.pos, d)):
                yield {"kind": "move", "label": DIRECTION_NAMES[d], "direction": d}
    seen = sight(w, aid)
    neighbors = []
    for other in w.actors.values():
        if other.pos not in seen or other.id == aid:
            continue
        if audible(w, a.pos, other.pos, 4) and other.card.is_alive:
            yield {
                "kind": "say",
                "target_id": other.id,
                "label": f"与{other.card.name}交谈",
            }
            if (
                a.evidence
                and aid not in other.persuaded_by
                and not other.restrained
                and (not battle or battle.actions)
            ):
                yield {
                    "kind": "use",
                    "action_id": "persuade",
                    "target_id": other.id,
                    "label": f"出示线索 · 劝说{other.card.name}",
                }
        if distance(a.pos, other.pos) <= 1:
            neighbors.append(other)
    if a.restrained:
        return
    yield from encounter.choices(w, aid)
    if battle and not battle.actions:
        return

    yield {"kind": "use", "action_id": "call_help", "label": "呼救"}
    if battle or a.persuaded_by:
        yield {"kind": "use", "action_id": "surrender", "label": "放下武器投降"}
    for other in neighbors:
        if not other.card.is_alive and not other.restrained:
            yield {
                "kind": "use",
                "action_id": "disarm",
                "target_id": other.id,
                "label": f"缴械并制服{other.card.name}",
            }
    sinks = []
    for prop in w.props.values():
        if prop.pos not in seen or distance(a.pos, prop.pos) > 1:
            continue
        if prop.door:
            if not prop.open:
                yield {
                    "kind": "open",
                    "target_id": prop.id,
                    "label": f"打开{prop.name}",
                }
            elif not any(o.pos == prop.pos for o in w.actors.values()):
                yield {
                    "kind": "close",
                    "target_id": prop.id,
                    "label": f"关上{prop.name}",
                }
            if prop.kind == "exit" and prop.open and a.pos == prop.pos:
                yield {
                    "kind": "use",
                    "action_id": "leave_scene",
                    "target_id": prop.id,
                    "label": "撤离酒馆",
                }
        if prop.kind == "sink":
            sinks.append(prop)
        if (
            prop.kind in {"hearth", "counter", "chest", "table"}
            and prop.id not in a.known
        ):
            yield {"kind": "search", "target_id": prop.id, "label": f"调查{prop.name}"}

    nearby = [
        i
        for i in w.items.values()
        if i.location == aid
        or (i.location in seen and distance(i.location, a.pos) <= 1)
    ]
    for i in nearby:
        if i.kind in ("cup", "jug", "vial") and i.id not in a.known:
            yield {"kind": "search", "target_id": i.id, "label": f"查验{i.name}"}
        if i.location != aid:
            yield {
                "kind": "take",
                "item_id": i.id,
                "quantity": i.quantity,
                "label": f"拿起{i.name}",
            }
            continue
        yield {"kind": "drop", "item_id": i.id, "quantity": 1, "label": f"放下{i.name}"}
        for other in neighbors:
            if other.card.is_alive:
                yield {
                    "kind": "give",
                    "item_id": i.id,
                    "target_id": other.id,
                    "quantity": 1,
                    "label": f"把{i.name}递给{other.card.name}",
                }
        if i.kind in {"potion", "antidote"}:
            for target in [a, *neighbors]:
                if (
                    i.kind == "potion"
                    and can_heal(w, target.id)
                    and target.card.current_hp < target.card.max_hp
                ):
                    yield {
                        "kind": "use",
                        "action_id": HEALING_POTION.id,
                        "item_id": i.id,
                        "target_id": target.id,
                        "label": f"治疗 · {target.card.name}",
                    }
                if i.kind == "antidote" and target.poison_at is not None:
                    yield {
                        "kind": "use",
                        "action_id": "cure_poison",
                        "item_id": i.id,
                        "target_id": target.id,
                        "label": f"解毒 · {target.card.name}",
                    }
        if i.liquid:
            yield {"kind": "drink", "item_id": i.id, "label": f"饮下{i.name}中的酒"}
            for sink in sinks:
                yield {
                    "kind": "pour",
                    "item_id": i.id,
                    "target_id": sink.id,
                    "label": f"把{i.name}里的酒倒进水槽",
                }
        for dest in nearby:
            if i.id == dest.id or dest.kind not in ("cup", "jug"):
                continue
            if (i.kind == "vial" and dest.liquid == "wine") or (
                i.liquid and dest.liquid is None
            ):
                yield {
                    "kind": "pour",
                    "item_id": i.id,
                    "target_id": dest.id,
                    "label": f"将{i.name}倒入{dest.name}",
                }


def choices(w: World, aid: str) -> list[dict]:
    return list(_options(w, aid))


def matches(w: World, aid: str, cmd: dict) -> bool:
    payload = cmd.copy()
    if payload["kind"] == "say" and not payload.pop("text", "").strip():
        return False
    for option in _options(w, aid):
        option.pop("label")
        if option == payload:
            return True
    return False


def move(w: World, aid: str, direction: str) -> bool:
    a = w.actors[aid]
    battle = w.encounter
    if w.outcome or a.pos is None or a.restrained or not a.card.is_alive:
        return False
    if battle and (battle.current != aid or not battle.moves):
        return False
    dest = step(a.pos, direction)
    if not walkable(w, dest):
        return False
    a.pos = dest
    if battle:
        battle.moves -= 1
    return True


def _consume(w: World, i: Item):
    i.quantity -= 1
    if not i.quantity:
        del w.items[i.id]


def _give_one(w: World, i: Item, to):
    if i.quantity == 1:
        i.location = to
        return
    _consume(w, i)
    part = Item(w.next_id("split"), i.name, i.kind, to)
    w.items[part.id] = part


def _empty(w: World, item: Item):
    item.liquid = None
    for actor in w.actors.values():
        actor.known.discard(item.id)


def _pour(w: World, aid: str, source: Item, tid: str):
    dest = w.items.get(tid)
    name = w.actors[aid].card.name
    if dest is None:
        _empty(w, source)
        w.emit(aid, f"{name}倒掉了{source.name}里的酒。", sound="哗啦一声", radius=8)
        return
    witnesses = {
        o.id
        for o in w.actors.values()
        if visible(w, o.id, aid)
        and (dest.location == aid or dest.location in sight(w, o.id))
    }
    taint = source.kind == "vial"
    for o in w.actors.values():
        o.known.discard(dest.id)
        if o.id in witnesses:
            if taint or source.id in o.known:
                o.known.add(dest.id)
            if taint:
                o.evidence.append(f"亲眼看见{name}向{dest.name}中倒入银霜剂。")
            w.record(
                o.id, f"{name}往{dest.name}里倒入了{'银霜剂' if taint else '酒'}。"
            )
        else:
            if audible(w, o.pos, w.actors[aid].pos, 8):
                w.record(o.id, f"{bearing(o.pos,w.actors[aid].pos)}传来倒酒声。")
    if taint:
        dest.liquid = "tainted"
        _consume(w, source)
    else:
        dest.liquid = source.liquid
        _empty(w, source)


def _inspect(w: World, aid: str, tid: str):
    a = w.actors[aid]
    a.known.add(tid)
    if tid in w.props:
        prop = w.props[tid]
        clue = {
            "hearth": "湿靴留下的银色粉末和侍者鞋跟上的痕迹一致。",
            "counter": "便笺上写着『致意之前，银霜入杯』。末尾画着一只燕子。",
            "table": "杯沿沾着细碎的银粉。查验杯中酒才能分辨毒性。",
            "chest": "银霜剂会让人在一分钟后倒下。毒发前可以用解药。",
        }[prop.kind]
    else:
        i = w.items[tid]
        if i.kind == "vial":
            clue = "瓶身刻着银霜标记。它是毒剂。"
        elif not i.liquid:
            clue = f"{i.name}是空的。"
        else:
            clue = f"{i.name}里的酒" + (
                "含有银霜剂！" if i.liquid == "tainted" else "没有发现异常。"
            )
    if (
        tid in w.props
        or w.items[tid].kind == "vial"
        or w.items[tid].liquid == "tainted"
    ):
        a.evidence.append(clue)
    w.record(aid, clue)


def _feature(w: World, aid: str, cmd: dict):
    a = w.actors[aid]
    tid = cmd.get("target_id")
    definition = FEATURES[
        "discover_clue" if cmd["kind"] == "search" else cmd["action_id"]
    ]
    template = definition.contract["effect_templates"][0]
    effect = template["kind"]
    for check in definition.contract.get("check_templates", []):
        bonus = ability_check_bonus(a.card, Ability(check["ability"]))
        result = yield aid, definition.name, f"1d20{bonus:+d}"
        if result.total < check["dc"]:
            w.record(aid, f"{definition.name}未通过，难度 {check['dc']}。")
            return False
    name = a.card.name
    if effect == "discover_clue":
        _inspect(w, aid, tid)
    elif effect == "persuade":
        other = w.actors[tid]
        other.persuaded_by.add(aid)
        w.record(tid, f"{name}向你陈述了线索「{a.evidence[-1]}」")
        w.emit(
            aid, f"{name}出示了线索，{other.card.name}开始认真考虑停手。", target_id=tid
        )
        w.notify(
            tid,
            f"{name}出示证据，说服检定成功。考虑放下武器、拒饮或重新协商。由你自己决定。",
        )
    elif effect == "surrender":
        a.restrained = True
        w.emit(aid, f"{name}放下武器，已投降。")
    elif effect == "disarm":
        other = w.actors[tid]
        other.restrained = True
        w.emit(aid, f"{name}缴了{other.card.name}的械，已将其制服。", target_id=tid)
    elif effect == "call_help":
        w.emit(aid, f"{name}大声呼救！", sound="一声呼救", radius=8)
        for other in w.actors.values():
            if other.id != aid and audible(w, other.pos, a.pos, 8):
                w.notify(other.id, "附近有人呼救。", aid)
    elif effect == "leave_scene":
        w.emit(aid, f"{name}走进雪幕，离开了酒馆。")
        a.pos = None
    elif effect in {"cure_poison", "healing"}:
        target = w.actors[tid]
        if effect == "cure_poison":
            target.poison_at = None
            description = "解除了中毒"
        else:
            roll = yield aid, definition.name, template["dice"]
            description = f"恢复了 {target.card.heal(roll.total)} 点生命"
        _consume(w, w.items[cmd["item_id"]])
        w.emit(aid, f"{name}使用药剂，{target.card.name}{description}。", target_id=tid)
    return True


def resolve(w: World, aid: str, cmd: dict):
    """受理后最多暂停在规则要求的骰子处，返回经过的战斗轮数和行动是否成功。"""
    kind = cmd["kind"]
    if kind == "attack" or (kind == "use" and cmd["action_id"].startswith("skill.")):
        return (yield from encounter.resolve(w, aid, cmd))
    if kind == "end_turn":
        return encounter.end_turn(w), True
    if kind == "move":
        return 0, move(w, aid, cmd["direction"])
    a = w.actors[aid]
    name = a.card.name
    tid = cmd.get("target_id")
    i = w.items.get(cmd.get("item_id"))
    success = True
    if kind == "look":
        seen = sight(w, aid)
        objects = [
            other.card.name
            for other in w.actors.values()
            if other.id != aid and other.pos in seen
        ]
        objects.extend(obj.name for obj in w.items.values() if obj.location in seen)
        w.record(
            aid,
            (
                "你看见了" + "、".join(objects) + "。"
                if objects
                else "附近没有看得见的人或散落的物品。"
            ),
        )
    elif kind == "wait":
        w.record(aid, "你留在原地，听着窗外的风声。")
    elif kind == "say":
        w.emit(
            aid,
            f"{name}对{w.actors[tid].card.name}说「{cmd['text']}」",
            target_id=tid,
            sound=f"说话声「{cmd['text']}」",
            radius=4,
        )
        w.notify(tid, "有人和你说话。根据最后的对话回应。", aid)
    elif kind in {"open", "close"}:
        prop = w.props[tid]
        prop.open = kind == "open"
        w.emit(
            aid,
            f"{name}{'打开' if prop.open else '关上'}了{prop.name}。",
            sound="门轴声",
            radius=8,
        )
    elif kind == "take":
        for observer in w.actors.values():
            if i.location in sight(w, observer.id) and visible(w, observer.id, aid):
                observer.taken.add(i.id)
        i.location = aid
        w.emit(aid, f"{name}拿起了{i.name}。")
    elif kind == "drop":
        for observer in w.actors.values():
            if visible(w, observer.id, aid):
                observer.taken.discard(i.id)
        _give_one(w, i, a.pos)
        w.emit(aid, f"{name}放下了{i.name}。")
    elif kind == "give":
        _give_one(w, i, tid)
        w.emit(aid, f"{name}把{i.name}交给了{w.actors[tid].card.name}。", target_id=tid)
        w.notify(tid, f"你收到了{name}递来的{i.name}。是否使用由你自己决定。", aid)
    elif kind == "pour":
        _pour(w, aid, i, tid)
    elif kind == "drink":
        if i.liquid == "tainted":
            a.poison_at = w.elapsed + 60
            w.record(aid, "一阵寒意从喉间升起。你中了银霜毒，一分钟后毒发。")
            w.notify(aid, "你已中毒，寻找解药或向人求助。")
        _empty(w, i)
        w.emit(aid, f"{name}饮尽了{i.name}中的酒。")
    elif kind in {"use", "search"}:
        success = yield from _feature(w, aid, cmd)
    if w.encounter and kind not in {"look", "say"}:
        w.encounter.actions -= 1
    return 0, success
