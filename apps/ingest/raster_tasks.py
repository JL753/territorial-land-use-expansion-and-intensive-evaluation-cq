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
    """返回 {region_code: {"class_cells": {class: n}, "total_cells": n, "skipped": bool}}。

    逐县容错：几何损坏/为空/无覆盖的县记入 skipped 并返回空结果，不中断整轮。
    class_code 仅作元数据透传，计数覆盖全部类别。
    """
    with rasterio.open(raster_path) as ds:
        area_km2 = pixel_area_km2(ds)
        nodata = int(ds.nodata) if ds.nodata is not None else 0
        result = {}
        total = len(regions)
        for i, region in enumerate(regions):
            try:
                geom = shape(json.loads(region.geom))
                if geom.is_empty:
                    raise ValueError("empty geometry")
                out_image, _ = mask(ds, [geom], crop=True, nodata=nodata)
                arr = out_image[0]
                values, counts_arr = np.unique(arr, return_counts=True)
                counts = {int(v): int(c) for v, c in zip(values, counts_arr) if int(v) != nodata}
            except Exception:
                result[region.code] = {"class_cells": {}, "total_cells": 0, "area_km2": 0.0, "skipped": True}
                continue
            result[region.code] = {
                "class_cells": counts,
                "total_cells": int(sum(counts.values())),
                "area_km2": round(int(sum(counts.values())) * area_km2, 6),
                "skipped": False,
            }
            if progress_cb:
                progress_cb(i + 1, total)
        return result
