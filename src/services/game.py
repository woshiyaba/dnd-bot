"""短锁内处理世界和控制权。模型和网络均在锁外，使用房间自己的时钟。"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Coroutine
from dataclasses import dataclass, field
from time import monotonic
from typing import Literal

from fastapi import HTTPException

from src.dm import agent
from src.schemas.room import Action, Direction, SendMessage
from src.services.room_service import Connection, GameRoom
from src.world.engine import WorldEngine


def _id() -> str:
    return secrets.token_hex(12)


@dataclass(slots=True)
class Decision:
    actor: str
    player: bool
    turn: str | None
    instruction: str
    auto_source: str | None = None
    requests: int = 0
    request_id: str = field(default_factory=_id)
    stage: Literal["deciding", "acting", "rolling", "failed"] = "deciding"
    steps: list[Action] = field(default_factory=list)
    completed: list[dict] = field(default_factory=list)
    more: bool = False
    rolling_id: str | None = None
    error: str | None = None


@dataclass(slots=True)
class Story:
    actor: str
    event_id: str
    facts: dict
    request_id: str = field(default_factory=_id)
    error: str | None = None


@dataclass(slots=True)
class Movement:
    link: Connection
    direction: str
    expires: float


class Game:
    def __init__(self, room: GameRoom):
        self.room = room
        self.engine = WorldEngine(
            [m.character_card for m in room.members.values()],
            {aid: m.goal for aid, m in room.members.items()},
        )
        self.tasks: set[asyncio.Task] = set()
        self.ticker: asyncio.Task | None = None
        self.decisions: dict[str, Decision] = {}
        self.messages: dict[tuple[str, str], tuple[str, str]] = {}
        self.stories: dict[str, Story] = {}
        self.narrations: dict[str, list[dict]] = {aid: [] for aid in room.members}
        self.moving: dict[str, Movement] = {}
        self.next_step: dict[str, float] = {}
        self.next_choice: dict[str, int] = {}
        self.delegated: set[str] = set()
        self.seconds = 0.0
        self.opened = False

    def _run(self, work: Coroutine) -> asyncio.Task:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def view(self, aid: str) -> dict:
        decision = self.decisions.get(aid)
        errors = [
            {"request_id": job.request_id, "message": job.error}
            for job in [*self.decisions.values(), *self.stories.values()]
            if job.error and self._can_retry(job, aid)
        ]
        return self.engine.view(aid) | {
            "thinking": bool(
                decision and decision.player and decision.stage == "deciding"
            ),
            "ai_errors": errors,
            "narrations": list(self.narrations[aid][-20:]),
        }

    @staticmethod
    def _can_retry(job: Decision | Story, aid: str) -> bool:
        return job.actor == aid or (isinstance(job, Decision) and not job.player)

    def _can_act(self, aid: str) -> bool:
        actor = self.engine.world.actors[aid]
        return actor.pos is not None and actor.card.is_alive

    def connections_changed(self) -> None:
        """最后一条连接消失后作废旧选择。已受理的检定留在引擎。"""
        online = self.room.online
        if self.engine.phase == "finished":
            return
        for aid in list(self.moving):
            if self.moving[aid].link not in self.room.members[aid].connections:
                del self.moving[aid]
        for aid, job in list(self.decisions.items()):
            if not online and job.stage == "failed" and not job.player:
                continue
            if not online or job.player != (aid in online):
                if (
                    not online
                    and aid not in self.room.members
                    and aid not in self.engine.world.wake
                ):
                    self.engine.world.notify(aid, job.instruction, job.auto_source)
                del self.decisions[aid]
        for aid in online:
            self.next_choice.pop(aid, None)
        if online:
            if not self.opened:
                self.opened = True
                for aid in self.room.members:
                    self._narrate(aid, "开场")
            for aid in self.delegated & online:
                self.engine.world.record(
                    aid, "你已重新接管角色，托管期间的行动结果保留。"
                )
            for aid in self.room.members.keys() - online - self.delegated:
                self.engine.world.record(aid, "你暂时离开，角色由 AI 自主行动。")
            self.delegated = self.room.members.keys() - online
            if not self.ticker or self.ticker.done():
                self.ticker = self._run(self._tick())
            self._schedule()
        elif self.ticker:
            self.ticker.cancel()
            self.ticker = None

    def move(self, aid: str, link: Connection, frame: Direction) -> None:
        if frame.seq <= link.seq or self.engine.phase != "exploring":
            return
        link.seq = frame.seq
        if frame.direction == "stop":
            self.moving.pop(aid, None)
        else:
            now = monotonic()
            self.moving[aid] = Movement(link, frame.direction, now + 0.5)
            # 短按时方向与停止可能落在同一个计时帧，首步当场结算。
            if self._walk(aid, frame.direction, now):
                self.room.publish()

    def _walk(self, aid: str, direction: str, now: float) -> bool:
        if now < self.next_step.get(aid, 0) or self.engine.busy(aid):
            return False
        speed = self.engine.world.actors[aid].card.speed
        self.next_step[aid] = now + 5 / int(speed.removesuffix("ft"))
        return self.engine.move(aid, direction)

    def act(self, aid: str, command: dict) -> dict:
        if command["kind"] == "move" and self.engine.phase == "exploring":
            raise HTTPException(409, "探索移动请通过房间连接发送方向")
        if (aid, command["command_id"]) in self.messages:
            raise HTTPException(409, "编号已用于自由输入")
        repeated = (aid, command["command_id"]) in self.engine.receipts
        result = self.engine.execute(aid, command)
        if not repeated and result["status"] != "rejected":
            self.decisions.pop(aid, None)
            self._after_step()
            self.room.publish()
        return result

    def roll(self, aid: str, roll_id: str) -> dict:
        pending = self.engine.pending.get(aid)
        matched = pending and pending.roll_request_id == roll_id
        result = self.engine.roll(aid, roll_id)
        if matched:
            job = self.decisions.get(pending.actor_id)
            if job and job.rolling_id == pending.command_id:
                self._receipt(
                    job, self.engine.receipts[(pending.actor_id, pending.command_id)][1]
                )
            self._after_step()
            if aid in self.room.online:
                self.room.publish()  # 自动掷骰由同一帧统一推送
        return result

    def _after_step(self) -> None:
        for aid in self.room.online:
            self.engine.world.wake.pop(aid, None)
        if self.engine.phase != "exploring":
            self.moving.clear()
        for aid, job in list(self.decisions.items()):
            if self.engine.turn != job.turn or not self._can_act(aid):
                del self.decisions[aid]
        if self.engine.phase == "finished":
            self.decisions.clear()
            for aid in self.room.members:
                self._narrate(aid, "落幕")

    def message(self, aid: str, request: SendMessage) -> str:
        key = (aid, request.command_id)
        if key in self.engine.receipts:
            raise HTTPException(409, "编号已用于直接行动")
        if key in self.messages:
            content, rid = self.messages[key]
            if request.content != content:
                raise HTTPException(409, "相同编号不能修改原请求")
            return rid
        encounter = self.engine.world.encounter
        if not self._can_act(aid) or (encounter and encounter.current != aid):
            raise HTTPException(409, "当前无法提出行动")
        if self.engine.busy(aid) or (
            aid in self.decisions and self.decisions[aid].stage != "failed"
        ):
            raise HTTPException(409, "请先完成本人的上一项行动")
        job = Decision(aid, True, self.engine.turn, request.content)
        self.messages[key] = (request.content, job.request_id)
        self._decide(job)
        self.room.publish()
        return job.request_id

    def retry(self, aid: str, request_id: str) -> str:
        for job in [*self.decisions.values(), *self.stories.values()]:
            if (
                job.request_id != request_id
                or not job.error
                or not self._can_retry(job, aid)
            ):
                continue
            job.error = None
            if isinstance(job, Story):
                self._run(self._describe(job))
            else:
                job.requests = 0
                self._decide(job)
            return job.request_id
        raise HTTPException(409, "该请求已经失效或不能由你重试")

    def _narrate(self, aid: str, subject: str) -> None:
        view = self.engine.view(aid)
        events = view["events"][-6:]
        event_id = events[-1]["id"] if events else subject
        facts = {
            "场景": "暴风雪中的酒馆",
            "段落": subject,
            "亲历": events,
            "结局": view["outcome"],
        }
        if subject == "开场":
            facts["看见的人"] = [actor["name"] for actor in view["actors"]]
        job = Story(aid, event_id, facts)
        self.stories[job.request_id] = job
        self._run(self._describe(job))

    async def _describe(self, job: Story) -> None:
        try:
            text = await agent.narrate(job.facts)
        except agent.ModelError as exc:
            async with self.room.lock:
                job.error = f"个人叙述失败，{exc}"
                self.room.publish()
            return
        async with self.room.lock:
            self.stories.pop(job.request_id)
            self.narrations[job.actor].append({"event_id": job.event_id, "text": text})
            self.room.publish()

    def _schedule(self) -> None:
        """时间表只给出行动机会。任何自动角色都必须由真实模型选择行动。"""
        world = self.engine.world
        for aid in world.actors:
            if (
                aid in self.room.online
                or aid in self.decisions
                or self.engine.busy(aid)
                or not self._can_act(aid)
            ):
                continue
            if world.encounter and world.encounter.current != aid:
                continue
            trigger = world.wake.pop(aid, None)
            if trigger:
                why = trigger.reason
            elif world.encounter:
                why = "轮到本人行动"
            elif aid in self.room.members and world.elapsed >= self.next_choice.get(
                aid, 0
            ):
                why = "根据当前见闻决定下一步"
            else:
                continue
            if not world.encounter and aid in self.room.members:
                self.next_choice[aid] = world.elapsed + 12
            source = trigger.source if trigger else None
            auto_source = source if source not in self.room.online else None
            self._decide(Decision(aid, False, self.engine.turn, why, auto_source))

    def _decide(self, job: Decision) -> None:
        aid = job.actor
        # 单个意图或一次唤醒不能靠不断要求继续，无上限地请求付费模型。
        if job.requests == 8:
            job.stage = "failed"
            job.error = "本次计划已连续请求 8 次，请查看结果后决定是否继续"
            return
        job.requests += 1
        job.stage = "deciding"
        self.decisions[aid] = job
        facts = {
            "人物目标": self.engine.world.actors[aid].goal,
            "本次意图" if job.player else "行动机会": job.instruction,
            "本人视图": self.engine.view(aid),
            "已完成": job.completed.copy(),
        }
        self._run(self._choose(job, facts))

    async def _choose(self, job: Decision, facts: dict) -> None:
        if self.decisions.get(job.actor) is not job:
            return
        try:
            plan = await agent.decide(facts, player=job.player)
            if isinstance(plan, agent.Plan):
                free_only = all(
                    step.kind in {"look", "say", "wait"} for step in plan.actions
                )
                if free_only and job.turn and not job.player:
                    raise agent.ModelError(
                        "本回合只提交了免费行动，需要移动、消耗行动或结束回合"
                    )
                if free_only and plan.more:
                    raise agent.ModelError("只提交了观察、发言或等待，不能自动继续决策")
        except agent.ModelError as exc:
            async with self.room.lock:
                if self.decisions.get(job.actor) is job:
                    job.stage = "failed"
                    role = "意图解析" if job.player else "角色决策"
                    job.error = f"{role}失败，{exc}"
                    self.room.publish()
            return
        async with self.room.lock:
            if self.decisions.get(job.actor) is not job:
                return
            if isinstance(plan, agent.Unsupported):
                self.room.members[job.actor].send(
                    "action_result",
                    {
                        "status": "rejected",
                        "reason": plan.reason,
                        "event_ids": [],
                        "code": "unsupported",
                        "command_id": job.request_id,
                    },
                )
                del self.decisions[job.actor]
            else:
                job.steps = plan.actions
                job.more = plan.more
                job.stage = "acting"
            self.room.publish()

    def _receipt(self, job: Decision, result: dict) -> None:
        aid = job.actor
        if job.player:
            self.room.members[aid].send("action_result", result)
        if result["status"] == "roll_required":
            job.stage = "rolling"
            job.rolling_id = result["command_id"]
            return
        if result["status"] == "rejected" and not job.player:
            job.stage = "failed"
            job.error = "角色决策已失效，可按最新情况重新请求"
            return
        if result["status"] == "rejected" or result.get("success") is False:
            del self.decisions[aid]
            return
        job.completed.append(job.steps.pop(0).model_dump(exclude_none=True))
        job.stage = "acting"
        if not job.steps:
            if (
                job.more
                and self.engine.turn == job.turn
                and self.engine.phase != "finished"
                and self._can_act(aid)
            ):
                self._decide(job)
            else:
                del self.decisions[aid]
                if job.player and self.engine.phase != "finished":
                    self._narrate(aid, "行动结果")

    def _execute(self, job: Decision, now: float) -> bool:
        aid, action = job.actor, job.steps[0]
        command = action.model_dump(exclude_none=True)
        command["command_id"] = _id()
        if self.engine.turn:
            command["turn_id"] = self.engine.turn
        if (
            action.kind == "move"
            and self.engine.phase == "exploring"
            and action.direction
            and set(command) == {"kind", "direction", "command_id"}
        ):
            if now < self.next_step.get(aid, 0):
                return False
            moved = self._walk(aid, action.direction, now)
            result = {"command_id": command["command_id"], "event_ids": []}
            if moved:
                result["status"] = "resolved"
            else:
                result.update(status="rejected", code="blocked", reason="道路已被阻挡")
        else:
            result = self.engine.execute(aid, command)
        # 自动角色可以回应另一个自动角色。回应仍写入见闻，但不再引发第三次模型调用。
        if job.auto_source:
            world = self.engine.world
            for target, trigger in list(world.wake.items()):
                if trigger.source == aid:
                    del world.wake[target]
        self._receipt(job, result)
        self._after_step()
        return True

    def _advance(self, delta: float) -> bool:
        if self.engine.phase != "exploring":
            return False
        players = [aid for aid in self.room.online if self._can_act(aid)]
        if players and all(
            self.engine.busy(aid)
            or (aid in self.decisions and self.decisions[aid].stage == "deciding")
            for aid in players
        ):
            return False
        self.seconds += delta
        whole = int(self.seconds)
        if not whole:
            return False
        self.seconds -= whole
        self.engine.advance(whole)
        self._after_step()
        return True

    def _frame(self, now: float, delta: float) -> bool:
        changed = self._advance(delta)
        if self.engine.phase == "finished":
            return True
        for aid, move in list(self.moving.items()):
            if move.expires <= now:
                del self.moving[aid]
            elif self._walk(aid, move.direction, now):
                changed = True
        for aid, pending in list(self.engine.pending.items()):
            if aid not in self.room.online:
                self.roll(aid, pending.roll_request_id)
                changed = True
        for job in list(self.decisions.values()):
            if self.decisions.get(job.actor) is job and job.stage == "acting":
                changed |= self._execute(job, now)
        if self.engine.phase != "finished":
            self._schedule()
        return changed

    async def _tick(self) -> None:
        last = monotonic()
        while self.room.online and self.engine.phase != "finished":
            await asyncio.sleep(0.1)
            async with self.room.lock:
                now = monotonic()
                if (
                    self.room.online
                    and self.engine.phase != "finished"
                    and self._frame(now, now - last)
                ):
                    self.room.publish()
                last = now
