# 私有部署、备份与恢复

## 1. 部署模式

### 本机开发

按 [操作手册](operation-manual.md) 启动 Django、后台 Worker 和 Vite。开发数据路径建议放在仓库外的私有目录。

### Docker 单机部署

需要 Docker Engine 与 Docker Compose。先创建持久化目录（必须事先存在）：

```bash
mkdir -p "$HOME/county-land-state"
export LAND_DATA_DIR="$HOME/county-land-state"
export DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')"
export DJANGO_HTTPS=0
# 默认只绑定 127.0.0.1:8000
export LAND_BIND_ADDRESS=127.0.0.1
```

初始化数据库和管理员账号：

```bash
docker compose build
docker compose run --rm --no-deps web python manage.py migrate --noinput
docker compose run --rm --no-deps web python manage.py createsuperuser
```

启动 Web 与 Worker：

```bash
docker compose up -d
docker compose ps
docker compose logs -f web worker
```

默认地址为 `http://127.0.0.1:8000`。Web 与 Worker 共享同一个 `LAND_DATA_DIR`，其中包含 SQLite 数据库和内容寻址原件库。容器使用非 root UID/GID 10001；Linux 主机如遇权限问题，应将状态目录所有权授予该 UID/GID。

### 私有网络访问

默认只绑定回环地址，不应直接暴露到公网。若需通过私有 VPN 或反向代理访问：
- 使用受控 HTTPS 反向代理；Django 设置 `DJANGO_HTTPS=1`。
- 设置 `DJANGO_ALLOWED_HOSTS` 为实际主机名；设置 `DJANGO_CSRF_TRUSTED_ORIGINS` 为精确的 HTTPS 来源，例如 `https://gis.example.internal`。
- 反向代理与应用端口保持在受控网络内；优先继续让应用只绑定 `127.0.0.1`。
- 不要关闭 CSRF、会话安全或认证，也不要将 SQLite 文件和资料目录映射到 Web 可公开访问的静态目录。

当前仓库提供的是单机私有部署基线，不包含公网生产环境的 WAF、集中身份认证、高可用数据库、对象存储或 T2 隔离代码执行器。正式对外服务前需独立完成安全评估。

## 2. 备份

资料库由两部分组成：
- `db.sqlite3`：目录、快照、任务、分析结果、证据索引和用户账号。
- `library/`：按 SHA-256 内容寻址保存的上传原件和相关归档。

建议停掉写入服务后备份整个状态目录，确保数据库和原件库来自同一时间点：

```bash
docker compose stop web worker
tar -czf "county-land-state-$(date +%Y%m%d-%H%M%S).tar.gz" -C "$LAND_DATA_DIR" .
docker compose start worker web
```

将备份包放到加密、访问受控且与主机分离的位置；密钥和部署环境变量应单独安全保存，不要提交到 Git。

## 3. 恢复

1. 停止 Web 和 Worker。
2. 将当前状态目录整体移出，避免覆盖后无法回退。
3. 将备份包完整解压到新的 `LAND_DATA_DIR`。
4. 确认容器 UID/GID 10001 有权读写状态目录。
5. 启动服务，检查登录、服务状态、当前快照、原件下载和 Worker 心跳。
6. 从快照管理页确认历史版本与分析运行可读后，再恢复导入和分析任务。

不要只恢复 SQLite 而遗漏原件库；否则历史证据和源文件可能无法读取。

## 4. 升级

- 升级前先备份整个状态目录。
- 拉取代码后重新构建镜像并运行迁移：`docker compose build`，`docker compose run --rm --no-deps web python manage.py migrate --noinput`，再 `docker compose up -d`。
- 检查 `docker compose logs --tail=200 web worker` 与顶部「服务状态」。
- 发生异常时停止写入服务并恢复完整备份，不要手工修改快照 manifest 或删除内容寻址原件。
