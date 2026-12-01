# 全国县级建设用地扩张与集约利用评价系统

## 项目结构

- Django 后端：config/（设置）、apps/api（DRF 会话与路由）、apps/ingest（旧重庆只读接入与本机任务兼容）、apps/library（资料库：归档、导入、目录、快照）、apps/jobs（任务队列与 worker）、apps/analysis（扩张/集约/关联计算与结果）、apps/agent（AI 调度：网关、会话、SSE、审批、工具）
- 前端：frontend/（Vue 3 + TS + Vite + Pinia + Element Plus + Cesium + MapLibre + ECharts；页面 `/`、`/map`、`/analysis`、`/assistant`、`/data`，登录 `/login`）
- 旧重庆系统归档于 legacy/，只读参考，不要修改或依赖
- docs/ 下旧重庆系统文档与论文仅供参考，不代表当前系统；现行设计见 docs/superpowers/specs/2026-07-16-county-land-library-and-completion-design.md，计划见 docs/superpowers/plans/2026-07-16-county-land-system-completion*.md
- 操作手册 docs/operation-manual.md、数据字典 docs/data-dictionary.md、部署/备份 docs/deployment-and-recovery.md、验收报告 docs/validation-report.md

## AI 改码规则（必读）

1. 先读设计文档与对应测试，再动手；组件与函数保持 ≤200 行、单职责
2. 后端测试用 Django 测试框架（`python manage.py test apps.<app>`），测试文件放各 app 的 tests/ 目录
3. 前端全部类型化，禁止 `any`；组件放 components/ 按功能分组
4. 数据模型变更必须生成迁移并跑迁移
5. 每次改码后运行下方验证命令，全部通过才能提交
6. 提交信息用 Conventional Commits（feat/fix/refactor/test/docs），末尾附 Co-Authored-By: Claude Code <noreply@anthropic.com>
7. 测试必须用临时 `LAND_DB_PATH` / `LAND_LIBRARY_ROOT`；不迁移、不覆盖开发库和用户资料；不提交原件、数据库、密钥或 outputs/
8. 全国县级是支持范围，不是已有全国数据；合成夹具真值不得写成实证结论；不得伪造演示数据、全国 KPI 或真实模型/沙箱结果

## 验证命令清单

```bash
# 后端（隔离库与资料目录）
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python manage.py test
python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn

# 前端（frontend/ 目录内；本机 Git Bash 请用 npm.cmd）
npm run generate:api
npm run type-check
npm run build
npm run test
npm run test:e2e            # 需安装 Playwright 浏览器；隔离端口与临时库由 runner 创建
npm run test:e2e -- --production offline.spec.ts

# 数据审计（需先在隔离库按正常流程导入并激活面板）
python manage.py audit --output outputs/data-audit
```

## 关键约定

- 存储：SQLite（当前唯一后端）；几何存 GeoJSON 文本（EPSG:4326），不依赖 PostGIS；分析统一 EPSG:6933、30 m 等积网格（单像元 0.0009 km²）
- 单位：人口=人，经济指标=万元，人均=元，面积=km²；空值不是零；不同价格口径/人口定义/统计范围是不同事实
- 行政区代码 6 位字符串；level: province/city/county；县级候选须在所选区划版确认
- 原件按 SHA-256 寻址，文件名只作元数据；同口径同值只补来源；竞争值进入核对，旧选值不变
- 快照不可变；`CatalogHead.revision` 单调递增；切换/回滚只移指针，不改历史原件、结果与证据
- 任务在数据库排队，租约认领；检查点按窗口幂等；失租 worker 不得发布
- AI：本地优先，云端默认关闭；T2 无合格隔离运行器时固定 503；T3 一次一批准，后台发布前复核审批有效期、目录修订、输入摘要与登录会话
- API 前缀 /api/v1/，错误包络 `{code,message,fields}`；OpenAPI schema 在 /api/v1/schema/；前端类型由 openapi-typescript 生成
- 默认只监听回环；公开部署需另行验收 HTTPS、代理与安全配置
