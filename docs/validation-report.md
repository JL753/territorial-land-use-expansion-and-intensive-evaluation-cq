# 自动化验证报告

## 最新完成验证

- 分支：`feat/workbench-last-mile`
- 已验证提交：`9f7ea74120ad2df42d91250bef428a6f2dcb7bed`
- GitHub Actions：Run ID `49082841695`，Django、frontend、browser 三个 Job 全部 success。
- 验证包含首页空快照首次入库引导、归档状态 pending 判定、移动导航显式路由跳转、数据中心深链接、数据源检索、CSV 模板生产下载/离线缓存、报告 URL 筛选状态和浅色离线地图。

| 验证层 | 结果 | 说明 |
| --- | --- | --- |
| Django | 637 项通过，1 项平台跳过 | `check`、迁移检查、迁移、全量测试、严格 OpenAPI 校验通过 |
| 前端 | 19 个测试文件、72 项通过 | TypeScript 类型检查、生产构建、Vitest 全绿 |
| 浏览器研究与工作区 | 7 项通过 | 真实登录、合成资料入库、后台 Worker、分析/报告/AI 研究流程、六页布局、数据中心深链接、移动键盘导航 |
| 工作区视觉/可访问性 | 通过 | 1366×768、1024×768、390×844 三种视口；六页截图与 WCAG 2.1 AA axe 自动扫描 |
| 生产离线壳 | 2 项通过 | CSV 模板在生产壳可下载并缓存；退出后不恢复认证、私有原件或分析响应 |

浏览器 Job 上传了 `workspace-visual-and-axe-results` 制品（Artifact ID `16662729468`），包括工作区截图和 axe 结果。自动化扫描不等同于人工视觉验收或完整无障碍认证。合成数据仅用于验收，不是重庆或全国真实研究数据。

## 尚未由自动化验证证明

- 当前账号/部署环境中是否已导入真实全国或重庆县级数据。
- 外部数据平台的登录授权、下载许可和具体数据集可用性；本轮没有声称已自动爬取/下载这些平台。
- 实际硬件 GPU 上的 Cesium WebGL 表现、真实 DEM 地形和在线底图。
- 真实 Ollama 模型推理质量、真实云端模型供应商配置。
- OS 级隔离代码执行器（当前没有启用）。
- 公网 HTTPS、反向代理、安全加固、灾备和多人并发性能。
- 真实数据上的研究结论与统计显著性。

## 复现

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
