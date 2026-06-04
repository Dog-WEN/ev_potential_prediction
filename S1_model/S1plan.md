# S1_model 详细实施方案

> 第二节：电动汽车个体—充电站两层调度潜力建模
> 版本：v1.2 | 日期：2026-05-05

## 1. 目标与范围

### 1.1 核心目标
构建从个体EV到站级的两层调度潜力建模框架，实现：
1. 个体EV考虑用户类型的灵活性建模
2. 站级带持续时长约束的聚合计算
3. 历史调度潜力时间序列生成

### 1.2 明确排除（后续阶段处理）
- 不确定性量化（概率包络）
- 日前预测模型（第三节内容）
- 电网侧约束（变压器容量等）
- 电池老化模型

---

## 2. 待实现功能清单

### 2.1 核心功能（已完成）

| 编号 | 功能 | 说明 | 影响文件 |
|-----|------|------|---------|
| F1 | 单变量功率建模 | 采用 $P(t) \in [-P_{dis}^{max}, P_{ch}^{max}]$ 统一描述充放电 | src/evmodel.py |
| F2 | 离散时间能量边界 | 使用离散求和实现能量曲线计算 | src/evmodel.py |
| F3 | 能量可行性检查 | 验证给定参数物理可实现性 | src/evmodel.py |
| F4 | 站级聚合计算 | 实现多持续时长场景的聚合灵活性计算 | src/aggregator.py |
| F5 | 用户类型与物理能力分离 | `ev_type` 控制用户类型，`P_dis_max` 表示车辆物理能力 | src/evmodel.py, data-acn/preprocess_data.py |

### 2.2 配置参数（待文献支撑）

| 编号 | 参数 | 当前默认值 | 状态 |
|-----|------|-----------|------|
| P1 | SOC边界比例 | $E_{min}=15\%, E_{max}=90\%$ | TODO: 查找具体电池类型推荐值 |
| P2 | 离散功率等级 | 连续功率 | TODO: 后续支持离散档位 |

### 2.3 文档完善

| 编号 | 文档 | 说明 |
|-----|------|------|
| D1 | ASSUMPTIONS.md | 模型假设声明（已完成） |
| D2 | 能量可行性说明 | 补充现实中存在的例外情况说明 |
| D3 | D'hulst理论补充 | 补充OE概念说明（可选） |

---

## 3. 数学模型设计

### 3.1 个体EV模型

#### 3.1.1 参数定义

```python
@dataclass
class EVSpec:
    # 时间参数
    t_arr: float          # 到站时刻 (小时)
    t_dep: float          # 离站时刻 (小时)

    # 能量参数 (kWh)
    E_init: float         # 初始能量
    E_req: float          # 需求电量（离站时）
    E_cap: float          # 电池容量

    # 功率参数 (kW)
    P_ch_max: float       # 最大充电功率
    P_dis_max: float      # 最大放电功率（车辆物理能力，所有车辆统一）

    # 用户类型
    ev_type: int = 1      # 1=Type I（不参与V2G），2=Type II（参与V2G）

    # 效率参数
    eta_ch: float = 0.95  # 充电效率
    eta_dis: float = 0.95 # 放电效率

    # SOC边界参数
    E_min_ratio: float = 0.15  # SOC下限比例
    E_max_ratio: float = 0.90  # SOC上限比例
```

**关键设计**：
- `P_dis_max` 表示车辆的物理放电能力（所有车辆统一 3.5kW），与用户类型无关
- `ev_type` 表示用户类型：Type I 不参与 V2G，Type II 参与 V2G
- 有效放电功率：`P_dis_effective = P_dis_max if ev_type == 2 else 0.0`
- 运行时可通过 `type_ii_ratio` 参数调整 Type II 用户占比，只改 `ev_type` 不动 `P_dis_max`

#### 3.1.2 决策变量：单变量建模方案

采用单变量统一描述充放电功率：

$$
P_i(t) \in [-P_{dis,i}^{eff}, P_{ch,i}^{max}]
$$

其中 $P_{dis,i}^{eff} = P_{dis,i}^{max}$（Type II）或 $0$（Type I）。

- $P_i(t) > 0$：充电
- $P_i(t) < 0$：放电
- $P_i(t) = 0$：待机

#### 3.1.3 核心约束

**1) 功率限值约束**

$$
-P_{dis,i}^{eff} \le P_i(t) \le P_{ch,i}^{\max}
$$

**2) 能量状态连续性约束**

采用离散时间形式（时间步长 $\Delta t$，默认15分钟=0.25小时）：

$$
E_i(t+\Delta t) = E_i(t) + \Delta E_i(t) \cdot \Delta t
$$

其中能量变化率：

$$
\Delta E_i(t) = \begin{cases}
P_i(t) \cdot \eta_{ch} & \text{if } P_i(t) \ge 0 \text{ (充电)} \\
P_i(t) / \eta_{dis} & \text{if } P_i(t) < 0 \text{ (放电)}
\end{cases}
$$

**3) SOC边界约束**

$$
E_i^{\min} \le E_i(t) \le E_i^{\max}
$$

其中 $E_i^{\min} = E_{cap,i} \times E_{min\_ratio}$，$E_i^{\max} = E_{cap,i} \times E_{max\_ratio}$

**4) 离站需求约束**

$$
E_i(t_{dep,i}) \ge E_{req,i}
$$

**5) 能量可行性约束**

确保给定的EV参数在物理上是可行的：

$$
E_{l,i}(t_{arr,i}) \le E_{init,i} \le E_{e,i}(t_{arr,i})
$$

#### 3.1.4 能量边界计算（离散化实现）

**最早能量曲线**（立即最大功率充电）

$$
E_{e,i}(t_k) = \min\left( E_{init,i} + \sum_{\tau=0}^{k} P_{ch,i}^{\max} \cdot \eta_{ch} \cdot \Delta t, \; E_i^{\max} \right)
$$

**最晚能量曲线**（最迟充电达标）

$$
E_{l,i}(t_k) = \max\left( E_{req,i} - \sum_{\tau=k}^{N} P_{ch,i}^{\max} \cdot \eta_{ch} \cdot \Delta t, \; E_{init,i} \right)
$$

其中 $N$ 是离站时刻对应的离散索引。

#### 3.1.5 实时可调功率计算

**实时下调潜力**（增加负荷/多充电）

$$
P_{down,i}^{inst}(t) = \min\left( P_{ch,i}^{\max} - P_i^{base}(t), \; \frac{E_{e,i}(t) - E_i(t)}{\Delta t \cdot \eta_{ch}} \right)
$$

**实时上调潜力**（减少负荷/放电）

$$
P_{up,i}^{inst}(t) = \min\left( P_i^{base}(t) + P_{dis,i}^{eff}, \; \frac{(E_i(t) - E_{l,i}(t)) \cdot \eta_{dis}}{\Delta t} \right)
$$

**能量边界解释**：
- $E_{e,i}(t) - E_i(t)$：距离SOC上限的可用充电空间（电池侧能量）
- $E_i(t) - E_{l,i}(t)$：距离SOC下限的可用放电空间（电池侧能量）
- 转换为电网侧功率：充电时除以 $\eta_{ch}$（补偿充电损耗），放电时乘以 $\eta_{dis}$（扣除放电损耗）

### 3.2 站级聚合模型

#### 3.2.1 持续时长集合

```python
DURATIONS = [0.5, 1.0, 3.0]  # 小时：[30min, 1h, 3h]
```

#### 3.2.2 上调潜力

$$
P_{up,agg}(t,d) = \sum_{i \in \Omega_t} \min\left[ P_{up,i}^{inst}(t), \; \frac{(E_i(t) - E_{l,i}(t+d)) \cdot \eta_{dis}}{d} \right]
$$

#### 3.2.3 下调潜力

$$
P_{down,agg}(t,d) = \sum_{i \in \Omega_t} \min\left[ P_{down,i}^{inst}(t), \; \frac{E_{e,i}(t+d) - E_i(t)}{d \cdot \eta_{ch}} \right]
$$

#### 3.2.4 时间对齐处理

只考虑在 $[t, t+d]$ 期间全程在站的EV，调度期间离站的EV不参与该时段的聚合。

#### 3.2.5 Type I/II 比例控制

配置参数 `type_ii_ratio` 控制站级聚合中 Type II 用户的占比：

- 运行时按目标比例随机分配 `ev_type`（1 或 2），不修改 `P_dis_max`
- 保留全部 session，只改变用户类型构成，站级总规模不变
- 默认值 0.5（50% V2G 渗透率）

---

## 4. 代码结构

### 4.1 实际目录结构

```
S1_model/
├── S1plan.md               # 本文档
├── ASSUMPTIONS.md           # 模型假设声明
├── uncertainty_research.md  # 不确定性调研
├── config/
│   ├── default.yaml         # ACN 默认配置（含 type_ii_ratio）
│   └── default-norway.yaml  # Norway 默认配置
├── data-acn/
│   ├── cleaned_data.csv # 清洗后的数据（含 ev_type 列）
│   └── preprocess_data.py   # 数据清洗脚本
├── data-norway/
│   ├── cleaned_data.csv # 清洗后的数据（含 ev_type 列）
│   └── preprocess_data.py   # 数据清洗脚本
├── src/
│   ├── __init__.py          # 包入口
│   ├── evmodel.py           # EV 类 + EVSpec
│   ├── data.py              # 数据加载 & EV 实例创建
│   ├── aggregator.py        # 站级聚合
│   ├── visualization.py     # 全部绘图函数
│   └── run.py               # 主入口（python -m S1_model.src.run）
└── results/
    └── {config_name}/       # 按配置名分目录存放输出
```

### 4.2 运行方式

```bash
python -m S1_model.src.run                                      # 使用默认配置
python -m S1_model.src.run --config S1_model/config/my.yaml     # 使用自定义配置
python -m S1_model.src.run --no-plot                            # 只计算不绘图
```

### 4.3 依赖关系

```
evmodel.py  ←  aggregator.py  ←  run.py
    ↑                                ↑
    └── data.py ─────────────────────┘
                     ↑
              visualization.py ← run.py
```

### 4.4 配置参数（S1_model/config/default.yaml）

```yaml
data:
  path: S1_model/data-acn/cleaned_data.csv

model:
  dt: 0.25
  eta_ch: 0.95
  eta_dis: 0.95
  E_min_ratio: 0.15
  E_max_ratio: 0.90
  type_ii_ratio: 0.5  # Type II (V2G) 用户占比，0~1

aggregation:
  durations: [0.5, 1.0, 3.0]
  target_day: random  # 'random' 随机连续两天，或 'YYYY-MM-DD' 指定起始日期

visualization:
  plot_dt: 0.05
  dpi: 150
  individual_ev:
    enabled: true
    n_type_i: 1
    n_type_ii: 1
    min_duration_hours: 6.0
    seed: 42
  station:
    enabled: true

output:
  dir: S1_model/results
```

---

## 5. 实验设计

### 5.1 实验1：个体EV灵活性验证

**场景设计**：

| 场景 | 类型 | E_init | E_req | t_arr | t_dep | 预期结果 |
|-----|------|--------|-------|-------|-------|---------|
| S1.1 | I型 | 20 | 40 | 8:00 | 18:00 | 仅下调，无上调 |
| S1.2 | II型 | 40 | 20 | 8:00 | 18:00 | 上下调均有 |
| S1.3 | 边界 | 45 | 45 | 8:00 | 9:00 | 灵活性接近0 |
| S1.4 | 不可行 | 20 | 80 | 8:00 | 9:00 | 能量可行性检查应失败 |

### 5.2 实验2：站级聚合验证

**场景设计**：
- 固定10辆EV，变化 `type_ii_ratio`
- 时间范围：24小时

**验证指标**：
- 持续时长增加时灵活性是否单调递减
- `type_ii_ratio` 增加时上调潜力是否增加

### 5.3 实验3：敏感性分析

**参数扫描**：
```python
params = {
    'E_init': [0.2, 0.4, 0.6, 0.8],  # SOC比例
    't_dep - t_arr': [2, 4, 8, 12],   # 停留时长
    'eta_ch': [0.85, 0.90, 0.95],     # 效率
    'type_ii_ratio': [0.0, 0.3, 0.5, 0.7, 1.0],  # V2G渗透率
    'E_min_ratio': [0.1, 0.15, 0.2],  # SOC下限
}
```

---

## 6. 数据筛选说明

原始 ACN-Data（JPL 站点，2018-10 ~ 2020-04）共 25,030 条充电会话，经过两层筛选后剩余 17,620 条用于建模。

### 6.1 第一层：预处理筛选（25,030 → 23,996，筛掉 1,034 条，4.1%）

| 筛选条件 | 阈值 | 原因 |
|---------|------|------|
| 停留时间 < 30min | `MIN_DURATION_HOURS = 0.5` | 连接时间过短，无实际调度意义 |
| 充电量 < 1kWh | `MIN_KWH_DELIVERED = 1.0` | 可能是误插或未实际充电的记录 |

### 6.2 第二层：能量可行性筛选（23,996 → 17,620，筛掉 6,376 条，26.6%）

在模型参数下（P_ch_max = 3.5kW, η_ch = 0.95, E_req = 48kWh 即 80% SOC），部分 session 的停留时间不足以从初始电量充到目标电量。

**判定条件**：
$$
E_{req} \le \min(E_{max}, E_{init} + P_{ch}^{max} \cdot \eta_{ch} \cdot (t_{dep} - t_{arr}))
$$

**示例**：2 小时停留的 session，最大可充 3.5 × 0.95 × 2 = 6.65 kWh。若 E_init < 41.35 kWh（SOC < 69%），则无法在离站前充到 48 kWh。

**本质**：ACN-Data 中包含大量"短停快充"session（通勤途中短暂充电），模型假设"充到 80% SOC"对他们不适用。被筛掉的 session 平均停留时间约 2.1 小时，远低于保留 session 的 6.8 小时。

---

## 7. 与主文档的同步策略

| 主文档章节 | 更新内容 |
|-----------|---------|
| 2.1.2 | 添加SOC边界默认值说明 |
| 2.1.3 | 采用单变量功率建模，明确离散化方法 |
| 2.1.4 | 补充能量可行性检查概念 |
| 2.2.1 | 站级聚合公式 |

保持不变：2.1.1 用户类型划分、2.3 历史潜力时间序列构建、第三节以后。

---

*计划制定日期：2026-04-20*
*最后更新：2026-05-05*
*计划版本：v1.2*
