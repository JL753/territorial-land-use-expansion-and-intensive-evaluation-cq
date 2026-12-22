"""Download public IO Annual LULC v02 from Microsoft Planetary Computer."""

import requests, concurrent.futures, sys, pathlib

base = "https://planetarycomputer.microsoft.com/api/"


def download(pair):
    a, y = pair
    path = pathlib.Path(f"{a}{y}.img")
    if path.exists():
        return
    f = requests.get(
        base + "stac/v1/collections/io-lulc-annual-v02/items/" + a + "-" + str(y),
        timeout=60,
    ).json()
    token = requests.get(base + "sas/v1/token/io-lulc-annual-v02", timeout=60).json()[
        "token"
    ]
    with requests.get(
        f["assets"]["data"]["href"] + "?" + token, stream=True, timeout=500
    ) as r:
        if r.status_code != 200:
            raise ValueError((pair, r.status_code))
        with open(str(path) + ".part", "wb") as out:
            for block in r.iter_content(1024 * 1024):
                out.write(block)
        pathlib.Path(str(path) + ".part").rename(path)


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(6) as t:
        list(
            t.map(
                download,
                [
                    (a, int(y))
                    for y in (sys.argv[1:] or range(2017, 2024))
                    for a in ["48R", "49R", "49S"]
                ],
            )
        )
