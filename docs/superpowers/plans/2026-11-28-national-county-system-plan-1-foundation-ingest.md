# 全国县级建设用地系统 Plan 1：工程骨架 + 数据接入层

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在仓库内建立全国县级系统的新 Django 工程骨架与数据接入层（上传→探测→映射→入库→审计），旧重庆系统归档至 legacy/。

**Architecture:** Django（config/ 设置 + apps/api、apps/ingest 两个应用）+ SQLite（几何存 GeoJSON 文本，不依赖 PostGIS）+ 后台栅格任务。上传三类型（面板/边界/栅格）统一走 探测→预览→确认 流程，事务入库并生成数据版本与审计报告。前端以 Vite+Vue3+TS 脚手架起步，本计划只做深空主题壳与上传向导最小页。

**Tech Stack:** Django 5.2、DRF、drf-spectacular、openpyxl、pandas、rasterio、shapely、Python 3.14、Node 24、Vite 6 + Vue 3 + TypeScript + Pinia + vue-router + Element Plus

**Spec:** docs/superpowers/specs/2026-11-28-national-county-land-system-design.md（§4 目录结构、§7 数据接入层、§10.1 设计 tokens、§11 数据模型、§12 API、§14 测试）

**后续计划：** Plan 2 计算分析层 → Plan 3 AI 调度层 → Plan 4 前端五页。

## 执行状态（已完成，分支 plan1-foundation-ingest）

| Task | 内容 | 状态 | 关键提交 |
|---|---|---|---|
| 1 | 仓库重组与新 Django 工程骨架 | ✅ 双审通过 | aed1723 |
| 2 | 核心数据模型与指标字典种子 | ✅ 双审通过 | ff55902 |
| 3 | 文件类型探测器 detectors | ✅ 双审通过 | fc533f1, ee8b312, 8f2ef6a |
| 4 | 字段映射与数值解析 mappers | ✅ 双审通过 | 5ffb9be, 2725181 |
| 5 | 面板校验与探测预览服务 | ✅ 双审通过 | ae8ca45, bcdf084, 625f93c, d31b5ed, fd87b40 |
| 6 | 面板确认入库服务与上传 API | ✅ 双审通过 | 4ac66eb, 1ea311e |
| 7 | 边界导入与 GCJ-02 反解 | ✅ 双审通过 | d78bba0, 5b0f3aa |
| 8 | 栅格导入与逐县 zonal stats | ✅ 双审通过 | e5b8185, 94b363d |
| 9 | 数据版本管理（激活/回滚/比对） | ✅ 双审通过 | 4f40218, 3bfec06 |
| 10 | 审计命令 + CLAUDE.md + CI + README | ✅ 双审通过 | 8acd789, e7e92ac, 9d97856 |
| 11 | Vue 脚手架 + 深空主题 + 上传向导 | ✅ 双审通过 | c9839da, d54c432, e0b3a1a |

最终状态：后端 98 测试 + 前端 type-check/test/build 全绿；上传→探测→映射→入库→版本→审计全流程可演示。

---

### Task 1: 仓库重组与新 Django 工程骨架

**Files:**
- Create: `config/__init__.py`, `config/settings.py`, `config/urls.py`, `config/wsgi.py`
- Create: `apps/__init__.py`, `apps/api/__init__.py`, `apps/api/apps.py`, `apps/api/urls.py`, `apps/ingest/__init__.py`, `apps/ingest/apps.py`, `apps/ingest/models.py`（空）, `apps/ingest/admin.py`（空）
- Modify: `manage.py`, `requirements.txt`
- Archive（git mv）: `cqsite/ study/ tools/ tests/ clients/ web/ sql/ results/ data/ audit_landcover.py audit_study.py demo.py evaluate.py evaluate_observed.py serve.py spatial.py db.sqlite3 Dockerfile compose.yaml .dockerignore .env.example` → `legacy/`

- [ ] **Step 1: 归档旧重庆系统到 legacy/**

```bash
mkdir -p legacy
git mv cqsite study tools tests clients web sql results data \
  audit_landcover.py audit_study.py demo.py evaluate.py \
  evaluate_observed.py serve.py spatial.py db.sqlite3 \
  Dockerfile compose.yaml .dockerignore .env.example legacy/
```
（downloads/、docs/、.github/、.venv/ 保留原位。如 git mv 报「not under version control」，改 mv。）

- [ ] **Step 2: 新建 requirements.txt**

```text
numpy==2.3.5
pandas==2.2.3
matplotlib==3.10.8
rasterio==1.4.4
shapely==2.1.2
psycopg[binary]==3.3.2
Django==5.2.19
djangorestframework==3.16.1
drf-spectacular==0.28.0
openpyxl==3.1.5
pyproj==3.7.2
duckdb==1.4.3
pyarrow==22.0.0
scikit-learn==1.8.0
gunicorn==23.0.0
osmium==4.3.2
```

```bash
python -m pip install -r requirements.txt
```
Expected: 全部安装成功，无报错。

- [ ] **Step 3: 新建 config/settings.py**

```python
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.api",
    "apps.ingest",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}

SPECTACULAR_SETTINGS = {
    "TITLE": "National Land System API",
    "VERSION": "1.0.0",
}
```

- [ ] **Step 4: 新建 config/urls.py、config/wsgi.py、apps 骨架**

`config/urls.py`:

```python
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.api.urls")),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/schema/swagger/", SpectacularSwaggerView.as_view(url_name="schema")),
]
```

`config/wsgi.py`:

```python
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()
```

`apps/api/apps.py` 与 `apps/ingest/apps.py`:

```python
from django.apps import AppConfig


class ApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.api"
```

（ingest 同理，类名 `IngestConfig`，`name = "apps.ingest"`。）

`apps/api/urls.py`:

```python
from django.urls import include, path

urlpatterns = [
    path("ingest/", include("apps.ingest.urls")),
]
```

`apps/ingest/urls.py`:

```python
urlpatterns = []
```

`apps/ingest/models.py` 先放：

```python
# 模型在 Task 2 补全
```

- [ ] **Step 5: 覆盖 manage.py**

```python
#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
```

- [ ] **Step 6: 验证工程可启动**

Run: `python manage.py check`
Expected: `System check identified no issues (0 silenced).`

Run: `python manage.py migrate`
Expected: 迁移正常执行，根目录生成新 `db.sqlite3`。

Run: `python manage.py runserver 8000` 后访问 `http://127.0.0.1:8000/api/v1/schema/`（Ctrl+C 退出）
Expected: 返回 OpenAPI JSON。

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: scaffold national county system, archive legacy Chongqing code"
```

---

### Task 2: 核心数据模型与指标字典种子

**Files:**
- Modify: `apps/ingest/models.py`
- Create: `apps/ingest/migrations/0001_initial.py`（由 makemigrations 生成）
- Create: `apps/ingest/management/__init__.py`, `apps/ingest/management/commands/__init__.py`, `apps/ingest/management/commands/seed_indicators.py`

- [ ] **Step 1: 写模型测试**

Create `apps/ingest/tests/__init__.py`（空文件），`apps/ingest/tests/test_models.py`:

```python
from django.test import TestCase

from apps.ingest.models import DataVersion, IndicatorDict, PanelRecord, Region


class ModelTests(TestCase):
    def setUp(self):
        self.version = DataVersion.objects.create(kind="panel", label="测试面板")

    def test_region_primary_key_is_code(self):
        r = Region.objects.create(code="500101", name="万州区", level="county", parent_code="500000")
        self.assertEqual(r.pk, "500101")

    def test_panel_record_unique_version_region_year(self):
        region = Region.objects.create(code="500101", name="万州区", level="county")
        PanelRecord.objects.create(version=self.version, region=region, year=2020, gdp=100.0)
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            PanelRecord.objects.create(version=self.version, region=region, year=2020, gdp=200.0)

    def test_indicator_dict_aliases_stored(self):
        ind = IndicatorDict.objects.create(
            key="gdp", canonical="地区生产总值",
            aliases=["GDP", "生产总值"], unit="万元", direction="+",
        )
        self.assertIn("GDP", ind.aliases)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_models -v 1`
Expected: FAIL，报 `ImportError`（models 未定义）。

- [ ] **Step 3: 实现模型**

`apps/ingest/models.py`:

```python
from django.db import models


class DataVersion(models.Model):
    KIND_CHOICES = [
        ("panel", "统计面板"),
        ("boundary", "行政边界"),
        ("raster", "栅格"),
    ]
    STATUS_CHOICES = [
        ("active", "当前"),
        ("superseded", "已被取代"),
    ]

    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    label = models.CharField(max_length=120)
    manifest = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.label}({self.kind})"


class Region(models.Model):
    LEVEL_CHOICES = [
        ("province", "省级"),
        ("city", "市级"),
        ("county", "县级"),
    ]

    code = models.CharField(primary_key=True, max_length=6)
    name = models.CharField(max_length=60)
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES)
    parent_code = models.CharField(max_length=6, blank=True, default="")
    geom = models.TextField(default="")
    centroid_lon = models.FloatField(null=True, blank=True)
    centroid_lat = models.FloatField(null=True, blank=True)
    boundary_version = models.ForeignKey(
        DataVersion, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="regions",
    )

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.name}({self.code})"


class PanelRecord(models.Model):
    version = models.ForeignKey(DataVersion, on_delete=models.CASCADE, related_name="records")
    region = models.ForeignKey(Region, to_field="code", on_delete=models.CASCADE, related_name="records")
    year = models.IntegerField()

    population_resident = models.FloatField(null=True, blank=True)
    population_household = models.FloatField(null=True, blank=True)
    gdp = models.FloatField(null=True, blank=True)
    primary = models.FloatField(null=True, blank=True)
    secondary = models.FloatField(null=True, blank=True)
    tertiary = models.FloatField(null=True, blank=True)
    gdp_per_capita = models.FloatField(null=True, blank=True)
    fiscal_revenue = models.FloatField(null=True, blank=True)
    urban_area = models.FloatField(null=True, blank=True)

    source_file = models.CharField(max_length=255, default="")
    sha256 = models.CharField(max_length=64, default="")
    mapped_columns = models.JSONField(default=dict)
    quality = models.CharField(max_length=1, default="S")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "region", "year"], name="uniq_panel_version_region_year"),
        ]
        ordering = ["region_id", "year"]

    def __str__(self):
        return f"{self.region_id} {self.year}"


class IndicatorDict(models.Model):
    key = models.CharField(primary_key=True, max_length=40)
    canonical = models.CharField(max_length=60)
    aliases = models.JSONField(default=list)
    unit = models.CharField(max_length=20, default="")
    direction = models.CharField(max_length=1, default="+")

    def __str__(self):
        return self.canonical


class RasterTask(models.Model):
    STATUS_CHOICES = [
        ("pending", "等待中"),
        ("running", "处理中"),
        ("done", "完成"),
        ("failed", "失败"),
    ]

    raster_file = models.CharField(max_length=255)
    year = models.IntegerField(null=True, blank=True)
    class_code = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    progress = models.FloatField(default=0)
    result_manifest = models.JSONField(default=dict)
    error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)


class ImportAudit(models.Model):
    version = models.ForeignKey(DataVersion, on_delete=models.CASCADE, related_name="audits")
    report = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
```

- [ ] **Step 4: 生成并应用迁移**

Run: `python manage.py makemigrations ingest && python manage.py migrate`
Expected: 生成 `0001_initial.py` 并成功迁移。

- [ ] **Step 5: 实现指标字典种子命令**

`apps/ingest/management/commands/seed_indicators.py`:

```python
from django.core.management.base import BaseCommand

from apps.ingest.models import IndicatorDict

INDICATORS = [
    ("region_code", "行政区划代码", ["行政区划代码", "行政代码", "区县代码", "县级代码", "adcode", "code", "地区代码", "县代码"], "", "+"),
    ("region_name", "行政区名称", ["区县", "县", "区", "地区", "名称", "行政区", "region", "name", "县级单位"], "", "+"),
    ("year", "年份", ["年份", "年", "year", "时间"], "", "+"),
    ("population_resident", "常住人口", ["常住人口", "常住总人口", "resident population"], "人", "+"),
    ("population_household", "户籍人口", ["户籍人口", "年末总人口", "总人口", "户籍总人口"], "人", "+"),
    ("gdp", "地区生产总值", ["地区生产总值", "生产总值", "gdp", "国内生产总值"], "万元", "+"),
    ("secondary", "第二产业增加值", ["第二产业增加值", "第二产业", "二产增加值", "二产"], "万元", "+"),
    ("primary", "第一产业增加值", ["第一产业增加值", "第一产业", "一产增加值", "一产"], "万元", "+"),
    ("tertiary", "第三产业增加值", ["第三产业增加值", "第三产业", "三产增加值", "三产"], "万元", "+"),
    ("gdp_per_capita", "人均地区生产总值", ["人均gdp", "人均地区生产总值"], "元", "+"),
    ("fiscal_revenue", "一般公共预算收入", ["一般公共预算收入", "地方财政收入", "财政收入"], "万元", "+"),
    ("urban_area", "建成区面积", ["建成区面积", "城市建设用地面积"], "km²", "+"),
]


class Command(BaseCommand):
    help = "写入指标字典（幂等，可重复执行）"

    def handle(self, *args, **options):
        for key, canonical, aliases, unit, direction in INDICATORS:
            IndicatorDict.objects.update_or_create(
                key=key,
                defaults={"canonical": canonical, "aliases": aliases, "unit": unit, "direction": direction},
            )
        self.stdout.write(self.style.SUCCESS(f"已写入 {len(INDICATORS)} 条指标字典"))
```

- [ ] **Step 6: 跑测试与种子命令**

Run: `python manage.py test apps.ingest.tests.test_models -v 1`
Expected: PASS（3 个测试全过）。

Run: `python manage.py seed_indicators && python manage.py seed_indicators`
Expected: 两条「已写入 12 条指标字典」，第二次不报错（幂等）。

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: add core ingest models and indicator dictionary seed"
```

---

### Task 3: 文件类型探测器 detectors.py

**Files:**
- Create: `apps/ingest/detectors.py`
- Test: `apps/ingest/tests/test_detectors.py`

- [ ] **Step 1: 写失败测试**

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase

from apps.ingest.detectors import detect_upload_type


class DetectorTests(SimpleTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_detect_xlsx_panel(self):
        p = self.dir / "面板.xlsx"
        p.write_bytes(b"PK\x03\x04" + b"\x00" * 8)
        self.assertEqual(detect_upload_type(p), "panel")

    def test_detect_csv_panel(self):
        p = self.dir / "面板.csv"
        p.write_text("行政区划代码,地区生产总值\n500101,100", encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "panel")

    def test_detect_geojson_boundary(self):
        p = self.dir / "边界.geojson"
        p.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "boundary")

    def test_detect_shp_boundary(self):
        p = self.dir / "边界.shp"
        p.write_bytes(b"\x00\x00\x27\x0a" + b"\x00" * 96)
        self.assertEqual(detect_upload_type(p), "boundary")

    def test_detect_tiff_raster(self):
        p = self.dir / "clcd2020.tif"
        p.write_bytes(b"II*\x00" + b"\x00" * 8)
        self.assertEqual(detect_upload_type(p), "raster")

    def test_detect_unknown(self):
        p = self.dir / "随便.txt"
        p.write_text("hello", encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "unknown")
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_detectors -v 1`
Expected: FAIL（`ModuleNotFoundError: apps.ingest.detectors`）。

- [ ] **Step 3: 实现 detectors.py**

```python
"""上传文件类型探测：panel / boundary / raster / unknown。"""
import json
from pathlib import Path

PANEL_EXTS = {".xlsx", ".xls", ".csv"}
BOUNDARY_EXTS = {".geojson", ".json", ".shp"}
RASTER_EXTS = {".tif", ".tiff"}

XLSX_MAGIC = b"PK\x03\x04"
XLS_MAGIC = b"\xd0\xcf\x11\xe0"
TIFF_MAGIC_LE = b"II*\x00"
TIFF_MAGIC_BE = b"MM\x00*"
SHP_MAGIC = b"\x00\x00\x27\x0a"


def _head(path: Path, n: int = 8) -> bytes:
    try:
        with path.open("rb") as f:
            return f.read(n)
    except OSError:
        return b""


def detect_upload_type(path: Path) -> str:
    """按扩展名 + 魔数判定文件类型。"""
    ext = path.suffix.lower()
    head = _head(path)

    if ext in RASTER_EXTS and head[:4] in (TIFF_MAGIC_LE, TIFF_MAGIC_BE):
        return "raster"

    if ext in PANEL_EXTS:
        if ext == ".xlsx" and head[:4] == XLSX_MAGIC:
            return "panel"
        if ext == ".xls" and head[:4] == XLS_MAGIC:
            return "panel"
        if ext == ".csv":
            return "panel"

    if ext in BOUNDARY_EXTS:
        if head[:4] == SHP_MAGIC:
            return "boundary"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("type") == "FeatureCollection" or isinstance(data.get("features"), list):
                return "boundary"
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            pass

    return "unknown"
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python manage.py test apps.ingest.tests.test_detectors -v 1`
Expected: PASS（6 个测试全过）。

- [ ] **Step 5: Commit**

```bash
git add apps/ingest/detectors.py apps/ingest/tests
git commit -m "feat: add upload type detector"
```

---

### Task 4: 字段映射与数值解析 mappers.py

**Files:**
- Create: `apps/ingest/mappers.py`
- Test: `apps/ingest/tests/test_mappers.py`

- [ ] **Step 1: 写失败测试**

```python
from django.test import SimpleTestCase

from apps.ingest.mappers import ALIASES, find_year, map_columns, normalize_header, parse_number


class MapperTests(SimpleTestCase):
    def test_normalize_header_fullwidth_and_space(self):
        self.assertEqual(normalize_header(" 地区生产总值（万元） "), "地区生产总值万元")
        self.assertEqual(normalize_header("ＧＤＰ"), "gdp")

    def test_map_columns_known_headers(self):
        headers = ["区 县", "行政区划代码", "年份", "常住人口（万人）", "地区生产总值（亿元）", "第二产业增加值"]
        mapping = map_columns(headers)
        self.assertEqual(mapping["region_name"], 0)
        self.assertEqual(mapping["region_code"], 1)
        self.assertEqual(mapping["year"], 2)
        self.assertEqual(mapping["population_resident"], 3)
        self.assertEqual(mapping["gdp"], 4)
        self.assertEqual(mapping["secondary"], 5)

    def test_find_year_from_text(self):
        self.assertEqual(find_year("县域统计年鉴2022.xlsx"), 2022)
        self.assertEqual(find_year("表20.1 各区县人口（2015年）"), 2015)
        self.assertIsNone(find_year("没有年份"))

    def test_parse_number_plain(self):
        self.assertEqual(parse_number("1,234.5"), 1234.5)
        self.assertEqual(parse_number(42), 42.0)

    def test_parse_number_with_units(self):
        self.assertAlmostEqual(parse_number("12.34万人"), 123400.0)
        self.assertAlmostEqual(parse_number("5.6亿元"), 56000.0)
        self.assertAlmostEqual(parse_number("100万元"), 100.0)

    def test_parse_number_garbage(self):
        self.assertIsNone(parse_number("—"))
        self.assertIsNone(parse_number(""))

    def test_aliases_cover_core_keys(self):
        for key in ["region_code", "region_name", "year", "gdp", "secondary", "population_resident"]:
            self.assertIn(key, ALIASES)
            self.assertTrue(ALIASES[key])
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_mappers -v 1`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现 mappers.py**

```python
"""中文字段别名映射、表头归一化、数值与单位解析。"""
import re

FULLWIDTH = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
)

ALIASES = {
    "region_code": ["行政区划代码", "行政代码", "区县代码", "县级代码", "adcode", "code", "地区代码", "县代码"],
    "region_name": ["区县", "县", "区", "地区", "名称", "行政区", "region", "name", "县级单位"],
    "year": ["年份", "年", "year", "时间"],
    "population_resident": ["常住人口", "常住总人口", "resident population"],
    "population_household": ["户籍人口", "年末总人口", "总人口", "户籍总人口"],
    "gdp": ["地区生产总值", "生产总值", "gdp", "国内生产总值"],
    "secondary": ["第二产业增加值", "第二产业", "二产增加值", "二产"],
    "primary": ["第一产业增加值", "第一产业", "一产增加值", "一产"],
    "tertiary": ["第三产业增加值", "第三产业", "三产增加值", "三产"],
    "gdp_per_capita": ["人均gdp", "人均地区生产总值"],
    "fiscal_revenue": ["一般公共预算收入", "地方财政收入", "财政收入"],
    "urban_area": ["建成区面积", "城市建设用地面积"],
}

UNIT_SCALE = {
    "万人": 1e4,
    "亿元": 1e4,
    "万元": 1.0,
    "千元": 0.1,
    "元": 1e-4,
}


def normalize_header(s) -> str:
    """全半角统一、去空白与括号符号、转小写。"""
    s = str(s).translate(FULLWIDTH)
    s = re.sub(r"[\s　（）()【】\[\]%：:、,]+", "", s)
    return s.lower()


def map_columns(headers) -> dict:
    """表头 → {标准字段: 列序号}；别名前缀匹配（>=2 字符）。"""
    norm = [normalize_header(h) for h in headers]
    result = {}
    for key, aliases in ALIASES.items():
        for alias in aliases:
            a = normalize_header(alias)
            for i, h in enumerate(norm):
                if h == a or (len(a) >= 2 and h.startswith(a)):
                    if key not in result:
                        result[key] = i
    return result


def find_year(text) -> int | None:
    m = re.search(r"(19|20)\d{2}", str(text))
    return int(m.group(0)) if m else None


def parse_number(value) -> float | None:
    """解析数值单元格，支持千分位与常见单位后缀（万人/亿元/万元/千元/元）。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).translate(FULLWIDTH).replace(",", "").strip()
    if not s or s in {"-", "—", "…", "..", "/"}:
        return None
    for unit, scale in UNIT_SCALE.items():
        if s.endswith(unit):
            num = re.sub(r"[^\d.+\-eE]", "", s[: -len(unit)])
            try:
                return float(num) * scale
            except ValueError:
                return None
    num = re.sub(r"[^\d.+\-eE]", "", s)
    try:
        return float(num)
    except ValueError:
        return None
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python manage.py test apps.ingest.tests.test_mappers -v 1`
Expected: PASS（8 个测试全过）。

- [ ] **Step 5: Commit**

```bash
git add apps/ingest/mappers.py apps/ingest/tests
git commit -m "feat: add header alias mapping and number parsing"
```

---

### Task 5: 面板校验与探测预览服务

**Files:**
- Create: `apps/ingest/validators.py`
- Create: `apps/ingest/services.py`（build_panel_preview 与 load 辅助）
- Test: `apps/ingest/tests/test_panel_preview.py`

- [ ] **Step 1: 写失败测试**

```python
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import openpyxl
from django.test import SimpleTestCase

from apps.ingest.services import build_panel_preview
from apps.ingest.validators import validate_code, validate_year


class ValidatorTests(SimpleTestCase):
    def test_validate_code_ok(self):
        self.assertEqual(validate_code("500101"), "500101")

    def test_validate_code_bad(self):
        with self.assertRaises(ValueError):
            validate_code("50101")
        with self.assertRaises(ValueError):
            validate_code("abc")

    def test_validate_year_ok(self):
        self.assertEqual(validate_year("2020"), 2020)

    def test_validate_year_bad(self):
        with self.assertRaises(ValueError):
            validate_year("1800")


class PanelPreviewTests(SimpleTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_xlsx(self, name, rows):
        p = self.dir / name
        wb = openpyxl.Workbook()
        ws = wb.active
        for row in rows:
            ws.append(row)
        wb.save(p)
        return p

    def test_preview_maps_headers_and_samples(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [
                ["行政区划代码", "地区生产总值（亿元）", "常住人口（万人）"],
                ["500101", "1560.91", "57.77"],
                ["500102", "1504.37", "111.52"],
            ],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertEqual(preview["type"], "panel")
        self.assertEqual(preview["mapping"]["region_code"], 0)
        self.assertEqual(preview["mapping"]["gdp"], 1)
        self.assertEqual(preview["mapping"]["population_resident"], 2)
        self.assertIsNone(preview["mapping"].get("year"))
        self.assertEqual(preview["sample_rows"][0]["gdp"], 15609100.0)  # 亿元→万元
        self.assertEqual(preview["sample_rows"][0]["population_resident"], 577700.0)
        self.assertEqual(len(preview["sample_rows"]), 2)

    def test_preview_year_from_filename(self):
        p = self._make_xlsx(
            "县域2020年.xlsx",
            [["行政区划代码", "地区生产总值"], ["500101", "100"]],
        )
        preview = build_panel_preview(p, "县域2020年.xlsx")
        self.assertEqual(preview["year_hint"], 2020)

    def test_preview_bad_code_reported(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "地区生产总值"], ["50101", "100"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertEqual(preview["issues"][0]["row"], 0)
        self.assertIn("行政区划代码", preview["issues"][0]["message"])
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_panel_preview -v 1`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现 validators.py**

```python
"""行级校验。"""
import re
from datetime import date


def validate_code(value) -> str:
    c = str(value).strip()
    if not re.fullmatch(r"\d{6}", c):
        raise ValueError(f"行政区划代码必须是 6 位数字，收到: {value!r}")
    return c


def validate_year(value) -> int:
    try:
        y = int(str(value).strip())
    except ValueError:
        raise ValueError(f"年份必须是整数，收到: {value!r}")
    if not 1980 <= y <= date.today().year + 1:
        raise ValueError(f"年份超出合理范围 1980—{date.today().year + 1}: {y}")
    return y
```

- [ ] **Step 4: 实现 services.py（本任务先只写面板部分）**

```python
"""数据接入服务：探测、预览、确认入库。"""
import hashlib
from pathlib import Path

import pandas as pd

from apps.ingest.detectors import detect_upload_type
from apps.ingest.mappers import ALIASES, find_year, map_columns, normalize_header, parse_number
from apps.ingest.validators import validate_code


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_rows(path: Path):
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path, header=None).fillna("").values.tolist()
    return pd.read_csv(path, header=None, encoding="utf-8").fillna("").values.tolist()


def _find_header_row(rows):
    known = set()
    for aliases in ALIASES.values():
        known.update(normalize_header(a) for a in aliases)
    for i, row in enumerate(rows[:20]):
        hits = sum(1 for cell in row if normalize_header(cell) in known)
        if hits >= 2:
            return i
    return None


def build_panel_preview(path: Path, filename: str) -> dict:
    """探测统计面板并生成映射预览（不落库）。"""
    ftype = detect_upload_type(path)
    if ftype != "panel":
        return {"type": ftype, "error": "不是可识别的统计面板文件"}

    rows = _read_rows(path)
    header_idx = _find_header_row(rows)
    if header_idx is None:
        return {"type": "panel", "error": "未找到表头行（前 20 行内没有可识别字段）"}

    headers = [str(c) for c in rows[header_idx]]
    mapping = map_columns(headers)
    data_rows = rows[header_idx + 1:]

    sample = []
    issues = []
    for r, row in enumerate(data_rows):
        if not any(str(c).strip() for c in row):
            continue
        rec = {}
        for key, col in mapping.items():
            if col >= len(row):
                continue
            if key == "region_code":
                try:
                    rec[key] = validate_code(row[col])
                except ValueError as e:
                    issues.append({"row": r, "message": str(e)})
            elif key == "region_name":
                rec[key] = str(row[col]).strip()
            elif key == "year":
                try:
                    rec[key] = int(str(row[col]).strip())
                except ValueError:
                    issues.append({"row": r, "message": f"年份无法解析: {row[col]!r}"})
            else:
                rec[key] = parse_number(row[col])
        sample.append(rec)
        if len(sample) >= 10:
            break

    return {
        "type": "panel",
        "headers": headers,
        "mapping": mapping,
        "sample_rows": sample,
        "total_rows": len([r for r in data_rows if any(str(c).strip() for c in r)]),
        "year_hint": find_year(filename),
        "issues": issues,
        "sha256": sha256_of(path),
    }
```

- [ ] **Step 5: 跑测试确认通过**

Run: `python manage.py test apps.ingest.tests.test_panel_preview -v 1`
Expected: PASS（8 个测试全过）。

- [ ] **Step 6: Commit**

```bash
git add apps/ingest/validators.py apps/ingest/services.py apps/ingest/tests
git commit -m "feat: add panel validators and preview service"
```

---

### Task 6: 面板确认入库服务与上传 API

（注：Task 2 审查发现原计划此处漏填 provenance 字段，已补 defaults 中的 source_file/sha256/mapped_columns/quality。）

**Files:**
- Modify: `apps/ingest/services.py`（加 import_panel）
- Create: `apps/ingest/views.py`, `apps/ingest/serializers.py`
- Modify: `apps/ingest/urls.py`
- Test: `apps/ingest/tests/test_panel_import.py`, `apps/ingest/tests/test_upload_api.py`

- [ ] **Step 1: 写服务层失败测试**

```python
from pathlib import Path
from tempfile import TemporaryDirectory

import openpyxl
from django.test import TestCase

from apps.ingest.models import DataVersion, ImportAudit, PanelRecord, Region
from apps.ingest.services import build_panel_preview, import_panel


class PanelImportTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        p = self.dir / "县域2020.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["行政区划代码", "地区生产总值（亿元）", "常住人口（万人）", "第二产业增加值（亿元）"])
        ws.append(["500101", "1560.91", "57.77", "126.71"])
        ws.append(["500102", "1504.37", "111.52", "869.96"])
        wb.save(p)
        self.path = p

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_panel_creates_version_records_and_audit(self):
        preview = build_panel_preview(self.path, "县域2020.xlsx")
        version, audit = import_panel(self.path, "县域2020.xlsx", preview, quality="A")

        self.assertEqual(version.kind, "panel")
        self.assertEqual(version.status, "active")
        self.assertEqual(PanelRecord.objects.count(), 2)
        self.assertEqual(Region.objects.count(), 2)
        rec = PanelRecord.objects.get(version=version, region_id="500101")
        self.assertEqual(rec.year, 2020)  # 年份来自文件名
        self.assertAlmostEqual(rec.gdp, 15609100.0)  # 亿元→万元
        self.assertAlmostEqual(rec.population_resident, 577700.0)
        self.assertAlmostEqual(rec.secondary, 1267100.0)
        self.assertEqual(rec.quality, "A")
        self.assertTrue(rec.sha256)
        self.assertEqual(ImportAudit.objects.get(version=version).report["records"], 2)

    def test_import_panel_same_version_dedupe(self):
        preview = build_panel_preview(self.path, "县域2020.xlsx")
        version, _ = import_panel(self.path, "县域2020.xlsx", preview, quality="A")
        # 重复导入同一文件应生成新版本而不是报错
        version2, _ = import_panel(self.path, "县域2020.xlsx", preview, quality="A")
        self.assertNotEqual(version.pk, version2.pk)
        self.assertEqual(PanelRecord.objects.filter(version=version2).count(), 2)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_panel_import -v 1`
Expected: FAIL（import_panel 未定义）。

- [ ] **Step 3: 实现 import_panel**

在 `apps/ingest/services.py` 末尾追加：

```python
from django.db import transaction

from apps.ingest.models import DataVersion, ImportAudit, PanelRecord, Region


@transaction.atomic
def import_panel(path: Path, filename: str, preview: dict, quality: str = "S") -> tuple[DataVersion, ImportAudit]:
    """按已确认的映射预览事务入库，生成数据版本与审计报告。

    前置：preview 必须无 error（失败预览不可导入）；年份取 preview["year_hint"]，
    若映射含 year 列则逐行覆盖；数值单元格复用 convert_cell + effective_headers，
    保证入库值与预览一致。
    """
    if preview.get("error"):
        raise ValueError(f"预览失败，无法导入: {preview['error']}")
    rows = _read_rows(path)
    if not rows:
        raise ValueError("文件为空，无法导入")
    header_idx = _find_header_row(rows)
    if header_idx is None:
        raise ValueError("未找到表头行，无法导入")
    effective = _effective_headers(rows, header_idx)
    mapping = preview["mapping"]

    version = DataVersion.objects.create(
        kind="panel",
        label=f"面板 {filename}",
        manifest={"file": filename, "sha256": preview["sha256"], "quality": quality},
    )

    imported = 0
    skipped = 0
    for row in rows[header_idx + 1:]:
        if not any(str(c).strip() for c in row):
            continue
        if "region_code" not in mapping or mapping["region_code"] >= len(row):
            skipped += 1
            continue
        try:
            code = validate_code(row[mapping["region_code"]])
        except (ValueError, TypeError):
            skipped += 1
            continue
        region, _ = Region.objects.update_or_create(
            code=code,
            defaults={
                "name": (
                    str(row[mapping["region_name"]]).strip()
                    if "region_name" in mapping and mapping["region_name"] < len(row)
                    else code
                ),
                "level": "county",
            },
        )
        rec_year = preview.get("year_hint")
        if "year" in mapping and mapping["year"] < len(row):
            try:
                rec_year = validate_year(row[mapping["year"]])
            except ValueError:
                rec_year = preview.get("year_hint")
        if rec_year is None:
            skipped += 1
            continue
        defaults = {}
        for key, col in mapping.items():
            if key in ("region_code", "region_name", "year"):
                continue
            if col < len(row) and col < len(effective) and str(row[col]).strip():
                defaults[key] = convert_cell(row[col], key, effective[col])
        defaults["source_file"] = filename
        defaults["sha256"] = preview["sha256"]
        defaults["mapped_columns"] = mapping
        defaults["quality"] = quality
        PanelRecord.objects.update_or_create(
            version=version, region=region, year=rec_year, defaults=defaults,
        )
        imported += 1

    audit = ImportAudit.objects.create(
        version=version,
        report={
            "records": imported,
            "skipped": skipped,
            "year": preview.get("year_hint"),
            "mapping": mapping,
            "issues": preview.get("issues", []),
        },
    )
    return version, audit
```

- [ ] **Step 4: 跑服务层测试确认通过**

Run: `python manage.py test apps.ingest.tests.test_panel_import -v 1`
Expected: PASS。

- [ ] **Step 5: 实现上传 API**

`apps/ingest/serializers.py`:

```python
from rest_framework import serializers

from apps.ingest.models import DataVersion, RasterTask


class DataVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataVersion
        fields = ["id", "kind", "label", "status", "created_at", "activated_at"]


class RasterTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = RasterTask
        fields = ["id", "raster_file", "year", "class_code", "status", "progress", "error", "created_at", "finished_at"]
```

`apps/ingest/views.py`:

```python
import uuid
from pathlib import Path

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.ingest.detectors import detect_upload_type
from apps.ingest.models import DataVersion
from apps.ingest.serializers import DataVersionSerializer
from apps.ingest.services import build_panel_preview, import_panel


def _upload_dir():
    d = Path(settings.MEDIA_ROOT) / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


@api_view(["POST"])
@parser_classes([MultiPartParser])
def upload(request):
    f = request.FILES.get("file")
    if f is None:
        return Response({"error": "缺少 file 字段"}, status=status.HTTP_400_BAD_REQUEST)
    upload_id = uuid.uuid4().hex
    target = _upload_dir() / f"{upload_id}_{f.name}"
    with target.open("wb") as out:
        for chunk in f.chunks():
            out.write(chunk)
    ftype = detect_upload_type(target)
    preview = None
    if ftype == "panel":
        preview = build_panel_preview(target, f.name)
    return Response({"upload_id": upload_id, "filename": f.name, "type": ftype, "preview": preview})


@api_view(["POST"])
def confirm(request):
    upload_id = request.data.get("upload_id")
    quality = str(request.data.get("quality", "S"))
    matches = list(_upload_dir().glob(f"{upload_id}_*"))
    if not matches:
        return Response({"error": "上传不存在"}, status=status.HTTP_404_NOT_FOUND)
    path = matches[0]
    filename = path.name[len(upload_id) + 1:]
    ftype = detect_upload_type(path)
    if ftype == "panel":
        preview = build_panel_preview(path, filename)
        version, audit = import_panel(path, filename, preview, quality=quality)
        return Response({"version": DataVersionSerializer(version).data, "audit": audit.report})
    return Response({"error": f"类型 {ftype} 的确认导入尚未实现"}, status=status.HTTP_400_BAD_REQUEST)
```

`apps/ingest/urls.py` 改为：

```python
from django.urls import path

from apps.ingest import views

urlpatterns = [
    path("upload", views.upload, name="ingest-upload"),
    path("confirm", views.confirm, name="ingest-confirm"),
]
```

- [ ] **Step 6: 写 API 测试并跑全部测试**

`apps/ingest/tests/test_upload_api.py`:

```python
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.ingest.models import PanelRecord


class UploadApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _xlsx_bytes(self):
        import io

        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["行政区划代码", "地区生产总值（亿元）"])
        ws.append(["500101", "1560.91"])
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_upload_detect_and_confirm_flow(self):
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("县域2020.xlsx", self._xlsx_bytes())},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["type"], "panel")
        self.assertEqual(data["preview"]["mapping"]["gdp"], 1)

        resp2 = self.client.post(
            "/api/v1/ingest/confirm",
            {"upload_id": data["upload_id"], "quality": "A"},
            format="json",
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.json()["audit"]["records"], 1)
        self.assertEqual(PanelRecord.objects.count(), 1)

    def test_upload_missing_file(self):
        resp = self.client.post("/api/v1/ingest/upload", {})
        self.assertEqual(resp.status_code, 400)
```

Run: `python manage.py test apps.ingest -v 1`
Expected: 全部 PASS。

- [ ] **Step 7: Commit**

```bash
git add apps/ingest
git commit -m "feat: add panel import service and upload/confirm API"
```

---

### Task 7: 边界导入与 GCJ-02 反解

**Files:**
- Create: `apps/ingest/coords.py`
- Modify: `apps/ingest/services.py`（加 build_boundary_preview、import_boundary）
- Modify: `apps/ingest/views.py`（confirm 支持 boundary）
- Test: `apps/ingest/tests/test_coords.py`, `apps/ingest/tests/test_boundary_import.py`

- [ ] **Step 1: 写 GCJ-02 反解失败测试**

```python
from django.test import SimpleTestCase

from apps.ingest.coords import gcj_to_wgs


class CoordsTests(SimpleTestCase):
    def test_wgs_passthrough_out_of_china(self):
        lon, lat = gcj_to_wgs(100.0, 40.0)
        self.assertAlmostEqual(lon, 100.0, places=6)
        self.assertAlmostEqual(lat, 40.0, places=6)

    def test_chongqing_roundtrip_close(self):
        # 重庆主城某点：GCJ-02 与 WGS84 偏差约数百米内
        lon, lat = gcj_to_wgs(106.551556, 29.563010)
        self.assertAlmostEqual(lon, 106.5482, delta=0.005)
        self.assertAlmostEqual(lat, 29.5657, delta=0.005)

    def test_gcj_offsets_in_expected_direction(self):
        # 中国境内 GCJ 坐标相对 WGS84 通常向东北偏移
        lon, lat = gcj_to_wgs(116.404, 39.915)
        self.assertLess(lon, 116.404)
        self.assertLess(lat, 39.915)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_coords -v 1`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现 coords.py**

```python
"""GCJ-02 → WGS84 坐标反解（公开标准算法）。"""
import math

A = 6378245.0
EE = 0.00669342162296594323


def _out_of_china(lon, lat):
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _transform_lat(x, y):
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x, y):
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def gcj_to_wgs(lon, lat):
    if _out_of_china(lon, lat):
        return lon, lat
    dlat = _transform_lat(lon - 105.0, lat - 35.0)
    dlon = _transform_lon(lon - 105.0, lat - 35.0)
    radlat = math.radians(lat)
    magic = math.sin(radlat)
    magic = 1 - EE * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A * (1 - EE)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (A / sqrtmagic * math.cos(radlat) * math.pi)
    return lon - dlon, lat - dlat
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python manage.py test apps.ingest.tests.test_coords -v 1`
Expected: PASS。

- [ ] **Step 5: 写边界导入失败测试**

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import TestCase

from apps.ingest.models import Region
from apps.ingest.services import build_boundary_preview, import_boundary


FEATURES = [
    {
        "type": "Feature",
        "properties": {"adcode": "500000", "name": "重庆市"},
        "geometry": {"type": "Polygon", "coordinates": [[[105.0, 28.0], [110.0, 28.0], [110.0, 32.0], [105.0, 32.0], [105.0, 28.0]]]},
    },
    {
        "type": "Feature",
        "properties": {"adcode": "500101", "name": "万州区"},
        "geometry": {"type": "Polygon", "coordinates": [[[108.0, 30.5], [108.5, 30.5], [108.5, 31.0], [108.0, 31.0], [108.0, 30.5]]]},
    },
    {
        "type": "Feature",
        "properties": {"adcode": "500102", "name": "涪陵区"},
        "geometry": {"type": "Polygon", "coordinates": [[[107.0, 29.5], [107.5, 29.5], [107.5, 30.0], [107.0, 30.0], [107.0, 29.5]]]},
    },
]


class BoundaryImportTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "边界.geojson"
        self.path.write_text(
            json.dumps({"type": "FeatureCollection", "features": FEATURES}, ensure_ascii=False),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_detects_levels(self):
        preview = build_boundary_preview(self.path)
        self.assertEqual(preview["type"], "boundary")
        levels = {f["code"]: f["level"] for f in preview["features"]}
        self.assertEqual(levels["500000"], "province")
        self.assertEqual(levels["500101"], "county")
        self.assertEqual(preview["counts"], {"province": 1, "county": 2})

    def test_import_boundary_municipality_parent(self):
        version, audit = import_boundary(self.path, "边界.geojson", gcj02=False)
        self.assertEqual(version.kind, "boundary")
        self.assertEqual(Region.objects.count(), 3)
        cq = Region.objects.get(code="500000")
        self.assertEqual(cq.level, "province")
        wz = Region.objects.get(code="500101")
        self.assertEqual(wz.parent_code, "500000")  # 直辖市县级父级为省
        self.assertEqual(audit.report["imported"], 3)
```

- [ ] **Step 6: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_boundary_import -v 1`
Expected: FAIL（函数未定义）。

- [ ] **Step 7: 实现边界预览与导入**

在 `apps/ingest/services.py` 追加：

```python
import json

from shapely.geometry import shape

from apps.ingest.coords import gcj_to_wgs

MUNICIPALITIES = {"110000", "120000", "310000", "500000"}


def _level_of(code: str) -> str:
    if code[2:] == "0000":
        return "province"
    if code[4:] == "00":
        return "city"
    return "county"


def _parent_of(code: str, level: str) -> str:
    if level == "province":
        return ""
    if level == "city":
        return code[:2] + "0000"
    if code[:2] + "0000" in MUNICIPALITIES:
        return code[:2] + "0000"
    return code[:4] + "00"


def build_boundary_preview(path: Path) -> dict:
    ftype = detect_upload_type(path)
    if ftype != "boundary":
        return {"type": ftype, "error": "不是可识别的边界文件"}
    data = json.loads(path.read_text(encoding="utf-8"))
    feats = []
    counts = {}
    for f in data.get("features", []):
        props = f.get("properties", {})
        code = None
        for key in ("adcode", "行政区划代码", "code"):
            v = props.get(key)
            if v is not None:
                try:
                    code = validate_code(v)
                except ValueError:
                    code = None
                if code:
                    break
        if code is None:
            continue
        level = _level_of(code)
        counts[level] = counts.get(level, 0) + 1
        feats.append({"code": code, "name": str(props.get("name", "")), "level": level})
    return {"type": "boundary", "features": feats, "counts": counts, "sha256": sha256_of(path)}


@transaction.atomic
def import_boundary(path: Path, filename: str, gcj02: bool = False) -> tuple[DataVersion, ImportAudit]:
    data = json.loads(path.read_text(encoding="utf-8"))
    version = DataVersion.objects.create(
        kind="boundary",
        label=f"边界 {filename}",
        manifest={"file": filename, "sha256": sha256_of(path), "gcj02": gcj02},
    )
    imported = 0
    for f in data.get("features", []):
        props = f.get("properties", {})
        code = None
        for key in ("adcode", "行政区划代码", "code"):
            v = props.get(key)
            if v is not None:
                try:
                    code = validate_code(v)
                except ValueError:
                    code = None
                if code:
                    break
        if code is None:
            continue
        geom = f.get("geometry")
        if geom is None:
            continue
        g = shape(geom)
        if gcj02:
            from shapely.ops import transform as shp_transform

            g = shp_transform(lambda x, y, z=None: gcj_to_wgs(x, y), g)
        level = _level_of(code)
        parent = _parent_of(code, level)
        Region.objects.update_or_create(
            code=code,
            defaults={
                "name": str(props.get("name", code)),
                "level": level,
                "parent_code": parent,
                "geom": json.dumps(g.__geo_interface__),
                "centroid_lon": g.centroid.x,
                "centroid_lat": g.centroid.y,
                "boundary_version": version,
            },
        )
        imported += 1
    audit = ImportAudit.objects.create(version=version, report={"imported": imported})
    return version, audit
```

- [ ] **Step 8: confirm 视图支持 boundary**

在 `apps/ingest/views.py` 的 `confirm` 中，把末尾的返回错误分支替换为：

```python
    if ftype == "boundary":
        preview = build_boundary_preview(path)
        gcj02 = bool(request.data.get("gcj02", False))
        version, audit = import_boundary(path, filename, gcj02=gcj02)
        return Response({"version": DataVersionSerializer(version).data, "audit": audit.report})
    return Response({"error": f"类型 {ftype} 的确认导入尚未实现"}, status=status.HTTP_400_BAD_REQUEST)
```

并把文件顶部 import 更新为：

```python
from apps.ingest.services import build_boundary_preview, build_panel_preview, import_boundary, import_panel
```

- [ ] **Step 9: 跑测试确认通过**

Run: `python manage.py test apps.ingest -v 1`
Expected: 全部 PASS。

- [ ] **Step 10: Commit**

```bash
git add apps/ingest
git commit -m "feat: add boundary import with GCJ-02 reverse transform"
```

---

### Task 8: 栅格导入与逐县 zonal stats

**Files:**
- Create: `apps/ingest/raster_tasks.py`
- Modify: `apps/ingest/services.py`（加 build_raster_preview、import_raster）
- Modify: `apps/ingest/views.py`（upload 的 raster 分支 + confirm 的 raster 分支 + 任务进度端点）
- Modify: `apps/ingest/urls.py`
- Test: `apps/ingest/tests/test_raster_import.py`

- [ ] **Step 1: 写失败测试**

```python
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.transform import from_origin
from django.test import TestCase

from apps.ingest.models import RasterTask, Region
from apps.ingest.raster_tasks import run_zonal_stats
from apps.ingest.services import build_raster_preview, import_raster


def _make_raster(path: Path):
    """5x5 合成分类栅格：值 1/2/8，8 为建设用地。"""
    data = np.array([
        [1, 1, 2, 2, 8],
        [1, 1, 2, 8, 8],
        [8, 8, 8, 8, 8],
        [2, 8, 8, 8, 2],
        [2, 2, 8, 2, 2],
    ], dtype=np.uint8)
    with rasterio.open(
        path, "w", driver="GTiff", height=5, width=5, count=1,
        dtype="uint8", crs="EPSG:4326", transform=from_origin(110.0, 32.0, 0.01, 0.01),
    ) as dst:
        dst.write(data, 1)
    return data


class RasterImportTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "clcd2020.tif"
        self.data = _make_raster(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_detects_classes_and_year(self):
        preview = build_raster_preview(self.path, "clcd2020.tif")
        self.assertEqual(preview["type"], "raster")
        self.assertEqual(preview["year_hint"], 2020)
        self.assertEqual(preview["unique_values"], [1, 2, 8])

    def test_zonal_stats_counts_class_cells(self):
        region = Region.objects.create(
            code="500101", name="测试县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[110.01,31.99],[110.03,31.99],[110.03,31.97],[110.01,31.97],[110.01,31.99]]]}',
        )
        result = run_zonal_stats(self.path, [region], class_code=8)
        cells = result["500101"]["class_cells"][8]
        # 窗口内像元中心点 [110.015,110.025]x[31.975,31.985] 落点为
        # (row1,col1)=1,(row1,col2)=2,(row2,col1)=8,(row2,col2)=8 → 类 8 共 2 个
        self.assertEqual(cells, 2)

    def test_import_raster_creates_task_and_records(self):
        Region.objects.create(
            code="500101", name="测试县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[110.01,31.99],[110.03,31.99],[110.03,31.97],[110.01,31.97],[110.01,31.99]]]}',
        )
        version, audit, task = import_raster(self.path, "clcd2020.tif", class_code=8)
        self.assertEqual(version.kind, "raster")
        self.assertEqual(task.status, "done")
        self.assertEqual(task.result_manifest["counties"], 1)
        self.assertIn("500101", task.result_manifest["cells_by_county"])
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_raster_import -v 1`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现 raster_tasks.py**

```python
"""逐县窗口 zonal stats：按县包围盒窗口读取栅格，多边形掩膜计数各类别像元。"""
import json

import numpy as np
import rasterio
from rasterio.mask import mask
from shapely.geometry import shape


def pixel_area_km2(ds) -> float:
    """由仿射变换计算像元面积（km²）。"""
    a, b, _, d, e, _, *_ = ds.transform
    return abs(a * e - b * d) / 1e6


def run_zonal_stats(raster_path, regions, class_code=None, progress_cb=None) -> dict:
    """返回 {region_code: {"class_cells": {class: n}, "total_cells": n}}。"""
    with rasterio.open(raster_path) as ds:
        area_km2 = pixel_area_km2(ds)
        result = {}
        total = len(regions)
        for i, region in enumerate(regions):
            geom = shape(json.loads(region.geom))
            try:
                out_image, out_transform = mask(ds, [geom], crop=True, nodata=0)
            except ValueError:
                result[region.code] = {"class_cells": {}, "total_cells": 0, "area_km2": 0.0}
                continue
            arr = out_image[0]
            counts = {}
            for v in np.unique(arr):
                v = int(v)
                if v == 0:
                    continue
                counts[v] = int((arr == v).sum())
            result[region.code] = {
                "class_cells": counts,
                "total_cells": int((arr > 0).sum()),
                "area_km2": round(int((arr > 0).sum()) * area_km2, 6),
            }
            if progress_cb:
                progress_cb(i + 1, total)
        return result
```

- [ ] **Step 4: 实现 raster 预览与导入服务**

在 `apps/ingest/services.py` 追加：

```python
import rasterio

from apps.ingest.models import RasterTask
from apps.ingest.raster_tasks import run_zonal_stats


def build_raster_preview(path: Path, filename: str) -> dict:
    ftype = detect_upload_type(path)
    if ftype != "raster":
        return {"type": ftype, "error": "不是可识别的栅格文件"}
    with rasterio.open(path) as ds:
        arr = ds.read(1, masked=True)
        unique = sorted(int(v) for v in np.unique(arr.compressed()))
        preview = {
            "type": "raster",
            "unique_values": unique,
            "width": ds.width,
            "height": ds.height,
            "crs": str(ds.crs),
            "year_hint": find_year(filename),
            "sha256": sha256_of(path),
        }
    if len(unique) > 30:
        preview["warning"] = "唯一值超过 30，可能不是分类栅格"
    return preview


@transaction.atomic
def import_raster(path: Path, filename: str, class_code: int, year: int | None = None) -> tuple[DataVersion, ImportAudit, RasterTask]:
    version = DataVersion.objects.create(
        kind="raster",
        label=f"栅格 {filename}",
        manifest={"file": filename, "sha256": sha256_of(path), "class_code": class_code, "year": year},
    )
    task = RasterTask.objects.create(raster_file=str(path), year=year, class_code=class_code, status="running")
    try:
        regions = list(Region.objects.filter(level="county").order_by("code"))
        result = run_zonal_stats(path, regions, class_code=class_code)
        cells_by_county = {code: r["class_cells"] for code, r in result.items()}
        task.result_manifest = {"counties": len(cells_by_county), "cells_by_county": cells_by_county}
        task.status = "done"
        task.progress = 1.0
    except Exception as e:  # noqa: BLE001 — 任务失败落库供前端展示
        task.status = "failed"
        task.error = str(e)[:2000]
    task.finished_at = timezone.now()
    task.save()
    audit = ImportAudit.objects.create(version=version, report={"status": task.status, "counties": task.result_manifest.get("counties", 0)})
    return version, audit, task
```

并把文件顶部 import 增加：

```python
import numpy as np
from django.utils import timezone
```

- [ ] **Step 5: upload/confirm 视图与进度端点**

`apps/ingest/views.py` 中 `upload` 的 preview 分支改为：

```python
    if ftype == "panel":
        preview = build_panel_preview(target, f.name)
    elif ftype == "boundary":
        preview = build_boundary_preview(target)
    elif ftype == "raster":
        preview = build_raster_preview(target, f.name)
```

`confirm` 末尾返回错误分支前插入：

```python
    if ftype == "raster":
        class_code = request.data.get("class_code")
        year = request.data.get("year") or find_year(filename)
        version, audit, task = import_raster(path, filename, int(class_code), year=year)
        return Response({
            "version": DataVersionSerializer(version).data,
            "audit": audit.report,
            "task": RasterTaskSerializer(task).data,
        })
```

并在 views.py 顶部 import 增加：

```python
from apps.ingest.mappers import find_year
from apps.ingest.models import RasterTask
from apps.ingest.serializers import DataVersionSerializer, RasterTaskSerializer
from apps.ingest.services import (
    build_boundary_preview, build_panel_preview, build_raster_preview,
    import_boundary, import_panel, import_raster,
)
```

新增进度端点（views.py 末尾）：

```python
@api_view(["GET"])
def task_detail(request, task_id):
    task = RasterTask.objects.filter(pk=task_id).first()
    if task is None:
        return Response({"error": "任务不存在"}, status=status.HTTP_404_NOT_FOUND)
    return Response(RasterTaskSerializer(task).data)
```

`apps/ingest/urls.py` 增加：

```python
    path("tasks/<int:task_id>", views.task_detail, name="ingest-task-detail"),
```

- [ ] **Step 6: 跑测试确认通过**

Run: `python manage.py test apps.ingest -v 1`
Expected: 全部 PASS。

注意：栅格 zonal stats 依赖已入库的县级边界（使用顺序：先导边界，再导栅格）；全国级 GB 栅格的后台线程化执行与断点续跑在 Plan 2 数据采集阶段接入，本任务保持同步执行（合成小栅格演示）。

- [ ] **Step 7: Commit**

```bash
git add apps/ingest
git commit -m "feat: add raster import with per-county zonal stats"
```

---

### Task 9: 数据版本管理（激活/回滚/比对）

**Files:**
- Create: `apps/ingest/versions.py`
- Modify: `apps/ingest/views.py`, `apps/ingest/urls.py`
- Test: `apps/ingest/tests/test_versions.py`

- [ ] **Step 1: 写失败测试**

```python
from django.test import TestCase

from apps.ingest.models import DataVersion, PanelRecord, Region
from apps.ingest.versions import activate_version, diff_versions, rollback_version


class VersionTests(TestCase):
    def setUp(self):
        self.region = Region.objects.create(code="500101", name="万州区", level="county")
        self.v1 = DataVersion.objects.create(kind="panel", label="v1", status="active")
        PanelRecord.objects.create(version=self.v1, region=self.region, year=2020, gdp=100)
        self.v2 = DataVersion.objects.create(kind="panel", label="v2")
        PanelRecord.objects.create(version=self.v2, region=self.region, year=2020, gdp=200)

    def test_activate_switches_status(self):
        v = activate_version(self.v2.pk)
        self.assertEqual(v.pk, self.v2.pk)
        self.v1.refresh_from_db()
        self.v2.refresh_from_db()
        self.assertEqual(self.v1.status, "superseded")
        self.assertEqual(self.v2.status, "active")

    def test_rollback_returns_to_previous_active(self):
        activate_version(self.v2.pk)
        v = rollback_version()
        self.assertEqual(v.pk, self.v1.pk)

    def test_diff_versions_counts(self):
        d = diff_versions(self.v1.pk, self.v2.pk)
        self.assertEqual(d["v1_records"], 1)
        self.assertEqual(d["v2_records"], 1)

    def test_rollback_without_history_raises(self):
        with self.assertRaises(ValueError):
            rollback_version()
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_versions -v 1`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现 versions.py**

```python
"""数据版本管理：激活 / 回滚 / 比对。"""
from django.db import transaction
from django.utils import timezone

from apps.ingest.models import DataVersion, PanelRecord


@transaction.atomic
def activate_version(version_id: int) -> DataVersion:
    version = DataVersion.objects.filter(pk=version_id).first()
    if version is None:
        raise ValueError(f"版本不存在: {version_id}")
    DataVersion.objects.filter(kind=version.kind, status="active").exclude(pk=version.pk).update(status="superseded")
    version.status = "active"
    version.activated_at = timezone.now()
    version.save(update_fields=["status", "activated_at"])
    return version


@transaction.atomic
def rollback_version(kind: str = "panel") -> DataVersion:
    """回到指定 kind 下最近被取代的版本（Plan 1 仅面板启用）。"""
    previous = (
        DataVersion.objects.filter(kind=kind, status="superseded")
        .order_by("-activated_at")
        .first()
    )
    if previous is None:
        raise ValueError("没有可回滚的历史版本")
    return activate_version(previous.pk)


def diff_versions(version_a: int, version_b: int) -> dict:
    a = DataVersion.objects.get(pk=version_a)
    b = DataVersion.objects.get(pk=version_b)
    return {
        "v1_label": a.label,
        "v2_label": b.label,
        "v1_records": PanelRecord.objects.filter(version=a).count(),
        "v2_records": PanelRecord.objects.filter(version=b).count(),
    }
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python manage.py test apps.ingest.tests.test_versions -v 1`
Expected: PASS。

- [ ] **Step 5: 版本 API**

在 `apps/ingest/views.py` 追加：

```python
@api_view(["GET"])
def versions(request):
    qs = DataVersion.objects.all().order_by("-created_at")[:50]
    return Response(DataVersionSerializer(qs, many=True).data)


@api_view(["POST"])
def activate(request, version_id):
    try:
        version = activate_version(version_id)
    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_404_NOT_FOUND)
    return Response(DataVersionSerializer(version).data)


@api_view(["POST"])
def rollback(request):
    try:
        version = rollback_version()
    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(DataVersionSerializer(version).data)


@api_view(["POST"])
def diff(request):
    try:
        d = diff_versions(int(request.data["a"]), int(request.data["b"]))
    except (KeyError, ValueError, DataVersion.DoesNotExist):
        return Response({"error": "参数 a/b 必须是有效版本 id"}, status=status.HTTP_400_BAD_REQUEST)
    return Response(d)
```

views.py 顶部 import 增加：

```python
from apps.ingest.versions import activate_version, diff_versions, rollback_version
```

`apps/ingest/urls.py` 增加：

```python
    path("versions", views.versions, name="ingest-versions"),
    path("versions/<int:version_id>/activate", views.activate, name="ingest-version-activate"),
    path("versions/rollback", views.rollback, name="ingest-version-rollback"),
    path("versions/diff", views.diff, name="ingest-version-diff"),
```

- [ ] **Step 6: 跑全部测试并提交**

Run: `python manage.py test apps.ingest -v 1`
Expected: 全部 PASS。

```bash
git add apps/ingest
git commit -m "feat: add data version activate/rollback/diff"
```

---

### Task 10: 审计命令 + CLAUDE.md + CI + README

**Files:**
- Create: `apps/ingest/management/commands/audit.py`
- Create: `CLAUDE.md`
- Modify: `.github/workflows/`（更新测试 job）
- Modify: `README.md`（重写为全国系统）

- [ ] **Step 1: 写审计命令测试**

`apps/ingest/tests/test_audit_command.py`:

```python
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.ingest.models import DataVersion, PanelRecord, Region


class AuditCommandTests(TestCase):
    def setUp(self):
        self.region = Region.objects.create(code="500101", name="万州区", level="county")
        self.version = DataVersion.objects.create(kind="panel", label="v1", status="active")
        PanelRecord.objects.create(
            version=self.version, region=self.region, year=2020,
            gdp=100, primary=40, secondary=30, tertiary=30,  # 构成和 = 100 ✓
        )
        PanelRecord.objects.create(
            version=self.version, region=self.region, year=2021,
            gdp=100, primary=40, secondary=20, tertiary=20,  # 构成和 = 80 ✗
        )

    def test_audit_reports_composition_deviation(self):
        out = StringIO()
        call_command("audit", stdout=out)
        self.assertIn("构成和偏差", out.getvalue())
        self.assertIn("2021", out.getvalue())

    def test_audit_output_file(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            call_command("audit", output=tmp)
            md = Path(tmp) / "data-audit.md"
            self.assertTrue(md.exists())
            self.assertIn("构成和偏差", md.read_text(encoding="utf-8"))
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python manage.py test apps.ingest.tests.test_audit_command -v 1`
Expected: FAIL（命令不存在）。

- [ ] **Step 3: 实现 audit 命令**

`apps/ingest/management/commands/audit.py`:

```python
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db.models import F, Q

from apps.ingest.models import DataVersion, PanelRecord


def build_audit_report() -> dict:
    version = DataVersion.objects.filter(kind="panel", status="active").first()
    if version is None:
        return {"error": "没有激活的面板数据版本"}
    records = PanelRecord.objects.filter(version=version)
    issues = []

    for rec in records.iterator():
        vals = {k: rec.__dict__.get(k) for k in ("population_resident", "gdp", "secondary", "primary", "tertiary")}
        missing = [k for k, v in vals.items() if v is None]
        if missing:
            issues.append({"record": str(rec), "type": "缺值", "fields": missing})
        if rec.gdp and (rec.primary is not None or rec.secondary is not None or rec.tertiary is not None):
            comp = sum(v or 0 for v in (rec.primary, rec.secondary, rec.tertiary))
            if comp and abs(comp - rec.gdp) / rec.gdp > 0.05:
                issues.append({"record": str(rec), "type": "构成和偏差", "gdp": rec.gdp, "comp": comp})

    return {
        "version": version.label,
        "records": records.count(),
        "missing_records": len([i for i in issues if i["type"] == "缺值"]),
        "composition_issues": len([i for i in issues if i["type"] == "构成和偏差"]),
        "issues": issues[:100],
    }


class Command(BaseCommand):
    help = "生成当前激活面板版本的数据审计报告（控制台 + 可选输出目录）"

    def add_arguments(self, parser):
        parser.add_argument("--output", type=str, default="", help="输出目录，写入 JSON 与 Markdown")

    def handle(self, *args, **options):
        report = build_audit_report()
        lines = [
            "# 数据审计报告",
            "",
            f"- 版本: {report.get('version')}",
            f"- 记录数: {report.get('records')}",
            f"- 缺值记录: {report.get('missing_records')}",
            f"- 构成和偏差: {report.get('composition_issues')}",
        ]
        for i in report.get("issues", [])[:20]:
            lines.append(f"- {i['type']}: {i['record']} {i.get('gdp', '')} {i.get('comp', '')}")
        text = "\n".join(lines)
        self.stdout.write(text)
        if options["output"]:
            out = Path(options["output"])
            out.mkdir(parents=True, exist_ok=True)
            (out / "data-audit.md").write_text(text, encoding="utf-8")
            (out / "data-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
```

- [ ] **Step 4: 跑测试确认通过**

Run: `python manage.py test apps.ingest.tests.test_audit_command -v 1`
Expected: PASS。

- [ ] **Step 5: 写 CLAUDE.md**

```markdown
# 全国县级建设用地扩张与集约利用评价系统

## 项目结构

- Django 后端：config/（设置）、apps/api（DRF 路由）、apps/ingest（数据接入）、apps/analysis（计算分析，Plan 2）、apps/agent（AI 调度，Plan 3）
- 前端：frontend/（Vue 3 + TypeScript + Vite + Pinia + Element Plus）
- 旧重庆系统归档于 legacy/，只读参考，不要修改或依赖
- 设计文档：docs/superpowers/specs/2026-11-28-national-county-land-system-design.md

## AI 改码规则（必读）

1. 先读设计文档与对应测试，再动手；组件与函数保持 ≤200 行、单职责
2. 后端测试用 Django 测试框架（`python manage.py test apps.<app>`），测试文件放各 app 的 tests/ 目录
3. 前端全部类型化，禁止 `any`；组件放 components/ 按功能分组
4. 数据模型变更必须生成迁移并跑迁移
5. 每次改码后运行下方验证命令，全部通过才能提交
6. 提交信息用 Conventional Commits（feat/fix/refactor/test/docs）

## 验证命令清单

```bash
# 后端
python manage.py check
python manage.py test

# 前端（frontend/ 目录内）
npm run type-check
npm run build
npm run test

# 数据审计
python manage.py audit --output outputs/data-audit
```

## 关键约定

- 存储：SQLite 默认；几何存 GeoJSON 文本（Region.geom），不依赖 PostGIS
- 单位：人口=人，经济指标=万元，面积=km²
- 行政区代码 6 位字符串；level: province/city/county
- 数据版本：DataVersion.status 同一 kind 只有一个 active
- API 前缀 /api/v1/，OpenAPI schema 在 /api/v1/schema/
```

- [ ] **Step 6: 更新 CI 与 README**

`.github/workflows/`（替换旧 job 内容为）:

```yaml
name: tests

on:
  push:
  pull_request:

jobs:
  django:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.14"
      - run: pip install -r requirements.txt
      - run: python manage.py check
      - run: python manage.py test

  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 24
      - run: cd frontend && npm ci && npm run type-check && npm run build && npm run test
```

`README.md` 重写为：

```markdown
# 基于国土空间大数据的建设用地扩张时空格局与集约利用评价系统

全国县级尺度建设用地扩张测算与集约利用评价系统。支持统计面板、行政边界、分类栅格三类数据上传自动识别，提供扩张指标计算、熵权 TOPSIS 评价与 AI 大模型调度（后续计划实现）。

## 运行

```bash
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_indicators
python manage.py runserver
```

## 数据接入

- 上传统计面板（xlsx/csv）→ 字段映射预览 → 确认入库
- 上传边界（geojson/shp）→ 层级自动探测（支持 GCJ-02 反解）
- 上传分类栅格（tif）→ 逐县 zonal stats

## 文档

- 设计文档: docs/superpowers/specs/2026-11-28-national-county-land-system-design.md
- 数据审计: python manage.py audit --output outputs/data-audit
```

- [ ] **Step 7: 跑全部验证并提交**

Run: `python manage.py check && python manage.py test`
Expected: 全部 PASS。

```bash
git add -A
git commit -m "feat: add audit command, CLAUDE.md rules, CI and README"
```

---

### Task 11: Vue 脚手架 + 深空主题壳 + 上传向导最小页

**Files:**
- Create: `frontend/`（Vite + Vue3 + TS 脚手架，含 src/stores/、src/views/、src/router.ts、vite.config.ts 等）
- Test: `frontend/src/__tests__/app.spec.ts`

- [ ] **Step 1: 创建脚手架并安装依赖**

```bash
npm create vite@latest frontend -- --template vue-ts
cd frontend
npm install
npm install vue-router@4 pinia element-plus axios
npm install -D vitest @vue/test-utils jsdom
```

- [ ] **Step 2: 配置 vite 代理与构建输出**

`frontend/vite.config.ts` 覆盖为：

```typescript
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/media': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
})
```

`frontend/package.json` 的 scripts 增加：

```json
"type-check": "vue-tsc --noEmit",
"test": "vitest run"
```

并安装 `vue-tsc`：`npm install -D vue-tsc`。

- [ ] **Step 3: 深空全息主题 tokens**

`frontend/src/styles/theme.css`:

```css
:root {
  --holo-bg-0: #04070f;
  --holo-bg-1: #0a1428;
  --holo-primary: #00e5ff;
  --holo-secondary: #7c4dff;
  --holo-accent: #ffb300;
  --holo-text: #d7e8f5;
  --holo-text-dim: #6f8ba3;
  --holo-panel: rgba(10, 20, 40, 0.6);
  --holo-border: rgba(0, 229, 255, 0.2);
  --holo-radius: 12px;
}

html, body, #app {
  margin: 0;
  min-height: 100vh;
  background: linear-gradient(160deg, var(--holo-bg-0) 0%, var(--holo-bg-1) 100%);
  color: var(--holo-text);
  font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
}

.glass-panel {
  background: var(--holo-panel);
  backdrop-filter: blur(12px);
  border: 1px solid var(--holo-border);
  border-radius: var(--holo-radius);
  padding: 16px;
  position: relative;
  overflow: hidden;
}

.glass-panel::before {
  content: "";
  position: absolute;
  inset: 0;
  background: repeating-linear-gradient(
    0deg,
    rgba(255, 255, 255, 0.015) 0px,
    rgba(255, 255, 255, 0.015) 1px,
    transparent 1px,
    transparent 4px
  );
  pointer-events: none;
}

.holo-glow {
  box-shadow: 0 0 12px rgba(0, 229, 255, 0.25);
}
```

`frontend/src/main.ts`:

```typescript
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import App from './App.vue'
import router from './router'
import './styles/theme.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(ElementPlus)
app.mount('#app')

document.documentElement.classList.add('dark')
```

- [ ] **Step 4: AppShell 与路由**

`frontend/src/router.ts`:

```typescript
import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: () => import('./views/Home.vue') },
    { path: '/data', component: () => import('./views/DataCenter.vue') },
    { path: '/map', component: () => import('./views/MapPlaceholder.vue') },
    { path: '/analysis', component: () => import('./views/AnalysisPlaceholder.vue') },
    { path: '/assistant', component: () => import('./views/AssistantPlaceholder.vue') },
  ],
})

export default router
```

`frontend/src/App.vue`:

```vue
<template>
  <div class="app-shell">
    <header class="top-bar glass-panel">
      <h1 class="brand">国土空间数据智能系统</h1>
      <nav>
        <RouterLink to="/">指挥中心</RouterLink>
        <RouterLink to="/map">三维专题地图</RouterLink>
        <RouterLink to="/analysis">数据分析室</RouterLink>
        <RouterLink to="/assistant">AI 工作台</RouterLink>
        <RouterLink to="/data">数据接入中心</RouterLink>
      </nav>
    </header>
    <main class="content">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app-shell { min-height: 100vh; display: flex; flex-direction: column; }
.top-bar {
  display: flex; align-items: center; gap: 24px;
  margin: 12px; padding: 12px 20px;
}
.brand {
  font-size: 18px; margin: 0;
  color: var(--holo-primary);
  text-shadow: 0 0 12px rgba(0, 229, 255, 0.6);
  letter-spacing: 2px;
}
nav { display: flex; gap: 16px; }
nav a {
  color: var(--holo-text-dim); text-decoration: none; font-size: 14px;
  padding: 4px 10px; border-radius: 6px;
}
nav a.router-link-active {
  color: var(--holo-primary);
  background: rgba(0, 229, 255, 0.08);
  box-shadow: 0 0 8px rgba(0, 229, 255, 0.2);
}
.content { flex: 1; padding: 0 12px 12px; }
</style>
```

占位页 `frontend/src/views/MapPlaceholder.vue` 等三个（内容相同模式，以 MapPlaceholder 为例）：

```vue
<template>
  <div class="glass-panel" style="min-height: 400px">
    <h2>三维专题地图</h2>
    <p style="color: var(--holo-text-dim)">将在 Plan 4 实现（CesiumJS 三维星球 + 县级专题图）</p>
  </div>
</template>
```

`frontend/src/views/Home.vue`:

```vue
<template>
  <div class="glass-panel" style="min-height: 400px">
    <h2>指挥中心</h2>
    <p style="color: var(--holo-text-dim)">KPI 面板与三维地球将在 Plan 4 实现</p>
  </div>
</template>
```

- [ ] **Step 5: 上传向导最小页 DataCenter.vue**

```vue
<template>
  <div class="glass-panel">
    <h2>数据接入中心</h2>

    <el-upload
      drag
      :auto-upload="false"
      :on-change="onFileChange"
      :limit="1"
      accept=".xlsx,.xls,.csv,.geojson,.json,.shp,.tif,.tiff"
    >
      <div>拖入文件或点击选择（面板 / 边界 / 栅格）</div>
    </el-upload>

    <p v-if="detectError" style="color: var(--holo-accent)">{{ detectError }}</p>

    <template v-if="preview">
      <h3>识别结果：{{ typeLabel }}<template v-if="preview.year_hint">（{{ preview.year_hint }} 年）</template></h3>

      <el-table v-if="preview.mapping" :data="sampleRows" size="small" max-height="280">
        <el-table-column v-for="(name, key) in mappingLabels" :key="key" :prop="key" :label="name" />
      </el-table>

      <p v-for="(issue, i) in preview.issues?.slice(0, 5)" :key="i" style="color: var(--holo-accent); font-size: 12px">
        第 {{ issue.row + 1 }} 行：{{ issue.message }}
      </p>

      <el-input-number v-if="preview.type === 'raster'" v-model="classCode" :min="1" :max="30" />
      <el-switch v-if="preview.type === 'boundary'" v-model="gcj02" active-text="GCJ-02 坐标" />

      <div style="margin-top: 12px; display: flex; gap: 8px">
        <el-button type="primary" @click="confirmImport">确认入库</el-button>
        <el-button @click="reset">重新选择</el-button>
      </div>
    </template>

    <h3 v-if="versions.length">数据版本</h3>
    <el-table :data="versions" size="small" v-if="versions.length">
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="kind" label="类型" width="90" />
      <el-table-column prop="label" label="标签" />
      <el-table-column prop="status" label="状态" width="100" />
      <el-table-column label="操作" width="140">
        <template #default="{ row }">
          <el-button v-if="row.status !== 'active'" size="small" @click="activate(row.id)">激活</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'

interface Preview {
  type: string
  mapping?: Record<string, number>
  sample_rows?: Array<Record<string, unknown>>
  issues?: Array<{ row: number; message: string }>
  year_hint?: number | null
  unique_values?: number[]
  counts?: Record<string, number>
  error?: string
}

const preview = ref<Preview | null>(null)
const detectError = ref('')
const versions = ref<Array<Record<string, unknown>>>([])
const classCode = ref(8)
const gcj02 = ref(false)
const uploadId = ref('')

const typeLabels: Record<string, string> = { panel: '统计面板', boundary: '行政边界', raster: '分类栅格' }
const typeLabel = computed(() => typeLabels[preview.value?.type ?? ''] ?? preview.value?.type ?? '')

const mappingLabels = computed(() => {
  const m = preview.value?.mapping ?? {}
  const labels: Record<string, string> = {}
  for (const [key, col] of Object.entries(m)) {
    labels[key] = `${key}（列${(col as number) + 1}）`
  }
  return labels
})

const sampleRows = computed(() => preview.value?.sample_rows ?? [])

async function onFileChange(uploadFile: { raw?: File }) {
  if (!uploadFile.raw) return
  detectError.value = ''
  preview.value = null
  const form = new FormData()
  form.append('file', uploadFile.raw)
  try {
    const { data } = await axios.post('/api/v1/ingest/upload', form)
    uploadId.value = data.upload_id
    if (data.preview?.error) {
      detectError.value = data.preview.error
      return
    }
    preview.value = data.preview
  } catch (e) {
    detectError.value = '上传失败：' + String(e)
  }
}

async function confirmImport() {
  try {
    const { data } = await axios.post('/api/v1/ingest/confirm', {
      upload_id: uploadId.value,
      quality: 'S',
      class_code: classCode.value,
      gcj02: gcj02.value,
    })
    alert(`入库完成：${JSON.stringify(data.audit ?? data)}`)
    reset()
    loadVersions()
  } catch (e) {
    alert('入库失败：' + String(e))
  }
}

async function activate(id: number) {
  await axios.post(`/api/v1/ingest/versions/${id}/activate`)
  loadVersions()
}

async function loadVersions() {
  const { data } = await axios.get('/api/v1/ingest/versions')
  versions.value = data
}

function reset() {
  preview.value = null
  uploadId.value = ''
}

onMounted(loadVersions)
</script>
```

- [ ] **Step 6: 写最小组件测试**

`frontend/src/__tests__/app.spec.ts`:

```typescript
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import App from '../App.vue'

describe('App shell', () => {
  it('renders five nav links', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: { template: '<div />' } }],
    })
    const wrapper = mount(App, { global: { plugins: [createPinia(), router] } })
    await router.isReady()
    expect(wrapper.text()).toContain('指挥中心')
    expect(wrapper.text()).toContain('三维专题地图')
    expect(wrapper.text()).toContain('数据分析室')
    expect(wrapper.text()).toContain('AI 工作台')
    expect(wrapper.text()).toContain('数据接入中心')
  })
})
```

- [ ] **Step 7: 跑前端验证**

Run: `cd frontend && npm run type-check && npm run test && npm run build`
Expected: 全部通过，dist/ 生成。

- [ ] **Step 8: 端到端冒烟（后端运行中手动验证）**

Run: `python manage.py runserver 8000`（另开终端），`cd frontend && npm run dev`，浏览器访问 `http://localhost:5173/data`，上传一个 xlsx 面板，确认映射预览与入库流程可用。

- [ ] **Step 9: Commit**

```bash
git add -A
git commit -m "feat: add Vue scaffold with holo theme and upload wizard"
```

---

## Plan 1 完成标准（里程碑 1）

- `python manage.py check && python manage.py test` 全绿
- `cd frontend && npm run type-check && npm run build && npm run test` 全绿
- 浏览器可完成：上传三类文件 → 探测 → 映射预览 → 确认入库 → 版本列表 → 审计命令出报告
- CLAUDE.md 存在且包含验证命令清单

## 后续计划

- **Plan 2 计算分析层**（apps/analysis）：扩张指标、转移矩阵、熵权 TOPSIS、分组对比、报告生成
- **Plan 3 AI 调度层**（apps/agent）：LLM 网关、工具层、沙箱层、审计
- **Plan 4 前端五页**：Cesium 三维星球专题图、数据分析室、AI 工作台、指挥中心完整版
