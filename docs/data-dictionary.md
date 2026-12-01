# 数据字典

本字典说明资料库中实际存储的对象、字段与口径。它与代码中的模型、序列化器和导入规则对应；数值示例只用于解释格式，不代表已获得真实数据。

## 1. 对象关系

```
原件（Asset, 按 SHA-256 寻址）
  └─ 上传（UploadSession，可续传）──┬─ 导入批次（ImportBatch）── 任务（Job）
                                    │        └─ 证据（Evidence，工作表/行列/原值/转换）
                                    │        └─ 事实（PanelFact，不可变）
                                    └─ 边界版本（BoundaryEdition） / 栅格分幅（RasterTile）
快照（CatalogSnapshot, 不可变清单）
  └─ 面板分片（PanelPartition）── 选值（PanelChoice：事实 + 证据集）
工作指针（CatalogHead：当前快照 id + 单调修订号 revision）
核对项（LibraryConflict：待人工采用/排除的竞争值）
分析运行（Analysis Run：固定输入快照、方法版本、参数与产物）
```

- **原件**以内容摘要为身份；同字节改名复用物理存储，同名异内容共存。文件名只是元数据。
- **事实**是不可变观测：区划版、区县、年份、指标、定义摘要任一不同即为不同事实。
- **快照**是不可变发布清单：`panel`（区划版×省×年 → 分片）、`boundaries`、`rasters`、`accepted_inputs`。变更时复制受影响分片，不原地改写。
- **工作指针**通过修订号比较并交换；激活/回滚只移动指针，不改历史。

## 2. 面板事实与单位

### 2.1 指标键

| 键 | 名称 | 规范单位 |
|---|---|---|
| `population_resident` | 常住人口 | 人 |
| `population_household` | 户籍人口 | 人 |
| `gdp` | 地区生产总值 | 万元 |
| `primary` | 第一产业增加值 | 万元 |
| `secondary` | 第二产业增加值 | 万元 |
| `tertiary` | 第三产业增加值 | 万元 |
| `gdp_per_capita` | 人均地区生产总值 | 元 |
| `fiscal_revenue` | 一般公共预算收入 | 万元 |
| `urban_area` | 建成区面积 | km² |

### 2.2 口径字段（定义的一部分）

| 字段 | 取值 | 含义 |
|---|---|---|
| `price_basis` | `nominal` / `constant` | 当年价 / 不变价；口径不同不能合并 |
| `price_base_year` | 年份 | 不变价的基年 |
| `population_type` | `resident` / `household` | 常住 / 户籍人口 |
| `scope` | `whole_region` 等 | 全县、城镇、城区、农村、建成区、市辖区等统计范围 |

单位换算只改变表示（如亿元→万元），不改变口径。定义摘要由 `sha256_json({"indicator": 指标键, **口径})` 计算；单位、价格基年、人口类型或统计范围不同的事实不会互相覆盖。**空值不是零**：缺测保持为空，不参与比值分母。

### 2.3 证据

| 字段 | 说明 |
|---|---|
| `asset_sha256` | 来源原件摘要，可按授权下载 |
| `location` | 工作表、行列（含索引起点）、分幅/要素等可定位信息 |
| `raw_text` / `raw_unit` | 原文值与原单位 |
| `conversion` | 采用的换算与规则说明 |
| `rule_version` | 生成该证据的导入规则版本（当前 `library-import-2`） |

同一事实的同一来源位置只登记一次；再次上传相同字节不增加权重。

## 3. 边界

- 行政区代码为六位字符串；层级 `province` / `city` / `county`，县级候选只有在该区划版中被确认 `county` 才可入库。
- 几何以 GeoJSON 文本存储，不依赖 PostGIS；边界版本记录名称、适用年代与内容摘要，历史版本共存。
- 坐标系：GeoJSON 采用 EPSG:4326；原件若为 GCJ-02，必须在核实后显式声明，导入时反解。Shapefile ZIP 必须配套 `.dbf` 等必需成员。
- 同一区划版内代码与名称的对应由导入时核验；同名县按上级代码区分。

## 4. 分类栅格

| 字段 | 说明 |
|---|---|
| `product` | 产品名称（如 CLCD） |
| `year` | 版本年份 |
| `classes` | 类别字典：原始编码 → 定义标签 |
| `built_class` | 研究目标类别（如 8=不透水面）；不声明时不推断 |
| `crs` | 原件坐标系；分析时统一到 EPSG:6933 |
| `nodata` | 原件的 nodata 值；**有效类别 0 不默认当作 nodata** |

- 分幅（tile）是场景成员；场景以 `composition_digest` 固定完整组成。追加相邻分幅生成新组成，不向旧快照引用的场景补成员。
- 面积计算：30 m 等积网格单像元 0.0009 km²；单期库存按单期有效像元，两期变化与转移矩阵按共同有效像元；四邻接允许跨分幅邻居，缺测为未知。
- 分幅数量不是县域有效覆盖率；覆盖不足的县不能据此评价，也不得用部分覆盖分母计算整县指标。

## 5. 导入批次与任务

| 字段 | 说明 |
|---|---|
| `batch.status` | `queued` / `running` / `succeeded` / `failed` / `rejected` |
| `batch.counts.outcome` | `published` / `unchanged` / `review_required` / `failed` |
| `batch.counts.facts` | 新增事实数；`source_merges` 同值补来源；`duplicates` 重复上传 |
| `batch.issues.pending` | 待补声明或无法自动确认的条目及原文位置 |
| `batch.result_snapshot_id` | 发布得到的快照；`null` 表示没有发布 |
| `job.stage` | `check_inputs` / 解析窗口 / `publish` / `parse_failed`；`total` 为空表示分母未知 |
| `can_reopen` / `can_retry` | 仅上传所有者可修订声明/重试；共享读账号只看到已发布的批次摘要 |

同一账号同一 `request_id` 同正文重放返回原批次；同 ID 不同正文返回 409。不同请求是否复用过去导入，取决于实际声明、证据与当前快照支线，而不是文件字节相同。

## 6. 快照、版本与核对

| 对象 | 关键字段 |
|---|---|
| 快照 | `snapshot_id`、`parent`、`manifest`、创建时间、创建账号 |
| 工作指针 | `snapshot_id`、`revision`（单调递增） |
| 版本事件 | 事件修订、动作（`publish`/`resolve`/`activate`/`rollback`）、前/后快照、账号、理由 |
| 核对项 | 区划版、区县、年、指标、定义摘要、单位、候选事实列表、当前选值事实 |

- 版本差异区分 `panel.revised`（值改变）与 `panel.sources_changed`（值不变、证据增减）。
- 核对决议记录理由、账号、当时修订与候选证据；排除不改变选值，只保留审计并移出该候选。

## 7. 分析结果

| 运行类型 | 结果指标键 | 单位/含义 |
|---|---|---|
| 扩张 | `target_area_km2` | 目标类别面积 km² |
| 扩张 | `net_area_km2` | 期末−期初 km² |
| 扩张 | `annual_intensity_pct` | 年化强度 %；起期为零时为空 |
| 集约 | `topsis_score` / `equal_score` | 综合得分（无量纲） |
| 集约 | `topsis_rank` / `equal_rank` | 同年名次 |
| 关联 | `association_intensity_pct` / `association_topsis_score` | 匹配样本上的两个变量 |

每个运行固定：输入快照、方法版本、参数、边界版本、样本范围与年份、产物摘要。导出与证据都引用同一运行；历史运行不随资料切换而改变。

## 8. AI 会话、审计与审批

| 对象 | 说明 |
|---|---|
| 会话 | 归属账号、标题、创建时间 |
| 请求 | `request_id`、绑定快照（可含运行）、模型类型（`ollama`/`cloud`）、云端发送范围 |
| 事件 | 序号、类型（`delta`/`action`/`result`/`error`/`done`）、JSON 内容；重连按序号续读 |
| 审计 | 层级、动作、状态、耗时、模型标签、摘要与来源；不记录凭据 |
| 审批 | 动作、参数摘要、基础修订、过期时间、决定状态；一次性使用，绑定账号与原会话 |

批准只对应当次提议；后台发布前复核审批有效性、目录修订、输入摘要与登录会话。
