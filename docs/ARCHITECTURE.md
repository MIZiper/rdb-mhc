# RDB 架构边界与标签目录

这份文档记录当前约定的分层，避免把 RDB 的专属能力写死到 TC 模板内核。

## 分层与依赖方向

```text
rdb-backend/rdb  ──depends on──▶  tc-backend/tc   (miz-tc, publishable package)
rdb-frontend     ──depends on──▶  tc-frontend     (@mizip/tc, publishable package)
```

| 层 | 负责 | 不负责 |
|---|---|---|
| **TC 核心包（`tc-backend` / `tc-frontend`）** | item 外壳与生命周期、基础元数据、列表/详情框架、认证/权限/审阅/可见性、标签挂载与标签目录、可注入的 `create_app()` 与 UI 组件 | `contentType`/JSONB 内容模型、跨类型投影与聚合、前端 processor 注册表、文件存储 |
| **RDB 应用（`rdb-backend` / `rdb-frontend`）** | `content` JSONB、类型描述与投影、`nodes/query`/`aggregate`、RDB 前端 processor 与渲染器、文件上传与存储、source link/push 贡献 | 通用 item 外壳、标签目录、跨实例关系 |
| **MetaHub（可选）** | 标签目录管理、层级演进、可见性、标签实体绑定、跨实例深度检索 | item 存储、权限/审阅 |

说明：文件上传属于 RDB 应用能力，不是所有 TC 实例的必要组成；非 RDB 实例如果不需要文件，不应被迫携带 `files` 表、上传路由和存储配置。

## 当前拆分状态

1. **已实现**：TC 本地标签目录与 provider 解耦（本地镜像 + 统一 `/api/tags/*` 接口 + 本地标签管理页面）。
2. **已实现**：RDB 成为独立下游应用，不再作为 TC 包内 extension：
   - `rdb-backend` 是独立 uv workspace 成员/可安装应用，依赖 `miz-tc`，通过 `tc.app.create_app(extra_routers=..., startup_hooks=..., config_extra=...)` 组合。
   - `rdb-frontend` 是独立 pnpm workspace 应用，依赖 `@mizip/tc`，持有 processor 注册表、内容渲染器、query/aggregate 页面和文件/图片组件。
   - Core schema (`tc-backend/tc/db/schema.sql`) 与 RDB schema (`rdb-backend/rdb/schema.sql`) 分离；RDB 启动时先应用 core schema，再应用自己的 schema。
3. **后续**：清理核心里遗留的通用 `content_type` 字段命名/语义，并让 TC 核心提供更明确的内容存储扩展接口，支持实例完全使用自己的分表。
4. **后续**：将 MetaHub 关系绑定与深度检索独立为可选联邦能力。
