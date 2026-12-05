from __future__ import annotations

import json
import re
from typing import Any

from app.config import Settings
from app.services.log_zh import log_zh
from app.services.proxy import clear_proxy_env_vars


class AmapMCPError(RuntimeError):
    pass


def _load_mcp():
    try:
        import httpx2
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client
    except ModuleNotFoundError as exc:
        missing = getattr(exc, "name", None) or str(exc)
        raise AmapMCPError(
            f"MCP 依赖缺失（{missing}）。请在 backend 虚拟环境执行："
            "python -m pip install -r requirements.txt"
        ) from exc
    return httpx2, Client, streamable_http_client


def _to_plain(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        try:
            return value.model_dump()
        except TypeError:
            return value.model_dump(mode="json")  # type: ignore[call-arg]
    if hasattr(value, "dict"):
        return value.dict()
    if isinstance(value, list):
        return [_to_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_plain(item) for key, item in value.items()}
    if hasattr(value, "text") and hasattr(value, "type"):
        return {"type": getattr(value, "type", None), "text": getattr(value, "text", None)}
    return value


def _tool_text(result: Any) -> str:
    payload = _to_plain(result)
    if isinstance(payload, dict):
        content = payload.get("content")
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get("text"):
                    parts.append(str(item["text"]))
                elif isinstance(item, str):
                    parts.append(item)
            if parts:
                return "\n".join(parts)
        structured = payload.get("structuredContent") or payload.get("structured_content")
        if structured is not None:
            return json.dumps(structured, ensure_ascii=False)
    return json.dumps(payload, ensure_ascii=False)


def _parse_location(geo_text: str) -> str | None:
    """从 maps_geo 文本结果里尽量抽出 location=经度,纬度。"""
    try:
        data = json.loads(geo_text)
    except json.JSONDecodeError:
        data = None

    if isinstance(data, dict):
        if isinstance(data.get("location"), str) and data["location"]:
            return data["location"]
        results = data.get("geocodes") or data.get("results") or []
        if isinstance(results, list) and results:
            first = results[0]
            if isinstance(first, dict) and first.get("location"):
                return str(first["location"])

    match = re.search(r"(\d{2,3}\.\d+)\s*,\s*(\d{2,3}\.\d+)", geo_text)
    if match:
        return f"{match.group(1)},{match.group(2)}"
    return None


def _midpoint(loc_a: str, loc_b: str) -> str:
    lon1, lat1 = [float(x) for x in loc_a.split(",")]
    lon2, lat2 = [float(x) for x in loc_b.split(",")]
    return f"{(lon1 + lon2) / 2:.6f},{(lat1 + lat2) / 2:.6f}"


class AmapMCPClient:
    """本地 MCP Client，连接远端高德 Streamable HTTP MCP Server。"""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.transcript: list[dict[str, Any]] = []

    def _server_url(self) -> str:
        key = (self.settings.amap_maps_api_key or "").strip()
        if not key or key.startswith("请替换"):
            raise AmapMCPError("请先在 backend/.env 中配置有效的 AMAP_MAPS_API_KEY")

        base = (self.settings.amap_mcp_url or "").strip()
        if not base:
            base = "https://mcp.amap.com/mcp"
        if "key=" in base:
            return base
        joiner = "&" if "?" in base else "?"
        return f"{base}{joiner}key={key}"

    def _record(self, direction: str, method: str, payload: Any) -> None:
        self.transcript.append(
            {
                "direction": direction,
                "method": method,
                "payload": _to_plain(payload),
            }
        )

    async def recommend_meeting_places(self, slots: dict[str, str]) -> dict[str, Any]:
        my_location = slots.get("my_location") or ""
        friend_location = slots.get("friend_location") or ""
        city = slots.get("city") or ""

        if not my_location or not friend_location:
            raise AmapMCPError(
                f"地址槽位不完整，无法调用高德：my_location={my_location!r}, friend_location={friend_location!r}"
            )

        server_url = self._server_url()
        log_zh(f"高德 MCP 连接开始：{server_url.split('key=')[0]}key=***")

        httpx2, Client, streamable_http_client = _load_mcp()
        clear_proxy_env_vars()

        timeout = httpx2.Timeout(30.0, read=float(self.settings.amap_mcp_timeout_seconds))
        async with httpx2.AsyncClient(timeout=timeout, trust_env=False) as http_client:
            transport = streamable_http_client(server_url, http_client=http_client)
            async with Client(transport) as client:
                self._record(
                    "request",
                    "initialize",
                    {
                        "clientInfo": {"name": "easy-func-backend", "version": "0.1.0"},
                        "url": server_url.split("key=")[0] + "key=***",
                    },
                )
                self._record(
                    "response",
                    "initialize",
                    {
                        "server_info": _to_plain(getattr(client, "server_info", None)),
                        "protocol_version": getattr(client, "protocol_version", None),
                    },
                )
                log_zh("高德 MCP initialize 完成")

                self._record("request", "tools/list", {})
                tools_result = await client.list_tools()
                self._record("response", "tools/list", tools_result)
                tool_names = [tool.name for tool in tools_result.tools]
                log_zh(f"高德 MCP tools/list 完成：共 {len(tool_names)} 个工具 → {tool_names}")

                my_geo = await self._call_tool(
                    client,
                    "maps_geo",
                    {"address": my_location, "city": city} if city else {"address": my_location},
                )
                friend_geo = await self._call_tool(
                    client,
                    "maps_geo",
                    {"address": friend_location, "city": city}
                    if city
                    else {"address": friend_location},
                )

                my_loc = _parse_location(my_geo["text"])
                friend_loc = _parse_location(friend_geo["text"])
                log_zh(f"高德地理编码结果：我={my_loc}，朋友={friend_loc}")

                around = None
                midpoint = None
                if my_loc and friend_loc:
                    midpoint = _midpoint(my_loc, friend_loc)
                    around = await self._call_tool(
                        client,
                        "maps_around_search",
                        {
                            "keywords": self.settings.amap_meet_keywords,
                            "location": midpoint,
                            "radius": self.settings.amap_meet_radius_meters,
                        },
                    )
                    log_zh(f"高德周边搜索完成：中点={midpoint}")
                else:
                    log_zh("高德周边搜索跳过：未能解析出双方经纬度")

        summary = self._build_summary(
            my_location=my_location,
            friend_location=friend_location,
            my_loc=my_loc,
            friend_loc=friend_loc,
            midpoint=midpoint,
            around_text=(around or {}).get("text", ""),
        )

        return {
            "summary": summary,
            "my_geocode": my_geo,
            "friend_geocode": friend_geo,
            "midpoint": midpoint,
            "around_search": around,
            "tool_names": tool_names,
            "mcp_transcript": self.transcript,
        }

    async def _call_tool(
        self,
        client: Any,
        name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        req = {"name": name, "arguments": arguments}
        self._record("request", f"tools/call:{name}", req)
        log_zh(f"高德 MCP 调用 {name}：{json.dumps(arguments, ensure_ascii=False)}")

        result = await client.call_tool(name, arguments)
        plain = _to_plain(result)
        text = _tool_text(result)
        self._record("response", f"tools/call:{name}", plain)
        log_zh(f"高德 MCP 返回 {name}：{text[:300]}")

        if getattr(result, "isError", False):
            raise AmapMCPError(f"高德工具 {name} 返回错误：{text}")

        return {"name": name, "arguments": arguments, "text": text, "raw": plain}

    def _build_summary(
        self,
        *,
        my_location: str,
        friend_location: str,
        my_loc: str | None,
        friend_loc: str | None,
        midpoint: str | None,
        around_text: str,
    ) -> str:
        lines = [
            f"已提取位置：我在{my_location}，朋友在{friend_location}。",
        ]
        if my_loc:
            lines.append(f"我方坐标：{my_loc}")
        if friend_loc:
            lines.append(f"朋友坐标：{friend_loc}")
        if midpoint:
            lines.append(f"中点坐标：{midpoint}")
        if around_text:
            lines.append("周边会面候选：")
            lines.append(around_text[:1200])
        return "\n".join(lines)
