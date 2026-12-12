# 星识项目向 GIS 毕设项目迁移改造详细方案

**项目：** 基于国土空间大数据的建设用地扩张时空格局与集约利用评价系统  
**参考项目：** 星识 Star-Learn  
**检查日期：** 2026-12-12  
**检查范围：** 两个 GitHub 仓库默认分支 `main` 的目录、README、关键前后端代码、技术文档和测试配置  
**交付性质：** 文件级迁移方案 + 独立 HTML 设计预览。本次没有改写业务代码，也没有把预览示意交互描述为已上线功能。

## 0. 结论先行

本次对比的结论不是“把星识整个搬进 GIS”，而是：

1. **GIS 项目保留业务内核。** 当前 GIS 仓库已经具备数据导入、来源证据、冲突核对、快照版本、分块栅格计算、扩张/集约/关联分析、Cesium/MapLibre 地图、持久化 AI 事件流和审批机制。重新开发这些能力会增加风险。
2. **星识主要提供通用产品能力。** 最值得迁移的是三层设计令牌、OKLCH 主题体系、动效、卡片/按钮/弹窗/Toast 的设计模式、Agent 职责拆分、结构化 Envelope、引用锚定、安全审计和视觉/无障碍测试方法。
3. **不能直接复制星识后端或静态前端。** 星识是 FastAPI + SQLAlchemy + 原生 HTML/CSS/JS + Alpine 的混合架构；GIS 是 Django/DRF + Vue 3/TypeScript/Vite/Pinia。路由、会话、数据库、状态管理和 SSE 协议均不同。
4. **迁移优先级：设计系统 > 页面壳与 UI 组件 > AI 专业角色层 > 证据展示与可观测性 > 测试补强。** 不先动 Rasterio、TOPSIS、资料库发布、快照、任务 worker 和审批业务。
5. **报告中心适合新增前端聚合页面，不应重写报告生成内核。** GIS 已有固定运行报告预览及 CSV/GeoJSON/Report/ZIP 导出，可在此基础上做统一入口。

推荐最终形态：**专业 GIS 主工作台 + 星识成熟设计系统 + GIS 专用研究 Agent**。默认视觉采用浅色山城雾蓝/地理青绿，地图画布保留深色空间表达；同时保留星识六套主题切换能力。

## 1. 仓库现状与检查基线

### 1.1 GIS 毕设仓库

- 仓库：[JL753/territorial-land-use-expansion-and-intensive-evaluation-cq](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq)
- 检查分支：`main`
- 检查提交：`2a88d9e14cdc01a059af7414867c7ed2f494ee9a`
- 技术栈：Python 3.12+、Django 5.2.19、Django REST Framework 3.16.1、Vue 3.5、TypeScript、Vite 8、Pinia 4、Vue Router 4、Element Plus、Cesium 1.147、MapLibre 6.20、ECharts 6.1。
- 前端依赖见 `frontend/package.json`；后端依赖见根目录 `requirements.txt`。
- 后端按 Django app 分层：`apps/agent`、`apps/analysis`、`apps/api`、`apps/ingest`、`apps/jobs`、`apps/library`。
- 前端主入口：`frontend/src/main.ts`；全局壳：`frontend/src/App.vue`；路由：`frontend/src/router.ts`。
- 当前工作区路由：`/`、`/map`、`/analysis`、`/assistant`、`/data`、`/login`。当前 `App.vue` 仍使用顶部导航；仓库旧版 `docs/interface-redesign.md` 描述的 252px 左侧导航，在当前 `App.vue` 中尚未实现。

**当前已存在的关键业务能力：**

| 领域 | 当前代码位置 | 已有能力 |
|---|---|---|
| 资料归档与接入 | `apps/ingest/`、`apps/library/`、`frontend/src/views/DataCenter.vue` | 上传、内容识别、原件归档、导入批次、资料目录、冲突核对、版本快照 |
| 空间计算 | `apps/analysis/spatial_compute.py`、`apps/analysis/expansion.py`、`apps/analysis/grid.py` | Rasterio 分块计算、等积网格、窗口进度与续跑、建设用地变化统计 |
| 集约评价 | `apps/analysis/evaluation.py`、`apps/analysis/topsis.py` | TOPSIS、权重、同批样本比较、权重敏感性 |
| 关联分析 | `apps/analysis/association.py` | 扩张与集约结果匹配、Spearman 描述性关联 |
| 地图 | `frontend/src/components/map/GeoScene.vue`、`MapSurface.vue`、`cesiumScene.ts`、`mapLibreScene.ts` | Cesium 3D、MapLibre 2D、区县选择、指标/年份联动、结果表回退 |
| AI 工具 | `apps/agent/tools.py`、`run_tools.py`、`tool_scope.py` | 面板查询、区县画像、排行、运行评价、报告读取、版本查询、管理提议 |
| AI 任务与事件 | `apps/agent/replies.py`、`events.py`、`requests.py` | worker 执行、持久化事件、SSE 续读、请求幂等、任务租约 |
| AI 安全审批 | `apps/agent/approvals.py`、`management_actions.py`、`models.py` | 敏感动作一次一批准、会话绑定、目录修订检查、操作审计 |
| 报告与导出 | `apps/analysis/report.py`、`result_views.py`、`frontend/src/components/analysis/RunExports.vue` | 固定运行报告、CSV、GeoJSON、Report、ZIP 导出 |

**GIS AI 工作台不是空白：**

- `apps/agent/gateway.py`：本地 Ollama 优先；云端默认关闭，只有显式启用且满足白名单 HTTPS 配置才可调用。
- `apps/agent/prompts.py`：严格 JSON 输出契约，列出可用工具与权限边界。
- `apps/agent/tools.py`：工具白名单、参数 Serializer 校验、工具结果大小限制。
- `apps/agent/tool_scope.py`：将 AI 工具约束在已选资料快照、运行、区县、年份和边界版本内。
- `apps/agent/events.py`：事件持久化、序号校验、SSE 心跳和续读。
- `apps/agent/approvals.py`：批准与当前目录修订绑定、短时过期、一次性消费。
- `frontend/src/api/streams.ts`：浏览器端 SSE 帧解析和字段校验。
- `frontend/src/components/assistant/AssistantWorkbench.vue`：会话、对话、操作日志、审批和审计界面。

### 1.2 星识 Star-Learn 仓库

- 仓库：[JL753/Start-Knowledge-](https://github.com/JL753/Start-Knowledge-)
- 检查分支：`main`
- 检查提交：`cf98c9b1ba2cdd84a5d7238e335b6c90bdc80665`
- 技术栈：FastAPI 0.104、SQLAlchemy 2、Alembic、Pydantic、SQLite/MySQL、LangGraph、可选 Redis/Qdrant；前端主要是原生 HTML/CSS/JS、Alpine.js 和 Tailwind CDN。
- README 描述 32 个 HTML 页面、76 个 JS 文件、60 个 CSS 文件；V1 legacy 与 V2 `app/` 模块化架构并存。
- 主题/组件资源主要位于 `static/css/`、`static/js/`；AI 服务位于 `app/services/`、`app/agents/`。

**最值得借鉴的具体文件：**

| 星识源文件 | 真实职责 | GIS 可借鉴点 |
|---|---|---|
| `static/css/tokens.css` | HCL 原始参数 → OKLCH 色阶 → 语义令牌；主题表面、阴影、间距、圆角、字体和过渡变量 | GIS 全局设计系统 |
| `static/js/theme.js` | 六套主题、主题状态持久化、`data-theme` 切换、自定义主题原语 | 改造成 Pinia 主题 Store |
| `static/css/animations.css` | fade/slide/scale/shimmer/pulse/spin/stagger 等通用动效 | GIS 页面加载、任务状态、面板切换 |
| `static/css/components-cards.css` | 卡片、指标卡、图表卡、内容卡的统一样式 | GIS 指标卡、分析卡、来源卡 |
| `static/css/components-buttons.css` | Primary/Secondary/Ghost/Danger/Outline/Loading 按钮状态 | GIS 统一按钮 |
| `static/css/components-modals.css` | 弹窗遮罩、尺寸、头部、正文、底部 | GIS 冲突核对、审批确认、详情弹窗 |
| `static/css/components-toast.css`、`static/js/toast.js` | 统一 Toast 通知及动作按钮 | GIS 上传、分析、审批反馈 |
| `static/js/agent-bus.js` | Pub/Sub 事件总线，订阅返回 unsubscribe，单个监听器异常隔离 | AI 操作日志、状态面板的解耦模式 |
| `static/js/agent-orchestrator.js` | Agent 状态机、SSE 消费、事件分发 | 只借鉴职责分层；不复制其传输协议 |
| `app/agents/io_schema.py` | `AgentEnvelope`：trace_id、role、payload、latency、fallback、provider、error | GIS 研究 Agent 的结构化返回契约 |
| `app/services/tutor_engine/pipeline_gate.py` | 输入安全、意图路由、输出安全等独立阶段 | GIS AI 研究请求的分阶段处理 |
| `app/services/tutor_engine/engine.py` | ContextAggregator、LLM、Guard、Link、ResponseComposer 的决策管线 | GIS 专用 Agent 调度层的结构参考 |
| `app/services/kb/citation_retriever.py`、`source_ref.py` | CitationHit 与来源引用契约 | GIS 证据卡片的来源字段设计 |
| `app/services/tutor_engine/hallucination_guard.py`、`app/agents/audit.py` | 引用锚定、输出检查、风险评分 | GIS 回答的证据约束；需使用 GIS 自己的 evidence_key |
| `app/core/trace.py` | W3C Trace Context、contextvars、SpanRecorder | GIS 请求与 worker 任务链路追踪 |
| `app/services/audit_log.py` | JSONL 审计事件 | 只借鉴事件字段；GIS 应继续用数据库审计 |
| `tests/frontend/e2e/visual.spec.js`、`tests/frontend/a11y/a11y.spec.js` | 多主题视觉快照与 axe 无障碍测试 | GIS 前端回归测试 |

### 1.3 文档与代码不一致的地方

GIS 仓库存在新旧设计资料并存的情况：

- 当前 README 的主线是 `原件归档 → 规则识别 → 增量合并 → 冲突核对 → 快照版本 → 分析运行 → 证据复算`，并且说明全国县级是系统支持范围，不代表全国数据已经全部拥有或验证。
- 当前代码已经采用 `apps/analysis`、`apps/library`、`apps/agent` 等新模块。
- `docs/data-platform.md`、`docs/3d-dashboard.md`、`docs/live-research.md` 中仍有旧系统入口、旧数据口径或早期页面说明，不能不经核对就当作当前代码契约。
- 当前地图代码通过 `frontend/src/components/map/MapSurface.vue` 动态加载 Cesium/MapLibre；Cesium 资源要求同源本地资源。旧文档中提到的 CDN 方式不应覆盖当前实现。
- 当前 `frontend/src/App.vue` 仍是顶部导航布局；`docs/interface-redesign.md` 中的左侧固定导航是改版目标，不是当前代码事实。

**后续迁移以当前 `README.md`、`frontend/src/`、`apps/`、`frontend/package.json`、`requirements.txt` 和 `docs/validation-report.md` 为准；旧文档只作为历史设计参考。**

## 2. 改造前迁移策略说明

### 2.1 必须保留的 GIS 业务边界

下列模块是 GIS 的业务真值源，不允许因视觉改造而重写或绕开：

1. `apps/library/`：原件、资料目录、证据、冲突候选、版本快照与发布规则。
2. `apps/analysis/`：固定输入、分析运行、计算方法、产物、证据谱系和结果查询。
3. `apps/jobs/`：任务状态、租约、检查点、重试和 worker。
4. `apps/agent/`：AI 工具权限、请求幂等、SSE、审批、审计和会话绑定。
5. `frontend/src/api/`：已生成的 OpenAPI 类型与真实 API 契约。
6. `frontend/src/components/map/`：Cesium、MapLibre、GeoJSON 处理、WebGL 检查与表格回退。

### 2.2 四种迁移方式

| 类型 | 说明 | 适用内容 |
|---|---|---|
| 直接复用设计思想 | 复用令牌结构、动效定义、组件状态设计，不复制旧页面框架 | OKLCH、动画、Toast、卡片样式 |
| 抽取后改造 | 复制核心算法/接口思想，改为 Vue/TypeScript 或 Django 兼容实现 | 主题系统、事件总线、Agent Envelope、Trace |
| GIS 专用重构 | 按 GIS 的证据、快照、运行范围重新实现 | Agent 专家角色、来源校验、报告中心 |
| 不迁移 | 与科研业务无关或存在安全/技术冲突 | 课程中心、Monaco 代码工坊、宠物养成、星识数据库和 FastAPI 路由 |

### 2.3 不建议做的事

- 不要把星识的 `main.py`、`agents.py`、`db.py`、`state.py`、`app/models/` 复制到 GIS。
- 不要把星识 `static/html/` 页面直接作为 GIS 页面使用；GIS 页面应继续由 Vue Router 管理。
- 不要直接引入 `static/css/components.css` 或整份 `components-glass.css`。其中 `components-glass.css` 对 `.card`、`.panel`、`.modal`、`.app-card` 等大量全局选择器使用 `!important`，还会影响 `canvas`、`svg`、视频和输入框的样式；这会与 Element Plus、ECharts、Cesium、MapLibre 冲突。
- 不要复制星识 `agent-orchestrator.js` 的 `/api/agents/execute` SSE 协议。GIS 的真实协议是 `/api/v1/agent/threads/{thread_id}/stream`，并且是带持久化序号、请求 ID 和登录会话验证的 GET 续读。
- 不要在 GIS AI 网络失败时切换到星识式 mock fallback 并把模拟结果当真实研究结果。科研系统必须明确显示“模型不可用/数据不足/未执行”。
- 不要直接启用星识 `HallucinationGuard` 的代码执行验证。GIS 当前明确把研究代码执行标为不可用，原因是尚未部署 OS 级隔离运行器。
- 不要默认增加 Qdrant。GIS 的研究数据首先应从固定快照、运行产物和 evidence_key 取证；向量检索只能作为方法文档/论文资料的辅助检索，不能取代结构化证据。


## 3. 文件级迁移映射：星识哪里搬到 GIS 哪里

### 3.1 设计令牌与主题系统

| 星识源文件 | GIS 目标位置 | 迁移方式 | 具体改造 |
|---|---|---|---|
| `static/css/tokens.css` | `frontend/src/styles/tokens.css`（新增） | 抽取三层结构 | 保留原始 HCL/OKLCH 参数、品牌色阶、语义色、surface、shadow、radius、spacing、typography；改成 GIS 语义命名 |
| `static/js/theme.js` | `frontend/src/stores/theme.ts`（新增） | TypeScript/Pinia 重写 | 六套主题 + `data-theme` + localStorage；删除星识 API 同步、壁纸视频、`window.StarTheme` 全局接口 |
| `static/css/animations.css` | `frontend/src/styles/animations.css`（新增） | 选择性复用 | 迁移 fade/slide/scale/shimmer/pulse/spin/stagger/hover-lift；增加 `prefers-reduced-motion`；不对地图 canvas 做 transform/filter |
| `static/css/components-cards.css` | `frontend/src/styles/components.css`、`frontend/src/components/ui/` | 组件化改造 | 迁移 `.app-card`、`.app-stat-card`、`.app-chart-card` 的视觉规格；改为 Vue 组件和 scoped CSS |
| `static/css/components-buttons.css` | `frontend/src/components/ui/UiButton.vue`（新增） | Vue 包装 | Primary/Secondary/Ghost/Danger/Loading 状态；可内部封装 Element Plus，不重写其交互 |
| `static/css/components-modals.css` | `frontend/src/components/ui/UiDialog.vue`（新增） | Element Plus 适配 | 用 `ElDialog` 实现弹窗，复用星识圆角、遮罩、阴影和头尾布局 |
| `static/css/components-toast.css`、`static/js/toast.js` | `frontend/src/composables/useToast.ts`、`frontend/src/components/ui/ToastHost.vue`（可选） | Vue 化 | 用响应式状态/Element Plus Notification；不使用 `innerHTML` 和全局 `window.Toast` |

**关键细节：** 当前 `frontend/src/styles/theme.css` 已定义 `--holo-bg-0`、`--holo-primary`、`--holo-panel`、`--holo-border` 等变量，并且 `frontend/src/main.ts` 最后固定执行 `document.documentElement.classList.add('dark')`。新主题层不能简单覆盖旧变量；应保留一层兼容别名，把旧 `--holo-*` 指向新语义令牌，并由主题 Store 决定是否给根元素添加 `dark` class。

建议主题方案：

- `mountain-mist`：浅色山城雾蓝，作为默认科研工作台主题。
- `forest`：森林绿，适合生态/土地覆盖分析。
- `sakura`：樱语粉，作为柔和主题。
- `midnight`：深色琥珀。
- `nebula`：深色星云紫。
- `cyber`：深色霓虹青。

六套主题是星识当前 `tokens.css` / `theme.js` 的六个主预设（dawn、forest、sakura、midnight、nebula、cyber）的 GIS 化命名；不是要把星识壁纸系统搬进 GIS。

### 3.2 前端页面壳与路由

| 星识源 | GIS 目标 | 具体迁移 |
|---|---|---|
| `static/html/hub.html` 的主工作台信息组织 | `frontend/src/App.vue` | 抽取侧栏分组、顶部工具栏、页面标题和状态区；不复制 Alpine DOM |
| `static/css/components-navbar.css` | `frontend/src/styles/shell.css`（新增） | 重新写成 GIS 固定侧栏、顶部栏、面包屑和响应式抽屉 |
| `static/html/settings.html` 的主题设置交互 | `frontend/src/components/ui/ThemeSwitcher.vue`（新增） | 六主题切换、当前主题状态和预览 |
| 星识各页面的页面级 JS 组织方式 | `frontend/src/views/` | 借鉴“页面视图 + 独立 composable”的拆分方式，保留 Vue Router |

GIS 当前 `App.vue` 已经有会话检查、退出登录、目录快照刷新和路由跳转保护。改版时只重构工作区 template/CSS，保留 `showWorkspace`、`signOut()`、`useSessionStore()`、`useCatalogHeadStore()` 以及登录跳转逻辑。

建议页面结构：

```text
frontend/src/
├── App.vue                         # 左侧固定导航 + 顶部工具栏 + RouterView
├── router.ts                       # 增加 reports 路由，不改现有权限守卫
├── stores/
│   ├── session.ts                  # 原样保留
│   ├── catalogHead.ts              # 原样保留
│   └── theme.ts                    # 新增：主题状态
├── styles/
│   ├── tokens.css                  # 新增：主题和语义令牌
│   ├── theme.css                   # 改造：兼容现有 holo/Element Plus
│   ├── animations.css              # 新增：通用动效
│   └── shell.css                   # 新增：侧栏/顶部栏/响应式
├── components/ui/
│   ├── UiCard.vue                  # 新增
│   ├── UiButton.vue                # 新增
│   ├── UiDialog.vue                # 新增
│   └── ThemeSwitcher.vue           # 新增
└── views/
    ├── Home.vue                    # 继续复用 GeoScene overview
    ├── MapPage.vue                 # 继续复用 GeoScene
    ├── DataCenter.vue              # 继续复用现有资料组件
    ├── AnalysisRoom.vue            # 继续复用现有分析组件
    ├── AssistantPage.vue           # 继续复用 AssistantWorkbench
    └── ReportCenter.vue             # 新增：聚合报告/导出入口
```

### 3.3 Agent 与 AI 研究助手

| 星识源文件 | GIS 目标位置 | 改造思路 |
|---|---|---|
| `app/agents/io_schema.py` 的 `AgentEnvelope` | `apps/agent/roles/contracts.py`（新增） | 增加 `snapshot_id`、`run_id`、`sources`；统一 GIS Agent 的输入输出 |
| `app/services/tutor_engine/pipeline_gate.py` 的分阶段管线 | `apps/agent/roles/router.py`（新增） | 意图分流：数据问答、空间解释、集约评价、证据查询、报告生成、管理提议 |
| `app/services/tutor_engine/engine.py` 的职责编排 | `apps/agent/roles/dispatcher.py`（新增） | 只调度 GIS 已有 tools，不搬星识的数据库、上下文画像、学习记忆 |
| `app/services/kb/citation_retriever.py`、`source_ref.py` | `apps/agent/roles/evidence.py`（新增）及现有 `frontend/src/components/assistant/ResultCitation.vue` | 让回答引用 GIS `evidence_key`、原件 ID、快照、运行和方法版本 |
| `app/services/tutor_engine/hallucination_guard.py`、`app/agents/audit.py` | `apps/agent/roles/answer_guard.py`（新增） | 对回答中的数值、区县、年份、方法版本做证据约束；缺少证据则提示缺失，不做主观置信度替代 |
| `static/js/agent-bus.js` | 可选 `frontend/src/composables/agentEventBus.ts` | 仅当多个面板确实需要跨组件订阅时引入；当前 `api/streams.ts` 已有强类型事件解析，不能再造一套 SSE 解析器 |
| `static/js/agent-orchestrator.js` | 不直接迁移；只借鉴状态机概念 | GIS 后端继续由 `apps/agent/replies.py` 驱动，前端继续用 `useAssistantReply.ts` 和 `api/streams.ts` |

**推荐的 GIS 专家角色划分：**

| Agent 角色 | 可调用的现有工具 | GIS 职责 |
|---|---|---|
| Data Agent | `query_panel`、`describe_dictionary`、`list_versions` | 数据完整性、指标定义、来源和版本解释 |
| Spatial Agent | `district_profile`、`ranking` | 区县空间差异、年度变化和排名解读 |
| Evaluation Agent | `run_evaluation` | 解释扩张/集约/关联评价的输入和方法；提交运行仍须用户明确指令 |
| Evidence Agent | `read_report`、证据读取能力 | 查找原件、证据键、方法版本和计算来源 |
| Report Agent | `read_report` | 汇总已发布运行报告，不编造未计算指标 |
| Governance Agent | `propose_management` | 只提出快照切换、回滚、冲突处理、暂存导入提议；不能自行批准 |

**必须沿用 GIS 当前权限链：** `Scope` → `tools.call_tool()` → `ToolResult` → `replies.py` → `events.py` → 前端 `streams.ts`。新增角色层不能绕过 `apps/agent/tools.py` 的工具白名单，也不能绕过 `approvals.py`。

### 3.4 具体 Agent 代码改造示例

星识 `app/agents/io_schema.py` 的核心思想是统一 AgentEnvelope；GIS 可改成下面这种**新增契约**。这是一段迁移示例，不是声称仓库当前已有该文件：

```python
# apps/agent/roles/contracts.py
from dataclasses import dataclass, field
from typing import Any, Literal

GISAgentRole = Literal[
    "data", "spatial", "evaluation", "evidence", "report", "governance"
]

@dataclass(frozen=True)
class GISAgentEnvelope:
    request_id: str
    role: GISAgentRole
    snapshot_id: int
    run_id: int | None
    payload: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, Any] = field(default_factory=dict)
    elapsed_ms: int = 0
    fallback: bool = False
    error: str = ""
```

把星识的 MasterController 改造成 GIS 的“受限工具路由”，不要让每个 Agent 自己连数据库：

```python
# apps/agent/roles/dispatcher.py
from apps.agent import tools
from apps.agent.contracts import AgentProblem
from .contracts import GISAgentEnvelope

ROLE_TOOLS = {
    "data": {"query_panel", "describe_dictionary", "list_versions"},
    "spatial": {"district_profile", "ranking"},
    "evaluation": {"run_evaluation"},
    "evidence": {"read_report"},
    "report": {"read_report"},
    "governance": {"propose_management"},
}

def dispatch(scope, role, tool_name, arguments, *, elapsed_ms=0):
    if role not in ROLE_TOOLS or tool_name not in ROLE_TOOLS[role]:
        raise AgentProblem("role_tool_denied", "该研究角色无权调用此工具。")

    # 二次经过 GIS 原有 Serializer、工具白名单、Scope 与结果大小限制
    result = tools.call_tool(scope, tool_name, arguments)

    return GISAgentEnvelope(
        request_id=str(scope.entry.request_id),
        role=role,
        snapshot_id=scope.entry.snapshot_id,
        run_id=result.run_id or scope.entry.run_id,
        payload=result.data,
        sources=result.sources,
        elapsed_ms=elapsed_ms,
    )
```

说明：

- `ROLE_TOOLS` 是角色级白名单，`tools.TOOLS` 是工具级白名单，两层都保留。
- `scope.entry.snapshot_id` 和 `scope.entry.run_id` 不能由模型随意改写。
- `result.sources` 必须继续传给事件流和审计。
- `governance` 只能返回 pending approval；最终执行仍由 `apps/agent/approvals.py` 完成。
- 第一阶段可先不新增多 Agent 调度，先将现有工具按职责分组并补充前端显示；确认单 Agent 工具链稳定后，再增加 Dispatcher。

### 3.5 证据引用与防幻觉改造

星识的 `CitationRetriever` 返回 `CitationHit(node_id, title, content, score, must_cite)`；`SourceRef` 强制每个知识节点有来源类型、引用和置信度。GIS 不应照搬 Qdrant 作为核心数据检索，而应将引用锚点改成已有的计算证据：

- `apps/analysis/provenance.py::register_evidence()` 生成 run-scoped `evidence_key`。
- `apps/analysis/results.py` 只读取成功运行登记的私有产物。
- `apps/analysis/report.py` 生成绑定运行版本、快照、边界、方法版本和口径说明的 Markdown 报告。
- `apps/agent/replies.py::_result()` 已把 snapshot/run/source 写入事件并审计。
- 前端已有 `frontend/src/components/assistant/ResultCitation.vue`、`frontend/src/components/analysis/ResultEvidence.vue`。

建议回答证据结构：

```json
{
  "snapshot_id": 18,
  "run_id": 42,
  "evidence_key": "由 GIS register_evidence 生成的真实键",
  "region_code": "真实区划代码",
  "year": 2022,
  "metric": "真实指标 key",
  "method_version": "运行绑定的方法版本",
  "source_asset_sha256": "原件 SHA-256"
}
```

回答校验顺序：

1. 回答中的区县、年份和指标是否在当前 `Scope` 内。
2. 回答中的数值是否能从当前 run 的结果产物读取。
3. 回答中的来源是否存在对应 `evidence_key`。
4. 运行的 snapshot、boundary edition、method_version 是否一致。
5. 若缺失证据，输出“当前快照无可核验证据”，不能用向量检索相似文本补成实测值。

`app/services/tutor_engine/hallucination_guard.py` 的四层结构可以作为流程参考，但它面向学习教材/Web/代码场景；GIS 应实现数据与证据校验，不直接复用其教材引用阈值或代码执行层。Qdrant 可留给未来的论文/方法文献知识库，不参与统计结果的权威查询。

### 3.6 可观测性、安全和健康检查

| 星识源 | GIS 目标 | 迁移策略 |
|---|---|---|
| `app/core/trace.py` | 新增 `config/trace.py` 或 `apps/api/middleware/trace.py` | 使用 contextvars + W3C traceparent；在 Django middleware 中生成/透传 trace_id，并把 ID 写入请求日志 |
| `app/services/audit_log.py` | 继续使用 `apps/agent.models.AgentAudit`、`apps/agent/contracts.py::record_audit()` | 不迁移 JSONL 文件存储；GIS 已有数据库审计 |
| `app/api/health.py`、`app/core/health_worker.py` | 新增 GIS health/readiness endpoint | 检查 DB、资料目录、worker 最近心跳、本地模型可用性；不要照抄只做 import 检测的简化探针 |
| `SecurityHeadersMiddleware`、`OriginCheckMiddleware` | `config/settings.py` 的 Django middleware/security 配置 | 适配 Django CSRF、Origin、CSP 和同源静态壳，不复制 FastAPI middleware |
| `RequestSizeLimitMiddleware` | Django 上传/API 层 | 对上传分片、AI 请求、导出设置明确上限；继续沿用 `LAND_UPLOAD_PART_SIZE` |

GIS 已有 `SESSION_COOKIE_HTTPONLY`、SameSite、CSRF 中间件、`ProjectSessionAuthentication`、`IsAuthenticated`、`private_responses` 和请求级权限。安全改造是补强，不是替换。

### 3.7 测试体系迁移

| 星识测试资产 | GIS 对应位置 | 实施方式 |
|---|---|---|
| `tests/frontend/unit/toast.test.js` | `frontend/src/__tests__/` | 为 Vue Toast/通知封装补 Vitest |
| `tests/frontend/unit/agent-bus.test.js` | `frontend/src/__tests__/` | 如引入 typed event bus，测试订阅/退订、异常隔离、重复订阅 |
| `tests/frontend/e2e/visual.spec.js` | `frontend/e2e/` | 对总览、地图、数据、分析、AI、报告六个页面做视觉快照 |
| `tests/frontend/a11y/a11y.spec.js` | `frontend/e2e/` | 引入 `@axe-core/playwright`，对 WCAG 2.1 AA 核心页面做扫描 |
| `tests/services/`、`tests/tutor_engine/` | `apps/agent/tests/` | 新增角色路由、证据锚定、越权工具拒绝测试 |
| `.github/workflows/test.yml` | `.github/workflows/tests.yml` | 保留现有 Django、frontend、browser 三个 job；增加主题、a11y、视觉快照检查 |

GIS 当前已经有 `.github/workflows/tests.yml`，包含 Django、前端、浏览器测试三个 job；不要直接替换成星识的五 job workflow。应该在当前 CI 上增量添加。


## 4. 具体代码应该怎样改

### 4.1 第一步：把星识 Tokens 改造成 GIS 语义令牌

星识 `static/css/tokens.css` 的核心不是某几个颜色，而是三层结构：

1. 原始参数：`--_brand-h/c/l`、`--_neutral-h/c`、`--_shadow-strength`。
2. 计算色阶：`--brand-50` 到 `--brand-900`，通过 `oklch()` 和 `color-mix()` 生成。
3. 语义令牌：`--surface-page`、`--surface-card`、`--surface-glass`、`--text-heading`、`--shadow-md`、`--radius-lg`、`--space-md` 等。

GIS 新建 `frontend/src/styles/tokens.css`，建议最小实现：

```css
:root {
  /* GIS 品牌原语：山城雾蓝 + 地理青 */
  --_brand-h: 194;
  --_brand-c: 0.13;
  --_brand-l: 48%;
  --_neutral-h: 218;
  --_neutral-c: 0.012;
  --_shadow-strength: 0.10;

  --brand-500: oklch(var(--_brand-l) var(--_brand-c) var(--_brand-h));
  --brand-600: color-mix(in oklch, var(--brand-500), black 18%);
  --brand-100: color-mix(in oklch, var(--brand-500), white 80%);

  --surface-page: oklch(97% 0.008 220);
  --surface-card: oklch(100% 0 0);
  --surface-glass: color-mix(in oklch, var(--surface-card), transparent 18%);
  --border-glass: color-mix(in oklch, #8296a2, transparent 72%);

  --text-heading: #17303d;
  --text-body: #36515f;
  --text-muted: #738894;

  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --space-sm: 8px;
  --space-md: 16px;
  --space-lg: 24px;
  --shadow-sm: 0 2px 10px rgb(20 45 58 / 7%);
  --shadow-md: 0 12px 32px rgb(20 45 58 / 12%);
}
```

再给主题覆盖原语：

```css
[data-theme="forest"] {
  --_brand-h: 150;
  --_brand-c: 0.14;
  --_brand-l: 46%;
}
[data-theme="midnight"] {
  --_brand-h: 38;
  --_brand-c: 0.18;
  --_brand-l: 68%;
  --surface-page: #0c1722;
  --surface-card: #142331;
  --text-heading: #e7f1f5;
  --text-body: #c1d0d9;
  --text-muted: #91a7b4;
}
```

`frontend/src/styles/theme.css` 中原有 `--holo-*` 保留为兼容层：

```css
:root {
  --holo-bg-0: var(--surface-page);
  --holo-bg-1: var(--surface-page);
  --holo-primary: var(--brand-500);
  --holo-secondary: #7c4dff;
  --holo-accent: #d7a85e;
  --holo-text: var(--text-heading);
  --holo-text-dim: var(--text-muted);
  --holo-panel: var(--surface-glass);
  --holo-border: var(--border-glass);
}
```

这样可以逐页迁移，避免一次性改掉 `research.css`、`assistant.css`、`library.css` 中所有现有颜色。

### 4.2 第二步：把星识 theme.js 改成 Pinia Store

星识 `static/js/theme.js` 依赖 `window`、`localStorage`、`StarTheme` 全局 API、星识主题同步接口 `/api/user/theme/sync` 和壁纸资源。GIS 没有这些同名接口，因此只迁移“主题状态 + data-theme + 本地持久化”：

```ts
// frontend/src/stores/theme.ts（新增）
import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

const STORAGE_KEY = 'land-observatory-theme-v1'
const presets = ['mountain-mist', 'forest', 'sakura', 'midnight', 'nebula', 'cyber'] as const
export type ThemeId = typeof presets[number]

function readSavedTheme(): ThemeId {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (presets.includes(saved as ThemeId)) return saved as ThemeId
  } catch { /* 隐私模式或存储不可用时使用默认主题 */ }
  return 'mountain-mist'
}

export const useThemeStore = defineStore('theme', () => {
  const theme = ref<ThemeId>(readSavedTheme())
  const isDark = computed(() => ['midnight', 'nebula', 'cyber'].includes(theme.value))

  function apply(next: ThemeId) {
    if (!presets.includes(next)) return
    theme.value = next
    document.documentElement.dataset.theme = next
    document.documentElement.classList.toggle('dark', isDark.value)
    try { localStorage.setItem(STORAGE_KEY, next) } catch { /* 主题仍在当前会话生效 */ }
  }

  function init() { apply(theme.value) }
  return { theme, isDark, apply, init }
})
```

在 `frontend/src/main.ts` 中：

```ts
import { createPinia } from 'pinia'
import { useThemeStore } from './stores/theme'

const pinia = createPinia()
app.use(pinia)
app.use(router)
app.use(ElementPlus)

useThemeStore(pinia).init()
app.mount('#app')
```

把原来最后一行无条件 `document.documentElement.classList.add('dark')` 删除，改由主题 Store 决定。注意 Element Plus 的暗色 CSS 仍可保留，但必须由 `isDark` 同步控制，不允许浅色主题下继续强制 dark class。

### 4.3 第三步：重构 App.vue 为左侧导航 + 顶部工具栏

当前 `frontend/src/App.vue` 的关键逻辑应保留：

- `showWorkspace` 根据 `session.authenticated` 和 `route.meta.public` 决定是否显示工作区。
- `watch(showWorkspace)` 时刷新 `catalog.refresh()`。
- `signOut()` 处理退出、异常和回到登录页。
- 当前 `RouterView` 与路由守卫继续使用。

只替换工作区布局。目标结构：

```vue
<template>
  <div v-if="showWorkspace" class="workspace-shell">
    <aside class="sidebar">
      <RouterLink to="/" class="brand">国土空间研究平台</RouterLink>
      <nav>
        <RouterLink to="/">研究总览</RouterLink>
        <RouterLink to="/map">三维空间</RouterLink>
        <RouterLink to="/analysis">分析实验室</RouterLink>
        <RouterLink to="/data">数据中心</RouterLink>
        <RouterLink to="/assistant">AI 研究助手</RouterLink>
        <RouterLink to="/reports">报告中心</RouterLink>
      </nav>
      <div class="sidebar-footer">本地研究工作区</div>
    </aside>

    <section class="workspace-main">
      <header class="topbar">
        <div class="breadcrumb">重庆 · 国土空间研究 / 当前模块</div>
        <div class="topbar-actions">
          <span v-if="catalog.head">快照 #{{ catalog.head.snapshot_id }}</span>
          <ThemeSwitcher />
          <button type="button" @click="signOut">退出</button>
        </div>
      </header>
      <main class="content"><RouterView /></main>
    </section>
  </div>
  <main v-else-if="route.meta.public"><RouterView /></main>
  <p v-else class="waiting">正在检查本地会话…</p>
</template>
```

注意：`ThemeSwitcher` 是新增 Vue 组件；导航目标 `/reports` 需在 `frontend/src/router.ts` 注册。侧栏不要写死在每个页面中，避免后续重复。

### 4.4 第四步：新增通用 UI 组件，但不覆盖 Element Plus

| 新组件 | 内部实现建议 | 用途 |
|---|---|---|
| `UiCard.vue` | `<section class="ui-card">` + slot | 统计卡、图表卡、面板 |
| `UiButton.vue` | 包装 `ElButton`，统一 type/size/loading | 页面主操作 |
| `UiDialog.vue` | 包装 `ElDialog` | 冲突详情、审批确认 |
| `ThemeSwitcher.vue` | 使用 `useThemeStore()` | 六主题切换 |
| `ToastHost.vue` | 使用 `ElNotification` 或响应式 Toast 队列 | 上传完成、分析失败、审批结果 |

不要把星识的 `components-glass.css` 整体复制到 `main.ts`。GIS 地图 canvas、ECharts SVG/canvas 和 Element Plus 都有自身样式契约；玻璃效果只允许应用在卡片、侧栏、工具栏等 DOM 容器上。

### 4.5 第五步：新增 GIS 研究角色层，底层工具仍走现有代码

第一阶段只给现有工具加角色标签和审计展示；第二阶段再拆出独立角色类。不要一开始就把 `apps/agent/replies.py` 重写成 LangGraph。

当前工具和业务的对应关系：

| 现有工具 | 现有服务 | 目标角色 |
|---|---|---|
| `query_panel` | `apps/agent/catalog_tools.py` | Data Agent |
| `district_profile` | `apps/agent/catalog_tools.py` | Spatial Agent |
| `ranking` | `apps/agent/run_tools.py` | Spatial Agent |
| `run_evaluation` | `apps/agent/run_tools.py` + `apps/analysis/runs.py` | Evaluation Agent |
| `read_report` | `apps/agent/run_tools.py` + `apps/analysis/results.py` | Evidence/Report Agent |
| `list_versions` | `apps/agent/catalog_tools.py` | Data Agent |
| `propose_management` | `apps/agent/approvals.py` | Governance Agent |

调用链保持：

```text
AssistantWorkbench
  → agentApi.reply()
  → apps/agent/requests.py
  → apps/jobs/worker.py
  → apps/agent/replies.py
  → GIS role dispatcher（新增）
  → apps/agent/tools.py（现有白名单）
  → apps/analysis / apps/library（现有业务服务）
  → apps/agent/events.py（持久化事件）
  → frontend/src/api/streams.ts（现有 SSE 解析）
  → ChatStream / ActionLog / ResultCitation
```

### 4.6 第六步：报告中心只聚合，不重复计算

新增：

- `frontend/src/views/ReportCenter.vue`
- `router.ts` 中 `/reports` 路由
- 可选 `frontend/src/components/reports/ReportList.vue`、`ReportPreview.vue`

复用：

- `frontend/src/api/analysis.ts` 中的现有查询/报告/导出 API。
- `frontend/src/components/analysis/RunExports.vue` 的 CSV、GeoJSON、Report、ZIP 下载逻辑。
- `apps/analysis/report.py` 的固定运行报告生成。
- `apps/analysis/result_views.py` 的结果与导出接口。

页面应展示：运行 ID、快照 ID、边界版本、方法版本、年份、指标、质量说明、排除项、证据来源和导出入口。报告必须跟随已成功的固定运行，不能把当前活动快照和历史报告混用。

## 5. GIS 毕设改造完成后的最终功能清单

以下将“当前已存在”与“本方案新增/改造后目标”明确分开。

### 5.1 研究总览

**当前已存在：**
- 首页 `Home.vue` 复用 `GeoScene.vue` overview。
- 地图和已完成分析运行关联，支持选择历史运行。
- 指标、年份、区县选择会联动到同一个分析运行。

**改造后目标：**
- 左侧固定导航、顶部工具栏、面包屑、研究范围和快照状态统一。
- 首屏显示研究数据覆盖、当前运行、最近成果、待核对资料等真实状态。
- 趋势、排行、数据质量和地图统一视觉语言。
- 所有首屏 KPI 从真实 API/当前快照读取；无数据时显示缺件，不显示伪造的 0。

### 5.2 三维空间专题

**当前已存在：**
- Cesium 3D / MapLibre 2D / 结果表回退。
- 区县边界、指标颜色/高度编码、区县点选、年份/指标/运行联动。
- 本地 Cesium 资源路径约束，不依赖 Cesium ion token。

**改造后目标：**
- 统一地图工具栏、图层抽屉、图例、时间轴、区县详情面板。
- 2D/3D/表格视图切换。
- 当前运行、快照、边界版本始终可见。
- 颜色、透明度和动效遵循主题系统，但不对地图渲染 canvas 做玻璃滤镜。
- 明确“指标拉伸高度是可视编码，不等于真实建筑高度或 DEM 地形”。

### 5.3 数据中心

**当前已存在：**
- 导入与任务、资料目录、冲突核对、快照管理四个功能分区。
- 上传、内容探测、原件 SHA、证据、导入历史、任务进度、版本查看。
- 固定快照查看与当前工作快照分离。

**改造后目标：**
- 采用清晰的步骤条：上传原件 → 声明口径 → 预览质检 → 冲突核对 → 发布快照。
- 文件卡片、任务进度、冲突候选和版本差异统一视觉组件。
- 重要冲突使用详情弹窗；发布/回滚继续走现有审批和修订检查。
- 缺失年份/指标显示“缺件/未覆盖”，不以 0 替代。

### 5.4 分析实验室

**当前已存在：**
- `expansion` 建设用地扩张分析。
- `intensive` 集约利用 TOPSIS 评价。
- `association` 扩张与集约关联分析。
- 参数方案保存、输入可用性检查、固定快照、历史运行、重跑、运行结果、ECharts 和导出。

**改造后目标：**
- 三种分析模板采用卡片选择。
- 输入、参数、依赖运行、数据覆盖与缺失原因分区展示。
- 分析执行阶段可视化：检查输入 → 计算 → 发布。
- 结果区提供地图、趋势、排行、转移矩阵、敏感性和证据详情。
- 运行历史展示方法版本、输入快照和 freshness 状态。

### 5.5 AI 研究助手

**当前已存在：**
- 本地 Ollama 优先；云端默认关闭。
- 对话线程、消息、流式事件、历史续读、工具操作日志、审计、审批。
- 工具参数校验、结果大小限制、快照/运行/区县/年份作用域约束。
- 管理操作必须先提议、再由用户批准。

**改造后目标：**
- 研究问题自动路由到 Data / Spatial / Evaluation / Evidence / Report / Governance 角色。
- 回答中的指标、数值、年份、区县和方法版本绑定到 `evidence_key`。
- 研究过程面板展示当前 Agent、工具、运行 ID、快照 ID、来源和耗时。
- 无来源的结论明确标为“未核实”，不输出貌似真实的数值。
- 任何管理动作仍需现有审批流程。
- 代码执行保持禁用，直到 OS 级隔离运行器真实部署并通过验收。

### 5.6 报告中心（新增页面）

- 汇总已完成分析运行及其报告。
- 按运行类型、年份、快照、区划和方法版本筛选。
- 报告预览、来源证据、口径说明、缺失与排除记录。
- 下载 CSV / GeoJSON / Markdown 报告 / ZIP。
- 提供适合毕设展示的报告封面和图表排版，但不更改计算结果。

### 5.7 平台体验与工程能力

- 六套主题、主题持久化、统一设计令牌。
- 卡片、按钮、弹窗、Toast、表单和状态徽章统一。
- 页面淡入、任务 Shimmer、状态脉冲、hover 微动效。
- 桌面固定侧栏；中等宽度折叠；移动端抽屉。
- 键盘焦点、无障碍标签、低动态效果偏好。
- 请求 trace_id、worker 任务关联、AI 审计、服务健康状态。
- Vitest、Playwright、视觉快照、axe 无障碍检查。

## 6. 目标信息架构与最终导航

```text
研究工作台
├── 研究总览             /
├── 三维空间             /map
├── 分析实验室           /analysis
├── 数据中心             /data
├── AI 研究助手          /assistant
└── 报告中心             /reports       （新增）

系统与项目
├── 当前快照/版本        由数据中心现有能力提供
├── 服务状态             health endpoint（建议新增）
└── 主题设置             ThemeSwitcher（新增）
```

### 6.1 首页信息优先级

1. 当前研究范围、数据快照、年份和指标。
2. 真实地图与最重要的研究结论。
3. 扩张趋势、集约得分、区县排行和关联结果。
4. 数据覆盖、缺件、冲突和最近任务。
5. 来源与方法说明。

首页不应把 AI 聊天、装饰动画和大量统计卡片放在地图/研究结论之前。

## 7. 分阶段迁移顺序

| 阶段 | 修改范围 | 交付 | 验收门槛 |
|---|---|---|---|
| P0 基线与保护 | 新建迁移分支；记录当前 SHA；跑现有测试 | 可回滚基线 | main 不动；现有测试结果可追踪 |
| P1 设计令牌 | `tokens.css`、`theme.css`、`stores/theme.ts`、`main.ts` | 六主题、颜色/间距/圆角/阴影统一 | 六主题切换无刷新；Element Plus 正常；地图不受污染 |
| P2 UI 组件与壳 | `App.vue`、`shell.css`、UiCard/UiButton/UiDialog/Toast | 左侧导航、顶部栏、组件库 | 六路由可用；登录/退出/会话守卫不回归 |
| P3 页面视觉 | Home/Map/Data/Analysis/Assistant 视觉重构 | 完整工作台样式 | 不改 API/字段/图层 ID；功能 E2E 通过 |
| P4 GIS Agent | `apps/agent/roles/`、角色路由、Envelope、证据约束 | 专业研究 Agent | 工具越权拒绝；快照/运行作用域测试通过 |
| P5 报告中心 | `ReportCenter.vue`、`router.ts` | 报告聚合页 | 只读取成功运行；导出文件与既有接口一致 |
| P6 可观测性 | trace middleware、health/readiness | 服务状态和请求追踪 | trace_id 能贯穿请求/worker/审计 |
| P7 质量门禁 | Vitest、Playwright、视觉、a11y、CI | 稳定交付 | 全部必需检查通过；视觉快照人工 review |

**每阶段独立提交，先合并主题/组件，再合并页面，再合并 Agent/报告。不要把视觉改造、数据库迁移和计算内核修改放在同一个大提交里。**

## 8. 验证与验收方案

### 8.1 当前仓库已有的验证命令

后端：

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn
```

前端（`frontend/`）：

```bash
npm ci
npm run generate:api
npm run type-check
npm run build
npm run test
npm run test:e2e
```

### 8.2 本次检查中可确认的历史验收记录

`docs/validation-report.md` 当前记录的一个验收时点：

- Django 全量测试：623 项通过，跳过 2 项（报告标注为平台能力限制）。
- 前端 Vitest：10 个文件、37 项通过。
- 前端 type-check 与 Vite build 通过。
- Chrome E2E 主流程和生产离线用例有通过记录。
- 真实 WebGL 3D 和真实本机 Ollama 未验证。
- Docker 镜像/Compose 未运行。
- 全国县级数据尚无完整经核验数据；合成夹具只用于验收，不是实证结果。

上述是仓库报告记录，不是本轮重新执行的测试。本轮仅做代码和文档检查，没有在本地环境运行两个项目。

### 8.3 新增验收用例

**主题/组件：**
- 六套主题切换、刷新后持久化、localStorage 不可用时回退。
- 深浅主题下 Element Plus 表单、弹窗、表格、ECharts 显示正确。
- `prefers-reduced-motion` 下动画降级。
- 地图 canvas/Worker/工具栏不受全局玻璃样式影响。

**GIS 页面：**
- 登录、退出、路由保护和快照刷新不变。
- 地图 3D/2D/表格回退可用。
- 数据上传、冲突核对、版本切换/回滚不变。
- 三种分析模板、历史运行、重跑、导出不变。
- 报告中心只显示真实成功运行，不生成虚构结果。

**AI：**
- 角色不能调用不属于自己的工具。
- `snapshot_id`、`run_id`、`boundary_edition_id` 不可被模型改写越权。
- SSE 重连后事件不重复、不跳号。
- 新登录会话不能复用旧会话的待审批按钮。
- 管理提议过期、目录修订变化、重复审批均拒绝。
- 没有 evidence_key 的回答不得把数值写成实测结论。
- 本地模型不可用时明确报错，不转为 mock 研究结果。

**无障碍/视觉：**
- 总览、地图、数据、分析、助手、报告六页面视觉快照。
- WCAG 2.1 AA axe 扫描。
- 1366×768、1024×768、390×844 三种视口。
- 键盘导航、焦点可见、弹窗 Escape/焦点回收、表格横向滚动。

## 9. 风险、回滚与数据保护

| 风险 | 影响 | 控制方法 |
|---|---|---|
| 全局 CSS 冲突 | 地图、图表、Element Plus 样式异常 | 新增样式 scoped；不导入 `components-glass.css` 整包 |
| 主题切换不兼容 | 当前 `html.dark` 和 Element Plus 暗色变量冲突 | 统一由 Pinia 控制 dark class；保留 `--holo-*` 别名 |
| SSE 协议被覆盖 | AI 断线续读、审批或事件顺序异常 | 保留 GIS `api/streams.ts` 和 `apps/agent/events.py` |
| Agent 权限扩大 | AI 可能越权访问或修改数据 | 新角色只映射现有工具；二次经过 Serializer、Scope 和 Approval |
| 报告与快照错配 | 研究结论无法复算 | 报告绑定成功 run、snapshot、boundary、method_version |
| 动画影响地图性能 | Cesium/MapLibre 帧率下降 | 动画只放在 DOM 面板，不处理地图 canvas |
| 引入 Qdrant 等额外依赖 | 部署复杂度和数据来源混乱 | 第一阶段不引入；只使用结构化 evidence |
| 数据口径被视觉层改写 | 实证结果错误 | 不改 `apps/analysis/` 计算内核；UI 只展示 API 返回 |

**回滚策略：**

1. 每个阶段单独分支/提交，先在迁移分支验收。
2. P1/P2 出问题时，回滚 `tokens.css`、`theme.ts`、shell 和 UI 组件，不触碰数据库迁移。
3. P4 Agent 角色层出问题时，关闭新角色路由，回到现有 `tools.call_tool()` 直接调用链。
4. P5 报告中心出问题时，仍可通过现有 `RunExports.vue` 导出。
5. 不对原始资料、已发布快照、分析产物执行破坏性迁移；不把用户数据写入主题配置或前端 localStorage。

## 10. 明确不迁移的星识功能

| 星识能力 | 处理 | 原因 |
|---|---|---|
| 课程中心、课堂、教师管理 | 不迁移 | 与国土空间研究无关 |
| Monaco 代码工坊、代码练习 | 不迁移 | GIS 研究代码执行尚无 OS 级隔离环境 |
| 星宝宠物、植物林场、成就系统 | 不迁移 | 影响科研工作台专业性 |
| SM2 间隔重复、学习画像 | 不迁移 | 学习场景专属 |
| TTS/ASR/视频生成 | 暂不迁移 | 当前 GIS 核心任务不依赖 |
| 星识 FastAPI 路由和 SQLAlchemy 模型 | 不迁移 | 与 Django/DRF 和现有模型不兼容 |
| 星识完整静态 HTML 页面 | 不迁移 | 与 Vue Router/Pinia 结构不兼容 |
| Qdrant 作为研究结果主数据源 | 不迁移 | 研究结果必须以固定快照和证据产物为准 |
| 星识 mock fallback | 不迁移 | 不能让模拟输出被误认为真实科研结果 |

## 11. 最终实施目标与交付边界

完成上述迁移后，GIS 毕设将形成：

- **统一的现代 GIS 视觉系统：** 六主题、语义令牌、统一卡片/按钮/弹窗/Toast、响应式侧栏和顶部工具栏。
- **完整的科研工作台：** 研究总览、三维空间、数据中心、分析实验室、AI 研究助手和报告中心。
- **可解释的 GIS AI：** 专业角色路由、工具权限边界、证据引用、操作审计和人工审批。
- **可追踪的研究流程：** 数据快照、运行版本、方法版本、证据键、请求 trace 和 worker 状态。
- **可验收的工程质量：** 现有测试继续通过，并增加视觉、主题、无障碍和 Agent 权限测试。

本次交付的 HTML 是自包含设计预览，里面的指标数值、图表、区县图形和 AI 对话均为**示意数据/交互**，不会调用后端，也不代表现有系统已上线这些新 UI。实际改造必须按第 7 节分阶段执行，并通过第 8 节验收。

## 12. 主要代码参考链接

### GIS 毕设

- [README.md](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/README.md)
- [frontend/src/App.vue](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/App.vue)
- [frontend/src/main.ts](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/main.ts)
- [frontend/src/router.ts](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/router.ts)
- [frontend/src/styles/theme.css](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/styles/theme.css)
- [frontend/src/components/map/GeoScene.vue](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/components/map/GeoScene.vue)
- [frontend/src/components/map/MapSurface.vue](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/components/map/MapSurface.vue)
- [frontend/src/views/DataCenter.vue](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/views/DataCenter.vue)
- [frontend/src/views/AnalysisRoom.vue](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/views/AnalysisRoom.vue)
- [frontend/src/components/assistant/AssistantWorkbench.vue](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/frontend/src/components/assistant/AssistantWorkbench.vue)
- [apps/agent/replies.py](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/apps/agent/replies.py)
- [apps/agent/tools.py](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/apps/agent/tools.py)
- [apps/agent/approvals.py](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/apps/agent/approvals.py)
- [apps/analysis/spatial_compute.py](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/apps/analysis/spatial_compute.py)
- [apps/analysis/topsis.py](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/apps/analysis/topsis.py)
- [apps/analysis/provenance.py](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/apps/analysis/provenance.py)
- [docs/validation-report.md](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/blob/main/docs/validation-report.md)

### 星识 Star-Learn

- [README.md](https://github.com/JL753/Start-Knowledge-/blob/main/README.md)
- [docs/前端架构.md](https://github.com/JL753/Start-Knowledge-/blob/main/docs/前端架构.md)
- [docs/智能体与流水线.md](https://github.com/JL753/Start-Knowledge-/blob/main/docs/智能体与流水线.md)
- [docs/可观测性与安全.md](https://github.com/JL753/Start-Knowledge-/blob/main/docs/可观测性与安全.md)
- [docs/测试体系.md](https://github.com/JL753/Start-Knowledge-/blob/main/docs/测试体系.md)
- [static/css/tokens.css](https://github.com/JL753/Start-Knowledge-/blob/main/static/css/tokens.css)
- [static/css/animations.css](https://github.com/JL753/Start-Knowledge-/blob/main/static/css/animations.css)
- [static/js/theme.js](https://github.com/JL753/Start-Knowledge-/blob/main/static/js/theme.js)
- [static/css/components-cards.css](https://github.com/JL753/Start-Knowledge-/blob/main/static/css/components-cards.css)
- [static/css/components-buttons.css](https://github.com/JL753/Start-Knowledge-/blob/main/static/css/components-buttons.css)
- [static/css/components-glass.css](https://github.com/JL753/Start-Knowledge-/blob/main/static/css/components-glass.css)
- [static/js/agent-bus.js](https://github.com/JL753/Start-Knowledge-/blob/main/static/js/agent-bus.js)
- [static/js/agent-orchestrator.js](https://github.com/JL753/Start-Knowledge-/blob/main/static/js/agent-orchestrator.js)
- [app/agents/io_schema.py](https://github.com/JL753/Start-Knowledge-/blob/main/app/agents/io_schema.py)
- [app/services/tutor_engine/engine.py](https://github.com/JL753/Start-Knowledge-/blob/main/app/services/tutor_engine/engine.py)
- [app/services/tutor_engine/hallucination_guard.py](https://github.com/JL753/Start-Knowledge-/blob/main/app/services/tutor_engine/hallucination_guard.py)
- [app/services/kb/citation_retriever.py](https://github.com/JL753/Start-Knowledge-/blob/main/app/services/kb/citation_retriever.py)
- [app/core/trace.py](https://github.com/JL753/Start-Knowledge-/blob/main/app/core/trace.py)
- [tests/frontend/a11y/a11y.spec.js](https://github.com/JL753/Start-Knowledge-/blob/main/tests/frontend/a11y/a11y.spec.js)
