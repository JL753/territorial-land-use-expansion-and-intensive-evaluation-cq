"""Verifiable chunked upload sessions: receive parts, then archive once."""
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.library.archive import MAX_ARCHIVE_BYTES, ArchiveStore, DIGEST_RE
from apps.library.models import Asset, UploadPart, UploadSession

READ_CHUNK_BYTES = 1024 * 1024
DEFAULT_PART_SIZE = 16 * 1024**2


class UploadProblem(Exception):
    """A validation or conflict failure mapped to an API error response."""

    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def active_part_size() -> int:
    # settings.py 已把环境变量解析为 int（坏值直接 ImproperlyConfigured），这里只做下限保护
    return max(1, getattr(settings, "LAND_UPLOAD_PART_SIZE", DEFAULT_PART_SIZE))


def part_count(byte_size: int, part_size: int) -> int:
    return (byte_size + part_size - 1) // part_size


def expected_part_length(byte_size: int, part_size: int, index: int) -> int:
    return min(part_size, byte_size - index * part_size)


def library_root() -> Path:
    return Path(settings.LAND_LIBRARY_ROOT)


def uploads_dir(root: Path, upload_id) -> Path:
    return root / "uploads" / str(upload_id)


def part_path(root: Path, upload_id, index: int) -> Path:
    return uploads_dir(root, upload_id) / str(index)


def create_session(*, owner, filename, byte_size, part_size) -> UploadSession:
    return UploadSession.objects.create(
        owner=owner, filename=filename, byte_size=byte_size, part_size=part_size,
    )


def session_for_owner(upload_id, owner) -> UploadSession:
    try:
        session = UploadSession.objects.get(pk=upload_id)
    except UploadSession.DoesNotExist:
        raise UploadProblem("unknown_upload", "上传不存在。", 404) from None
    if session.owner_id != owner.pk:
        raise UploadProblem("forbidden", "无权操作该上传。", 403)
    return session


def store_part(*, session, index, claimed_sha256, stream_read, root) -> bool:
    """Stream one part to a private file and record it.

    Returns True when the part was newly stored and False for an idempotent
    repeat. Reads are bounded by the expected length plus one byte; the body
    is never buffered whole and never passes through JSON/form parsers.
    """
    if session.status != "open":
        raise UploadProblem("upload_not_open", "上传状态不允许写入分片。", 409)
    if not 0 <= index < part_count(session.byte_size, session.part_size):
        raise UploadProblem("part_index_invalid", "分片编号超出范围。", 400)
    if not DIGEST_RE.fullmatch(claimed_sha256):
        raise UploadProblem("part_digest_invalid", "X-Chunk-SHA256 摘要无效。", 400)
    expected = expected_part_length(session.byte_size, session.part_size, index)
    target = part_path(root, session.pk, index)
    directory = target.parent
    directory.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    temporary = None
    try:
        with NamedTemporaryFile(dir=directory, delete=False) as handle:
            temporary = Path(handle.name)
        with temporary.open("wb") as out:
            while True:
                chunk = stream_read(min(READ_CHUNK_BYTES, expected + 1 - size))
                if not chunk:
                    break
                size += len(chunk)
                if size > expected:
                    raise UploadProblem("part_length_mismatch", "分片长度超过预期。", 400)
                digest.update(chunk)
                out.write(chunk)
        if size != expected:
            raise UploadProblem("part_length_mismatch", "分片长度不足。", 400)
        if digest.hexdigest() != claimed_sha256:
            raise UploadProblem("part_digest_mismatch", "分片内容与声明的 SHA-256 不符。", 400)
        stored = _record_part(session, index, claimed_sha256, size, temporary, target)
        if stored:
            temporary = None  # 已随记录落盘并 os.replace 移走
        return stored
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _publish_part_file(temporary, target) -> None:
    try:
        os.replace(temporary, target)
    except OSError as exc:
        raise UploadProblem(
            "upload_transient", "写入分片时发生临时 I/O 错误，可稍后重试。", 409
        ) from exc


def _record_part(session, index, sha256_hex, size, temporary, target) -> bool:
    existing = UploadPart.objects.filter(upload=session, index=index).first()
    if existing is not None:
        if existing.sha256 == sha256_hex and existing.byte_size == size:
            # 自愈：仅当分片文件确实缺失时才写回；存在时保持不动，避免与
            # 并发 complete 持有的打开句柄在 Windows 上冲突（replace 失败）
            if not target.exists():
                _publish_part_file(temporary, target)
            return False
        raise UploadProblem("part_conflict", "该分片已存在且内容不同。", 409)
    try:
        with transaction.atomic():
            if not UploadSession.objects.filter(pk=session.pk, status="open").exists():
                raise UploadProblem("upload_not_open", "上传状态不允许写入分片。", 409)
            UploadPart.objects.create(
                upload=session, index=index, sha256=sha256_hex, byte_size=size,
            )
            _publish_part_file(temporary, target)
    except IntegrityError:
        existing = UploadPart.objects.filter(upload=session, index=index).first()
        if existing is not None and existing.sha256 == sha256_hex and existing.byte_size == size:
            return False
        raise UploadProblem("part_conflict", "该分片已存在且内容不同。", 409) from None
    return True


class _ChainedParts:
    """One readable stream over the stored part files in index order.

    Each part's actual digest and length are re-verified while it is read, so
    corrupted or missing storage can never be published as an asset.
    """

    def __init__(self, paths, expected):
        self._parts = list(zip(paths, expected))
        self._file = None
        self._hasher = hashlib.sha256()
        self._count = 0
        self._expected = (None, 0)

    def read(self, size):
        data = bytearray()
        while len(data) < size and (self._file is not None or self._parts):
            if self._file is None:
                self._open_next()
            try:
                chunk = self._file.read(size - len(data))
            except OSError as exc:
                raise UploadProblem(
                    "upload_transient", "读取分片时发生临时 I/O 错误，可稍后重试。", 409
                ) from exc
            if not chunk:
                self._close_current()
                continue
            data.extend(chunk)
            self._hasher.update(chunk)
            self._count += len(chunk)
            if self._count > self._expected[1]:
                raise UploadProblem("upload_corrupt", "存储的分片大小异常。", 409)
        return bytes(data)

    def close(self):
        if self._file is not None:
            try:
                self._file.close()
            except OSError:
                pass
            self._file = None

    def _open_next(self):
        path, self._expected = self._parts.pop(0)
        self._hasher = hashlib.sha256()
        self._count = 0
        try:
            self._file = path.open("rb")
        except OSError as exc:
            raise UploadProblem(
                "upload_transient", "读取分片时发生临时 I/O 错误，可稍后重试。", 409
            ) from exc

    def _close_current(self):
        file, self._file = self._file, None
        try:
            file.close()
        except OSError as exc:
            raise UploadProblem(
                "upload_transient", "读取分片时发生临时 I/O 错误，可稍后重试。", 409
            ) from exc
        sha256_hex, length = self._expected
        if self._hasher.hexdigest() != sha256_hex or self._count != length:
            raise UploadProblem("upload_corrupt", "存储的分片与登记摘要不符。", 409)


def complete_upload(*, session, root) -> UploadSession:
    """Archive a finished session and mark it complete, idempotently.

    Every part must be present with the recorded digest/length matching the
    expected sequence; parts are streamed in order through the ArchiveStore
    without assembling the asset in memory. Concurrent completes compute the
    same digest and the session is finalised with a compare-and-set update.

    Failure handling: a digest/length mismatch of stored parts rejects the
    session as terminal (upload_corrupt); a failing ArchiveStore rejects it
    too (archive_failed, 500). Transient I/O errors (upload_transient, 409)
    leave the session open so the owner can retry without re-uploading
    already stored parts.
    """
    if session.status == "complete":
        return session
    if session.status == "rejected":
        raise UploadProblem("upload_rejected", "上传已被拒绝，无法完成。", 409)
    count = part_count(session.byte_size, session.part_size)
    recorded = {part.index: part for part in session.parts.all()}
    expected = []
    for index in range(count):
        part = recorded.get(index)
        length = expected_part_length(session.byte_size, session.part_size, index)
        if part is None or not DIGEST_RE.fullmatch(part.sha256) or part.byte_size != length:
            raise UploadProblem("upload_missing_parts", "分片不完整，无法完成上传。", 409)
        expected.append((part.sha256, part.byte_size))
    paths = [part_path(root, session.pk, index) for index in range(count)]
    chained = _ChainedParts(paths, expected)
    try:
        stored = ArchiveStore(root, max_bytes=MAX_ARCHIVE_BYTES).put(chained)
    except UploadProblem as exc:
        if exc.code != "upload_transient":
            _reject_session(session)
        raise
    except ValueError as exc:
        _reject_session(session)
        raise UploadProblem("archive_failed", f"归档失败：{exc}", 500) from exc
    finally:
        chained.close()
    asset = _dedupe_asset(stored)
    return _finalize_session(session, asset)


def _reject_session(session) -> None:
    """Reject once, without ever overwriting a completed session."""
    UploadSession.objects.filter(pk=session.pk, status="open").update(status="rejected")
    session.status = "rejected"


def _dedupe_asset(stored) -> Asset:
    existing = Asset.objects.filter(sha256=stored.sha256).first()
    if existing is not None:
        if existing.byte_size != stored.byte_size:
            raise UploadProblem("upload_corrupt", "资产记录不一致。", 409)
        return existing
    try:
        return Asset.objects.create(sha256=stored.sha256, byte_size=stored.byte_size)
    except IntegrityError:
        return Asset.objects.get(sha256=stored.sha256)


def _finalize_session(session, asset) -> UploadSession:
    with transaction.atomic():
        updated = UploadSession.objects.filter(pk=session.pk, status="open").update(
            status="complete", asset=asset,
        )
        if updated == 1:
            session.refresh_from_db()
            return session
    session.refresh_from_db()
    if session.status == "complete":
        return session  # 并发完成引用同一摘要
    if session.status == "rejected":
        raise UploadProblem("upload_rejected", "上传已被拒绝，无法完成。", 409)
    raise UploadProblem("upload_missing_parts", "上传状态已变化，无法完成。", 409)
