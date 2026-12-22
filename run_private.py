"""Start the bundled local research database. No public listener or shared password."""

import sys, os, subprocess, secrets, pathlib

root = pathlib.Path(__file__).resolve().parent
os.chdir(root)
home = root / "state"
if not (home / "db.sqlite3").is_file() or not (home / "library/blobs").is_dir():
    sys.exit(
        "请先解压配套研究库到项目 state 目录，或按 research/README.md 从新库运行。"
    )
key = home / "secret"
if not key.exists():
    with open(key, "x") as f:
        f.write(secrets.token_urlsafe(64))
    key.chmod(0o600)
os.environ.update(
    LAND_DB_PATH=str(home / "db.sqlite3"),
    LAND_LIBRARY_ROOT=str(home / "library"),
    DJANGO_SECRET_KEY=key.read_text(),
    LAND_SERVE_FRONTEND="1",
    DJANGO_DEBUG="0",
    DJANGO_SETTINGS_MODULE="config.settings",
)


def start(*args):
    subprocess.run([sys.executable, "manage.py", *args], check=True)


start("migrate", "--noinput")
import django

django.setup()
from django.contrib.auth import get_user_model

if not get_user_model().objects.get(username="research").has_usable_password():
    start("changepassword", "research")
worker = subprocess.Popen([sys.executable, "manage.py", "run_job_worker"])
try:
    print("research   http://127.0.0.1:8000/", flush=True)
    start("runserver", "127.0.0.1:8000", "--noreload")
finally:
    worker.terminate()
    worker.wait()
