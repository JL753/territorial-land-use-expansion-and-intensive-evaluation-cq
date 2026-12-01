# 五页联动、双模型工作台与隔离执行 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用冻结的后端契约实现五个日常页面与登录；AI 通过同一资料快照、研究任务和结果服务查询与解释，敏感修改须批准。

**Architecture:** 类型化 REST/SSE 访问后端。Pinia 保存选中运行、区县和时间；Cesium 与 MapLibre 是同一份结果的两种渲染，ECharts 不计算第二套指标。模型事件追加落库，代码执行的安全边界在独立且实测的运行器。

**Tech Stack:** Vue 3 / TypeScript / Pinia / Element Plus / Cesium / MapLibre / ECharts / OpenAPI 类型、Django / DRF / SSE、Ollama / OpenAI 兼容网关、Vitest / Playwright。

---

[总计划](2026-07-16-county-land-system-completion.md) · [资料 API](2026-07-16-county-land-system-completion-01-library.md) · [分析 API](2026-07-16-county-land-system-completion-02-analysis.md)

## 文件边界

- `frontend/src/api/` 中 schema 生成不手改；`http.ts` 持有 CSRF/API 错误，`streams.ts` 负责 SSE，`uploadFile.ts` 负责分片和校验。`stores/` 只管会话和可序列化的选定快照/运行/县/年/指标，不持有 Cesium viewer 或文件句柄。
- `components/library/` 为资料表/上传/核对，`components/map/` 为渲染/图例/时间轴，`components/analysis/` 为方案和图表，`components/assistant/` 为对话与动作确认。`views/` 编排场景，文件与组件遵守 200 行上限，`legacy/` 不参与。
- `apps/agent/` 含网关、会话与 SSE、白名单工具、确认和运行器适配；不写解析或统计函数；`sandbox/` 只有可独立安装的受控镜像定义、工作脚本和依赖声明（不放用户代码或凭据）。

### C1：OpenAPI、统一会话客户端和 Vue 登录

**Files:** 新建 `apps/api/schema.py`、`frontend/src/api/http.ts`、`frontend/src/api/schema.d.ts`（生成）、`frontend/openapi.json`（生成）、`frontend/src/stores/session.ts`、`frontend/src/views/Login.vue`、`frontend/src/__tests__/session.spec.ts`；修改 `frontend/src/router.ts`、`frontend/src/App.vue`、`frontend/src/__tests__/app.spec.ts`、`frontend/package.json`、`frontend/package-lock.json`、`frontend/vite.config.ts`、`config/settings.py`；补 A/B 两段 serializers/views 各自的 schema annotations。

- [ ] **RED.** 模拟 `/auth/session={authenticated:false,...}`，直接走 `/map` 重定向 `/login`；登录成功回原路径，失败留在登录页，不把密码写进 Pinia；退出后重新访问 API 及受保护路由都拒绝。增加生成合同的断言：`paths` 包含 auth、上传、快照和 run 的已用字段。`cd frontend && npm.cmd run test -- session.spec.ts` 首次应因缺登录及守卫失败。
- [ ] **GREEN：冻结合同并使用类型。** DRF serializer/`extend_schema` 标记请求、响应、401/403/409；在 `apps/api/schema.py` 注册匹配 `apps.api.authentication.ProjectSessionAuthentication` 的 `OpenApiAuthenticationExtension`，将 `projectSession` 表示为 `{type:"apiKey",in:"cookie",name:settings.SESSION_COOKIE_NAME}`。在 schema post-process hook 中为 Django 原生会话路由声明真实响应模型：读取会话及登录不要求已有 session，退出要求 session，登录、退出及受保护写请求声明 `X-CSRFToken`。不要为生成 schema 停用中间件。将 A/B 路由表全部生成，旧 410 接口同样声明；C5–C8 新 API 随任务重新生成最终合同。Vite `/api` 代理保留同源 Host (`changeOrigin:false`)，可从 `LAND_DEV_API_TARGET` 指定隔离后端，移除公开 `/media` 代理。Pinia `ensureSession` 每次应用启动向服务器确认，不用前端缓存断言已登录。所有非安全请求带服务器旋转的 token，401 清空登录、查询缓存，403 显式提示；只接受本应用内的 `next`，不能跳外站。

```ts
import createClient from 'openapi-fetch'
import type { paths } from './schema'

let csrfToken = ''
export function setCsrfToken(value: string): void {
  csrfToken = value
}

export function applyCsrf(headers: Headers): void {
  if (csrfToken) headers.set('X-CSRFToken', csrfToken)
}

export const api = createClient<paths>({ baseUrl: '/api/v1', credentials: 'same-origin' })
api.use({
  onRequest({ request }) {
    if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method)) applyCsrf(request.headers)
    return request
  },
})
```

  `Login.vue` 用本地用户名/密码表单（明确 label、回车提交、错误文本），成功调用统一 store；`App.vue` 保留五个导航，已登录才显示工作区，另加退出按钮和当前资料版本。View 元数据 `public` 只给 `/login`。浏览器获取新的 session token 后遵守实际账号权限，不信任 URL 中的角色。
- [ ] **Verify.** 根目录 `python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn` 无 schema 错误。前端目录用 `npm.cmd install --save-exact openapi-fetch`、`npm.cmd install -D --save-exact openapi-typescript`（执行时锁定实际版本）。`generate:api` 脚本为 `openapi-typescript openapi.json -o src/api/schema.d.ts`；运行 `npm.cmd run generate:api && npm.cmd run type-check && npm.cmd run test`。回归既有五路导航和真实 CSRF，而非仅前端 mock。

### C2：数据接入中心、续传、核对与审计

**Files:** 修改 `frontend/src/views/DataCenter.vue`；新建 `frontend/src/api/uploadFile.ts`、`frontend/src/components/library/UploadPanel.vue`、`CatalogTable.vue`、`ConflictsPanel.vue`、`VersionsPanel.vue`、`JobProgress.vue`（均在 `frontend/src/components/library/`）、`frontend/src/__tests__/library.spec.ts`。

- [ ] **RED.** 验证选择原件后会自动提交一个导入批次（不点第二个「批准」按钮）；已有块相同跳过，不同文件不可续传；后端 pending 冲突只提示核对，不隐藏已更新可用数据。点击候选后显示依据，取舍提交旧 `revision` 得 409 后刷新而不是假成功。换页销毁定时轮询。`npm.cmd run test -- library.spec.ts` 在前端目录应先失败。
- [ ] **GREEN.** `UploadPanel` 支持 `.csv,.xlsx,.xls,.geojson,.json,.zip,.tif,.tiff`，显示上传/处理阶段、resume ID、声明与有歧义列映射，使用 `File.slice` 且同一时间最多握一个分片；上传完成立即创建批次并开始轮询真实后端状态。上传对象与 `received` 的校验不使用文件名判断。`CatalogTable` 选择面板/边界/栅格、年份、版本，展示来源/覆盖/有效事实，可授权下载原件。`ConflictsPanel` 展开两值/证据、选择理由与期望版本；`VersionsPanel` 可差异查看、显式切换/回滚，列出影响，写请求带 token。`JobProgress` 连上 import、analysis 共用状态字段，未知分母显示阶段，失败保留重试和说明。操作成功保留用户位置，无资料不显示假全国。`UploadPanel` 对照 A2 用下列摘要方法逐块校验：

```ts
export async function chunkDigest(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', await blob.arrayBuffer()))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export async function hasMatchingChunk(file: File, part: { index: number; sha256: string },
                                      partSize: number): Promise<boolean> {
  const start = part.index * partSize
  if (!Number.isInteger(part.index) || part.index < 0 || start >= file.size || partSize <= 0) return false
  return (await chunkDigest(file.slice(start, Math.min(start + partSize, file.size)))) === part.sha256
}
```

  分片 `PUT` 保持原始 `application/octet-stream` 正文，不用 base64/JSON；`credentials:'same-origin'`，通过 `applyCsrf(headers)` 带 CSRF，再带 `X-Chunk-SHA256`，收到 204 才继续。`POST /library/imports` 的网络重试沿用同一 `request_id`，修订声明或重新采用时用新 ID。收到 `reapply_required` 说明原批次在哪一历史版本，用户明确选择重新采用才发送 `reapply=true,expected_revision`；旧 revision 冲突时刷新而不隐式重提。失败保留原件和改映射/选回文件的入口，不把原始内容写进浏览器缓存。`JobProgress` 用取消信号与轮询上限，终态停止，手动重试用持久 `job_id`。资料摘要从 API 取，不从临时选中文件推论。
- [ ] **Verify.** 前端 `npm.cmd run type-check && npm.cmd run test -- library.spec.ts`；用真实 API 检查基准/新增/重复/冲突/同名异文件六种路径与不覆盖情况，详细浏览器场景 D1 跑。401 后不能从已打开页面下载刚才受保护的 URL。

### C3：共享三维/二维地图、时间轴与来源追踪

**Files:** 新建 `frontend/src/views/MapPage.vue`、`frontend/src/stores/selection.ts`、`frontend/src/components/map/GeoScene.vue`、`CesiumViewport.vue`、`MapLibreViewport.vue`、`MapLegend.vue`、`YearTimeline.vue`、`CountyEvidence.vue`（在 `frontend/src/components/map/`）、`frontend/src/__tests__/selection.spec.ts`；修改 `frontend/src/views/Home.vue`、`frontend/src/router.ts`、`frontend/src/styles/theme.css`、`frontend/package.json`、`frontend/package-lock.json`、`frontend/vite.config.ts`；替换路由后移除不再用的 `MapPlaceholder.vue`（先确认改动范围内旧内容只有占位）。

- [ ] **RED.** 存在年份 `[2015,2020,2022]` 时，播放按实际可用年而非补 2016；换到不含所选年的运行回到明确默认，`4x4` 窗口的缺测值不是 0。单元测试表格点击更新 `regionCode`，无 WebGL 时能查同一个运行的表。前端 `npm.cmd run test -- selection.spec.ts` 应因无 store/时间轴失败。
- [ ] **GREEN：共享状态和可操作场景。** `selection.ts` 存 `snapshotId,runId,regionCode,year,metric`，同步路由 query 前校验属于获取到的运行可用值。Inspector 读取该 run 的 `rows/charts/evidence`。Home 与 Map 共用 `GeoScene`，同一页面只建立一个渲染器；加载省→县、小区域默认斜俯视，可重置全国。Cesium 本地打包 Assets、Widgets、Workers、ThirdParty，部署基路径下设置 `CESIUM_BASE_URL`，关闭默认在线底图、地形和地理编码；可见来源署名来自本地数据，不能靠 ion token/raster 域名成功。用封顶拉伸和独立等高描边表示指标，明示非楼高；负值以有符号色阶区分，缺测用无值标记不画柱。固定 run 的图例领域跨年份复用。MapLibre 使用同一 WGS84 features 与指标，切换保留选择；WebGL 不可用时给结果表，不把 MapLibre 当作无 WebGL 的备用。切换/卸载销毁 viewer、source 和 handlers，并取消旧请求。PNG 捕获在实际渲染帧进行，包含图例和当前年份/版本，不出现空白/被跨域资源污染。

```ts
export function normalizedYear(year: number | null, availableYears: readonly number[]): number | null {
  if (year !== null && availableYears.includes(year)) return year
  return availableYears.length ? Math.max(...availableYears) : null
}

export function nextYear(year: number | null, availableYears: readonly number[]): number | null {
  const ordered = [...new Set(availableYears)].sort((a, b) => a - b)
  if (!ordered.length) return null
  const index = year === null ? -1 : ordered.indexOf(year)
  return ordered[(index + 1) % ordered.length] ?? null
}
```

  桌面 HUD 保持深蓝黑、斜俯视、青边、切角标题、左右可收折面板和底部年轴；琥珀只标警告与审批，不用厚亮边盖住图。数据页和模型图用低透明或实底。校验键盘和减少动态设置。普通预览允许人工导入清楚标注的合成资产以看效果，不默认将示例数据混入可研库，不增设大屏路由。
- [ ] **Verify.** 前端 `npm.cmd install --save-exact cesium maplibre-gl`、`npm.cmd install -D --save-exact vite-plugin-static-copy` 后锁依赖；`npm.cmd run type-check && npm.cmd run build && npm.cmd run test -- selection.spec.ts`。用生产构建在禁外网条件打开本地地图，无外部地图请求/资源 404；1366×768/1920×1080 核对两侧可收、图例可读、拖缩/钻取/点击/换年，验证 2D/3D 和表的数值来源一致。

### C4：专题模板、真实任务节点、ECharts 和报告

**Files:** 新建 `frontend/src/views/AnalysisRoom.vue`、`frontend/src/components/analysis/TemplateCards.vue`、`RunParameters.vue`、`WorkflowSteps.vue`、`ResultCharts.vue`、`ResultTable.vue`（在 `frontend/src/components/analysis/`）、`frontend/src/__tests__/analysis.spec.ts`；修改 `frontend/src/router.ts`、`frontend/package.json`、`frontend/package-lock.json`；路由替换后移除仅占位的 `AnalysisPlaceholder.vue`。

- [ ] **RED.** 打开 `expansion` 模板缺期时，界面显示 availability 原因，未发请求；选 2015/2020 后用一次 `request_id` 创建 run，节点随 worker `check_inputs/compute/publish` 真实变更，失败无成功勾。点排行区县时更新与 C3 一致的 store；旧运行 `freshness.status="recompute"` 时出现重算按钮，不自动替换。向新快照重跑集约/关联时，无兼容依赖禁提交。`npm.cmd run test -- analysis.spec.ts` 应先失败。
- [ ] **GREEN.** 用 B4 三种模板和 schema 构建选择表单，保存方案、重跑均走 `/analysis/` API，不能通过拖接节点执行任意脚本。原快照重跑沿用固定参数；新快照重跑若依赖其他运行，用可选列表填 B4 的 `replacement_runs` 并显示不兼容原因。`WorkflowSteps` 状态由 run/job 读到，避免从计时器假设进度。`ResultCharts` 用 ECharts 的同一套单位和色阶呈现趋势、排行、转移、权重敏感性、散点，`null` 就断线或标缺测；`ResultTable` 选择地区和报告/导出均带 run_id。ECharts 实例挂载时按需加载，尺寸变化时 resize，卸载时 dispose，PNG 带版本与图例。

```ts
export type Stage = 'check_inputs' | 'compute' | 'publish'
export type StageState = 'pending' | 'running' | 'done' | 'failed'
export const stages: readonly Stage[] = ['check_inputs', 'compute', 'publish']

export function stageState(stage: Stage, active: Stage | null,
                           status: 'queued' | 'running' | 'succeeded' | 'failed'): StageState {
  if (status === 'succeeded') return 'done'
  if (status === 'queued' || active === null) return 'pending'
  const current = stages.indexOf(active)
  const target = stages.indexOf(stage)
  if (target < current) return 'done'
  if (target > current) return 'pending'
  return status === 'failed' ? 'failed' : 'running'
}
```

  下载允许 csv/geojson/report，图表 PNG 使用有画布的已渲染实例；空态和未成功 run 不出现下载结果按钮。所有数值图形同 B5 rows 契约，图表替代文本给用户明确数量、单位和实际缺失；切换快照与选择旧 run 不自动把旧数据贴成新数据。
- [ ] **Verify.** 前端 `npm.cmd install --save-exact echarts vue-echarts` 锁定依赖；`npm.cmd run type-check && npm.cmd run test -- analysis.spec.ts && npm.cmd run build`。真实跑一次扩张、一次集约、一次关联，核对一个图表点/表行/地图选中/CSV 的运行标识、单位和证据。

### C5：本地和可选云端网关、白名单研究工具、持久 SSE

**Files:** 新建 `apps/agent/apps.py`、`apps/agent/models.py`、`apps/agent/gateway.py`、`apps/agent/tools.py`、`apps/agent/replies.py`、`apps/agent/events.py`、`apps/agent/views.py`、`apps/agent/serializers.py`、`apps/agent/urls.py`、`apps/agent/tests/test_gateway.py`、`apps/agent/tests/test_tools.py`、`apps/agent/tests/test_events.py`；修改 `config/settings.py`、`apps/api/urls.py`、`apps/jobs/worker.py`；生成 `apps/agent/migrations/0001_initial.py`。复用 A5 的 `apps/api/local_model.py`。

**API：** `GET /agent/status` 返回 `{local_available,cloud_enabled,sandbox_available,reason}`；`GET/POST /agent/threads`、`GET/POST /agent/threads/{thread_id}/messages`、`GET /agent/threads/{thread_id}/stream?request_id=UUID`、`GET /agent/threads/{thread_id}/export`、`GET /agent/audit`。POST 消息 `{request_id,text,snapshot_id,run_id,provider,share_scope}`；本地 `provider="ollama"`，云端 `provider="cloud"` 且显式 `share_scope="approved-summary"` 才允许向用户已配置平台发送选定摘要，`run_id` 可空。成功 202 `{request_id,job_id}`；线程/消息所属账号与会话认证匹配。JSON 与 SSE 的 `delta/action/result/error/done` 字段使用 schema 定义；其中上墙只接受 `{type:"selection",snapshot_id,run_id,region_code,year,metric}`。

- [ ] **RED.** 注入 provider 记录收到的内容。断开 Ollama 且没有云授权时，断言云调用数为 0；获得配置、请求明确并选择范围时，只有允许摘要被传送。用真实 service tests 断言询问已保存 run 读取固定快照，传未许可工具名、路径、URL 或模型想自行执行管理操作均被拒绝。两次同 `request_id` 只有一条 `agent.reply`；流读 `Last-Event-ID` 仅续传，不重跑。`python manage.py test apps.agent.tests.test_gateway apps.agent.tests.test_tools apps.agent.tests.test_events` 应先缺模块/路由。
- [ ] **GREEN：白名单和流分离。** `AgentThread` 用 UUID、owner、标题、创建时间；`AgentRequest(thread,request_id,kind,request_digest,job)` 对 `(thread,request_id)` 唯一，校验相同 UUID 重放的请求正文，改变则返回 409；`AgentMessage(request,role,text)` 对 `(request,role)` 唯一；`AgentEvent(request,sequence,kind,payload)` 对 `(request,sequence)` 唯一，作用域为本线程的本次请求。`AgentAudit` 有 action layer、state、elapsed、模型、摘要、来源指针与 actor。执行器从认证后的快照和选定 run 取得字典和账号范围；允许 `query_panel,district_profile,ranking,run_evaluation,list_versions,read_report,describe_dictionary,list_groups`，每工具参数经 serializer 和工作范围校验后复用 B4/B5 服务。`run_evaluation` 仅对用户明确要求提交研究任务，使用服务端幂等键；结果给出任务引用/版本，不让模型自己补数字。模型返回文本不能改权限，上传资料和工具结果作为数据。超过工具步数、超时或不可用产生明确事件，失败修正不超 3 次，拒绝的改变不重试。

```python
from typing import Literal
import json

EventKind = Literal["delta", "action", "result", "error", "done"]


def encode_event(sequence: int, kind: EventKind, payload: dict) -> str:
    if sequence < 1 or kind not in {"delta", "action", "result", "error", "done"}:
        raise ValueError("invalid stream event")
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return f"id: {sequence}\nevent: {kind}\ndata: {data}\n\n"
```

  `POST` 只入队 `agent.reply`，worker 写事件；`GET stream` 只读已持久事件，认证后用 `StreamingHttpResponse`，`no-store`，按 ID 续读，心跳不改变 ID。每次重连和直播心跳均检查会话未过期/退出，校验失败停止输出；其余停止条件为 `done`、连接切断或设置的时间上限。失败同时可查状态与审计。云网关服务端配置 `HTTPS` 与固定 provider 域，不由模型/request 填任意地址，不跟随跨站重定向；云默认禁用，无隐式 fallback。凭据仅进认证头、从不回显；不自动发本机路径、原件或全库。单位测试使用假 provider，不要求公网。真实 Ollama 还需用户服务及已取得的模型。
- [ ] **Verify.** `python manage.py makemigrations agent && python manage.py test apps.agent.tests.test_gateway apps.agent.tests.test_tools apps.agent.tests.test_events apps.analysis`。测试拒绝未登录、非法 stream 请求、非本线程、断线重连、消息重复、工具作用范围及无默认云流量。修改接口后按 C1 重新生成合同；`apps/api/errors` 不泄露数据路径、令牌或模型栈。

### C6：一次性敏感动作批准

**Files:** 新建 `apps/agent/approvals.py`、`apps/agent/approval_views.py`、`apps/agent/tests/test_approvals.py`；修改 `apps/agent/models.py`、`apps/agent/urls.py`、`apps/agent/serializers.py`、`apps/agent/tools.py`；生成 `apps/agent/migrations/0002_approvals.py`。

- [ ] **RED.** 一个模拟模型在已登录会话拟议切快照，尚无批准时库指针不变；拒绝/超期/换会话/底层 revision 已更新时不执行；有效同会话一次提交得到新 revision，原请求重播不得再次执行。重试模型不复用批准。`python manage.py test apps.agent.tests.test_approvals` 先失败。
- [ ] **GREEN.** `Approval` 绑定 `actor,session_digest,thread,action,parameters_hash,parameters,base_revision,expires_at,status`，登记时把真实用户影响摘要写 action 事件。支持 `POST /agent/approvals/{id}/decision`，`decision=approve|reject`，CSRF 后按登录会话和时效校验。明确白名单：已暂存文件导入、候选值取舍、切换/回滚、指定缓存重建、非敏感许可配置；不发 shell/HTTP/凭据操作，也不让模型填写批准。执行重用 A7 短事务或批准后入队，执行、消费、审计一致；需要库 revision 的操作校验同一版本 CAS，任务迟到时不应用过期决定。

```python
from datetime import datetime
from apps.agent.models import Approval


def consume_if_pending(approval_id: int, user_id: int, session_digest: str, now: datetime) -> bool:
    updated = Approval.objects.filter(
        pk=approval_id, actor_id=user_id, session_digest=session_digest,
        status="pending", expires_at__gt=now,
    ).update(status="accepted")
    return updated == 1
```

  在包住参数确认、CAS 和已登记动作的同一事务内调用上面函数；异常回滚不伪装成功，错误码区别 `approval_expired`、`approval_used`、`catalog_changed`。仅在审批收件人当前会话提供操作界面，工作台输出的文字不是审批。普通用户上传按 A7 自动走安全合并，不新增对无冲突资料的确认。
- [ ] **Verify.** `python manage.py makemigrations agent && python manage.py test apps.agent.tests.test_approvals apps.library.tests.test_catalog_api`。走实际快照切换、消息发生器和并发一次性 token；回放、已失效条件要留审计，故意拒绝不计成失败重试。重新生成 schema。

### C7：受控研究代码运行器、验收开关与禁用路径

**Files:** 新建 `apps/agent/sandbox.py`、`apps/agent/sandbox_policy.py`、`apps/agent/research_views.py`、`apps/agent/tests/test_sandbox.py`、`apps/agent/tests/test_sandbox_integration.py`、`sandbox/Dockerfile`、`sandbox/requirements.txt`、`sandbox/broker.py`、`sandbox/runner.py`；修改 `apps/agent/models.py`、`apps/agent/views.py`、`apps/agent/serializers.py`、`apps/agent/urls.py`、`apps/jobs/worker.py`；生成 `apps/agent/migrations/0003_sandbox_health.py`。初验选择 Linux 专用账号的 rootless Podman 运行器；没有符合条件环境时关闭执行功能，Windows 不用宿主 Python 代替。

- [ ] **RED.** 未配置、镜像/限制配置与验收记录不匹配、探测丢失/过期时 `/agent/status.sandbox_available=false`，直接请求执行也拒绝，不启动宿主解释器。重复请求不能再次执行，未登录或不属于该线程的请求拒绝。以合成资料在专用端跑一个正常求和和一个只读 SQL 查询，验证数据范围、只读输入、无网络、同步超时结束容器及子进程、内存/PID/输出限制。`python manage.py test apps.agent.tests.test_sandbox` 先因没有开关/接口失败；真实集成不在业务库或容器中注入真实资料。
- [ ] **GREEN：固定请求、任务和范围。** `POST /agent/threads/{thread_id}/research` 接 `{request_id,snapshot_id,input,language,code}`，仅使用已登录用户明确提交且已预览的代码，不注册给模型自动调用。`language=python|sql`；`input={kind:"panel",boundary_edition_id,region_codes,years,indicators}` 或 `{kind:"run_rows",run_id,region_codes,years,metrics}`；限制代码字节和资料范围，只允许同快照中可读源。返回 202 `{request_id,job_id}`，复用 C5 `AgentRequest` 幂等及 SSE，kind 为 `agent.research`；`result` 引用任务及产物，`GET /agent/threads/{thread_id}/research/{request_id}/artifacts/{asset_sha256}` 只向线程所有者返回该成功请求的已登记产物。运行器未就绪返回 `sandbox_unavailable`，不排入弱隔离任务。

  `apps/agent/sandbox.py` 在 worker 中经 B4/B5 取经审核范围的行，导出有界只读子集和准许范围清单，通过专用 Unix socket 向 `sandbox/broker.py` 发送受限请求及字节，不传宿主任意路径。Web 进程、模型、容器都没有该 socket 的写权限或 Podman 控制权限；只有独立 worker 账号可发请求。broker 在单独 Linux 账号下用固定参数运行已校验镜像，非特权、非 root、只读根、无网络、降能力、PID/CPU/内存上限及有限临时输出，watchdog 超时按容器标识终止并回收。容器只见授权子集，不挂 Django DB、资料原目录、服务 socket、凭据或配置。

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class SandboxReadiness:
    image_id: str
    network_blocked: bool
    filesystem_isolated: bool
    read_only_input: bool
    process_limit: bool
    memory_and_timeout: bool
    bounded_output: bool


def isolate_allowed(probe: SandboxReadiness | None, expected_image: str) -> bool:
    return bool(probe is not None and expected_image and probe.image_id == expected_image and all((
        probe.network_blocked, probe.filesystem_isolated, probe.read_only_input,
        probe.process_limit, probe.memory_and_timeout, probe.bounded_output,
    )))
```

  `sandbox/broker.py qualify --image-id <固定镜像ID> --report <私有验收文件>` 通过真实合成任务生成证据，记录镜像、运行时/隔离约束摘要，不接受手工指定通过项；`sandbox/broker.py serve --socket <本机socket> --image-id <固定镜像ID> --qualification <私有验收文件>` 仅接受通过且与当前约束吻合的记录。worker 以 `LAND_SANDBOX_SOCKET`、`LAND_SANDBOX_IMAGE_ID` 接入，将探测结果及时间写入 `SandboxHealth`，`/agent/status` 读取新鲜且匹配的结果，worker 每次派发前复核；无探测或配置变更须重测。`sandbox/runner.py` 只在容器内运行 Python 或查询已登记数据的只读 SQL；SQL 禁扩展、外部文件与库连接，仅允许读取指定数据和查询所需函数。OS 限制与 SQL 限制同时启用。只接收经结构、大小、类型和非链接校验的 JSON/CSV/PNG，在私有研究产物目录保存，浏览器授权下载，不在宿主执行或解读脚本。
- [ ] **Verify.** `python manage.py test apps.agent.tests.test_sandbox` 检查权限、幂等、有效输出、坏格式及超限丢弃；专用端按上一步先验收镜像，再用 `python manage.py test apps.agent.tests.test_sandbox_integration` 实际跑通过和阻断用例；在 D2/D4 记录启用条件、命令和失败原因。不可用时 T1/T3 和人工分析仍可用；不做 `subprocess python -I` 回退，不以 mock 或 PATH 上有容器客户端证明隔离。

### C8：AI 工作台、核查与上墙

**Files:** 新建 `frontend/src/views/Assistant.vue`、`frontend/src/api/streams.ts`、`frontend/src/components/assistant/ChatStream.vue`、`ActionLog.vue`、`ApprovalPanel.vue`、`ResearchPanel.vue`、`ResultCitation.vue`（在 `frontend/src/components/assistant/`）、`frontend/src/__tests__/assistant.spec.ts`；修改 `frontend/src/router.ts`、`frontend/src/stores/selection.ts`、`frontend/src/stores/session.ts`；替换路由后移除仅占位的 `AssistantPlaceholder.vue`。

- [ ] **RED.** SSE 模拟 `action → result → reconnect → done`，不创建第二条消息/任务；模型未连接仍可用数据接入/分析。管理审批和自定义研究执行只有在分别确认时才发请求；C7 未就绪显示原因，不发执行请求。拒绝当前运行范围之外的上墙引用。退出后关闭 SSE，清空受保护内容。`npm.cmd run test -- assistant.spec.ts` 首次应失败。
- [ ] **GREEN.** `EventSource` 同源 GET 与后台 `Last-Event-ID` 支持；类型化 decoder 把 `event.data` 作为 `unknown` 验证，拒绝错误类型、重复序号和与当前请求不符的事件；离开/退出显式关闭。安全渲染 Markdown，不用 `v-html` 直接插入模型/用户内容。`ChatStream` 显示 provider、运行和范围、`delta/action/result/error/done`、耗时与来源。管理审批面板列明具体动作和影响。`ResearchPanel` 展示要提交的代码、固定快照、只读数据范围和限额，按 C7 由明确的执行按钮提交，复用 SSE 展示实际状态及授权产物链接。`ResultCitation` 查询证据和报告，用 B5 核对的 result selection 更新 C3 store 后跳地图，不把模型文本当 URL。

```ts
export type ResultSelection = {
  type: 'selection'
  snapshot_id: number
  run_id: number
  region_code: string | null
  year: number | null
  metric: string
}

export function readSelection(value: unknown): ResultSelection | null {
  if (typeof value !== 'object' || value === null) return null
  const row = value as Record<string, unknown>
  if (row.type !== 'selection' || typeof row.snapshot_id !== 'number' || typeof row.run_id !== 'number'
      || !Number.isSafeInteger(row.snapshot_id) || !Number.isSafeInteger(row.run_id)
      || row.snapshot_id < 1 || row.run_id < 1 || typeof row.metric !== 'string' || !row.metric
      || !(row.region_code === null || (typeof row.region_code === 'string' && /^[0-9]{6}$/.test(row.region_code)))
      || !(row.year === null || (typeof row.year === 'number' && Number.isInteger(row.year)))) return null
  return { type: 'selection', snapshot_id: row.snapshot_id, run_id: row.run_id,
           region_code: row.region_code, year: row.year, metric: row.metric }
}
```

  `readSelection` 通过后还需查询 run_detail 校验 snapshot、metric、year 和通过查询取得的县是否属于运行，拒绝越界或失败的运行。工作台可导出会话和 audit，操作前明确选择 provider、展示送出范围；不默认启用外部调用或自定义运行器。错误与离线必须有实际原因与重试路径，不生成固定回答遮盖问题。
- [ ] **Verify.** 最终再 `python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn`；前端 `npm.cmd run generate:api && npm.cmd run type-check && npm.cmd run test && npm.cmd run build`。核对生成合同、五个业务路由与登录路由、原本地上传兼容、状态反馈与「问答→查来源→上墙→查看历史」。D1 接真实页和后端，只替换模型服务用于 CI。
