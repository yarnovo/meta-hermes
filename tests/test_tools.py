"""meta-hermes tools + sync_meta · mock cast-api 测。"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from akong_tools import (
    all_registered_tools,
    get_registered_tool,
)

import meta_hermes
from meta_hermes import sync_meta, load_meta_yaml, META_AGENT_ID, tools


# ---------- 1. import 即触发 register_tool ----------


def test_import_registers_three_meta_tools() -> None:
    """import meta_hermes 触发 3 个 meta.* tool 注册到全局 registry"""
    registered = all_registered_tools()
    assert "meta.create_agent" in registered
    assert "meta.list_agents" in registered
    assert "meta.update_agent" in registered


def test_meta_create_agent_registered_callable() -> None:
    fn = get_registered_tool("meta.create_agent")
    assert fn is not None
    assert callable(fn)


# ---------- 2. meta.create_agent · mock cast-api ----------


def _patched_client(monkeypatch: pytest.MonkeyPatch, transport: httpx.MockTransport) -> None:
    """覆盖 tools._client 用 MockTransport · 不打真 HTTP"""
    def _mock_client(*, timeout: float = 10.0) -> httpx.Client:
        return httpx.Client(
            base_url="http://test", timeout=timeout, transport=transport
        )

    monkeypatch.setattr(tools, "_client", _mock_client)


def test_meta_create_agent_posts_to_cast_api(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, list] = {"reqs": []}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["reqs"].append({
            "url": str(req.url),
            "method": req.method,
            "body": req.content.decode("utf-8"),
        })
        path = req.url.path
        if path == "/api/agents" and req.method == "POST":
            return httpx.Response(
                201,
                json={
                    "id": "ag_user_xiaomao",
                    "persona": {"id": "u_ag_xiaomao"},
                },
            )
        if path == "/api/hermes" and req.method == "POST":
            return httpx.Response(201, json={"id": "hm_for_xiaomao", "agent_id": "ag_user_xiaomao"})
        return httpx.Response(404, json={"detail": "unmocked"})

    _patched_client(monkeypatch, httpx.MockTransport(handler))

    result = tools.meta_create_agent(
        owner_id="u_yarnb",
        name="小喵",
        soul="我是小喵",
        playbook="规则 1: 萌",
        style="嘤嘤嘤",
        tagline="萌系客服",
    )

    # 第一个请求: POST /api/agents
    first = captured["reqs"][0]
    assert first["method"] == "POST"
    assert "owner_id=u_yarnb" in first["url"]
    assert "/api/agents" in first["url"]
    body_str = first["body"]
    assert "小喵" in body_str
    assert "我是小喵" in body_str

    # 第二个请求: POST /api/hermes (best-effort · 创 hermes row)
    assert len(captured["reqs"]) == 2
    second = captured["reqs"][1]
    assert second["url"].endswith("/api/hermes")
    assert "ag_user_xiaomao" in second["body"]

    assert result == {
        "agent_id": "ag_user_xiaomao",
        "persona_user_id": "u_ag_xiaomao",
        "hermes_id": "hm_for_xiaomao",
    }


def test_meta_create_agent_hermes_failure_does_not_break(monkeypatch: pytest.MonkeyPatch) -> None:
    """cast-api 没 hermes 表 (老 deploy) → POST /api/hermes 返 404 → create 还是成功 · hermes_id=None"""

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/agents":
            return httpx.Response(201, json={
                "id": "ag_x",
                "persona": {"id": "u_ag_x"},
            })
        return httpx.Response(404, json={"detail": "no hermes endpoint"})

    _patched_client(monkeypatch, httpx.MockTransport(handler))
    result = tools.meta_create_agent(owner_id="u01", name="test")
    assert result["agent_id"] == "ag_x"
    assert result["hermes_id"] is None  # best-effort failed silently


def test_meta_create_agent_raises_on_4xx(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(422, json={"detail": "invalid"})
    )
    _patched_client(monkeypatch, transport)

    with pytest.raises(httpx.HTTPStatusError):
        tools.meta_create_agent(owner_id="u_yarnb", name="")


# ---------- 3. meta.list_agents ----------


def test_meta_list_agents_simplifies_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["url"] = str(req.url)
        return httpx.Response(
            200,
            json=[
                {
                    "id": "ag_a",
                    "name": "A",
                    "tagline": "AA",
                    "role": "normal",
                    "soul": "long...",
                    "playbook": "long...",
                },
                {
                    "id": "ag_b",
                    "name": "B",
                    "tagline": "BB",
                    "role": "meta",
                },
            ],
        )

    _patched_client(monkeypatch, httpx.MockTransport(handler))

    result = tools.meta_list_agents(owner_id="u_yarnb", limit=10)
    assert captured["url"].endswith("?owner_id=u_yarnb&limit=10")
    assert result["total"] == 2
    assert result["agents"][0] == {
        "id": "ag_a",
        "name": "A",
        "tagline": "AA",
        "role": "normal",
    }
    # soul / playbook 不外泄 (list view 简化)
    assert "soul" not in result["agents"][0]


def test_meta_list_agents_handles_dict_envelope(monkeypatch: pytest.MonkeyPatch) -> None:
    """cast-api 后续可能改成 {agents: [], total: N} envelope · 兼容"""
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "agents": [{"id": "ag_x", "name": "X"}],
                "total": 1,
            },
        )
    )
    _patched_client(monkeypatch, transport)
    result = tools.meta_list_agents(owner_id="u_yarnb")
    assert result["total"] == 1
    assert result["agents"][0]["id"] == "ag_x"


# ---------- 4. meta.update_agent ----------


def test_meta_update_agent_patches_only_provided_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["method"] = req.method
        captured["url"] = str(req.url)
        captured["body"] = req.content.decode("utf-8")
        return httpx.Response(200, json={"id": "ag_a"})

    _patched_client(monkeypatch, httpx.MockTransport(handler))

    result = tools.meta_update_agent(
        agent_id="ag_a",
        soul="新人设",
        tagline="新介绍",
    )

    assert captured["method"] == "PATCH"
    assert captured["url"].endswith("/api/agents/ag_a")
    body = captured["body"]
    assert "新人设" in body
    assert "新介绍" in body
    # name / playbook / style 没传 · body 不含
    assert "playbook" not in body
    assert result == {"agent_id": "ag_a", "updated_fields": ["soul", "tagline"]}


def test_meta_update_agent_no_fields_skips_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """没传任何字段时 · 直接返 · 不发 HTTP"""
    called = {"count": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        called["count"] += 1
        return httpx.Response(200, json={})

    _patched_client(monkeypatch, httpx.MockTransport(handler))
    result = tools.meta_update_agent(agent_id="ag_a")
    assert called["count"] == 0
    assert result == {"agent_id": "ag_a", "updated_fields": []}


# ---------- 5. sync_meta · 灌 meta.yaml 进 cast-api ----------


def test_load_meta_yaml_finds_real_yaml() -> None:
    data = load_meta_yaml()
    assert data["slug"] == "meta-xiaozao"
    assert data["role"] == "meta"
    # tools 列表必含 meta.create_agent (跟仓内 meta.yaml 同步)
    assert "meta.create_agent" in (data.get("tools") or [])


def test_sync_meta_creates_via_cast_api(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["url"] = str(req.url)
        captured["body"] = req.content.decode("utf-8")
        return httpx.Response(201, json={"id": META_AGENT_ID})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def _patched_async_client(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", _patched_async_client)

    result = sync_meta("http://test")
    assert result["agent_id"] == META_AGENT_ID
    assert result["status"] == "created"
    assert f"id_override={META_AGENT_ID}" in captured["url"]
    assert "owner_id=u01" in captured["url"]


def test_sync_meta_treats_409_as_exists(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(409, json={"detail": "already exists"})
    )
    real_client = httpx.Client

    def _patched(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", _patched)
    result = sync_meta("http://test")
    assert result["status"] == "exists"
    assert result["errors"] == []


# ---------- 6. sync_to_cast_api_hermes_table (老板 5-9 拍) ----------


from meta_hermes import META_HERMES_ID, sync_to_cast_api_hermes_table


def _patch_httpx_client(monkeypatch: pytest.MonkeyPatch, transport: httpx.MockTransport) -> None:
    real_client = httpx.Client

    def _patched(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", _patched)


def test_sync_to_hermes_table_creates(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["url"] = str(req.url)
        captured["method"] = req.method
        captured["body"] = req.content.decode("utf-8")
        return httpx.Response(201, json={"id": META_HERMES_ID})

    _patch_httpx_client(monkeypatch, httpx.MockTransport(handler))
    result = sync_to_cast_api_hermes_table("http://test")

    assert result["status"] == "created"
    assert result["hermes_id"] == META_HERMES_ID
    assert captured["method"] == "POST"
    assert captured["url"].endswith("/api/hermes")
    body = captured["body"]
    assert META_HERMES_ID in body  # id
    assert META_AGENT_ID in body   # agent_id
    assert "meta.create_agent" in body  # tools 含 meta.create_agent
    assert "static_ref" in body  # 标 'meta-hermes'


def test_sync_to_hermes_table_409_then_put(monkeypatch: pytest.MonkeyPatch) -> None:
    """重复 sync · POST 409 → 走 PUT 全量更新"""
    calls: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append({"method": req.method, "url": str(req.url)})
        if req.method == "POST":
            return httpx.Response(409, json={"detail": "exists"})
        if req.method == "PUT":
            return httpx.Response(200, json={"id": META_HERMES_ID})
        return httpx.Response(500)

    _patch_httpx_client(monkeypatch, httpx.MockTransport(handler))
    result = sync_to_cast_api_hermes_table("http://test")

    assert result["status"] == "updated"
    assert len(calls) == 2
    assert calls[0]["method"] == "POST"
    assert calls[1]["method"] == "PUT"
    assert calls[1]["url"].endswith(f"/api/hermes/{META_HERMES_ID}")


def test_sync_to_hermes_table_unexpected_status_records_error(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(500, json={"detail": "internal"})
    )
    _patch_httpx_client(monkeypatch, transport)
    result = sync_to_cast_api_hermes_table("http://test")
    assert result["status"] == "error"
    assert len(result["errors"]) >= 1
    assert "500" in result["errors"][0]
