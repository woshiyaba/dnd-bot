"""药剂定义。物品归属统一由世界维护。"""

from __future__ import annotations

from src.model.rule_action import ActionDefinition

HEALING_POTION = ActionDefinition.from_dict(
    {
        "id": "item.healing_potion",
        "name": "使用治疗药水",
        "source_kind": "item",
        "source_ref": "item_healing_potion",
        "scopes": ["world", "combat"],
        "description": "饮用或喂给相邻角色，恢复 2d4+2 点生命；消耗一瓶，战斗中占用一个行动。",
        "targeting": {
            "faction": "any",
            "life_state": "any",
            "range": "melee",
            "min_targets": 1,
            "max_targets": 1,
        },
        "usage": {"kind": "consume_item", "quantity": 1},
        "contract": {
            "effect_templates": [
                {
                    "id": "healing",
                    "kind": "healing",
                    "target_mode": "selected_one",
                    "dice": "2d4+2",
                }
            ]
        },
    }
)
