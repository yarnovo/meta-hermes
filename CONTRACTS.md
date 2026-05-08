# meta-hermes · 上下游契约

本仓 = meta agent (阿空小造) 静态 hermes 资源 · 仓内含 yaml + meta-only tool Python 实现。

## 1. 上游 (本仓 import / 调)

| 上游 | 协议 | 本仓依赖点 | 改这里影响本仓 |
|---|---|---|---|
| `akong-tools` (git@main) | Python lib | `from akong_tools import register_tool` (装饰器注入全局 registry) | `register_tool` 签名 / registry 行为变 → 本仓 `tools.py` 同步改 |
| `cast-api` (https://api.cast.agentaily.com / staging.) | HTTP | `POST /api/agents?owner_id=&id_override=` (sync_meta + meta.create_agent 都用) · `GET /api/agents` (list) · `PATCH /api/agents/{id}` (update) | endpoint 删 / shape 改 → 本仓 `tools.py` + `__init__.py:sync_meta` 同步改 |

## 2. 下游 (调本仓的)

| 下游 | 调本仓哪个 | 注意 |
|---|---|---|
| `cast-agents` (FC v3 后端) | `import meta_hermes` 触发 tool 注册 · `sync_meta()` 启动钩子调 | tool ID (`meta.create_agent` / `meta.list_agents` / `meta.update_agent`) 不能随意改 · meta.yaml `tools:` 列表跟 tool ID 必须一致 |

## 3. 对外承诺 (Python API shape)

```python
# tool 注册 (import 触发)
register_tool("meta.create_agent")
register_tool("meta.list_agents")
register_tool("meta.update_agent")

# sync 入口
sync_meta(api_base_url: str, *, yaml_path: Path | None = None) -> dict
  # 返 {"agent_id": "ag_builtin_meta-xiaozao", "status": "created" | "exists"}
```

`tool` 函数签名:

```python
def meta_create_agent(*, owner_id: str, name: str,
                     soul: str | None = None,
                     playbook: str | None = None,
                     style: str | None = None,
                     tagline: str | None = None) -> dict
  # 返 {"agent_id": "ag_xxx", "persona_user_id": "u_ag_xxx"}

def meta_list_agents(*, owner_id: str, limit: int = 50) -> dict
  # 返 {"agents": [{"id": "ag_xxx", "name": "...", "tagline": "..."}, ...], "total": N}

def meta_update_agent(*, agent_id: str,
                     name: str | None = None,
                     soul: str | None = None,
                     playbook: str | None = None,
                     style: str | None = None,
                     tagline: str | None = None) -> dict
  # 返 {"agent_id": "ag_xxx", "updated_fields": [...]}
```

## 4. 资源标识

| 资源 | 真值 | 本仓哪里硬编码 |
|---|---|---|
| meta agent ID | `ag_builtin_meta-xiaozao` | `__init__.py:META_AGENT_ID` · `meta.yaml:slug` |
| meta agent owner | `u01` (MVP 单 owner) · 真人多账号后切 per-user spawn | `__init__.py:DEFAULT_META_OWNER_ID` |

## 5. 改本仓后扫这条

- 改 `meta.yaml` 的 tool 白名单 → 同步加 `tools.py` 实现 (反之亦然)
- 改 tool 函数签名 → cast-app 调 meta agent 的 prompt / 系统提示词可能要同步
- 改 sync_meta 行为 → cast-agents `lifespan` 调用点同步

## 6. 测试桩 (mock pattern)

- `tests/test_tools.py` 用 `httpx.MockTransport` mock cast-api response · 不调真 HTTP
- 不引 cast-platform-tools (避免循环 + 避免 cast.create_agent 跟 meta.create_agent 双注册冲突)
