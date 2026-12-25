"""首帧认证后仅收方向和心跳，个人视图由该连接的独立发送任务交付。"""

import asyncio
import json

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from src.schemas.room import Direction, SocketAuth
from src.services.room_service import Connection, GameRoom, RoomMember, room_service

router = APIRouter(tags=["websocket"])


async def _send(socket: WebSocket, link: Connection) -> None:
    while True:
        event = await link.outbox.get()
        if event is None:
            await socket.close(code=4404, reason="已离开大厅")
            return
        async with asyncio.timeout(10):
            await socket.send_json(event)


async def _receive(
    socket: WebSocket, room: GameRoom, member: RoomMember, link: Connection
) -> None:
    while True:
        async with asyncio.timeout(35):
            message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            return
        data = json.loads(message.get("text", ""))
        if data == {"type": "ping"}:
            continue
        frame = Direction.model_validate(data)
        async with room.lock:
            if room.game and link in member.connections:
                room.game.move(member.character_id, link, frame)


@router.websocket("/ws/rooms/{room_code}")
async def room_websocket(websocket: WebSocket, room_code: str) -> None:
    # 凭据只走首帧，避免出现在握手 URL 及访问日志中。
    await websocket.accept()
    try:
        async with asyncio.timeout(10):
            first = await websocket.receive()
        if first["type"] == "websocket.disconnect":
            return
        auth = SocketAuth.model_validate_json(first.get("text", ""))
        room, member = room_service.authenticate(room_code, auth.token)
    except (TimeoutError, ValidationError):
        await websocket.close(code=4401, reason="请先提交房间身份")
        return
    except HTTPException as exc:
        await websocket.close(
            code=4404 if exc.status_code == 404 else 4401, reason=exc.detail
        )
        return
    link = Connection()
    async with room.lock:
        valid = member.character_id in room.members
        if valid:
            member.connections.add(link)
            if room.game:
                room.game.connections_changed()
            room.publish()
    if not valid:
        await websocket.close(code=4404, reason="已离开大厅")
        return
    reader = asyncio.create_task(_receive(websocket, room, member, link))
    writer = asyncio.create_task(_send(websocket, link))
    try:
        done, _ = await asyncio.wait(
            (reader, writer), return_when=asyncio.FIRST_COMPLETED
        )
        for task in done:
            task.result()
    except (WebSocketDisconnect, OSError):
        pass
    except TimeoutError:
        await websocket.close(code=4408, reason="连接超时")
    except (json.JSONDecodeError, ValidationError):
        await websocket.close(code=4400, reason="方向或心跳格式错误")
    finally:
        reader.cancel()
        writer.cancel()
        async with room.lock:
            if link in member.connections:
                member.connections.remove(link)
                if room.game:
                    room.game.connections_changed()
                room.publish()
        await asyncio.wait({reader, writer})
