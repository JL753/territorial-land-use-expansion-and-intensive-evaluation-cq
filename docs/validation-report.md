# 验收报告

本报告只记录**实际执行**的命令与结果，区分「已验证」「未运行」「外部条件不满足」。测试使用临时 SQLite 与临时资料目录（`LAND_DB_PATH`、`LAND_LIBRARY_ROOT` 指向新建临时目录，`LAND_AI_MAPPING=0`），不接触开发库、用户上传或旧重庆资料。不同时间点的测试数量不可相加。

环境：Windows 11、Python 3.12（项目 `.venv`）、Node 22、Git Bash。

## 1. 后端

| 命令 | 范围 | 结果 |
|---|---|---|
| `python manage.py check` | 全部 app | 通过：`System check identified no issues` |
| `python manage.py test apps.api.tests.test_openapi apps.library.tests.test_catalog_api` | OpenAPI 契约 + 目录/核对/版本接口 | 通过：16 项（2026-12-02） |
| `python manage.py test apps.agent.tests.test_events` | 持久 SSE：浏览器 `Accept: text/event-stream`、续读、404/401/409 | 通过：7 项 |
| `python manage.py test apps.agent apps.library.tests.test_import_workflow apps.library.tests.test_import_fences` | 助手 + 导入工作流；含审批发布护栏 | 通过：41 项（含审批过期/目录变化/退出后拒绝发布、有效审批只发布一次） |
| `python manage.py makemigrations agent --name import_approval_binding` + 临时库 `migrate` | 迁移生成与应用 | 通过：`0002_import_approval_binding` 在全新临时库应用 |
| 全量 `python manage.py test` | 全部 app | **通过：623 项，OK（跳过 2），198.9s，退出码 0**（临时 SQLite 与资料目录；跳过为 Windows 文件符号链接权限与解释器不支持 ZIP Zstandard，均为平台能力，不是业务断言跳过） |
| `python manage.py makemigrations --check --dry-run` | 模型与迁移漂移 | 通过：`No changes detected` |
| `python manage.py test apps.api.tests.test_production_shell apps.analysis.tests` | 生产壳 + 分析结果契约（含匿名导出错误包络） | 通过：96 项（1 项跳过） |
| `python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn` | 严格 schema（全部路由） | **通过**：无错误、无警告；生成 184 KB 合同 |
| `npm run generate:api` | 前端类型合同 | 通过：`openapi-typescript 7.13.0` 生成 `src/api/schema.d.ts` |

历史节点（不作为本次结论）：更早一轮资料库/任务/会话/旧接入回归曾 462 项通过（其中 1 项因解释器不支持 ZIP Zstandard 跳过）；该结果早于目录、网关与审批护栏的新增修改。

**偶发失败根因（已修复）**：`test_import_workflow` 的 `panel_xlsx_bytes` 每次保存都把当前时间写入 xlsx 的 ZIP 条目与 `docProps/core.xml`，跨秒生成“相同字节”实际不同，导致“同字节新上传复用批次”和“回滚后需重新采用”两用例偶发失败。夹具现以固定时间戳重建 ZIP 并归一化 core 时间；连续 6 轮全类通过，生产代码未因此改动。

## 2. 前端

| 命令 | 结果 |
|---|---|
| `npm.cmd run test -- data-center.spec.ts upload-panel.spec.ts library.spec.ts session.spec.ts` | 通过：8 项（资料页批次恢复与固定快照、混合上传、分片续传、会话守卫） |
| `npm.cmd run test`（全量 Vitest） | **通过：10 个文件、37 项**（含地图/图表/选择联动；地图用例的渲染器 mock 曾因相对路径未命中动态 import，改用 `@` 别名后红转绿） |
| `npm.cmd run test -- assistant.spec.ts assistant-streams.spec.ts` | 通过：14 项（助手工作台、持久事件回放；代理报告并在全量轮次中确认 2 个文件通过） |
| `npm.cmd run type-check` | 通过（全量，含生成的 `schema.d.ts`） |
| `npm.cmd run build` | 通过（Vite 生产构建；仅有 chunk >500 kB 的体积提示） |

## 3. 数据库与迁移

- 所有迁移在全新临时库按序应用成功（`contenttypes` → … → `library.0006` → `agent.0002` → `analysis.0001`）。
- `makemigrations --check --dry-run` **待最终重跑**（分析/地图代理落盘后）。
- 真实开发库/用户资料目录未被迁移或修改。

## 4. 浏览器与部署（Playwright）

| 项目 | 状态 |
|---|---|
| D1 合成夹具与隔离校验 | 通过：`manage.py test apps.library.tests.test_acceptance_fixtures` 7 项（合成 A/B/C 县、手算真值、隔离设置、混合批次、三项分析、缺测阈值） |
| D1 全流程浏览器用例（登录→上传→合并→冲突→分析→导出→重开） | **通过（主会话独立复跑）**：开发模式 `LAND_E2E_BROWSER_CHANNEL=chrome npm.cmd run test:e2e` → 2 项（58.8s，含 15 步单旅程）；生产模式 `--production` → 4 项（43.9s，含离线用例）。真实 Chrome、隔离 SQLite/资料目录、真实 worker；覆盖分片续传、同名冲突、幂等/过期重放、三项分析真值、CSV/报告、ECharts、地图模式、助手工具链与持久 SSE、匿名 401、回滚→409→显式重采用、退出/登录与固定快照复算 |
| D2 生产壳 Django 断言 | 通过：13 项（六路由、API 不被 SPA 捕获、无构建 503 等；含本次修复的匿名导出 JSON 错误包络） |
| D2 真实 Chrome 离线/生产用例 | **通过：2/2（主会话独立复跑）**，`LAND_E2E_BROWSER_CHANNEL=chrome LAND_E2E_BACKEND_PORT=8801 LAND_E2E_MODEL_PORT=11572 node e2e/run.mjs --production offline.spec.ts`，隔离端口与临时库；验证首屏本地资源、六路由、退出后离线壳不恢复认证或私有响应 |
| Docker 镜像与 Compose 启动 | **未运行**：需要本机容器服务与另行许可，文档不声称已验证 |
| 真实 WebGL 3D 与真实本机 Ollama | **未验证**：分别需要支持 WebGL 的显示环境与已配置的本地模型 |

## 5. 数据审计与科研计算

- **数据审计：通过（2026-12-02，隔离库）。** 用 `write_acceptance_fixtures` 生成合成原件，再经正常 API 上传/导入流程发布边界、2015/2020 面板与栅格（18 条已核验事实），随后运行 `python manage.py audit --output <temp>`：产出 `data-audit.json` 与 `data-audit.md`，覆盖年份 2015/2020、3 个县级区划、18 条选值；缺测 6 条为夹具中未提供的指标，不是零值。
- **分析内核：通过（代理实测）。** `apps.analysis apps.jobs` 108 项、`apps.library` 341 项（跳过 1）通过；`makemigrations analysis --check --dry-run` 无漂移。含等积网格、窗口续跑、转移守恒、TOPSIS、敏感性、同快照复算 bit-identical（1e-12）、固定运行证据谱系与 map 结果。
- **D3 增量融合基准：命令已实测（合成夹具，非实证优势）。** 独立执行 `python manage.py benchmark_library --fixtures <空临时目录> --output <临时目录> --run-id verify`，两个臂使用同一输入摘要（`same_inputs: true`），生成 `report.json` 与各臂 `benchmark.json`。本次运行：规则臂字段/单位/区划 25/29（86.2%）、自动处理 25/29；规则+mock provider 臂 28/29（96.6%）、自动处理 29/29，报告明确标注 `mock_provider`、1 次调用、未调用真实模型。两臂真冲突组 1、漏报 0、误报 0；错误覆盖/合并/重复/无依据/静默选值均为 0；历史复算两项为 true。证据可定位率与资源计时在该夹具/平台为 `null`（显式未采集），不能当作真实模型或人工时间结论。真实本地模型、通用大模型与专业 GIS 对照组未实测，见规程第 2、5 节。

## 6. 已知边界

- 全国县级是支持范围；尚无经核验的全国数据。合成夹具的手算真值只用于验收，不是实证结论。
- T2（自定义代码）固定 503：没有通过实测的 OS 级隔离运行器，不在宿主执行。
- 云端模型默认关闭；本报告未执行任何真实云调用。
- 不同轮次的测试数量来自不同代码时点，不能相加作为「全项目测试总数」。

## 7. 重测步骤

```bash
# 后端（隔离库与目录）
export LAND_DB_PATH="$(mktemp -d)/db.sqlite3"
export LAND_LIBRARY_ROOT="$(mktemp -d)"
export LAND_AI_MAPPING=0
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python manage.py test
python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn

# 前端（frontend/，Git Bash 用 npm.cmd）
npm.cmd ci
npm.cmd run generate:api
npm.cmd run type-check
npm.cmd run build
npm.cmd run test

# 浏览器验收（隔离端口与临时库由 runner 创建）
npm.cmd run test:e2e
npm.cmd run test:e2e -- --production offline.spec.ts
```

重测后把实际输出（通过/失败/跳过、用例数、时间）更新到上表；未执行的项保持「未运行」。
