# 基于国土空间大数据的建设用地扩张时空格局与集约利用评价系统

全国县级尺度建设用地扩张测算与集约利用评价系统。支持统计面板、行政边界、分类栅格三类数据上传自动识别，提供扩张指标计算、熵权 TOPSIS 评价与 AI 大模型调度（后续计划实现）。

## 运行

需 Python 3.12+（CI 使用 3.12）。建议使用虚拟环境：

```bash
python -m venv .venv
source .venv/bin/activate  # Windows Git Bash: source .venv/Scripts/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_indicators
python manage.py runserver
```

启动后访问 `http://127.0.0.1:8000/api/v1/schema/swagger/`（API 文档）。

## 数据接入

- 上传统计面板（xlsx/csv）→ 字段映射预览 → 确认入库
- 上传边界（geojson，支持 GCJ-02 反解）→ 层级自动探测
- 上传分类栅格（tif）→ 逐县 zonal stats（需先导入边界）

## 文档

- 设计文档: docs/superpowers/specs/2026-11-28-national-county-land-system-design.md
- 实施计划: docs/superpowers/plans/2026-11-28-national-county-system-plan-1-foundation-ingest.md
- 数据审计: python manage.py audit --output outputs/data-audit（需先导入并激活面板版本）
