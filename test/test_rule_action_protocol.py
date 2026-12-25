"""规则模板拒绝未经许可的效果和越界消耗。"""

import unittest

from src.model.rule_action import ActionDefinition


class RuleActionProtocolTests(unittest.TestCase):
    def test_unknown_effect_is_rejected_before_cost(self):
        with self.assertRaisesRegex(ValueError, "不支持 scope combat"):
            ActionDefinition.from_dict(
                {
                    "id": "unsafe",
                    "name": "非法效果",
                    "source_kind": "quest_feature",
                    "source_ref": "unsafe",
                    "scopes": ["combat"],
                    "targeting": {"min_targets": 1, "max_targets": 1},
                    "contract": {
                        "check_templates": [],
                        "effect_templates": [
                            {
                                "id": "hp",
                                "kind": "set_final_hp",
                                "target_mode": "selected_one",
                            }
                        ],
                    },
                }
            )

    def test_once_per_combat_cannot_leak_into_world_scope(self):
        with self.assertRaisesRegex(ValueError, "只能用于 combat"):
            ActionDefinition.from_dict(
                {
                    "id": "bad_world_usage",
                    "name": "错误次数域",
                    "source_kind": "quest_feature",
                    "source_ref": "bad_world_usage",
                    "scopes": ["world"],
                    "usage": {"kind": "once_per_combat"},
                    "contract": {
                        "check_templates": [],
                        "effect_templates": [
                            {
                                "id": "flag",
                                "kind": "set_flag",
                                "target_mode": "none",
                                "flag": "done",
                            }
                        ],
                    },
                }
            )
