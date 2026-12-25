"""用真实酒馆和时钟步骤测试多人调度，仅在模型边界控制调用时序。"""

import asyncio
import json
import unittest
from time import monotonic
from unittest.mock import patch

from fastapi import HTTPException

from src.adventures.snow_tavern import SERVER
from src.common.utils.llm_util import ModelRole
from src.dm import agent
from src.schemas.room import Direction, EnterRoom, SendMessage
from src.services.game import Game
from src.services.room_service import Connection, RoomService
from test.test_room_api import _character


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        service = RoomService()
        self.addAsyncCleanup(service.shutdown)
        party = service.create(
            EnterRoom(display_name="甲", character=_character() | {"goal": "保护证人"})
        )
        self.room = service.require_room(party["room"]["room_code"])
        service.join(self.room, EnterRoom(display_name="乙", character=_character()))
        self.a, self.b = self.room.members
        self.room.game = self.game = Game(self.room)
        self.world = self.game.engine.world
        self.links = {a: Connection() for a in self.room.members}
        for aid, link in self.links.items():
            self.room.members[aid].connections.add(link)
        self.enterContext(patch.object(agent, "narrate", return_value="窗外飞雪。"))
        self.enterContext(
            patch.object(agent, "_ask", return_value={"actions": [{"kind": "wait"}]})
        )

    def connect(self, aid, online: bool):
        links = self.room.members[aid].connections
        if online:
            links.add(self.links[aid])
        else:
            links.remove(self.links[aid])
        self.game.connections_changed()

    async def test_locked_step_does_not_hold_room_while_thinking(self):
        responding = asyncio.Event()
        decision = asyncio.Event()

        async def ask(role, _, facts):
            self.assertEqual(role, ModelRole.ACTION_COMPILER)
            self.assertNotIn("刺客", json.dumps(facts, ensure_ascii=False))
            self.assertNotIn("access_token", json.dumps(facts))
            responding.set()
            await decision.wait()
            return {
                "actions": [
                    {"kind": "take", "item_id": "i03", "quantity": 1},
                    {
                        "kind": "give",
                        "item_id": "i03",
                        "quantity": 1,
                        "target_id": self.b,
                    },
                ]
            }

        with patch.object(agent, "_ask", side_effect=ask) as model:
            request = SendMessage(command_id="m1", content="拿酒杯递给乙")
            first = self.game.message(self.a, request)
            self.assertEqual(self.game.message(self.a, request), first)
            await asyncio.wait_for(responding.wait(), 1)
            self.assertTrue(self.game.view(self.a)["thinking"])
            self.assertFalse(self.game.view(self.b)["thinking"])
            self.game.move(
                self.b,
                self.links[self.b],
                Direction(type="move", direction="down", seq=1),
            )
            self.assertEqual(self.world.actors[self.b].pos, (9, 8))
            self.assertTrue(self.game._advance(1.0))
            decision.set()
            await asyncio.sleep(0)
            self.game._frame(monotonic(), 0)
            self.game._frame(monotonic(), 0)
            self.assertEqual(self.world.items["i03"].location, self.a)
            self.assertEqual(model.await_count, 1)
            results = []
            while not self.links[self.a].outbox.empty():
                event = self.links[self.a].outbox.get_nowait()
                if event["type"] == "action_result":
                    results.append(event["payload"]["status"])
            self.assertEqual(results, ["resolved", "rejected"])

    async def test_second_disconnect_cannot_revive_old_choice(self):
        first, second = asyncio.Event(), asyncio.Event()
        count = 0

        async def ask(role, _, facts):
            nonlocal count
            self.assertEqual(role, ModelRole.DM_DECISION)
            self.assertEqual(facts["人物目标"], "保护证人")
            count += 1
            await (first if count == 1 else second).wait()
            return {
                "actions": [
                    {
                        "kind": "give",
                        "item_id": "i07",
                        "quantity": 1,
                        "target_id": self.b,
                    }
                ]
            }

        self.world.items["i07"].location = self.a
        with patch.object(agent, "_ask", side_effect=ask):
            self.connect(self.a, False)
            await asyncio.sleep(0)
            self.connect(self.a, True)
            self.connect(self.a, False)
            await asyncio.sleep(0)
            first.set()
            await asyncio.sleep(0)
            self.game._frame(monotonic(), 0)
            self.assertEqual(self.world.items["i07"].location, self.a)
            second.set()
            await asyncio.sleep(0)
            self.game._frame(monotonic(), 0)
            self.connect(self.a, True)
            self.assertEqual(self.world.items["i07"].location, self.b)
            log = [e["text"] for e in self.game.view(self.a)["events"]]
            self.assertEqual(sum("交给了乙" in line for line in log), 1)
            self.assertIn("重新接管", log[-1])

    async def test_dice_transfer_and_all_offline_freeze(self):
        action = {"kind": "search", "target_id": "i03", "command_id": "search1"}
        result = self.game.act(self.a, action)
        self.assertEqual(result["status"], "roll_required")
        rid = self.game.view(self.a)["roll"]["roll_request_id"]
        self.assertIsNone(self.game.view(self.b)["roll"])
        self.assertEqual(self.game.roll(self.b, rid)["status"], "rejected")
        with patch.object(agent, "_ask", return_value={"actions": [{"kind": "wait"}]}):
            self.connect(self.a, False)
            self.connect(self.b, False)
            self.assertFalse(self.room.online)
            self.assertFalse(self.game.decisions)
            self.assertIsNone(self.game.ticker)
            self.connect(self.b, True)
            self.game._frame(monotonic(), 0)
            self.connect(self.a, True)
            self.assertIsNone(self.game.view(self.a)["roll"])
            before = self.game.view(self.a)["events"]
            old = self.game.roll(self.a, rid)
            self.assertEqual(old["dice"]["roll_request_id"], rid)
            self.assertEqual(before, self.game.view(self.a)["events"])

    async def test_model_error_must_be_retried_by_owner_without_spending(self):
        command = SendMessage(command_id="m1", content="把酒杯收起来")
        with patch.object(
            agent,
            "_ask",
            side_effect=[
                {"actions": [{"kind": "take", "item_id": "i03", "damage": 10}]},
                {"actions": [{"kind": "take", "item_id": "i03", "quantity": 1}]},
            ],
        ):
            rid = self.game.message(self.a, command)
            await asyncio.sleep(0)
            self.assertEqual(self.game.view(self.b)["ai_errors"], [])
            self.assertEqual(self.game.view(self.a)["ai_errors"][0]["request_id"], rid)
            self.assertEqual(self.world.items["i03"].location, (8, 6))
            with self.assertRaises(HTTPException):
                self.game.retry(self.b, rid)
            self.game.retry(self.a, rid)
            await asyncio.sleep(0)
            self.game._frame(monotonic(), 0)
            self.assertEqual(self.game.view(self.a)["ai_errors"], [])
            self.assertEqual(self.world.items["i03"].location, self.a)

    async def test_interrupted_npc_does_not_retry_or_reveal_its_plan(self):
        self.world.notify(SERVER, "准备酒水")
        with patch.object(
            agent,
            "_ask",
            side_effect=[
                {"actions": [{"kind": "take", "item_id": "i03", "quantity": 1}]},
                {"actions": [{"kind": "wait"}]},
            ],
        ) as model:
            self.game._schedule()
            await asyncio.sleep(0)
            self.game.act(
                self.a,
                {"kind": "take", "item_id": "i03", "quantity": 1, "command_id": "抢杯"},
            )
            for _ in range(3):
                self.game._frame(monotonic(), 0)
                await asyncio.sleep(0)
            self.assertEqual(model.await_count, 1)
            error = self.game.view(self.b)["ai_errors"][0]
            self.assertNotIn("刺客", error["message"])
            self.game.retry(self.b, error["request_id"])
            await asyncio.sleep(0)
            self.game._frame(monotonic(), 0)
            self.assertEqual(model.await_count, 2)
            self.assertEqual(self.game.view(self.a)["ai_errors"], [])

    async def test_clock_when_only_online_player_is_down_and_when_busy(self):
        self.connect(self.b, False)
        self.game.act(
            self.a, {"kind": "search", "target_id": "i03", "command_id": "s1"}
        )
        self.assertFalse(self.game._advance(2))
        self.world.actors[self.a].card.take_damage(100)
        self.assertTrue(self.game._advance(2))
        self.assertEqual(self.world.elapsed, 2)

    async def test_finish_drops_queued_choice(self):
        with patch.object(
            agent,
            "_ask",
            return_value={
                "actions": [{"kind": "take", "item_id": "i03", "quantity": 1}]
            },
        ):
            self.game.message(self.a, SendMessage(command_id="m1", content="拿杯"))
            await asyncio.sleep(0)
            self.game._frame(monotonic(), 720)
            self.assertEqual(self.room.phase, "finished")
            self.assertFalse(self.game.decisions)
            self.assertEqual(self.world.items["i03"].location, (8, 6))

    async def test_automatic_reply_cannot_start_an_endless_chat(self):
        from src.adventures.snow_tavern import MERCHANT

        self.world.notify(SERVER, "开口交谈")
        with patch.object(
            agent,
            "_ask",
            side_effect=[
                {
                    "actions": [
                        {"kind": "say", "target_id": MERCHANT, "text": "杯子还要吗？"}
                    ]
                },
                {"actions": [{"kind": "say", "target_id": SERVER, "text": "不用了。"}]},
            ],
        ) as model:
            for _ in range(6):
                self.game._frame(monotonic(), 0)
                await asyncio.sleep(0)
            self.assertEqual(model.await_count, 2)
            self.assertNotIn(SERVER, self.world.wake)
            self.assertTrue(
                any("不用了" in e["text"] for e in self.world.actors[SERVER].events)
            )
            self.world.notify(SERVER, "撤离的时机")
            self.world.notify(SERVER, "又有人说话了", MERCHANT)
            self.assertEqual(self.world.wake[SERVER].reason, "撤离的时机")
            self.assertIsNone(self.world.wake[SERVER].source)

    async def test_free_combat_decision_stops_on_same_turn_until_explicit_retry(self):
        self.world.actors[SERVER].pos = (8, 8)
        self.world.actors[SERVER].card.initiative_bonus = 100
        attack = next(
            a.copy()
            for a in self.game.view(self.a)["actions"]
            if a["kind"] == "attack" and a["target_id"] == SERVER
        )
        del attack["label"]
        self.game.act(self.a, attack | {"command_id": "battle"})
        self.assertEqual(self.world.encounter.current, SERVER)
        turn = self.game.engine.turn
        with patch.object(
            agent,
            "_ask",
            side_effect=[
                {"actions": [{"kind": "look"}]},
                {"actions": [{"kind": "end_turn"}]},
            ],
        ) as model:
            for _ in range(4):
                self.game._frame(monotonic(), 0)
                await asyncio.sleep(0)
            self.assertEqual(model.await_count, 1)
            self.assertEqual(turn, self.game.engine.turn)
            err = self.game.view(self.a)["ai_errors"][0]
            self.assertIn("免费行动", err["message"])
            self.game.retry(self.a, err["request_id"])
            await asyncio.sleep(0)
            self.game._frame(monotonic(), 0)
            self.assertNotEqual(turn, self.game.engine.turn)

    async def test_only_motion_is_compact_and_reconnect_is_full(self):
        self.world.actors[self.b].pos = (5, 9)
        link = self.links[self.a]
        self.room.publish()
        first = link.outbox.get_nowait()
        self.assertEqual(first["type"], "world_view")
        self.assertTrue(self.game.engine.move(self.b, "down"))
        self.room.publish()
        motion = link.outbox.get_nowait()
        self.assertEqual(motion["type"], "position_frame")
        self.assertNotIn("card", motion["payload"])
        self.assertIn({"id": self.b, "x": 5, "y": 10}, motion["payload"]["positions"])
        self.world.actors[self.b].card.take_damage(1)
        self.room.publish()
        self.assertEqual(link.outbox.get_nowait()["type"], "world_view")
        self.world.actors[self.b].pos = (19, 11)
        self.room.publish()
        update = link.outbox.get_nowait()
        self.assertEqual(update["type"], "world_view")
        self.assertNotIn(self.b, [a["id"] for a in update["payload"]["actors"]])
        self.assertTrue(self.game.engine.move(self.b, "right"))
        self.room.publish()
        self.assertTrue(link.outbox.empty())
        new = Connection()
        self.room.members[self.a].connections.add(new)
        self.room.publish()
        self.assertEqual(new.outbox.get_nowait()["type"], "world_view")
