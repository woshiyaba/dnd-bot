"""同图行动、见闻、检定恢复和酒馆结局的离线回归。"""

import json
import unittest
from itertools import count

from src.adventures.snow_tavern import MERCHANT, SERVER, KEEPER
from src.character.creation import build_character_card
from src.world.engine import WorldEngine


def room(*ids, seed=5):
    return WorldEngine(
        [
            build_character_card(
                character_id=aid,
                name=aid,
                race_id="human",
                class_id="fighter",
                base_abilities={
                    "strength": 15,
                    "constitution": 15,
                    "dexterity": 14,
                    "wisdom": 10,
                    "intelligence": 8,
                    "charisma": 8,
                },
            )
            for aid in ids
        ],
        {},
        seed=seed,
    )


class TabletopPlayTests(unittest.TestCase):
    def setUp(self):
        self.seq = count()
        self.e = room("甲", "乙")
        self.w = self.e.world

    def act(self, aid, kind, **args):
        command = dict(kind=kind, command_id=str(next(self.seq)), **args)
        if self.e.turn:
            command["turn_id"] = self.e.turn
        return self.e.execute(aid, command)

    def ok(self, aid, kind, **args):
        result = self.act(aid, kind, **args)
        self.assertEqual(result["status"], "resolved", result)
        return result

    def roll(self, aid):
        return self.e.roll(aid, self.e.view(aid)["roll"]["roll_request_id"])

    def test_separate_worlds_and_command_content(self):
        other = room("甲")
        cmd = {"command_id": "grab", "kind": "take", "item_id": "i03", "quantity": 1}
        receipt = self.e.execute("甲", cmd)
        self.assertEqual(self.w.items["i03"].location, "甲")
        self.assertEqual(other.world.items["i03"].location, (8, 6))
        self.assertEqual(self.e.execute("甲", cmd), receipt)
        self.assertEqual(
            self.e.execute("甲", cmd | {"quantity": 2})["code"], "id_conflict"
        )
        self.assertEqual(self.e.execute(SERVER, cmd)["code"], "target_taken")
        self.assertEqual(
            self.act(SERVER, "give", item_id="i03", quantity=1, target_id=MERCHANT)[
                "status"
            ],
            "rejected",
        )
        self.assertFalse(
            any(i["id"] == "i03" for i in self.e.view(MERCHANT)["inventory"])
        )
        self.assertEqual(
            self.act(MERCHANT, "drink", item_id="i03")["status"], "rejected"
        )

    def test_different_eyes_hidden_bottle_and_actual_drinker(self):
        self.w.actors[MERCHANT].pos = (16, 4)
        self.ok(SERVER, "pour", item_id="i06", target_id="i03")
        self.assertNotIn("i06", self.w.items)
        self.assertIn("含银霜剂", self.e.view("甲")["items"][0]["description"])
        self.w.actors[MERCHANT].pos = (10, 6)
        hidden = json.dumps(self.e.view(MERCHANT), ensure_ascii=False)
        for secret in ("银霜剂", "刺客", "tainted", "i06"):
            self.assertNotIn(secret, hidden)
        self.ok("甲", "take", item_id="i03", quantity=1)
        self.ok("甲", "give", item_id="i03", quantity=1, target_id="乙")
        self.assertIsNone(self.w.actors["乙"].poison_at)
        self.ok("乙", "drink", item_id="i03")
        self.assertEqual(self.w.actors["乙"].poison_at, 60)
        self.assertIsNone(self.w.actors[MERCHANT].poison_at)
        self.e.advance(59)
        self.assertTrue(self.w.actors["乙"].card.is_alive)
        self.e.advance(1)
        self.assertFalse(self.w.actors["乙"].card.is_alive)
        self.assertEqual(self.e.phase, "exploring")

    def test_pour_can_be_heard_without_seeing_ingredient(self):
        self.w.actors[MERCHANT].pos = (16, 3)
        self.w.props["p1"].open = True
        self.w.actors[SERVER].pos = (13, 4)
        self.w.items["i03"].location = SERVER
        self.ok(SERVER, "pour", item_id="i06", target_id="i03")
        heard = self.e.view(MERCHANT)["events"][-1]["text"]
        self.assertIn("倒酒声", heard)
        self.assertNotIn("银霜", heard)
        self.assertNotIn("i03", self.w.actors[MERCHANT].known)

    def test_opening_a_door_does_not_retroactively_reveal_events(self):
        self.w.actors["甲"].pos = (14, 4)
        self.w.actors["乙"].pos = (16, 4)
        self.assertFalse(self.e.move("甲", "right"))
        self.assertNotIn("乙", [a["id"] for a in self.e.view("甲")["actors"]])
        self.w.emit("乙", "你没看到的动作")
        self.ok("甲", "open", target_id="p1")
        self.assertTrue(self.e.move("甲", "right"))
        self.assertEqual(self.act("乙", "close", target_id="p1")["status"], "rejected")
        self.assertNotIn("你没看到", str(self.e.view("甲")))
        self.assertIn("乙", [a["id"] for a in self.e.view("甲")["actors"]])

    def test_same_roll_is_consumed_once_and_heals_down_character(self):
        target = self.w.actors["乙"].card
        target.take_damage(target.max_hp)
        self.assertEqual(
            self.act(
                "甲",
                "use",
                item_id="i10",
                action_id="item.healing_potion",
                target_id="乙",
            )["status"],
            "roll_required",
        )
        rid = self.e.view("甲")["roll"]["roll_request_id"]
        self.assertEqual(self.e.roll("乙", rid)["code"], "invalid_roll")
        self.assertFalse(self.e.move("甲", "left"))
        receipt = self.e.roll("甲", rid)
        self.assertEqual(target.current_hp, receipt["dice"]["total"])
        self.assertTrue(target.is_alive)
        self.assertEqual(receipt, self.e.roll("甲", rid))
        self.assertEqual(self.w.items["i10"].quantity, 1)
        self.assertEqual(
            self.e.execute(
                "甲",
                dict(
                    command_id="0",
                    kind="use",
                    item_id="i10",
                    action_id="item.healing_potion",
                    target_id="乙",
                ),
            )["status"],
            "resolved",
        )

    def test_target_moves_during_check(self):
        self.w.actors["乙"].card.take_damage(3)
        self.act(
            "甲", "use", item_id="i10", action_id="item.healing_potion", target_id="乙"
        )
        self.assertTrue(self.e.move("乙", "down"))
        self.assertEqual(self.roll("甲")["code"], "interrupted")
        self.assertEqual(self.w.items["i10"].quantity, 2)

    def test_no_transfer_or_attack_by_forging_fields(self):
        for kwargs in [
            {"item_id": "i11", "quantity": 1},
            {"item_id": "i10", "quantity": 3},
            {"item_id": "i10", "quantity": 1, "damage": 300},
        ]:
            self.assertEqual(
                self.act("甲", "give", target_id="乙", **kwargs)["status"], "rejected"
            )
        self.ok("甲", "give", item_id="i10", quantity=1, target_id="乙")
        self.assertEqual(
            sum(i.quantity for i in self.w.items.values() if i.kind == "potion"), 4
        )
        self.assertEqual(self.w.items["i10"].quantity, 1)
        self.assertEqual(
            self.act("乙", "use", action_id="leave_scene", target_id="p0")["status"],
            "rejected",
        )

    def test_time_gives_opportunities_not_scripted_results(self):
        self.ok("甲", "take", item_id="i03", quantity=1)
        self.e.advance(60)
        self.assertIn(SERVER, self.w.wake)
        self.assertEqual(
            self.act(SERVER, "pour", item_id="i06", target_id="i03")["status"],
            "rejected",
        )
        self.e.advance(120)
        self.assertIn(MERCHANT, self.w.wake)
        self.assertIsNone(self.w.actors[MERCHANT].poison_at)
        self.e.advance(540)
        self.assertEqual(self.w.outcome, "culprit_free")
        self.assertEqual(self.e.view("甲")["actions"], [])
        self.assertEqual(
            self.act("甲", "drop", item_id="i03", quantity=1)["code"], "finished"
        )
        previous = self.e.view("甲")
        self.e.advance(1)
        self.assertEqual(previous, self.e.view("甲"))

    def test_poison_deadline_and_rescue(self):
        self.e.advance(660)
        self.w.actors[MERCHANT].pos = (7, 6)
        self.ok(SERVER, "pour", item_id="i06", target_id="i03")
        self.ok(MERCHANT, "take", item_id="i03", quantity=1)
        self.ok(MERCHANT, "drink", item_id="i03")
        self.e.advance(60)
        self.assertFalse(self.w.actors[MERCHANT].card.is_alive)
        self.assertEqual(self.w.outcome, "merchant_harmed")

    def test_antidote_and_disarm_keep_window_for_rescue(self):
        self.w.actors[MERCHANT].pos = (7, 6)
        self.w.actors["甲"].pos = (7, 7)
        self.w.items["i07"].location = "甲"
        self.ok(SERVER, "pour", item_id="i06", target_id="i03")
        self.w.actors[SERVER].card.take_damage(30)
        self.w.actors["乙"].pos = (7, 5)
        self.ok("乙", "use", action_id="disarm", target_id=SERVER)
        self.assertIsNone(self.w.outcome)
        self.ok(MERCHANT, "take", item_id="i03", quantity=1)
        self.ok(MERCHANT, "drink", item_id="i03")
        self.e.advance(59)
        self.ok("甲", "use", action_id="cure_poison", item_id="i07", target_id=MERCHANT)
        self.assertNotIn("i07", self.w.items)
        self.assertEqual(self.w.outcome, "merchant_saved")

    def test_single_player_investigates_and_negotiates(self):
        self.e = room("甲", seed=9)
        self.w = self.e.world
        self.act("甲", "search", target_id="p4")
        self.assertTrue(self.roll("甲")["success"])
        self.act("甲", "use", action_id="persuade", target_id=SERVER)
        self.assertTrue(self.roll("甲")["success"])
        self.assertIsNone(self.w.outcome)
        self.assertFalse(self.w.actors[SERVER].restrained)
        self.ok(SERVER, "use", action_id="surrender")
        self.assertEqual(self.w.outcome, "merchant_saved")

    def test_escape_without_spawning_a_second_world(self):
        self.e = room("甲")
        for d in ["left"] + ["down"] * 5:
            self.assertTrue(self.e.move("甲", d))
        self.ok("甲", "open", target_id="p0")
        self.assertTrue(self.e.move("甲", "down"))
        self.ok("甲", "use", action_id="leave_scene", target_id="p0")
        self.assertEqual(self.e.phase, "finished")
        self.assertIn("离开", self.e.view("甲")["outcome"])

    def test_single_player_turns_on_the_original_map(self):
        self.e = room("甲")
        self.w = self.e.world
        self.ok("甲", "take", item_id="i03", quantity=1)
        for d in ("left", "up", "up"):
            self.assertTrue(self.e.move("甲", d))
        pos = self.w.actors["甲"].pos
        target = self.w.actors[SERVER].card
        self.ok("甲", "attack", action_id="weapon.0", target_id=SERVER)
        self.assertEqual(self.e.phase, "combat")
        self.assertEqual(self.w.actors["甲"].pos, pos)
        self.assertEqual(target.current_hp, target.max_hp)
        self.assertEqual(self.w.items["i03"].location, "甲")
        self.assertFalse(self.e.move("甲", "left"))
        self.assertEqual(
            self.e.execute(
                "甲", {"kind": "end_turn", "command_id": "stale", "turn_id": "wrong"}
            )["code"],
            "turn_changed",
        )
        for _ in range(40):
            if self.e.phase != "combat":
                break
            aid = self.w.encounter.current
            if aid == "甲":
                self.act("甲", "attack", action_id="weapon.0", target_id=SERVER)
                while self.e.pending:
                    self.roll(next(iter(self.e.pending)))
            if self.w.encounter:
                self.ok(aid, "end_turn")
        self.assertGreater(self.w.elapsed, 0)
        self.assertFalse(target.is_alive)
        self.ok("甲", "use", action_id="disarm", target_id=SERVER)
        self.assertEqual(self.w.outcome, "merchant_saved")

    def test_team_down_is_terminal_even_when_merchant_is_safe(self):
        self.w.actors["甲"].poison_at = 1
        self.w.actors["乙"].poison_at = 1
        self.e.advance(1)
        self.assertEqual(self.w.outcome, "party_down")

    def test_unknown_wine_does_not_inherit_empty_cup_inspection(self):
        self.w.actors["乙"].pos = (16, 4)
        self.ok(SERVER, "pour", item_id="i06", target_id="i03")
        self.w.actors["乙"].pos = (9, 7)
        self.ok("乙", "take", item_id="i04", quantity=1)
        self.ok("乙", "drink", item_id="i04")
        self.act("乙", "search", target_id="i04")
        self.assertTrue(self.roll("乙")["success"])
        self.ok("甲", "take", item_id="i03", quantity=1)
        self.ok("甲", "give", item_id="i03", quantity=1, target_id="乙")
        self.ok("乙", "pour", item_id="i03", target_id="i04")
        self.assertEqual(self.w.items["i04"].liquid, "tainted")
        mine = next(i for i in self.e.view("乙")["inventory"] if i["id"] == "i04")
        self.assertEqual(mine["description"], "盛着红酒")

    def test_cannot_revive_inside_a_standing_character(self):
        self.w.actors["乙"].card.take_damage(99)
        self.assertTrue(self.e.move("甲", "right"))
        potion = dict(action_id="item.healing_potion", item_id="i10", target_id="乙")
        self.assertEqual(self.act("甲", "use", **potion)["status"], "rejected")
        self.assertTrue(self.e.move("甲", "left"))
        self.assertEqual(self.act("甲", "use", **potion)["status"], "roll_required")
        self.assertTrue(self.roll("甲")["success"])
