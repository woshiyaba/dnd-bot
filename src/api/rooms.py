"""多人大厅和需要玩家身份的离散操作。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from src.api.dependencies import require_room_member
from src.character.creation import character_creation_catalog
from src.schemas.room import Command, EnterRoom, Retry, Roll, SendMessage
from src.services.game import Game
from src.services.room_service import GameRoom, RoomMember, room_service

router = APIRouter(prefix="/api/rooms", tags=["rooms"])
Identity = Annotated[tuple[GameRoom, RoomMember], Depends(require_room_member)]


@router.post("", status_code=201)
async def create_room(request: EnterRoom) -> dict:
    return room_service.create(request)


@router.get("/character-options")
async def get_character_options() -> dict:
    return character_creation_catalog()


@router.get("/{room_code}/lobby")
async def get_lobby(room_code: str) -> dict:
    return room_service.require_room(room_code).lobby()


@router.post("/{room_code}/join")
async def join_room(room_code: str, request: EnterRoom) -> dict:
    room = room_service.require_room(room_code)
    async with room.lock:
        return room_service.join(room, request)


@router.post("/{room_code}/leave", status_code=204)
async def leave_room(identity: Identity) -> None:
    room, member = identity
    async with room.lock:
        room_service.leave(room, member)


@router.get("/{room_code}")
async def get_room(identity: Identity) -> dict:
    room, member = identity
    return room.snapshot(member)


@router.post("/{room_code}/start")
async def start_room(identity: Identity) -> dict:
    room, member = identity
    async with room.lock:
        if not member.is_host:
            raise HTTPException(403, "只有房主可以开局")
        if room.game:
            raise HTTPException(409, "房间已经开局")
        try:
            game = Game(room)
        except ValueError as exc:
            raise HTTPException(500, f"酒馆初始化失败，{exc}") from exc
        room.game = game
        game.connections_changed()
        room.publish()
        return room.snapshot(member)


def _controlled(
    identity: tuple[GameRoom, RoomMember], *, allow_ending: bool = False
) -> tuple[Game, str]:
    room, member = identity
    if not room.game or (room.phase == "finished" and not allow_ending):
        raise HTTPException(409, "还未开局或冒险已结束")
    if not member.connections:
        raise HTTPException(403, "请先重连并收回角色控制权")
    return room.game, member.character_id


@router.post("/{room_code}/actions")
async def act(request: Command, identity: Identity) -> dict:
    async with identity[0].lock:
        game, aid = _controlled(identity)
        result = game.act(aid, request.model_dump(exclude_none=True))
        return result | {"revision": game.room.revision}


@router.post("/{room_code}/interactions/roll")
async def roll(request: Roll, identity: Identity) -> dict:
    async with identity[0].lock:
        game, aid = _controlled(identity)
        result = game.roll(aid, request.roll_request_id)
        return result | {"revision": game.room.revision}


@router.post("/{room_code}/messages", status_code=202)
async def message(request: SendMessage, identity: Identity) -> dict:
    async with identity[0].lock:
        game, aid = _controlled(identity)
        return {"request_id": game.message(aid, request)}


@router.post("/{room_code}/retry", status_code=202)
async def retry(request: Retry, identity: Identity) -> dict:
    async with identity[0].lock:
        game, aid = _controlled(identity, allow_ending=True)
        request_id = game.retry(aid, request.request_id)
        game.room.publish()
        return {"request_id": request_id}
