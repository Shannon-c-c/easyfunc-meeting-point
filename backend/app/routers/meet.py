from fastapi import APIRouter, File, HTTPException, UploadFile

from app.config import get_settings
from app.services.amap_mcp import AmapMCPClient, AmapMCPError
from app.services.bailian_asr import BailianASRError, recognize_audio
from app.services.bailian_tts import BailianTTSError, synthesize_speech
from app.services.deepseek import DeepSeekError, compose_answer, extract_locations
from app.services.log_zh import log_zh
from app.services.storage import (
    build_storage_stem,
    save_answer_result,
    save_asr_result,
    save_audio_file,
    save_mcp_transcript,
    save_slots_result,
    save_tts_result,
)

router = APIRouter(prefix="/api/meet", tags=["meet"])


@router.post("/recommend")
async def recommend_meeting_point(audio: UploadFile = File(...)):
    """音频 → ASR → 抽槽位 → 高德 MCP → DeepSeek 整合回答 → TTS。"""
    log_zh(f"收到音频上传：filename={audio.filename!r}, content_type={audio.content_type!r}")

    if not audio.filename and not audio.content_type:
        raise HTTPException(status_code=400, detail="未收到音频文件")

    settings = get_settings()
    stem = build_storage_stem()

    # 1) 保存音频
    try:
        saved = await save_audio_file(audio, settings.storage_path, stem=stem)
        log_zh(f"音频已保存：{saved['filename']}（{saved['size_bytes']} 字节）")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存音频失败：{exc}") from exc

    # 2) ASR
    try:
        log_zh("ASR 开始调用百炼 qwen3-asr-flash")
        asr = await recognize_audio(
            audio_bytes=saved["content"],
            filename=saved["filename"],
            content_type=saved["content_type"],
            settings=settings,
        )
        asr_saved = save_asr_result(
            settings.storage_path,
            stem=stem,
            text=asr["text"],
            raw_response=asr["raw"],
        )
        log_zh(f"ASR 完成：{asr['text']!r}")
    except BailianASRError as exc:
        log_zh(f"ASR 失败：{exc}")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存 ASR 结果失败：{exc}") from exc

    # 3) DeepSeek 槽位提取
    try:
        slot_result = await extract_locations(asr["text"], settings)
        slots = slot_result["slots"]
        slots_saved = save_slots_result(
            settings.storage_path,
            stem=stem,
            slots=slots,
            raw_response=slot_result.get("raw_response"),
        )
        log_zh(f"地址槽位已落盘：{slots_saved['json_filename']}")
    except DeepSeekError as exc:
        log_zh(f"DeepSeek 槽位提取失败：{exc}")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存槽位结果失败：{exc}") from exc

    # 4) 高德 MCP
    try:
        amap_client = AmapMCPClient(settings)
        amap_result = await amap_client.recommend_meeting_places(slots)
        mcp_saved = save_mcp_transcript(
            settings.storage_path,
            stem=stem,
            transcript=amap_result["mcp_transcript"],
            result_summary={
                "summary": amap_result["summary"],
                "midpoint": amap_result.get("midpoint"),
                "tool_names": amap_result.get("tool_names"),
                "my_geocode": amap_result.get("my_geocode"),
                "friend_geocode": amap_result.get("friend_geocode"),
                "around_search": amap_result.get("around_search"),
            },
        )
        log_zh(f"高德 MCP 收发日志已落盘：{mcp_saved['json_filename']}")
    except AmapMCPError as exc:
        log_zh(f"高德 MCP 失败：{exc}")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存 MCP 日志失败：{exc}") from exc
    except Exception as exc:  # noqa: BLE001
        log_zh(f"高德 MCP 异常：{exc}")
        raise HTTPException(status_code=502, detail=f"高德 MCP 调用异常：{exc}") from exc

    # 5) DeepSeek 整合回答
    try:
        answer_result = await compose_answer(
            asr_text=asr["text"],
            slots=slots,
            amap_summary=amap_result["summary"],
            settings=settings,
        )
        answer = answer_result["answer"]
        answer_saved = save_answer_result(
            settings.storage_path,
            stem=stem,
            answer=answer,
            raw_response=answer_result.get("raw_response"),
        )
        log_zh(f"整合回答已落盘：{answer_saved['text_filename']}")
    except DeepSeekError as exc:
        log_zh(f"DeepSeek 回答整合失败：{exc}")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存回答失败：{exc}") from exc

    # 6) 百炼 Qwen TTS
    try:
        tts = await synthesize_speech(answer, settings)
        tts_saved = save_tts_result(
            settings.storage_path,
            stem=stem,
            audio_bytes=tts["audio_bytes"],
            mime_type=tts["mime_type"],
            raw_response=tts.get("raw_response"),
        )
        log_zh(f"TTS 音频已落盘：{tts_saved['audio_filename']}")
    except BailianTTSError as exc:
        log_zh(f"百炼 TTS 失败：{exc}")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"保存 TTS 失败：{exc}") from exc

    log_zh("本轮链路完成（含 TTS），准备返回前端")

    return {
        "ok": True,
        "text": answer,
        "answer": answer,
        "asr_text": asr["text"],
        "slots": slots,
        "amap_summary": amap_result["summary"],
        "filename": saved["filename"],
        "asr_text_filename": asr_saved["text_filename"],
        "slots_filename": slots_saved["json_filename"],
        "mcp_log_filename": mcp_saved["json_filename"],
        "answer_filename": answer_saved["text_filename"],
        "tts_filename": tts_saved["audio_filename"],
        "audio_mime": tts["mime_type"],
        "audio_base64": tts["audio_base64"],
        "request_id": asr.get("request_id"),
    }
