# 自动化验证报告

## 最新完成验证

- 开发分支：`feat/research-workbench-finish`
- 已验证提交：`301c2cdf427687211acbc6f3d42cd8036dd21783`
- GitHub Actions：Run ID `49081733730`，Django、frontend、browser 三个 Job 全部 success。
- 验证范围包含本轮新增的首页首次入库引导、数据中心深链接、CSV 模板生产静态下载/离线缓存、报告 URL 筛选状态、浅色离线地图主题和移动导航键盘跳转。

| 验证层 | 结果 | 说明 |
| --- | --- | --- |
| Django | 637 项通过，1 项平台跳过 | `check`、迁移检查、迁移、全量测试、严格 OpenAPI 校验通过 |
| 前端 | 17 个测试文件、69 项通过 | TypeScript 类型检查、生产构建、Vitest 全绿 |
| 浏览器研究与工作区 | 7 项通过 | 真实登录、合成资料入库、后台 Worker、分析/报告/AI 研究流程、六页布局、数据中心深链接和移动键盘导航 |
| 工作区视觉/可访问性 | 通过 | 1366×768、1024×768、390×844 三种视口；六页截图与 WCAG 2.1 AA axe 自动扫描 |
| 生产离线壳 | 2 项通过 | CSV 模板在生产壳可下载并缓存；退出后不恢复认证、私有原件或分析响应 |

浏览器 Job 已上传 `workspace-visual-and-axe-results` 制品（Artifact ID `16662483014`），包括工作区截图和 axe 结果。自动化扫描不等同于人工视觉验收或完整无障碍认证。合成数据仅用于验收，不是重庆或全国真实研究数据。

## 本轮新增功能验证

- 初始空快照在研究总览和数据中心均展示首次入库引导；入口可进入资料导入流程。
- 数据源目录列出用户指定的五个平台；明确它们只是检索入口，不表示系统已自动抓取或已获下载授权。
- 县级统计 CSV 空模板经过生产静态资源白名单、下载路由和离线缓存测试。
- 数据中心栏目/历史快照可通过 URL 深链接；报告筛选、页码和展开的运行可通过 URL 分享。
- 地图采用浅色离线制图底色；3D 拉伸表达指标，不冒充 DEM 地形。
- Docker 部署支持私有绑定地址、允许主机名和 CSRF 来源配置；尚未在真实服务器环境完成部署验证。

## 未由上述自动化测试证明的事项

- 当前账号/部署环境中是否已导入真实全国或重庆县级数据。
- 外部数据平台的登录授权、下载许可和具体数据集可用性；本轮没有声称已自动爬取/下载这些平台。
- 实际硬件 GPU 上的 Cesium WebGL 表现、真实 DEM 地形和在线底图。
- 真实 Ollama 模型推理质量、真实云端模型供应商配置。
- OS 级隔离代码执行器（当前没有启用）。
- 公网 HTTPS、反向代理、安全加固、灾备和多人并发性能。
- 真实数据上的研究结论与统计显著性。

## 复现

仓库根目录运行：

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn

cd frontend
npm ci
npm run type-check
npm run build
npm run test
npm run test:e2e
```

浏览器验收由 `frontend/e2e/run.mjs` 创建独立临时数据库、资料目录和测试账号；不要将测试夹具当作真实资料写入正式库。
