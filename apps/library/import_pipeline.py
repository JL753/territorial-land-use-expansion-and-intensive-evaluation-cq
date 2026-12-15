"""导入管线：请求校验与去重 → 后台解析候选 → 确定性归并 → CAS 发布。

A7 把 A2 上传、A3 任务、A4 归并发布、A5 面板候选与 A6 边界/栅格候选接在一起：
排队事务（queue_import）先按 (owner, request_id) 去重、再按 input_digest 复用
批次；worker handler（run_import）以 payload 纯函数窗口推进——解析窗口持久化
证据与边界版本并写检查点（窗口 key 只依赖 payload，副作用完成后才登记），
发布窗口核验租约与基线 revision，独立增量时重新归并，人工 activate/rollback
之后返回 catalog_changed，绝不覆盖手工切换。目录内容只能来自已校验的候选
证据，机器建议未通过 verify_proposal 绝不落库。

注意：本模块不导入 apps.jobs.worker（worker.py 注册本模块的 handler），
任务工具（renew/record_checkpoint/JobFailure）在函数内部延迟导入。
"""
import hashlib
import json
import sqlite3
import uuid
from dataclasses import asdict, replace
from time import monotonic, sleep

from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone
from rasterio.errors import RasterioIOError

from apps.jobs.models import Job
from apps.library.archive import ArchiveStore
from apps.library.boundaries import EvidenceRecord, parse_boundary
from apps.library.catalog import Observation, prepare_catalog
from apps.library.import_receipts import (
    blocked_choice_keys, conflict_receipt_applies, panel_receipt, record_conflict_receipts,
)
from apps.library.models import (
    BoundaryEdition,
    BoundaryFeature,
    CatalogHead,
    CatalogSnapshot,
    Evidence,
    HeadEvent,
    ImportBatch,
    ImportRequest,
    PanelChoice,
    TerrainSurface,
    UploadSession,
)
from apps.library.panel_candidates import panel_candidates
from apps.library.panel_reader import read_panel
from apps.library.panel_units import canonical_unit
from apps.library.publish import StaleCatalog, guard_head, publish_catalog
from apps.library.raster_catalog import candidate_tile, merge_raster_tiles, refs_present
from apps.library.rasters import validate_raster
from apps.library.terrain import validate_terrain, terrain_digest
from apps.library.uploads import library_root
from apps.ingest.validators import validate_year
from config.trace import current_trace_id

RULE_VERSION = "library-import-2"
RETRY_ATTEMPTS = 5  # 并发重复提交：回滚短事务后有界重查
PUBLISH_ATTEMPTS = 3  # SQLite 瞬时繁忙/基线移动：重读指针重试
KIND_RANK = {"boundary": 0, "raster": 1, "terrain": 1, "panel": 2}  # 先解析边界，再处理引用它的面板
ACTIVE_STATUSES = ("queued", "running")
MANUAL_ACTIONS = ("activate", "rollback")
IMPORT_JOB_KIND = "library.import"


class ImportProblem(Exception):
    """请求级校验/冲突失败，映射为 {code,message,fields} 包络响应。"""

    def __init__(self, code, message, status, fields=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.fields = fields or {}


class ImportRequestConflict(Exception):
    pass


class ReapplyRequired(Exception):
    """输入只在已离开的历史支线上生效；需 reapply=true + expected_revision 显式重新采用。"""

    def __init__(self, message, *, batch_id, snapshot_id, current_revision):
        super().__init__(message)
        self.fields = {
            "batch_id": batch_id,
            "snapshot_id": snapshot_id,
            "current_revision": current_revision,
        }


def canonical_json(payload) -> str:
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        default=lambda value: str(value) if isinstance(value, uuid.UUID) else value,
    )


def sha256_json(payload) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _store() -> ArchiveStore:
    return ArchiveStore(library_root())


# —— 请求校验与摘要 ——

def validate_import_body(*, request_id, upload_ids, declarations, mappings,
                         reapply, expected_revision):
    """校验请求结构（不查库）：声明按类型校验、请求摘要可从正文单独求得。"""
    upload_ids = [str(uid) for uid in upload_ids]
    if len(set(upload_ids)) != len(upload_ids):
        raise ImportProblem("duplicate_upload_id", "upload_ids 含重复条目。", 400)
    declarations = {str(uid): dict(value) for uid, value in (declarations or {}).items()}
    if any(not isinstance(fields, dict) for fields in (mappings or {}).values()):
        raise ImportProblem("invalid_mapping", "人工映射必须按上传指定字段到列的对象。", 400)
    mappings = {str(uid): dict(value) for uid, value in (mappings or {}).items()}
    for uid in declarations:
        if uid not in upload_ids:
            raise ImportProblem(
                "declaration_upload_mismatch", f"声明引用了不在 upload_ids 中的上传 {uid}。", 400,
            )
    for uid in mappings:
        if uid not in upload_ids:
            raise ImportProblem(
                "mapping_upload_mismatch", f"人工映射引用了不在 upload_ids 中的上传 {uid}。", 400,
            )
    for uid in upload_ids:
        declaration = declarations.get(uid)
        if not declaration:
            raise ImportProblem("declaration_missing", f"缺少上传 {uid} 的声明。", 400)
        _validate_declaration(uid, declaration)
        if declaration.get("boundary_upload_id") is not None:
            declaration["boundary_upload_id"] = str(declaration["boundary_upload_id"])
    return upload_ids, declarations, mappings


def _validate_declaration(uid, declaration):
    kind = declaration.get("kind")
    if kind == "panel":
        _validate_panel_declaration(uid, declaration)
    elif kind == "boundary":
        _validate_boundary_declaration(uid, declaration)
    elif kind == "raster":
        _validate_raster_declaration(uid, declaration)
    elif kind == "terrain":
        _validate_terrain_declaration(uid, declaration)
    else:
        raise ImportProblem(
            "unknown_kind", f"上传 {uid} 的声明 kind 必须是 panel/boundary/raster。", 400,
        )


def _validate_panel_declaration(uid, declaration):
    edition_id = declaration.get("boundary_edition_id")
    boundary_upload = declaration.get("boundary_upload_id")
    if (edition_id is None) == (boundary_upload is None):
        raise ImportProblem(
            "panel_boundary_required",
            f"面板上传 {uid} 需选一个可核对的 boundary_edition_id 或同批次 boundary_upload_id。",
            400,
        )
    if edition_id is not None and (
        isinstance(edition_id, bool) or not isinstance(edition_id, int) or edition_id <= 0
    ):
        raise ImportProblem("invalid_boundary_edition", f"面板上传 {uid} 的 boundary_edition_id 无效。", 400)
    if declaration.get("year") is not None:
        try:
            declaration["year"] = validate_year(declaration["year"])
        except ValueError as exc:
            raise ImportProblem("invalid_year", f"面板上传 {uid} 的年份无效: {exc}", 400) from exc


def _validate_boundary_declaration(uid, declaration):
    label = str(declaration.get("edition_label") or "").strip()
    if not label:
        raise ImportProblem("boundary_label_required", f"边界上传 {uid} 需提供 edition_label。", 400)
    if len(label) > 128:
        raise ImportProblem("boundary_label_too_long", f"边界上传 {uid} 的 edition_label 超过 128 字符。", 400)
    declaration["edition_label"] = label
    vintage = declaration.get("vintage")
    if vintage is not None:
        vintage = str(vintage).strip()
        if len(vintage) > 16:
            raise ImportProblem("boundary_vintage_too_long", f"边界上传 {uid} 的 vintage 超过 16 字符。", 400)
        declaration["vintage"] = vintage or None


def _validate_raster_declaration(uid, declaration):
    year = declaration.get("year")
    if year is None:
        raise ImportProblem("raster_year_required", f"栅格上传 {uid} 需提供 year。", 400)
    try:
        declaration["year"] = validate_year(year)
    except ValueError as exc:
        raise ImportProblem("invalid_year", f"栅格上传 {uid} 的年份无效: {exc}", 400) from exc
    product = str(declaration.get("product") or "").strip()
    if not product:
        raise ImportProblem("raster_product_required", f"栅格上传 {uid} 需提供 product。", 400)
    if len(product) > 64:
        raise ImportProblem("raster_product_too_long", f"栅格上传 {uid} 的 product 超过 64 字符。", 400)
    declaration["product"] = product
    classes = declaration.get("classes")
    if not isinstance(classes, dict) or not classes:
        raise ImportProblem("raster_classes_required", f"栅格上传 {uid} 需提供 classes。", 400)
    if len(classes) > 30:
        raise ImportProblem("raster_classes_too_many", f"栅格上传 {uid} 的 classes 超过 30 个类别。", 400)
    normalized = {}
    for code, label in classes.items():
        if isinstance(code, bool):
            raise ImportProblem("invalid_class_code", f"栅格上传 {uid} 的类别代码必须是整数: {code!r}", 400)
        try:
            value = int(code)
        except (TypeError, ValueError):
            raise ImportProblem("invalid_class_code", f"栅格上传 {uid} 的类别代码必须是整数: {code!r}", 400) from None
        if isinstance(code, str) and str(value) != code.strip():
            raise ImportProblem("invalid_class_code", f"栅格上传 {uid} 的类别代码必须是整数: {code!r}", 400)
        if value < 0:
            raise ImportProblem("invalid_class_code", f"栅格上传 {uid} 的类别代码必须非负: {code!r}", 400)
        if not isinstance(label, str) or not label.strip():
            raise ImportProblem("invalid_class_label", f"栅格上传 {uid} 的类别 {code} 缺少定义标签。", 400)
        if value in normalized:
            raise ImportProblem("duplicate_class_code", f"栅格上传 {uid} 的类别代码重复: {value}", 400)
        normalized[value] = label.strip()
    declaration["classes"] = normalized
    built = declaration.get("built_class")
    if built is not None:
        if isinstance(built, bool) or not isinstance(built, int):
            raise ImportProblem("invalid_built_class", f"栅格上传 {uid} 的 built_class 必须是整数。", 400)
        if built not in normalized:
            raise ImportProblem("invalid_built_class", f"栅格上传 {uid} 的 built_class 必须在 classes 中。", 400)


def _validate_terrain_declaration(uid, declaration):
    product = str(declaration.get("product") or "").strip()
    if not product or len(product) > 64:
        raise ImportProblem("terrain_product_required", f"DEM 上传 {uid} 需提供不超过 64 字符的 product。", 400)
    declaration["product"] = product
    if declaration.get("vertical_unit") not in ("m", "ft"):
        raise ImportProblem("terrain_vertical_unit_required", f"DEM 上传 {uid} 必须声明垂直单位 m 或 ft。", 400)
    for field, label, limit in (("vertical_datum", "垂直高程基准", 64),
                                ("source_title", "数据集来源名称", 255),
                                ("license", "数据许可", 255)):
        value = str(declaration.get(field) or "").strip()
        if not value or len(value) > limit:
            raise ImportProblem("terrain_metadata_required", f"DEM 上传 {uid} 必须填写{label}。", 400)
        declaration[field] = value
    declaration["source_url"] = str(declaration.get("source_url") or "").strip()
    if len(declaration["source_url"]) > 1000:
        raise ImportProblem("terrain_source_url_too_long", f"DEM 上传 {uid} 的来源链接过长。", 400)
    vintage = declaration.get("vintage")
    if vintage is not None:
        vintage = str(vintage).strip()
        if len(vintage) > 32:
            raise ImportProblem("terrain_vintage_too_long", f"DEM 上传 {uid} 的年代标记超过 32 字符。", 400)
        declaration["vintage"] = vintage or None


def _require_selected_editions(declarations, snapshot):
    included = set(snapshot.manifest.get("boundaries", []))
    for declaration in declarations.values():
        edition_id = declaration.get("boundary_edition_id")
        if declaration["kind"] == "panel" and edition_id is not None and edition_id not in included:
            raise ImportProblem("boundary_not_in_snapshot", "面板所选区划版不在当前快照；请先切换或同批导入已核验边界。", 409)


def validate_import_state(*, user, upload_ids, declarations):
    """只有新请求才校验当前状态与上传所有权；返回 {upload_id: UploadSession}。"""
    sessions = {}
    rows = UploadSession.objects.filter(pk__in=upload_ids).select_related("asset")
    by_id = {str(row.pk): row for row in rows}
    for uid in upload_ids:
        session = by_id.get(uid)
        if session is None:
            raise ImportProblem("unknown_upload", f"上传 {uid} 不存在。", 404)
        if session.owner_id != user.pk:
            raise ImportProblem("forbidden", f"无权使用上传 {uid}。", 403)
        if session.status != "complete" or session.asset_id is None:
            raise ImportProblem("upload_not_complete", f"上传 {uid} 尚未完成归档。", 409)
        sessions[uid] = session
    _require_selected_editions(declarations, CatalogHead.objects.select_related("snapshot").get(pk=1).snapshot)
    for uid, declaration in declarations.items():
        if declaration.get("kind") != "panel":
            continue
        edition_id = declaration.get("boundary_edition_id")
        if edition_id is not None:
            if not BoundaryEdition.objects.filter(pk=edition_id, source_evidence__isnull=False, features__isnull=False).exists():
                raise ImportProblem("unknown_boundary_edition", f"边界版本 {edition_id} 未核验或不存在。", 400)
        boundary_upload = declaration.get("boundary_upload_id")
        if boundary_upload is not None:
            ref = str(boundary_upload)
            if ref not in upload_ids:
                raise ImportProblem(
                    "boundary_upload_not_in_batch", f"面板引用的边界上传 {ref} 不在本批次。", 400,
                )
            if declarations[ref].get("kind") != "boundary":
                raise ImportProblem("boundary_ref_not_boundary", f"上传 {ref} 不是边界声明。", 400)
    return sessions


def compute_request_digest(*, request_id, upload_ids, declarations, mappings,
                           reapply, expected_revision):
    """请求正文摘要（含 reapply/expected_revision）；先按登录者查请求重放。"""
    return sha256_json({
        "request_id": str(request_id),
        "upload_ids": sorted(upload_ids),
        "declarations": declarations,
        "mappings": mappings,
        "reapply": bool(reapply),
        "expected_revision": expected_revision,
    })


def compute_input_digest(*, sessions, upload_ids, declarations, mappings):
    """Hash each effective interpretation, including intra-batch edition identity, not UUIDs."""
    assets = {uid: sessions[uid].asset.sha256 for uid in upload_ids}
    interpretations = set()
    for uid in upload_ids:
        declaration = dict(declarations[uid])
        reference = declaration.pop("boundary_upload_id", None)
        if reference is not None:
            ref = str(reference)
            declaration["boundary_ref"] = {"sha256": assets[ref], "declaration": declarations[ref]}
        effective = {**(declaration.pop("mappings", {}) or {}), **(mappings.get(uid) or {})}
        interpretations.add(canonical_json([assets[uid], declaration, effective]))
    return sha256_json({"interpretations": sorted(interpretations), "rule_version": RULE_VERSION})


# —— 排队与复用 ——

def _manual_switch_since(base_revision, revision):
    return HeadEvent.objects.filter(
        revision__gt=base_revision, revision__lte=revision, action__in=MANUAL_ACTIONS,
    ).exists()


def _conflict_basis_valid(batch, snapshot):
    """冲突的比较依据（当前选值事实）是否仍与记录时一致。"""
    panel = snapshot.manifest.get("panel", {})
    for item in (batch.issue_refs or {}).get("conflicts", []):
        partition_id = panel.get(item["partition_key"])
        choice = None
        if partition_id is not None:
            choice = PanelChoice.objects.filter(
                partition_id=partition_id, key_digest=item["key_digest"],
            ).first()
        if (choice.fact_id if choice is not None else None) != item.get("current_fact_id"):
            return False
        if not conflict_receipt_applies(item):
            return False
    return True


def _refs_still_valid(batch, snapshot):
    """批次接纳引用是否全部仍被当前清单体现（允许更多同值来源）。"""
    manifest = snapshot.manifest
    panel = manifest.get("panel", {})
    for item in (batch.accepted_refs or {}).get("panel", []):
        partition_id = panel.get(item["partition_key"])
        if partition_id is None:
            return False
        choice = PanelChoice.objects.filter(
            partition_id=partition_id, key_digest=item["key_digest"],
        ).first()
        if choice is None or choice.fact_id != item["fact_id"]:
            return False
        if not set(item.get("evidence_ids") or []) <= set(choice.evidence_ids):
            return False
    for edition_id in (batch.accepted_refs or {}).get("boundaries", []):
        if edition_id not in manifest.get("boundaries", []):
            return False
    raster_refs = (batch.accepted_refs or {}).get("raster_tiles", [])
    if raster_refs:
        if not refs_present(manifest.get("rasters", []), raster_refs):
            return False
    elif not set((batch.accepted_refs or {}).get("rasters", [])) <= set(manifest.get("rasters", [])):
        return False
    return _conflict_basis_valid(batch, snapshot)


def _has_accepted(batch):
    refs = batch.accepted_refs or {}
    return bool(refs.get("panel") or refs.get("boundaries") or refs.get("rasters"))


def _reapply_required(batch, head, message):
    return ReapplyRequired(
        message, batch_id=batch.pk, snapshot_id=head.snapshot_id, current_revision=head.revision,
    )


def _in_lineage(anchor_id, snapshot):
    while snapshot.pk >= anchor_id:
        if snapshot.pk == anchor_id:
            return True
        if snapshot.parent_id is None:
            break
        snapshot = CatalogSnapshot.objects.only("parent_id").get(pk=snapshot.parent_id)
    return False


def _supersede_active(batch):
    """Only for an explicitly reapplied input already interrupted by a manual switch."""
    Job.objects.filter(pk=batch.job_id, status__in=ACTIVE_STATUSES).update(
        status="failed", lease_token=None, lease_until=None,
        error={"code": "catalog_changed", "message": "目录已切换并明确重新采用；原任务不再发布。"},
    )
    ImportBatch.objects.filter(pk=batch.pk, status__in=ACTIVE_STATUSES).update(status="failed")


def find_reusable_batch(input_digest, head, *, reapply):
    """Reuse a verified effect on this lineage, not merely a successful job with the same bytes."""
    active = ImportBatch.objects.filter(input_digest=input_digest, status__in=ACTIVE_STATUSES).first()
    if active is not None:
        if not _manual_switch_since(active.base_revision, head.revision):
            return active
        if not reapply:
            raise _reapply_required(active, head, "该输入的排队批次已被目录切换中断；请明确重新采用。")
        _supersede_active(active)
    if reapply:
        return None
    indexed = head.snapshot.manifest.get("accepted_inputs", {}).get(input_digest)
    history = ImportBatch.objects.filter(input_digest=input_digest, status="succeeded").only(
        "accepted_refs", "issue_refs", "result_snapshot_id", "job_id",
    ).order_by("-pk")
    departed = None
    for batch in history.iterator():
        accepted = _has_accepted(batch)
        if not accepted and not batch.issue_refs.get("conflicts"):
            continue
        anchor = batch.result_snapshot_id or batch.issue_refs.get("basis_snapshot_id")
        anchored = batch.pk == indexed or (anchor is not None and _in_lineage(anchor, head.snapshot))
        if anchored:
            if _refs_still_valid(batch, head.snapshot):
                return batch
        elif accepted and departed is None and not _refs_still_valid(batch, head.snapshot):
            departed = batch
    if departed is not None:
        raise _reapply_required(departed, head, "该输入只在已离开的历史支线上生效；请明确重新采用。")
    return None


def is_busy(exc):
    code = getattr(exc.__cause__, "sqlite_errorcode", 0) or 0
    return code & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


def retry_pause(attempt):
    sleep(0.02 * (2 ** attempt))


@transaction.atomic
def queue_import(*, owner, request_id, request_digest, input_digest, upload_ids,
                 declarations, mappings, rule_version, reapply=False, expected_revision=None,
                 job_kind=IMPORT_JOB_KIND):
    """Queue a batch. Unfinished independently approved work cannot be reused across operations."""
    request = ImportRequest.objects.filter(owner=owner, request_id=request_id).first()
    if request is not None:
        if request.request_digest != request_digest:
            raise ImportRequestConflict("request_id reused with different inputs")
        batch = request.batch
    else:
        head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        # Ordinary imports may re-merge independent concurrent additions; only a
        # reapply or a one-shot approved import is bound to the revision it saw.
        if (reapply or job_kind != IMPORT_JOB_KIND) and expected_revision != head.revision:
            raise StaleCatalog("catalog has changed")
        guard_head(head.revision)
        _require_selected_editions(declarations, head.snapshot)
        batch = find_reusable_batch(input_digest, head, reapply=reapply)
        if batch is not None and batch.status in ACTIVE_STATUSES and (
            job_kind != IMPORT_JOB_KIND or batch.job is None or batch.job.kind != IMPORT_JOB_KIND
        ):
            raise ImportProblem("import_already_queued", "同一输入已有待处理任务；请在任务历史中查看。", 409)
        if batch is None:
            batch = ImportBatch.objects.create(
                owner=owner, input_digest=input_digest, upload_ids=upload_ids,
                declarations=declarations, mappings=mappings, rule_version=rule_version,
                base_revision=head.revision, status="queued",
            )
            batch.job = Job.objects.create(
                kind=job_kind, owner=owner, payload={"batch_id": batch.pk}, trace_id=current_trace_id(),
            )
            batch.save(update_fields=["job"])
        ImportRequest.objects.create(
            owner=owner, request_id=request_id, request_digest=request_digest, batch=batch,
        )
    return {"batch_id": batch.pk, "job_id": str(batch.job_id)}


def retry_import_job(job):
    """Use the same transaction at both retry entry points; leave completed windows intact."""
    from apps.jobs import worker

    for attempt in range(RETRY_ATTEMPTS):
        try:
            with transaction.atomic():
                if not worker.requeue(job.pk):
                    return False
                updated = ImportBatch.objects.filter(job=job, owner_id=job.owner_id, status="failed").update(status="queued")
                if updated != 1:
                    transaction.set_rollback(True)
                return updated == 1
        except IntegrityError:
            return False  # A corrected/reapplied batch with these inputs is already active.
        except OperationalError as exc:
            if not is_busy(exc):
                raise
            retry_pause(attempt)
    return False


# —— worker handler：解析窗口 ——

def _add_issue(parsed, uid, code, message):
    parsed.setdefault("issues", []).append({
        "upload_id": uid, "code": code, "message": str(message)[:500],
    })


def _add_pending(parsed, *, kind, uid, code, reason, detail=None):
    entry = {"kind": kind, "upload_id": uid, "code": code, "reason": str(reason)[:500]}
    if detail:
        entry.update(detail)
    parsed.setdefault("pending", []).append(entry)


def _persist_evidence(asset, record):
    """由候选证据描述符登记不可变证据行（fingerprint 去重），规则版本记为批次口径。"""
    fingerprint = sha256_json({
        "asset": asset.sha256, "location": record.location, "raw_text": record.raw_text,
        "raw_unit": record.raw_unit, "conversion": record.conversion,
        "rule_version": RULE_VERSION,
    })
    return Evidence.objects.get_or_create(
        fingerprint=fingerprint,
        defaults=dict(
            asset=asset,
            location=record.location or {},
            raw_text=(record.raw_text or "")[:255],
            raw_unit=(record.raw_unit or "")[:32],
            conversion=(record.conversion or "")[:128],
            rule_version=RULE_VERSION,
        ),
    )[0]


def _persist_panel_evidence(asset, candidate):
    record = candidate.evidence
    location = {"sheet": record.sheet, "row": record.row, "column": record.column,
                "index_origin": 0, "unit_source": record.unit_source, "mapping_source": candidate.mapping_source,
                "year_source": candidate.year_source, "identity_rule": candidate.identity,
                "definition": {key: [asdict(e) for e in excerpts]
                               for key, excerpts in candidate.definition.evidence.items()}}
    for key, excerpts in (("identity", record.identity_evidence), ("year", record.year_evidence),
                          ("mapping", record.mapping_evidence), ("unit", record.unit_evidence)):
        location[key] = [asdict(e) for e in excerpts]
    return _persist_evidence(asset, EvidenceRecord(location=location, raw_text=record.raw_text,
                                                  raw_unit=record.raw_unit, conversion=record.conversion))


def _boundary_edition_digest(asset_sha256, declaration, candidate):
    return sha256_json({
        "asset": asset_sha256,
        "label": declaration["edition_label"],
        "vintage": declaration.get("vintage"),
        "crs": candidate.source_crs,
        "gcj02": bool(declaration.get("gcj02", False)),
    })


@transaction.atomic
def _seal_boundary(asset, declaration, candidate, digest, source_id):
    edition, created = BoundaryEdition.objects.get_or_create(digest=digest, defaults={
        "label": declaration["edition_label"], "vintage": declaration.get("vintage"), "source_evidence_id": source_id,
    })
    codes = {feature.code for feature in candidate.features}
    if not created:
        if codes != set(edition.features.values_list("code", flat=True)):
            raise ValueError("该区划版本未完整登记，不能用于导入。")
        return edition
    rows = []
    for feature in candidate.features:
        evidence_id = _persist_evidence(asset, feature.evidence).id if feature.evidence is not None else source_id
        rows.append(BoundaryFeature(edition=edition, code=feature.code, name=feature.name, level=feature.level,
                                    parent_code=feature.parent_code, geometry_wgs84=feature.geometry_wgs84,
                                    evidence_id=evidence_id))
    BoundaryFeature.objects.bulk_create(rows, batch_size=500)
    return edition


def _parse_boundary_window(asset, declaration, parsed, uid):
    candidate = parse_boundary(
        asset,
        declared_crs=declaration.get("crs"),
        gcj02=bool(declaration.get("gcj02", False)),
        edition_label=declaration["edition_label"],
        vintage=declaration.get("vintage"),
        store=_store(),
    )
    edition_evidence_ids = [_persist_evidence(asset, record).id for record in candidate.evidence]
    for issue in candidate.issues:
        _add_issue(parsed, uid, issue.code, issue.message)
    if candidate.status != "ok":
        if any(issue.code == "read_error" for issue in candidate.issues):
            parsed.setdefault("file_failures", []).append(uid)
        for issue in candidate.issues:
            _add_pending(parsed, kind="boundary", uid=uid, code=issue.code, reason=issue.message,
                         detail={"evidence_ids": edition_evidence_ids})
        return sha256_json(["pending", asset.sha256, sorted(i.code for i in candidate.issues)])
    digest = _boundary_edition_digest(asset.sha256, declaration, candidate)
    if not edition_evidence_ids:
        raise ValueError("区划解析没有提供来源证据。")
    edition = _seal_boundary(asset, declaration, candidate, digest, edition_evidence_ids[0])
    parsed.setdefault("boundaries", {})[uid] = {"edition_id": edition.id, "digest": digest}
    return sha256_json(["ok", digest, len(candidate.features)])


def _parse_raster_window(asset, declaration, parsed, uid, heartbeat=None):
    candidate = validate_raster(
        asset,
        declared_crs=declaration.get("crs"),
        year=declaration["year"], product=declaration["product"],
        classes=declaration["classes"], built_class=declaration.get("built_class"),
        store=_store(), heartbeat=heartbeat,
    )
    evidence = _persist_evidence(asset, candidate.evidence)
    for issue in candidate.issues:
        _add_issue(parsed, uid, issue.code, issue.message)
    if candidate.status != "ok":
        for issue in candidate.issues:
            _add_pending(parsed, kind="raster", uid=uid, code=issue.code, reason=issue.message,
                         detail={"evidence_ids": [evidence.id]})
        return sha256_json(["pending", asset.sha256, sorted(i.code for i in candidate.issues)])
    tile = candidate_tile(candidate, asset_id=asset.pk, evidence_id=evidence.pk)
    parsed.setdefault("rasters", {})[uid] = tile
    return sha256_json(tile)


def _parse_terrain_window(asset, declaration, parsed, uid):
    candidate = validate_terrain(_store().path_for(asset.sha256), declaration)
    evidence = _persist_evidence(asset, candidate.evidence)
    for issue in candidate.issues:
        _add_issue(parsed, uid, issue.code, issue.message)
    if candidate.status != "ok":
        for issue in candidate.issues:
            _add_pending(parsed, kind="terrain", uid=uid, code=issue.code, reason=issue.message,
                         detail={"evidence_ids": [evidence.id]})
        return sha256_json(["pending", asset.sha256, sorted(issue.code for issue in candidate.issues)])
    digest = terrain_digest(asset.sha256, declaration, candidate)
    surface, _ = TerrainSurface.objects.get_or_create(digest=digest, defaults={
        "asset_id": asset.pk, "product": candidate.product, "vintage": candidate.vintage,
        "crs": candidate.crs, "width": candidate.width, "height": candidate.height,
        "transform": list(candidate.transform), "bounds_wgs84": list(candidate.bounds_wgs84),
        "nodata": candidate.nodata, "vertical_unit": candidate.vertical_unit,
        "vertical_datum": candidate.vertical_datum, "min_elevation": candidate.min_elevation,
        "max_elevation": candidate.max_elevation, "mean_elevation": candidate.mean_elevation,
        "valid_pixels": candidate.valid_pixels, "source_title": candidate.source_title,
        "source_url": candidate.source_url, "license": candidate.license, "evidence_id": evidence.pk,
    })
    parsed.setdefault("terrains", {})[uid] = {"surface_id": surface.pk, "digest": digest}
    return sha256_json(["ok", digest, candidate.valid_pixels, candidate.bounds_wgs84])


def _resolve_panel_edition(declaration, parsed):
    edition_id = declaration.get("boundary_edition_id")
    if edition_id is not None:
        return BoundaryEdition.objects.filter(pk=edition_id).first()
    boundary_upload = declaration.get("boundary_upload_id")
    if boundary_upload is not None:
        info = parsed.get("boundaries", {}).get(str(boundary_upload))
        if info:
            return BoundaryEdition.objects.filter(pk=info["edition_id"]).first()
    return None


def _parse_panel_window(asset, declaration, parsed, uid, display_name):
    edition = _resolve_panel_edition(declaration, parsed)
    if edition is None:
        _add_issue(parsed, uid, "panel_boundary_unavailable", "面板引用的边界版本不可用。")
        _add_pending(parsed, kind="panel", uid=uid, code="panel_boundary_unavailable",
                     reason="面板引用的边界版本不可用（边界上传未成功解析）。")
        return "no-edition"
    directory = {
        feature.code: {"name": feature.name, "parent_code": feature.parent_code, "level": feature.level}
        for feature in edition.features.only("code", "name", "parent_code", "level")
    }
    preview = read_panel(
        _store().path_for(asset.sha256),
        display_name=display_name,
        declarations=declaration,
        headers_hint=declaration.get("headers_hint"),
    )
    report = panel_candidates(preview, directory=directory, dictionary_version=RULE_VERSION, require_source_context=True)
    if preview.error:
        parsed.setdefault("file_failures", []).append(uid)
    for issue in report.issues:
        _add_issue(parsed, uid, issue.code, issue.message)
    for item in report.pending:
        _add_pending(parsed, kind="panel", uid=uid, code=item.code, reason=item.reason,
                     detail={"sheet": item.sheet, "row": item.row, "column": item.column,
                             "evidence": [asdict(e) for e in item.evidence]})
    observations = []
    for candidate in report.candidates:
        if directory.get(candidate.region_code, {}).get("level") != "county":
            _add_pending(parsed, kind="panel", uid=uid, code="county_not_verified",
                         reason=f"该区划版本不能确认 {candidate.region_code} 为县级区域。")
            continue
        evidence = _persist_panel_evidence(asset, candidate)
        definition = candidate.definition.as_metadata()
        observations.append({
            "region_code": candidate.region_code,
            "boundary_edition_id": edition.id,
            "year": candidate.year,
            "indicator_key": candidate.field,
            "definition": definition, "definition_digest": sha256_json({"indicator": candidate.field, **definition}),
            "unit": canonical_unit(candidate.field),
            "value_text": candidate.value_text,
            "evidence_ids": [evidence.id],
        })
    parsed.setdefault("panels", {})[uid] = {
        "edition_id": edition.id, "observations": observations,
    }
    return sha256_json(["ok", edition.id, len(observations), len(report.pending)])


def _make_parse_window(batch, upload, heartbeat):
    uid = str(upload.pk)
    declaration = dict(batch.declarations.get(uid) or {})
    # 顶层人工映射（按上传 ID）并入该上传的解析口径；声明内映射优先保留
    human_mappings = (batch.mappings or {}).get(uid) or {}
    if human_mappings:
        merged = dict(declaration.get("mappings") or {})
        merged.update(human_mappings)
        declaration["mappings"] = merged
    kind = declaration.get("kind")
    display_name = upload.filename

    def window(parsed):
        asset = upload.asset
        if asset is None:
            _add_issue(parsed, uid, "upload_not_archived", "原件未归档。")
            parsed.setdefault("file_failures", []).append(uid)
            return "not-archived"
        start = len(parsed.get("pending", []))
        try:
            if kind == "boundary":
                return _parse_boundary_window(asset, declaration, parsed, uid)
            if kind == "raster":
                return _parse_raster_window(asset, declaration, parsed, uid, heartbeat)
            if kind == "terrain":
                return _parse_terrain_window(asset, declaration, parsed, uid)
            return _parse_panel_window(asset, declaration, parsed, uid, display_name)
        except (ValueError, RasterioIOError) as exc:
            from apps.jobs.worker import sanitize_error_message

            reason = "无法读取归档 GeoTIFF。" if isinstance(exc, RasterioIOError) else sanitize_error_message(exc)
            parsed.setdefault("file_failures", []).append(uid)
            _add_issue(parsed, uid, "parse_error", reason)
            _add_pending(parsed, kind=kind, uid=uid, code="parse_error", reason=reason)
            return "parse-error"
        finally:
            for entry in parsed.get("pending", [])[start:]:
                entry["asset_sha256"] = asset.pk

    return window


def _lease_heartbeat(job):
    from apps.jobs import worker

    next_at = monotonic() + 30

    def ensure_lease():
        nonlocal next_at
        if monotonic() >= next_at:
            if not worker.renew_lease(job):
                raise worker.JobFailure("job_lease_lost", "栅格扫描期间租约失效，停止处理。")
            next_at = monotonic() + 30

    return ensure_lease


def _windows_for(batch, heartbeat):
    uploads = UploadSession.objects.filter(pk__in=batch.upload_ids).select_related("asset")
    by_uid = {str(upload.pk): upload for upload in uploads}
    ordered = sorted(
        batch.upload_ids,
        key=lambda uid: (KIND_RANK.get((batch.declarations.get(uid) or {}).get("kind"), 9), uid),
    )
    windows = []
    for uid in ordered:
        upload = by_uid.get(uid)
        if upload is None:
            continue
        windows.append((f"parse:{uid}", _make_parse_window(batch, upload, heartbeat)))
    return windows


# —— worker handler：归并与发布 ——

def _staged_observations(parsed):
    return [Observation(**{**item, "evidence_ids": tuple(item["evidence_ids"])})
            for info in parsed.get("panels", {}).values() for item in info["observations"]]


def _prepare_import(batch, parsed, parent, observations, blocked):
    new_boundary_ids = sorted({info["edition_id"] for info in parsed.get("boundaries", {}).values()})
    new_terrain_ids = sorted({info["surface_id"] for info in parsed.get("terrains", {}).values()})
    manifest = parent.manifest
    boundaries = sorted(set(manifest.get("boundaries", [])) | set(new_boundary_ids))
    terrains = sorted(set(manifest.get("terrain", [])) | set(new_terrain_ids))
    if not {row.boundary_edition_id for row in observations} <= set(boundaries):
        from apps.jobs.worker import JobFailure

        raise JobFailure("catalog_changed", "当前目录不再包含面板的区划版本，导入未发布。")
    raster = merge_raster_tiles(parent, parsed.get("rasters", {}))
    prepared = prepare_catalog(
        parent=parent, observations=observations, boundaries=boundaries, rasters=raster.scene_ids,
        terrains=terrains, action="publish", reason=f"导入批次 #{batch.pk}", blocked_keys=blocked,
    )
    panel = panel_receipt(parent, observations, prepared)
    accepted_refs = {
        "panel": panel.refs, "boundaries": new_boundary_ids, "rasters": raster.admitted_scene_ids,
        "raster_tiles": raster.admitted_tiles, "terrain": new_terrain_ids,
    }
    if prepared.changed:
        inputs = {**manifest.get("accepted_inputs", {}), batch.input_digest: batch.pk}
        prepared = replace(prepared, manifest={**prepared.manifest, "accepted_inputs": inputs})
    pending = list(parsed.get("pending", [])) + raster.pending
    issues = list(parsed.get("issues", []))
    failed = len(parsed.get("file_failures", []))
    conflicts = len(prepared.conflicts)
    outcome = "unchanged"
    if failed == len(batch.upload_ids):
        outcome = "failed"
    elif prepared.changed:
        outcome = "published"
    elif pending or conflicts:
        outcome = "review_required"
    counts = {
        "uploads": len(batch.upload_ids), "boundaries": len(new_boundary_ids),
        "rasters": len(raster.admitted_tiles), "terrain_surfaces": len(new_terrain_ids),
        "panels": len(parsed.get("panels", {})),
        "facts": panel.additions, "source_merges": panel.source_merges, "duplicates": panel.duplicates,
        "conflicts": conflicts, "pending": len(pending), "issues": len(issues),
        "failed_files": failed, "outcome": outcome,
    }
    return prepared, accepted_refs, counts, {"issues": issues, "pending": pending, "basis_snapshot_id": parent.pk}


def _complete_batch_and_job(job, batch, result, accepted_refs, issue_refs, counts):
    from apps.jobs import worker

    total = len(batch.upload_ids) + 1
    failed = counts["outcome"] == "failed"
    terminal = "failed" if failed else "succeeded"
    status_fields = ({"error": {"code": "no_readable_uploads", "message": "本批原件均未能解析；原件已保留。"}}
                     if failed else {"result": {"batch_id": batch.pk, "snapshot_id": result.snapshot_id,
                                                 "revision": result.revision, "conflicts": result.conflicts}})
    updated = Job.objects.filter(
        pk=job.pk, status="running", lease_token=job.lease_token, lease_until__gt=timezone.now(),
    ).update(status=terminal, stage="parse_failed" if failed else "publish", completed=total - int(failed),
             total=total, lease_token=None, lease_until=None, **status_fields)
    if updated != 1:
        raise worker.JobFailure("job_lease_lost", "租约已失效，发布回滚。")
    ImportBatch.objects.filter(pk=batch.pk).update(
        status=terminal, counts=counts, issue_refs=issue_refs,
        accepted_refs=accepted_refs, result_snapshot_id=result.snapshot_id,
    )


@transaction.atomic
def _commit_import(job, batch, head, staged, observations, blocked, publication_guard):
    from apps.jobs import worker

    if not worker.renew_lease(job):  # first write serializes this claim and review edits
        raise worker.JobFailure("job_lease_lost", "租约已失效，停止处理。")
    if not CatalogHead.objects.filter(pk=1, revision=head.revision).exists() or blocked_choice_keys(observations) != blocked:
        raise StaleCatalog("catalog or conflict basis has changed")
    if publication_guard is not None:
        publication_guard(job, batch, head)
    prepared, accepted_refs, counts, issue_refs = staged
    issue_refs["conflicts"] = record_conflict_receipts(prepared.conflicts)
    result = publish_catalog(replace(prepared, conflicts=()), expected_revision=head.revision, actor=job.owner)
    result = replace(result, conflicts=len(issue_refs["conflicts"]))
    _complete_batch_and_job(job, batch, result, accepted_refs, issue_refs, counts)
    if counts["outcome"] != "failed":
        worker.record_checkpoint(job, "publish", digest=sha256_json([result.snapshot_id, result.revision]))


def _publish_prepared(job, batch, parsed, *, publication_guard=None):
    """发布窗口：核验租约与基线 revision，独立增量重归并，人工切换则失败。"""
    from apps.jobs import worker

    observations = _staged_observations(parsed)
    for attempt in range(PUBLISH_ATTEMPTS):
        try:
            if not worker.renew_lease(job):
                raise worker.JobFailure("job_lease_lost", "租约已失效，停止处理。")
            head = CatalogHead.objects.select_related("snapshot").get(pk=1)
            if _manual_switch_since(batch.base_revision, head.revision):
                raise worker.JobFailure("catalog_changed", "目录已被人工切换，未发布本次导入。")
            blocked = blocked_choice_keys(observations)
            staged = _prepare_import(batch, parsed, head.snapshot, observations, blocked)
            _commit_import(job, batch, head, staged, observations, blocked, publication_guard)
            return
        except StaleCatalog:
            continue
        except OperationalError as exc:
            if not is_busy(exc):
                raise
            retry_pause(attempt)
    raise worker.JobFailure("catalog_busy", "目录持续变化或繁忙，导入未发布；请稍后重试。")


# —— 入口 ——

@transaction.atomic
def _start_import(job, batch, total):
    from apps.jobs import worker

    if not worker.update_progress(job, stage="check_inputs", completed=0, total=total):
        raise worker.JobFailure("job_lease_lost", "租约已失效，停止处理。")
    ImportBatch.objects.filter(pk=batch.pk).update(status="running")


@transaction.atomic
def _save_window(job, batch, parsed, window_key, digest, completed, total):
    from apps.jobs import worker

    if not worker.update_progress(job, stage=window_key, completed=completed, total=total):
        raise worker.JobFailure("job_lease_lost", "租约已失效，停止处理。")
    ImportBatch.objects.filter(pk=batch.pk).update(parsed=parsed)
    worker.record_checkpoint(job, window_key, digest=digest)


@transaction.atomic
def _fail_import(job, batch, code, message):
    from apps.jobs import worker

    if worker.fail(job.pk, job.lease_token, code, worker.sanitize_error_message(message), timezone.now()):
        ImportBatch.objects.filter(pk=batch.pk, status="running").update(status="failed")


def run_import(job, payload, *, publication_guard=None):
    """Publish with this claim, plus any caller's mandatory publication-time authorization."""
    from apps.jobs import worker

    batch = ImportBatch.objects.filter(pk=payload.get("batch_id")).first()
    if batch is None:
        raise worker.JobFailure("batch_missing", "导入批次不存在。")
    if batch.job_id != job.pk:
        raise worker.JobFailure("job_mismatch", "批次与任务不匹配。")
    if batch.status == "succeeded":
        # Defensive recovery from old intermediate builds; still fenced to this claim.
        return {"batch_id": batch.pk, "snapshot_id": batch.result_snapshot_id}
    total = len(batch.upload_ids) + 1
    _start_import(job, batch, total)
    parsed = dict(batch.parsed or {})
    try:
        windows = _windows_for(batch, _lease_heartbeat(job))
        if len(windows) != len(batch.upload_ids):
            raise worker.JobFailure("upload_missing", "导入所需归档上传不存在。")
        done = worker.checkpoint_keys(job)
        for completed, (window_key, window_fn) in enumerate(windows, start=1):
            if window_key in done:
                continue
            if not worker.renew_lease(job):
                raise worker.JobFailure("job_lease_lost", "租约已失效，停止处理。")
            digest = window_fn(parsed)
            _save_window(job, batch, parsed, window_key, digest, completed, total)
        _publish_prepared(job, batch, parsed, publication_guard=publication_guard)
    except worker.JobFailure as exc:
        _fail_import(job, batch, exc.code, exc.message)
        raise
    except ValueError as exc:
        _fail_import(job, batch, "batch_failed", str(exc))
        raise worker.JobFailure("batch_failed", str(exc)) from exc
    except Exception:
        _fail_import(job, batch, "batch_failed", "导入计算或存储失败，请查看本地工作进程日志。")
        raise
    return None
