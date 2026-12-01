# 一次性交付、实证对照与操作手册 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用真实浏览器、服务与 worker 证明从登录到增量导入、科研计算、AI 上墙、导出及历史复算的完整流程；交付可部署与可恢复的版本和实验证据。

**Architecture:** 端到端测试使用隔离 SQLite 和私有文件目录，数据由可手算的合成夹具生成；只在 CI 替换模型 provider，不替换消费层、SSE、版本、分析或归档。部署公开物只含应用壳、本地地图运行资源和静态文件，不含资料。

**Tech Stack:** Django TestCase / Vitest / Playwright Chromium / Vite PWA / SQLite / Docker（部署可选，隔离执行单独验收）。

---

[总计划](2026-07-16-county-land-system-completion.md) · [A1–A8](2026-07-16-county-land-system-completion-01-library.md) · [B1–B5](2026-07-16-county-land-system-completion-02-analysis.md) · [C1–C8](2026-07-16-county-land-system-completion-03-ui-agent.md)

### D1：真实前后端端到端测试和可手算夹具

**Files:** 新建 `apps/library/management/commands/write_acceptance_fixtures.py`、`apps/library/tests/fixtures.py`、`config/settings_e2e.py`、`frontend/playwright.config.ts`、`frontend/e2e/run.mjs`、`frontend/e2e/library-to-report.spec.ts`、`frontend/e2e/fixtures.ts`；修改 `frontend/package.json`、`frontend/package-lock.json`。合成数据的实际目录是每次测试临时目录，不修改开发库或用户上传，也不读取历史重庆资料。

- [ ] **RED：走一条真正的启用链。** 安装 Playwright（若用户执行环境允许拉 Chromium，`npm.cmd install -D --save-exact @playwright/test && npm.cmd exec playwright install chromium`），先写会话校验和主流程；`npm.cmd run test:e2e` 在没有实际服务编排时应失败，先看清错误而不是忽略或只依赖前端 mock。浏览器用可访问名称定位按钮与状态，API assertions 使用同源已认证 context；机器设置与业务响应分开排错。

```ts
import { test, expect } from '@playwright/test'
import { credentials } from './fixtures'

test('直接访问资料页面需要真实的 Django 会话', async ({ page, request }) => {
  const before = await request.get('/api/v1/library/current')
  expect(before.status()).toBe(401)
  await page.goto('/data')
  await expect(page).toHaveURL(/\/login(?:\?|$)/)
  await page.getByLabel('用户名').fill(credentials.username)
  await page.getByLabel('密码').fill(credentials.password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/data$/)
  await expect(page.getByRole('heading', { name: '数据接入中心' })).toBeVisible()
  const current = await page.request.get('/api/v1/library/current')
  expect(current.status()).toBe(200)
  expect(await current.json()).toMatchObject({ snapshot_id: expect.any(Number), revision: expect.any(Number) })
})
```

- [ ] **GREEN：固定夹具、进程和断言。** `write_acceptance_fixtures --output <isolated-dir>` 生成标注「合成」的三个同面积县几何、2015/2020/2022 分类 TIFF（等积 30m）、基准两期面板/附注、整套追加期、等值、不等值和同名异内容文件。县 A 2015→2020 用下例；县 B 在 3×3 内由 1 个目标像元纯增至 4 个，县 C 同尺寸保持 3 个，B/C 的非目标区含合法 0。主三县保持足额覆盖，县外写 nodata；另单独制造县内缺测的用例验证阈值，不能把它用在默认全覆盖的主场景。

  为两期均提供非缺失、同口径的数据；2020 年按 A/B/C 分别取常住人口 1200/1600/600 人、GDP 120000/160000/60000 万元、二产 60000/80000/30000 万元，故三项单位面积指标都为 B>A>C，TOPSIS 2020 年排名亦为 B、A、C；同年期末分与先前扩张强度的秩相同，三县 Spearman 为 +1。2015 年取 A/B/C 人口 900/380/500 人，GDP 的原始万元值为各县人口×100，二产为其一半。`apps/library/tests/fixtures.py` 保存构造函数与独立手算真值；后台及浏览器均比对这些预期，不从被测公式倒写真值。测试以正常应用导入，不注入真实目录、也不引用旧重庆资料。

```python
# apps/library/tests/fixtures.py: one paired 3×3 county for expected values
from dataclasses import dataclass

EARLY = ((8, 1, 1), (8, 1, 1), (1, 1, 8))
LATE = ((8, 8, 1), (1, 1, 8), (1, 1, 8))


@dataclass(frozen=True)
class ExpectedExpansion:
    common_pixels: int = 9
    initial_built: int = 3
    final_built: int = 4
    gains: int = 2
    losses: int = 1
    net_km2: float = 0.0009


EXPECTED = ExpectedExpansion()
```

  `frontend/e2e/run.mjs` 以 `mkdtemp` 建私有目录，设置独立 `LAND_DB_PATH`、`LAND_LIBRARY_ROOT`、`DJANGO_SETTINGS_MODULE=config.settings_e2e` 和仅供测试的假模型，生成每次独立的本地测试账号。启动顺序：迁移 → 建测试账号和夹具 → Django `127.0.0.1:8800 --noreload` → `run_job_worker` → Vite `127.0.0.1:5273 --strictPort`（`LAND_DEV_API_TARGET` 指向测试后端）→ 等待本次浏览器基址的 `/api/v1/auth/session` 就绪 → `playwright test`。端口被占或隔离变量缺失直接失败，不复用开发服务或真实凭据；只收回本脚本启动的进程和临时资源。runner 消费 `--production` 时用 D2 的已构建资产、仅启动 Django 端口 8800 和 worker，设 `LAND_E2E_PRODUCTION=1`；其余筛选参数传 Playwright。`frontend/playwright.config.ts` 用 `LAND_E2E_BASE_URL`，且 `LAND_E2E_PRODUCTION` 不为 `1` 时 `testIgnore: ['**/offline.spec.ts']`，防止普通开发套件运行生产离线用例。保存失败 traces，只等真实业务状态，不睡固定时长。`package.json` 的 `test:e2e` 为 `node e2e/run.mjs`。

  主场景登录并上传各类原件，确认 2015/2020 入库，将 2022 和真正冲突的条目一同提交，断言安全条目发布、冲突不改已有值；重复提交/分片重试不双计。运行 2015→2020 扩张（县 A 2 增、1 减、0.0009 km² 净增）、集约（2020 排名 B、A、C）、关联（三县 Spearman +1）；点击图表/地图切至同一区县，切换 2D/3D，按版本查证据。工作台用 T1 查同一运行，只替换模型响应，后台实际跑工具并持久化 SSE、审计；核对引文、联动地图和导出。解析导出对照真值、单位和来源；重开历史运行、回滚资料、重新登录后固定原输入重跑，对照同一县的计数/得分不变。另测坏文件、失联模型、CSRF、旧 revision、空数据、后台失败重试；匿名 GET、下载和 SSE 均不可读，测试只用合成数据。
- [ ] **Verify.** `npm.cmd run test:e2e` 在隔离环境通过。若浏览器、模型替身或软件 WebGL 不具备分别说明；至少在真实支持 WebGL 的本地环境验证 C3 的 3D 视觉和交互，不能以模拟或空画布算通过。记录 SQLite 路径隔离及实际运行/断言数量。

### D2：生产应用壳、离线保护、部署和运行器实测

**Files:** 新建 `config/web.py`、`apps/api/tests/test_production_shell.py`、`frontend/e2e/offline.spec.ts`、`Dockerfile`、`compose.yaml`、`docs/deployment-and-recovery.md`；修改 `config/settings.py`、`config/urls.py`、`requirements.txt`、`frontend/vite.config.ts`、`frontend/package.json`、`frontend/package-lock.json`。容器部署和代码运行器是两件事，前者不获得 T2 权限。

- [ ] **RED.** 跑生产构建在 `/`,`/map`,`/analysis`,`/assistant`,`/data`,`/login` 的直接导航；未认证的 API、原件、任意本机路径不能被 SPA fallback 变成 200。离线能打开应用壳，但退出后不能从缓存查前一会话的结果/报告或恢复权限。`python manage.py test apps.api.tests.test_production_shell`；前端先 `npm.cmd run build`，再 `npm.cmd run test:e2e -- --production offline.spec.ts`。预期先因缺生产路由或离线保护失败。
- [ ] **GREEN.** 只在构建产物存在时由 Django/WhiteNoise 同源托管前端公开资源；SPA fallback 只列确切六条路由，不拦截 API、管理入口和文件。如果无 build 显示缺构建说明。Vite 用 `vite-plugin-pwa`（执行时锁 npm 依赖）缓存壳和带 hash 的本地公开资源，不缓存任何 API、下载或服务响应；前端离线会话不复用已退出用户的数据，恢复联网由 A1 的 session 重新验证。路由回退正则与构建 base 对齐；不拦截开发 HMR。

```ts
import { VitePWA } from 'vite-plugin-pwa'

export const publicShellCache = VitePWA({
  registerType: 'autoUpdate',
  workbox: {
    globPatterns: ['index.html', 'assets/**/*.{js,css,svg,woff2}'],
    navigateFallback: '/index.html',
    navigateFallbackAllowlist: [/^\/(?:map|analysis|assistant|data|login)?\/?$/],
    runtimeCaching: [],
  },
})
```

  部署指引提供 Windows 本地 Python/Vue 两进程加 worker，以及生产打包单端口的实测命令。Docker 镜像多阶段由 Node 22.12+ 构建并用 Python 3.12 运行，固定依赖、非 root 常规 Web 进程、SQLite/私有资料共享持久目录；Compose Web 绑定回环、worker 单实例，不挂 Docker socket，不把凭据打进镜像。初始管理员、`SECRET_KEY` 和 HTTPS/安全 cookie 必须显式配置，默认使用本地数据；备份先让队列到安全点，记录 SQLite 备份点和对应私有目录的清单，恢复到**另一个测试目录**再核对哈希、版本、旧报告和登录可用。默认不覆盖原目录。
- [ ] **Verify.** 前端运行 `npm.cmd run build && npm.cmd run test:e2e -- --production offline.spec.ts`，检查本地生产模式六条路由、静态 Cesium Worker、禁外网首屏/API、离线壳和私有缓存；生产 runner 使用临时 `STATIC_ROOT`，如果以 WhiteNoise 发布，则先在该隔离环境运行 `python manage.py collectstatic --noinput`。构建或启动 Compose 需用户允许运行相应服务，不具备则明列。C7 的 rootless 运行器与 Web 部署分开：按 C7 记录专用账号、镜像、socket 资格与真实合成测试，检查无网络/宿主数据访问、资源限制和失败清理；客户端如实展示是否可用。不因 Docker 或 Ollama CLI 在 PATH 就声称运行环境已验证。

### D3：AI 增量融合实验与性能测量

**Files:** 新建 `apps/library/management/commands/benchmark_library.py`、`apps/library/tests/test_benchmark.py`、`docs/experiments/library-protocol.md`；复用 D1 的夹具和 A5 的 `LAND_AI_MAPPING`。实验输出到忽略的 `outputs/library-benchmark/`，不把实际资料/原始上传交给第三方。

- [ ] **RED.** 用固定真值输入构造 `20` 个可核验字段（含 1 个标准化错误、1 个漏报冲突），核对计数、空分母 null、开关 A/B 输入相同，以及以旧报告输出 hash/结构数值判断是否真正重现。`python manage.py test apps.library.tests.test_benchmark` 先因没有命令/指标函数失败。
- [ ] **GREEN.** `benchmark_library --fixtures <synthetic-dir> --output outputs/library-benchmark` 对两个新隔离库分别运行规则与规则+AI 识别；不修改当前可用库。夹具覆盖非标准表头/可定位附注、两父级的同名县、缺字段、跨单位等值、重复上传、竞争值、边界版变化和缺测栅格；为预期入库或待核对项事先登记真值。每个模式运行基准、追加批次，记录字段/单位/区划正确率、无需人工比例、冲突漏报、错误合并、可定位的来源比例和手工时间；同时记录不含密钥的模型/方法标签、输出一致性、窗口尺寸、峰值 RSS、耗时与磁盘占用。mock 运行标记 `mock_provider`，不当作真实模型结果。

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Score:
    hits: int
    eligible: int

    @property
    def rate(self) -> float | None:
        if self.eligible < 0 or not 0 <= self.hits <= self.eligible:
            raise ValueError("inconsistent benchmark counts")
        return self.hits / self.eligible if self.eligible else None
```

  对照协议允许通用模型复用项目文件/脚本和 GIS 保存模型，使用相同合成或已获授权的公开数据、相同真值、可审计的重复导入批次，分别报告首轮配置与后续人工时间。记录服务、版本、方法、次数和覆盖；定量比较不使用实际用户文件。云/商用工具不可用或未获测试许可时只写文档能力对照和未实测项，不捏造领先或删掉对照。性能用可复现的窗口大小与资源约束输入，在报告中区分小样本和全国实证；不要把示例图当作全国结论。上述进度和指标文件应由运行自动写记录，不预填看似实测数值。
- [ ] **Verify.** `python manage.py test apps.library.tests.test_benchmark`，执行合成基准的本地 CLI，核对真值统计、数据和报告可复现。模型未可用时跑规则和注入路径测试，再将真实模型差异列为未实测；报告故意引入的冲突是否正确进入核对。

### D4：发布检查、操作手册和 CI

**Files:** 新建 `docs/operation-manual.md`、`docs/data-dictionary.md`、`docs/validation-report.md`；完善 `docs/deployment-and-recovery.md`、`README.md`、`CLAUDE.md`、`.github/workflows/tests.yml`；为 C1 生成物开类型漂移检查。不得把运行时库、文件、凭据或 `outputs/` 纳入 Git。

- [ ] **Check 1：在干净的、非生产的测试环境复现。** 执行下列命令。先设置 `LAND_DB_PATH` 与 `LAND_LIBRARY_ROOT` 为新建临时目录，只在安装/迁移测试库后运行。D1 端到端独立建库；用于 audit 的库另外按正常接入流程激活合成面板。若未激活期望 audit 拒绝，不能以空输出算通过。实际业务数据迁移另遵循 A8 和备份。

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python manage.py test
python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn
python manage.py audit --output outputs/data-audit
```

```bash
# From frontend/ on Windows Git Bash; CI Linux substitutes npm for npm.cmd.
npm.cmd ci
npm.cmd run generate:api
npm.cmd run type-check
npm.cmd run build
npm.cmd run test
npm.cmd run test:e2e
npm.cmd run test:e2e -- --production offline.spec.ts
```

  另在具备 WebGL 的机器验证真实渲染；按 C7 运行隔离集成（达到条件才开启）、按 C5 做真实本机 Ollama smoke（已配置才开启），真实云调用需要另有授权。CI 分 Python/前端/浏览器闸门并生成用例结果，禁真实云。对跟踪的 schema/TS 文件，在同版本生成器重新生成后用 `git diff --exit-code -- frontend/openapi.json frontend/src/api/schema.d.ts` 验证无漂移；首份尚未跟踪时与运行前保留的内容或校验摘要比对。使用 actionlint 检查 CI；本地通过不能当远程 CI 成功。
- [ ] **Check 2：交付能按文档走通的实际操作。** 操作手册先写目的、数据准备、已支持格式/口径和登录。五条路径分别给出入口、输入、预期输出、异常与恢复：①导入→自动融合→冲突只核对→版本比对/回滚；②地图选年/指标→点县→查看证据/2D；③预设分析→任务节点→边界及样本口径→导出与历史重跑；④模型选择→授权范围→问答/过程→合规审批/上墙；⑤成果及会话导出→引用/复算。术语和示例引用 D1 执行后的合成结果并显式标注。字典写字段、单位、定义、价格/人口口径、边界坐标、产品级类别和指标来源链；部署文档写初始化、进程、权限、定期备份/恢复及运行器禁用条件。
- [ ] **Check 3：验收记录与示范地址。** 将命令、环境、通过/失败/跳过、适用范围和重测步骤写入 `docs/validation-report.md`；有条件则给运行中前端的本机地址、数据入口和正常样例，保留 1366×768/1920×1080 截图用于说明真实操作。无资料时展示缺件而非全国 KPI；真实全国覆盖/实证和外部模型/容器分别标头，不能用 fixture 掩盖。工作目录预览须经实际 HTTP 和浏览器查看后方可声称已启动；不自动处理分支或发布。用户明确授权后才提交或合并。
