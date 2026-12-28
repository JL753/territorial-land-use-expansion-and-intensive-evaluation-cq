# 基于国土空间大数据的建设用地扩张时空格局与集约利用评价系统

[重庆 38 区县实证数据与单期评价复算](research/README.md) · [研究结果](research/results/)
以重庆市区县为核心实证研究区域，围绕建设用地扩张时空格局、建设用地集约利用评价及二者关联开展多年度研究。系统架构保留全国县级扩展能力，但重庆市是毕业设计的默认研究范围。以「原件归档 → 规则识别 → 增量合并 → 冲突核对 → 快照版本 → 分析运行 → 证据复算」为主线，支持统计面板、行政边界、分类栅格和 DEM 高程数据持续追加；AI 工作台在同一资料快照与研究运行上做解释和受限提议。

全国县级是架构支持范围，不代表已拥有或验证全国数据；重庆市真实数据也必须先完成导入和核验，目录才会显示可用。CLCD 类别 8 是不透水面研究代理，不等于法定建设用地。DEM 只用于三维地形背景展示，不参与建设用地面积或评价计算。

## 渝见 AI · 管理员配置

1. 第一次设置管理员时，在项目根目录运行 `start.bat --create-admin`（Windows）或 `python3.12 start.py --create-admin`（其他系统），按提示单独创建超级管理员。服务器部署使用同一数据库环境下的 `python manage.py createsuperuser`。普通 research 账户不会自动提权。
2. 正常启动后用超级管理员登录，进入「系统管理 → 渝见 AI 模型设置」，也可打开 [本机设置页](http://127.0.0.1:8000/admin/yujian/)。从管理页返回后刷新工作区，避免沿用切换账户前的会话。
3. 本地模式填写 Ollama 根地址（默认 `http://127.0.0.1:11434`）和已安装模型名。服务应与 Web 及任务进程在同一主机。点击「测试本地推理」，确认可用后保存。
4. 云端模式勾选允许按次授权，填写兼容 OpenAI Chat Completions 的 HTTPS 基础地址、模型名和 API Key。系统自动拼接 `/chat/completions`。若部署已指定 `LAND_AGENT_CLOUD_ALLOWED_HOST`，域名必须与其一致。测试只发送固定探测内容，可能计费。测试后需重新输入新密钥再保存。密钥留空仅保留相同地址的已存密钥。
5. 模型配置与密钥密文保存在当前数据库。启动器使用 `state/secret` 派生加密密钥，手工部署须配置稳定、私有、至少 32 字符的 `DJANGO_SECRET_KEY`。备份时将密钥与数据库分开保管。云端关闭后可保留或移除密钥，恢复部署配置会重新读取环境设置。不要把凭据写入仓库。
6. 重庆图集查数后可选择本地或云端解读全市指标摘要。当前资料库的渝见 AI 可绑定已发布运行。云端每次都要授权，仅接收限定摘要，模型不直接修改成果。导入字段建议仍遵循部署的映射配置。
7. 「系统管理 → 任务列表」供超级管理员只读查看任务、所有者、阶段和进度。操作涉及资料时仍应回到对应账户的导入、审批或分析页面。

## 山城地研 · 本机快速启动

1. 从主分支获取完整源码，安装 Python 3.12 和 Node.js 22.12+。Windows 双击根目录的 `start.bat`，其他系统在根目录运行 `python3.12 start.py`。首次安装依赖需要联网。带实证库的私有交付包已预构建前端，未改动源码时可跳过 Node.js。
2. 终端会提示为本地账户 `research` 设置密码，输入两次，输入时不显示字符。已有账户继续用原密码。程序会在本机启动 Django 和后台任务进程，自动打开 [研究总览](http://127.0.0.1:8000/)。保持窗口开启，按 Ctrl+C 停止。
3. 登录后进入山城地研。顶栏选择「重庆图集」或「当前资料库」，左侧八个栏目、搜索、主题、账户和退出按钮保持一致。首次访问默认显示重庆图集与星夜指挥台。按 Ctrl+K 搜索区县、F01–F33 或本地地理数据。

| 入口 | 可以做什么 |
| --- | --- |
| [当前资料库](http://127.0.0.1:8000/?source=live) | 选择已发布运行、指标、年份和区县，查看地图、直查排名、复算和导出报告。GitHub 源码首次运行时为空，先去数据接入中心导入并发布。私有实证包带配套资料，可直接查看 13 次运行。 |
| [重庆实证图集](http://127.0.0.1:8000/?source=archive) | 查看 2017–2023 年 38 区县固定研究成果，切换三维地图、双期卷帘和两源对照。试问“2023 年重庆市建成类面积倒数三位是哪些区县”。归档问答使用本地规则查询，数据不会随本机复算改变。 |

[山水图志](http://127.0.0.1:8000/?style=jade&page=0) · [实证研究室](http://127.0.0.1:8000/?style=paper&page=0) · [星夜指挥台](http://127.0.0.1:8000/?style=night&page=0&county=500101&year=2023&metric=0&weight=entropy&run=1&view=3d) · [三维地形](http://127.0.0.1:8000/?style=night&page=20&county=500101&year=2023&metric=0&weight=entropy&run=1&view=3d) · [渝见 AI](http://127.0.0.1:8000/assistant?source=archive&page=27) · [功能索引](http://127.0.0.1:8000/?source=archive&page=34) · [功能说明与核验步骤](docs/atlas-studio.md)

在地图、分析、数据、报告或助手页切换来源，会留在对应栏目。当前登录页面内分别记住两类数据的查询参数，图集编号不会直接当作本机运行编号。旧图集链接的 `style`、`page`、`county` 等参数仍可使用。上传、分析、助手和报告使用工作区路由。景观格局、因子分层和情景推演使用图集的冻结数据在浏览器计算，适用范围见功能说明。图集资源不再单独启动，升级后请关闭旧服务并从仓库根目录重新启动。旧客户端、历史下载文件和早期设计稿见 [合并前归档](https://github.com/JL753/territorial-land-use-expansion-and-intensive-evaluation-cq/tree/archive/pre-fusion-1239d62)。

**保留已有数据**　换版本前先停服务，再整体备份数据库和对应原件目录。启动器优先读取成对指定的 `LAND_DB_PATH` 与 `LAND_LIBRARY_ROOT`，否则按 `state/db.sqlite3`、`private/db.sqlite3`、根目录 `db.sqlite3` 顺序识别，首次使用创建 `state/`。请将带库交付包解压到新目录，避免覆盖旧资料。请勿把私有数据和凭据提交至 Git 或放入静态资源目录。

背景摄影来自 Wikimedia Commons 的 [Maple Doctor](https://commons.wikimedia.org/wiki/File:Chongqing_Skyline_At_Night.png) 和 [夏枫水月](https://commons.wikimedia.org/wiki/File:重庆市渝中区半岛.jpg)，网页显示时有缩放、裁切和渐变遮罩，照片及其适配图沿用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。点击首页摄影署名可查看组件来源及许可。

## 功能

- **数据接入中心 `/data`**：分片续传与内容摘要校验；原件类型按内容探测；同名异内容保留、同字节改名复用；同口径同值只补来源，竞争值进入人工核对；混合批次中安全条目先行发布；快照比对/切换/回滚；批次与任务真实状态；空库首次入库引导、统计 CSV 空模板和五个外部数据平台入口；栏目与历史快照可用 URL 深链接。
- **三维专题地图 `/map`**：Cesium 3D 指标拉伸 / DEM 相对地形模式 / MapLibre 2D / 无 WebGL 结果表；DEM 与指标专题模式分离，区县边界可贴合 DEM 表面；年份、指标、区县联动到同一固定运行。DEM 原始垂直基准保留但未转换，地形仅用于相对起伏展示，不用于绝对高程测量。
- **数据分析室 `/analysis`**：扩张、集约利用、扩张与集约关联三种模板；固定输入与参数；历史运行与复算；CSV / GeoJSON / 报告导出；ECharts 图表与地图联动。扩张分析展示重心位移、方位角及新增像元邻接结构；当前关联方法 `matched-spatial-v2` 在 Spearman 和四象限之外，增加基于固定区县边界的 Queen 邻接 Global Moran's I、局部 LISA、999 次置换检验与 BH-FDR 校正；旧 `matched-spearman-v1` 结果仍可查看和按原方法复算。
- **AI 工作台 `/assistant`**：本地模型优先，云端默认关闭；持久事件流可续读；回答附来源并可上墙；敏感动作（切换/回滚、采用候选、暂存导入）须一次一批准，发布前复核修订与登录会话。
- **报告中心 `/reports`**：已发布运行档案、固定快照/边界/方法来源、筛选/分页/展开状态可分享为 URL，按已登记产物导出。
- **登录**：本地账号、服务端会话、CSRF；无公开注册。

## 首次使用

从源码新建的资料库为空。当前资料库总览与数据中心在初始空快照时都会显示首次入库引导，可下载空白统计面板模板，并从数据源目录打开你提供的五个数据平台入口。先核验真实边界、栅格和统计表，再按原件声明、质检、冲突核对与快照发布流程入库。

- 操作流程：[`docs/operation-manual.md`](docs/operation-manual.md)
- 字段、单位与数据口径：[`docs/data-dictionary.md`](docs/data-dictionary.md)
- 数据平台入口与下载核验：[`docs/data-source-index.md`](docs/data-source-index.md)
- 私有部署、备份与恢复：[`docs/deployment-and-recovery.md`](docs/deployment-and-recovery.md)
- 自动化验证记录：[`docs/validation-report.md`](docs/validation-report.md)

## 手动开发模式（可选）

需 Python 3.12+、Node.js 22.12+。Windows Git Bash 中把 `npm` 写成 `npm.cmd`。

```bash
python -m venv .venv && source .venv/Scripts/activate   # Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
(cd frontend && npm ci)

# 仅用于独立的开发库，切勿提交数据库和原件
mkdir -p private/library
export LAND_DB_PATH="$PWD/private/db.sqlite3"
export LAND_LIBRARY_ROOT="$PWD/private/library"
python manage.py migrate --noinput
python manage.py createsuperuser   # 终端交互，密码不写进命令行

# 终端 1：后端
python manage.py runserver 127.0.0.1:8000 --noreload
# 终端 2：任务 worker（上传/导入/分析/助手回复都要它）
python manage.py run_job_worker
# 终端 3：前端
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

访问 `http://127.0.0.1:5173`。API 文档在 `/api/v1/schema/swagger/`（需登录）。打包为同源单端口：`npm run build` 后设 `LAND_SERVE_FRONTEND=1 DJANGO_DEBUG=0` 及显式 `DJANGO_SECRET_KEY` 启动 Django。

## 验证

```bash
# 后端：用临时 LAND_DB_PATH / LAND_LIBRARY_ROOT
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py spectacular --file frontend/openapi.json --format openapi-json --validate --fail-on-warn

# 前端（frontend/）
npm run generate:api && npm run type-check && npm run build && npm run test && npm run test:e2e
```

实际通过/失败/未运行项见[验收报告](docs/validation-report.md)。真实全国数据、真实云模型、Docker 与 T2 隔离运行器需外部条件，报告中不得写成已验证。

## 文档

- 设计：`docs/superpowers/specs/2026-07-16-county-land-library-and-completion-design.md`
- 计划：`docs/superpowers/plans/2026-07-16-county-land-system-completion*.md`
- 操作手册：[docs/operation-manual.md](docs/operation-manual.md)
- 数据字典：[docs/data-dictionary.md](docs/data-dictionary.md)
- 部署与备份恢复：[docs/deployment-and-recovery.md](docs/deployment-and-recovery.md)
- 增量融合对照规程：[docs/experiments/library-protocol.md](docs/experiments/library-protocol.md)
- 旧全国设计（背景）：`docs/superpowers/specs/2026-11-28-national-county-land-system-design.md`

数据审计：`python manage.py audit --output outputs/data-audit`（需先在隔离库按正常流程导入并激活合成面板）。
