import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from apps.library.archive import ArchiveStore


class ArchiveTests(TestCase):
    def _store(self, max_bytes=64 * 1024**3):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return ArchiveStore(Path(tmp.name), max_bytes=max_bytes)

    def test_content_is_kept_and_reused(self):
        store = self._store()
        a = store.put(BytesIO(b"A"))
        b = store.put(BytesIO(b"B"))
        self.assertNotEqual(a.sha256, b.sha256)
        again = store.put(BytesIO(b"A"))
        self.assertEqual(again.sha256, a.sha256)
        self.assertEqual(again.byte_size, 1)
        self.assertEqual(store.path_for(a.sha256).read_bytes(), b"A")
        self.assertEqual(store.path_for(b.sha256).read_bytes(), b"B")

    def test_identical_bytes_dedupe_to_one_blob(self):
        store = self._store()
        a = store.put(BytesIO(b"A"))
        store.put(BytesIO(b"B"))
        store.put(BytesIO(b"A"))
        blobs = [p for p in (store.root / "blobs").rglob("*") if p.is_file()]
        self.assertEqual(len(blobs), 2)
        self.assertEqual(store.path_for(a.sha256).read_bytes(), b"A")

    def test_path_for_places_blob_inside_root(self):
        store = self._store()
        digest = "ab" * 32
        path = store.path_for(digest)
        self.assertEqual(path, store.root / "blobs" / "ab" / digest)
        self.assertEqual(store.path_for("0" * 64).name, "0" * 64)

    def test_path_for_rejects_bad_digests(self):
        store = self._store()
        for bad in (
            "",
            "abc",
            "g" * 64,
            "AB" * 32,
            "0" * 63,
            "0" * 65,
            "0" * 62 + "/a",
            "../" + "0" * 62,
            "0" * 63 + ".txt",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    store.path_for(bad)

    def test_suffix_and_name_tricks_cannot_escape_root(self):
        store = self._store()
        digest = "cd" * 32
        path = store.path_for(digest)
        self.assertEqual(path.parent, store.root / "blobs" / "cd")
        self.assertIn(store.root, path.parents)
        self.assertNotIn("staging", path.parts)

    def test_oversize_raises(self):
        store = self._store(max_bytes=5)
        with self.assertRaises(ValueError):
            store.put(BytesIO(b"abcdef"))

    def test_put_streams_multi_chunk_content(self):
        store = self._store()
        content = b"0123456789abcdef" * (2 * 1024 * 1024 // 16)
        stored = store.put(BytesIO(content))
        self.assertEqual(store.path_for(stored.sha256).read_bytes(), content)

    def test_put_rejects_collision_with_different_content(self):
        store = self._store()
        digest = hashlib.sha256(b"A").hexdigest()
        path = store.path_for(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"B")
        with self.assertRaises(ValueError):
            store.put(BytesIO(b"A"))

    def test_put_accepts_pre_existing_identical_blob(self):
        store = self._store()
        digest = hashlib.sha256(b"A").hexdigest()
        path = store.path_for(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"A")
        stored = store.put(BytesIO(b"A"))
        self.assertEqual(stored.sha256, digest)
        self.assertEqual(stored.byte_size, 1)
