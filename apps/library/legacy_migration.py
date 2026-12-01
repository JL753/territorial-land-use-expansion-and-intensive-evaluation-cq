"""Archive proven Plan 1 sources and reparse explicitly identified inputs with the normal worker."""
from io import BytesIO
from uuid import NAMESPACE_URL, uuid5

from django.test.utils import override_settings

from apps.jobs.worker import run_job
from apps.library import import_pipeline as imports
from apps.library.legacy_inventory import retained_geometry
from apps.library.models import Asset, Evidence, ImportBatch, UploadSession
from apps.library.serializers import DeclarationSerializer

VERSION = "plan1-migration-v1"


def _legacy_asset(item, store):
    if item.source is not None:
        if item.source.is_symlink():
            raise ValueError("source changed after inventory")
        with item.source.open("rb") as stream:
            stored = store.put(stream)
        if stored.sha256 != item.row["expected_sha256"]:
            raise ValueError("source digest changed after inventory")
        source = "original"
    else:
        geometry = retained_geometry(item.version)
        if geometry is None:
            return None, None
        stored = store.put(BytesIO(geometry))
        source = "retained_geometry"
    asset, _ = Asset.objects.get_or_create(sha256=stored.sha256, defaults={"byte_size": stored.byte_size})
    if asset.byte_size != stored.byte_size:
        raise ValueError("invalid asset size")
    location = {"legacy_ref": item.row["legacy_ref"], "source": source, "filename": item.row["filename"]}
    Evidence.objects.get_or_create(fingerprint=imports.sha256_json([asset.pk, location, VERSION]), defaults={
        "asset": asset, "location": location, "raw_text": item.row["filename"], "rule_version": VERSION,
    })
    return asset, source


def _declaration(item, source, overrides, editions):
    kind = item.version.kind
    manifest = item.version.manifest if isinstance(item.version.manifest, dict) else {}
    values = dict(overrides)
    values["kind"] = kind
    if kind == "boundary":
        values.setdefault("edition_label", f"Plan 1 #{item.version.pk} {item.version.label}"[:128])
        if source == "retained_geometry":
            values.update(crs="EPSG:4326", gcj02=False)
        else:
            values.setdefault("gcj02", manifest.get("gcj02", False))
    elif kind == "panel":
        old_edition = values.pop("boundary_version_id", None)
        if old_edition is not None:
            if type(old_edition) is not int or "boundary_edition_id" in values:
                raise ValueError("ambiguous boundary declaration")
            values["boundary_edition_id"] = editions.get(old_edition)
        if not values.get("boundary_edition_id"):
            return None, "boundary_identity_requires_review"
        if not values.get("price_basis"):
            return None, "panel_price_basis_requires_review"
    elif kind == "raster":
        if not values.get("product") or not values.get("classes"):
            return None, "raster_legend_requires_review"
        values.setdefault("year", manifest.get("year"))
        values.setdefault("built_class", manifest.get("class_code"))
    serializer = DeclarationSerializer(data=values)
    if (set(values) - set(serializer.fields)) or not serializer.is_valid():
        return None, "legacy_declaration_invalid"
    return dict(serializer.validated_data), None


def _import_asset(item, *, actor, asset, source, declaration):
    key = uuid5(NAMESPACE_URL, f"{VERSION}:upload:{actor.pk}:{item.version.pk}:{asset.pk}")
    filename = item.row["filename"] or f"plan1-{item.version.pk}"
    if source == "retained_geometry":
        filename = f"plan1-retained-{item.version.pk}.geojson"
    UploadSession.objects.get_or_create(pk=key, defaults={
        "owner": actor, "asset": asset, "filename": filename,
        "byte_size": asset.byte_size, "part_size": 1, "status": "complete",
    })
    uid = str(key)
    request_id = uuid5(NAMESPACE_URL, f"{VERSION}:import:{uid}:{imports.sha256_json(declaration)}")
    upl, decl, mappings = imports.validate_import_body(
        request_id=request_id, upload_ids=[uid], declarations={uid: declaration}, mappings={},
        reapply=False, expected_revision=None,
    )
    sessions = imports.validate_import_state(user=actor, upload_ids=upl, declarations=decl)
    result = imports.queue_import(
        owner=actor, request_id=request_id,
        request_digest=imports.compute_request_digest(request_id=request_id, upload_ids=upl, declarations=decl,
                                                     mappings=mappings, reapply=False, expected_revision=None),
        input_digest=imports.compute_input_digest(sessions=sessions, upload_ids=upl, declarations=decl, mappings=mappings),
        upload_ids=upl, declarations=decl, mappings=mappings, rule_version=imports.RULE_VERSION,
    )
    batch = ImportBatch.objects.get(pk=result["batch_id"])
    if batch.owner_id == actor.pk and batch.status == "queued":
        with override_settings(LAND_AI_MAPPING="0"):
            run_job(batch.job_id)
        batch.refresh_from_db()
    return batch


def apply_inventory(items, *, store, actor, declarations):
    editions, results = {}, []
    for item in items:
        row = {**item.row, "limitations": list(item.row["limitations"]), "asset_sha256": None}
        results.append(row)
        try:
            asset, source = _legacy_asset(item, store)
            if asset is None:
                continue
            row.update(asset_sha256=asset.sha256, archived_as=source)
            declaration, limitation = _declaration(item, source, declarations.get(str(item.version.pk), {}), editions)
            if limitation:
                row["limitations"].append(limitation)
                continue
            batch = _import_asset(item, actor=actor, asset=asset, source=source, declaration=declaration)
        except imports.ImportProblem as exc:
            row["limitations"].append(exc.code)
            continue
        except imports.ReapplyRequired:
            row["limitations"].append("reapply_required")
            continue
        except (ValueError, OSError):
            row["limitations"].append("legacy_source_or_declaration_invalid")
            continue
        row.update(batch_id=batch.pk, batch_status=batch.status, snapshot_id=batch.result_snapshot_id)
        if batch.status != "succeeded":
            row["limitations"].append("not_admitted")
        if batch.counts.get("pending") or batch.counts.get("conflicts"):
            row["limitations"].append("batch_requires_review")
        accepted = batch.accepted_refs.get("boundaries", ())
        if item.version.kind == "boundary" and len(accepted) == 1:
            editions[item.version.pk] = accepted[0]
    return results
