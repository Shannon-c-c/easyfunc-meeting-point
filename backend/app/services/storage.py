import json
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import UploadFile


def build_storage_stem() -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{timestamp}_{uuid4().hex[:8]}"


def save_json(storage_dir: Path, filename: str, payload: Any) -> str:
    storage_dir.mkdir(parents=True, exist_ok=True)
    target = storage_dir / filename
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return str(target)


async def save_audio_file(
    upload: UploadFile,
    storage_dir: Path,
    *,
    stem: str | None = None,
) -> dict:
    storage_dir.mkdir(parents=True, exist_ok=True)

    original_name = upload.filename or "recording.webm"
    suffix = Path(original_name).suffix.lower() or ".webm"
    file_stem = stem or build_storage_stem()
    filename = f"{file_stem}{suffix}"
    target = storage_dir / filename

    content = await upload.read()
    if not content:
        raise ValueError("上传的音频文件为空")

    target.write_bytes(content)

    return {
        "stem": file_stem,
        "filename": filename,
        "saved_path": str(target),
        "size_bytes": len(content),
        "content_type": upload.content_type or "application/octet-stream",
        "content": content,
    }


def save_asr_result(
    storage_dir: Path,
    *,
    stem: str,
    text: str,
    raw_response: dict | None = None,
) -> dict:
    storage_dir.mkdir(parents=True, exist_ok=True)

    text_filename = f"{stem}.asr.txt"
    text_path = storage_dir / text_filename
    text_path.write_text(text or "", encoding="utf-8")

    result = {
        "text_filename": text_filename,
        "text_saved_path": str(text_path),
    }

    if raw_response is not None:
        json_filename = f"{stem}.asr.json"
        result["json_filename"] = json_filename
        result["json_saved_path"] = save_json(storage_dir, json_filename, raw_response)

    return result


def save_slots_result(
    storage_dir: Path,
    *,
    stem: str,
    slots: dict,
    raw_response: dict | None = None,
) -> dict:
    payload = {
        "slots": slots,
        "raw_response": raw_response,
    }
    filename = f"{stem}.slots.json"
    path = save_json(storage_dir, filename, payload)
    return {"json_filename": filename, "json_saved_path": path}


def next_mcp_filename(storage_dir: Path) -> str:
    """生成 MCP 通信日志文件名：MCP01.json、MCP02.json…"""
    storage_dir.mkdir(parents=True, exist_ok=True)
    max_index = 0
    for path in storage_dir.glob("MCP*.json"):
        name = path.stem  # e.g. MCP01
        if len(name) <= 3:
            continue
        suffix = name[3:]
        if suffix.isdigit():
            max_index = max(max_index, int(suffix))
    return f"MCP{max_index + 1:02d}.json"


def save_mcp_transcript(
    storage_dir: Path,
    *,
    stem: str,
    transcript: list,
    result_summary: dict | None = None,
) -> dict:
    """保存本轮全部 MCP 收发 JSON，固定命名为 MCPXX.json 便于识别。"""
    filename = next_mcp_filename(storage_dir)
    payload = {
        "mcp_file": filename,
        "related_stem": stem,
        "transcript": transcript,
        "result_summary": result_summary,
    }
    path = save_json(storage_dir, filename, payload)

    # 额外把每条通信记录拆成同序号下的分片，仍以 MCP 前缀命名，方便逐条查看
    shard_paths: list[str] = []
    base = Path(filename).stem  # MCP01
    for index, entry in enumerate(transcript, start=1):
        method = str(entry.get("method") or "unknown").replace(":", "_").replace("/", "_")
        direction = str(entry.get("direction") or "msg")
        shard_name = f"{base}_{index:02d}_{direction}_{method}.json"
        shard_paths.append(save_json(storage_dir, shard_name, entry))

    return {
        "json_filename": filename,
        "json_saved_path": path,
        "shard_paths": shard_paths,
    }


def save_answer_result(
    storage_dir: Path,
    *,
    stem: str,
    answer: str,
    raw_response: dict | None = None,
) -> dict:
    text_filename = f"{stem}.answer.txt"
    text_path = storage_dir / text_filename
    storage_dir.mkdir(parents=True, exist_ok=True)
    text_path.write_text(answer or "", encoding="utf-8")

    result = {
        "text_filename": text_filename,
        "text_saved_path": str(text_path),
    }
    if raw_response is not None:
        json_filename = f"{stem}.answer.json"
        result["json_filename"] = json_filename
        result["json_saved_path"] = save_json(
            storage_dir,
            json_filename,
            {"answer": answer, "raw_response": raw_response},
        )
    return result


def save_tts_result(
    storage_dir: Path,
    *,
    stem: str,
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    raw_response: dict | None = None,
) -> dict:
    storage_dir.mkdir(parents=True, exist_ok=True)
    suffix = ".mp3" if "mpeg" in mime_type or "mp3" in mime_type else ".wav"
    audio_filename = f"{stem}.tts{suffix}"
    audio_path = storage_dir / audio_filename
    audio_path.write_bytes(audio_bytes)

    result = {
        "audio_filename": audio_filename,
        "audio_saved_path": str(audio_path),
        "mime_type": mime_type,
        "size_bytes": len(audio_bytes),
    }
    if raw_response is not None:
        json_filename = f"{stem}.tts.json"
        result["json_filename"] = json_filename
        result["json_saved_path"] = save_json(storage_dir, json_filename, raw_response)
    return result
