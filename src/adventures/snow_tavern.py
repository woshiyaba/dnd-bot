"""雪夜酒馆的物件、人物目标、事件机会与收尾条件。"""

from src.character.inventory import HEALING_POTION
from src.combat.dice import Dice
from src.model.combatant import NPC, PlayerCharacter
from src.model.rule_action import ActionDefinition
from src.world.spatial import DIRECTIONS, floor, step, visible
from src.world.state import Actor, Item, Prop, World

# 外墙包住一个 21 × 13 的室内区域。两扇木门在隔墙的缺口上。
TILES = tuple(
    (
        "#" * 23
        if y in (0, 14)
        else (
            "#" + "." * 14 + "#" * 8
            if y == 7
            else (
                "#" + "." * 21 + "#"
                if y in (4, 10)
                else "#" + "." * 14 + "#" + "." * 6 + "#"
            )
        )
    )
    for y in range(15)
)
SPAWNS = ((8, 7), (9, 7), (7, 8), (10, 8))
MERCHANT, SERVER, KEEPER = "a1", "a2", "a3"
RESCUE = 720
MOMENTS = {
    60: (SERVER, "准备酒水的时机到了。根据当前见闻和实际物品制定行动。"),
    180: (
        MERCHANT,
        "到了举杯致意的时间。根据你亲历的情况自己决定喝什么、询问还是拒绝。",
    ),
    360: (SERVER, "风雪暂歇，考虑是否要离开，或根据局势改变计划。出口在大厅南边。"),
}
FURNITURE = (
    ("门闩", "exit", (7, 13), "积雪压住了门。拉开门闩，便能从这里离开。"),
    ("厨房门", "door", (15, 4), "门缝里飘来炖菜香。"),
    ("储藏室门", "door", (15, 10), "门板上画着一根缠蛇的杖。"),
    ("壁炉", "hearth", (6, 1), "炉边的湿靴底下，留下几滴带银光的液体。"),
    ("银杯酒桌", "table", (8, 6), "桌沿还留着两道湿漉漉的杯印。"),
    ("银杯酒桌", "table", (9, 6), "两只杯子的花纹几乎一模一样。"),
    ("洗涤槽", "sink", (20, 2), "酒水倒进这里后无法收回。"),
    ("药箱", "chest", (20, 10), "箱盖上写着『银霜剂，毒发前服用』。"),
    ("酒柜", "shelf", (2, 1), "酒馆的好酒都在这儿了。"),
    ("酒桶", "barrel", (1, 9), "木塞上结着白霜。"),
    ("橡木桌", "table", (4, 10), "几个散落的铜板压着账单。"),
    ("橡木桌", "table", (12, 9), "桌上摆着没吃完的晚餐。"),
    ("酒桶", "barrel", (19, 12), "侧面有一行很小的货运编号。"),
    ("厨房案台", "counter", (18, 3), "打翻的酒壶下面有半张便笺。"),
    *(("吧台", "counter", (x, 4), "老板正忙着擦拭杯子。") for x in range(2, 6)),
)


def _feature(key, name, *, check=None, item=False):
    return ActionDefinition.from_dict(
        {
            "id": key,
            "name": name,
            "source_kind": "item" if item else "quest_feature",
            "source_ref": "antidote" if item else "snow_tavern",
            "scopes": ["world", "combat"],
            "usage": (
                {"kind": "consume_item", "quantity": 1}
                if item
                else {"kind": "unlimited"}
            ),
            "contract": {
                "check_templates": (
                    [
                        {
                            "id": "check",
                            "kind": "ability_check",
                            "ability": check,
                            "dc": 11,
                        }
                    ]
                    if check
                    else []
                ),
                "effect_templates": [
                    {"id": "result", "kind": key, "target_mode": "selected_one"}
                ],
            },
        }
    )


FEATURES = {
    d.id: d
    for d in [
        HEALING_POTION,
        _feature("cure_poison", "使用解药", item=True),
        _feature("discover_clue", "调查", check="intelligence"),
        _feature("persuade", "出示线索，劝对方停手", check="charisma"),
        _feature("surrender", "放下武器投降"),
        _feature("disarm", "缴械并制服"),
        _feature("leave_scene", "撤离酒馆"),
        _feature("call_help", "呼救"),
    ]
}


def _npc(aid, name, pos, color, goal, hp):
    return Actor(
        NPC.from_card(
            {
                "id": aid,
                "name": name,
                "color": color,
                "max_hp": hp,
                "ac": 11,
                "attacks": [
                    {
                        "name": "短刀",
                        "attack_bonus": 3,
                        "damage_dice": "1d4+1",
                        "damage_type": "piercing",
                    }
                ],
            }
        ),
        pos,
        goal,
    )


def build_world(cards: list[dict], goals: dict[str, str], dice: Dice) -> World:
    if not 1 <= len(cards) <= 4:
        raise ValueError("酒馆需要 1 至 4 名玩家")
    actors = [
        Actor(
            PlayerCharacter.from_card(card),
            pos,
            goals.get(card["id"]) or "留意异常，让商人安全度过雪夜。",
        )
        for card, pos in zip(cards, SPAWNS)
    ]
    actors.extend(
        [
            _npc(
                MERCHANT,
                "商人",
                (10, 6),
                "#d39a4a",
                "你打算在大厅完成交易、举杯致意，平安活过今晚。",
                9,
            ),
            _npc(
                SERVER,
                "侍者",
                (8, 5),
                "#9c6680",
                "你是伪装成侍者的刺客，随身有一瓶银霜剂。设法让商人饮下掺药的酒再脱身。暴露后可以求饶或战斗。",
                11,
            ),
            _npc(
                KEEPER,
                "老板",
                (3, 3),
                "#798e67",
                "保护每一位客人，查清真相。你知道东南储藏室有一支解药。",
                13,
            ),
        ]
    )
    props = [
        Prop(f"p{i}", name, kind, pos, desc)
        for i, (name, kind, pos, desc) in enumerate(FURNITURE)
    ]
    items = [
        Item("i03", "银杯", "cup", (8, 6), liquid="wine"),
        Item("i04", "银杯", "cup", (9, 6), liquid="wine"),
        Item("i05", "细颈酒壶", "jug", (18, 3), liquid="wine"),
        Item("i06", "银霜剂", "vial", SERVER),
        Item("i07", "解药", "antidote", (20, 10)),
    ]
    for i, card in enumerate(cards):
        items.append(Item(f"i{10+i}", "治疗药水", "potion", card["id"], 2))
    w = World(
        TILES,
        {p.id: p for p in props},
        {a.id: a for a in actors},
        {i.id: i for i in items},
        dice,
    )
    if len(actors) + len(props) + len(items) != len({*w.actors, *w.items, *w.props}):
        raise ValueError("场景实体编号重复")
    _validate(w)
    for a in actors:
        w.record(a.id, "风雪封路。十二分钟后巡夜人会到，商人还在等人举杯。")
        if visible(w, a.id, SERVER):
            w.record(a.id, "侍者的袖口闪过一线玻璃的反光，手正伸向两只银杯。")
    return w


def _validate(w: World):
    occupied = set()
    for p in w.props.values():
        if not floor(w, p.pos) or p.pos in occupied:
            raise ValueError(f"{p.name} 位置冲突 {p.pos}")
        if not p.door:
            occupied.add(p.pos)
    positions = set()
    for actor in w.actors.values():
        if not floor(w, actor.pos) or actor.pos in positions or actor.pos in occupied:
            raise ValueError(f"{actor.id} 出生点无效")
        positions.add(actor.pos)
    reached = {SPAWNS[0]}
    stack = list(reached)
    while stack:
        pos = stack.pop()
        for direction in DIRECTIONS:
            dest = step(pos, direction)
            if dest not in reached and dest not in occupied and floor(w, dest):
                reached.add(dest)
                stack.append(dest)
    if not positions <= reached or any(
        p.door and p.pos not in reached for p in w.props.values()
    ):
        raise ValueError("出生点或门无法到达")
    for item in w.items.values():
        if isinstance(item.location, str):
            if item.location not in w.actors:
                raise ValueError(f"{item.id} 持有者不存在")
        elif not floor(w, item.location) or not any(
            step(item.location, d) in reached for d in DIRECTIONS
        ):
            raise ValueError(f"{item.id} 无法触及")


def check_ending(w: World) -> None:
    players = [a for a in w.actors.values() if isinstance(a.card, PlayerCharacter)]
    merchant, culprit = w.actors[MERCHANT], w.actors[SERVER]
    if not any(p.card.is_alive for p in players):
        w.outcome = "party_down"
    else:
        forced = w.elapsed >= RESCUE or not any(
            p.card.is_alive and p.pos is not None for p in players
        )
        safe = merchant.card.is_alive and merchant.poison_at is None
        danger = any(a.poison_at is not None for a in w.actors.values()) or any(
            i.liquid == "tainted" for i in w.items.values()
        )
        if not forced and (
            not safe
            or danger
            or w.encounter
            or (not culprit.restrained and culprit.pos is not None)
        ):
            return
        if not safe:
            w.outcome = "merchant_harmed"
        elif culprit.restrained:
            w.outcome = "merchant_saved"
        else:
            w.outcome = "culprit_free"
    w.encounter = None
    w.wake.clear()
    for player in players:
        if w.outcome == "party_down":
            text = "最后一名冒险者倒下。雪夜里再无人能够施救。"
        elif player.pos is None:
            text = "你离开了酒馆。风雪掩去了身后的动静。"
        else:
            text = (
                "巡夜人赶到，酒馆的门终于打开。"
                if w.elapsed >= RESCUE
                else "酒馆里的危机告一段落。"
            )
            if visible(w, player.id, MERCHANT):
                text += (
                    "商人尚未脱险。"
                    if w.outcome == "merchant_harmed"
                    else "商人平安无事。"
                )
            if visible(w, player.id, SERVER) and culprit.restrained:
                text += "侍者已经被制服。"
        w.endings[player.id] = text
        w.record(player.id, text)
