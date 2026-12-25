"""匿名多人房间与玩家自建角色接口的无模型合约测试。"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.api.websocket import router as socket_router
from src.app import app
from src.common.utils.llm_util import LLMConfigurationError, ModelRole
from src.dm import agent
from src.services.room_service import room_service


def _character(class_id: str = "fighter", race_id: str = "human") -> dict:
    return {
        "race_id": race_id,
        "class_id": class_id,
        "base_abilities": {
            "strength": 15,
            "dexterity": 14,
            "constitution": 15,
            "intelligence": 8,
            "wisdom": 10,
            "charisma": 8,
        },
        "racial_bonus_choices": [],
    }


class RoomApiTests(unittest.TestCase):
    """验证创建、加入、自建角色和房主身份边界。"""

    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_create_and_join_room_with_same_class(self):
        created = self.client.post(
            "/api/rooms",
            json={"display_name": "甲", "character": _character()},
        )
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        room_code = body["room"]["room_code"]
        self.assertEqual(len(room_code), 6)
        self.assertTrue(body["access_token"])
        self.assertTrue(body["member"]["is_host"])
        self.assertEqual(body["member"]["character"]["char_class"], "战士")

        joined = self.client.post(
            f"/api/rooms/{room_code}/join",
            json={"display_name": "乙", "character": _character()},
        )
        self.assertEqual(joined.status_code, 200, joined.text)
        members = joined.json()["room"]["members"]
        self.assertEqual(len(members), 2)
        self.assertNotEqual(members[0]["character_id"], members[1]["character_id"])

    def test_duplicate_name_is_rejected_but_class_is_not_reserved(self):
        created = self.client.post(
            "/api/rooms",
            json={"display_name": "甲", "character": _character()},
        ).json()
        room_code = created["room"]["room_code"]
        duplicate_name = self.client.post(
            f"/api/rooms/{room_code}/join",
            json={"display_name": "甲", "character": _character("paladin")},
        )
        self.assertEqual(duplicate_name.status_code, 409)

    def test_invalid_point_buy_is_rejected(self):
        character = _character()
        character["base_abilities"]["wisdom"] = 9
        response = self.client.post(
            "/api/rooms",
            json={"display_name": "甲", "character": character},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("27", response.json()["detail"])

    def test_room_session_requires_bearer_token(self):
        created = self.client.post(
            "/api/rooms",
            json={"display_name": "甲", "character": _character()},
        ).json()
        response = self.client.get(f"/api/rooms/{created['room']['room_code']}")
        self.assertEqual(response.status_code, 401)

    def test_unknown_campaign_is_rejected(self):
        response = self.client.post(
            "/api/rooms",
            json={
                "display_name": "甲",
                "character": _character(),
                "campaign_id": "missing_campaign",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_character_creation_catalog_has_six_races_and_five_classes(self):
        response = self.client.get("/api/rooms/character-options")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body["races"]), 6)
        self.assertEqual(len(body["classes"]), 5)
        self.assertEqual(body["point_buy"]["budget"], 27)

    def _party(self):
        owner = self.client.post(
            "/api/rooms", json={"display_name": "甲", "character": _character()}
        ).json()
        url = f"/api/rooms/{owner['room']['room_code']}"
        guest = self.client.post(
            f"{url}/join", json={"display_name": "乙", "character": _character()}
        ).json()
        return url, owner, guest

    def test_four_seats_identity_and_public_view(self):
        url, owner, guest = self._party()
        for name, status in [("丙", 200), ("丁", 200), ("戊", 409)]:
            response = self.client.post(
                f"{url}/join", json={"display_name": name, "character": _character()}
            )
            self.assertEqual(response.status_code, status)
        public = self.client.get(f"{url}/lobby")
        self.assertEqual(len(public.json()["members"]), 4)
        for secret in [
            owner["access_token"],
            guest["access_token"],
            "inventory",
            "base_abilities",
        ]:
            self.assertNotIn(secret, public.text)
        self.assertEqual(
            self.client.get(url, headers={"Authorization": "Bearer test"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                f"{url}/start",
                headers={"Authorization": "Bearer " + guest["access_token"]},
            ).status_code,
            403,
        )

    def test_leave_revokes_seat_and_host_closes_lobby(self):
        url, owner, guest = self._party()
        for who, code in [(guest, 401), (owner, 404)]:
            auth = {"Authorization": "Bearer " + who["access_token"]}
            response = self.client.post(f"{url}/leave", headers=auth)
            self.assertLess(response.status_code, 300)
            self.assertEqual(self.client.get(url, headers=auth).status_code, code)

    def test_removed_routes_are_not_registered(self):
        paths = set(app.openapi()["paths"]) | {
            route.path for route in socket_router.routes
        }
        self.assertIn("/ws/rooms/{room_code}", paths)
        self.assertIn("/api/rooms/{room_code}/actions", paths)
        self.assertFalse(paths & {"/invoke", "/ws/{user_id}"})
        self.assertFalse(any(path.startswith("/api/stories") for path in paths))

    @contextmanager
    def _connect(self, member):
        code = member["room"]["room_code"]
        with self.client.websocket_connect(f"/ws/rooms/{code}") as ws:
            ws.send_json({"type": "auth", "token": member["access_token"]})
            yield ws, ws.receive_json()

    def test_first_frame_auth_required_before_world_or_control(self):
        url, owner, guest = self._party()
        code = owner["room"]["room_code"]
        with self.client.websocket_connect(f"/ws/rooms/{code}") as ws:
            ws.send_json({"type": "ping"})
            with self.assertRaises(WebSocketDisconnect) as close:
                ws.receive_json()
            self.assertEqual(close.exception.code, 4401)
        with self.client.websocket_connect(f"/ws/rooms/{code}") as ws:
            ws.send_json({"type": "auth", "token": "wrong"})
            with self.assertRaises(WebSocketDisconnect) as close:
                ws.receive_json()
            self.assertEqual(close.exception.code, 4401)
        self.assertFalse(
            any(
                m["is_online"]
                for m in self.client.get(url + "/lobby").json()["members"]
            )
        )
        with self._connect(guest) as (ws, first):
            self.assertNotIn(owner["access_token"], str(first))
            self.assertNotIn(guest["access_token"], str(first))
            ws.send_json({"type": "auth", "token": owner["access_token"]})
            with self.assertRaises(WebSocketDisconnect) as close:
                ws.receive_json()
            self.assertEqual(close.exception.code, 4400)

    def test_double_tab_movement_and_owner_authorization(self):
        def model(role, *_):
            if role == ModelRole.DM_NARRATION:
                return {"text": "雪落下来。"}
            return {"actions": [{"kind": "wait"}]}

        url, owner, guest = self._party()
        auth = {"Authorization": "Bearer " + owner["access_token"]}
        private = lambda: self.client.get(url, headers=auth).json()
        with (
            patch.object(agent, "_ask", side_effect=model),
            self._connect(guest),
        ):
            with self._connect(owner) as (primary, first):
                self.assertEqual(first["type"], "room_updated")
                opened = self.client.post(url + "/start", headers=auth).json()
                self.assertEqual(opened["phase"], "exploring")
                with self._connect(owner) as (_, second):
                    self.assertEqual(second["type"], "world_view")
                self.assertTrue(private()["members"][0]["is_online"])
                self.assertFalse(any("托管" in e["text"] for e in private()["events"]))
                primary.send_json({"type": "move", "direction": "down", "seq": 3})
                primary.send_json({"type": "move", "direction": "stop", "seq": 4})
                primary.send_json({"type": "move", "direction": "down", "seq": 2})
                self.assertEqual(private()["actors"][0]["y"], 8)
                forged = {
                    "command_id": "one",
                    "kind": "look",
                    "actor_id": guest["member"]["character_id"],
                }
                self.assertEqual(
                    self.client.post(
                        url + "/actions", json=forged, headers=auth
                    ).status_code,
                    422,
                )
            self.assertFalse(private()["members"][0]["is_online"])
            look = {"command_id": "one", "kind": "look"}
            self.assertEqual(
                self.client.post(url + "/actions", json=look, headers=auth).status_code,
                403,
            )
            with self._connect(owner) as (primary, first):
                view = first["payload"]
                self.assertTrue(any("重新接管" in e["text"] for e in view["events"]))
                self.assertEqual(
                    self.client.post(url + "/actions", json=look, headers=auth).json()[
                        "status"
                    ],
                    "resolved",
                )
                duplicate = {"command_id": "one", "content": "环顾四周"}
                self.assertEqual(
                    self.client.post(
                        url + "/messages", json=duplicate, headers=auth
                    ).status_code,
                    409,
                )

    def test_setup_failure_does_not_claim_a_game_and_narration_is_retryable(self):
        url, owner, guest = self._party()
        code = owner["room"]["room_code"]
        auth = {"Authorization": "Bearer " + owner["access_token"]}
        room = room_service.require_room(code)
        card = room.members[guest["member"]["character_id"]].character_card
        initial = card["id"]
        card["id"] = owner["member"]["character_id"]
        self.assertEqual(
            self.client.post(url + "/start", headers=auth).status_code, 500
        )
        self.assertEqual(self.client.get(url + "/lobby").json()["phase"], "lobby")
        card["id"] = initial
        with (
            patch.object(
                agent,
                "get_model_name",
                side_effect=LLMConfigurationError("缺少服务配置"),
            ),
            self._connect(owner),
        ):
            opened = self.client.post(url + "/start", headers=auth).json()
            self.assertEqual(opened["phase"], "exploring")
            snapshot = self.client.get(url, headers=auth).json()
            err = next(e for e in snapshot["ai_errors"] if "个人叙述" in e["message"])
            self.assertIn("缺少服务配置", err["message"])
            self.assertEqual(
                self.client.post(url + "/start", headers=auth).status_code, 409
            )
            take = self.client.post(
                url + "/actions",
                headers=auth,
                json={
                    "kind": "take",
                    "command_id": "c1",
                    "item_id": "i03",
                    "quantity": 1,
                },
            )
            self.assertEqual(take.json()["status"], "resolved")
            with patch.object(agent, "_ask", return_value={"text": "雪落下来。"}):
                self.assertEqual(
                    self.client.post(
                        url + "/retry",
                        headers=auth,
                        json={"request_id": err["request_id"]},
                    ).status_code,
                    202,
                )
                after = self.client.get(url, headers=auth).json()
            self.assertEqual(after["narrations"][-1]["text"], "雪落下来。")
            self.assertEqual(sum(i["id"] == "i03" for i in after["inventory"]), 1)
