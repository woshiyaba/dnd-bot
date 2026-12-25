"""战斗领域枚举。

集中定义参战者、攻击、状态、战斗流程相关的封闭花名册。
枚举值即为序列化后写进卡面/状态的字符串，便于直接落库与前端展示。
"""

from __future__ import annotations

from enum import StrEnum


class Ability(StrEnum):
    """六项基础属性。检定/攻击/豁免的调整值都由这六项现算。

    成员值必须与 ``Combatant`` 上对应字段名一致，因为 ``modifier`` 用
    ``getattr(self, ability.value)`` 取属性原值。
    """

    STRENGTH = "strength"  # 力量
    DEXTERITY = "dexterity"  # 敏捷
    CONSTITUTION = "constitution"  # 体质
    INTELLIGENCE = "intelligence"  # 智力
    WISDOM = "wisdom"  # 感知
    CHARISMA = "charisma"  # 魅力


class DamageType(StrEnum):
    """伤害类型，本身不带规则，由抗性/易伤等机制参考。"""

    SLASHING = "slashing"  # 挥砍
    PIERCING = "piercing"  # 穿刺
    BLUDGEONING = "bludgeoning"  # 钝击
    ACID = "acid"  # 强酸
    COLD = "cold"  # 冷冻
    FIRE = "fire"  # 火焰
    FORCE = "force"  # 力场
    LIGHTNING = "lightning"  # 闪电
    NECROTIC = "necrotic"  # 黯蚀
    POISON = "poison"  # 毒素
    PSYCHIC = "psychic"  # 心灵
    RADIANT = "radiant"  # 光耀
    THUNDER = "thunder"  # 雷鸣


class Range(StrEnum):
    """攻击射程，配合距离判断够不够得着。"""

    MELEE = "melee"  # 近战
    RANGED = "ranged"  # 远程


class LifeState(StrEnum):
    """本版只区分能否继续行动；不做死亡豁免。"""

    ALIVE = "alive"  # 正常
    DOWN = "down"  # 倒下


class ConditionType(StrEnum):
    """起步支持的状态枚举，机械效果见 docs/原始数据.md 1.8。"""

    PRONE = "prone"  # 倒地
    POISONED = "poisoned"  # 中毒
    RESTRAINED = "restrained"  # 束缚
    STUNNED = "stunned"  # 眩晕
    DAMAGE_OVER_TIME = "damage_over_time"  # 持续伤害
    BLINDED = "blinded"  # 目盲
    CHARMED = "charmed"  # 魅惑
    DEAFENED = "deafened"  # 耳聋
    FRIGHTENED = "frightened"  # 恐慌
    GRAPPLED = "grappled"  # 擒抱
    INCAPACITATED = "incapacitated"  # 失能
    INVISIBLE = "invisible"  # 隐形
    PARALYZED = "paralyzed"  # 麻痹
    PETRIFIED = "petrified"  # 石化
    UNCONSCIOUS = "unconscious"  # 昏迷
    BUFF = "buff"  # 通用数值增益
    DEBUFF = "debuff"  # 通用数值减益
