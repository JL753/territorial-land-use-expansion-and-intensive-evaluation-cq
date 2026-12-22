import geopandas as g, numpy as np, rasterio as rio, shapely, json, os, sys
from pathlib import Path
from rasterio.features import rasterize
from rasterio.warp import reproject
from rasterio.transform import from_origin
from rasterio.mask import mask

D = Path(__file__).resolve().parent / "data"


# DataV coordinates treated as GCJ02. Approximate inverse correction for research only.
def correct(x, y):
    a = x - 105
    b = y - 35
    p = np.pi
    s = np.sin
    common = 2 / 3 * (20 * s(6 * a * p) + 20 * s(2 * a * p))
    dy = (
        -100
        + 2 * a
        + 3 * b
        + 0.2 * b * b
        + 0.1 * a * b
        + 0.2 * np.sqrt(abs(a))
        + common
        + 2
        / 3
        * (
            20 * s(b * p)
            + 40 * s(b * p / 3)
            + 160 * s(b * p / 12)
            + 320 * s(b * p / 30)
        )
    )
    dx = (
        300
        + a
        + 2 * b
        + 0.1 * a * a
        + 0.1 * a * b
        + 0.1 * np.sqrt(abs(a))
        + common
        + 2
        / 3
        * (
            20 * s(a * p)
            + 40 * s(a * p / 3)
            + 150 * s(a * p / 12)
            + 300 * s(a * p / 30)
        )
    )
    t = y * p / 180
    e = 0.006693421622965943
    q = 1 - e * s(t) ** 2
    return x - dx * 180 * np.sqrt(q) / (
        6378245 * np.cos(t) * p
    ), y - dy * 180 * q**1.5 / (6378245 * (1 - e) * p)


v = (
    g.read_file(D / "cq.json")[["adcode", "name", "geometry"]]
    .sort_values("adcode")
    .reset_index(drop=True)
)
v.geometry = shapely.transform(v.geometry.values, correct, interleaved=False)
v.geometry = v.geometry.make_valid().apply(
    lambda a: shapely.union_all([p for p in shapely.get_parts(a) if p.area > 0])
)
assert len(v) == 38 and v.is_valid.all()
z = v.to_crs(6933)
x, y, r, t = z.total_bounds
T = from_origin(np.floor(x / 30) * 30, np.ceil(t / 30) * 30, 30, 30)
shape = (int(np.ceil((T.f - y) / 30)), int(np.ceil((r - T.c) / 30)))


def write(n, a, crs=6933, tr=T, nd=0):
    with rio.open(
        D / (n + ".tif"),
        "w",
        driver="GTiff",
        width=a.shape[1],
        height=a.shape[0],
        count=1,
        dtype=a.dtype,
        crs=crs,
        transform=tr,
        nodata=nd,
        compress="deflate",
        tiled=True,
    ) as f:
        f.write(a, 1)


if "base" in sys.argv:
    v.to_file(D / "district.geojson", driver="GeoJSON")
    write(
        "zones",
        rasterize(
            zip(z.geometry, range(1, 39)), out_shape=shape, transform=T, dtype="uint8"
        ),
    )
    with rio.open("CHN_elv_msk.tif") as src:
        a, tr = mask(src, v.geometry, crop=True, nodata=-9999)
        write("DEM", a[0], 4326, tr, -9999)
for tag in sys.argv[1:]:
    if tag == "base":
        continue
    if tag.startswith("ESA"):
        raise ValueError("Use worldcover.py instead")
    else:
        files = [Path(q + tag + ".img") for q in ["48R", "49R", "49S"]]
        import hashlib

        hashes = {
            n: h
            for h, n in (
                line.split()
                for line in (D.parent / "original.sha256").read_text().splitlines()
            )
        }
        for f in files:
            with f.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != hashes[f.name]:
                    raise ValueError(f)
    a = np.zeros(shape, "uint8")
    for f in files:
        with rio.open(f) as src:
            reproject(
                rio.band(src, 1),
                a,
                dst_transform=T,
                dst_crs=6933,
                src_nodata=0,
                dst_nodata=0,
                init_dest_nodata=False,
                num_threads=2,
                warp_mem_limit=128,
            )
    with rio.open(D / "zones.tif") as b:
        a[b.read(1) == 0] = 0
    print(tag, np.bincount(a.ravel()), flush=True)
    write(tag, a)
