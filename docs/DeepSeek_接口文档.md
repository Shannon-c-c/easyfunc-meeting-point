# DeepSeek API · 本项目相关接口规范

> 整理范围：当前链路用于 **ASR 文本槽位提取**（抽出两人位置）的 Chat Completions 调用。  
> 官方入口：[首次调用 API](https://api-docs.deepseek.com/zh-cn/) · [Chat Completions](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/)

---

## 1. 基本信息

| 项 | 值 |
| --- | --- |
| 协议兼容 | OpenAI / Anthropic 兼容 |
| OpenAI base_url | `https://api.deepseek.com` |
| Chat Completions | `POST https://api.deepseek.com/chat/completions` |
| 鉴权 | `Authorization: Bearer <API_KEY>` |
| 推荐模型 | `deepseek-flash`（也可 `deepseek-v4-pro`） |

申请 Key：在 DeepSeek 开放平台创建 API Key。

本项目约定：

- 配置只从 `backend/.env` 读取
- 使用 **HTTP** 调用（`httpx`），不依赖 OpenAI SDK
- 调用前清除代理环境变量，并 `trust_env=False`

---

## 2. 请求格式（Chat Completions）

### 2.1 请求头

| Header | 值 |
| --- | --- |
| `Authorization` | `Bearer <DEEPSEEK_API_KEY>` |
| `Content-Type` | `application/json` |

### 2.2 常用请求体字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `model` | 是 | `deepseek-flash` 或 `deepseek-v4-pro` |
| `messages` | 是 | 对话消息列表（`system` / `user` / `assistant` …） |
| `stream` | 否 | 本项目用 `false` |
| `temperature` | 否 | 槽位提取建议偏低（如 `0`） |
| `response_format` | 否 | `{ "type": "json_object" }` 强制 JSON |
| `thinking` | 否 | `{ "type": "enabled" \| "disabled" }`；槽位提取建议 `disabled` |
| `max_tokens` | 否 | 限制输出长度 |

### 2.3 cURL 示例

```bash
curl https://api.deepseek.com/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${DEEPSEEK_API_KEY}" \
  -d '{
    "model": "deepseek-flash",
    "messages": [
      {"role": "system", "content": "You are a helpful assistant."},
      {"role": "user", "content": "Hello!"}
    ],
    "thinking": {"type": "disabled"},
    "stream": false
  }'
```

### 2.4 成功响应（关键）

识别文本路径：

```text
choices[0].message.content
```

```json
{
  "id": "...",
  "object": "chat.completion",
  "model": "deepseek-flash",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "..."
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 7,
    "completion_tokens": 11,
    "total_tokens": 18
  }
}
```

---

## 3. 本项目槽位提取约定

### 3.1 目标

从 ASR 文本中提取两个地址槽位，供高德 MCP 使用：

```json
{
  "my_location": "太阳宫",
  "friend_location": "西单",
  "city": "北京"
}
```

| 字段 | 含义 |
| --- | --- |
| `my_location` | 用户自己的位置 |
| `friend_location` | 朋友的位置 |
| `city` | 城市（能推断则填，否则可空字符串） |

### 3.2 调用策略

- `model`：`DEEPSEEK_MODEL`（默认 `deepseek-flash`）
- `response_format.type`：`json_object`
- `thinking.type`：`disabled`（结构化抽取，无需长思考）
- system / user 提示词明确要求**只输出 JSON**

### 3.3 本项目 `.env` 配置项

| 配置项 | 含义 |
| --- | --- |
| `DEEPSEEK_API_KEY` | API Key |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | 默认 `deepseek-flash` |
| `DEEPSEEK_TIMEOUT_SECONDS` | HTTP 超时 |

落盘：

- `{stem}.slots.json`：提取结果 + 原始响应摘要

---

## 4. 与整条链路的位置

```text
音频 → 百炼 ASR → DeepSeek 槽位提取 → 高德 MCP（地理编码/周边搜索等）→（后续）回答生成 / TTS
```

参考：

- https://api-docs.deepseek.com/zh-cn/
- https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/
