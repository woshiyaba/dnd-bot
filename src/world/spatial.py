"""同一张地图上的通行、遮挡和声音传播。"""

from collections import deque
from functools import lru_cache
from src.world.state import Pos, World
from src.model.enums import ConditionType

DIRECTIONS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def distance(a: Pos, b: Pos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def step(pos: Pos, direction: str) -> Pos:
    dx, dy = DIRECTIONS[direction]
    return pos[0] + dx, pos[1] + dy


def floor(w: World, p: Pos) -> bool:
    x, y = p
    return 0 <= y < len(w.tiles) and 0 <= x < len(w.tiles[y]) and w.tiles[y][x] == "."


def walkable(w: World, p: Pos) -> bool:
    return (
        floor(w, p)
        and not any(prop.pos == p and not prop.open for prop in w.props.values())
        and not any(a.pos == p and a.card.is_alive for a in w.actors.values())
    )


def can_heal(w: World, aid: str) -> bool:
    """倒下者所在格可以通行，腾空后才能在原地救起。"""
    actor = w.actors[aid]
    return actor.pos is not None and (actor.card.is_alive or walkable(w, actor.pos))


@lru_cache(maxsize=2048)
def _sight(
    tiles: tuple[str, ...], doors: frozenset[Pos], origin: Pos, blind: bool
) -> frozenset[Pos]:
    """逐格追踪从格心到格心的射线。看得见门本身，斜穿两堵墙的交点也会被阻挡。"""
    if blind:
        return frozenset([origin])
    x, y = origin

    def blocked(i, j):
        return tiles[j][i] == "#" or (i, j) in doors

    def clear(tx, ty):
        i, j = x, y
        dx, dy = abs(tx - x), abs(ty - y)
        sx, sy = 1 if tx > x else -1, 1 if ty > y else -1
        while (i, j) != (tx, ty):
            cross_x = (2 * abs(i - x) + 1) * dy
            cross_y = (2 * abs(j - y) + 1) * dx
            if cross_x == cross_y and blocked(i + sx, j) and blocked(i, j + sy):
                return False
            if cross_x <= cross_y:
                i += sx
            if cross_y <= cross_x:
                j += sy
            if (i, j) != (tx, ty) and blocked(i, j):
                return False
        return True

    return frozenset(
        (i, j)
        for j in range(max(0, y - 8), min(len(tiles), y + 9))
        for i in range(max(0, x - 8), min(len(tiles[j]), x + 9))
        if (x - i) ** 2 + (y - j) ** 2 <= 64 and clear(i, j)
    )


def sight(w: World, aid: str) -> frozenset[Pos]:
    actor = w.actors[aid]
    if actor.pos is None:
        return frozenset()
    doors = frozenset(p.pos for p in w.props.values() if p.door and not p.open)
    return _sight(
        w.tiles, doors, actor.pos, actor.card.has_condition(ConditionType.BLINDED)
    )


def visible(w: World, viewer_id: str, target_id: str) -> bool:
    return w.actors[target_id].pos in sight(w, viewer_id)


def audible(w: World, origin: Pos | None, target: Pos | None, radius: int) -> bool:
    if origin is None or target is None or distance(origin, target) > radius:
        return False
    blocked = {p.pos for p in w.props.values() if not p.open}
    queue = deque([(origin, 0)])
    visited = {origin}
    while queue:
        pos, d = queue.popleft()
        if pos == target:
            return True
        if d == radius:
            continue
        for direction in DIRECTIONS:
            next_pos = step(pos, direction)
            if (
                next_pos not in visited
                and floor(w, next_pos)
                and next_pos not in blocked
            ):
                visited.add(next_pos)
                queue.append((next_pos, d + 1))
    return False


def bearing(origin: Pos, target: Pos) -> str:
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    if abs(dx) > abs(dy):
        return "东边" if dx > 0 else "西边"
    return "南边" if dy > 0 else "北边"
