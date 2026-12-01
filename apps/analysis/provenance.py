"""Run-scoped lineage keys and immutable original-file locations."""
from collections.abc import Iterable, Mapping
from typing import Any

from apps.analysis.contracts import digest
from apps.analysis.models import AnalysisRun
from apps.analysis.output import ComputedRun


def register_evidence(output: ComputedRun, run: AnalysisRun, *, region_code: str, year: int,
                      start_year: int | None = None, evidence_ids: Iterable[int | None] = (),
                      raster_years: Iterable[int] = (), links: Iterable[Mapping[str, Any]] = (),
                      details: dict[str, Any]) -> str:
    key = digest([run.pk, region_code, year, start_year])
    output.evidence[key] = {"details": {"region_code": region_code, "year": year, "start_year": start_year, **details},
                            "evidence_ids": sorted({pk for pk in evidence_ids if pk is not None}),
                            "raster_years": list(raster_years), "links": list(links)}
    return key


def raster_sources(scenes: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{"asset_sha256": tile["asset_sha256"],
             "location": {"scene_id": scene["id"], "year": scene["year"], "band": scene["band"],
                          "product": scene["product"], "legend_digest": scene["legend_digest"], "built_class": scene["built_class"],
                          "tile_transform": tile["transform"], "tile_footprint": tile["footprint"]},
             "conversion": "按等积网格几何归属，以最近邻对齐分类及有效掩膜。"}
            for scene in scenes for tile in scene["tiles"]]
