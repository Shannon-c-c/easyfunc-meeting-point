# 相会点（easy-func）

语音描述两人位置 → 转写 → 抽取地点 → 高德推荐见面点 → 生成回复并播报。

- 前端：React + Vite（端口 `5175`）
- 后端：FastAPI（端口 `8007`）
- 能力：阿里云百炼 ASR/TTS、DeepSeek、高德 MCP

## 准备

- Python 3.10+
- Node.js 18+
- 账号与 Key：
  - 阿里云百炼 `BAILIAN_API_KEY`（ASR + TTS）
  - DeepSeek `DEEPSEEK_API_KEY`
  - 高德 **Web 服务** Key → `AMAP_MAPS_API_KEY`（不要用「Web 端」Key）

## 配置环境变量

密钥只放在本地 `backend/.env`，**不要提交到 Git**。仓库里只有空 Key 的示例文件。

```powershell
cd backend
copy .env.example .env
```

用编辑器打开 `backend/.env`，至少填好：

```env
BAILIAN_API_KEY=你的百炼Key
DEEPSEEK_API_KEY=你的DeepSeekKey
AMAP_MAPS_API_KEY=你的高德Web服务Key
```

其余项可先保持 `.env.example` 默认值。

## 启动后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.main
```

健康检查：打开 http://127.0.0.1:8007/health

运行产物写在 `backend/Storage/`（已忽略，勿提交）。

## 启动前端

新开一个终端：

```powershell
cd frontend
npm install
npm run dev
```

浏览器打开 http://127.0.0.1:5175  
前端会把 `/api` 代理到后端 `8007`。

## 使用流程

1. 在页面录音或上传音频（描述两人分别在哪、想在附近见面）
2. 后端流水线：ASR → DeepSeek 抽槽位 → 高德 MCP 推荐 → DeepSeek 组织回答 → TTS
3. 页面展示文本，并播放语音回复

## 常见问题

- **高德报 Key 类型不匹配**：换成控制台里的「Web 服务」Key。
- **TTS 返回 403**：多半是百炼免费额度用尽，到控制台查用量/开通计费。
- **前端连不上后端**：先确认 `8007` 已启动，再访问前端 `5175`。

## 目录

```
backend/          FastAPI 服务与 .env
frontend/         React 页面
docs/             接口说明文档
```
