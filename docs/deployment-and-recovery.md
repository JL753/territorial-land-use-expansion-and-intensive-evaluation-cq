# 本机部署与备份恢复

本指南面向单机 SQLite 工作区。默认只允许从本机回环地址访问；数据目录、SQLite 和用户上传不作为 Web 静态目录。容器部署为可选项，不等同于启用 AI 自定义代码运行器。

## 1. 首次初始化

需要 Python 3.12 和 Node.js 22.12 或更新的 LTS。下列命令在仓库根目录执行；Windows 用 Git Bash，Linux 将 `npm.cmd` 替换为 `npm`。

```bash
python -m venv .venv
source .venv/Scripts/activate  # Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
(cd frontend && npm.cmd ci)
```

在仓库和构建目录之外选定一个仅当前账号可访问的状态目录。下例路径要替换为自己的绝对路径；Windows Git Bash 给 Python 的路径用 `D:/...`，Linux 用 `/...`。所有进程均须使用相同的库和资料目录。

```bash
umask 077
export LAND_STATE_DIR='D:/county-land-private'  # Linux 示例：/srv/county-land-private
mkdir -p "$LAND_STATE_DIR/library"
export LAND_DB_PATH="$LAND_STATE_DIR/db.sqlite3"
export LAND_LIBRARY_ROOT="$LAND_STATE_DIR/library"
export LAND_AI_MAPPING=0  # 首次离线运行先用确定性导入规则
python manage.py migrate --noinput
python manage.py createsuperuser  # 终端交互创建账号，不在命令行写密码
```

确认进程用到的是上面选定的路径再迁移。已有工作区先完整备份再升级；不要让初始化命令误指向自己的历史库。Windows 用文件 ACL 限制状态目录（`umask` 不能替代 ACL）。

## 2. 选择启动方式

### 开发：Django、Vite、单个 worker

三个终端分别激活相同虚拟环境并继承上节的存储配置：

```bash
# 根目录，终端 1
LAND_SERVE_FRONTEND=0 DJANGO_DEBUG=1 python manage.py runserver 127.0.0.1:8000 --noreload
# 根目录，终端 2
python manage.py run_job_worker
# frontend/，终端 3
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

浏览器访问 `http://127.0.0.1:5173`；Vite 同源代理 `/api` 到本机 8000，开发环境不注册离线 worker。`LAND_DEV_API_TARGET` 只配置 Vite 代理。`npm run preview` 仅查看构建文件，不是同源 Django 部署，不会注册应用壳 worker。

### 打包：同源单端口及独立 worker

```bash
(cd frontend && npm.cmd run build)
export DJANGO_DEBUG=0 LAND_SERVE_FRONTEND=1
export DJANGO_ALLOWED_HOSTS='127.0.0.1,localhost,[::1]'
export DJANGO_HTTPS=0  # 仅本机 HTTP；这不是 TLS 设置
read -rsp '输入私密 DJANGO_SECRET_KEY: ' DJANGO_SECRET_KEY; printf '\n'
export DJANGO_SECRET_KEY
python manage.py check
```

`DJANGO_SECRET_KEY` 应预先生成并保存在私密配置中，同一部署的进程共用；可用 `django.core.management.utils.get_random_secret_key()` 生成。生产壳拒绝开发默认密钥或空密钥。不要把密钥放进 Git、前端环境、Docker 构建参数或浏览器。已有数据用正确的状态路径；不要设置 `DJANGO_SETTINGS_MODULE=config.settings_e2e`，那只适用于自动测试。

- **Windows 本机核验**：根目录用 `python manage.py runserver 127.0.0.1:8000 --noreload`。这是开发服务器承载生产构建，不能当成对公网部署验证。
- **Linux WSGI**：根目录用 `gunicorn --bind 127.0.0.1:8000 --workers 1 --threads 4 config.wsgi:application`。
- **后台任务**：另一个终端继承相同环境，运行 `python manage.py run_job_worker`；同一 SQLite 工作区只启动一个 worker。

打开 `http://127.0.0.1:8000`。发布目录默认为 `frontend/dist`，也可用 `LAND_FRONTEND_DIST` 指向可信的完整构建目录。不要把发布目录和状态目录合并；更新前停止 Web 进程，不在正在服务的目录上混合两套产物。Django 只公开六个准确的页面地址和构建清单内的公开资源（含本地 Cesium runtime），不需要 `collectstatic` 来服务前端。没有有效构建时页面返回 503，API 和管理 URL 不会落入 SPA。Django admin 的一般静态资源不在这套发布范围内；初始化账号用 CLI。

离线功能需要先联网打开过打包页面，让 worker 完成一次缓存安装。在安全上下文（本机回环或 HTTPS）下，离线只能加载壳和构建时列出的公共应用资源；不能离线登录、查库、打开下载或加载未缓存的 Cesium runtime。退出须在线完成，重新联网后刷新页面或尝试登录时由 Django 确认会话，不凭离线缓存恢复权限。已经由用户主动下载到设备的文件不会被退出操作删除。

如以后需要超出回环部署，先另行验收 HTTPS 终止、可信反向代理与 Django 的请求 scheme、主机/CSRF 来源和浏览器安全配置。启用 HTTPS 后显式设 `DJANGO_HTTPS=1`（启用 Secure cookies，本项目不负责签发证书）；不能仅把监听地址改为 `0.0.0.0` 就开放访问。

### 验证已打包应用壳

```bash
# 根目录
python manage.py test apps.api.tests.test_production_shell
# frontend/，由 runner 另建临时 SQLite 与私有资料目录
npm.cmd run build
npm.cmd run test:e2e -- --production offline.spec.ts
# 本机已有 Chrome 但没有 Playwright 自带 Chromium 时，可以加 LAND_E2E_BROWSER_CHANNEL=chrome
```

浏览器用例核对六个地址、同源 Cesium worker、线上真实退出、离线壳和缓存目录；不使用开发库或真实用户账号。具体执行范围见[验收报告](validation-report.md)。

## 3. 可选 Compose 部署（需另行实测）

镜像多阶段构建，工作进程和 Web 均以 UID/GID `10001:10001` 运行。Compose 只把 Web 端口发布到 `127.0.0.1`，Web 与单一 worker 共用同一个显式选择的状态目录；不挂 Docker socket，不挂源码或其他主机目录。按本机 OS 的方式为这个**已建的私有目录**授予容器 UID 写权限；否则 SQLite 无法创建日志或保存数据。不要用全员可写权限来绕过。Compose 不自动迁移、不自动创建账号。

准备 `DJANGO_SECRET_KEY` 后，设置 `DJANGO_HTTPS=0`（回环 HTTP）及 `LAND_DATA_DIR`（Compose 文件所在主机上的私有绝对路径，不是容器内路径）。以下是具备本机容器服务时由操作者执行的步骤，不代表已运行镜像：

```bash
export LAND_DATA_DIR='D:/county-land-container-state'  # 已存在、只供此部署使用
export DJANGO_HTTPS=0
# 确认上一节私密密钥已导出

docker compose build
docker compose run --rm web python manage.py migrate --noinput
docker compose run --rm web python manage.py createsuperuser
docker compose up -d
```

库文件在状态目录的 `db.sqlite3`，资料与成果在 `library/`。本机 Ollama 不会自动透传进容器，未配置模型时用规则导入、人工分析。Web 容器不授予 T2 执行权限；只有满足专用隔离运行器的资格并完成资源、文件和网络隔离实测才能启用，否则保留禁用状态。镜像构建及 Compose 启动仍需在有许可的环境验证。

## 4. 一致备份和隔离恢复

1. 暂停接入新请求，等待任务达到安全点。应在任务页面核对没有运行中的任务，也没有仍在进行的分片上传。停止 Web、worker 和其他写入程序（Compose 为 `docker compose stop`），再开始备份。不要在工作进程还写入时用普通文件复制拷贝活动数据库。
2. 复制整个 `LAND_LIBRARY_ROOT`（含归档原件、分析成果和持久任务产物），并用 SQLite 的 backup API 生成同一停写点的数据库。补充记录时间、发布代码版本、工作快照与旧运行标识；保存清单和对应的备份，密钥另行保管。两部分缺一不可。
3. 恢复演练用另一个新的私有目录和回环端口。先校验备份清单的 SHA-256，再把数据库和资料一起复制到新目录；不直接修改原备份或正式状态目录。旧文件来自其他历史路径时按迁移清单一并核验，不补造缺失原件。
4. 将 `LAND_DB_PATH` 和 `LAND_LIBRARY_ROOT` 显式设到恢复目录；启动匹配版本，用 `python manage.py migrate --check` 检查模式，升级前另做一次恢复点。恢复环境使用独立密钥，并在开放访问前清理恢复库里的旧 Django 会话，防止已退出的 Cookie 被历史备份恢复。测试登录、原件下载哈希、当前快照与旧报告的版本和内容，再决定是否切换。原目录保留至验收完成。

停写窗口内可用以下示例生成一份备份并计算文件清单。参数是一个**尚不存在**的私有绝对目录；命令遇到异常时整份备份未完成，不能用来恢复。

```bash
python - 'D:/county-land-backups/backup-001' <<'PY'
import hashlib, json, os, shutil, sqlite3, sys
from contextlib import closing
from pathlib import Path

source = Path(os.environ['LAND_DB_PATH']).resolve(strict=True)
library = Path(os.environ['LAND_LIBRARY_ROOT']).resolve(strict=True)
dest = Path(sys.argv[1]).resolve()
if dest.is_relative_to(library) or any(p.is_symlink() or p.is_junction() for p in library.rglob('*')):
    raise SystemExit('Choose a destination outside the private archive; archive links require manual verification.')
dest.mkdir(mode=0o700)
with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as live, \
     closing(sqlite3.connect(dest / 'db.sqlite3')) as saved:
    live.backup(saved)
    if saved.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise SystemExit('SQLite backup integrity check failed')
shutil.copytree(library, dest / 'library')
checksums = {}
for file in sorted(p for p in dest.rglob('*') if p.is_file()):
    with file.open('rb') as stream:
        checksums[file.relative_to(dest).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
(dest / 'sha256.json').write_text(json.dumps(checksums, indent=2, ensure_ascii=False), encoding='utf-8')
PY
```
