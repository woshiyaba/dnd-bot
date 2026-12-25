"""房间内唯一的世界、物件和见闻记录。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from src.combat.dice import Dice
from src.model.combatant import Character

if TYPE_CHECKING:
    from src.combat.encounter import Encounter

Pos = tuple[int, int]
Ending = Literal["party_down", "merchant_harmed", "merchant_saved", "culprit_free"]


@dataclass(slots=True)
class Actor:
    card: Character
    pos: Pos | None  # None 表示已撤离
    goal: str
    restrained: bool = False
    poison_at: int | None = None
    events: list[dict] = field(default_factory=list)
    known: set[str] = field(default_factory=set)
    evidence: list[str] = field(default_factory=list)
    taken: set[str] = field(default_factory=set)
    persuaded_by: set[str] = field(default_factory=set)

    @property
    def id(self) -> str:
        return self.card.id


@dataclass(slots=True)
class Item:
    id: str
    name: str
    kind: Literal["cup", "jug", "potion", "vial", "antidote"]
    location: Pos | str  # 格子或持有者 ID，转交只更新这一处
    quantity: int = 1
    liquid: Literal["wine", "tainted"] | None = None


@dataclass(slots=True)
class Prop:
    id: str
    name: str
    kind: str
    pos: Pos
    description: str
    open: bool = False

    @property
    def door(self) -> bool:
        return self.kind in {"door", "exit"}


@dataclass(frozen=True, slots=True)
class Opportunity:
    reason: str
    source: str | None = None  # 由具体人物互动触发时记录发起者


@dataclass(slots=True)
class World:
    tiles: tuple[str, ...]
    props: dict[str, Prop]
    actors: dict[str, Actor]
    items: dict[str, Item]
    dice: Dice
    elapsed: int = 0
    encounter: Encounter | None = None
    outcome: Ending | None = None
    wake: dict[str, Opportunity] = field(default_factory=dict)
    endings: dict[str, str] = field(default_factory=dict)
    serial: int = 0

    def notify(self, aid: str, reason: str, source: str | None = None) -> None:
        """时刻、说服结果和中毒优先于可由见闻还原的日常对话。"""
        if source is not None and aid in self.wake and self.wake[aid].source is None:
            return
        self.wake[aid] = Opportunity(reason, source)

    def next_id(self, prefix: str) -> str:
        self.serial += 1
        return f"{prefix}{self.serial}"

    def record(self, actor_id: str, text: str) -> None:
        actor = self.actors[actor_id]
        # 个人序号不暴露隔壁房间发生了多少事。
        actor.events.append(
            {"id": f"e{len(actor.events)+1}", "text": text, "elapsed": self.elapsed}
        )

    def emit(
        self,
        actor_id: str,
        text: str,
        *,
        target_id: str | None = None,
        sound: str = "",
        radius: int = 0,
    ) -> None:
        from src.world.spatial import audible, visible, bearing

        source = self.actors[actor_id].pos
        for observer in self.actors.values():
            if observer.id in (actor_id, target_id) or (
                visible(self, observer.id, actor_id)
                and (target_id is None or visible(self, observer.id, target_id))
            ):
                self.record(observer.id, text)
            elif sound and audible(self, observer.pos, source, radius):
                self.record(observer.id, f"{bearing(observer.pos,source)}传来{sound}。")
