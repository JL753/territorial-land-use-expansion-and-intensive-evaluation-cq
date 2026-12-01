"""D3 基准执行臂：真实一次性 SQLite＋资料目录上跑真实导入管线，对照封存真值。

不读取开发库或用户资料，不调用任何外部服务；拒绝在非基准存储路径上运行。
规则+AI 臂的模拟 provider 是确定性脚本（标注 mock_provider，不当作真实模型
结果）；真实本地模型只在命令显式选择 --ai-provider local 时作为可选路径存在，
本模块自身从不隐式发起模型调用，本次验收只运行 mock 与规则臂。
"""
import hashlib
import io
import json
import uuid
from pathlib import Path
from time import monotonic
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

import apps.library.local_mapping as local_mapping
from apps.library import import_pipeline
from apps.library.benchmark import report_section, section_digest
from apps.library.benchmark_fixtures import (
    RASTER_BUILT,
    RASTER_CLASSES,
    RASTER_PRODUCT,
    load_benchmark_manifest,
)
from apps.library.benchmark_report import _history_checks, build_benchmark_json
from apps.library.benchmark_state import _edition_id, _facts_view, _state
from apps.library.models import CatalogHead, Evidence, ImportBatch, LibraryConflict
from apps.library.uploads import complete_upload, create_session, store_part

OPERATOR = "benchmark-operator"
PASSWORD = "benchmark-only-local-fixture"
RASTER_YEARS = {"raster_2015": 2015, "raster_2020": 2020, "raster_2022": 2022,
                "raster_2020_partial": 2020}
PANEL_EDITION_REF = {"panel": "boundary", "panel_2021": "boundary_2021"}


class MockMappingAsk:
    """确定性脚本化 provider：只对基准夹具已知的非标准表头列给出候选。

    不读取任何模型、不发任何网络请求；输入仍是面板片段（表头/附注/允许字典），
    输出仍需通过 verify_proposal 的同一套证据校验才能生效。
    """

    label = "mock_provider"

    def __init__(self):
        self.calls = 0

    def __call__(self, messages):
        self.calls += 1
        excerpts = json.loads(messages[-1]["content"])
        for column in excerpts["columns"]:
            if column["header"].strip() != "产成总值":
                continue
            note = next((item for item in excerpts["evidence"]
                         if item.get("kind") == "note"
                         and "第4列" in item["text"] and "地区生产总值" in item["text"]), None)
            if note is None:
                return json.dumps({"mappings": []}, ensure_ascii=False)
            return json.dumps({
                "mappings": [{"field": "gdp", "column": column["column"],
                              "unit": "亿元", "evidence_ids": [note["id"]]}],
            }, ensure_ascii=False)
        return json.dumps({"mappings": []}, ensure_ascii=False)


class _UncalledSentinel:
    """仅规则臂：模型层被 LAND_AI_MAPPING=0 关闭，任何调用都是错误。"""

    def __call__(self, messages):
        raise AssertionError("rule-only arm must never call the mapping ask layer")


def _make_ask(ai):
    if ai == "off":
        return _UncalledSentinel()
    if ai == "mock":
        return MockMappingAsk()
    return None  # local：真实本机回环端点（仅用户显式选择，本次验收不运行）


def _assert_isolated_storage(arm, run_dir):
    expected_db = (run_dir / arm / "db.sqlite3").resolve()
    expected_root = (run_dir / arm / "library").resolve()
    actual_db = Path(settings.LAND_DB_PATH).resolve()
    actual_root = Path(settings.LAND_LIBRARY_ROOT).resolve()
    if actual_db != expected_db or actual_root != expected_root:
        raise CommandError("基准臂必须使用隔离的一次性存储路径，拒绝在其他库上运行。")


def _upload_file(owner, path, root, filename=None):
    data = path.read_bytes()
    session = create_session(owner=owner, filename=filename or path.name,
                             byte_size=len(data), part_size=len(data))
    store_part(session=session, index=0,
               claimed_sha256=hashlib.sha256(data).hexdigest(),
               stream_read=io.BytesIO(data).read, root=root)
    return complete_upload(session=session, root=root)


def _declaration(key, manifest, *, edition_id, uploads):
    if key in ("boundary", "boundary_2021"):
        edition = manifest["editions"]["2020" if key == "boundary" else "2021"]
        return {"kind": "boundary", "edition_label": edition["label"],
                "vintage": edition["vintage"]}
    if key in RASTER_YEARS:
        return {"kind": "raster", "year": RASTER_YEARS[key], "product": RASTER_PRODUCT,
                "classes": dict(RASTER_CLASSES), "built_class": RASTER_BUILT}
    reference = PANEL_EDITION_REF.get(key)
    if reference is not None:
        return {"kind": "panel", "boundary_upload_id": str(uploads[reference].pk)}
    return {"kind": "panel", "boundary_edition_id": edition_id}


def _queue_batch(owner, uploads, declarations, *, request_tag):
    upload_ids = [str(upload.pk) for upload in uploads.values()]
    request_id = uuid.uuid5(uuid.NAMESPACE_URL, f"d3-benchmark:{request_tag}")
    upload_ids, declarations, mappings = import_pipeline.validate_import_body(
        request_id=request_id, upload_ids=upload_ids, declarations=declarations,
        mappings=None, reapply=False, expected_revision=None,
    )
    request_digest = import_pipeline.compute_request_digest(
        request_id=request_id, upload_ids=upload_ids, declarations=declarations,
        mappings=mappings, reapply=False, expected_revision=None,
    )
    sessions = import_pipeline.validate_import_state(
        user=owner, upload_ids=upload_ids, declarations=declarations,
    )
    input_digest = import_pipeline.compute_input_digest(
        sessions=sessions, upload_ids=upload_ids, declarations=declarations, mappings=mappings,
    )
    return import_pipeline.queue_import(
        owner=owner, request_id=str(request_id), request_digest=request_digest,
        input_digest=input_digest, upload_ids=upload_ids, declarations=declarations,
        mappings=mappings, rule_version=import_pipeline.RULE_VERSION,
        reapply=False, expected_revision=None,
    )


def _job_count():
    from apps.jobs.models import Job
    return Job.objects.count()


def _run_batch(owner, keys, manifest, *, fixtures_dir, root, edition_id, request_tag):
    """上传、排队、同步执行 worker；返回批次记录（含是否复用既有批次）。"""
    uploads = {key: _upload_file(owner, fixtures_dir / manifest["files"][key]["filename"], root,
                                 filename=manifest["files"][key].get("upload_name"))
               for key in keys}
    declarations = {str(uploads[key].pk): _declaration(key, manifest, edition_id=edition_id,
                                                       uploads=uploads) for key in keys}
    jobs_before = _job_count()
    started = monotonic()
    result = _queue_batch(owner, uploads, declarations, request_tag=request_tag)
    reused = _job_count() == jobs_before
    call_command("run_job_worker", once=True)
    batch = ImportBatch.objects.get(pk=result["batch_id"])
    return {
        "keys": keys, "batch_id": batch.pk, "reused": reused, "status": batch.status,
        "counts": batch.counts, "issue_refs": batch.issue_refs,
        "elapsed_seconds": monotonic() - started,
        "upload_ids": {key: str(upload.pk) for key, upload in uploads.items()},
    }


def run_benchmark_arm(*, arm, ai, fixtures_dir, run_dir, commit):
    """执行一个臂的全部阶段并把指标与证据写入 <run>/<arm>/benchmark.json。"""
    _assert_isolated_storage(arm, run_dir)
    db_path = run_dir / arm / "db.sqlite3"
    library_root = run_dir / arm / "library"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    library_root.mkdir(parents=True, exist_ok=True)
    call_command("migrate", interactive=False, verbosity=0)
    owner = get_user_model().objects.create_user(username=OPERATOR, password=PASSWORD)
    manifest = load_benchmark_manifest(fixtures_dir)
    ask = _make_ask(ai)
    elapsed = {"total": monotonic()}
    try:
        if ask is None:
            phase_records, history = _run_phases(owner, arm, manifest, fixtures_dir,
                                                 library_root, elapsed)
        else:
            with mock.patch.object(local_mapping, "_default_ask", lambda: ask):
                phase_records, history = _run_phases(owner, arm, manifest, fixtures_dir,
                                                     library_root, elapsed)
    finally:
        elapsed["total"] = monotonic() - elapsed["total"]
    records = build_benchmark_json(
        arm=arm, ai=ai, commit=commit, manifest=manifest, fixtures_dir=fixtures_dir,
        phase_records=phase_records, history=history, library_root=library_root,
        db_path=db_path, elapsed=elapsed, model_calls=getattr(ask, "calls", 0),
    )
    (run_dir / arm).mkdir(parents=True, exist_ok=True)
    (run_dir / arm / "benchmark.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )


def _run_phases(owner, arm, manifest, fixtures_dir, library_root, elapsed):
    baseline_edition = None
    phase_records = {}
    baseline_record = None
    for phase, spec in manifest["phases"].items():
        phase_started = monotonic()
        batches = []
        for batch_index, keys in enumerate(spec["batches"]):
            batches.append(_run_batch(
                owner, keys, manifest, fixtures_dir=fixtures_dir, root=library_root,
                edition_id=baseline_edition, request_tag=f"{arm}:{phase}:{batch_index}",
            ))
        last_batch = max(batch["batch_id"] for batch in batches)
        if phase == "baseline":
            baseline_edition = _edition_id("2020")
            snapshot = CatalogHead.objects.select_related("snapshot").get(pk=1).snapshot
            baseline_record = {
                "snapshot": snapshot,
                "revision": CatalogHead.objects.get(pk=1).revision,
                "section": report_section(
                    arm=arm, phase="baseline", metrics={}, facts=_facts_view(snapshot),
                    revision=CatalogHead.objects.get(pk=1).revision),
            }
        phase_records[phase] = {
            "batches": batches,
            "state": _state(until_batch=last_batch),
            "revision": CatalogHead.objects.get(pk=1).revision,
            "evidence_count": Evidence.objects.count(),
            "conflict_rows": LibraryConflict.objects.filter(status="pending").count(),
        }
        elapsed[phase] = monotonic() - phase_started
    return phase_records, _history_checks(baseline_record, phase_records["baseline"]["batches"])
