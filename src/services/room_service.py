"""进程内房间。连接属于成员，成员拥有角色，在线控制权按连接数判定。"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from src.character.creation import build_character_card
from src.schemas.room import EnterRoom

if TYPE_CHECKING:
    from src.services.game import Game


MAX_PLAYERS = 4
_ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@dataclass(eq=False, slots=True)
class Connection:
    """同一个浏览器身份的多个标签各有输入序号和独立写队列。"""

    outbox: asyncio.Queue[dict | None] = field(default_factory=asyncio.Queue)
    seq: int = -1
    last_view: dict | None = None

    def deliver(self, view: dict) -> None:
        """视野、行动与事实都未变时只推坐标。连接建立或视野切换必须发完整状态。"""
        kind = "room_updated" if view["phase"] == "lobby" else "world_view"
        previous, self.last_view = self.last_view, view
        if (
            previous
            and view["phase"] == "exploring"
            and previous["phase"] == "exploring"
        ):
            actors = view["actors"]
            before = previous["actors"]
            if all(
                value == previous[k]
                for k, value in view.items()
                if k not in ("revision", "actors")
            ):
                if actors == before:
                    return
                # 位置帧不能携带生命或状态改变，出入视野时由完整视图替换。
                if len(actors) == len(before) and all(
                    (old | {"x": new["x"], "y": new["y"]}) == new
                    for old, new in zip(before, actors)
                ):
                    kind = "position_frame"
                    view = {
                        "tick": view["revision"],
                        "revision": view["revision"],
                        "seq": self.seq,
                        "positions": [
                            {"id": a["id"], "x": a["x"], "y": a["y"]} for a in actors
                        ],
                    }
        self.outbox.put_nowait({"type": kind, "payload": view})


@dataclass(slots=True)
class RoomMember:
    user_id: str
    display_name: str
    character_card: dict[str, Any]
    goal: str
    access_token: str = field(repr=False)
    is_host: bool
    connections: set[Connection] = field(default_factory=set)

    @property
    def character_id(self) -> str:
        return self.character_card["id"]

    def view(self) -> dict:
        card = self.character_card
        return {
            "user_id": self.user_id,
            "character_id": self.character_id,
            "display_name": self.display_name,
            "is_host": self.is_host,
            "is_online": bool(self.connections),
            "character": {
                key: card[key]
                for key in (
                    "id",
                    "name",
                    "race_id",
                    "race",
                    "class_id",
                    "char_class",
                    "level",
                    "max_hp",
                    "ac",
                    "speed",
                    "color",
                )
            }
            | {"initiative": card["initiative_bonus"]},
        }

    def send(self, kind: str, payload: dict) -> None:
        for link in self.connections:
            link.outbox.put_nowait({"type": kind, "payload": payload})


@dataclass(slots=True)
class GameRoom:
    room_code: str
    members: dict[str, RoomMember] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    revision: int = 0
    game: Game | None = None

    @property
    def phase(self) -> str:
        return self.game.engine.phase if self.game else "lobby"

    @property
    def online(self) -> set[str]:
        return {aid for aid, member in self.members.items() if member.connections}

    def lobby(self) -> dict:
        return {
            "room_code": self.room_code,
            "phase": self.phase,
            "revision": self.revision,
            "max_players": MAX_PLAYERS,
            "members": [m.view() for m in self.members.values()],
        }

    def snapshot(self, member: RoomMember) -> dict:
        payload = self.lobby()
        payload["user_id"] = member.user_id
        if self.game:
            payload.update(self.game.view(member.character_id))
        return payload

    def publish(self) -> None:
        """锁内只产生个人快照。网络发送始终在连接自己的循环中完成。"""
        self.revision += 1
        for member in self.members.values():
            if member.connections:
                payload = self.snapshot(member)
                for link in member.connections:
                    link.deliver(payload)


class RoomService:
    def __init__(self):
        self._rooms: dict[str, GameRoom] = {}

    def require_room(self, code: str) -> GameRoom:
        room = self._rooms.get(code.strip().upper())
        if room is None:
            raise HTTPException(404, "房间不存在或服务已重启")
        return room

    def authenticate(self, code: str, token: str) -> tuple[GameRoom, RoomMember]:
        room = self.require_room(code)
        for member in room.members.values():
            if token.isascii() and secrets.compare_digest(member.access_token, token):
                return room, member
        raise HTTPException(401, "房间身份无效或已过期")

    def create(self, request: EnterRoom) -> dict:
        while True:
            code = "".join(secrets.choice(_ROOM_ALPHABET) for _ in range(6))
            if code not in self._rooms:
                break
        room = GameRoom(code)
        response = self.join(room, request)
        self._rooms[code] = room
        return response

    @staticmethod
    def join(room: GameRoom, request: EnterRoom) -> dict:
        if room.game:
            raise HTTPException(409, "房间已经开局")
        if len(room.members) >= MAX_PLAYERS:
            raise HTTPException(409, "房间人数已满")
        name = request.display_name
        if any(
            m.display_name.casefold() == name.casefold() for m in room.members.values()
        ):
            raise HTTPException(409, "房间内昵称已被使用")
        try:
            card = build_character_card(
                character_id=f"pc_{secrets.token_hex(8)}",
                name=name,
                **request.character.model_dump(exclude={"goal"}),
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        member = RoomMember(
            user_id=f"user_{secrets.token_hex(8)}",
            display_name=name,
            character_card=card,
            goal=request.character.goal,
            access_token=secrets.token_urlsafe(32),
            is_host=not room.members,
        )
        room.members[member.character_id] = member
        room.publish()
        return {
            "access_token": member.access_token,
            "member": member.view(),
            "room": room.lobby(),
        }

    def leave(self, room: GameRoom, member: RoomMember) -> None:
        if room.game:
            raise HTTPException(409, "开局后请使用暂离，席位将为本人保留")
        departing = list(room.members.values()) if member.is_host else [member]
        for person in departing:
            del room.members[person.character_id]
            for link in person.connections:
                link.outbox.put_nowait(None)
            person.connections.clear()
        if member.is_host:
            del self._rooms[room.room_code]
        else:
            room.publish()

    async def shutdown(self) -> None:
        tasks = [
            task
            for room in self._rooms.values()
            if room.game
            for task in room.game.tasks
        ]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._rooms.clear()


room_service = RoomService()
