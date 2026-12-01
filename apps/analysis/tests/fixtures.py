"""Small, synthetic inputs only; files are written to a test's temporary directory."""
import json

import numpy as np
import rasterio
from pyproj import Transformer
from shapely.geometry import mapping
from shapely.ops import transform


def wgs84_geojson(projected_polygon):
    inverse = Transformer.from_crs("EPSG:6933", "EPSG:4326", always_xy=True)
    return json.dumps(mapping(transform(inverse.transform, projected_polygon)))


def write_raster(path, values, *, transform, crs="EPSG:6933", nodata=None, mask=None):
    pixels = np.asarray(values)
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
        with rasterio.open(
            path, "w", driver="GTiff", width=pixels.shape[1], height=pixels.shape[0],
            count=1, dtype=pixels.dtype, transform=transform, crs=crs, nodata=nodata,
        ) as dataset:
            dataset.write(pixels, 1)
            if mask is not None:
                dataset.write_mask(np.asarray(mask, dtype=np.uint8))
    return path


def hand_counted_pair():
    return (
        np.array([[8, 1, 1], [8, 1, 1], [1, 1, 8]]),
        np.array([[8, 8, 1], [1, 1, 8], [1, 1, 8]]),
    )


def one_cell_halo(values, core):
    """Slice the real neighbours of a synthetic scene, not a pad around its chunks."""
    row, col, height, width = (int(v) for v in (core.row_off, core.col_off, core.height, core.width))
    padded = np.pad(values, 1, constant_values=-1)
    return padded[row:row + height + 2, col:col + width + 2]
