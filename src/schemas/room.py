"""房间入口只接受创建草稿、本人意图或引擎支持的命令。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class CharacterDraft(Request):
    race_id: str = Field(min_length=1, max_length=32)
    class_id: str = Field(min_length=1, max_length=32)
    base_abilities: dict[str, int]
    racial_bonus_choices: list[str] = Field(default_factory=list, max_length=2)
    goal: str = Field(default="", max_length=240)


class EnterRoom(Request):
    display_name: str = Field(min_length=1, max_length=24)
    character: CharacterDraft


class SendMessage(Request):
    command_id: str = Field(min_length=1, max_length=96)
    content: str = Field(min_length=1, max_length=2000)


class Roll(Request):
    roll_request_id: str = Field(min_length=1, max_length=96)


class Retry(Request):
    request_id: str = Field(min_length=1, max_length=96)


class SocketAuth(Request):
    type: Literal["auth"]
    token: str = Field(min_length=1, max_length=96)


class Direction(Request):
    type: Literal["move"]
    direction: Literal["up", "down", "left", "right", "stop"]
    seq: int = Field(ge=0)


class Action(Request):
    """能从键鼠和模型边界进入的全部字段。组合合法性由当前行动表决定。"""

    kind: Literal[
        "move",
        "look",
        "search",
        "open",
        "close",
        "take",
        "drop",
        "give",
        "pour",
        "drink",
        "say",
        "use",
        "attack",
        "wait",
        "end_turn",
    ]
    target_id: str | None = None
    item_id: str | None = None
    action_id: str | None = None
    target_ids: list[str] | None = Field(default=None, max_length=16)
    quantity: int | None = Field(default=None, ge=1)
    direction: Literal["up", "down", "left", "right"] | None = None
    text: str | None = Field(default=None, min_length=1, max_length=500)


class Command(Action):
    command_id: str = Field(min_length=1, max_length=96)
    turn_id: str | None = None
