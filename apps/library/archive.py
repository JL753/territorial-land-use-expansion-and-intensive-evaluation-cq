"""Content-addressed private file store.

Blobs live under root/blobs/<first2>/<sha256>; the digest is the only input
that ever becomes a path. External filenames never do.
"""
import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO

READ_CHUNK_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = 64 * 1024**3
DIGEST_RE = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class StoredAsset:
    sha256: str
    byte_size: int


class ArchiveStore:
    def __init__(self, root: Path, max_bytes: int = MAX_ARCHIVE_BYTES):
        self.root = Path(root)
        self.max_bytes = max_bytes

    def path_for(self, sha256: str) -> Path:
        if not DIGEST_RE.fullmatch(sha256):
            raise ValueError("invalid asset digest")
        return self.root / "blobs" / sha256[:2] / sha256

    def put(self, stream: BinaryIO) -> StoredAsset:
        """Stream content to the store and publish it content-addressed.

        Bytes go to a private temp file under root/staging, are flushed and
        synced, then hard-linked without overwriting to the blob path. A
        collision is only accepted when the existing object is a regular file
        whose size and re-hashed digest match exactly. Only the temp file this
        call created is ever removed.
        """
        stage = self.root / "staging"
        stage.mkdir(parents=True, exist_ok=True)
        digest, size = hashlib.sha256(), 0
        with NamedTemporaryFile(dir=stage, delete=False) as handle:
            temporary = Path(handle.name)
        try:
            with temporary.open("wb") as target:
                for part in iter(lambda: stream.read(READ_CHUNK_BYTES), b""):
                    size += len(part)
                    if size > self.max_bytes:
                        raise ValueError("asset exceeds configured limit")
                    digest.update(part)
                    target.write(part)
                target.flush()
                os.fsync(target.fileno())
            result = StoredAsset(digest.hexdigest(), size)
            destination = self.path_for(result.sha256)
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(temporary, destination)
            except FileExistsError:
                self._verify_existing(destination, result)
            except OSError as exc:
                raise ValueError("library volume does not support hard links") from exc
            return result
        finally:
            temporary.unlink(missing_ok=True)

    def _verify_existing(self, destination: Path, expected: StoredAsset) -> None:
        if (
            destination.is_symlink()
            or not destination.is_file()
            or destination.stat().st_size != expected.byte_size
        ):
            raise ValueError("inconsistent archived object")
        with destination.open("rb") as existing:
            if hashlib.file_digest(existing, "sha256").hexdigest() != expected.sha256:
                raise ValueError("archived digest mismatch")
