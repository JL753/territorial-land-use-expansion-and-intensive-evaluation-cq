# 自动化验证报告

## 最新已完成的基线

- 基线分支：`main`
- 基线提交：`a32b5b102904dbec41ee4a552a9324de0ffc2ace`
- GitHub Actions：Run ID `49008635300`，三条 Job 均为 success。
- 本报告记录 PR #8 合并后的已验证基线；后续工作分支新增的首次入库引导、数据源目录、CSV 静态下载与路由持久化，需要以该分支最新 CI 结果为准，不沿用本报告的通过结论。

## 基线结果

| 验证层 | 结果 | 说明 |
| --- | --- | --- |
| Django | 637 项通过，1 项平台跳过 | `check`、迁移检查、迁移、全量测试、严格 OpenAPI 校验通过 |
| 前端 | 16 个测试文件、66 项通过 | TypeScript 类型检查、生产构建、Vitest 全绿 |
| 浏览器研究流程 | 2 项通过 | 真实登录/会话、合成原件导入、Worker、扩张/集约/关联分析、证据、AI 工具角色、回滚复算与报告 |
| 工作区视觉/可访问性 | 6 项通过 | 1366×768、1024×768、390×844 六页截图与 WCAG 2.1 AA axe 自动扫描；移动导航键盘与主题恢复 |
| 生产离线壳 | 2 项通过 | 精确壳路由、本地资源、退出后离线壳不恢复认证和私有响应 |

CI 浏览器 Job 上传了 `workspace-visual-and-axe-results` 截图与 axe 结果制品。合成数据仅用于验收，不是重庆或全国真实研究数据。

## 未由上述自动化测试证明的事项

- 当前账号/部署环境中是否已导入真实全国或重庆县级数据。
- 外部数据平台的登录授权、下载许可和具体数据集可用性。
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
