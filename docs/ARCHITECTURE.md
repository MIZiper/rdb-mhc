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
3. **已实现**：TC core 已移出 RDB 语义：
   - core `nodes` 表只保留基础 item 字段，不再包含 `content_type`、`source_*`、`frozen`、`validate_key` 等字段。
   - RDB 使用独立表 `rdb_contents`、`rdb_source_links` 存储类型内容、外部系统绑定和 `validate_key`，并拥有自己的扩展元数据/状态路由与前端列表/详情展示。
   - `frozen` 状态配置、`SourceItem`、source candidates、push/frozen 校验都归 RDB 应用；dac_web/tpl 仍然通过 RDB 后端的 `/api/nodes/{id}/state` 等接口对接。
4. **已实现**：发布包与下游体验验证：
   - `miz-tc` wheel 包含 `tc/db/schema.sql`，可在仓库外的临时 venv 中安装并通过 `create_app(extra_routers=..., startup_hooks=..., config_extra=...)` 创建应用；下游路由可覆盖核心 item 路由。
   - `@mizip/tc` 发布入口指向 `dist-lib/`；`source` export condition 仅用于 monorepo 源码开发，发布的 tarball 不依赖 TC 源码目录。
   - 独立 TC 支持 `TC_AUTH_DISABLED=true` 开发认证（`TC_DEV_USER_*`/`TC_DEV_ROLES`），前端按 `/api/config.auth_disabled` 跳过 Keycloak。
   - `tests/` 覆盖 TC core（权限、可见性、审阅状态机、标签目录）与 RDB 应用（类型化内容、查询/聚合、push/贡献、source link、frozen）；`.github/workflows/ci.yml` 在 PostgreSQL 18 上运行测试并检查前端构建与打包。
5. **后续**：将 MetaHub 关系绑定与深度检索独立为可选联邦能力。
