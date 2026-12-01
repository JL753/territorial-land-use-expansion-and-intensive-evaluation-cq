# 全国县级建设用地研究平台续建 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 从现有 Plan 1 接入骨架出发，交付有登录保护的本地增量资料库、可复算的县域扩张与集约分析、五页联动与 AI 工作台，并用同一组资料通过完整验收。

**Architecture:** 不改写输入文件：后台任务从归档原件生成候选，校验合并后发布一个新的累计快照；当前工作指针与历史快照分离。计算任务固定快照、方法和参数，页面、导出与 AI 共用同一次运行；AI 不直接写事实或接触宿主的资料目录。

**Tech Stack:** Django 5.2 / DRF / drf-spectacular / SQLite，Rasterio / PyProj / Shapely / NumPy / DuckDB / Parquet，Vue 3 / TypeScript / Pinia / Element Plus / Cesium / MapLibre / ECharts，Ollama / 可选 OpenAI 兼容端点，Django TestCase / Vitest / Playwright。

---

## 基线与实施规则

- 采用[续建设计](../specs/2026-07-16-county-land-library-and-completion-design.md)；[原设计](../specs/2026-11-28-national-county-land-system-design.md)补充没有变化的业务公式与用途。当前基线只有现有接入、版本接口、审计和前端骨架；不从 `legacy/` 读取代码、样本或产物。
- 保留已运行的本地预览和用户资料。执行前检查 Git、未提交设计、后台进程及 SQLite/资料目录；使用隔离的测试库、目录和端口。不得自行删除、覆盖、迁移真实用户库、推送或合并分支。新旧数据的正式迁移先在备份副本验收；影响用户库的切换另行获得同意。
- 以[项目规则](../../../CLAUDE.md)为准。函数和组件各不超过 200 行；前端不使用 `any`；测试先红后绿，后端走 `python manage.py test`。每个模型变更任务在生成迁移后须以隔离的 `LAND_DB_PATH`、`LAND_LIBRARY_ROOT` 运行 `python manage.py migrate --noinput` 再验证，不能将任务中的 `makemigrations` 用于实际用户库。Windows Git Bash 用 `npm.cmd`，目标 Python 3.12、Node 22.12 及以上。每个小任务的通过条件不等于整个交付完成。
- 每段先小步编写测试并观察预期失败，再完成最小实现、回跑相邻回归。每段记录工作区 diff 和通过的命令；仅在用户授权提交时提交，遵守 Conventional Commits 与项目署名。未经授权不启动云端调用、不发布资料，不以安装或后台自动切换模型替代说明。

## 文件所有权与依赖

| 范围 | 负责位置 | 不负责 |
|---|---|---|
| 登录、会话、统一 API | `apps/api/`、`config/` | 屏幕级路由守卫不是权限边界；不新增用户模型。 |
| 归档、导入、目录快照 | `apps/library/`；复用 `apps/ingest/` 中的探测、字段、单位和坐标解析 | 旧 `DataVersion` 和旧 `Region.geom` 不再是分析读写口；不新增另一套写入通道。 |
| 持久任务 | `apps/jobs/` | 不在请求中计算全国栅格，不使用内存线程作为持久队列。 |
| 计算、结果与复算 | `apps/analysis/` | 不让地图、AI 或叙述报告分别重算。 |
| 网关、SSE、审批、隔离 | `apps/agent/`；本地识别适配器属于 `apps/library/`，调用同一受限本地客户端 | 不直接写事实、不读主机原文件、不默认访问云端。 |
| 浏览器 | `frontend/src/api/`、`frontend/src/stores/`、`frontend/src/components/` 按业务分组；五个业务 `views/` 加登录 | 不以静态截图、假指标或本地硬编码结果代替服务。 |
| 可重复部署与交付 | `config/`、`.github/workflows/tests.yml`、`frontend/e2e/`、`docs/` | 不用真实参考资料做 CI 输入或匿名离线缓存。 |

## 跨段接口约定

- 统一前缀 `/api/v1/`。除 Django 页面和框架 schema 保持既有路径外，本计划列出的 JSON API 无尾斜杠；日期用 ISO 8601，年份为整数，区划代码为六位字符串。`snapshot_id`、`run_id`、`batch_id` 为整数；`job_id`、`upload_id`、`thread_id` 及写操作的 `request_id` 为 UUID 字符串；`asset_sha256` 为 64 位小写十六进制。失败返回 `{"code": "…", "message": "…", "fields": {}}`，业务冲突 409；认证缺失 401，CSRF/未授权 403；语义校验错误 400。不得返回本机绝对路径和秘密。
- 未知值 `null`，不把缺测变成 `0`。标准化事实的十进制值在归档与冲突判定用 `value_text`；只在分析矩阵和图表中转数值，保留 `unit`。空间几何在展示接口为 WGS84；面积及重心位移在记录了网格参数的等面积坐标中算。
- 当前资料用 `GET /library/current` 的 `snapshot_id` 与单调递增 `revision`。写入任务携带基准 `revision` 并重新比对；运行固定 `snapshot_id` 和方法版本，不读取动态指针。前端统一定位 `{snapshotId, runId, regionCode, year, metric}`，任何数字、图层、表格导出均可回查同一运行与证据。
- 进度统一 `GET /jobs/{job_id}`：`{job_id, kind, status, stage, completed, total, error, result}`，状态枚举 `queued|running|succeeded|failed`。`total=null` 时界面显示阶段，不造百分比。模板/导入失败只给可操作原因；AI 工具事件不复用 GET 作为执行按钮。

## 任务段与阶段闸门

| 段 | 可执行任务文档 | 必须达成的可验证结果 |
|---|---|---|
| 1 | [登录、本地归档、增量发布及迁移（A1–A8）](2026-07-16-county-land-system-completion-01-library.md) | 三期数据累积，不覆盖原件；同值并来源，不等值保旧且入核对；会话保护原件及 API；历史边界不伪造。 |
| 2 | [栅格、评价、复算与结果 API（B1–B5）](2026-07-16-county-land-system-completion-02-analysis.md) | 已认证真实 API 与后台任务在小样本上产生可手算核对的分析，变更范围可查，旧运行可重开。 |
| 3 | [五页、数据/地图/图表联动和 AI（C1–C8）](2026-07-16-county-land-system-completion-03-ui-agent.md) | 同一份已发布结果贯穿五页与 AI，浏览器可处理缺资料、冲突、断网和不可用模型；没有弱隔离回退。 |
| 4 | [端到端验收、实验与操作文档（D1–D4）](2026-07-16-county-land-system-completion-04-acceptance.md) | 真实 Vue + Django + SQLite + worker 测通完整路径；科学、权限、备份恢复及历史复算有证据；交付手册和实验协议。 |

默认按 A1–A8、B1–B5、C1–C8、D1–D4 的顺序执行。若并行，先锁定接口，只分派互不修改同一文件的切片；设置、路由、依赖、迁移和生成契约由一名整合者串行更新。在冻结的契约上可提前验证组件，阶段集成必须以生产接口通过为准。后台任务、模型/迁移和 API 集成测试不能用前端模拟代替。

## 需求追踪与发布闸门

| 设计要求 | 实施与验收 |
|---|---|
| 本地原件、分片、CAS 发布、事实级溯源与保持历史 | A2–A8；D1/D4。 |
| OCR/其他资料不作本轮假设；非标准结构 AI 提议、数据值出自原件 | A5/A7；D1/D3（规则对照及模型不可用分支）。 |
| EPSG:6933 多期对齐、共同有效区、三态邻接/重心/转移等 | A6、B1/B2；D1/D3。 |
| 池化熵权 TOPSIS、等权/66 组、分组与 Spearman、报告来源 | B3–B5；D1/D3。 |
| 登录、CSRF、本地保护、T1/T2/T3、SSE 与云端显式授权 | A1/A2、C1、C5–C8；D1/D2。 |
| 日常三维工作台、五页、模型流程、时间轴与 2D 降级 | C2–C4/C8；D1/D2。 |
| 导出、历史复算、断点、审计、实验、独立手册与部署 | A3/A8、B5、C2–C4/C8；D1–D4。 |

最终执行 Django `check/test` 和迁移检查、前端 `type-check/build/test/test:e2e`、schema 生成一致性及测试快照审计命令；明列真实模型/运行器测试结果与未具备的条件。**小样本只证明软件链路，不能写成全国数据完整、模型可用或产品一定优于对照。**
