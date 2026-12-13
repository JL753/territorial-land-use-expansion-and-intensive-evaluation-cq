# GIS Research Workspace Migration Implementation Plan

> **For agentic workers:** Use test-driven development and execute the stages inline with checkpoints. Do not commit unless the user requests it. Steps use checkbox syntax (`- [ ]`) for tracking.

**Goal:** 将星识迁移方案和「山城地研 GIS」预览落实到真实工作台，不搬用旧服务、示意数据或静态交互。

**Architecture:** 保留登录、目录、分析、地图、持久化 SSE 和审批。前端通过语义令牌和 Vue 组件逐页替换视觉层；后端只增量扩展成果筛选、受限工具角色、证据和链路状态。

**Tech Stack:** Django/DRF、SQLite、Vue 3/TypeScript、Pinia、Element Plus、ECharts、Playwright。

---

基线 `2a88d9e`。2026-12-12 的 `docx/改造1/` 迁移方案及样式预览已作为设计输入；旧设计从 Git 读取，不还原用户删除的文件。所有数据库验证使用临时 `LAND_DB_PATH`、`LAND_LIBRARY_ROOT`；浏览器走 `frontend/e2e/run.mjs`，不写用户开发库。

### P1–P2：主题和工作区外壳

- [x] 在 `frontend/src/__tests__/workspace.spec.ts` 挂载真实 App、Pinia 与内存路由，验证可访问的主题选择、重载后恢复、非法/不可用存储回退，目录头、退出和移动导航仍可用。`npm run test` 全量 15 文件 60 项通过；主题、持久化、非法值回退、存储不可用、导航与快照上下文均有断言。
- [x] 在 `frontend/src/stores/theme.ts` 维护 `ThemeId`、`useThemeStore().apply(id)`、`init()`；仅持久化主题 ID。`frontend/src/styles/tokens.css` 定义原语 → OKLCH 色阶 → 语义层和六预设；`theme.css` 保留 `--holo-*` 兼容层，同步 Element Plus/焦点/低动效。`main.ts` 在挂载前应用主题，不强制暗色。
- [x] `frontend/src/components/ui/` 提供 `UiButton.vue`、`UiCard.vue`、`UiDialog.vue`、`PageHeading.vue`、`ThemeSwitcher.vue` 和通知封装。`frontend/src/components/workspace/` 将导航、顶部工具条和移动抽屉从 `App.vue` 拆出；App 保留 `showWorkspace`、目录刷新、会话失效和退出。类型检查、构建和现有会话单测通过。

### P3：真实页面视觉与研究总览

- [x] 在工作区单测和 `frontend/e2e/workspace.spec.ts` 比对首页快照绑定、空库状态和六页布局/主题。PR #8 合并前已在 GitHub Actions 的 browser job 实际运行六页布局截图与 WCAG 2.1 AA axe 扫描；1366×768、1024×768、390×844 三种视口均通过，并上传 `workspace-visual-and-axe-results` 制品。
- [x] `frontend/src/views/Home.vue` 继续复用 `GeoScene.vue`；新增 `components/overview/OverviewSummary.vue` 读取真实目录、冲突与运行统计。使用 `GeoScene.vue` 已固定选择的运行共享地图、图表、表格及证据，绝不混用活动快照与历史结果。使用 `research.css`、`styles/library.css`、`assistant.css` 和视图局部样式接入语义变量，地图画布保留局部深色、保留原渲染器和失败回退。
- [x] 在数据接入处展示业务步骤，不以示意进度代替任务状态；继续使用现有导入表单、冲突核对和发布。研究流程/助手视图沿用现有表单、状态、调用和回放，更新视觉与可访问性。总览、冲突、图表、上传单测通过；普通 Chrome 全流程（`library-to-report.spec.ts`）2/2 通过，覆盖真实上传、worker、分析、报告与回滚复算。

### P4：受限 Agent 角色与实测引用

- [x] `apps/agent/tests/test_roles.py` 用实际回复任务验证 `role=data` 请求 `propose_management` 产生 `role_tool_denied` 且无审批；旧工具帧仍可续读；没有同一运行来源的数值不发布；结构化声明只输出从后端数据读取的值。
- [x] `apps/agent/roles/` 提供角色综合映射、只调度 `tools.call_tool` 的 `dispatch(scope, name, arguments, role=None)`、范围绑定的证据校验。兼容历史模型输出，服务器按工具补默认角色；模型明确选择不兼容的角色时拒绝。`replies.py` 仍用原 `_leased`、重试、白名单和审批，`prompts.py` 仅扩展结构契约。自由文本不是可核验指标；结构化指定的证据键和县/年份/指标只匹配当前回复中实际读取的结果行与已登记证据。未知/缺测明确标注，无 mock 回退。
- [x] `frontend/src/api/streams.ts` 向后兼容可选角色字段；`ActionLog.vue` 和 `ResultCitation.vue` 展示实际角色、范围、引用、耗时，不创建第二套事件流。`manage.py test` 全量 637 项通过（2 项平台跳过）；助手流与 UI 单测、普通 E2E 助手旅程通过。**测试使用本地夹具 provider 与真实 worker/产物，不代表真实 Ollama 或 OS 沙箱验收。**

### P5：只读报告中心

- [x] `apps/analysis/tests/test_report_filters.py` 先验证成功状态、年份、边界版、方法、区县与快照过滤在分页前执行，不返回他人运行；`apps/api/tests/test_production_shell.py` 与 `frontend/e2e/offline.spec.ts` 验证 `/reports` 有同样的壳和断网登录保护（生产离线 2/2 通过）。
- [x] `run_views.py` 将只读列表过滤提取进 `run_filters.py`，SQLite 数组成员用绑定参数的 `json_each`，不改计算和导出。`frontend/src/views/ReportCenter.vue` 和 `components/reports/` 只展示自己的成功运行，筛选、分页、固定报告预览与 CSV/GeoJSON/报告/ZIP 复用原接口和 `RunExports.vue`。跟随报告所属运行的快照、边界、方法和指标；活跃快照变更不改变旧报告。
- [x] 为 `/reports` 同时更新 `frontend/src/router.ts`、`config/urls.py`、公共壳 worker 路由白名单；保护 API 和缓存策略不变。运行报告、路由、离线回归。
- [x] 设计 5.6 的展示层：`ReportRun.vue` 增加固定运行封面（标题、运行/快照/边界/方法/范围/期次）；`ReportFigures.vue` 按需加载既有 `ResultCharts.vue` 和该运行的 `/charts`，报告内年份/指标/区县选择保持局部，不写共享选择；图表响应校验 `run_id`/`snapshot_id`，不一致明确报错；地图链接固定到该报告的运行与快照。无新增计算、接口、样例数据或 PDF。单测与普通 E2E 均验证封面、真实趋势数值与固定地图链接。
- [x] `export/zip` 的 OpenAPI 契约修正为真实路径参数 `export_format`（此前被重复声明为查询参数），并补充 `application/zip` 媒体类型断言；严格 schema 校验通过。

### P6：链路和状态

- [x] `apps/api/tests/test_workbench_health.py` 先验证匿名 401、空库与 worker 心跳过期真实呈现、未泄露路径或凭据，以及合法 trace 从队列关联至审计。新增 `config/trace.py` 与 `apps/api/health.py`；通过 `Job.trace_id` 和 worker 心跳迁移保持历史可读，日志只写关联 ID、状态与耗时。仅探测本地模型，健康状态不触发云端、不新建任何原件。
- [x] 前端顶部提供按需检查的服务状态，展示 DB、资料目录、worker、模型及 trace ID；正在检查、离线和失败可区分。生成迁移并只在临时库执行，严格验证 OpenAPI 并生成 TS 类型。

### P7：质量门禁

- [x] `frontend/e2e/workspace.spec.ts` 走真登录/真实 API，覆盖 1366×768、1024×768、390×844，六页截图、主题状态和键盘导航；扫描 WCAG 2.1 AA。GitHub Actions Run `49008635300` 的 browser job 全部通过，截图与 axe 结果已上传；这属于自动化扫描结果，不等同于人工视觉验收或完整无障碍认证。
- [x] 增量加入现有 `.github/workflows/tests.yml`，不替换原三条验证 job。Django `check`、`makemigrations --check --dry-run`、`migrate --noinput`、全测、严格 `spectacular`，前端 `generate:api`、`type-check`、`build`、Vitest、普通与生产离线 E2E 均在本机隔离环境通过；按正常流程向临时库导入合成面板后 `audit` 通过。不把测试夹具写成真实全国结果，不声明真实 Ollama／OS 沙箱已通过。

## 2026-12-13 GitHub Actions 基线验证\n\nPR #8 合并到 main 的提交 `a32b5b102904dbec41ee4a552a9324de0ffc2ace`，Actions Run `49008635300` 三个 Job 全部 success：Django 637 项（1 项平台跳过）、前端 16 文件/66 项、真实登录与合成研究流程 2 项、六页截图与 axe 6 项、生产离线壳 2 项。后续 `feat/research-workbench-finish` 分支新增的空库引导、数据源目录、CSV 下载与 URL 状态属于增量工作，需等待该分支 CI 后再标记完成。\n\n## 2026-12-12 验证记录

隔离环境：独立临时 `LAND_DB_PATH`/`LAND_LIBRARY_ROOT`，`LAND_AI_MAPPING=0`；未迁移开发库，未触碰用户资料。

- Django：`check` 0 问题；`makemigrations --check --dry-run` 无变更；`migrate --noinput` 全部应用（含 `jobs.0002_workbench_trace`、`agent.0003_workbench_trace`）；全测 **637 项通过，2 项平台跳过**（解释器不支持 zipfile zstandard；文件符号链接不可用）；`spectacular --validate --fail-on-warn` 通过。首次全量运行发现 1 项旧 schema 断言未包含 ZIP 媒体类型，按真实 API 修正测试并修正重复声明的导出格式参数后复跑全绿。
- 前端：`generate:api` 重新生成 `schema.d.ts`；`type-check`、`build` 通过（仅大分块警告）；Vitest **15 文件 60 项通过**；jsdom 的 canvas 提示为环境限制。
- 浏览器（本机 Chrome，隔离 runner）：普通流程 `library-to-report.spec.ts` **2/2 通过**（45.9s），覆盖健康状态、空目录、真实上传/worker/分析、AI 角色与证据、回滚复算、历史报告封面与图表、ZIP 签名和固定运行链接；生产壳离线 `offline.spec.ts` **2/2 通过**（4.9s，针对本轮新构建）。
- 审计：合成夹具经正常上传、批次、worker 发布后 `manage.py audit` 通过（3 个合成县、2015/2020、18 条选中事实、6 条县年缺测、4 个原件 SHA）；这是夹具审计，不是实证结论。
- 未验证/受阻：axe 与六页截图套件（权限被拒，未绕过）；真实 WebGL 硬件渲染（E2E 对渲染或诚实回退二选一断言）；真实 Ollama 推理与 T2 OS 隔离运行器；Docker、公网 HTTPS 与安全加固；全国县级实证数据（当前仅为支持范围）。
