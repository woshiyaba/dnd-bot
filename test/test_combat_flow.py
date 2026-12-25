"""同一世界中的战斗、掷骰和交接，不启动模型或网络。"""

import unittest

from src.character.skills import learned_skills_for_class
from src.combat.dice import Dice, RollResult, parse_dice
from src.combat.encounter import choices, end_turn, reconcile, resolve
from src.model.attack import Attack
from src.model.combatant import NPC, PlayerCharacter
from src.model.effects import Condition
from src.model.enums import ConditionType, Range
from src.world.state import Actor, Prop, World


def tavern(class_id="cleric", level=1) -> World:
    hero = PlayerCharacter(
        id="a",
        name="艾琳",
        class_id=class_id,
        level=level,
        wisdom=16,
        skills=learned_skills_for_class(class_id, level),
        current_hp=15,
        max_hp=20,
        speed="25ft",
        initiative_bonus=30,
        attacks=[
            Attack("短剑", 4, "1d6+2"),
            Attack("轻弩", 3, "1d8", attack_range=Range.RANGED),
        ],
    )
    waiter = NPC(
        id="b",
        name="侍者",
        max_hp=20,
        current_hp=20,
        attacks=[Attack("匕首", 3, "1d4+1")],
    )
    return World(
        tiles=("..............",) * 5,
        props={},
        actors={"a": Actor(hero, (1, 1), "调查"), "b": Actor(waiter, (2, 1), "离开")},
        items={},
        dice=Dice(7),
    )


def command(w: World, action_id="weapon.0", target="b", actor="a"):
    return next(
        c
        for c in choices(w, actor)
        if c["action_id"] == action_id and c["target_id"] == target
    )


def execute(w, cmd, *rolls, actor="a"):
    """模拟已验证的骰子请求，记录引擎要求的投掷者与公式。"""
    flow = resolve(w, actor, cmd)
    requests = []
    result = None
    values = iter(rolls)
    while True:
        try:
            roller, _, formula = flow.send(result)
        except StopIteration as finished:
            if list(values):
                raise AssertionError("多余的掷骰")
            return requests, finished.value
        requests.append((roller, formula))
        count, sides, modifier = parse_dice(formula)
        dice = [next(values) for _ in range(count)]
        if not all(1 <= face <= sides for face in dice):
            raise AssertionError("非法骰值")
        result = RollResult(formula, count, dice, modifier, sum(dice) + modifier)


class EncounterTests(unittest.TestCase):
    def test_first_attack_rolls_only_initiative_and_rechecks_position(self):
        w = tavern()
        positions = [actor.pos for actor in w.actors.values()]
        attack = command(w)
        self.assertEqual(execute(w, attack), ([], (0, True)))
        self.assertEqual([a.pos for a in w.actors.values()], positions)
        self.assertEqual(w.actors["b"].card.current_hp, 20)
        self.assertEqual(
            (w.encounter.current, w.encounter.moves, w.encounter.actions), ("a", 5, 1)
        )
        self.assertEqual(choices(w, "b"), [])
        w.actors["b"].pos = (7, 1)
        with self.assertRaises(ValueError):
            execute(w, attack)
        bow = command(w, "weapon.1")
        w.props["gate"] = Prop("gate", "门", "door", (3, 1), "木门")
        with self.assertRaises(ValueError):
            execute(w, bow)
        w.props["gate"].open = True
        w.actors["b"].pos = (8, 1)
        with self.assertRaises(ValueError):
            execute(w, bow)
        self.assertEqual(w.encounter.actions, 1)
        w.actors["b"].pos = (7, 1)
        requests, done = execute(w, bow, 20, 6, 8)
        self.assertEqual(requests, [("a", "1d20+3"), ("a", "2d8")])
        self.assertEqual(done, (0, True))
        self.assertEqual(w.actors["b"].card.current_hp, 6)
        self.assertEqual(w.encounter.actions, 0)

    def test_attack_budget_fumble_critical_and_termination(self):
        w = tavern("paladin", 5)
        attack = command(w)
        execute(w, attack)
        requests, done = execute(w, attack, 1)
        self.assertEqual(requests, [("a", "1d20+4")])
        self.assertEqual(done, (0, False))
        self.assertEqual((w.encounter.actions, w.encounter.extra_attacks), (0, 1))
        self.assertEqual({c["kind"] for c in choices(w, "a")}, {"attack"})
        requests, _ = execute(w, attack, 20, 2, 4)
        self.assertEqual(requests[-1], ("a", "2d6+2"))
        self.assertEqual(w.actors["b"].card.current_hp, 12)
        self.assertEqual(choices(w, "a"), [])
        turn = w.encounter.turn_id
        self.assertEqual(end_turn(w), 0)
        self.assertEqual(w.encounter.current, "b")
        self.assertNotEqual(w.encounter.turn_id, turn)
        execute(w, command(w, target="a", actor="b"), 15, 2, actor="b")
        self.assertEqual(w.actors["a"].card.current_hp, 12)
        self.assertEqual(end_turn(w), 1)
        self.assertEqual(w.encounter.round, 2)
        w.actors["b"].restrained = True
        reconcile(w)
        self.assertIsNone(w.encounter)

    def test_turn_change_between_rolls_invalidates_action(self):
        w = tavern()
        attack = command(w)
        execute(w, attack)
        flow = resolve(w, "a", attack)
        next(flow)
        flow.send(RollResult("1d20+4", 1, [15], 4, 19))
        end_turn(w)
        end_turn(w)
        with self.assertRaisesRegex(ValueError, "回合"):
            flow.send(RollResult("1d6+2", 1, [3], 2, 5))
        self.assertEqual(w.actors["b"].card.current_hp, 20)
        self.assertEqual(w.encounter.actions, 1)

    def test_saving_throw_rolls_for_target_and_requires_failed_save_for_damage(self):
        w = tavern()
        flame = command(w, "skill.sacred_flame")
        execute(w, flame)
        requests, done = execute(w, flame, 18)
        self.assertEqual(requests, [("b", "1d20")])
        self.assertEqual(done, (0, False))
        self.assertEqual(w.encounter.actions, 0)
        self.assertEqual(w.actors["b"].card.current_hp, 20)
        end_turn(w)
        end_turn(w)
        requests, done = execute(w, flame, 3, 4)
        self.assertEqual(requests, [("b", "1d20"), ("a", "1d8")])
        self.assertEqual(done, (0, True))
        self.assertEqual(w.actors["b"].card.current_hp, 16)

    def test_npc_and_player_use_same_attack_and_save_rules(self):
        w = tavern()
        attacker = w.actors["b"].card
        attacker.class_id = "cleric"
        attacker.skills = learned_skills_for_class("cleric", 1)
        hero = w.actors["a"].card
        hero.save_proficiencies = ["dexterity"]
        hero.dexterity = 14
        execute(w, command(w))
        end_turn(w)
        flame = command(w, "skill.sacred_flame", "a", "b")
        requests, done = execute(w, flame, 6, actor="b")
        self.assertEqual(requests, [("a", "1d20+4")])
        self.assertEqual(done, (0, False))
        self.assertEqual(hero.current_hp, 15)

    def test_skill_revalidates_targets_and_charges_exactly_once(self):
        w = tavern("cleric", 10)
        ally = PlayerCharacter(id="c", name="旅人", current_hp=4, max_hp=10)
        w.actors["c"] = Actor(ally, (1, 2), "救人")
        execute(w, command(w))
        heal = next(
            c
            for c in choices(w, "a")
            if c["action_id"] == "skill.mass_healing_word"
            and c.get("target_ids") == ["a", "c"]
        )
        learned = next(
            s for s in w.actors["a"].card.skills if s.skill_id == "mass_healing_word"
        )
        learned.charges = 1
        with self.assertRaises(ValueError):
            execute(w, dict(heal, target_ids=["a", "a"]))
        flow = resolve(w, "a", heal)
        self.assertEqual(next(flow)[2], "1d4+3")
        flow.send(RollResult("1d4+3", 1, [1], 3, 4))
        self.assertEqual(learned.charges, 1)
        self.assertEqual(w.actors["a"].card.current_hp, 15)
        with self.assertRaises(StopIteration):
            flow.send(RollResult("1d4+3", 1, [2], 3, 5))
        self.assertEqual(w.actors["a"].card.current_hp, 19)
        self.assertEqual(ally.current_hp, 9)
        self.assertEqual(learned.charges, 0)
        self.assertGreater(learned.cooldown_left, 0)
        self.assertEqual(w.encounter.actions, 0)

    def test_stun_surprise_and_damage_over_time_do_not_loop(self):
        w = tavern()
        w.actors["b"].card.is_surprised = True
        hero = w.actors["a"].card
        hero.add_condition(Condition(ConditionType.STUNNED))
        _, result = execute(w, command(w))
        self.assertEqual(result, (1, True))
        self.assertEqual(w.encounter.current, "a")
        self.assertEqual(w.encounter.round, 2)
        w.actors["b"].card.add_condition(
            Condition(ConditionType.DAMAGE_OVER_TIME, amount=21)
        )
        end_turn(w)
        self.assertFalse(w.actors["b"].card.is_alive)
        self.assertIsNone(w.encounter)

    def test_smite_scales_on_critical_and_cools_down_after_miss(self):
        w = tavern("paladin", 2)
        smite = command(w, "skill.feature_divine_smite")
        execute(w, smite)
        requests, _ = execute(w, smite, 20, 1, 1, 1, 1, 1, 1)
        self.assertEqual([r[1] for r in requests], ["1d20+4", "4d8", "2d4"])
        self.assertEqual(w.actors["b"].card.current_hp, 14)
        end_turn(w)
        end_turn(w)
        with self.assertRaises(ValueError):
            execute(w, smite)
        end_turn(w)
        end_turn(w)
        _, (_, success) = execute(w, smite, 1)
        self.assertFalse(success)
        self.assertEqual(w.encounter.actions, 0)
        self.assertFalse(w.actors["a"].card.skills[0].is_available)

    def test_harm_uses_exactly_one_damage_branch_on_successful_save(self):
        w = tavern("cleric", 12)
        harm = command(w, "skill.harm")
        execute(w, harm)
        requests, (_, success) = execute(w, harm, 19, 2, *([1] * 13))
        self.assertFalse(success)
        self.assertEqual(requests, [("b", "1d20"), ("a", "14d6")])
        self.assertEqual(w.actors["b"].card.current_hp, 13)

    def test_revivify_only_restores_adjacent_downed_character(self):
        w = tavern("cleric", 5)
        ally = PlayerCharacter(id="c", name="旅人", current_hp=4, max_hp=10)
        w.actors["c"] = Actor(ally, (1, 2), "救人")
        execute(w, command(w))
        ally.take_damage(4)
        revive = command(w, "skill.revivify", "c")
        w.actors["c"].pos = (1, 3)
        with self.assertRaises(ValueError):
            execute(w, revive)
        w.actors["c"].pos = (1, 2)
        self.assertEqual(execute(w, revive), ([], (0, True)))
        self.assertTrue(ally.is_alive)
        self.assertEqual(ally.current_hp, 1)

    def test_departure_removes_turn_and_only_ends_resolved_conflict(self):
        w = tavern()
        w.actors["c"] = Actor(NPC(id="c", name="老板"), (1, 2), "保护客人")
        execute(w, command(w))
        w.encounter.hostilities.add(frozenset(("c", "b")))
        second = w.encounter.order[1]
        w.actors["a"].pos = None
        self.assertEqual(reconcile(w), 0)
        self.assertEqual(w.encounter.current, second)
        self.assertNotIn("a", w.encounter.order)
        self.assertNotIn("a", w.encounter.initiative)
        w.actors["b"].pos = None
        reconcile(w)
        self.assertIsNone(w.encounter)


if __name__ == "__main__":
    unittest.main()
