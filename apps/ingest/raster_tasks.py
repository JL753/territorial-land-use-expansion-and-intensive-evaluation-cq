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
