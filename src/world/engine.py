"""服务层在房间写锁内调用。模型请求、网络和真人掷骰不占用锁。"""

from collections.abc import Generator
from dataclasses import dataclass, field
from uuid import uuid4

from src.adventures.snow_tavern import MOMENTS, build_world, check_ending
from src.combat import encounter
from src.combat.dice import Dice, RollResult
from src.world import actions
from src.world.perception import snapshot
from src.world.spatial import sight


@dataclass(slots=True)
class ActionStep:
    actor_id: str
    command_id: str
    command: dict
    turn: str | None
    task: Generator[tuple[str, str, str], RollResult, tuple[int, bool]]
    event_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RollRequest:
    action: ActionStep
    purpose: str
    expression: str
    roll_request_id: str = field(default_factory=lambda: uuid4().hex)

    @property
    def actor_id(self) -> str:
        return self.action.actor_id

    @property
    def command_id(self) -> str:
        return self.action.command_id


def _refuse(cid, code, reason):
    return {
        "command_id": cid,
        "status": "rejected",
        "code": code,
        "reason": reason,
        "event_ids": [],
    }


class WorldEngine:
    def __init__(
        self, cards: list[dict], goals: dict[str, str], *, seed: int | None = None
    ):
        self.world = build_world(cards, goals, Dice(seed))
        self.pending: dict[str, RollRequest] = {}
        self.receipts: dict[tuple[str, str], tuple[dict, dict]] = {}
        self.rolled: dict[tuple[str, str], dict] = {}

    @property
    def phase(self):
        if self.world.outcome:
            return "finished"
        return "combat" if self.world.encounter else "exploring"

    @property
    def turn(self):
        return self.world.encounter.turn_id if self.world.encounter else None

    def busy(self, aid):
        return aid in self.pending or any(
            p.actor_id == aid for p in self.pending.values()
        )

    def view(self, aid: str) -> dict:
        pending = self.pending.get(aid)
        roll = (
            None
            if not pending
            else {
                "roll_request_id": pending.roll_request_id,
                "purpose": pending.purpose,
                "expression": pending.expression,
            }
        )
        return snapshot(self.world, aid) | {
            "roll": roll,
            "actions": [] if self.busy(aid) else actions.choices(self.world, aid),
        }

    def move(self, aid: str, direction: str) -> bool:
        """实时方向帧由连接去重，走一步遵循相同的通行规则。"""
        return (
            self.phase == "exploring"
            and not self.busy(aid)
            and actions.move(self.world, aid, direction)
        )

    def execute(self, aid: str, cmd: dict) -> dict:
        payload = cmd.copy()
        cid = payload.pop("command_id")
        key = (aid, cid)
        if key in self.receipts:
            original, result = self.receipts[key]
            if original != cmd:
                return _refuse(cid, "id_conflict", "相同行动编号不能更改内容。")
            return result
        turn = payload.pop("turn_id", None)
        if self.world.outcome:
            return _refuse(cid, "finished", "本局已经结束。")
        if turn != self.turn:
            result = _refuse(cid, "turn_changed", "回合已经改变，请查看当前局面。")
        elif self.busy(aid):
            result = _refuse(cid, "roll_in_progress", "请先完成本次掷骰。")
        elif not actions.matches(self.world, aid, payload):
            result = self._explain(aid, cid, payload)
        else:
            task = actions.resolve(self.world, aid, payload)
            check = ActionStep(aid, cid, payload, turn, task)
            result = self._resume(check, None)
        self.receipts[key] = (cmd.copy(), result)
        return result

    def _explain(self, aid, cid, payload):
        w = self.world
        b = w.encounter
        if b and b.current != aid:
            return _refuse(cid, "not_your_turn", "还没轮到你。")
        i = w.items.get(payload.get("item_id"))
        if payload["kind"] == "take":
            if payload.get("item_id") in w.actors[aid].taken and (
                not i or i.location not in sight(w, aid)
            ):
                return _refuse(cid, "target_taken", "物品已被取走。")
            if not i or i.location not in sight(w, aid):
                return _refuse(cid, "not_visible", "当前看不到这件物品。")
        if payload["kind"] == "move":
            return _refuse(cid, "blocked", "无法通行或本回合移动距离已用尽。")
        return _refuse(
            cid, "unavailable", "当前无法执行，请检查目标、距离、物品和行动次数。"
        )

    def _resume(self, p: ActionStep, roll: RollResult | None):
        w = self.world
        events = w.actors[p.actor_id].events
        start = len(events)
        try:
            roller, purpose, expression = p.task.send(roll)
        except StopIteration as done:
            rounds, success = done.value
            self._settle(rounds)
            result = {"status": "resolved", "success": success}
        else:
            self.pending[roller] = RollRequest(p, purpose, expression)
            result = {"status": "roll_required"}
        p.event_ids.extend(e["id"] for e in events[start:])
        return result | {"command_id": p.command_id, "event_ids": p.event_ids.copy()}

    def roll(self, aid: str, roll_request_id: str) -> dict:
        key = (aid, roll_request_id)
        if key in self.rolled:
            return self.rolled[key]
        check = self.pending.get(aid)
        if not check or check.roll_request_id != roll_request_id:
            return _refuse(roll_request_id, "invalid_roll", "你没有这次掷骰请求。")
        del self.pending[aid]
        original = self.receipts[(check.actor_id, check.command_id)][0]
        if self.turn != check.action.turn or not actions.matches(
            self.world, check.actor_id, check.action.command
        ):
            result = self._cancel(check.action)
        else:
            dice = self.world.dice.roll(check.expression)
            detail = {
                "roll_request_id": roll_request_id,
                "purpose": check.purpose,
                "expression": check.expression,
                "rolls": dice.rolls,
                "modifier": dice.modifier,
                "total": dice.total,
            }
            self.world.record(aid, f"{check.purpose} · {dice}")
            if aid == check.actor_id:
                check.action.event_ids.append(self.world.actors[aid].events[-1]["id"])
            result = self._resume(check.action, dice)
            self.receipts[(check.actor_id, check.command_id)] = (original, result)
            result = result | {"dice": detail}
            if aid != check.actor_id:
                result = result | {"command_id": roll_request_id, "event_ids": []}
        self.rolled[key] = result
        return result

    def _cancel(self, p: ActionStep):
        p.task.close()
        result = _refuse(
            p.command_id, "interrupted", "目标或行动时机已改变，本次检定中断。"
        )
        key = (p.actor_id, p.command_id)
        self.receipts[key] = (self.receipts[key][0], result)
        return result

    def _settle(self, rounds: int = 0):
        w = self.world
        rounds += encounter.reconcile(w)
        check_ending(w)
        if rounds and not w.outcome:
            self._clock(rounds * 6)
        for aid, p in list(self.pending.items()):
            if (
                w.outcome
                or p.action.turn != self.turn
                or not w.actors[p.actor_id].card.is_alive
            ):
                self._cancel(p.action)
                del self.pending[aid]

    def advance(self, seconds: int):
        if self.phase == "exploring":
            self._clock(seconds)

    def _clock(self, seconds: int):
        w = self.world
        for _ in range(seconds):
            if w.outcome:
                break
            w.elapsed += 1
            for a in w.actors.values():
                if a.poison_at == w.elapsed:
                    a.poison_at = None
                    a.card.take_damage(a.card.current_hp + a.card.temporary_hp)
                    w.emit(a.id, f"{a.card.name}毒发倒下。", sound="一声闷响", radius=8)
            self._settle()
            if not w.outcome and w.elapsed in MOMENTS:
                aid, why = MOMENTS[w.elapsed]
                if w.actors[aid].pos and w.actors[aid].card.is_alive:
                    w.notify(aid, why)
