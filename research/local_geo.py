"""Build a private read-only snapshot from the reviewed Chongqing inventory."""
import csv
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.io import MemoryFile
from rasterio.warp import transform_geom

OUT = Path(__file__).resolve().parents[1] / "state" / "local_geo"


def summarize(ds, features):
    if ds.count != 1 or ds.dtypes != ("uint8",) or ds.nodata != 0:
        raise ValueError("Unexpected CLCD encoding")
    stats = {}
    for f in features:
        polygon = transform_geom("EPSG:4490", ds.crs, f["geometry"])
        window = geometry_window(ds, [polygon], boundless=True)
        inside = geometry_mask([polygon], (int(window.height), int(window.width)),
                               ds.window_transform(window), invert=True)
        pixels = ds.read(1, window=window, boundless=True, fill_value=0)
        counts = np.bincount(pixels[inside], minlength=256)
        stats[f["properties"]["gb"]] = {
            "total": int(counts.sum()),
            "counts": {str(k): int(counts[k]) for k in np.flatnonzero(counts)},
        }
    return stats


def build(root):
    with (OUT / "data_inventory.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    sources = {}
    for row in rows:
        if row["成员"]:
            continue
        path = (root / row["来源"]).resolve()
        if path.parent != root:
            raise ValueError("Invalid source")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != row["SHA256"]:
                raise ValueError(f"Source changed: {path.name}")
        sources[path.name] = path
    boundary = json.loads(sources["重庆市_县.geojson"].read_bytes())
    features = boundary["features"]
    if not boundary["crs"]["properties"]["name"].endswith("::4490") or len(features) != 37:
        raise ValueError("Unexpected boundary edition")
    scenes = []
    for row in rows:
        name = row["成员"]
        if not name.endswith("_chongqing.tif"):
            continue
        with ZipFile(sources[row["来源"]]) as archive:
            raw = archive.read(name)
        if hashlib.sha256(raw).hexdigest() != row["SHA256"]:
            raise ValueError(name)
        with MemoryFile(raw) as mem, mem.open() as ds:
            print(name, ds.dtypes, ds.nodata, flush=True)
            scenes.append(dict(name=name, sha=row["SHA256"], stats=summarize(ds, features)))
    if len(scenes) != 5:
        raise ValueError("Incomplete scene set")
    target = OUT / "snapshot.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(features=features, scenes=scenes,
                                    files=[r for r in rows if not r["成员"]]),
                               ensure_ascii=False), encoding="utf-8")
    temp.replace(target)


if __name__ == "__main__":
    with rasterio.Env(GDAL_PAM_ENABLED="NO"):
        build(Path(sys.argv[1]).resolve())
