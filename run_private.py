"""Local-only server and worker for both a clean clone and the private research pack."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"

# Match the archived cloud preview state on a clean local launch.
# Set LAND_START_PATH=/ to open the live data-library workspace instead.
DEFAULT_START_PATH = (
    "/?source=archive&style=jade&page=25&county=500101"
    "&year=2023&metric=1&weight=entropy&run=1&view=3d"
)



def prepare_state():
    # Never combine one database with the blobs of another installation.
    db, library = os.getenv("LAND_DB_PATH"), os.getenv("LAND_LIBRARY_ROOT")
    if bool(db) != bool(library):
        sys.exit("请同时配置 LAND_DB_PATH 和 LAND_LIBRARY_ROOT，或同时取消这两项配置。")
    state = ROOT / "state"
    if not db and not (state / "db.sqlite3").exists():
        if (ROOT / "private/db.sqlite3").is_file():
            state = ROOT / "private"
        elif (ROOT / "db.sqlite3").is_file():
            db, library = str(ROOT / "db.sqlite3"), str(ROOT / "inputs/library")
    db = Path(db or state / "db.sqlite3").resolve()
    library = Path(library or state / "library").resolve()
    if not db.exists() and (library / "blobs").is_dir() and any((library / "blobs").iterdir()):
        sys.exit("资料目录已有文件但未找到数据库，请检查配套目录。")
    db.parent.mkdir(parents=True, exist_ok=True)
    key_dir = ROOT / "state"
    key_dir.mkdir(mode=0o700, exist_ok=True)
    key = key_dir / "secret"
    if not key.exists():
        with open(key, "x", encoding="ascii", opener=lambda path, flags: os.open(path, flags, 0o600)) as handle:
            handle.write(secrets.token_urlsafe(64))
    os.environ.update(
        LAND_DB_PATH=str(db), LAND_LIBRARY_ROOT=str(library),
        DJANGO_SECRET_KEY=key.read_text(encoding="ascii").strip(), LAND_SERVE_FRONTEND="1",
        DJANGO_DEBUG="0", DJANGO_HTTPS="0", DJANGO_SETTINGS_MODULE="config.settings",
    )
    print("本地数据库", db, flush=True)
    return library


def manage(*args):
    return [sys.executable, "-X", "utf8", "manage.py", *args]


def serve(port):
    start_path = os.environ.get("LAND_START_PATH", DEFAULT_START_PATH)
    if not start_path.startswith("/") or start_path.startswith("//") or any(c in start_path for c in "\r\n"):
        sys.exit("LAND_START_PATH 必须是以单个 / 开头的本地站内路径。")
    url = f"http://{HOST}:{port}{start_path}"
    children = []
    try:
        for args in (("run_job_worker",), ("runserver", f"{HOST}:{port}", "--noreload")):
            children.append(subprocess.Popen(manage(*args)))
        print("山城地研", url, "  关闭服务请按 Ctrl+C", flush=True)
        for _ in range(100):
            if any(p.poll() is not None for p in children):
                break
            try:
                with urllib.request.urlopen(url, timeout=1) as response:
                    if response.status == 200:
                        if os.environ.get("LAND_NO_BROWSER") != "1":
                            webbrowser.open(url)
                        break
            except OSError:
                time.sleep(.2)
        while all(p.poll() is None for p in children):
            time.sleep(.5)
        sys.exit("服务进程意外停止，请查看上方日志。")
    finally:
        for p in children:
            if p.poll() is None:
                p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


def main():
    os.chdir(ROOT)
    port = int(os.environ.get("LAND_PORT", "8000"))
    if not 1024 <= port <= 65535:
        sys.exit("LAND_PORT 应取 1024 至 65535。")
    with socket.socket() as guard:
        try:
            guard.bind((HOST, port))
        except OSError:
            sys.exit(f"端口 {port} 已占用。请关闭旧进程或设置 LAND_PORT。")
    if not (ROOT / "frontend/dist/atlas/studio.js").is_file():
        sys.exit("缺少融合版前端，请先运行 python start.py。")
    library = prepare_state()
    subprocess.run(manage("migrate", "--noinput"), check=True)
    import django
    django.setup()
    from django.contrib.auth import get_user_model
    from apps.analysis.models import AnalysisRun

    users = get_user_model().objects
    if AnalysisRun.objects.exists() and not (library / "blobs").is_dir():
        sys.exit("已有研究运行但缺少原件目录，请核对 LAND_LIBRARY_ROOT。")
    if not users.exists():
        account = users.create_user(username="research", password=None)
    else:
        account = users.filter(username="research", is_active=True).first()
    if account and not account.has_usable_password() and users.count() == 1:
        print("首次使用，请为本地账号 research 设置密码，输入不会回显。", flush=True)
        subprocess.run(manage("changepassword", "research"), check=True)
    serve(port)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
