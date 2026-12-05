from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.services.log_zh import log_zh
from app.services.proxy import clear_proxy_env_vars


MIME_BY_SUFFIX = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".webm": "audio/webm",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
    ".amr": "audio/amr",
}


class BailianASRError(RuntimeError):
    pass


def guess_audio_mime(filename: str | None, content_type: str | None) -> str:
    if content_type and content_type.startswith("audio/"):
        return content_type.split(";")[0].strip()

    suffix = Path(filename or "").suffix.lower()
    return MIME_BY_SUFFIX.get(suffix, "audio/webm")


def build_data_uri(audio_bytes: bytes, mime_type: str) -> str:
    encoded = base64.b64encode(audio_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _extract_text(payload: dict[str, Any]) -> str:
    try:
        choices = payload["output"]["choices"]
        content = choices[0]["message"]["content"]
        if isinstance(content, list):
            texts = [
                item.get("text", "")
                for item in content
                if isinstance(item, dict) and item.get("text")
            ]
            return "".join(texts).strip()
        if isinstance(content, str):
            return content.strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise BailianASRError(f"无法解析 ASR 响应：{payload}") from exc

    raise BailianASRError(f"ASR 响应中没有识别文本：{payload}")


async def recognize_audio(
    *,
    audio_bytes: bytes,
    filename: str | None,
    content_type: str | None,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.bailian_api_key or settings.bailian_api_key.startswith("请替换"):
        raise BailianASRError("请先在 backend/.env 中配置有效的 BAILIAN_API_KEY")

    if not audio_bytes:
        raise BailianASRError("音频内容为空，无法识别")

    mime_type = guess_audio_mime(filename, content_type)
    data_uri = build_data_uri(audio_bytes, mime_type)

    asr_options: dict[str, Any] = {
        "enable_itn": settings.bailian_asr_enable_itn,
    }
    language = (settings.bailian_asr_language or "").strip()
    if language:
        asr_options["language"] = language

    payload = {
        "model": settings.bailian_asr_model,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"audio": data_uri},
                    ],
                }
            ]
        },
        "parameters": {
            "asr_options": asr_options,
        },
    }

    headers = {
        "Authorization": f"Bearer {settings.bailian_api_key}",
        "Content-Type": "application/json",
    }

    # 初始化客户端前清除代理环境变量，并禁用 trust_env
    clear_proxy_env_vars()
    log_zh("百炼 ASR HTTP 请求发出")

    async with httpx.AsyncClient(
        timeout=settings.bailian_asr_timeout_seconds,
        trust_env=False,
    ) as client:
        response = await client.post(
            settings.bailian_asr_url,
            headers=headers,
            json=payload,
        )

    log_zh(f"百炼 ASR HTTP 响应：status={response.status_code}")

    try:
        body = response.json()
    except ValueError as exc:
        raise BailianASRError(
            f"百炼 ASR 返回非 JSON（HTTP {response.status_code}）：{response.text[:500]}"
        ) from exc

    if response.status_code >= 400:
        detail = body.get("message") or body.get("code") or body
        raise BailianASRError(f"百炼 ASR 调用失败（HTTP {response.status_code}）：{detail}")

    if isinstance(body, dict) and body.get("code") and str(body.get("code")) not in {"", "Success"}:
        # 部分错误会以 200 + code 返回
        if "output" not in body:
            raise BailianASRError(
                f"百炼 ASR 业务错误：{body.get('code')} {body.get('message')}"
            )

    text = _extract_text(body)
    return {
        "text": text,
        "request_id": body.get("request_id"),
        "raw": body,
        "mime_type": mime_type,
    }
