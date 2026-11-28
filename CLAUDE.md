# 全国县级建设用地扩张与集约利用评价系统

## 项目结构

- Django 后端：config/（设置）、apps/api（DRF 路由）、apps/ingest（数据接入）、apps/analysis（计算分析，Plan 2，尚未创建）、apps/agent（AI 调度，Plan 3，尚未创建）
- 前端：frontend/（Vue 3 + TypeScript + Vite + Pinia + Element Plus，Task 11 创建，尚未创建）
- 旧重庆系统归档于 legacy/，只读参考，不要修改或依赖
- docs/ 下旧重庆系统文档与论文仅供参考，不代表当前系统
- 设计文档：docs/superpowers/specs/2026-11-28-national-county-land-system-design.md
- 实施计划：docs/superpowers/plans/2026-11-28-national-county-system-plan-1-foundation-ingest.md

## AI 改码规则（必读）

1. 先读设计文档与对应测试，再动手；组件与函数保持 ≤200 行、单职责
2. 后端测试用 Django 测试框架（`python manage.py test apps.<app>`），测试文件放各 app 的 tests/ 目录
3. 前端全部类型化，禁止 `any`；组件放 components/ 按功能分组
4. 数据模型变更必须生成迁移并跑迁移
5. 每次改码后运行下方验证命令，全部通过才能提交
6. 提交信息用 Conventional Commits（feat/fix/refactor/test/docs），末尾附 Co-Authored-By: Claude Code <noreply@anthropic.com>

## 验证命令清单

```bash
# 后端
python manage.py check
python manage.py test

# 前端（frontend/ 目录内，Task 11 之后）
npm run type-check
npm run build
npm run test

# 数据审计
python manage.py audit --output outputs/data-audit  # 需先导入并激活面板版本
```

## 关键约定

- 存储：SQLite（当前唯一后端）；几何存 GeoJSON 文本（Region.geom），不依赖 PostGIS
- 单位：人口=人，经济指标=万元，人均=元，面积=km²（面板值由 convert_cell 归一）
- 行政区代码 6 位字符串；level: province/city/county
- 数据版本：DataVersion.status 同一 kind 只有一个 active；导入成功才创建/取代版本
- API 前缀 /api/v1/，OpenAPI schema 在 /api/v1/schema/
- 沙箱与 AI 调度层在 Plan 3（apps/agent），数据接入层不含大模型
