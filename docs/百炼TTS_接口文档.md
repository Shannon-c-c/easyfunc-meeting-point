# 阿里云百炼 · Qwen TTS 接口规范（本项目）

> 用于「DeepSeek 生成回答 → 语音播报」。  
> 官方参考：[Qwen-TTS HTTP API](https://help.aliyun.com/zh/model-studio/qwen-tts-api) · [非实时语音合成](https://help.aliyun.com/zh/model-studio/non-realtime-tts-user-guide)

---

## 1. 本项目采用模型

| 项 | 值 |
| --- | --- |
| 模型 | `qwen3-tts-flash` |
| 调用方式 | HTTP（不使用 SDK） |
| 默认音色 | `Cherry` |
| 语种 | `Chinese` |

说明：同属百炼 Qwen 语音能力；也可用 CosyVoice / Qwen-Audio-TTS 另一套 SpeechSynthesizer 地址，本项目优先与 ASR 相同的 multimodal-generation 入口，便于共用 Key。

---

## 2. HTTP 接口（与官方 curl 一致）

### URL

```text
POST https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation
```

### 请求头

| Header | 值 |
| --- | --- |
| `Authorization` | `Bearer <BAILIAN_API_KEY>` |
| `Content-Type` | `application/json` |

### 请求体（非流式）

```json
{
  "model": "qwen3-tts-flash",
  "input": {
    "text": "要朗读的中文内容",
    "voice": "Cherry",
    "language_type": "Chinese"
  }
}
```

约束：`text` 最长约 600 字符。

### 成功响应（关键）

```json
{
  "output": {
    "finish_reason": "stop",
    "audio": {
      "data": "",
      "url": "https://dashscope-result-....wav?...",
      "id": "audio_...",
      "expires_at": 1766113409
    }
  },
  "request_id": "..."
}
```

本项目策略：

1. 读取 `output.audio.url`  
2. 再 HTTP 下载音频字节  
3. 若 `data` 有 Base64 则也可直接解码  
4. 保存到 `Storage/{stem}.tts.wav`，并把 Base64 回给前端播放  

---

## 3. 本项目 `.env` 配置

| 配置项 | 含义 |
| --- | --- |
| `BAILIAN_API_KEY` | 与 ASR 共用 |
| `BAILIAN_TTS_URL` | 默认 multimodal-generation 地址 |
| `BAILIAN_TTS_MODEL` | 默认 `qwen3-tts-flash` |
| `BAILIAN_TTS_VOICE` | 默认 `Cherry` |
| `BAILIAN_TTS_LANGUAGE` | 默认 `Chinese` |
| `BAILIAN_TTS_TIMEOUT_SECONDS` | 超时 |

---

## 4. 在整条链路中的位置

```text
ASR → DeepSeek 抽槽位 → 高德 MCP → DeepSeek 整合回答 → 百炼 Qwen TTS → 前端播放
```
