找了一轮，除了 ACN-Data，下面这些开源 EV 充电数据集比较值得看。优先级上，若要做“到达-离站-能量-持续时长潜力”建模，我会先看 Norway、Korea Figshare、Palo Alto、Boulder、Cary、Barcelona/Turku。

| 数据集 | 简单描述 | 下载/访问链接 |
|---|---|---|
| Korea EV Charging Transactions | 韩国商业运营充电数据，约 72,856 个充电会话、2,337/2,238 个用户、2,119 个充电桩，含用户/充电桩 ID、地点类别、开始/结束时间、时长、需求电量等；适合用户行为和站级聚合分析 | [Figshare 数据页](https://figshare.com/articles/dataset/A_dataset_for_multi-faceted_analysis_of_electric_vehicle_charging_transactions/22495141)，论文说明见 [Scientific Data](https://www.nature.com/articles/s41597-024-02942-9) |
| UrbanEV Shenzhen | 深圳城市级公共充电需求预测数据，半年、小时粒度，覆盖大量充电站/充电桩，含占用、时长、充电量、价格、天气、空间邻接等；适合时空预测，不是单车会话级 | [Zenodo](https://zenodo.org/records/15027030)，[GitHub](https://github.com/IntelligentSystemsLab/UrbanEV) |
| Norway Residential EV Charging | 挪威 12 个住宅地点、约 35,000 个会话、267 个用户，含 plug-in/plug-out、充电能量，并补充估计电池容量、充电功率、插入 SOC、小时数据；非常适合柔性/潜力量化 | [Zenodo](https://zenodo.org/records/13896176) |
| Palo Alto EV Charging Station Usage | 美国 Palo Alto 的 ChargePoint 充电站会话数据，时间范围 July 2011-Dec 2020，CSV/API；字段适合做站点负荷和会话级预测 | [Palo Alto Open Data](https://data.paloalto.gov/dataviews/257812/electric-vehicle-charging-station-usage-july-2011-dec-2020/) |
| Boulder EV Charging Station Data | 美国 Boulder 公共充电站会话/能耗数据，常用于 EV 充电需求预测论文；含站点、开始/结束时间、总时长、充电时长、kWh 等 | [Boulder Open Data](https://open-data.bouldercolorado.gov/datasets/95992b3938be4622b07f0b05eba95d4c_0/explore) |
| Cary, NC EV Charging Stations | 美国 Cary 市镇自有公共充电站会话数据，Data.gov 标注为月度更新、CC0，提供 CSV/JSON 直接导出 | [Data.gov 说明页](https://catalog.data.gov/dataset/electric-vehicle-charging-stations)，[CSV 直接下载](https://data.townofcary.org/api/v2/catalog/datasets/electric-vehicle-charging-stations/exports/csv) |
| Perth and Kinross EV Charging Data | 苏格兰 Perth and Kinross 公共充电站匿名会话数据，常见字段包括站点、开始/结束时间、充电量等 | [Perth and Kinross Open Data](https://data.pkc.gov.uk/dataset/ev-charging-data) |
| Dundee EV Charging Sessions | 苏格兰 Dundee 公共充电会话数据，文献中说明包含充电器 ID、开始/结束时间、充电量、充电器功率和地理位置；适合站点占用/负荷预测 | [OpenDataScot 数据入口](https://opendata.scot/datasets/dundee+city+council-electric+vehicle+charging+sessions+dundee/) |
| UK Domestic Chargepoint Analysis 2017 | 英国 OLEV 资助的家庭充电桩使用统计，含充电事件和供电量；更偏家庭私桩行为，不是公共站 | [data.gov.uk](https://www.data.gov.uk/dataset/5438d88d-695b-4381-a5f2-6ea03bf3dcf0/electric-chargepoint-analysis-2017-domestics) |
| Barcelona/Turku Charging Data | Zenodo 上的 Barcelona AMB 与 Turku 2019 公共充电事件数据，含开始/停止时间、时长、能量、充电点静态信息、部分车型/电池容量信息 | [Zenodo](https://zenodo.org/records/5721233) |
| Bidirectional and Unidirectional Charging Profiles | TU Dortmund 等发布的高时间分辨率单向/双向/动态充电测试数据，含 V1G/V2G、充电器侧、电网侧、EV 侧测量；适合校准效率、V2G 功率曲线，不适合用户行为预测 | [Zenodo DOI](https://doi.org/10.5281/zenodo.14065331) |
| KIT Open-source EV Charging Behavior Dataset | 2026 年 Zenodo 数据，16 辆 EV、12 个厂商、18 组高/低频测量，数据量很大；适合车辆充电特性、功率曲线和温度影响分析 | [Zenodo](https://zenodo.org/records/17866847) |
| DOE EV Data Collection - Charging Data | ORNL/OpenEnergyDataPortal 上的 DOE 充电数据集合，来源包括 EVSE、车载系统和分表；适合补充多来源充电记录 | [OpenEnergyDataPortal](https://ornl.opendatasoft.com/explore/dataset/doe-ev-data-collection-charging-data/) |
| NREL DCFC Load Profiles | NREL/NLR 数据集中包含 4 个全年 15 分钟分辨率 DCFC 站点负荷曲线；不是会话级，但可用于快充站负荷预测基线 | [NREL/NLR Data Catalog](https://data.nrel.gov/submissions/150) |

小结：如果后续要替代或补充 ACN-Data，最贴近你当前“持续时长调度潜力”任务的是 **Norway residential dataset**、**Korea transaction dataset**、**Palo Alto/Boulder/Cary 会话数据**；若要支撑 Type II/V2G 参数，优先看 **Bidirectional and Unidirectional Charging Profiles**。