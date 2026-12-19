# RDB 架构边界与标签目录

这份文档记录当前约定的分层，避免把 RDB 的专属能力继续写死到 TC 模板内核。

## 分层

| 层 | 负责 | 不负责 |
|---|---|---|
| **TC 模板内核** | item 外壳与生命周期、基础元数据、列表/详情框架、认证/权限/审阅/可见性、标签挂载、扩展挂载点 | `contentType`/JSONB 内容模型、跨类型投影与聚合、前端 processor 注册表、文件存储 |
| **RDB 扩展** | `content` JSONB、类型描述与投影、`nodes/query`/`aggregate`、RDB 前端 processor 与渲染器、文件上传与存储 | 通用 item 外壳、标签目录、跨实例关系 |
| **MetaHub（可选）** | 标签目录管理、层级演进、可见性、标签绑定实体、跨实例深度检索 | item 存储、权限/审阅 |

说明：文件上传属于 RDB 扩展能力，不是所有 TC 实例的必要组成；非 RDB 实例如果不需要文件，不应被迫携带 `files` 表、上传路由和存储配置。

## 标签目录镜像

TC 不再在展示、筛选、父标签展开时调用 MetaHub：

- `tag_categories` / `tag_catalog` 是本地镜像表；
- `node_tags.tag_id` 继续保存本地目录 id，查询仍走本地索引；
- `provider_id + external_ref` 是 provider 拥有的稳定身份，名称、分类、父级都可变；
- 父标签展开由本地递归查询完成，结果随本地镜像中的层级变化而变化；
- 标签被删除时保留 tombstone，历史 item 不级联丢失关联信息。

`TC_TAG_PROVIDER` 支持：

- `local`（默认）：TC 自己维护目录，标签通过 `/api/tags/*` 管理，不要求 MetaHub 存在；
- `metahub`：启动时和手动触发 `POST /api/admin/tags/sync` 时从 MetaHub 的 `GET /api/tags/snapshot` 拉取完整目录并刷新本地镜像。MetaHub 不可用时使用最后一次同步的镜像继续展示和筛选，深度检索等在线能力不可用。

外部引用使用不透明字符串（例如 `metahub:tag:3`、`local:tag:<uuid>`），前端只通过 TC 的 `/api/tags/*` 获取标签信息，不直接访问 MetaHub。后续协议演进应补增量同步、墓碑/合并别名和稳定的不可变 ref；当前快照接口是第一阶段实现。

## 后续拆分顺序

1. 已开始：TC 本地标签目录与 provider 解耦（后端镜像 + 前端统一接口）。
2. 下一步：将 MetaHub 关系绑定与深度检索独立为可选联邦能力。
3. 再将 `content_types`、投影索引、`query/aggregate` 和 `files` 从 TC 内核移入 RDB 扩展，TC 内核只保留 item 外壳与内容扩展接口。
4. 最后调整前端挂载点，使 RDB 的 processor 注册表和渲染器完全留在 RDB 扩展内。
