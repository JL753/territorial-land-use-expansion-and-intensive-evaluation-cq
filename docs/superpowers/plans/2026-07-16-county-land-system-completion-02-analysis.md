# 等积栅格、县域评价、复算与结果 API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用不可变资料快照生成多期变化、集约评价与关联结果，同一个运行能供地图、表格、报告及 AI 查询和复算。

**Architecture:** 纯计算步骤先用手算夹具验证；服务层把边界/各期栅格转入同一网格，工作进程按窗口写检查点并汇总；计算结果用带方法和输入标识的 Parquet/GeoJSON 及 SQLite 目录发布。

**Tech Stack:** Django / SQLite / Rasterio / NumPy / PyProj / Shapely / PyArrow / DuckDB。

---

[总计划](2026-07-16-county-land-system-completion.md) · [依赖：A1–A8](2026-07-16-county-land-system-completion-01-library.md) · [续建设计 §3](../specs/2026-07-16-county-land-library-and-completion-design.md)

## 文件边界与对外接口

`apps/analysis/grid.py` 和 `coverage.py` 只协调读栅格的窗口与县索引；`transitions.py`、`expansion.py`、`topsis.py`、`statistics.py` 是可手测的数值模块；`datasets.py` 组织输入，`runs.py` 和 `jobs.py` 固定/调度输入，`artifacts.py` 和 `provenance.py` 管输出与查证。视图只校验、投影和下载。用 A4 的 `snapshot_id` 读所选资料，禁止计算代码拿当前库指针推断历史输入。

| 路由（前缀 `/api/v1`） | 数据约定 |
|---|---|
| `GET /regions`、`GET /observations`、`GET /indicators` | regions 可指定 `snapshot_id,boundary_edition_id,level,parent,page`，返 `{type:"FeatureCollection",features,count,next}`（每个 feature 的 properties 有 `region_code,name,level,parent_code`）；observations 按 `snapshot_id,boundary_edition_id,year,region_code,indicator,page` 查事实和证据；indicators 含 `key,label,unit,definition_digest`。未指定快照只在查询入口解释为当前。导入只有县级几何时，提示不可用的省/市几何，按省元数据选择其县范围；不伪造层级面或一次加载全国县几何。 |
| `GET /analysis/templates`、`GET/POST /analysis/schemes`、`GET /analysis/availability` | 返回允许的三个种类和参数；方案 `{name,kind,parameters}` 可保存及重用；availability 接 `snapshot_id`，给出真实可用年份、版本、产品及缺件原因。分组集使用同一资料来源规则，接口 `GET/POST /analysis/group-sets`，创建必须给成员范围及来源。 |
| `POST /analysis/runs`、`GET /analysis/runs`、`GET /analysis/runs/{run_id}` | 创建 `{kind,snapshot_id,parameters,request_id}` → 202 `{run_id,job_id}`；列表按 `kind,snapshot_id,page`；详情含 `kind,title,method_version,snapshot_id,job_id,status,parameters,available_years,metrics,quality,artifacts,freshness`。`freshness` 未完成时为 null，成功后为 `{status:"same"或"recompute"或"incomparable",reason}`，比较对象是响应时的活动快照。 |
| `POST /analysis/runs/{run_id}/rerun` | 请求 `{snapshot_id,request_id,replacement_runs?}`；原快照必须沿用原参数和原方法，方法不可用报 `method_unavailable`。新快照须经预检；集约和关联需提供兼容的新 `area_run_id` 或 `expansion_run_id,intensive_run_id`（放在 `replacement_runs` 中），否则报 `dependencies_required` 并列缺件。创建新运行而不改历史。 |
| `GET /analysis/runs/{run_id}/rows`、`GET /analysis/runs/{run_id}/charts`、`GET /analysis/runs/{run_id}/evidence` | rows 按 `year,metric,region_code,page`，返 `{count,results}`，项至少 `{region_code,year,start_year,metric,value,unit,evidence_key}`；charts 按 `region_code` 返有类型的可用序列、转移、排行、敏感性/散点；evidence 接 `evidence_key`，返回运行、输入快照、转换和原件定位。`year` 为变化期间末年，`start_year` 为空表示单年指标。 |
| `GET /analysis/runs/{run_id}/export/{format}` | `format=csv|geojson|report`。由运行 ID 取登记产物，401/403 私有，非已完成运行返回 409。报告 Markdown 自带版本、口径、缺测和统计解释；图表及地图 PNG 由 C3/C4 基于同运行渲染。 |

### B1：共同网格、县归属、覆盖与单期面积

**Files:** 新建 `apps/analysis/apps.py`、`apps/analysis/grid.py`、`apps/analysis/coverage.py`、`apps/analysis/tests/test_grid.py`、`apps/analysis/tests/fixtures.py`；修改 `config/settings.py` 注册 `analysis`；参照 A6 的 `BoundaryEdition`、`RasterScene` 和证据字段。

- [ ] **RED.** 先用不落盘的已对齐像元和小临时 GeoTIFF 做对照。验证同网格固定原点、合法类别 0、nodata 和县外掩膜，断言给出的 `grid` 使用米而不是经纬度。`python manage.py test apps.analysis.tests.test_grid` 应因函数缺失失败。

```python
from unittest import TestCase
from apps.analysis.grid import aligned_grid


class AlignedGridTests(TestCase):
    def test_origin_is_aligned_in_metres(self):
        grid = aligned_grid((2.0, -7.0, 89.0, 80.0))
        self.assertEqual((grid.width, grid.height), (3, 4))
        self.assertEqual((grid.transform.c, grid.transform.f), (0.0, 90.0))
        self.assertEqual(grid.pixel_area_km2, 0.0009)
        self.assertEqual(grid.crs, "EPSG:6933")
```

- [ ] **GREEN.** CLCD 的经纬度输入先验证 CRS，投影到 EPSG:6933。网格沿固定 CRS 原点对齐 30 米，覆盖所选县域；统一 transform、extent、像元中心、分辨率和 resampling 进入运行输入。区域数据在 get 前已固定边界版，`STRtree` 找窗口候选并光栅化县码整数索引，0 留给县外。县之间面积重叠为错误，共边不拒绝。`read_aligned(scene, grid, window)` 通过 Rasterio 将分类和有效覆盖用最近邻读入指定窗口，内部 `-1` 表示无效，原分类 0 正常；边界或源数据外填无效，不读整幅。`iter_windows` 分二维块（默认 512×512，测试缩到 2×2），记录核心区域和待 B2 用的一像元边带。对无效/缺 CRS 或未知类别报清楚，瓦片覆盖重叠不能按打开顺序择值。

```python
from dataclasses import dataclass
from math import ceil, floor, isfinite
from rasterio.transform import Affine, from_origin


@dataclass(frozen=True)
class GridSpec:
    transform: Affine
    width: int
    height: int
    crs: str = "EPSG:6933"
    pixel_area_km2: float = 0.0009


def aligned_grid(bounds: tuple[float, float, float, float]) -> GridSpec:
    west, south, east, north = bounds
    if not all(isfinite(v) for v in bounds) or west >= east or south >= north:
        raise ValueError("invalid equal-area extent")
    x0, x1 = floor(west / 30), ceil(east / 30)
    y0, y1 = floor(south / 30), ceil(north / 30)
    return GridSpec(from_origin(x0 * 30, y1 * 30, 30, 30), x1 - x0, y1 - y0)
```

  每县每年统计类别像元、可用分母、县面积（等积几何、不是包围盒）、覆盖率。有效比例分母为县内归属像元计数，两期变化的分子为共同有效区计数，而强度分母仍使用规定的等积行政区面积。无有效像元的县报告缺测而不是 0 km²；有效覆盖内确认没有目标类才是 0。模板 `minimum_coverage` 默认 1.0、允许在 `(0,1]` 内显式选择；阈值及排除原因随运行保存。若接受部分覆盖，图表和导出标示「仅共同覆盖区」，不能当整县。固定缓存键为 `boundary_edition_id + window spec fingerprint + scene id`，不可仅按原文件名或年份。
- [ ] **Verify.** `python manage.py test apps.analysis.tests.test_grid apps.library.tests.test_geospatial_inputs`。用 2×2 原分类 `[[0,8],[1,-1]]`、县域全覆盖的小图核对 3 个有效像元、目标面积 0.0009 km²；分两窗所得计数和一次小窗一致。额外验证投影转化后对齐、合法的多分幅、边界跨块和无数据。

### B2：共同有效像元、转移、三态邻接与重心

**Files:** 新建 `apps/analysis/transitions.py`、`apps/analysis/expansion.py`、`apps/analysis/tests/test_expansion.py`、`apps/analysis/tests/test_window_resume.py`；复用 `apps/jobs/worker.py` 与 `JobCheckpoint` 接口。

- [ ] **RED.** 手算 `[[8,1,1],[8,1,1],[1,1,8]] → [[8,8,1],[1,1,8],[1,1,8]]`（同一县）。期初 3、期末 4、新增 2、减少 1、净增 1、`8→8=2, 8→1=1, 1→8=2, 1→1=4`；5 年年均强度 `100/45`%，净增 0.0009 km²。补朝北和向东的重心方位、期初零 CAGR、存在 nodata 的共同掩膜。再运行 `python manage.py test apps.analysis.tests.test_expansion apps.analysis.tests.test_window_resume`，先因无实现失败。

```python
from unittest import TestCase
import numpy as np
from apps.analysis.transitions import pair_counts


class PairCountsTests(TestCase):
    def test_net_and_matrix_conserve_on_common_pixels(self):
        early = np.array([[8, 1, 1], [8, 1, 1], [1, 1, 8]])
        late = np.array([[8, 8, 1], [1, 1, 8], [1, 1, 8]])
        result = pair_counts(early, late, 8)
        self.assertEqual((result.start, result.end, result.gain, result.loss), (3, 4, 2, 1))
        self.assertEqual(result.transitions, {(8, 8): 2, (8, 1): 1, (1, 8): 2, (1, 1): 4})
        self.assertEqual(pair_counts(np.array([8, -1]), np.array([-1, 8]), 8).valid, 0)
```

- [ ] **GREEN.** 窗内按县的共同有效核心像元算矩阵；保留单期和共同区两套面积标签。两期增/减/净增是矩阵计数乘像元面积，初末均采用共同区；Intensity 分母是等积县面积×年差；CAGR 初期 0 返回 null。重心以共同区目标类中心坐标和/计数求出，零像元无重心；位移用等积网格距离和网格北方位，不冒充地面大地线精确值。

```python
from collections import Counter
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class PairCounts:
    valid: int
    start: int
    end: int
    gain: int
    loss: int
    transitions: dict[tuple[int, int], int]


def pair_counts(early: np.ndarray, late: np.ndarray, built_class: int) -> PairCounts:
    if early.shape != late.shape:
        raise ValueError("incompatible common grid")
    valid = (early >= 0) & (late >= 0)
    a, b = early[valid], late[valid]
    old, new = a == built_class, b == built_class
    moves = Counter((int(x), int(y)) for x, y in zip(a, b, strict=True))
    return PairCounts(int(a.size), int(old.sum()), int(new.sum()),
                      int((~old & new).sum()), int((old & ~new).sum()), dict(moves))


def adjacency(early_halo: np.ndarray, gained: np.ndarray, built_class: int) -> tuple[int, int, int]:
    rows, cols = gained.shape
    if early_halo.shape != (rows + 2, cols + 2):
        raise ValueError("one-cell halo is required")
    neighbours = np.stack((early_halo[:-2, 1:-1], early_halo[2:, 1:-1],
                           early_halo[1:-1, :-2], early_halo[1:-1, 2:]))
    touches = np.any(neighbours == built_class, axis=0)
    missing = np.any(neighbours < 0, axis=0)
    return (int((gained & touches).sum()), int((gained & ~touches & ~missing).sum()),
            int((gained & ~touches & missing).sum()))
```

  三态顺序为「存在有效期初邻居 → 邻接；否则且有缺测 → 未知；否则 → 非邻接」。邻居是空间邻居，可跨分析窗/县界，不用县归属掩去真实可用源；窗口边缘以真实边带，超出源范围为未知。只计核心新增，三态和等于新增。窗口产物保存 `(run,interval,grid fingerprint,window index)`、县 ID、计数、中心坐标和；按稳定顺序聚合并校验矩阵行列守恒。任务失租时不发布，续跑从已保存窗口读取不可变结果，不按检查点增量再给上次和加一遍。先实现上述确定性核，再优化 Counter 为窗口内向量化计数；同套测试不变。
- [ ] **Verify.** 运行 `python manage.py test apps.analysis.tests.test_expansion apps.analysis.tests.test_window_resume`。跨窗一个新增只计一次；邻域一格已知建设用地优先于缺测；完整无邻为非邻接；一无邻且缺测为未知。中断后复跑与不中断的计数、有效覆盖和位移在规定精度下相同。

### B3：共同样本评价、权重敏感性和分组/关联

**Files:** 新建 `apps/analysis/topsis.py`、`apps/analysis/statistics.py`、`apps/analysis/datasets.py`、`apps/analysis/tests/test_topsis.py`、`apps/analysis/tests/test_statistics.py`。

- [ ] **RED.** 测跨县×年池化，而非各年各自标准化；同年排序、常数列删除、缺用记录标不入样本、正好 66 个三维组合及二维实际组合；Spearman 对反序列 `-1`，常量或不足三对返回 null。`python manage.py test apps.analysis.tests.test_topsis apps.analysis.tests.test_statistics` 初始无实现。

```python
from unittest import TestCase
import numpy as np
from apps.analysis.topsis import simplex_weights, topsis


class TopsisTests(TestCase):
    def test_fit_is_pooled_over_samples_and_excludes_constant(self):
        scores = topsis(np.array([[1.0, 1.0, 7.0], [2.0, 3.0, 7.0], [3.0, 5.0, 7.0]]))
        self.assertEqual(scores.kept, (0, 1))
        self.assertAlmostEqual(sum(scores.weights), 1.0)
        self.assertAlmostEqual(scores.values[0], 0.0)
        self.assertAlmostEqual(scores.values[-1], 1.0)
        self.assertEqual(len(tuple(simplex_weights(3))), 66)
        self.assertEqual(len(tuple(simplex_weights(2))), 11)
```

- [ ] **GREEN.** `datasets.py` 在固定快照、匹配区划和年份取常住人口、GDP、二产与已对齐的单期面积，按值/面积算指标。行政区全量统计面板只能用县内完整覆盖的单期目标类面积作分母，不把部分覆盖或两期共同区面积当成整县面积；零或缺面积均排除并记录。整列缺失可排除，记录缺列说明，行级缺失不补零。金额单位一致不代表价格可比，必须声明口径；同一 run 只选相容定义。跨期可比报告默认用同一组通过质检的县，记录每一项 exclusion。常量列剔除再取 pooled 矩阵，不按年重算权重或理想点。按年份做并列排名，实际得分相同同名次并按区划代码稳定显示。等权和扫描只改变同一归一矩阵的权重，不混入另一样本。

```python
from dataclasses import dataclass
from collections.abc import Iterator, Sequence
import numpy as np


@dataclass(frozen=True)
class TopsisScores:
    kept: tuple[int, ...]
    weights: tuple[float, ...]
    values: tuple[float, ...]
    minima: tuple[float, ...]
    maxima: tuple[float, ...]


def simplex_weights(size: int, remaining: int = 10) -> Iterator[tuple[int, ...]]:
    if size < 1 or remaining < 0:
        raise ValueError("invalid weight grid")
    if size == 1:
        yield (remaining,)
    else:
        for first in range(remaining + 1):
            for rest in simplex_weights(size - 1, remaining - first):
                yield (first, *rest)


def topsis(values: np.ndarray, mode: str = "entropy", custom: Sequence[float] | None = None) -> TopsisScores:
    m = np.asarray(values, dtype=np.float64)
    if m.ndim != 2 or m.shape[0] < 2 or m.shape[1] < 1 or not np.isfinite(m).all():
        raise ValueError("not enough comparable finite samples")
    active = np.flatnonzero(np.ptp(m, axis=0) > 0.0)
    if not active.size:
        raise ValueError("all indicators are constant")
    x = m[:, active]
    low, high = x.min(axis=0), x.max(axis=0)
    z = (x - low) / (high - low)
    if mode == "entropy":
        p = z / z.sum(axis=0)
        logp = np.zeros_like(p)
        np.log(p, out=logp, where=p > 0)
        weights = np.maximum(0.0, 1 + (p * logp).sum(axis=0) / np.log(m.shape[0]))
    elif mode == "equal":
        weights = np.ones(active.size)
    elif mode == "custom" and custom is not None:
        weights = np.asarray(custom, dtype=np.float64)
    else:
        raise ValueError("unknown weight mode")
    if weights.shape != (active.size,) or not np.isfinite(weights).all() or (weights < 0).any() or weights.sum() <= 0:
        raise ValueError("invalid weights")
    weights = weights / weights.sum()
    v = z * weights
    plus = np.linalg.norm(v - v.max(axis=0), axis=1)
    minus = np.linalg.norm(v - v.min(axis=0), axis=1)
    if ((plus + minus) <= 0).any():
        raise ValueError("ideal points coincide")
    return TopsisScores(tuple(int(i) for i in active), tuple(map(float, weights)),
                        tuple(map(float, minus / (plus + minus))), tuple(map(float, low)), tuple(map(float, high)))
```

  `statistics.py`: 分组按固定的版+成员表做县级等权均值、有效数、覆盖率；提供省级和经核实的四大板块字典，城市群由带来源的成员表登记，可重叠但不重复计入一个组；缺可靠成员表显示无分组资料。相关以同一批可比县的扩张强度和期末得分为对，缺测剔除，按平均并列秩求 Pearson，常量/不足返回 null+原因，注明描述性不因果。权重扫描遍历 `simplex_weights` 并用各分量除以 10；结果记录纳入样本、归一参数和各县名次变化范围。
- [ ] **Verify.** `python manage.py test apps.analysis.tests.test_topsis apps.analysis.tests.test_statistics`。样本复算比较 id、权重和、输入限制、所有分数在 [0,1]、敏感性维数与样本变化解释；测试相同现象在单年和池化时不误为同一尺度。

### B4：保存研究方案、固定运行并接入任务与数据查询

**Files:** 新建 `apps/analysis/models.py`、`apps/analysis/parameters.py`、`apps/analysis/runs.py`、`apps/analysis/jobs.py`、`apps/analysis/read_views.py`、`apps/analysis/run_views.py`、`apps/analysis/serializers.py`、`apps/analysis/urls.py`、`apps/analysis/tests/test_run_api.py`；修改 `apps/api/urls.py`、`apps/jobs/worker.py`；生成 `apps/analysis/migrations/0001_initial.py`。

- [ ] **RED：创建任务固定输入。** 用 A7 的登录和导入测试助手建两个年份，`POST /analysis/runs` 固定快照后再切换活动指针，处理任务仍用原数据。重复 `request_id` 返回同一 ID，更改请求体但复用 ID 返回 409；缺一年的扩张任务 400、有权限而未完成的下载 409。`python manage.py test apps.analysis.tests.test_run_api` 先缺路由或错误状态。
- [ ] **GREEN.** `AnalysisScheme` 只存经校验的允许参数；`GroupSet` 保存版本、来源与成员表。`AnalysisRun` 保存 `kind,title,snapshot,method_version,parameters,dependency_digest,owner,request_id,request_digest,job,available_years,quality,artifact_refs`，`(owner,request_id)` 唯一。输入校验：`expansion` 的 `boundary_edition_id, region_codes, years, product, legend_digest, minimum_coverage` 至少两个年份，按相邻选中年份计算转移并记录末年；单期库存仍用单期可用区。`intensive` 固定 `boundary_edition_id,region_codes,years,area_run_id,indicators,weight_mode,group_set_id`，面积来源运行必须同资料与区划；`association` 使用同快照、兼容范围和年期的 `expansion_run_id,intensive_run_id,year,group_set_id`。`region_codes=[]` 明示所选层级全部县（依赖包含成员集合），不偷偷用别的区划的数据拼接。`request_digest` 从规范化请求及其操作目标（创建或重跑的原 `run_id`）求得；先查同账号已登记请求，再解析动态资料和方法。重放不因当前版本、默认方法或可用样本变更而失效。

```python
from uuid import UUID
from django.db import transaction
from apps.analysis.models import AnalysisRun
from apps.jobs.models import Job


class RunRequestConflict(Exception):
    pass


def check_replay(run: AnalysisRun, request_digest: str) -> AnalysisRun:
    if run.request_digest != request_digest:
        raise RunRequestConflict("request_id reused with different inputs")
    return run


@transaction.atomic
def enqueue_run(*, owner, snapshot, kind: str, title: str, method_version: str,
                parameters: dict, dependency_digest: str,
                request_id: UUID, request_digest: str) -> AnalysisRun:
    run, created = AnalysisRun.objects.get_or_create(
        owner=owner, request_id=request_id,
        defaults={"snapshot": snapshot, "kind": kind, "title": title, "method_version": method_version,
                  "parameters": parameters, "dependency_digest": dependency_digest,
                  "request_digest": request_digest},
    )
    if not created:
        return check_replay(run, request_digest)
    run.job = Job.objects.create(owner=owner, kind=f"analysis.{kind}", payload={"run_id": run.pk})
    run.save(update_fields=["job"])
    return run
```

  视图先用 `check_replay` 处理已有请求，变更请求摘要时返回 409；首次请求才调用 `validate_parameters(kind, parameters, snapshot)` 预检资产、时期、合法指标、范围及阻断原因。用 kind 显式注册 `analysis.expansion|analysis.intensive|analysis.association`；`run_job_worker` 根据运行 ID 取固定方法，更新 `check_inputs/compute/publish` 三阶段真实状态。实现本节路由表中的 `/regions`、`/observations`、`/indicators`，结合归档县 ID 和字典，默认分页且认证，不为旧 `Region.geom` 构造另一套写接口。未指定的图层级别、指标和版本按明确业务错误返回，不回退到别的运行。`/analysis/runs/{run_id}` 的标题由模板名和范围/年份构造，显示期或空态，仅成功的运行有结果。
- [ ] **Verify.** `python manage.py makemigrations analysis && python manage.py test apps.analysis.tests.test_run_api apps.jobs`。在测试调用实际后台处理，验证失败动作留说明且旧结果可访问、同 ID 重放不重算、没有可分析年份时可查资料但不造结果。

### B5：发布结果、版本影响、证据与导出

**Files:** 新建 `apps/analysis/artifacts.py`、`apps/analysis/provenance.py`、`apps/analysis/report.py`、`apps/analysis/result_views.py`、`apps/analysis/tests/test_artifacts.py`、`apps/analysis/tests/test_reproduce.py`；修改 `apps/analysis/urls.py`、`apps/analysis/serializers.py`、`apps/analysis/jobs.py`、`apps/analysis/run_views.py`。

- [ ] **RED.** 保存一次使用 2015→2020 的运行，再追加 2022（只影响跨 2022 的分析），验证原证据可查且数值不变；追加被评价成员或共同指标时旧评估标可重算，不能仅更新一县得分；缺历史边界或方法标不可复算。匿名 CSV、原件下载失败。`python manage.py test apps.analysis.tests.test_artifacts apps.analysis.tests.test_reproduce`，预期目前无证据/导出链。
- [ ] **GREEN：输出合同。** Parquet 采用明确 schema（`region_code:string, year:int32, start_year:nullable int32, metric:string, value:nullable float64, unit:string, evidence_key:string`），文件路径只从私有不可变资产摘要解析。用参数化 DuckDB 读**服务端已登记**文件，不将客户端字符串拼接为 SQL 或路径；预留排序键和分页上限。Report 用同一行集汇总、列出覆盖/单位、方法与分组来源；Markdown/CSV/GeoJSON 以身份校验后下载并 `no-store`。CSV 对来自上传的字符串做公式防护，数值列保留真实负号，使导出与表格一致。

```python
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Impact:
    status: Literal["same", "recompute", "incomparable"]
    reason: str


def classify_impact(old_digest: str, new_digest: str | None, comparable: bool) -> Impact:
    if not comparable or new_digest is None:
        return Impact("incomparable", "所选资料在新快照中无法按同一口径比较")
    if old_digest == new_digest:
        return Impact("same", "此运行实际使用的输入一致")
    return Impact("recompute", "相关的观察、范围或证据改变，可创建新的运行")
```

  `dependency_digest` 取可比较的实际筛选范围、年度、定义、边界/栅格和 panel choice（包括参与集成员，不仅是旧行），新快照按相同定义重作依赖。如果不能证明一致，绝不标当前。`evidence_key` 在所选 run 范围内指向 `(asset_sha256,location,conversion,source_snapshot)` 的列表；空间结果链接栅格产品、类别、覆盖、匹配的边界要素/网格和窗口汇总，综合分链接评价输入、权重、剔除和组件结果。输出失败不更新 run 的可用产物状态。实现本节的 rows/charts/evidence/export 契约、freshness 及 rerun；方法注册表按 `(kind, method_version)` 查，历史不可运行说明 `method_unavailable`，不能套新版公式。重跑写新记录，旧快照和摘要内容不更改。
- [ ] **Verify.** `python manage.py test apps.analysis apps.library`。将同方法同快照同参数的计数和整数比较为完全一致，浮点用方法容差（比率/得分绝对误差 ≤1e-12）并记录一致性；显示、API、Parquet、CSV 用同一证据和单位。用新年数据确认新旧结果可以并列查看，跑 `python manage.py check` 且不得有未生成迁移。通过后冻结 UI 所用端点字段再接 C1。
