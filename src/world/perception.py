"""个人视图。客户端、意图解析和受托角色从相同的事实出发。"""

from src.model.combatant import PlayerCharacter
from src.world.spatial import sight
from src.world.state import Actor, Item, World


def _item(i: Item, viewer: Actor) -> dict:
    if i.kind in {"cup", "jug"}:
        description = "空的" if i.liquid is None else "盛着红酒"
        if i.liquid and i.id in viewer.known:
            description += " · 含银霜剂" if i.liquid == "tainted" else " · 已查验无毒"
    else:
        description = {
            "potion": "恢复 2d4+2 生命，可救起倒下者。",
            "antidote": "解除本人或相邻角色的银霜毒。",
            "vial": "可以倒入酒中。",
        }[i.kind]
    return {
        "id": i.id,
        "name": i.name,
        "description": description,
        "kind": i.kind,
        "quantity": i.quantity,
    }


def _actor(a: Actor, elapsed: int) -> dict:
    c = a.card
    status = []
    if not c.is_alive:
        status.append("倒下")
    if a.restrained:
        status.append("受制")
    if a.poison_at is not None:
        status.append(f"中毒 · {a.poison_at-elapsed}秒")
    if a.persuaded_by:
        status.append("动摇")
    return {
        "id": a.id,
        "name": c.name,
        "x": a.pos[0],
        "y": a.pos[1],
        "hp": c.current_hp,
        "max_hp": c.max_hp,
        "ac": c.ac,
        "kind": "player" if isinstance(c, PlayerCharacter) else "npc",
        "color": c.color,
        "status": status,
    }


def snapshot(w: World, aid: str) -> dict:
    viewer = w.actors[aid]
    visible = sight(w, aid)
    items = []
    inventory = []
    for i in w.items.values():
        if i.location == aid:
            inventory.append(_item(i, viewer))
        elif i.location in visible:
            x, y = i.location
            items.append(_item(i, viewer) | {"x": x, "y": y})
    props = []
    for p in w.props.values():
        if p.pos not in visible:
            continue
        prop = {
            "id": p.id,
            "name": p.name,
            "kind": p.kind,
            "x": p.pos[0],
            "y": p.pos[1],
            "description": p.description,
        }
        if p.door:
            prop["open"] = p.open
        props.append(prop)
    actors = [_actor(a, w.elapsed) for a in w.actors.values() if a.pos in visible]
    battle = w.encounter
    combat = None
    if battle:
        order = [i for i in battle.order if w.actors[i].pos in visible]
        current = battle.current if battle.current in order else None
        combat = {
            "current": current,
            "turn_id": battle.turn_id,
            "round": battle.round,
            "order": order,
            "initiative": {i: battle.initiative[i] for i in order},
            "opponents": [
                i for i in order if frozenset((aid, i)) in battle.hostilities
            ],
            "moves": battle.moves if current else 0,
            "actions": battle.actions if current else 0,
            "extra_attacks": battle.extra_attacks if current else 0,
        }
    card = viewer.card.to_card()
    return {
        "actor_id": aid,
        "card": card,
        "elapsed": w.elapsed,
        "map": {
            "tiles": list(w.tiles),
            "visible": [list(p) for p in sorted(visible)],
            "props": props,
        },
        "actors": actors,
        "items": items,
        "inventory": inventory,
        "events": viewer.events[-60:],
        "evidence": list(viewer.evidence),
        "combat": combat,
        "outcome": w.endings.get(aid),
    }
