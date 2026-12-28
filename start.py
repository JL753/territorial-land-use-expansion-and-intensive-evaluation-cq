"""Build the local workspace when its inputs change. Python 3.12, no global pip installs."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
FRONT = ROOT / "frontend"
ENV = ROOT / ".land-runtime"
WIN = os.name == "nt"


def fingerprint(files, root):
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda p: p.relative_to(root).as_posix()):
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def ui_digest():
    files = [*FRONT.glob("*.ts"), *FRONT.glob("*.json"), FRONT / "index.html"]
    for name in ("public", "src"):
        files.extend((FRONT / name).rglob("*"))
    return fingerprint(files, FRONT)


def matches(marker, expected):
    return marker.is_file() and marker.read_text(encoding="ascii").strip() == expected


def build_frontend():
    dist = FRONT / "dist"
    marker = dist / ".source-version"
    digest = ui_digest()
    if matches(marker, digest) and all((dist / path).is_file() for path in (
            "index.html", "shell-assets.json", "land-shell-worker.js", "atlas/studio.js", "atlas/skyline.png")):
        return
    npm = shutil.which("npm.cmd" if WIN else "npm")
    if not npm:
        raise SystemExit("请先安装 Node.js 22.12 或更新版本，并重新打开启动程序。")
    lock = fingerprint([FRONT / "package-lock.json", FRONT / "package.json"], FRONT)
    installed = ENV / "node-lock"
    if not matches(installed, lock) or not (FRONT / "node_modules/vite").is_dir():
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONT, check=True)
        installed.write_text(lock, encoding="ascii")
    subprocess.run([npm, "run", "build"], cwd=FRONT, check=True)
    marker.write_text(digest, encoding="ascii")


def main():
    if sys.version_info < (3, 12):
        raise SystemExit("请使用 Python 3.12 运行。")
    python = ENV / ("Scripts/python.exe" if WIN else "bin/python")
    if not python.is_file():
        print("正在建立独立 Python 环境…", flush=True)
        venv.create(ENV, with_pip=True)
    requirements = ROOT / "requirements.txt"
    digest = fingerprint([requirements], ROOT)
    marker = ENV / "python-lock"
    if not matches(marker, digest):
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(requirements)], check=True)
        marker.write_text(digest, encoding="ascii")
    args = sys.argv[1:] if sys.argv[1:] == ["--create-admin"] else []
    if not args:
        build_frontend()
    subprocess.run([str(python), "-X", "utf8", "run_private.py", *args], cwd=ROOT, check=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except KeyboardInterrupt:
        sys.exit(130)
