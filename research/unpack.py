"""Export the 12 source files from a local library by verified content ID."""

from pathlib import Path
import hashlib, json, shutil, sys

root, dest = map(Path, sys.argv[1:])
dest.mkdir(parents=True, exist_ok=False)
for name, digest in json.loads(
    Path(__file__).with_name("assets.json").read_text()
).items():
    file = root / "blobs" / digest[:2] / digest
    with file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(name)
    shutil.copyfile(file, dest / name)
