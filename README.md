# 基于国土空间大数据的建设用地扩张时空格局与集约利用评价系统

[重庆 38 区县实证数据与单期评价复算](research/README.md) · [研究结果](research/results/)
以重庆市区县为核心实证研究区域，围绕建设用地扩张时空格局、建设用地集约利用评价及二者关联开展多年度研究。系统架构保留全国县级扩展能力，但重庆市是毕业设计的默认研究范围。以「原件归档 → 规则识别 → 增量合并 → 冲突核对 → 快照版本 → 分析运行 → 证据复算」为主线，支持统计面板、行政边界、分类栅格和 DEM 高程数据持续追加；AI 工作台在同一资料快照与研究运行上做解释和受限提议。

全国县级是架构支持范围，不代表已拥有或验证全国数据；重庆市真实数据也必须先完成导入和核验，目录才会显示可用。CLCD 类别 8 是不透水面研究代理，不等于法定建设用地。DEM 只用于三维地形背景展示，不参与建设用地面积或评价计算。

## 山城地研 · 星夜指挥台

登录后打开「研究总览」，点击「星夜指挥台 · 2017–2023 研究快照」在新标签页查看。可以切换三套主题、在三维地图中按年份查看重庆 38 个区县，或在「渝见 AI」里输入「对比万州区和江津区 2023 年面积」，再追问「那 2022 年呢？」。

[前端源码与静态资料](frontend/public/atlas/)对应固定的研究快照与 13 次归档运行。渝见使用浏览器本地意图识别和数据查询，未接入大语言模型。导入、复算和持久化请在原工作区操作，快照不会自动跟随数据库更新。遥感建成类面积不能代替法定建设用地面积。

仅预览快照时，可在仓库根目录运行以下命令，打开 `http://127.0.0.1:8080/`。该模式和 Vite 开发服务器直接提供静态文件，仅用于本机演示。正式部署请使用下文的 Django 同源模式，登录后访问 `/atlas/index.html`。请勿将私有数据、凭据或用户导入内容放入静态文件夹。

```bash
python -m http.server 8080 --bind 127.0.0.1 --directory frontend/public/atlas
```

背景摄影来自 Wikimedia Commons 的 [Maple Doctor](https://commons.wikimedia.org/wiki/File:Chongqing_Skyline_At_Night.png) 和 [夏枫水月](https://commons.wikimedia.org/wiki/File:重庆市渝中区半岛.jpg)，网页显示时有缩放、裁切和渐变遮罩，照片及其适配图沿用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。点击首页摄影署名可查看组件来源及许可。

## 功能

- **数据接入中心 `/data`**：分片续传与内容摘要校验；原件类型按内容探测；同名异内容保留、同字节改名复用；同口径同值只补来源，竞争值进入人工核对；混合批次中安全条目先行发布；快照比对/切换/回滚；批次与任务真实状态；空库首次入库引导、统计 CSV 空模板和五个外部数据平台入口；栏目与历史快照可用 URL 深链接。
- **三维专题地图 `/map`**：Cesium 3D 指标拉伸 / DEM 相对地形模式 / MapLibre 2D / 无 WebGL 结果表；DEM 与指标专题模式分离，区县边界可贴合 DEM 表面；年份、指标、区县联动到同一固定运行。DEM 原始垂直基准保留但未转换，地形仅用于相对起伏展示，不用于绝对高程测量。
- **数据分析室 `/analysis`**：扩张、集约利用、扩张与集约关联三种模板；固定输入与参数；历史运行与复算；CSV / GeoJSON / 报告导出；ECharts 图表与地图联动。
- **AI 工作台 `/assistant`**：本地模型优先，云端默认关闭；持久事件流可续读；回答附来源并可上墙；敏感动作（切换/回滚、采用候选、暂存导入）须一次一批准，发布前复核修订与登录会话。
- **报告中心 `/reports`**：已发布运行档案、固定快照/边界/方法来源、筛选/分页/展开状态可分享为 URL，按已登记产物导出。
- **登录**：本地账号、服务端会话、CSRF；无公开注册。`legacy/` 为旧重庆系统只读归档。

## 首次使用

初始资料库为空，不会把旧版归档或合成验收数据冒充真实研究数据。首页与数据中心在初始空快照时都会显示首次入库引导，可下载空白统计面板模板，并从数据源目录打开你提供的五个数据平台入口。先核验真实边界、栅格和统计表，再按原件声明、质检、冲突核对与快照发布流程入库。

- 操作流程：[`docs/operation-manual.md`](docs/operation-manual.md)
- 字段、单位与数据口径：[`docs/data-dictionary.md`](docs/data-dictionary.md)
- 数据平台入口与下载核验：[`docs/data-source-index.md`](docs/data-source-index.md)
- 私有部署、备份与恢复：[`docs/deployment-and-recovery.md`](docs/deployment-and-recovery.md)
- 自动化验证记录：[`docs/validation-report.md`](docs/validation-report.md)

## 运行

需 Python 3.12+、Node.js 22.12+。Windows Git Bash 中把 `npm` 写成 `npm.cmd`。

```bash
python -m venv .venv && source .venv/Scripts/activate   # Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
(cd frontend && npm ci)

# 选择私有的状态目录（不要放进仓库）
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
