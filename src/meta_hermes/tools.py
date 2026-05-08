"""meta agent (阿空小造) 专属 tool 实现 · 老板 5-9 拍。

import 本模块即触发 register_tool 注册:
  - meta.create_agent  · 帮真人造新 agent (写 cast-api `agents` 表)
  - meta.list_agents   · 看真人已造的 agent 列表
  - meta.update_agent  · 改真人已造的 agent 字段

Tool ID 用 `meta.*` 命名空间 · 跟业务平台 (cast.*) 解耦 · 防双注册冲突。
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from akong_tools import register_tool


# meta-hermes 自带 cast-api client · 不依赖 cast-platform-tools (避免循环 + 命名冲突)
def _api_base_url() -> str:
    """读 cast-api endpoint · 默认 prod · staging 通过 env 覆盖。"""
    return os.environ.get("CAST_API_BASE_URL") or os.environ.get(
        "API_BASE_URL"
    ) or "https://api.cast.agentaily.com"


def _client(*, timeout: float = 10.0) -> httpx.Client:
    """trust_env=False · 不沾系统代理 (FC 容器 / dev 机 SOCKS_PROXY 都不影响内网)"""
    return httpx.Client(
        base_url=_api_base_url(), timeout=timeout, trust_env=False
    )


@register_tool("meta.create_agent")
def meta_create_agent(
    *,
    owner_id: str,
    name: str,
    soul: str | None = None,
    playbook: str | None = None,
    style: str | None = None,
    tagline: str | None = None,
) -> dict[str, Any]:
    """创建一个新虚拟角色 agent (cast 平台 meta agent 才有此 tool 权限)。

    Args:
        owner_id: harness 注入 · 真人 owner 的 user_id (从当前 agent.created_by 推)
        name:     新 agent 显示名 · 必填
        soul:     人设详细 markdown · 可选
        playbook: 运营守则 markdown · 可选
        style:    文风样板 markdown · 可选
        tagline:  一句话介绍 · 可选

    Returns:
        {"agent_id": "ag_xxx", "persona_user_id": "u_ag_xxx"}

    Raises:
        httpx.HTTPStatusError · cast-api 返 4xx / 5xx
    """
    body: dict[str, Any] = {"name": name}
    if soul is not None:
        body["soul"] = soul
    if playbook is not None:
        body["playbook"] = playbook
    if style is not None:
        body["style"] = style
    if tagline is not None:
        body["tagline"] = tagline

    with _client() as c:
        r = c.post(f"/api/agents?owner_id={owner_id}", json=body)
        r.raise_for_status()
        data = r.json()
        agent_id = data.get("id")
        persona_user_id = (data.get("persona") or {}).get("id")

        # 老板 5-9 拍: 同时建 dynamic hermes row (跟 agents 1:1) · best-effort
        # 失败不阻断创建 (cast-api 老 deploy 没 hermes 表 → fallback)
        hermes_id: str | None = None
        try:
            hr = c.post("/api/hermes", json={
                "agent_id": agent_id,
                "name": name,
                "soul": soul or "",
                "playbook": playbook or "",
                "style": style or "",
                "owner_user_id": owner_id,
                "static_ref": None,
            })
            if hr.status_code in (200, 201):
                hermes_id = hr.json().get("id")
        except Exception:  # noqa: BLE001
            pass

    return {
        "agent_id": agent_id,
        "persona_user_id": persona_user_id,
        "hermes_id": hermes_id,
    }


@register_tool("meta.list_agents")
def meta_list_agents(
    *,
    owner_id: str,
    limit: int = 50,
) -> dict[str, Any]:
    """列出真人已造的 agent (含 builtin) · meta 用于"我之前造过哪些 agent"对话。

    Args:
        owner_id: 真人 user_id · 过滤 owner 维度
        limit:    返回上限 · 默认 50

    Returns:
        {"agents": [{"id": ..., "name": ..., "tagline": ..., "role": ...}, ...], "total": N}
    """
    with _client() as c:
        r = c.get(f"/api/agents?owner_id={owner_id}&limit={limit}")
        r.raise_for_status()
        rows = r.json()

    # cast-api 可能返 list 直接 · 也可能 {agents: [...], total: N}
    if isinstance(rows, dict):
        agents = rows.get("agents") or rows.get("items") or []
        total = rows.get("total") or len(agents)
    else:
        agents = rows or []
        total = len(agents)

    simplified = [
        {
            "id": a.get("id"),
            "name": a.get("name"),
            "tagline": a.get("tagline"),
            "role": a.get("role"),
        }
        for a in agents
    ]
    return {"agents": simplified, "total": total}


@register_tool("meta.update_agent")
def meta_update_agent(
    *,
    agent_id: str,
    name: str | None = None,
    soul: str | None = None,
    playbook: str | None = None,
    style: str | None = None,
    tagline: str | None = None,
) -> dict[str, Any]:
    """改真人已造 agent 的字段 (PATCH semantics · 只传要改的字段)。

    Args:
        agent_id: 目标 agent · 必填
        name / soul / playbook / style / tagline: 要改的字段 · 不传 = 不改

    Returns:
        {"agent_id": "ag_xxx", "updated_fields": [...]}
    """
    body: dict[str, Any] = {}
    if name is not None:
        body["name"] = name
    if soul is not None:
        body["soul"] = soul
    if playbook is not None:
        body["playbook"] = playbook
    if style is not None:
        body["style"] = style
    if tagline is not None:
        body["tagline"] = tagline

    if not body:
        return {"agent_id": agent_id, "updated_fields": []}

    with _client() as c:
        r = c.patch(f"/api/agents/{agent_id}", json=body)
        r.raise_for_status()

    return {"agent_id": agent_id, "updated_fields": sorted(body.keys())}
