"""Resample unmasked ESA tiles using the template extent. Do not clip district edges twice."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.warp import reproject


def prepare(tiles, data, hashes):
    for year in (2020, 2021):
        with rio.open(data / "zones.tif") as zone:
            grid = zone.transform
            profile = zone.profile
            output = np.zeros(zone.shape, dtype="uint8")
        for tile in ("N27E105", "N27E108", "N30E105", "N30E108"):
            name = f"{year}{tile}.tif"
            path = tiles / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != hashes[name]:
                raise ValueError(name)
            with rio.open(path) as src:
                reproject(
                    rio.band(src, 1),
                    output,
                    dst_transform=grid,
                    dst_crs=profile["crs"],
                    src_nodata=0,
                    dst_nodata=0,
                    init_dest_nodata=False,
                    num_threads=2,
                )
        target = data / f"ESA{year}.tif"
        with rio.open(target.with_suffix(".part"), "w", **profile) as f:
            f.write(output, 1)
        target.with_suffix(".part").replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("tiles", "data", "hashes"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    checks = {
        n: h for h, n in (s.split() for s in args.hashes.read_text().splitlines())
    }
    prepare(args.tiles, args.data, checks)
