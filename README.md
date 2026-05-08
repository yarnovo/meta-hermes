# meta-hermes

**meta agent (阿空小造) 的静态 hermes 资源仓** · 老板 5-9 拍。

## hermes 是啥

`hermes` = agent 的"运行环境资源" = (`soul` + `playbook` + `style` + `tool 白名单` + `频率限制 / rules`)。

是 cast 平台 agent runtime 装配 agent 时拿到手的那份"配置 + 实现" 包。

## 两类 hermes

| 类别 | 真源 | 谁来创建 / 维护 | 例子 |
|---|---|---|---|
| **静态 hermes**  | git 仓 (本仓) | 老板 / lead 改代码改 yaml | `meta-hermes` = 阿空小造 |
| **动态 hermes**  | cast-api `agents` 表 (RDS row) | meta agent 通过 `meta.create_agent` 工具帮真人造 | 真人造的 "我的虚拟客服小喵" 等 |

`meta-hermes` 是 **唯一** 走静态路线的 hermes — 因为 meta 是平台入口、有特权 (能调 `meta.create_agent`)、其人设不该被任何"用户造的 agent"污染。

## 仓内容

```
meta-hermes/
├── meta.yaml             # meta agent (阿空小造) 静态 hermes 资源 (soul + playbook + style + tool 白名单)
├── src/meta_hermes/
│   ├── __init__.py       # 公开 sync_meta(api_base_url, ...) · 一键灌进 cast-api
│   └── tools.py          # meta 专属 tool 实现 (meta.create_agent / meta.list_agents / meta.update_agent)
├── tests/
│   └── test_tools.py     # mock cast-api 测 3 个 tool
├── pyproject.toml        # uv · python>=3.13 · 依赖 akong-tools (register_tool) + httpx
├── CONTRACTS.md          # 上下游契约
└── README.md
```

## 为什么 `meta.create_agent` 单独放这

历史: 老 cast-platform-tools 仓有个 `cast.create_agent` · 给所有 cast agent 用 (?)。
现实: 真正能调 create_agent 的 agent 只有 meta · 别的 agent 没这权限。

`meta.create_agent` 跟 `meta.list_agents` / `meta.update_agent` 都是 **meta 专用** · 跟 meta 人设强耦合 (调用语义 / 系统提示词 / 失败兜底措辞都跟阿空小造的"造 agent 流程"绑死)。放本仓:

1. **改 meta 人设跟改 meta tool 一起 commit** · 不会半改半留
2. **业务 agent (cast-platform-tools) 依赖收紧** · 不再抱着自己用不上的 create_agent
3. **PR 门 / review 路线 / KPI 都归 meta-hermes maintainer** · 责任明确

## 怎么装 / 怎么用

cast-agents 后端 (`cast/agents`) 启动时:

```python
import meta_hermes  # 触发 register_tool("meta.create_agent" / ...) 注册到全局
from meta_hermes import sync_meta

sync_meta(api_base_url="https://api.cast.agentaily.com")  # 把 meta.yaml 灌进 cast-api agents 表 (id=ag_builtin_meta-xiaozao)
```

## 工程要求

- python>=3.13 · uv 管理
- 依赖 `akong-tools` (要 `register_tool`) + `httpx` (调 cast-api)
- pytest 必过 · ≥ 3 cases (create / list / update 各 1)
- 所有改动走 PR (lead 走 review + merge)

## 上下游

见 [CONTRACTS.md](./CONTRACTS.md)。
