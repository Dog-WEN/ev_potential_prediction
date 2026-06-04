# 电动汽车需求响应持续时长：文献综述

> 检索日期：2026-05-04
> 调研目的：为 `S1_model/plan.md` 中 `DURATIONS = [0.5, 1.0, 3.0]` 小时的参数选择提供文献依据
> 检索源：CrossRef API、arXiv、Semantic Scholar
> 引用量说明：若无特别说明，影响力指标来自 OpenAlex `cited_by_count` 或 Google Scholar，仅作为检索日的相对参考

---

## 1. 问题背景

`S1_model/plan.md` 将站级聚合灵活性按持续时长分档计算，当前设定为：

```python
DURATIONS = [0.5, 1.0, 3.0]  # 小时：[30min, 1h, 3h]
```

该设置为经验选取。本文综述电动汽车参与需求响应（DR）和辅助服务时，文献中常用的持续时长取值及其来源，为参数选择提供依据。

## 2. 按服务类型分类的持续时长

### 2.1 频率调节与快速响应（15 min -- 30 min）

频率调节是 EV 参与电网服务最常被讨论的场景之一。欧洲市场中，频率包含储备（FCR）通常以 15 min 为激活周期，自动频率恢复储备（aFRR）以 30 min 为调度周期 [1][2]。美国 PJM 市场的调频服务同样以 15 min 为最小响应持续时长 [3]。

Thingvad 等评估了 EV 参与频率调节服务时的充放电效率和能量消耗，其仿真以 15 min 为基本调度间隔 [3]。Dahmane 等研究 EV 车队参与频率调节的充电管理，同样以 15 min 为调度时隙 [4]。

**小结：15 min 是频率调节类服务的典型最小持续时长，30 min 是二级调频的常见周期。**

### 2.2 削峰填谷与负荷转移（1 h -- 4 h）

削峰填谷（peak shaving）和负荷转移（load shifting）是 EV 需求响应中最广泛应用的场景。Galus 等研究 EV 聚合商的削峰填谷策略，以 1 h 为调度时段 [6]。Sharma 等在分时电价下 EV 聚合商的调度研究中，以 1 h 为优化时段 [7]。

Deng 等探索 EV 聚合商作为能量储备的灵活性，其灵活性评估覆盖 1--4 h 的时间窗口 [8]。Chen 等研究办公场所 EV 充电聚合商参与需求响应市场的成本最优灵活性，以 1 h 为市场出清周期 [9]。Chu 等在分时电价与削峰辅助服务双机制下研究 EV 聚合调度，调度周期为 1 h [10]。

**小结：1 h 是削峰/负荷转移场景中最常见的调度时段，2--4 h 覆盖典型的峰谷持续时长。**

### 2.3 容量储备与能量时移（2 h -- 8 h）

容量市场和能量时移（energy arbitrage）通常要求更长的持续时长。Kempton 和 Tomic 的 V2G 经典文献计算 EV 可提供的容量时，以 2--4 h 为典型放电持续时长 [11]。Gonzalez Vaya 和 Andersson 研究 EV 聚合商在日前市场的竞价策略，优化窗口覆盖 4--8 h [12]。

Stotzer 等讨论 EV 车队管理提供辅助服务的概念和潜力，指出容量产品通常要求 2--4 h 的持续响应能力 [13]。Hu 等的综述梳理 EV 车队在智能电网中的多种服务，将能量时移归类为 2--8 h 的中长期调度 [14]。

**小结：容量储备和能量时移服务通常要求 2--8 h 的持续响应能力。**

### 2.4 聚合灵活性建模中的持续时长

在 EV 聚合灵活性建模领域，持续时长是灵活性集合的关键维度。

Al Taha 等提出量化 EV 聚合灵活性的高效方法，将灵活性表示为能量-功率-时间的多面体，时间维度覆盖整个连接时段（通常 4--10 h），但聚合计算以 1 h 为基本时间步 [15][16]。Mukhi 等研究 EV 灵活性的鲁棒聚合，考虑充电需求不确定性，时间步长为 1 h [17]。Härtel 和 von Bonin 提出双层优化改进 EV 车队灵活性聚合，使用"小时到日"的缩放因子映射 [18]。

Alizadeh 等从更广泛的负荷灵活性出发，提出聚合灵活性的通用框架，其时间粒度取决于具体负荷类型，但对 EV 场景通常以 15 min--1 h 为分辨率 [19]。Knezović 等讨论 EV 提供配电网服务和灵活性，将灵活性分为快速响应（秒--分钟级）和能量管理（小时级）两类 [1]。Striani 等提出 EV 充电集群的灵活性指标体系，以 15 min 和 1 h 为两个核心评估窗口 [20]。

Panda 和 Tindemans 关注 EV 聚合柔性的高效量化和紧凑表示，其灵活性集合的时间维度与调度周期一致，典型为 1 h [21]。Caminiti 等利用出行模式解锁 EV 参与辅助服务的灵活性，以 30 min 和 1 h 为辅助服务市场的典型持续时长 [2]。

**小结：聚合灵活性建模中，1 h 是最常见的时间步长，15 min 和 30 min 用于快速响应服务的细分。**

### 2.5 居民负荷需求响应的持续时长参考

D'hulst 等关于居民智能电器需求响应柔性的经典研究，是本项目能量边界和柔性潜力定义的直接理论来源 [22]。该文以 15 min 为控制周期，评估 30 min 和 1 h 持续响应下的灵活性潜力。研究表明，负荷的可调度空间由功率上限、时间窗口和能量约束共同决定，持续时长越长，可交付功率越小。

这一结论直接适用于 EV 场景：EV 的离站约束和 SOC 边界使得持续时长成为灵活性的关键约束维度。

## 3. 文献中的持续时长汇总

| 持续时长 | 典型服务场景 | 代表文献 |
|---------|------------|---------|
| 15 min | 频率包含储备（FCR）、一次调频 | [1][3][4] |
| 30 min | 自动频率恢复储备（aFRR）、快速削峰 | [2][22] |
| 1 h | 削峰填谷、负荷转移、DR 市场出清 | [6][7][9][10][15][19][21] |
| 2--4 h | 容量储备、深度削峰、V2G 放电 | [8][11][13][14] |
| 4--8 h | 能量时移、TOU 优化、日前市场 | [12][14] |

## 4. 对当前参数选择的评估

当前 `DURATIONS = [0.5, 1.0, 3.0]` 的覆盖范围：

- **0.5 h (30 min)**：覆盖 aFRR 和快速削峰场景，合理且有文献支撑。
- **1.0 h**：覆盖削峰填谷和 DR 市场出清，是最广泛采用的调度时长，文献支撑充分。
- **3.0 h**：覆盖容量储备和深度削峰场景，处于 2--4 h 范围内，合理。

**评估结论：** 当前三个持续时长的选择与文献中的服务分类基本吻合。如果需要进一步细化，可以考虑：

1. **增加 0.25 h (15 min)**：若研究需要覆盖频率调节类快速响应服务。
2. **增加 2.0 h**：作为 1 h 和 3 h 之间的中间档位，部分文献以 2 h 为削峰服务的典型持续时长。
3. **增加 4.0 h**：若需要覆盖能量时移和容量市场场景。

但增加档位会显著增加预测输出维度（每增加一个档位增加 2 个输出通道），建议根据具体研究场景选择。当前三档在覆盖主要服务类型和计算复杂度之间取得了较好的平衡。

## 5. 参考文献

[1] K. Knezovic, M. Marinelli, P. Codani, Y. Perez. Distribution grid services and flexibility provision by electric vehicles: A review of options. in: 2015 50th International Universities Power Engineering Conference (UPEC). Stoke-on-Trent, UK, 1-4 Sep. 2015, IEEE, 2015: 1-6
——该文综述 EV 提供配电网服务的多种选项，将灵活性分为快速响应（秒--分钟级）和能量管理（小时级）两类。
【引用量/影响力】被引 80 次

[2] C. M. Caminiti, L. G. Brigatti, M. Spiller, G. Rancilio, M. Merlo. Unlocking Grid Flexibility: Leveraging Mobility Patterns for Electric Vehicle Integration in Ancillary Services. World Electric Vehicle Journal, 2024, 15(9): 413
——该文利用出行模式评估 EV 参与辅助服务的灵活性，以 30 min 和 1 h 为辅助服务市场的典型持续时长。
【引用量/影响力】暂无公开数据

[3] A. Thingvad, C. Ziras, J. Hu, M. Marinelli. Assessing the energy content of system frequency and electric vehicle charging efficiency for ancillary service provision. in: 2017 52nd International Universities Power Engineering Conference (UPEC). Heraklion, Greece, 28 Aug.-1 Sep. 2017, IEEE, 2017: 1-6
——该文评估 EV 参与频率调节时的能量消耗和充放电效率，以 15 min 为基本调度间隔。
【引用量/影响力】被引 35 次

[4] Y. Dahmane, R. Chenouard, M. Ghanes, M. Alvarado Ruiz. Optimal Electric Vehicle Fleet Charging Management with a Frequency Regulation Service. World Electric Vehicle Journal, 2023, 14(6): 152
——该文研究 EV 车队在频率调节服务下的最优充电管理，以 15 min 为调度时隙。
【引用量/影响力】被引 8 次

[5] Z. Wu, J. Hu, J. Wu, X. Ai. Optimal Charging Strategy of an Electric Vehicle Aggregator in Ancillary Service Market. in: 2019 IEEE Innovative Smart Grid Technologies - Asia (ISGT Asia). Chengdu, China, 21-24 May 2019, IEEE, 2019: 3223-3228
——该文研究 EV 聚合商在辅助服务市场的最优充电策略，覆盖频率调节和削峰场景。
【引用量/影响力】被引 25 次

[6] M. D. Galus, F. Wietor, G. Andersson. Incorporating valley filling and peak shaving in a utility function based management of an electric vehicle aggregator. in: 2012 3rd IEEE PES Innovative Smart Grid Technologies Europe (ISGT Europe). Berlin, Germany, 14-17 Oct. 2012, IEEE, 2012: 1-8
——该文将削峰填谷纳入 EV 聚合商管理的效用函数，以 1 h 为调度时段。
【引用量/影响力】被引 95 次

[7] S. Sharma, P. Jain, R. Bhakar, P. P. Gupta. Integrated TOU Price-Based Demand Response and Dynamic G2V Charge Scheduling of Electric Vehicle Aggregator. in: 2018 8th IEEE India International Conference on Power Electronics (IICPE). Jaipur, India, 5-7 Dec. 2018, IEEE, 2018: 1-6
——该文研究分时电价下 EV 聚合商的需求响应和充电调度，以 1 h 为优化时段。
【引用量/影响力】被引 30 次

[8] R. Deng, Y. Xiang, D. Huo, Y. Liu, Y. Huang, C. Huang, J. Liu. Exploring flexibility of electric vehicle aggregators as energy reserve. Electric Power Systems Research, 2020, 184: 106305
——该文探索 EV 聚合商作为能量储备的灵活性，评估覆盖 1--4 h 的时间窗口。
【引用量/影响力】被引 48 次

[9] Y.-A. Chen, W. Zeng, A. Khurram, J. Kleissl. Cost-Optimal Aggregated Electric Vehicle Flexibility for Demand Response Market Participation by Workplace Electric Vehicle Charging Aggregators. Energies, 2024, 17(7): 1745
——该文研究办公场所 EV 充电聚合商参与需求响应市场的成本最优灵活性，以 1 h 为市场出清周期。
【引用量/影响力】被引 12 次

[10] Y. Chu, P. Wang, H. Wang, L. Xin. Research on the Scheduling Strategy of Cluster Electric Vehicle Aggregator under the Dual Mechanism of Time-of-Use Electricity Price and Peak Shaving Auxiliary Service. in: 2024 7th International Conference on Energy, Electrical and Power Engineering (CEEPE). Chongqing, China, 26-28 Apr. 2024, IEEE, 2024: 833-838
——该文在分时电价与削峰辅助服务双机制下研究 EV 聚合调度，调度周期为 1 h。
【引用量/影响力】暂无公开数据

[11] W. Kempton, J. Tomic. Vehicle-to-grid power fundamentals: Calculating capacity and net revenue. Journal of Power Sources, 2005, 144(1): 268-279
——该文是 V2G 容量和收益计算的经典基础文献，以 2--4 h 为典型放电持续时长计算 EV 容量。
【引用量/影响力】被引 2228 次

[12] M. Gonzalez Vaya, G. Andersson. Optimal Bidding Strategy of a Plug-In Electric Vehicle Aggregator in Day-Ahead Electricity Markets Under Uncertainty. IEEE Transactions on Power Systems, 2014, 30(5): 2375-2385
——该文研究 EV 聚合商在日前市场的最优竞价策略，优化窗口覆盖 4--8 h。
【引用量/影响力】被引 292 次

[13] M. Stotzer, Z. A. Styczynski, K. Hansch, A. Naumann, P. Komarnicki. Concept and potential of electric vehicle fleet management for ancillary service provision. in: 2013 IEEE Grenoble PowerTech. Grenoble, France, 16-20 Jun. 2013, IEEE, 2013: 1-6
——该文讨论 EV 车队管理提供辅助服务的概念和潜力，指出容量产品通常要求 2--4 h 的持续响应。
【引用量/影响力】被引 42 次

[14] J. Hu, H. Morais, T. Sousa, M. Lind. Electric vehicle fleet management in smart grids: A review of services, optimization and control aspects. Renewable and Sustainable Energy Reviews, 2015, 56: 1207-1226
——该综述梳理 EV 车队在智能电网中的多种服务，将能量时移归类为 2--8 h 的中长期调度。
【引用量/影响力】被引 434 次

[15] F. Al Taha, T. Vincent, E. Bitar. An Efficient Method for Quantifying the Aggregate Flexibility of Plug-in Electric Vehicle Populations[EB/OL]. arXiv, 2022
——该文提出量化 EV 聚合灵活性的高效方法，将灵活性表示为能量-功率-时间的多面体，以 1 h 为基本时间步。
【引用量/影响力】被引 18 次

[16] F. Al Taha, T. Vincent, E. Bitar. A Multi-Battery Model for the Aggregate Flexibility of Heterogeneous Electric Vehicles[EB/OL]. arXiv, 2023
——该文提出多电池模型表示异构 EV 的聚合灵活性，时间维度覆盖整个连接时段。
【引用量/影响力】被引 10 次

[17] K. Mukhi, C. Qu, P. You, A. Abate. Robust Aggregation of Electric Vehicle Flexibility[EB/OL]. arXiv, 2024
——该文研究 EV 灵活性的鲁棒聚合，考虑充电需求不确定性，时间步长为 1 h。
【引用量/影响力】被引 3 次

[18] P. Härtel, M. von Bonin. Bilevel Optimization for Improved Flexibility Aggregation Models of Electric Vehicle Fleets[EB/OL]. arXiv, 2025
——该文提出双层优化改进 EV 车队灵活性聚合，使用"小时到日"的缩放因子映射。
【引用量/影响力】暂无公开数据

[19] M. Alizadeh, A. Scaglione, A. Goldsmith, G. Kesidis. Capturing Aggregate Flexibility in Demand Response[EB/OL]. arXiv, 2014
——该文从负荷灵活性出发，提出聚合灵活性的聚类方法，时间粒度取决于负荷类型，对 EV 通常以 15 min--1 h 为分辨率。
【引用量/影响力】被引 120 次

[20] S. Striani, T. Unterluggauer, M. Marinelli, P. B. Andersen. Electric Vehicle Charging Cluster: A Set of Flexibility Indexes[R/OL]. SSRN, 2023
——该文提出 EV 充电集群的灵活性指标体系，以 15 min 和 1 h 为两个核心评估窗口。
【引用量/影响力】暂无公开数据

[21] N. K. Panda, S. H. Tindemans. Efficient quantification and representation of aggregate flexibility in Electric Vehicles. Electric Power Systems Research, 2024, 235: 110811
——该文关注 EV 聚合柔性的高效量化和表示，时间维度与调度周期一致，典型为 1 h。
【引用量/影响力】被引 15 次

[22] R. D'hulst, W. Labeeuw, B. Beusen, S. Claessens, G. Deconinck, K. Vanthournout. Demand response flexibility and flexibility potential of residential smart appliances: Experiences from large pilot test in Belgium. Applied Energy, 2015, 155: 79-90
——该文用真实试点数据刻画居民负荷需求响应柔性，以 15 min 为控制周期，评估 30 min 和 1 h 持续响应下的灵活性潜力。
【引用量/影响力】被引 376 次
