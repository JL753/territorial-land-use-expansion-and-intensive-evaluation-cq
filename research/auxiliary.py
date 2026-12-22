from pathlib import Path
import requests, zipfile


def get(url, path):
    p = Path(path)
    if p.exists():
        return
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(path + ".part", "wb") as f:
            for chunk in r.iter_content(1024 * 1024):
                f.write(chunk)
        Path(path + ".part").rename(p)


for v, y in [("v100", 2020), ("v200", 2021)]:
    for t in ["N27E105", "N27E108", "N30E105", "N30E108"]:
        get(
            f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/{v}/{y}/map/ESA_WorldCover_10m_{y}_{v}_{t}_Map.tif",
            f"{y}{t}.tif",
        )
get("https://geodata.ucdavis.edu/geodata/elv/CHN_elv_msk.zip", "dem.zip")
with zipfile.ZipFile("dem.zip") as f:
    f.extract("CHN_elv_msk.tif")
