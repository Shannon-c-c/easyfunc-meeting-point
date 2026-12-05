from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.config import Settings
from app.services.log_zh import log_zh
from app.services.proxy import clear_proxy_env_vars


class DeepSeekError(RuntimeError):
    pass


SLOT_SYSTEM_PROMPT = """你是地址槽位提取器。从用户中文口述中提取两个人的位置。
只输出一个 JSON 对象，不要输出其它文字。字段固定为：
{
  "my_location": "用户自己的位置",
  "friend_location": "朋友的位置",
  "city": "城市名，不确定则填空字符串"
}
规则：
1. 尽量保留地名原文（如「太阳宫」「西单」）。
2. 如果只有一个地点，能判断归属则填对应字段，另一字段留空字符串。
3. 不要编造用户没提到的具体地点。
"""


async def extract_locations(asr_text: str, settings: Settings) -> dict[str, Any]:
    if not settings.deepseek_api_key or settings.deepseek_api_key.startswith("请替换"):
        raise DeepSeekError("请先在 backend/.env 中配置有效的 DEEPSEEK_API_KEY")

    text = (asr_text or "").strip()
    if not text:
        raise DeepSeekError("ASR 文本为空，无法提取地址槽位")

    payload = {
        "model": settings.deepseek_model,
        "messages": [
            {"role": "system", "content": SLOT_SYSTEM_PROMPT},
            {"role": "user", "content": f"请提取地址槽位：\n{text}"},
        ],
        "temperature": 0,
        "stream": False,
        "response_format": {"type": "json_object"},
        "thinking": {"type": "disabled"},
    }

    log_zh("DeepSeek 槽位提取开始")
    body = await _chat_completions(payload, settings)
    content = _extract_content(body)
    slots = _parse_slots(content)

    log_zh(
        "DeepSeek 槽位提取完成："
        f"我={slots.get('my_location')!r}，朋友={slots.get('friend_location')!r}，城市={slots.get('city')!r}"
    )

    return {
        "slots": slots,
        "raw_content": content,
        "raw_response": body,
    }


ANSWER_SYSTEM_PROMPT = """你是见面地点推荐助手。根据用户口述、提取出的双方位置，以及高德地图返回的结果，生成一段简洁自然的中文口头回答。
要求：
1. 用口语化中文，适合直接朗读（TTS），控制在 120 字以内。
2. 明确推荐 1~2 个会面地点；如果高德结果失败或为空，请诚实说明，并基于双方位置给出合理建议。
3. 不要输出 Markdown、编号列表符号或表情。
4. 只输出最终要对用户说的话，不要解释推理过程。
"""


async def compose_answer(
    *,
    asr_text: str,
    slots: dict[str, str],
    amap_summary: str,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.deepseek_api_key or settings.deepseek_api_key.startswith("请替换"):
        raise DeepSeekError("请先在 backend/.env 中配置有效的 DEEPSEEK_API_KEY")

    user_payload = {
        "asr_text": asr_text,
        "slots": slots,
        "amap_summary": amap_summary,
    }
    payload = {
        "model": settings.deepseek_model,
        "messages": [
            {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "请根据以下 JSON 信息生成可朗读的推荐回答：\n"
                    + json.dumps(user_payload, ensure_ascii=False)
                ),
            },
        ],
        "temperature": 0.4,
        "stream": False,
        "thinking": {"type": "disabled"},
    }

    log_zh("DeepSeek 回答整合开始")
    body = await _chat_completions(payload, settings)
    content = _extract_content(body)
    # TTS 限制约 600 字，这里再截断保险
    answer = content.strip()
    if len(answer) > 500:
        answer = answer[:500].rstrip() + "…"

    log_zh(f"DeepSeek 回答整合完成：{answer!r}")
    return {
        "answer": answer,
        "raw_response": body,
    }


async def _chat_completions(payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    url = settings.deepseek_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }
    clear_proxy_env_vars()
    async with httpx.AsyncClient(
        timeout=settings.deepseek_timeout_seconds,
        trust_env=False,
    ) as client:
        response = await client.post(url, headers=headers, json=payload)

    try:
        body = response.json()
    except ValueError as exc:
        raise DeepSeekError(
            f"DeepSeek 返回非 JSON（HTTP {response.status_code}）：{response.text[:500]}"
        ) from exc

    if response.status_code >= 400:
        detail = body.get("error") or body.get("message") or body
        raise DeepSeekError(f"DeepSeek 调用失败（HTTP {response.status_code}）：{detail}")
    return body


def _extract_content(body: dict[str, Any]) -> str:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise DeepSeekError(f"无法解析 DeepSeek 响应：{body}") from exc

    if not isinstance(content, str) or not content.strip():
        raise DeepSeekError(f"DeepSeek 返回空内容：{body}")
    return content.strip()


def _parse_slots(content: str) -> dict[str, str]:
    candidate = content
    if "```" in candidate:
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", candidate, re.S)
        if match:
            candidate = match.group(1)

    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", candidate, re.S)
        if not match:
            raise DeepSeekError(f"DeepSeek 输出不是合法 JSON：{content}")
        data = json.loads(match.group(0))

    if not isinstance(data, dict):
        raise DeepSeekError(f"DeepSeek 输出 JSON 不是对象：{data}")

    slots = {
        "my_location": str(data.get("my_location") or "").strip(),
        "friend_location": str(data.get("friend_location") or "").strip(),
        "city": str(data.get("city") or "").strip(),
    }

    if not slots["my_location"] and not slots["friend_location"]:
        raise DeepSeekError(f"未提取到任何地址槽位：{slots}")

    return slots
