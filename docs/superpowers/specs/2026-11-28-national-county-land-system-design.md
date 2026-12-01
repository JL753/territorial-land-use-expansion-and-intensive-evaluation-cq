# 全国县级建设用地扩张与集约利用评价系统 — 设计文档

日期：2026-11-28　状态：已与用户确认（v2 + 两处修订），本文为扩充定稿

> 本文保留为原方案和 Plan 1 的历史基线。增量资料库、简单登录、AI 隔离、页面联动及剩余交付验收见[系统续建设计](2026-07-16-county-land-library-and-completion-design.md)；冲突之处在续建设计审阅确认后以该文为准。

## 1. 背景与目标

在既有重庆 21 区研究系统的基础上，全面替换为**全国县级尺度**的「基于国土空间大数据的建设用地扩张时空格局与集约利用评价系统设计与实现」（毕业设计）。

系统三大能力支柱：

1. **数据接入自动识别**：用户上传统计面板（Excel/CSV）、行政边界（GeoJSON/Shapefile）、分类栅格（GeoTIFF），系统自动探测结构、映射标准字段、生成数据版本与审计报告；
2. **全国县级分析与评价**：~2800 县级单元的建设用地扩张测算与熵权 TOPSIS 集约利用评价；
3. **AI 大模型全权限调度**：内置 LLM（本地 Ollama + 云端 API 双模式），通过「结构化工具 + 任意代码沙箱 + 管理确认」混合分层架构调度系统全部功能。

界面风格为「深空全息」（贾维斯式），以 CesiumJS 三维暗色星球为主视图。

## 2. 已确认决策

| 决策 | 结论 |
|---|---|
| 研究尺度 | 全国县级（~2800 单元）为主研究区 |
| 数据接入 | 面板 + 边界 + 栅格三类上传，系统自动识别 |
| AI 接入 | 本地 Ollama 优先 + 云端 OpenAI 兼容 API 可选 |
| AI 权限 | 真·任意代码执行，经沙箱隔离 + 全量审计 |
| AI 架构 | 混合分层（T1 工具 / T2 沙箱 / T3 管理确认） |
| 旧重庆系统 | 全面替换，旧代码归档至 legacy/，界面不复用 |
| 界面风格 | 深空全息（贾维斯式），Cesium 3D 为主视图 |
| 答辩演示模式 | 不做（时间轴播放为常规功能保留） |
| 使用说明 | 使用目标与用户流程提前设计，写入操作说明文档 |

## 3. 使用目标与用户流程（操作说明文档骨架）

本节保留操作说明的章节骨架。正式手册在[验收计划 D4](../plans/2026-07-16-county-land-system-completion-04-acceptance.md)中随系统交付，目前尚未生成。

### 3.1 使用目标

系统服务于国土空间规划与土地利用研究人员（单人使用，无多用户账号体系），解决四件事：

1. **标准化入库**：把多源国土空间数据（面板、边界、栅格）快速转为口径一致、来源可追溯的数据版本；
2. **自动测算**：一键计算建设用地扩张指标与集约利用评价，无需手写代码；
3. **自然语言分析**：通过 AI 工作台用中文提问完成查询、计算、制图与结论解读；
4. **可复现产出**：图表、数据、报告、会话记录均可导出归档，全流程留痕。

### 3.2 用户角色（使用场景，非账号）

- **数据管理员**：上传数据、确认字段映射、管理版本、查看审计报告；
- **分析研究员**：地图浏览、指标分析、评价计算、AI 问答、成果导出。

### 3.3 五条核心使用流程

1. **数据接入流程**：准备文件 → 拖入上传 → 系统探测类型 → 字段映射确认 → 入库 → 审计报告 → 版本生效
2. **地图浏览流程**：进入三维专题地图 → 选指标/年份/分组 → 全国/省/市/县钻取 → 点选县看档案与排名 → 导出快照/CSV
3. **评价分析流程**：面板就绪 → 运行熵权 TOPSIS → 查看权重/得分/排名 → 敏感性扫描 → 扩张-集约相关性
4. **AI 问答流程**：打开工作台 → 提问 → 观察工具/代码执行过程 → 结果渲染 → 一键「上墙」联动地图 → 导出会话
5. **成果导出流程**：图表 PNG / 数据 CSV / 自动分析报告 / AI 会话记录 → 归档

## 4. 代码目录结构（实施时的物理布局）

```
仓库根目录
├─ manage.py                  # Django 入口
├─ config/                    # Django settings（dev/prod 拆分）
├─ apps/
│  ├─ api/                    # DRF 路由与序列化（OpenAPI schema 出口）
│  ├─ ingest/                 # 数据接入层
│  │  ├─ detectors.py         #   文件类型探测（面板/边界/栅格）
│  │  ├─ mappers.py           #   中文字段别名映射字典
│  │  ├─ validators.py        #   代码/年份/数值校验
│  │  ├─ raster_tasks.py      #   栅格 zonal stats 后台任务
│  │  ├─ versions.py          #   版本管理（切换/回滚/比对）
│  │  ├─ audit.py             #   审计报告生成
│  │  ├─ models.py / views.py / serializers.py / tests/
│  ├─ analysis/               # 计算分析层
│  │  ├─ expansion.py         #   面积/增减/强度/增长率/重心/邻接
│  │  ├─ transitions.py       #   地类转移矩阵
│  │  ├─ topsis.py            #   熵权 TOPSIS + 等权 + 敏感性扫描
│  │  ├─ grouping.py          #   东中西东北/省级/城市群分组
│  │  ├─ report.py            #   自动分析报告（markdown）
│  │  ├─ duck.py              #   DuckDB/Parquet 读写封装
│  │  ├─ models.py / tasks.py / tests/
│  └─ agent/                  # AI 调度层
│     ├─ gateway.py           #   LLM 网关（Ollama/OpenAI 兼容、路由、SSE）
│     ├─ tools.py             #   T1 白名单工具（~12 个）
│     ├─ sandbox.py           #   T2 沙箱执行器
│     ├─ loop.py              #   执行循环（动作→执行→回灌→重试）
│     ├─ context.py           #   上下文注入模板
│     ├─ audit.py             #   AI 动作审计
│     ├─ models.py / views.py / tests/
├─ frontend/                  # Vue 3 + TS + Vite 工程
│  ├─ src/
│  │  ├─ api/                 #   由 openapi-typescript 生成的类型 + 请求封装
│  │  ├─ stores/              #   Pinia（app/data/agent 三个 store）
│  │  ├─ components/
│  │  │  ├─ common/           #   GlassPanel、KpiCard、HoloChart、MapLegend…
│  │  │  ├─ map/              #   CesiumGlobe、MapLibre2D、CountyPanel、Timeline…
│  │  │  └─ agent/            #   ChatStream、ActionTabs、SandboxOutput、ResultCard…
│  │  ├─ views/               #   五个页面（Home/MapPage/Analysis/Assistant/DataCenter）
│  │  ├─ styles/              #   深空全息主题 tokens 与全局样式
│  │  ├─ router.ts / main.ts / App.vue
│  └─ vite.config.ts（dev 代理 → Django /api 与 /media）
├─ data/                      # 指标字典、城市群成员表、区划参考数据（版本化）
├─ docs/                      # 设计文档、操作说明、论文、数据口径
├─ legacy/                    # 旧重庆系统代码归档（只读参考）
├─ CLAUDE.md                  # AI 改码规则与验证命令清单
└─ README.md
```

## 5. 系统总体架构

```
浏览器前端（Vue 3 + TS + Vite，深空全息 UI，5 页）
        │  REST（JSON） / SSE（AI 流式）
Django 后端（统一入口）
 ├─ apps/api      DRF REST 接口 + OpenAPI schema（前后端契约源）
 ├─ apps/ingest   数据接入层（上传/探测/映射/版本/审计）
 ├─ apps/analysis 计算分析层（栅格 zonal stats / 扩张指标 / TOPSIS / 分组对比）
 ├─ apps/agent    AI 调度层（LLM 网关 / 工具层 / 沙箱层 / 管理层 / 审计）
 └─ 静态托管       Vite 构建产物（whitenoise）
存储：SQLite 默认 / PostGIS 可选（同一 ORM，设置切换）
计算：DuckDB + Parquet（列式面板）、rasterio（栅格窗口统计）
AI：Ollama（本地）/ OpenAI 兼容端点（云端）
```

**数据流**：上传文件 → ingest 探测与映射 → 事务入库（版本化）→ analysis 计算（后台任务）→ Parquet/GeoJSON 产出 → api 供前端与 AI 调用 → agent 沙箱/工具读写（沙箱只读数据，输出隔离）→ 前端四方联动（地图/图表/表格/AI）。

**请求生命周期示例（AI 问答）**：用户提问 → `POST /api/v1/agent/threads/{id}/messages` → agent.loop 注入上下文 → LLM 产出动作（工具调用或代码）→ 执行 → 结果回灌 → 重复至结论 → SSE 逐段推送（delta/action/result/done）→ 前端渲染 + 审计落库。

## 6. 技术栈选型与 AI 可维护性设计

### 6.1 选型（AI 改码友好为第一原则）

| 层 | 选型 | 理由 |
|---|---|---|
| 后端 | Django + DRF + pytest + 全类型注解 | 语料最大、ORM/迁移成熟、测试即验收契约 |
| 前端 | Vue 3 + TypeScript + Vite + Pinia + vue-router + Element Plus | TS 编译期抓错；组件化小文件；语料海量；组件库免手写 CSS |
| 地图 | CesiumJS（3D 主视图）+ MapLibre GL JS（2D 备用视图） | 成熟 GIS 库；暗色星球 + 发光县面 |
| 图表 | ECharts 5 + vue-echarts | 成熟，暗色主题定制 |
| 契约 | DRF OpenAPI → openapi-typescript 生成前端类型 | 改接口立刻编译报错 |
| 测试 | pytest + Vitest + Playwright | 每轮 AI 改码后跑全套验收 |
| 存储/计算 | SQLite/PostGIS + DuckDB/Parquet + rasterio | 沿用仓库成熟用法 |
| AI | Ollama + OpenAI 兼容端点 | 双模式路由 |

### 6.2 AI 改码五道保险

1. **CLAUDE.md 项目规则**：写死架构约定、目录职责、验证命令，未来任何 AI 会话先读再动手；
2. **编译闸门**：`npm run type-check && npm run build` 不过 = 失败，立即回退；
3. **测试契约**：每个功能先写验收测试，改码后 `python manage.py test` + `npm run test` + Playwright 全绿才算完成；
4. **小文件规范**：组件 ≤200 行、单职责，模型/服务/视图分层，改动影响面最小；
5. **分阶段验收**：每轮改动附验证清单，不绿不提交。

### 6.3 明确不做（YAGNI）

- 原生移动端/桌面端（改为响应式 Web + PWA 离线缓存）
- 专题大屏页与脚本化答辩演示模式
- 多用户登录/权限体系（单机部署）
- 实时消息推送、协作编辑等在线平台功能
- 全国 3D 建筑级精细模型（县级面拉伸即可）

## 7. 数据接入层（apps/ingest）

### 7.1 文件类型探测（detectors.py）

判定顺序：扩展名 → 内容嗅探 → 失败则报「无法识别」并提示支持类型：

| 类型 | 扩展名 | 内容嗅探特征 |
|---|---|---|
| 统计面板 | .xlsx/.xls | Excel 魔数（PK\x03\x04 / D0CF11E0） |
| 统计面板 | .csv | 文本 + 逗号分隔 + 表头含已知字段别名 |
| 边界 | .geojson/.json | JSON 且 `type == "FeatureCollection"` 或含 features[].geometry |
| 边界 | .shp（需 .dbf/.shx 同传） | Shapefile 魔数 0x0000270A |
| 栅格 | .tif/.tiff | TIFF 魔数（II*\0 / MM\0*） |

### 7.2 统计面板识别流程

1. **读入**：openpyxl/pandas 读第一个工作表（CSV 自动嗅探分隔符与编码）；
2. **定位表头行**：前 20 行内找含 ≥2 个已知字段别名的行作为表头；
3. **列映射**：对每个表头做归一化（去空格、全半角统一、大小写统一）后查别名字典：

| 标准字段 | 别名（例） |
|---|---|
| region_code | 行政区划代码、行政代码、区县代码、县级代码、adcode、code、地区代码 |
| region_name | 区县、县、区、地区、名称、行政区、region、name |
| year | 年份、年、year、时间 |
| population_resident | 常住人口、常住总人口、resident population |
| population_household | 户籍人口、年末总人口、总人口、户籍总人口 |
| gdp | 地区生产总值、生产总值、GDP、国内生产总值 |
| secondary | 第二产业增加值、第二产业、二产增加值、二产 |
| primary | 第一产业增加值、第一产业、一产增加值、一产 |
| tertiary | 第三产业增加值、第三产业、三产增加值、三产 |
| gdp_per_capita | 人均GDP、人均地区生产总值 |
| fiscal_revenue | 一般公共预算收入、地方财政收入、财政收入 |
| urban_area | 建成区面积、城市建设用地面积 |

4. **行解析**：区县代码优先（6 位数字、允许前导零）；无代码列时用名称对照行政区字典匹配；年份取年份列或文件名/表名中的 4 位数字；
5. **单位识别**：数值单元格出现「万人/亿元/万元/千元」后缀或列头单位时自动换算为统一单位（人/万元）并记录在口径字段；
6. **校验**：主键（region_code + year）唯一性；年份范围 1980—当年；数值非负；GDP 构成和（一产+二产+三产≈GDP）超 5% 偏差时警告；
7. **映射预览**：弹窗展示「原表头 → 标准字段 → 识别样例值」，允许用户改名/跳过列/指认代码列，确认后事务入库；
8. **来源凭证**：每条记录挂 source_file、sha256（上传时算）、mapped_columns JSON、quality（A=官方直链人工核对 / B=OCR 转录 / C=聚合站转录 / S=系统自动识别待确认）、上传时间。

### 7.3 边界识别流程

1. **层级探测**（行政区代码规则）：后 4 位为 0000 → 省级；后 2 位为 00 → 市级；其余 → 县级（直辖市区县、自治州辖县均适用）；`parent_code` 按编码规则推导并校验存在性；
2. **代码字段探测**：属性中找 adcode/行政区划代码/code 等别名；
3. **CRS 处理**：坐标经度超出 ±180 判定为投影坐标（提示选择 EPSG）；GeoJSON 无 CRS 字段默认 WGS84；**GCJ-02 无法自动判定**——上传时提供「坐标加密类型」选择（WGS84/GCJ-02），GCJ-02 用既有反解流程转 WGS84；
4. **入库**：生成全国-省-市-县层级树；与已有版本代码冲突时拦截报错；同一代码不同几何差异 >5% 时警告。

### 7.4 栅格识别与 zonal stats

1. **探测**：唯一值 ≤30 且全为整数 → 分类栅格；nodata 值读取；年份从文件名 4 位数字提取，缺失时让用户填写；CRS 读取（无 CRS 时要求指定）；
2. **口径**：建设用地 = 分类体系中的不透水面类别（CLCD 类别 8）；用户可在映射确认时指定类别编码；遥感不透水面 ≠ 法定建设用地，界面与论文均注明；
3. **对齐**：多期栅格重采样至统一参考网格（EPSG:6933 等积 30m，沿用既有实现）；参考网格以第一期上传的栅格为准；
4. **zonal stats**：以 256 行块窗口读取（rasterio），逐块把像元类别归属到县级（预建县代码栅格索引）；产出「县 × 年 × 类别」面积表（像元数 × 0.0009 km²）；
5. **任务化**：入 RasterTask 表后台执行，前端进度条轮询；失败可重试；产出挂数据版本。

### 7.5 版本管理与审计

- 每次导入（面板/边界/栅格）生成一个 DataVersion（release-manifest 模式：kind、标签、文件清单、sha256、统计摘要）；
- **切换**：激活某版本为当前口径；**回滚**：一键回到上一版本；**比对**：两版本间差异报告（记录数、字段、面积汇总）；
- 导入在事务内完成，校验失败整体回滚；
- 审计命令 `python manage.py audit` 输出 JSON/Markdown：主键重复、缺值、异常值、口径不一致、构成和偏差。

## 8. 计算分析层（apps/analysis）

### 8.1 扩张测算公式

- 建设用地面积：A_it = 像元数 × 0.0009 km²（30m 网格）；行政区面积 S_i 由等积投影几何计算
- 净增：ΔA = A_it − A_is；新增/减少：同一像元的类别转换（差额应与净增相符）
- 年均扩张强度：ΔA / [S_i × (t−s)] × 100%
- 年均增长率（CAGR）：[(A_it/A_is)^(1/(t−s)) − 1] × 100%
- 邻接分类：新增像元四邻域含期初建设用地 → 邻接新增；四邻域有值且无期初建设用地 → 非邻接新增；邻域含缺测 → 邻接未知
- 重心：区内建设用地像元中心等权平均；位移距离 + 相对网格北的方位角
- 转移矩阵：分类体系 n 类 → n×n 转移面积表（默认 CLCD 9 类，按上传体系自适应）

### 8.2 熵权 TOPSIS

- 指标：人口密度 = 人口/建设用地面积，单位 GDP = GDP/面积，单位二产 = 二产/面积（同年同县）；正向指标；指标自动适配（面板缺哪列记录口径并跳过）
- 极差标准化 → p_ij = z_ij/Σz_ij → 信息熵 e_j = −Σ p_ij·ln p_ij / ln n（0·ln0=0）→ 权重 w_j = (1−e_j)/Σ(1−e_j)
- 正负理想点取 w_j·z_ij 的列最值；D_i⁺/D_i⁻ 欧氏距离；接近度 C_i = D_i⁻/(D_i⁺+D_i⁻) ∈ [0,1]；县名次在年份内部计算
- 常数指标零权重并从距离空间剔除；**等权 TOPSIS 对照**（排序敏感性）；**66 套权重扫描**（批量敏感性）
- 结果快照存 EvalRun + Parquet，前端可查权重表/得分/排名

### 8.3 分组与关联

- 分组体系：①四大板块（东/中/西/东北，国家统计局口径，成员表在 data/ 维护）②省级 ③城市群（默认 19 个国家级城市群成员表，data/ 维护）
- 组间对比：组内县级等权均值；扩张强度与期末集约得分的 Spearman 系数（**描述性口径**，论文注明不证明因果）

### 8.4 任务与产出

- 长任务（栅格 zonal stats、评价重算、敏感性扫描）入任务表后台执行，前端轮询；结果缓存 Parquet，版本切换后自动失效重建
- 产出：Parquet 面板、县级 GeoJSON（指标属性合并）、图表数据 JSON、自动分析报告 report.md

## 9. AI 调度层（apps/agent）

### 9.1 LLM 网关（gateway.py）

- **配置**：`.env` 中 `CQ_AI_BACKEND = ollama | openai | auto`；Ollama 地址/模型名、云端 base_url/api_key/model；
- **能力探测**：云端默认支持 function calling → **工具优先路由**；本地 Ollama 默认 → **代码优先路由**（提示词指导模型输出可执行 Python，不依赖原生 tool call）；
- **统一消息格式**：内部统一为 `{role, content, tool_calls}`，两端各自适配；
- **SSE 输出**：事件流 `delta`（文本增量）/`action`（动作开始：工具或代码）/`result`（执行结果摘要）/`done`（含 token 统计）。

### 9.2 T1 工具层（tools.py，只读白名单）

| 工具 | 参数 | 返回 |
|---|---|---|
| query_panel | 县代码/名称、年份范围、指标列表 | 面板行 |
| district_profile | 县代码 | 四期指标、排名、档案摘要 |
| ranking | 指标、年份、前 N、分组 | 排名表 |
| run_evaluation | 年份范围、指标选择、权重模式（熵权/等权/自定义） | 得分与排名 |
| list_versions | — | 数据版本清单 |
| read_report | 报告名 | 分析报告 markdown |
| describe_dictionary | — | 数据字典摘要 |
| list_groups | 分组体系 | 成员县清单 |

工具执行结果以结构化文本回灌模型，保证本地小模型也可读。

### 9.3 T2 沙箱层（sandbox.py，任意代码）

- **执行方式**：`subprocess.run([sys.executable, "-I", "-c", code], cwd=workspace, timeout=60)`（`-I` 隔离模式防本地模块注入）
- **资源限制**：超时 60s（可配置）；内存上限 1GB（Windows 用 Job Object，Linux 用 resource 模块，跨平台封装）
- **数据访问**：数据目录以**只读路径**暴露（SQLite 以 `mode=ro` URI 打开；Parquet 只读；面板/边界走 sqlite3/duckdb 只读查询）；**写入只允许 workspace**（会话专属临时目录，会话结束清理）
- **预装白名单库**：pandas、numpy、duckdb、matplotlib、json、math、statistics、sqlite3、csv、collections、datetime、pathlib、re
- **输出契约**（写入上下文注入，模型照做）：数值结论 `print(json.dumps(...))` 到 stdout；图表保存 `workspace/chart.png`；表格保存 `workspace/result.csv`——执行后系统自动收集 stdout/stderr 与 workspace 产物回灌模型并渲染
- **失败重试**：捕获 traceback 末尾 2000 字符回灌模型，提示修正，最多 3 次；耗尽后向用户展示完整过程记录

### 9.4 T3 管理层

AI 触发以下动作时前端弹确认框（默认拒绝）：数据导入、重建缓存、切换数据版本、修改系统配置。

### 9.5 执行循环（loop.py）

```
注入上下文 → LLM 产出（工具调用 或 代码块）
  → 执行（T1 工具 / T2 沙箱）→ 审计落库
  → 结果回灌 → LLM 继续 or 输出结论
  → 失败则回灌 traceback（≤3 次）
  → 产出最终回答（含可渲染结果：表格/图表/地图指令）
```

### 9.6 上下文注入（context.py，每次会话自动注入）

1. 数据字典摘要：当前版本字段、单位、口径、质量标注、缺失情况；
2. 行政区代码规则与当前版本县级数量；
3. 系统能力说明：可用工具清单、沙箱输出契约、禁止事项（如不得修改数据目录）；
4. 当前前端全局状态（指标/年份/选中县），供「上墙」联动。

### 9.7 审计（audit.py）

每次 AI 动作记录：时间、模型、动作类型（tool/sandbox/admin）、动作内容摘要、执行结果摘要、耗时、状态；审计页可查、可导出 CSV；作为论文「AI 调度审计」素材。

## 10. 前端设计（frontend，5 页）

### 10.1 「深空全息」设计系统 tokens

| Token | 值 |
|---|---|
| 底色 | 渐变 #04070f → #0a1428；星空粒子背景（轻量 canvas，≤200 粒子） |
| 主色 | 青 #00e5ff（主）；紫 #7c4dff（辅）；琥珀 #ffb300（强调/警示） |
| 文本 | 主 #d7e8f5；次 #6f8ba3；等宽数字字体（KPI 用） |
| 面板 | 玻璃拟态：rgba(10,20,40,0.6) + backdrop-blur 12px + 1px 青色 20% 边框 + 圆角 12px + 扫描线纹理（repeating-linear-gradient，3% 透明度）+ 顶部流光描边动画（3s linear 循环） |
| 动效 | KPI 数字滚动 800ms；县面 hover 辉光 200ms；面板入场 fade+translateY 300ms；AI 响应光环（对话等待时旋转光晕） |
| 组件库 | Element Plus 暗色主题：CSS 变量全覆盖（--el-color-primary: #00e5ff 等） |
| 地图 | Cesium 暗色星球：无 imagery 底图、球体基色 #0a1428、星空 skyBox；县面青描边 + 指标色填充 + 归一化拉伸 + hover 辉光；**离线可用，不依赖 ion token** |
| 口径注记 | 3D 拉伸高度为指标视觉编码、非真实高程——地图页底部固定注记 + 论文口径 |

### 10.2 页面与组件

**路由**：`/`（指挥中心）、`/map`（三维专题地图）、`/analysis`（数据分析室）、`/assistant`（AI 工作台）、`/data`（数据接入中心）。

**① 指挥中心（Home.vue）**

```
┌────────────────────────────────────────────┐
│ 顶栏：系统名 · 数据版本 · AI 状态 · 时间     │
├───────────┬────────────────────────────────┤
│ KPI 面板  │          Cesium 3D 地球        │
│ (数字滚动)│      （概览视图，缓慢自转，     │
│ ·总量     │        按省着色可点击）         │
│ ·年均扩张 │                                │
│ ·评价概览 │                                │
│ ·县数版本 │                                │
├───────────┴────────────────────────────────┤
│ 底部光条：任务状态 · 版本信息 · 快捷入口     │
└────────────────────────────────────────────┘
```
组件：KpiCard、OverviewGlobe、StatusBar。

**② 三维专题地图（MapPage.vue）**

```
┌────────────────────────────────────────────────────────┐
│ 工具栏：指标▾ 年份▾ 分组▾ | 2D/3D切换 | 导出CSV/PNG     │
├──────────────┬─────────────────────────────────────────┤
│ 全息侧卡      │            Cesium 主视图                │
│ ·选中县档案   │  县面 choropleth + 归一化拉伸 + 青描边   │
│ ·趋势折线    │  钻取：全国→省→市→县（面包屑）           │
│ ·全国排名    │  hover 辉光 · 点击选中 · 相机飞行        │
│ ·分布直方图  │                                          │
│ ·TOP10 排名  │                                          │
├──────────────┴─────────────────────────────────────────┤
│ 底部：时间轴（年份切换+自动轮播）· 图例/统一色阶 · 版本  │
└─────────────────────────────────────────────────────────┘
```
组件：CesiumGlobe、MapLibre2D（切换视图）、CountyPanel、Timeline、MapLegend、Toolbar。

**Cesium 实现要点**：县面用 GeoJSONDataSource 按省懒加载（钻取到省才加载该省县级几何，单省几十 KB）；全国级视图只显示省级面；extrudedHeight = 指标归一化 × 常量；hover/点击用 ScreenSpaceEventHandler；选中县相机 flyTo 并打开侧卡。

**③ 数据分析室（Analysis.vue）**

全息图表墙（grid 可拖拽重排卡片）：扩张趋势折线、地类转移热力/桑基、TOPSIS 排名条形、权重敏感性雷达、扩张-集约散点；顶部 X/Y 变量自选下拉，选择变化全墙联动。

**④ AI 工作台（Assistant.vue）**

```
┌───────────────────────────┬──────────────────────┐
│ 对话主区（SSE 打字机+光环） │ 过程区（三 tab）      │
│ ·用户/AI 气泡             │ ·工具调用（逐步亮起） │
│ ·表格/图表直接渲染在流中   │ ·代码预览（高亮）     │
│ ·「上墙」按钮→联动地图     │ ·沙箱输出（stdout/图）│
│ ·会话历史侧栏 · 模型指示   │                      │
└───────────────────────────┴──────────────────────┘
```
组件：ChatStream、ActionTabs、SandboxOutput、ResultCard、ThreadList、ModelBadge。审计记录入口在本页右上角。

**⑤ 数据接入中心（DataCenter.vue）**

上传向导（拖拽区 → 类型探测动画 → 映射确认表格【原表头/标准字段/样例值三列，可改名/跳过】→ 进度环 → 完成审计摘要）；版本时间线（切换/回滚/比对）；数据字典与来源凭证表；栅格任务进度；审计报告查看。

### 10.3 全局机制

- **Pinia store**：
  - `appStore`：year、indicator、group、selectedCounty、viewMode（2D/3D）
  - `dataStore`：versions、dictionary、grouping
  - `agentStore`：thread、streaming、model、lastResult（供上墙）
- **联动**：地图↔图表↔表格↔AI 四方都读写 appStore，AI「上墙」即写 appStore 并跳转 /map；
- 响应式布局 + PWA 离线缓存（应用壳）。

## 11. 数据模型（字段级）

- **Region**：code（char6, PK）、name、level（province/city/county）、parent_code（FK, 可空）、geom（GeoJSON 文本）、centroid_lon/lat、boundary_version（FK DataVersion）
- **PanelRecord**：id、version（FK DataVersion）、region（FK Region）、year（int）、population_resident、population_household、gdp、primary、secondary、tertiary、gdp_per_capita、fiscal_revenue、urban_area（全部可空）、source_file、sha256、mapped_columns（JSON）、quality（A/B/C/S）、created_at；约束：unique(version, region, year)
- **IndicatorDict**：key（标准字段名）、canonical（中文规范名）、aliases（JSON 列表）、unit、direction（+/-）
- **DataVersion**：id、kind（panel/boundary/raster）、label、manifest（JSON）、status（active/superseded）、created_at、activated_at
- **RasterTask**：id、raster_file、year、class_code（建设用地类别编码）、status（pending/running/done/failed）、progress、result_manifest、error、created_at、finished_at
- **EvalRun**：id、params（JSON：年份/指标/权重模式）、weights（JSON）、scores_ref（Parquet 路径）、created_at
- **AgentThread**：id、title、model、backend、created_at
- **AgentMessage**：id、thread（FK）、role、content、tokens、created_at
- **AgentAction**：id、thread（FK）、layer（tool/sandbox/admin）、action（名称/代码摘要）、result_summary、duration_ms、status、created_at
- **ImportAudit**：id、version（FK）、report（JSON）、created_at

## 12. API 端点（主要）

> 注：Plan 1 实现后与下表对齐（2026-11-28 同步）：版本与任务端点归入 `/api/v1/ingest/` 前缀，探测并入 upload 响应，未实现的端点（regions/observations/evaluation/agent 等）由 Plan 2-4 按此表补齐。

| 端点 | 方法 | 说明 | 状态 |
|---|---|---|---|
| /api/v1/ingest/versions/ | GET | 数据版本清单 | ✅ Plan 1 |
| /api/v1/ingest/versions/{id}/activate | POST | 切换版本（T3 动作走确认） | ✅ Plan 1 |
| /api/v1/ingest/versions/rollback | POST | 回滚到最近被取代版本 | ✅ Plan 1 |
| /api/v1/ingest/versions/diff | POST | 两版本面板记录数比对 | ✅ Plan 1 |
| /api/v1/regions/?level=&parent= | GET | 行政区（几何懒加载，按省出） | Plan 2 |
| /api/v1/observations/?region=&year=&indicators= | GET | 面板查询（供地图/图表/AI 工具共用） | Plan 2 |
| /api/v1/indicators/ | GET | 指标字典 | Plan 2 |
| /api/v1/evaluation/run | POST | 运行评价（参数：年份/指标/权重模式） | Plan 2 |
| /api/v1/evaluation/{id}/ | GET | 权重/得分/排名 | Plan 2 |
| /api/v1/analysis/report/ | GET | 自动分析报告 | Plan 2 |
| /api/v1/ingest/upload | POST | 上传（探测与映射预览随响应返回） | ✅ Plan 1 |
| /api/v1/ingest/confirm | POST | 确认映射入库 | ✅ Plan 1 |
| /api/v1/ingest/tasks/{task_id}/ | GET | 栅格/计算任务进度 | ✅ Plan 1 |
| /api/v1/agent/threads/ | GET/POST | 会话管理 | Plan 3 |
| /api/v1/agent/threads/{id}/messages | POST | 发消息 | Plan 3 |
| /api/v1/agent/threads/{id}/stream | GET(SSE) | 流式响应 | Plan 3 |
| /api/v1/agent/audit/ | GET | AI 动作审计 | Plan 3 |
| /api/v1/schema/ | GET | OpenAPI（前端类型生成源；ingest 视图的响应 schema 将在 Plan 2 补 @extend_schema） | 部分 |

## 12a. Plan 1 实现与设计的已知差异（延期记录）

1. **名称匹配导入延期**：spec §7.2「无代码列时用名称对照行政区字典匹配」未实现——无 region_code 列的面板在确认时报 400。列入 Plan 2 数据采集阶段实现（`import_panel` 增加名称→代码字典匹配）。
2. **Shapefile 延期**：.shp 可探测但导入明确拒绝（GeoJSON 可用）。Plan 2 视需要加 pyshp 解析。
3. **分块上传/后台任务延期**：栅格导入当前为同步逐县 bbox 窗口处理（已留 progress_cb 钩子）；全国 GB 级栅格的后台线程化、断点续跑、抽稀预览在 Plan 2 立项。
4. **主键重复拦截**：实现为 update_or_create 去重 + DB 唯一约束（同版本内幂等），审计报告统计实际入库记录数；与 spec 措辞「拦截提示」等价但形式不同。
5. **CRS 校验**：边界导入不校验投影坐标（经度 >180）与几何差异警告，Plan 2 补。

## 13. 错误处理

- 上传/映射失败：界面给出可读原因 + 映射预览修正机会，失败不产生脏数据（事务回滚）
- 栅格任务失败：任务状态标记 + 日志 + 重试按钮
- 沙箱超时/超内存/异常：错误回灌 LLM 触发重试，重试耗尽后向用户展示过程记录
- 版本回滚：目标版本切换原子完成；依赖的缓存/产出自动失效并重建
- AI 接口不可用：工具层降级为直接操作界面，明确提示「AI 未连接」；云端/本地自动切换（auto 模式）
- 前端 API 错误：全局拦截器统一 toast，玻璃面板样式

## 14. 测试与验收

### 14.1 测试用例清单（关键项）

| 层 | 用例 |
|---|---|
| ingest | ①面板：中文表头自动映射（别名覆盖≥10 个标准字段）②代码列缺失时名称匹配③年份从文件名提取④单位「万人/亿元」换算⑤主键重复拦截⑥GCJ-02 边界反解⑦栅格类别探测⑧zonal stats 面积与已知值对照（合成小栅格）⑨版本回滚原子性 |
| analysis | ⑩面积/净增/强度/CAGR 公式（合成数据手算对照）⑪邻接分类三态⑫TOPSIS 得分∈[0,1]、权重和=1、常数指标剔除⑬等权对照生成⑭66 套扫描完成⑮转移矩阵行和=期初面积 |
| agent | ⑯沙箱超时终止⑰沙箱内存限制⑱沙箱只读（写数据目录失败）⑲工具查询返回正确⑳失败重试≤3 次㉑审计记录落库 |
| 前端 | ㉒store 联动（改年份→地图与图表同变）㉓类型编译通过㉔上传向导完整流程（Playwright）㉕AI 问答→上墙联动（Playwright，mock LLM） |

### 14.2 验证命令清单（写入 CLAUDE.md）

```bash
# 后端
python manage.py check && python manage.py test
# 前端
cd frontend && npm run type-check && npm run build && npm run test
# 端到端
cd frontend && npm run test:e2e
```

### 14.3 里程碑验收标准（每阶段 Definition of Done）

1. **骨架+接入层**：上传三类文件 → 探测 → 映射确认 → 入库 → 审计报告全流程可演示；pytest 覆盖 ①—⑨
2. **计算分析层**：真实数据产出扩张指标与 TOPSIS 结果，与手算/外部已知值抽样对照通过；用例 ⑩—⑮ 绿
3. **AI+前端**：五个页面完整可用，沙箱安全用例 ⑯—㉑ 绿，Playwright 主流程绿
4. **实证+论文**：分析报告生成、数据审计通过、论文初稿
5. **定稿**：全套测试绿、操作说明文档完成、部署手册完成

## 15. 部署

- **开发/答辩**：`python manage.py runserver`（SQLite + 本机 Ollama）；前端 dev 用 `npm run dev`（Vite 代理），生产构建 `npm run build` 后由 whitenoise 托管
- **生产**：Dockerfile + compose（PostGIS 可选）；`.env` 关键变量：DB_ENGINE、CQ_AI_BACKEND、CQ_OLLAMA_MODEL、CQ_AI_BASE_URL、CQ_AI_API_KEY、CQ_AI_MODEL
- **PWA**：离线缓存应用壳与静态资源
- **栅格处理资源**：全国四期 CLCD 逐县 zonal stats 预计单机数小时级，任务可断点续跑

## 16. 交付清单

- 系统源码（Django + Vue3/TS，含 CI 配置与 CLAUDE.md）
- 数据接入层：上传、识别、映射、版本、审计
- 计算分析层：扩张指标、TOPSIS、分组对比、报告
- AI 调度层：双模型网关、工具层、沙箱层、审计
- 前端五页 + 深空全息设计系统
- 操作说明文档（使用目标、五条用户流程、页面操作详解）
- 数据字典、来源凭证、数据审计报告
- 测试报告、部署手册
- 论文（Word/PDF + Markdown 源稿）、开题报告、答辩 PPT

## 17. 论文设计

- **题目**：基于国土空间大数据的建设用地扩张时空格局与集约利用评价系统设计与实现
- **研究问题**：① 2010—2022 全国县级建设用地扩张的规模、速度与空间格局（东西差异、城市群集聚）；② 县级集约利用水平分布与演变及扩张-集约关联；③ 数据自动接入 + AI 调度系统的设计与实现
- **数据**：全国县级边界（DataV，已验证可得）、县域统计面板（《中国县域统计年鉴》/各省年鉴，用户上传）、CLCD 2010/2015/2020/2022 四期栅格（用户上传）
- **章节**：绪论 / 理论基础与关键技术（含大模型调度与全息可视化）/ 研究区与数据 / 扩张时空格局 / 集约利用评价 / 系统需求与总体设计（数据接入层、AI 调度层为重点）/ 系统实现与测试 / 结论展望

## 18. 时间计划（约 6 个月）

| 阶段 | 时间 | 交付 |
|---|---|---|
| 设计定稿 + 开题报告 | 12 月 | 本设计文档、开题报告 |
| 系统骨架 + 数据接入层 | 12 月—1 月 | 上传识别、版本、审计可运行 |
| 全国数据采集 + 计算分析层 | 1—2 月 | 面板/边界/栅格入库，扩张+评价结果 |
| AI 调度层 + 前端五页 | 2—3 月 | 混合分层 AI、三维地图页、工作台 |
| 实证分析 + 论文初稿 | 3—4 月 | 结果章节、论文草稿 |
| 测试审计 + 论文定稿 | 4—5 月 | 测试报告、审计报告、操作说明文档、论文送审稿 |
| 答辩准备 | 5—6 月 | PPT、常见问答 |
