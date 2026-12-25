"""
JSON 解析工具。

解析模型返回的结构化对象。
"""

from __future__ import annotations

import json
import re


def extract_json_object(text: str) -> dict | None:
    """
    从文本中提取 JSON 对象，处理 LLM 可能添加的额外内容。

    支持的格式：
    - 纯 JSON 对象：{"key": "value"}
    - markdown 包裹：```json\n{"key": "value"}\n```
    - 带前后缀文字

    Returns:
        解析到的字典，解析失败返回 None
    """
    if not text or not text.strip():
        return None

    normalized_text = text.strip()

    code_block_pattern = r"```(?:json)?\s*([\s\S]*?)\s*```"
    code_block_match = re.search(code_block_pattern, normalized_text)
    if code_block_match:
        normalized_text = code_block_match.group(1).strip()

    try:
        result = json.loads(normalized_text)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass

    # 尝试匹配最外层的 { ... }
    brace_pattern = r"\{[\s\S]*\}"
    match = re.search(brace_pattern, normalized_text)
    if match:
        try:
            result = json.loads(match.group(0))
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

    return None
