# 重庆区县研究库与复算

本地交付包包括已发布的资料快照、结果与前端构建。仓库保留处理脚本、数据指纹、统计面板与派生结果。数据库、原始影像、访问凭据不进入 Git。研究对象为遥感建成类代理，不能充当法定建设用地、效率达标或地籍调查成果。

## 打开交付包

请将交付包解压至新目录，保留完整的 `state/`。安装 Python 3.12 后，在系统目录双击 `start.bat` 或运行 `python start.py`。首次联网安装依赖，为 `research` 设置本地密码，登录 http://127.0.0.1:8000/ 。在「当前资料库」查看已发布运行和对应证据。原件与数据库仅随私有交付包提供。使用 GitHub 源码新建的库为空，可直接访问「重庆实证图集」浏览固定成果。

## 从头复算

使用全新项目目录与空数据库，确保未设置指向既有库的 LAND_DB_PATH 和 LAND_LIBRARY_ROOT。从交付包系统目录的 state/library 提取已经归档的 12 份文件。以下示例将其位置写为 /path/to/state/library。使用新建账号登录。新库的编号由插入顺序确定，阅读导入输出并核对边界编号。若中断发生在两个导入批次之间，先查批次再换新库验证。不要覆盖原库。

    python -m pip install -r requirements.txt
    python research/unpack.py /path/to/state/library inputs/sources
    python manage.py migrate
    python manage.py createsuperuser --username researcher
    python manage.py load_chongqing --actor researcher --archived --data inputs/sources
    python manage.py analyse_chongqing --actor researcher --edition 1 --task all

运行命令串行调用原有 worker。若另有后台 worker，请先暂停以免争用。相同账号、快照、参数已成功的运行会复用。分析页支持手动选择单期存量，或选至少两年计算相邻区间。单期存量仅含面积和有效覆盖，不生成转移与扩张。跨版 WorldCover 在前端和 API 层均限制为单期。IO 年序列在两期有值的共同像元统计转入和转出，最低覆盖设为 95%。承载与产出评价另要求单期完全覆盖、面积为正且面板齐全。关联阶段还有共同范围完整性要求。不同样本组不得拼接为连续排名。

## 从外部公开分区重建

另需 requests 和 geopandas。先在 research/data 保存 https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json 为 cq.json，核对 original.sha256。若服务更新导致摘要不同，应登记新边界并重算，不可沿用旧面积。预留原分区存储及数 GB 内存，以下命令从仓库根目录执行。原始下载依赖上游可用性及授权。IO 利用公开 STAC 与短期签名，ESA 按年分别核对 4 幅源图。自建数据省略 --archived，需独立审核输入。

    python research/fetch.py
    python research/auxiliary.py
    python research/grid.py base 2017 2018 2019 2020 2021 2022 2023
    python research/worldcover.py . research/data research/original.sha256
    python manage.py load_chongqing --actor researcher --data research/data

原分区与交付成品摘要分开记录，GIS 库版本可影响边缘像元与文件压缩。ESA 在矩形网格重采样后统一由系统判断归属。IO 沿用已有研究区裁剪，云类改写为无数据，边缘缺测也会使严格入评样本减少。EPSG:6933，30 米，最近邻。三项正向指标为常住人口、二产、三产增加值各除当年建成类面积。按年度、产品各自极差归一，熵权 TOPSIS 与等权对照，另作 66 组权重扫描。地均分子均取全区县统计，金额为当年价。三产离散度较高，谨慎解释综合次序。

## 来源与限制
- IO 的年度分类来自 Esri、Impact Observatory、Microsoft。https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02 。STAC 来源 https://planetarycomputer.microsoft.com/api/stac/v1/collections/io-lulc-annual-v02 。实际只使用每年的48R、49R和49S。分类7代表建成，10为云，0无数据。1水、2树木、4淹水植被、5作物、8裸地、9雪冰、11草灌地。fetch.py 通过公开数据接口获取临时下载链接，不保留访问凭据。分区压缩影像后缀保存为 .img，实际内容是 GeoTIFF。
- ESA WorldCover 2020 v100、2021 v200 来自 https://esa-worldcover.org/en/data-access 。依据 CC BY 4.0 标注原作者，本文进行了裁剪和最近邻重采样。分块地址为 https://esa-worldcover.s3.eu-central-1.amazonaws.com/{v}/{year}/map/ESA_WorldCover_10m_{year}_{v}_{tile}_Map.tif 。tile 取 N27E105、N27E108、N30E105、N30E108，保存为年份加tile再加.tif。分类50代表建成。两版算法不同，各自只用于同年比较。
- 参考边界来自 https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json 。原始文件为 cq.json。近似坐标改正和几何修复见 grid.py。区号依 district.geojson 的区划码升序从1起编，0为区域外。边界非权威调查底图，不能作为法定测绘依据。
- DEM 原始下载 https://geodata.ucdavis.edu/geodata/elv/CHN_elv_msk.zip 。保留原始约30角秒分辨率，裁剪后区外值为−9999。图件高度夸张，仅用作地形背景。
- 重庆统计年鉴2021年版 https://tjj.cq.gov.cn/cslm/tjsjzl/202407/P020240729555433330909.pdf ，2022年版 https://tjj.cq.gov.cn/cslm/tjsjzl/202407/P020240729560210334832.pdf ，2023年版 https://tjj.cq.gov.cn/cslm/tjsjzl/202409/P020240913359957568424.pdf 。表20.1及20.2。yearbook.json依次存区划码、简称、年份、人口万人、GDP及三次产业万元。2021年人口取PDF第634页、产业取638页。原表缺项保留空，区县GDP未强制平差。

## 结果核验

- results/annual.csv 保存 38 × 7 行 IO 区县存量与相邻变化。首年无变化列，年标为区间终点。面积单位 km²。IO 2021—2022 的净增 3548.99 km²、次年净减 672.25 km² 是分类跳变信号，不能解读为真实新增供地和拆除量。
- results/evaluation.csv 有两个 ESA 全区县截面以及两个 IO 严格子样本。2020 年 IO 仅 7 个县、2022 年仅 14 个县达到完整覆盖。相邻变化与评价匹配后分别仅 3 和 5 个县，不向全市外推。基于 2020 年 ESA 的熵权排序与等权排序 Spearman 相关系数为 0.9534，最大位移 12 名。
- python research/check_results.py 独立核算 97 行指标的熵权、等权、两套名次与 228 行面积恒等式。另安装 geopandas 后可用 python research/moran.py inputs/sources/district.geojson local.csv 复算 results/moran2020.csv；该脚本是历史的质心 K 近邻独立敏感性复算，不是系统当前默认权重。系统新建关联分析使用 `matched-spatial-v2`：基于运行固定边界的 Queen 邻接行标准化权重，计算扩张强度与集约得分的 Global Moran's I、局部 LISA、999 次置换和 BH-FDR 校正，并将 Local Moran's I / q 值发布为可制图指标。
