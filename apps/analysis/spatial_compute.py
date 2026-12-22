"""Orchestrate the B1/B2 kernels on pinned raster scenes one interval at a time."""
from typing import Any

from collections import defaultdict

import rasterio
from rasterio.errors import RasterioError

from apps.analysis.checkpoints import merge_windows
from apps.analysis.contracts import AnalysisProblem
from apps.analysis.coverage import CountyIndex, count_period, merge_period_counts
from apps.analysis.expansion import CountyTally, WindowScope, aggregate_window
from apps.analysis.grid import iter_windows, WINDOW_SIZE, GridSpec, RasterSceneInput, aligned_grid, open_aligned_scene, window_count
from apps.analysis.inputs import blob_path, pinned_features
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun
from apps.analysis.spatial_outputs import add_interval, add_period
from apps.analysis.window_store import heartbeat, run_windows, set_progress
from apps.jobs.models import Job


def _scene_input(scene: dict[str, Any]) -> RasterSceneInput:
    paths = [blob_path(tile["asset_sha256"], code="input_unavailable", message="所选栅格原件已缺失。") for tile in scene["tiles"]]
    return RasterSceneInput(paths, scene["crs"], scene["classes"], scene["built_class"], scene["band"])


def _reduce_interval(job: Job, scope: WindowScope, grid: GridSpec, index: CountyIndex, *,
                     early: RasterSceneInput, late: RasterSceneInput, offset: int, total: int) -> dict[int, CountyTally]:
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), open_aligned_scene(early, grid) as before, open_aligned_scene(late, grid) as after:
        def compute(window):
            owners = index.ownership(grid, window.core)
            if not owners.any():
                from apps.analysis.expansion import WindowAggregate
                return WindowAggregate(scope, window, {})
            return aggregate_window(scope, window, owners, before.read(window.halo), after.read(window.core))

        windows = run_windows(job, scope, grid, block_size=WINDOW_SIZE, offset=offset, total=total, compute=compute)
        return merge_windows(scope, grid, windows, block_size=WINDOW_SIZE)


def _compute(job: Job, run: AnalysisRun) -> ComputedRun:
    features = {feature.code: feature for feature in pinned_features(run)}
    if sorted(features) != run.fixed_inputs["region_codes"]:
        raise AnalysisProblem("boundary_unavailable", "固定的边界要素不完整。")
    index = CountyIndex({code: feature.geometry_wgs84 for code, feature in features.items()})
    grid = aligned_grid(index.bounds)
    scenes = run.fixed_inputs["scenes"]
    pinned = [_scene_input(scene) for scene in scenes]
    output = ComputedRun(run.parameters["years"], charts={"transitions": []}, quality={
        "grid": {"fingerprint": grid.fingerprint, "crs": grid.crs, "cell_metres": 30, "pixel_area_km2": grid.pixel_area_km2,
                 "transform": list(grid.transform[:6]), "bounds": list(grid.bounds), "width": grid.width, "height": grid.height,
                 "origin": [0, 0], "resampling": grid.resampling, "window_size": WINDOW_SIZE},
        "raster": {"product": scenes[0]["product"], "legend_digest": scenes[0]["legend_digest"],
                   "built_class": scenes[0]["built_class"], "classes": scenes[0]["classes"]},
        "minimum_coverage": run.parameters["minimum_coverage"], "coverage": {"complete": 0, "partial": 0, "excluded": 0},
        "exclusions": [], "partial_coverage": [],
        "notes": ["单期面积基于单期有效像元；期际变化仅计算两期共同有效覆盖区，不把部分覆盖当全县。",
                  "分类不透水面是建设用地研究代理，不是法定建设用地或官方建成区面积。",
                  "扩张强度用等积行政区面积作分母；重心位移与方位使用等积网格与网格北。"],
    })
    per_interval = window_count(grid, WINDOW_SIZE)
    if run.parameters.get("stock_only"):
        # A single scene has no interval, transitions or inferred change.
        output.quality["notes"] = ["仅统计单期遥感建成类别面积，不推断跨产品用地变化。"]
        tally = defaultdict(list)
        set_progress(job, "compute", 0, per_interval)
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), open_aligned_scene(pinned[0], grid) as scene:
            for w in iter_windows(grid, WINDOW_SIZE):
                if w.index % 16 == 0:
                    heartbeat(job)
                    set_progress(job, "compute", w.index, per_interval)
                owners = index.ownership(grid, w.core)
                if owners.any():
                    counts = count_period(owners, scene.read(w.core), scenes[0]["built_class"])
                    for owner, value in counts.items():
                        tally[owner].append(value)
        for owner, code in index.county_codes.items():
            add_period(output, run, code=code,
                       boundary_ids=(features[code].evidence_id, run.fixed_inputs["boundary"]["evidence_id"]),
                       county_area=index.county_areas_km2[owner], counts=merge_period_counts(tally[owner]), scene=scenes[0])
        set_progress(job, "compute", per_interval, per_interval)
        return output
    total = per_interval * (len(scenes) - 1)
    heartbeat(job)
    set_progress(job, "compute", 0, total)
    for interval in range(len(scenes) - 1):
        early, late = scenes[interval:interval + 2]
        scope = WindowScope(str(run.pk), early["year"], late["year"], grid.fingerprint, early["built_class"])
        counts = _reduce_interval(job, scope, grid, index, early=pinned[interval], late=pinned[interval + 1],
                                  offset=interval * per_interval, total=total)
        for owner, code in index.county_codes.items():
            tally = counts.get(owner) or CountyTally.empty()
            area = index.county_areas_km2[owner]
            boundary_ids = (features[code].evidence_id, run.fixed_inputs["boundary"]["evidence_id"])
            if interval == 0:
                add_period(output, run, code=code, boundary_ids=boundary_ids, county_area=area, counts=tally.early, scene=early)
            add_period(output, run, code=code, boundary_ids=boundary_ids, county_area=area, counts=tally.late, scene=late)
            add_interval(output, run, code=code, boundary_ids=boundary_ids, county_area=area, tally=tally, grid=grid,
                         early=early, late=late)
    return output


def compute_expansion(job: Job, run: AnalysisRun) -> ComputedRun:
    try:
        return _compute(job, run)
    except RasterioError as exc:
        raise AnalysisProblem("raster_unreadable", "无法读取或对齐所选归档栅格。") from exc
    except ValueError as exc:
        raise AnalysisProblem("invalid_spatial_input", f"无法计算所选空间数据：{exc}") from exc
