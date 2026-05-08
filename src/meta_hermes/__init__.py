"""meta-hermes · meta agent (阿空小造) 静态 hermes 资源。

公开:
  - sync_meta(api_base_url, ...)   把 meta.yaml 灌进 cast-api `agents` 表
  - META_AGENT_ID                  agent_id 常量 (=ag_builtin_meta-xiaozao)
  - DEFAULT_META_OWNER_ID          MVP 单 owner (=u01)

import 本包即触发 `tools.py` 注册:
  - meta.create_agent / meta.list_agents / meta.update_agent
"""

from __future__ import annotations

import json
from importlib.resources import files
from pathlib import Path
from typing import Any

import httpx
import yaml

# 触发 register_tool · 进入全局 registry
from . import tools  # noqa: F401

META_AGENT_ID = "ag_builtin_meta-xiaozao"
DEFAULT_META_OWNER_ID = "u01"


def _resolve_yaml_path(yaml_path: Path | None) -> Path:
    """meta.yaml 真源解析顺序:
      1. 显式传 yaml_path
      2. 包内资源 (importlib.resources · wheel 安装路径)
      3. 仓根 meta.yaml (源码 / dev / sibling 布局)
    """
    if yaml_path is not None:
        return Path(yaml_path)

    # wheel 安装时 hatch share-data 把 meta.yaml 放到包内
    try:
        pkg_root = files(__package__)
        cand = Path(str(pkg_root / "meta.yaml"))
        if cand.exists():
            return cand
    except Exception:  # noqa: BLE001
        pass

    # dev / 仓内: 包目录 src/meta_hermes/__init__.py · 上 3 级到仓根
    repo_root = Path(__file__).resolve().parents[2]
    return repo_root / "meta.yaml"


def load_meta_yaml(yaml_path: Path | None = None) -> dict[str, Any]:
    """读 meta.yaml · 返 dict (无副作用)"""
    p = _resolve_yaml_path(yaml_path)
    with p.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def _yaml_to_agent_body(data: dict[str, Any]) -> dict[str, Any]:
    """meta.yaml dict → cast-api AgentCreate body (跟 cast-agents.builtin_sync 同形)"""
    metadata = dict(data.get("metadata") or {})
    rules = data.get("rules")
    if "skills" in data:
        metadata["skills"] = list(data.get("skills") or [])
    return {
        "name": data["name"],
        "tagline": metadata.get("tagline", ""),
        "soul": data.get("soul", ""),
        "playbook": data.get("playbook", ""),
        "style": data.get("style", ""),
        "expertise": metadata.get("tagline", ""),
        "avatar": metadata.get("avatar", ""),
        "role": data.get("role", "normal"),
        "rules_json": json.dumps(rules, ensure_ascii=False) if rules else None,
        "metadata_json": json.dumps(metadata, ensure_ascii=False) if metadata else None,
    }


def sync_meta(
    api_base_url: str,
    *,
    yaml_path: Path | None = None,
    owner_id: str = DEFAULT_META_OWNER_ID,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """把 meta.yaml 灌进 cast-api `agents` 表 · idempotent。

    步骤:
      1. 读 meta.yaml
      2. POST /api/agents?owner_id=<oid>&id_override=ag_builtin_meta-xiaozao
         201 → 新建 · 200/409 → 已存在 (跳过 · 不 diff update · MVP)

    Args:
        api_base_url: cast-api endpoint (例: https://api.cast.agentaily.com)
        yaml_path:    覆盖默认 meta.yaml 路径 (测试用)
        owner_id:     meta agent owner · MVP 单 owner u01
        timeout:      httpx timeout

    Returns:
        {"agent_id": "ag_builtin_meta-xiaozao", "status": "created" | "exists", "errors": [...]}
    """
    result: dict[str, Any] = {"agent_id": META_AGENT_ID, "status": "unknown", "errors": []}
    try:
        data = load_meta_yaml(yaml_path)
    except Exception as e:  # noqa: BLE001
        result["status"] = "error"
        result["errors"].append(f"load yaml failed: {type(e).__name__}: {e}")
        return result

    body = _yaml_to_agent_body(data)
    try:
        with httpx.Client(base_url=api_base_url, timeout=timeout, trust_env=False) as c:
            r = c.post(
                f"/api/agents?owner_id={owner_id}&id_override={META_AGENT_ID}",
                json=body,
            )
        if r.status_code == 201:
            result["status"] = "created"
        elif r.status_code in (200, 409):
            result["status"] = "exists"
        else:
            result["status"] = "error"
            result["errors"].append(
                f"unexpected {r.status_code}: {r.text[:200]}"
            )
    except Exception as e:  # noqa: BLE001
        result["status"] = "error"
        result["errors"].append(f"http call failed: {type(e).__name__}: {e}")

    return result


META_HERMES_ID = "meta-hermes"  # hermes table 里 static_ref + id 都用这个 (确定性)


def sync_to_cast_api_hermes_table(
    api_base_url: str,
    *,
    yaml_path: Path | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """把 meta.yaml 同步到 cast-api `hermes` 表 (老板 5-9 拍 · akong-hermes 抽象)。

    跟 sync_meta (写 agents 表) 互补:
      - sync_meta            → agents 表 + agent_id='ag_builtin_meta-xiaozao'
      - sync_to_hermes_table → hermes 表 + id='meta-hermes' + static_ref='meta-hermes' + agent_id 关联

    步骤:
      1. 读 meta.yaml
      2. POST /api/hermes (id='meta-hermes' · agent_id=META_AGENT_ID · static_ref='meta-hermes')
         201 → 新建 · 409 已存在 → PUT /api/hermes/meta-hermes 全量更新
      3. skills/tools 引用 (static) 自动 upsert minimal skill/tool row + agent_skills/agent_akong_tools 关联

    Returns:
      {"hermes_id": "meta-hermes", "status": "created" | "updated" | "exists" | "error", "errors": [...]}
    """
    result: dict[str, Any] = {"hermes_id": META_HERMES_ID, "status": "unknown", "errors": []}

    try:
        data = load_meta_yaml(yaml_path)
    except Exception as e:  # noqa: BLE001
        result["status"] = "error"
        result["errors"].append(f"load yaml failed: {type(e).__name__}: {e}")
        return result

    body = {
        "id": META_HERMES_ID,
        "agent_id": META_AGENT_ID,
        "name": data.get("name") or "阿空小造",
        "soul": data.get("soul") or "",
        "playbook": data.get("playbook") or "",
        "style": data.get("style") or "",
        "static_ref": META_HERMES_ID,
        "owner_user_id": None,  # builtin · 系统的
        "extra": {
            "rules": data.get("rules") or {},
            "metadata": data.get("metadata") or {},
            "role": data.get("role") or "normal",
        },
        "skills": [
            {"kind": "static", "static_ref": str(s)}
            for s in (data.get("skills") or [])
            if isinstance(s, str)
        ],
        "tools": [
            {"kind": "static", "static_ref": str(t)}
            for t in (data.get("tools") or [])
            if isinstance(t, str)
        ],
    }

    try:
        with httpx.Client(base_url=api_base_url, timeout=timeout, trust_env=False) as c:
            r = c.post("/api/hermes", json=body)
            if r.status_code == 201:
                result["status"] = "created"
            elif r.status_code == 409:
                # 已存在 · 走 PUT 全量更新 (skills/tools 都重新关联)
                upd = c.put(f"/api/hermes/{META_HERMES_ID}", json={
                    "name": body["name"],
                    "soul": body["soul"],
                    "playbook": body["playbook"],
                    "style": body["style"],
                    "extra": body["extra"],
                    "skills": body["skills"],
                    "tools": body["tools"],
                })
                if upd.status_code == 200:
                    result["status"] = "updated"
                else:
                    result["status"] = "error"
                    result["errors"].append(
                        f"PUT /api/hermes/{META_HERMES_ID} → {upd.status_code} {upd.text[:200]}"
                    )
            else:
                result["status"] = "error"
                result["errors"].append(
                    f"POST /api/hermes → {r.status_code} {r.text[:200]}"
                )
    except Exception as e:  # noqa: BLE001
        result["status"] = "error"
        result["errors"].append(f"http call failed: {type(e).__name__}: {e}")

    return result


__all__ = [
    "META_AGENT_ID",
    "META_HERMES_ID",
    "DEFAULT_META_OWNER_ID",
    "sync_meta",
    "sync_to_cast_api_hermes_table",
    "load_meta_yaml",
    "tools",
]
