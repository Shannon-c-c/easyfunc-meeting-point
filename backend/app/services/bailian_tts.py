from __future__ import annotations

import base64
from typing import Any

import httpx

from app.config import Settings
from app.services.log_zh import log_zh
from app.services.proxy import clear_proxy_env_vars


class BailianTTSError(RuntimeError):
    pass


async def synthesize_speech(text: str, settings: Settings) -> dict[str, Any]:
    if not settings.bailian_api_key or settings.bailian_api_key.startswith("请替换"):
        raise BailianTTSError("请先在 backend/.env 中配置有效的 BAILIAN_API_KEY")

    content = (text or "").strip()
    if not content:
        raise BailianTTSError("待合成文本为空")
    if len(content) > 600:
        content = content[:600].rstrip() + "…"

    payload = {
        "model": settings.bailian_tts_model,
        "input": {
            "text": content,
            "voice": settings.bailian_tts_voice,
            "language_type": settings.bailian_tts_language,
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.bailian_api_key}",
        "Content-Type": "application/json",
    }

    log_zh(f"百炼 TTS 开始：model={settings.bailian_tts_model}, voice={settings.bailian_tts_voice}")
    clear_proxy_env_vars()

    async with httpx.AsyncClient(
        timeout=settings.bailian_tts_timeout_seconds,
        trust_env=False,
    ) as client:
        response = await client.post(settings.bailian_tts_url, headers=headers, json=payload)
        try:
            body = response.json()
        except ValueError as exc:
            raise BailianTTSError(
                f"百炼 TTS 返回非 JSON（HTTP {response.status_code}）：{response.text[:500]}"
            ) from exc

        if response.status_code >= 400:
            detail = body.get("message") or body.get("code") or body
            raise BailianTTSError(f"百炼 TTS 调用失败（HTTP {response.status_code}）：{detail}")

        if isinstance(body, dict) and body.get("code") and "output" not in body:
            raise BailianTTSError(f"百炼 TTS 业务错误：{body.get('code')} {body.get('message')}")

        audio_bytes, mime_type, source = await _extract_audio_bytes(body, client)

    log_zh(f"百炼 TTS 完成：{len(audio_bytes)} 字节，来源={source}")
    return {
        "audio_bytes": audio_bytes,
        "mime_type": mime_type,
        "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
        "raw_response": _strip_large_fields(body),
        "source": source,
    }


async def _extract_audio_bytes(
    body: dict[str, Any],
    client: httpx.AsyncClient,
) -> tuple[bytes, str, str]:
    try:
        audio = body["output"]["audio"]
    except (KeyError, TypeError) as exc:
        raise BailianTTSError(f"无法解析 TTS 响应：{body}") from exc

    data = (audio.get("data") or "").strip()
    if data:
        try:
            return base64.b64decode(data), "audio/wav", "base64"

        except Exception as exc:  # noqa: BLE001
            raise BailianTTSError("TTS Base64 音频解码失败") from exc

    url = (audio.get("url") or "").strip()
    if not url:
        raise BailianTTSError(f"TTS 响应中没有 audio.data / audio.url：{body}")

    clear_proxy_env_vars()
    audio_resp = await client.get(url)
    if audio_resp.status_code >= 400:
        raise BailianTTSError(f"下载 TTS 音频失败（HTTP {audio_resp.status_code}）")

    mime = audio_resp.headers.get("content-type") or "audio/wav"
    return audio_resp.content, mime.split(";")[0].strip(), "url"


def _strip_large_fields(body: dict[str, Any]) -> dict[str, Any]:
    """落盘时去掉超长 base64，避免 json 过大。"""
    cloned = dict(body)
    output = cloned.get("output")
    if isinstance(output, dict):
        output = dict(output)
        audio = output.get("audio")
        if isinstance(audio, dict):
            audio = dict(audio)
            data = audio.get("data")
            if isinstance(data, str) and len(data) > 200:
                audio["data"] = f"<omitted base64 length={len(data)}>"
            output["audio"] = audio
        cloned["output"] = output
    return cloned
