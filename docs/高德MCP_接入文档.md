# 高德地图 MCP Server · 接入文档整理

> 整理目的：为本项目后续「相遇地点推荐」接入高德 MCP 提供依据。  
> 本文件**只整理官方接入规范**，不包含业务代码实现。  
> 资料截至检索时的官方文档（2026）。

## 官方入口

| 文档 | 链接 |
| --- | --- |
| 产品概述 | https://developer.amap.com/api/mcp-server/summary |
| 快速接入 | https://developer.amap.com/api/mcp-server/gettingstarted |
| 创建应用和 Key | https://developer.amap.com/api/mcp-server/create-project-and-key |
| 更新日志 | https://developer.amap.com/api/mcp-server/changelog |
| npm 包（Node.js I/O） | https://www.npmjs.com/package/@amap/amap-maps-mcp-server |

---

## 1. 产品定位（官方摘要）

高德地图 MCP Server 通过 MCP 协议，把高德位置服务能力开放给大模型 / Agent 客户端（如 Cursor、Claude、Cline 等）。

能力演进：

- **2025-03**：上线，覆盖地理编码、路径规划、搜索、天气等 **12 大核心服务**
- **2025-04/05**：与高德地图 App 打通，新增专属地图、导航唤端、打车唤端等能力
- **2025-06**：提供通用 **Streamable HTTP** 接入
- **2026-03-17**：**下线通用级 SSE 协议** MCP 服务方案（新接入勿再用 SSE）

---

## 2. 鉴权方式

### 2.1 Key 类型

必须使用高德开放平台 **Web 服务** Key：

1. 登录 [高德开放平台控制台](https://console.amap.com/)
2. 【应用管理】→【创建新应用】
3. 【添加 Key】→ 服务平台选择 **Web 服务**
4. 创建成功后获得 **Key**（以及安全密钥；MCP 接入主要使用 Key）

### 2.2 鉴权传递方式

官方支持两种形态，本质都是把 Web 服务 Key 交给 MCP Server：

| 接入方式 | 鉴权位置 | 说明 |
| --- | --- | --- |
| Streamable HTTP（推荐） | URL Query：`key=` | `https://mcp.amap.com/mcp?key=<YOUR_KEY>` |
| Node.js I/O（stdio） | 环境变量 | `AMAP_MAPS_API_KEY=<YOUR_KEY>` |

注意：

- Key 会消耗对应 Web 服务配额，受控台用量与计费规则约束
- Key 属于敏感信息，应放入后端配置（如本项目 `.env`），不要提交到公开仓库或写进前端

---

## 3. 连接方式

官方当前明确支持两种接入方式，**推荐 Streamable HTTP**。

### 3.1 方式 A：Streamable HTTP（推荐）

适用于任意支持 MCP 的客户端。官方示例（Cursor）：

```json
{
  "mcpServers": {
    "amap-maps-streamableHTTP": {
      "url": "https://mcp.amap.com/mcp?key=您在高德官网上申请的key"
    }
  }
}
```

要点：

- 服务端点：`https://mcp.amap.com/mcp`
- 鉴权参数：`?key=...`
- 协议：MCP over **Streamable HTTP**
- 官方已于 2026-03-17 **下线通用 SSE**；历史文档中的 `https://mcp.amap.com/sse?key=...` **不再作为新接入推荐**

### 3.2 方式 B：Node.js I/O（本地 stdio 进程）

通过官方 npm 包在本地拉起 MCP Server：

前置要求（官方提示）：

- Node.js **v22.14.0 及以上**
- npm 镜像建议为官方源：`https://registry.npmjs.org/`

配置示例：

```json
{
  "mcpServers": {
    "amap-maps": {
      "command": "npx",
      "args": ["-y", "@amap/amap-maps-mcp-server"],
      "env": {
        "AMAP_MAPS_API_KEY": "您在高德官网上申请的key"
      }
    }
  }
}
```

包名：`@amap/amap-maps-mcp-server`

### 3.3 对本项目的含义（仅规划，本步不实现）

后续后端若要程序化调用高德 MCP，优先评估：

1. **托管 Streamable HTTP**：后端作为 MCP Client 连接 `https://mcp.amap.com/mcp?key=...`
2. 或 **本地 stdio**：后端拉起 `@amap/amap-maps-mcp-server` 再通过 MCP Client 调工具

Key 建议放入 `backend/.env`，例如预留：

- `AMAP_MAPS_API_KEY`
- `AMAP_MCP_URL`（若走托管 HTTP）

---

## 4. 可用工具 / 能力列表

说明：

- 官方概述页以「能力介绍」描述输入输出
- 社区/平台对托管服务常见 MCP tool 名称如下（`maps_*` 系列）
- 2025-04 后托管端额外提供与 App 联动的唤端类工具（如专属地图）

### 4.1 位置基础能力（首发 12 大核心之一部分）

| 能力 | 常见 Tool 名 | 输入 | 输出 |
| --- | --- | --- | --- |
| 地理编码 | `maps_geo` | `address`（必填），`city`（可选） | `location`（经纬度） |
| 逆地理编码 | `maps_regeocode` | `location`（经纬度） | `addressComponent`（省市区等） |
| IP 定位 | `maps_ip_location` | `IP` | `province` / `city` / `adcode` |
| 天气查询 | `maps_weather` | `city`（城市名或 adcode） | `forecasts`（预报天气） |

### 4.2 路径规划与测距

| 能力 | 常见 Tool 名 | 输入 | 输出 / 限制 |
| --- | --- | --- | --- |
| 骑行路径规划 | `maps_bicycling` | `origin`, `destination` | `distance` / `duration` / `steps`；最大约 500km |
| 步行路径规划 | `maps_direction_walking` | `origin`, `destination` | `origin` / `destination` / `paths`；约 100km 内 |
| 驾车路径规划 | `maps_direction_driving` | `origin`, `destination` | `origin` / `destination` / `paths` |
| 公交路径规划 | `maps_direction_transit_integrated` | `origin`, `destination`, `city`, `cityd` | `distance` / `transits` 等；跨城需起终点城市 |
| 距离测量 | `maps_distance` | `origins`, `destination` | `distance` / `duration` 等 |

坐标约定：一般为高德经纬度，格式常为 `经度,纬度`。

### 4.3 地点搜索

| 能力 | 常见 Tool 名 | 输入 | 输出 |
| --- | --- | --- | --- |
| 关键词搜索 | `maps_text_search` | `keywords`（必填），`city`（可选） | `suggestion` / `pois` |
| 周边搜索 | `maps_around_search` | `keywords`, `location`，`radius`（可选） | `pois` |
| 详情搜索 | `maps_search_detail` | POI ID（来自关键词/周边搜索） | POI 详细信息（地址、坐标、商圈、类型等） |

### 4.4 与高德 App 联动（托管升级能力）

官方概述中的联动能力：

| 能力 | 说明 | 输入 | 输出 |
| --- | --- | --- | --- |
| 生成专属地图 | 将行程导入高德地图生成私有地图 | 行程名称、行程详情（每日描述、途径点） | 专属地图唤端链接 |
| 导航到目的地 | 按目的地坐标启动导航 | 目的地经纬度 | 高德导航唤端链接 |
| 打车 | 按起终点发起打车 | `origin`, `destination` | 高德打车唤端链接 |

更新日志提到对应 MCP Tools 示例名：`personal_map`（专属地图）。具体 tool schema 以客户端连接后 `tools/list` 返回为准。

---

## 5. 与本项目「相遇地点推荐」相关的工具优先级（规划）

结合当前业务（两人位置 → 推荐相遇点），后续实现时大概率优先用：

1. **`maps_geo`**：把 ASR / DeepSeek 抽出的地点文本转成经纬度  
2. **`maps_distance` / 路径规划工具**：评估两人到候选点的成本  
3. **`maps_around_search` / `maps_text_search`**：在中间区域搜咖啡馆、商场等会面 POI  
4. **`maps_search_detail`**：补全候选点详情  
5. （可选）导航 / 专属地图唤端：给用户可点击的高德 App 链接  

DeepSeek 槽位提取仍在高德调用之前；高德结果再交给 DeepSeek 生成自然语言回答。

---

## 6. 接入检查清单（后续开发用）

- [ ] 已申请高德开放平台账号  
- [ ] 已创建应用，并添加 **Web 服务** Key  
- [ ] 已确认使用 **Streamable HTTP**（不要再接已下线的通用 SSE）  
- [ ] Key 仅放后端配置，不进前端  
- [ ] 用 MCP Client 拉一次 `tools/list`，核对当前账号可见的真实工具名与参数 schema  
- [ ] 确认配额足够覆盖地理编码 + 搜索 + 测距/路径调用  

---

## 7. 参考摘录：官方快速接入配置原文结构

**Streamable HTTP**

- Server 名示例：`amap-maps-streamableHTTP`
- URL：`https://mcp.amap.com/mcp?key=...`

**Node.js I/O**

- Server 名示例：`amap-maps`
- command：`npx`
- args：`["-y", "@amap/amap-maps-mcp-server"]`
- env：`AMAP_MAPS_API_KEY`

---

## 8. 备注

1. 官方概述页按「能力」描述；MCP 实际 `name` 字段以连接后工具列表为准。  
2. 若官方后续再次调整传输协议，以 [更新日志](https://developer.amap.com/api/mcp-server/changelog) 与 [快速接入](https://developer.amap.com/api/mcp-server/gettingstarted) 为准。  
3. 本步按你的要求**未编写任何业务代码**；确认文档无误后，再进入后端接入实现。
