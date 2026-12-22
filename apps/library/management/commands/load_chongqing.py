"""Import the Chongqing research package through the normal archive and worker."""

import csv
import hashlib
import io
import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import rasterio
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.jobs.models import Job
from apps.jobs.worker import run_job
from apps.library import import_pipeline as pipeline, uploads
from apps.library.models import ImportBatch

IO = {
    1: "水体",
    2: "树木",
    4: "淹水植被",
    5: "作物",
    7: "建成区域",
    8: "裸地",
    9: "雪冰",
    11: "草灌地",
}
ESA = {
    10: "树木",
    20: "灌木",
    30: "草地",
    40: "作物",
    50: "建成区域",
    60: "裸地",
    70: "冰雪",
    80: "水体",
    90: "湿地",
    95: "红树林",
    100: "苔藓地衣",
}
IO_NAME = "IO-LULC-v02-CQ-cloud-masked"
ESA_NAME = "WorldCover-CQ-v100-v200-cross-section"


def archive(user, path):
    root = uploads.library_root()
    size = uploads.active_part_size()
    s = uploads.create_session(
        owner=user, filename=path.name, byte_size=path.stat().st_size, part_size=size
    )
    with path.open("rb") as stream:
        for i, part in enumerate(iter(lambda: stream.read(size), b"")):
            uploads.store_part(
                session=s,
                index=i,
                claimed_sha256=hashlib.sha256(part).hexdigest(),
                stream_read=io.BytesIO(part).read,
                root=root,
            )
    return str(uploads.complete_upload(session=s, root=root).pk)


def ingest(user, items):
    dec = {archive(user, path): meta for path, meta in items}
    args = dict(
        request_id=uuid4(),
        upload_ids=list(dec),
        declarations=dec,
        mappings={},
        reapply=False,
        expected_revision=None,
    )
    ids, decl, maps = pipeline.validate_import_body(**args)
    args.update(upload_ids=ids, declarations=decl, mappings=maps)
    sessions = pipeline.validate_import_state(
        user=user, upload_ids=ids, declarations=decl
    )
    with transaction.atomic():
        reply = pipeline.queue_import(
            owner=user,
            request_digest=pipeline.compute_request_digest(**args),
            input_digest=pipeline.compute_input_digest(
                sessions=sessions, upload_ids=ids, declarations=decl, mappings=maps
            ),
            rule_version=pipeline.RULE_VERSION,
            **args,
        )
    job = Job.objects.get(pk=reply["job_id"])
    if job.status == "queued":
        run_job(job.pk)
    batch = ImportBatch.objects.get(pk=reply["batch_id"])
    print(batch.pk, batch.status, batch.counts, flush=True)
    if batch.status != "succeeded" or any(
        batch.issue_refs.get(key) for key in ("issues", "conflicts", "pending")
    ):
        raise CommandError(str([batch.job.error, batch.issue_refs])[:1500])
    return batch


def make_panel(root, tmp):
    file = tmp / "CQ_yearbook_2021_2022_2023.csv"
    features = json.loads((root / "district.geojson").read_text(encoding="utf8"))[
        "features"
    ]
    names = {int(f["properties"]["adcode"]): f["properties"]["name"] for f in features}
    rows = json.loads((root / "yearbook.json").read_text(encoding="utf8"))
    if (
        len(names) != 38
        or len(rows) != 456
        or {(int(r[0]), r[2]) for r in rows}
        != {(c, y) for c in names for y in range(2011, 2023)}
    ):
        raise CommandError("应包含38区县及2011至2022年完整人口面板")
    with file.open("w", encoding="utf-8-sig", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            ["行政区划代码", "区县名称", "年份", "常住人口（人，统计范围：全县）"]
            + [
                k + "（万元，按当年价计算，统计范围：全县）"
                for k in (
                    "地区生产总值",
                    "第一产业增加值",
                    "第二产业增加值",
                    "第三产业增加值",
                )
            ]
        )
        for code, _, year, pop, *money in rows:
            w.writerow(
                [code, names[int(code)], year, int(Decimal(str(pop)) * 10000), *money]
            )
    return file


def mask_clouds(src, out):
    with rasterio.open(src) as f:
        if f.nodata != 0 or f.count != 1:
            raise CommandError("IO 输入必须是单波段，NoData 为 0")
        with rasterio.open(out, "w", **f.profile) as dst:
            for _, window in f.block_windows(1):
                a = f.read(1, window=window)
                a[a == 10] = 0
                dst.write(a, 1, window=window)


class Command(BaseCommand):
    help = "导入重庆研究数据。只接受核对后的研究包。"

    def add_arguments(self, p):
        p.add_argument("--data", type=Path, required=True)
        p.add_argument("--actor", required=True)
        p.add_argument(
            "--archived",
            action="store_true",
            help="从交付包导出的原件目录按摘要核验导入",
        )

    def handle(self, *args, **opts):
        user = get_user_model().objects.get(username=opts["actor"], is_active=True)
        from apps.library.models import CatalogHead

        head = CatalogHead.objects.get(pk=1)
        if head.snapshot.manifest.get("boundaries"):
            raise CommandError("请使用新的研究库，避免混入不同界线版本")
        root = opts["data"]
        with TemporaryDirectory() as folder:
            tmp = Path(folder)
            if opts["archived"]:
                from django.conf import settings

                checks = json.loads(
                    (Path(settings.BASE_DIR) / "research/assets.json").read_text()
                )
                for name, digest in checks.items():
                    with (root / name).open("rb") as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                            raise CommandError("原件摘要不符 " + name)
                panel = root / "CQ_yearbook_2021_2022_2023.csv"
            else:
                panel = make_panel(root, tmp)
            batch = ingest(
                user,
                [
                    (
                        root / "district.geojson",
                        dict(
                            kind="boundary",
                            edition_label="重庆38区县 DataV 近似校正研究界线",
                            vintage="参考界线",
                        ),
                    )
                ],
            )
            eid = batch.result_snapshot.manifest["boundaries"][-1]
            items = [
                (panel, dict(kind="panel", boundary_edition_id=eid)),
                (
                    root / "DEM.tif",
                    dict(
                        kind="terrain",
                        product="UC Davis CHN elevation 30s",
                        vertical_unit="m",
                        vertical_datum="未核实，仅作相对地形",
                        source_title="UC Davis geodata CHN_elv_msk",
                        source_url="https://geodata.ucdavis.edu/geodata/elv/CHN_elv_msk.zip",
                        license="个人研究，发布前复核许可",
                    ),
                ),
            ]
            for y in (2020, 2021):
                items.append(
                    (
                        root / f"ESA{y}.tif",
                        dict(
                            kind="raster",
                            year=y,
                            product=ESA_NAME,
                            classes=ESA,
                            built_class=50,
                        ),
                    )
                )
            for y in range(2017, 2024):
                out = (root if opts["archived"] else tmp) / f"IO_clean_{y}.tif"
                if not opts["archived"]:
                    mask_clouds(root / f"{y}.tif", out)
                items.append(
                    (
                        out,
                        dict(
                            kind="raster",
                            year=y,
                            product=IO_NAME,
                            classes=IO,
                            built_class=7,
                        ),
                    )
                )
            ingest(user, items)
