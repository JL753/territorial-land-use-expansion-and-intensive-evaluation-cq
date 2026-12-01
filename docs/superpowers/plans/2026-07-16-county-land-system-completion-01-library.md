# 本地资料库、登录与增量导入 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让有会话权限的用户上传三类原件，自动取得累计的可用资料快照；有歧义的记录独立核对，历史能查、回滚不删文件。

**Architecture:** 资产以 SHA-256 存在私有目录；上传暂存、后台校验、不可变清单与活动指针分离。单机 SQLite 保存目录、证据、活动指针和任务，解析过程不占用长写事务。

**Tech Stack:** Django / DRF / SQLite / Shapely / PyProj / Rasterio / pyshp / pandas / 本机 Ollama。

---

[总计划](2026-07-16-county-land-system-completion.md) · [续建设计 §2、§4、§7](../specs/2026-07-16-county-land-library-and-completion-design.md)

## 文件与接口先定

- `apps/api/` 负责会话、错误包络和共用本机模型 HTTP 客户端；`apps/jobs/` 负责任务生命周期、检查点及 runner。两者不读写事实。
- `apps/library/` 中归档、上传、面板解析、边界、栅格、候选归并、发布、查询各自独立；`apps/ingest/` 保留格式识别、单位/坐标等兼容工具和旧模型。依赖方向为库使用共用工具、计算和 AI 使用库，不反向导入。
- 每个新 Django 应用建 `__init__.py`、`apps.py`、`migrations/__init__.py`、`tests/__init__.py`，用列表所述 `label` 在 `INSTALLED_APPS` 注册。新 Django 管理命令用相同应用自己的 `management/commands/` 包。

| 路由（前缀 `/api/v1`） | 输入与成功契约 |
|---|---|
| `GET /auth/session`、`POST /auth/login`、`POST /auth/logout` | 会话和登录返回 `{authenticated, username, csrf_token}`；登录接 JSON `username/password`；退出 204。无登录的 session GET 例外允许访问。 |
| `POST /library/uploads`、`GET /library/uploads/{upload_id}` | 初始化接 `filename`、`byte_size`，返 `{upload_id, part_size, byte_size, received, asset_sha256}`。`received` 为 `[{index,sha256}]`；未完成 `asset_sha256=null`。 |
| `PUT /library/uploads/{upload_id}/parts/{index}`、`POST /library/uploads/{upload_id}/complete` | 分片为 octet-stream，要求 `X-Chunk-SHA256`；重复同块 204，不同内容 409。完成时验证完整分片序列和总长度，返回完整上传状态；重复完成取原值。 |
| `POST /library/imports`、`GET /library/imports/{batch_id}`、`POST /library/imports/{batch_id}/retry` | 接 `request_id`、`upload_ids`、`declarations`（按上传 ID 的口径）、可选人工 `mappings`；创建批次及 `library.import`，202 `{batch_id,job_id}`，命中已有输入返回同一引用。详情返 `{status,summary,issues,result_snapshot_id,job_id}`；原任务失败重试走同一 job，改口径则用原件发新请求。已回滚资料返回 409 `reapply_required`，`fields={batch_id,snapshot_id,current_revision}`；明确确认才发送 `reapply=true,expected_revision`。 |
| `GET /library/current`、`GET /library/catalog`、`GET /library/assets/{asset_sha256}/download` | `current={snapshot_id,revision}`；catalog 按 `kind,year,page` 筛选并可指定 `snapshot_id`，返 `{snapshot_id,count,results}`，每项含资料 ID、原名、种类、年份、覆盖、质量及证据；下载仅凭登记 ID，不接受路径。 |
| `GET /library/conflicts`、`POST /library/conflicts/{conflict_id}/resolve` | 排队返回双方来源、值、口径、当前状态。决议 `{decision,candidate_id,expected_revision,reason}`，`decision` 为 `accept` 或 `exclude`；采用时发布新快照，过期 409。 |
| `GET /library/versions`、`GET /library/versions/{snapshot_id}/diff?other={id}`、`POST /library/versions/{snapshot_id}/activate`、`POST /library/versions/rollback` | 比对别名、事实、边界和时期输入，返新增、修订、依赖变化；变更需 `expected_revision`，响应 current。回滚按上一条活动指针转换、先在界面显示目标；历史直接选择版本不依赖回滚多次。 |
| `GET /jobs/{job_id}`、`POST /jobs/{job_id}/retry` | 使用总计划的进度对象；仅失败且可重试的导入/分析任务可通过这一入口重试，成功 202。 |

### A1：给现有 API 加会话、CSRF 与隔离设置

**Files:** 新建 `apps/api/session.py`、`apps/api/authentication.py`、`apps/api/errors.py`、`apps/api/tests/test_session.py`；修改 `apps/api/urls.py`、`config/settings.py`、`apps/ingest/tests/test_upload_api.py`。不改用户模型。

- [ ] **RED：用真实 CSRF 中间件验证登录与退出。** 在测试应用中创建本地非管理员账号；添加以下测试后运行 `python manage.py test apps.api.tests.test_session`。预期现有 `/auth/session` 为 404，且匿名旧版本 API 未被拒绝。

```python
from django.contrib.auth import get_user_model
from django.test import Client, TestCase


class SessionTests(TestCase):
    def test_session_gates_ingest_and_requires_csrf(self):
        password = "fixture-only-b5-9c-local"
        get_user_model().objects.create_user(username="fixture-user", password=password)
        client = Client(enforce_csrf_checks=True)
        root = "/api/v1"
        self.assertEqual(client.get(root + "/ingest/versions").status_code, 401)
        token = client.get(root + "/auth/session").json()["csrf_token"]
        data = {"username": "fixture-user", "password": password}
        self.assertEqual(client.post(root + "/auth/login", data, content_type="application/json").status_code, 403)
        logged = client.post(root + "/auth/login", data, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(logged.status_code, 200)
        self.assertTrue(logged.json()["authenticated"])
        self.assertEqual(client.get(root + "/ingest/versions").status_code, 200)
        token = logged.json()["csrf_token"]
        self.assertEqual(client.post(root + "/auth/logout", HTTP_X_CSRFTOKEN=token).status_code, 204)
        self.assertEqual(client.get(root + "/ingest/versions").status_code, 401)
```

- [ ] **GREEN：Django 完成会话与权限边界。** 会话路由使用 Django JSON view（禁止匿名登录 POST 跳过 CSRF），`GET /auth/session` 用 `get_token(request)`；`POST /auth/login` 先校验 JSON 及长度，`authenticate` 成功才 `login`，返回旋转后的 CSRF token；错误凭据 401（不区分账号是否存在）；`POST /auth/logout` 用 `logout` 并返回 204。三者响应 `Cache-Control: no-store`。在 `apps/api/authentication.py` 设下列 DRF 默认认证；`DEFAULT_PERMISSION_CLASSES` 为 `IsAuthenticated`，不要给旧接入、任务、原件或 SSE 添加 `AllowAny`。`apps/api/errors.py` 将 DRF 和 CSRF 错误装成总计划包络。

```python
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.http import require_GET
from rest_framework.authentication import SessionAuthentication


class ProjectSessionAuthentication(SessionAuthentication):
    def authenticate_header(self, request):
        return "Session"


@require_GET
def session_status(request):
    signed_in = request.user.is_authenticated
    response = JsonResponse({
        "authenticated": signed_in,
        "username": request.user.get_username() if signed_in else None,
        "csrf_token": get_token(request),
    })
    response["Cache-Control"] = "no-store"
    return response
```

  配置 `LAND_DB_PATH`（未设仍为项目本地 `db.sqlite3`）、`LAND_LIBRARY_ROOT`（未设为 `inputs/library`）、`ALLOWED_HOSTS` 默认本机、HttpOnly session cookie、SameSite=Lax；HTTPS 部署启用安全 cookie，开发 HTTP 不伪装 HTTPS。开发或新部署用 Django `createsuperuser` 初始化，不创建默认密码。旧上传接口的现有通过用例从 `setUp` 登录；保留一条匿名用例验证权限。非测试代码不用 `force_login`。登录连续失败按本地会话/账号节流并返回统一的 429；未知与已有账号用同一报错，不能从日志或 AI 取到密码。
- [ ] **Verify.** 运行 `python manage.py test apps.api.tests.test_session apps.ingest.tests.test_upload_api`，预期全绿。补测坏凭据、无 CSRF、过期会话、退出、匿名写入和匿名下载均不发布数据。

### A2：不可变资产与可验证的分片上传

**Files:** 新建 `apps/library/apps.py`、`apps/library/models.py`、`apps/library/archive.py`、`apps/library/uploads.py`、`apps/library/upload_views.py`、`apps/library/serializers.py`、`apps/library/urls.py`、`apps/library/tests/test_archive.py`、`apps/library/tests/test_uploads.py`；修改 `apps/api/urls.py`、`config/settings.py`；生成 `apps/library/migrations/0001_initial.py`。

- [ ] **RED：同名不同内容、同内容去重、缺片不完成。** `test_archive` 使用 `TemporaryDirectory`，以同一名称存 A 和 B，再存 A；断言 A/B 摘要不同、共两个 blob、A 仍可读。`test_uploads` 设 `part_size=4`，6 字节上传先放编号 1 的 `ef`，`complete` 应 409；放编号 0 的 `abcd`，相同重试 204、换成另一正确摘要的 `zyxw` 则 409；完成摘要是 `hashlib.sha256(b"abcdef").hexdigest()`。换账号不能续传，同账号重新登录可以续传，匿名下载 401。加默认 16 MiB 原始分片用例，避免只用 4 字节通过而真实大小失败。先运行 `python manage.py test apps.library.tests.test_archive apps.library.tests.test_uploads`，应因模型/接口未注册失败。

```python
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from apps.library.archive import ArchiveStore


class ArchiveTests(TestCase):
    def test_content_is_kept_and_reused(self):
        with TemporaryDirectory() as path:
            store = ArchiveStore(Path(path))
            a = store.put(BytesIO(b"A"))
            b = store.put(BytesIO(b"B"))
            self.assertNotEqual(a.sha256, b.sha256)
            self.assertEqual(store.put(BytesIO(b"A")).sha256, a.sha256)
            self.assertEqual(store.path_for(a.sha256).read_bytes(), b"A")
            self.assertEqual(store.path_for(b.sha256).read_bytes(), b"B")
```

- [ ] **GREEN：实现私有 content store 与上传状态。** `Asset` 以 `sha256` 为主键，`byte_size`、`created_at`；不把绝对路径存数据库。`UploadSession` 用 UUID、`owner`、`filename`（显示用途）、`byte_size`、`part_size`、`status`（`open|complete|rejected`）、可空 `asset` 外键；`UploadPart` 对 `(upload,index)` 唯一，记录 `sha256,byte_size`。`ArchiveStore.put` 在同卷私有暂存目录流式算 SHA-256、强制大小限制、关闭/同步临时文件后以不覆盖的原子操作发布（同卷硬链接；不支持时明确配置失败），已有内容做一致性核验。外部文件名不参与路径。

```python
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
import hashlib
import os
import re
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class StoredAsset:
    sha256: str
    byte_size: int


class ArchiveStore:
    def __init__(self, root: Path, max_bytes: int = 64 * 1024**3):
        self.root = root
        self.max_bytes = max_bytes

    def path_for(self, sha256: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValueError("invalid asset digest")
        return self.root / "blobs" / sha256[:2] / sha256

    def put(self, stream: BinaryIO) -> StoredAsset:
        stage = self.root / "staging"
        stage.mkdir(parents=True, exist_ok=True)
        digest, size = hashlib.sha256(), 0
        with NamedTemporaryFile(dir=stage, delete=False) as target:
            temporary = Path(target.name)
        try:
            with temporary.open("wb") as target:
                for part in iter(lambda: stream.read(1024 * 1024), b""):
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
                if destination.is_symlink() or not destination.is_file() or destination.stat().st_size != size:
                    raise ValueError("inconsistent archived object") from None
                with destination.open("rb") as existing:
                    if hashlib.file_digest(existing, "sha256").hexdigest() != result.sha256:
                        raise ValueError("archived digest mismatch") from None
            return result
        finally:
            temporary.unlink(missing_ok=True)
```

  分片默认 16 MiB，先核对所有者、请求类型、索引、期望长度和摘要格式；从 Django 请求流有界读到私有临时文件，边读边校验摘要及实际长度，不取 `request.body` 或经 JSON/表单解析器，以免整个分片进内存或触发 Django 的普通表单大小限制。验证后以服务器上传 UUID 和整数编号寻址，不接受客户端文件路径；重复块严格比摘要和长度。`complete` 按序校验后流式归档，不拼成一个内存 `bytes`；只在完整持久化后更新 `Asset`/上传状态，缺片无可用资源，并发完成应引用同一摘要。续传以同一账号选择回文件，核验 `received` 中已传块再跳过；不同账号只能读项目已授权的归档，不能续传。受保护的 download 用 `FileResponse(as_attachment=True)`、私有无缓存、`nosniff`，未登记 ID 404；保留现有不公开映射 `/media` 的路由约定。
- [ ] **Verify.** `python manage.py makemigrations library && python manage.py test apps.library.tests.test_archive apps.library.tests.test_uploads`。只在隔离库确认迁移；加超限、坏摘要、后缀伪造、续传状态正确、非本会话拒绝与防文件名穿越测试。此任务尚未启用自动导入，完成视为「原件可用」。

### A3：任务状态、续跑与单机工作进程

**Files:** 新建 `apps/jobs/apps.py`、`apps/jobs/models.py`、`apps/jobs/worker.py`、`apps/jobs/views.py`、`apps/jobs/serializers.py`、`apps/jobs/urls.py`、`apps/jobs/management/commands/run_job_worker.py`、`apps/jobs/tests/test_worker.py`；修改 `apps/api/urls.py`、`config/settings.py`；生成 `apps/jobs/migrations/0001_initial.py`。

- [ ] **RED.** 建 `Job(kind="library.import", payload={"batch_id": 1}, owner=user)`，两次尝试领取同一任务只成功一次；用固定时钟推进至 lease 到期，新 worker 能领取，旧 worker 的 `finish` 返回失败且不能覆盖。记录窗口 `w0` 两次、`w1` 一次，查询检查点只有两条；重试后沿用原 ID。`python manage.py test apps.jobs.tests.test_worker` 应先缺模块或字段。
- [ ] **GREEN.** `Job` 用 UUID 主键，`kind,payload,owner,status,stage,completed,total,error,result,lease_token,lease_until,created_at`；`JobCheckpoint` 对 `(job, window_key)` 唯一，保存输出摘要或不可变分块产物引用，不在同一步重复累加。领用步骤是查询候选后 CAS，而不是依赖 SQLite 忽略的 `select_for_update`。

```python
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from django.db.models import Q
from apps.jobs.models import Job


def claim(job_id: UUID, now: datetime) -> UUID | None:
    token = uuid4()
    available = Q(status="queued") | Q(status="running", lease_until__lte=now)
    updated = Job.objects.filter(available, pk=job_id).update(
        status="running", lease_token=token, lease_until=now + timedelta(minutes=2),
    )
    return token if updated == 1 else None
```

  `renew(job_id, token, now) -> bool` 与 `finish(job_id, token, result, now) -> bool` 均以 token、`status=running`、未超期为条件，失败不再发布。失败写 `error={code,message}`，不写主机路径。长步骤划分为可续租的单元，超过租期的结果不能变成正式状态；导入、分析、AI 注册明确的 kind handler；部署一个 worker。`run_job_worker --once` 认领并处理至多一条，可在测试进程注入无网络 handler；常驻模式空闲等待，退出保留记录。重试读取已登记检查点并由运行快照 ID 区分，AI SSE 断线不经本接口重跑。
- [ ] **Verify.** `python manage.py makemigrations jobs && python manage.py test apps.jobs.tests.test_worker`。覆盖状态投影、续租、旧 token、异常、重启及匿名读写；不在运行中的用户库跑故障注入。

### A4：面板身份、证据、快照和发布 CAS

**Files:** 修改 `apps/library/models.py`；新建 `apps/library/facts.py`、`apps/library/catalog.py`、`apps/library/publish.py`、`apps/library/tests/test_merge.py`、`apps/library/tests/test_publish.py`；生成 `apps/library/migrations/0002_catalog.py`（含空目录快照与其单例指针的数据迁移）。

- [ ] **RED.** `test_merge` 先测确定性归并函数。`test_publish` 建 `R0`、基于其第 0 版准备 `R1`/`R2`，发布 `R1` 后过时 `R2` 抛并回滚；在当前指针重算 `R2` 成并集后发布，历史中 `R1` 几何、证据、选值不变；检查 A→B→A 的 revision 仍递增。Run `python manage.py test apps.library.tests.test_merge apps.library.tests.test_publish`，应先缺函数/模型。

```python
from unittest import TestCase
from apps.library.facts import merge_values


class MergeTests(TestCase):
    def test_equality_is_numeric_but_new_conflicts_keep_existing(self):
        self.assertEqual(merge_values("120000", ["120000.00"]).action, "same")
        self.assertEqual(merge_values("120000", ["125000"]).selected, "120000")
        self.assertEqual(merge_values("120000", ["125000"]).action, "conflict")
        self.assertIsNone(merge_values(None, ["10", "11"]).selected)
        self.assertEqual(merge_values(None, ["0"]).selected, "0")
```

- [ ] **GREEN：先确定逻辑键与事实存储。** 本段定义 `BoundaryEdition(label,vintage,digest,source_evidence)` 的不可变身份，`digest` 唯一，A6 再增加 `BoundaryFeature`、边界读取和验证；A4 用合成身份测试，不依赖 A6 的解析函数。`PanelFact` 保存 `(key_digest,value_text)` 唯一、`region_code`、`boundary_edition`（`PROTECT` 外键）、`year`、`indicator_key`、`definition_digest`、`unit`。原始口径定义中含价格基础/人口类型/统计范围；`key_digest` 来自规范排序的身份 JSON，不含来源及数值。`Evidence`（`asset,location,raw_text,raw_unit,conversion,rule_version,fingerprint`）不可变且按 fingerprint 去重。`PanelPartition`/`PanelChoice` 保存按「边界版本×省代码×年份」分片的选定 `fact_id` 与该时点的来源 ID 列表，同一分片内 `key_digest` 唯一。只新建被修改的分片并复用其余分片 ID；新证据不会动态写进旧 Choice。

  `CatalogSnapshot` 记录 `parent,created_at,actor,manifest`，清单结构 `{format:1,panel:{partition_key:partition_id},boundaries:[edition_id],rasters:[scene_id],accepted_inputs:{input_digest:batch_id}}`。初始清单各集合均为空；A7 填写 `accepted_inputs`，以关联批次的 `accepted_refs` 核验原选择及证据在当前清单是否仍成立，不能仅因旧批次成功就跳过导入。`CatalogHead` 主键固定为 1，字段 `snapshot,revision`；`HeadEvent` 记录前后 ID、revision、动作 `publish|resolve|activate|rollback` 及理由。`LibraryConflict` 保存候选事实与来源（即使无历史原值），人工确认前不进入选择表。

```python
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Literal


@dataclass(frozen=True)
class MergeDecision:
    action: Literal["missing", "append", "same", "conflict"]
    selected: str | None


def canonical_number(text: str) -> str:
    value = Decimal(text)
    if not value.is_finite() or not (-10 <= value.as_tuple().exponent <= 29):
        raise ValueError("unsupported numeric precision")
    if value.adjusted() >= 30:
        raise ValueError("value out of range")
    if value == 0:
        return "0"
    canonical = format(value, "f")
    return canonical.rstrip("0").rstrip(".") if "." in canonical else canonical


def merge_values(current: str | None, incoming: Iterable[str]) -> MergeDecision:
    prior = canonical_number(current) if current is not None else None
    values = {canonical_number(item) for item in incoming}
    if not values:
        return MergeDecision("missing", prior)
    if len(values) > 1 or (prior is not None and values != {prior}):
        return MergeDecision("conflict", prior)
    if prior is not None:
        return MergeDecision("same", prior)
    return MergeDecision("append", values.pop())
```

  在 `publish.py` 使用这一 CAS 作为提交事务内的**第一个活动指针写**。提前写完并校验分片和原件的不可变内容；CAS 后在同一事务内记录冲突、统计与 `HeadEvent`，任务过期或 SQLite 瞬时繁忙则重读指针重试，不发布旧结果。

```python
from django.db.models import F
from apps.library.models import CatalogHead


class StaleCatalog(Exception):
    pass


def update_head(*, expected_revision: int, target_id: int) -> int:
    count = CatalogHead.objects.filter(pk=1, revision=expected_revision).update(
        snapshot_id=target_id,
        revision=F("revision") + 1,
    )
    if count != 1:
        raise StaleCatalog("catalog has changed")
    return expected_revision + 1
```

  发布事务只在 selection、来源或边界/栅格集合实际变化时增加 revision；冲突与重复本身仍审计。`same` 用来源指纹并集；原值和不等候选均在证据中可查，新增候选键不得由行顺序决定。
- [ ] **Verify.** `python manage.py makemigrations library && python manage.py test apps.library.tests.test_merge apps.library.tests.test_publish`。补测试缺测不覆盖实值、等值多来源的旧快照不更新、定义/区划不同不自动合并、批次间并发不丢事实。

### A5：解析表格、单位、名称与本地模型候选

**Files:** 新建 `apps/library/panel_reader.py`、`apps/library/panel_units.py`、`apps/library/local_mapping.py`、`apps/api/local_model.py`、`apps/library/tests/test_panel_candidates.py`、`apps/library/tests/test_local_mapping.py`；复用 `apps/ingest/mappers.py`、`apps/ingest/detectors.py`、`apps/ingest/validators.py`。不要在解析函数里调用旧 `import_panel`。

- [ ] **RED.** 构造两级表头和附注，原值 `12`、单位从「地区生产总值（亿元）」取得，期望 `value_text="120000"`、工作表和行列来自文件。换成列名「产出」和可定位的附注时，已提供本地模型给出候选，校验成功才自动入库；假的证据索引/未知口径/模型不可达只能待核对。给两个同名县，只有显式上级和版本消歧的记录有效。`python manage.py test apps.library.tests.test_panel_candidates apps.library.tests.test_local_mapping` 先失败。

```python
from unittest import TestCase
from apps.library.panel_units import normalize_money


class PanelUnitsTests(TestCase):
    def test_exact_canonical_equivalence(self):
        self.assertEqual(normalize_money("12", "亿元"), "120000")
        self.assertEqual(normalize_money("120000.00", "万元"), "120000")
        self.assertEqual(normalize_money("1.5", "千元"), "0.15")
        with self.assertRaises(ValueError):
            normalize_money("12", "未注明")
```

- [ ] **GREEN：保留原始值，先规则后候选。** `read_panel(path, *, display_name, declarations, headers_hint=None) -> PanelPreview`，结果保存工作表、实际表头与有效单位说明、原行列、`mapping` 和问题；`panel_candidates(preview, *, directory, dictionary_version) -> CandidateReport` 输出精确值和证据。Excel 保留来源工作表、表头结构与存储精度，`.xls` 用 calamine；CSV 验证分隔符与 UTF-8-SIG/GB18030；不能拿摘要存储文件名的后缀作格式提示。保留本仓库字段别名、年份边界和多级表头回归；标准化支持金额（万元）、人口（人）、人均（元）、面积（km²）；单位显式，不做二次相乘。对于证据不全的文件名提示年份，不用「上传时间」作观察年。下面是无浮点单位比较路线。

```python
from decimal import Decimal, InvalidOperation, localcontext
from apps.library.facts import canonical_number

MONEY_TO_WANYUAN = {"亿元": Decimal("10000"), "万元": Decimal("1"),
                   "千元": Decimal("0.1"), "元": Decimal("0.0001")}


def normalize_money(raw: str, unit: str) -> str:
    if unit not in MONEY_TO_WANYUAN:
        raise ValueError("unknown currency unit")
    try:
        with localcontext() as ctx:
            ctx.prec = 64
            return canonical_number(str(Decimal(raw) * MONEY_TO_WANYUAN[unit]))
    except InvalidOperation as exc:
        raise ValueError("invalid decimal input") from exc
```

  `propose_mapping(excerpts, *, ask) -> tuple[MappingProposal,...]`：只发送有限表头/备注、允许指标/单位列表与证据索引到配置的本机 Ollama；唯一输出 `{field,column,unit,evidence_ids}`。`verify_proposal` 要求允许字典、列和证据索引有效、证据支持定义及单位、列只用一次且读出具体来源的原值；按县名 区划版/上级/代码与归并规则再次验证。拒绝忽略指令、生成值、读取任意路径、输出命令、自动换单位。对有歧义的列给人选映射和补正确口径；人工覆盖留审计。`apps/api/local_model.py` 暴露 `chat_local(messages: list[dict[str,str]], *, model: str, timeout: float) -> str`，只配置 `127.0.0.1`、不跟随重定向、输入和响应有上限、无可用模型报受控错误；C5 沿用。`LAND_AI_MAPPING=0` 关闭这一候选层，规则校验完全相同。
- [ ] **Verify.** `python manage.py test apps.library.tests.test_panel_candidates apps.library.tests.test_local_mapping apps.ingest.tests.test_detectors apps.ingest.tests.test_mappers apps.ingest.tests.test_panel_preview`。覆盖万人/人口类型、多个年份行、BOM、单位冲突、不合法值、模型不可用的标准表照常入库。模型测试注入 `ask`，不把测试通过说成真实 Ollama 已接通。

### A6：版本化边界、Shapefile 包与栅格登记

**Files:** 新建 `apps/library/boundaries.py`、`apps/library/shapefile_bundle.py`、`apps/library/rasters.py`、`apps/library/tests/test_geospatial_inputs.py`；修改 `apps/library/models.py`、`requirements.txt`；生成 `apps/library/migrations/0003_spatial.py`。用现有 `apps/ingest/coords.py`；不把 `apps/ingest/raster_tasks.py` 的面积用于科研结果。

- [ ] **RED.** 测 GeoJSON 含坏环/重叠县、投影坐标无声明、历史县几何同代码但新版本、ZIP 缺配套 `.dbf`；栅格 fixture 有有效 `0`、明确 nodata、同年两份邻接分幅可提交、重叠且内容不同待核对；多期合并不丢旧年。`python manage.py test apps.library.tests.test_geospatial_inputs`，预期缺接口。
- [ ] **GREEN：有效几何与分类栅格候选。** 复用 A4 的 `BoundaryEdition`，新建 `BoundaryFeature`，对 `(edition,code)` 唯一，字段 `name,level,parent_code,geometry_wgs84,evidence`。`parse_boundary(asset, *, declared_crs, gcj02, edition_label, vintage) -> BoundaryCandidate` 校验 Polygon/MultiPolygon、坐标范围、空几何、拓扑、六位码和重复；明确上级和直辖市层级，缺项提示。声明明确后以 PyProj `always_xy=True` 转 WGS84，明确 GCJ-02 时复用近似反解并记录。没有被核对的 CRS 不能自动采用。清单可保留不同县界年代，不覆盖旧几何；同版县级面允许共边/共点，禁止面积重叠，省/市/县父子级包含不视为同级重叠。Shapefile ZIP 限单组 `.shp/.shx/.dbf`，可选 `.prj/.cpg`（缺 CRS 要人工声明）；按配套扩展读取而非解压到任意路径，限制实际字节、条目数和总解压量。使用 `pyshp==2.3.1`，把编码和 CRS 写进证据。

```python
from pathlib import PurePosixPath
from zipfile import ZipFile


def bundle_members(archive: ZipFile) -> dict[str, str]:
    expected = {".shp", ".shx", ".dbf"}
    result: dict[str, str] = {}
    stems: set[str] = set()
    total = 0
    for member in archive.infolist():
        path = PurePosixPath(member.filename)
        if len(path.parts) != 1 or path.name != member.filename or "\\" in member.filename or ":" in member.filename:
            raise ValueError("Shapefile 包必须为单组平铺文件")
        ext = path.suffix.lower()
        if ext not in expected | {".prj", ".cpg"} or ext in result:
            raise ValueError("发现未知或重复的配套文件")
        total += member.file_size
        if total > 256 * 1024**2:
            raise ValueError("边界包超出解压限额")
        stems.add(path.stem.casefold())
        result[ext] = member.filename
    if len(stems) != 1 or not expected <= result.keys():
        raise ValueError("缺少同名 shp、shx 或 dbf")
    return result
```

  `RasterScene` 引用 `Asset`，保存 `product,legend_digest,year,band,classes,built_class,crs,nodata,transform,footprint,` 与证据 ID；`preview_raster` 用抽稀读给样例类别，明确抽样不等于全量。`validate_raster` 窗口扫描分类值和有效区；保持合法 0，nodata 取 mask/元数据，不把默认 0 当缺测。非整数分类、多于 30 个类别、未知 CRS/类别定义、没有有效像元不自动接纳。相同产品/定义/年度且 CRS 网格、分辨率、缺测和边界可比且无覆盖重叠才组合分幅；跨栅格重叠疑义进核对。固定场景键的年度组成，不以最新 upload 替换整系列。后续精度、位置和公用区由 B1/B2 校验，RasterScene 不直接生成「全国变化」。
- [ ] **Verify.** 新依赖可用时 `python -m pip install -r requirements.txt`；`python manage.py makemigrations library && python manage.py test apps.library.tests.test_geospatial_inputs`。小窗合法类别 0、坏 CRS、重叠、ZIP 配套、年度累积全绿；测试覆写 `DatasetReader.read` 的检查至少验证所有真正扫描分块有 `window` 或明确用有界抽样 `out_shape`。

### A7：把上传接到自动发布、人工核对和目录 API

**Files:** 新建 `apps/library/import_pipeline.py`、`apps/library/review.py`、`apps/library/catalog_views.py`、`apps/library/tests/test_import_workflow.py`、`apps/library/tests/test_catalog_api.py`；修改 `apps/library/urls.py`、`apps/library/serializers.py`、`apps/library/models.py`、`apps/jobs/worker.py`；生成 `apps/library/migrations/0004_imports.py`。

- [ ] **RED：用真 API 过累计链。** 用 `Client` 建会话，上传并完成基准、2022 新增、等值来源和冲突文件，`POST /library/imports` 不经手工确认；`call_command("run_job_worker", once=True)` 产生结果。断言查询三期、一期同值两证据、不等值仍保持原数，混合批次新增正常发布；机器建议未证实时不得生成新可用记录。整体解析失败不改变 `current.revision`。相同字节换上传 ID 提交只复用批次；在切换版本后重放这个请求，仍得原引用；另发一个请求 ID 则提示显式重新采用。`python manage.py test apps.library.tests.test_import_workflow apps.library.tests.test_catalog_api` 应先因路由或 handler 不存在失败。
- [ ] **GREEN：建立批次事务、后台处理和目录。** `ImportBatch(owner,input_digest,upload_ids,base_revision,rule_version,declarations,mappings,status,counts,issue_refs,accepted_refs,job,result_snapshot)` 绑定原件和结果；`ImportRequest(owner,request_id,request_digest,batch)` 在 `(owner,request_id)` 上唯一，包含命中内容去重的请求。在短事务创建批次和 `Job(kind="library.import")`，用条件唯一约束限制每个 `input_digest` 至多一个 `queued|running` 批次。归档和批次是单项目共享读；上传续传仅限所有者，后台重试也按任务所有者校验。

  声明按识别类型校验：panel 接可核对的 `boundary_edition_id` 或同批次 `boundary_upload_id`，以及必要的年份、价格基础和表头覆盖；boundary 接 `crs,gcj02,edition_label,vintage`；raster 接 `year,product,classes,built_class` 和缺少时的 `crs`。先解析边界，再处理引用该版本的面板。不要求用户为能从原件核验的字段重复填写，也不让未验证声明替代原件证据。`request_digest` 从校验结构后的整个请求正文求得（含 `reapply` 和 `expected_revision`）；先按登录者查请求重放，只有新请求才校验当前状态和上传所有权。`input_digest` 从排序的归档 SHA-256、规范化的解析口径/人工映射与规则版本求得；同批边界引用以资产摘要加区划声明归一，不因 UUID 不同重复。

```python
from django.db import transaction
from apps.jobs.models import Job
from apps.library.models import CatalogHead, ImportBatch, ImportRequest
from apps.library.publish import StaleCatalog


class ImportRequestConflict(Exception):
    pass


@transaction.atomic
def queue_import(*, owner, request_id, request_digest, input_digest, upload_ids,
                 declarations, mappings, rule_version, reapply=False, expected_revision=None):
    request = ImportRequest.objects.filter(owner=owner, request_id=request_id).first()
    if request is not None:
        if request.request_digest != request_digest:
            raise ImportRequestConflict("request_id reused with different inputs")
        batch = request.batch
    else:
        head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        if reapply and expected_revision != head.revision:
            raise StaleCatalog("catalog has changed")
        batch = find_reusable_batch(input_digest, head, reapply=reapply)
        if batch is None:
            batch = ImportBatch.objects.create(
                owner=owner, input_digest=input_digest, upload_ids=upload_ids,
                declarations=declarations, mappings=mappings, rule_version=rule_version,
                base_revision=head.revision, status="queued",
            )
            batch.job = Job.objects.create(kind="library.import", owner=owner, payload={"batch_id": batch.pk})
            batch.save(update_fields=["job"])
        ImportRequest.objects.create(owner=owner, request_id=request_id,
                                     request_digest=request_digest, batch=batch)
    return {"batch_id": batch.pk, "job_id": str(batch.job_id)}
```

  `find_reusable_batch(input_digest, head, *, reapply)` 首先复用同输入且未被人工切换隔开的进行中批次；完成的批次查当前快照的 `accepted_inputs` 及无变化成功记录。`accepted_refs={panel:[{partition_key,key_digest,fact_id,evidence_ids}],boundaries:[edition_id],rasters:[scene_id]}` 必须均被当前清单体现（允许更多同值来源），且 `issue_refs` 中冲突的比较依据未变；只记录冲突且没有接纳项时按原比较依据复用核对项。输入只在已离开的历史支线上生效时，返回 409 `reapply_required`；仅 `reapply=true` 且匹配 `expected_revision` 才可新排队，不跳过重新校验。同一支线的人工修订让旧依据不再成立，重读为候选而不是自动恢复。同请求 ID 不同正文用 `ImportRequestConflict` 返回 409；并发唯一约束或 SQLite 瞬时繁忙，回滚短事务后有界重查请求、内容和工作版本。失败保存批次并可修订，不能当成成功去重。

  后台通过 A5/A6 生成 `PreparedImport`，含分片清单、`accepted_refs`、冲突、计数与 `input_digest`。发布前核验 lease 和基准 revision：独立增量使基线过时时重作归并；若期间有 `activate|rollback`，返回 `catalog_changed`，不把手工切换撤销。只有新证据/事实/空间输入使清单实际变化才发布；新清单登记 `accepted_inputs`，旧条目须经引用核对才可复用；批次结果、冲突审计和任务完成与指针同事务。目录不通过全局现行 `Region.geom`。`review.resolve` 校验候选与版本，`exclude` 不改选值并审计，`accept` 用发布事务登记理由、账号和证据；口径不兼容仍需先修订。按本段接口表完成 schema、分页、鉴权原件、对比/回滚和错误详情。
- [ ] **Verify.** `python manage.py makemigrations library && python manage.py test apps.jobs apps.api apps.library`。检验版本比较、CAS、失败重试不双计、登录/CSRF、同源下载路径与原件 SHA-256。没有多期资料不返回假覆盖范围。

### A8：迁移 Plan 1 资料、审计和旧写口切换

**Files:** 新建 `apps/library/legacy_migration.py`、`apps/library/management/commands/migrate_plan1_library.py`、`apps/library/tests/test_legacy_migration.py`；修改 `apps/ingest/management/commands/audit.py`、`apps/ingest/views.py`、`apps/ingest/urls.py`、`apps/ingest/tests/test_upload_api.py`、`test_panel_import.py`、`test_boundary_import.py`、`test_raster_import.py`、`test_versions.py`、`test_audit_command.py`（后五项均在 `apps/ingest/tests/`）。保留历史 ORM 与只读查询。

- [ ] **RED.** 在测试 SQLite 建 Plan 1 现行面板、至少两个栅格年份和已缺历史几何的 `Region`；为一项生成带真实文件哈希的原件、另一项不提供原件。运行默认仅输出核对报告并比较迁移前后旧 ORM 数量不变；在临时副本 `--apply` 后 verifiable 当前和历期资料可索引，不可复原边界标限制；连续迁移两次不改第二次的有效事实数。新旧写路由不得存在第二条能 supersede 主库的接口。`python manage.py test apps.library.tests.test_legacy_migration apps.ingest.tests.test_audit_command` 应先因命令不存在失败。
- [ ] **GREEN.** `migrate_plan1_library --output outputs/library-migration` 默认只核对记录、原件哈希、边界可用性与映射歧义；`--apply` 只对经过检验的 DB/资料副本或用户明确许可的库使用。以可定位 `sha256` 对应原件；旧边界只能从验证过的原件/仍保存几何迁移，不假造历史。按已核验的口径处理可归档的事实；无法证实身份或来源的保留 `legacy_ref`、显示限制、等待正常库管道复核。旧 `PanelRecord`/`DataVersion`/`Region`/`RasterTask` 不删除，不把旧面积当科学结果。纯解析测试要保留；删除生产用的 Plan 1 写入分支，历史 `GET /ingest/versions` 可继续读，旧写端由已认证 410 错误说明新入口，避免把无关接口遗留为外部写漏洞。

```python
from rest_framework.decorators import api_view
from rest_framework.response import Response


@api_view(["POST"])
def legacy_ingest_write(request):
    return Response({
        "code": "legacy_ingest_read_only",
        "message": "现有数据已保留；请由资料库上传或切换快照。",
        "fields": {},
    }, status=410)
```

  `audit --output outputs/data-audit [--snapshot ID]` 读取当前或指定新版快照，JSON/Markdown 给出覆盖、行/字段重复、缺测、非正 GDP、分项偏差、来源哈希、待解决冲突及空间口径。仍保留「无可审计面板明确失败」与异常样本上限。旧「同文件强制生成新版本」「回滚只切类别状态」测试换成 A4/A7 行为，不删金额、边界、栅格、异常输入的回归。
- [ ] **Verify.** 在测试库与备份副本运行 `python manage.py check && python manage.py test && python manage.py makemigrations --check --dry-run`，跑核对报告和新版 audit（需先激活合成面板）。比较迁移前后原记录/原件哈希；记录历史口径无法恢复清单。通过后才切 C2 的实际工作页面和正式入口，仍不执行用户生产库迁移。
