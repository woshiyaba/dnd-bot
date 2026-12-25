"""显式运行真实模型验收。每个用例独立建房，不连接正在游戏的房间。"""

import asyncio
import unittest
from time import monotonic

from src.adventures.snow_tavern import MERCHANT, SERVER
from src.common.utils.llm_util import LLMConfigurationError, initialize_model_registry
from src.schemas.room import EnterRoom, SendMessage
from src.services.game import Game
from src.services.room_service import Connection, RoomService
from test.test_room_api import _character


class LiveTavern(unittest.IsolatedAsyncioTestCase):
    def open_room(self, *, companion=False):
        service = RoomService()
        self.addAsyncCleanup(service.shutdown)
        data = service.create(EnterRoom(display_name="霜羽", character=_character()))
        room = service.require_room(data["room"]["room_code"])
        if companion:
            service.join(room, EnterRoom(display_name="蓝鸦", character=_character()))
        self.aid = next(iter(room.members))
        for member in room.members.values():
            member.connections.add(Connection())
        self.game = room.game = Game(room)
        self.world = self.game.engine.world
        self.spawn = {aid: a.pos for aid, a in self.world.actors.items()}
        self.started = monotonic()

    async def drive(self, done):
        """按真实调度处理行动和掷骰，冻结探索秒数，避免额外触发剧本。"""
        async with asyncio.timeout(160):
            while True:
                self.game._frame(monotonic(), 0)
                for job in [*self.game.decisions.values(), *self.game.stories.values()]:
                    if job.error:
                        self.fail(job.error)
                if done():
                    break
                await asyncio.sleep(0.1)
        print(f"\n{self._testMethodName} 耗时 {monotonic() - self.started:.2f} 秒")
        print("银杯归属或位置", self.world.items["i03"].location)
        for event in self.world.actors[self.aid].events:
            print(event["id"], event["text"])

    def resolved(self, actor, kind=None):
        if kind is None and self.world.actors[actor].pos != self.spawn[actor]:
            return True  # 探索移动只同步坐标，不生成离散回执。
        return any(
            aid == actor
            and result["status"] == "resolved"
            and (kind is None or cmd["kind"] == kind)
            for (aid, _), (cmd, result) in self.game.engine.receipts.items()
        )

    async def test_intervene(self):
        self.open_room()
        self.game.message(
            self.aid,
            SendMessage(
                command_id="warn",
                content="先拿起正北紧挨我的银杯，再对商人说「酒可能有问题，别喝！」。只做这两步。",
            ),
        )
        await self.drive(lambda: not self.game.decisions and not self.game.stories)
        self.assertEqual(self.world.items["i03"].location, self.aid)
        self.assertTrue(self.resolved(self.aid, "say"))
        self.assertTrue(self.resolved(MERCHANT))
        self.assertTrue(self.game.narrations[self.aid])
        print("个人叙述", self.game.narrations[self.aid][-1]["text"])

    async def test_combat(self):
        self.open_room()
        for direction in ("left", "up", "up"):
            self.assertTrue(self.game.engine.move(self.aid, direction))
        self.game.message(
            self.aid,
            SendMessage(
                command_id="fight",
                content="立即用手中的近战武器攻击身旁的侍者，发起战斗。",
            ),
        )

        def npc_acted():
            fight = self.world.encounter
            if not fight:
                return not self.game.decisions
            if fight.current == self.aid and fight.round == 1:
                self.game.act(
                    self.aid,
                    {
                        "kind": "end_turn",
                        "command_id": "pass",
                        "turn_id": fight.turn_id,
                    },
                )
            return any(self.resolved(aid) for aid in fight.order if aid != self.aid)

        await self.drive(npc_acted)
        self.assertTrue(self.resolved(self.aid, "attack"))
        self.assertTrue(
            any(self.resolved(aid) for aid in self.world.actors if aid != self.aid)
        )
        print("侍者生命", self.world.actors[SERVER].card.current_hp)

    async def test_takeover(self):
        self.open_room(companion=True)
        room = self.game.room
        ally = next(a for a in room.members if a != self.aid)
        room.members[ally].connections.clear()
        await self.drive(lambda: ally not in self.game.decisions)
        self.assertTrue(self.resolved(ally))
        print("托管角色", [event["text"] for event in self.world.actors[ally].events])


if __name__ == "__main__":
    try:
        initialize_model_registry()
    except LLMConfigurationError as exc:
        raise SystemExit(f"没有发起模型请求，请配置 .env。{exc}") from exc
    unittest.main(verbosity=2)
