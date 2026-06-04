# S1_model 输入数据集规范

> 版本：v1.2 | 日期：2026-05-06

本文档定义了 S1_model 所需的清洗后数据集（`cleaned_data.csv`）的标准格式。任何数据源（ACN-Data、Korea-EV、Norway-Data 等）都必须转换为本规范格式后才能被 S1 代码处理。

---

## 1. 列定义

### 1.1 必需列（S1 代码直接使用）

| 列名 | 类型 | 单位 | 说明 |
|------|------|------|------|
| `connectionTime` | datetime | - | 车辆接入充电设施的**本地时间**（非 UTC） |
| `disconnectTime` | datetime | - | 车辆离开充电设施的**本地时间** |
| `doneChargingTime` | datetime | - | 车辆完成充电的**本地时间**（早于或等于 disconnectTime） |
| `kWhDelivered` | float | kWh | 实际充电量 (kWh) |
| `E_cap` | float | kWh | 电池额定容量 |
| `SoC_init` | float | - | 到站时的 SOC 比例（0~1） |
| `SoC_targ` | float | - | 离站时的目标 SOC 比例（0~1，须 ≤ SoC_max） |
| `SoC_min` | float | - | SOC 下限比例（0~1，默认 0.15） |
| `SoC_max` | float | - | SOC 上限比例（0~1，默认 0.90） |
| `P_ch_max` | float | kW | 最大充电功率|
| `P_dis_max` | float | kW | 最大放电功率 |
| `ev_type` | int | - | 用户类型：1=Type I（不参与 V2G），2=Type II（参与 V2G） |
| `day_type` | int | - | 天类型：0=周日, 1=周一, ..., 6=周六, 7=节假日 |

### 1.2 可选列（S1 代码不直接使用，但保留用于分析）

| 列名 | 类型 | 说明 |
|------|------|------|
| `sessionID` | str | 会话唯一标识（可用于调试和溯源） |
| `user_id` | str | 用户标识（-1 表示未知） |
| `spaceID` | str | 充电桩编号 |
| `stationID` | str | 充电站编号 |

### 1.3 可扩展列

可自行添加额外列（如 `battery_type`、`charger_type`），S1 代码会忽略未识别的列。

---

## 2. 关键列的计算规则

### 2.1 ev_type 列

```
ev_type = 1  →  Type I 用户（不参与 V2G，有效放电功率 = 0）
ev_type = 2  →  Type II 用户（参与 V2G，有效放电功率 = P_dis_max）
```

- 数据清洗时按目标比例随机分配（默认 50%）
- 运行时可通过配置文件中的 `type_ii_ratio` 重新分配

### 2.2 day_type 列

```
0 = 周日 (Sunday)
1 = 周一 (Monday)
2 = 周二 (Tuesday)
3 = 周三 (Wednesday)
4 = 周四 (Thursday)
5 = 周五 (Friday)
6 = 周六 (Saturday)
7 = 节假日 (Holiday)
```

- 基于 `connectionTime` 的日期判断

---

## 3. 数据质量要求

### 3.1 过滤条件

以下 session 应在预处理阶段剔除：

| 条件 | 原因 |
|------|------|
| 停留时间 < 30 分钟 | 连接过短，无调度意义 |
| 充电量 < 1 kWh | 可能是误插或未实际充电 |
| 特殊时期数据（如疫情封锁） | 非正常运行模式，会干扰模型 |

### 3.2 时间连续性

- 时间范围内不应有大的数据缺失（如连续数月无数据）
- 如果有缺失日期，S1 聚合会正常处理（缺失日期无 session）

---

## 4. 验证清单

转换新数据源后，用以下脚本验证格式：

```python
import pandas as pd

df = pd.read_csv('cleaned_data.csv')

# 必需列检查
required = ['connectionTime', 'disconnectTime', 'doneChargingTime',
            'E_cap', 'SoC_init', 'SoC_targ', 'SoC_min', 'SoC_max',
            'P_ch_max', 'P_dis_max', 'ev_type', 'day_type']
missing = [c for c in required if c not in df.columns]
assert not missing, f"缺少必需列: {missing}"

# 类型检查
assert pd.to_datetime(df['connectionTime']).notna().all(), "connectionTime 有无效值"
assert pd.to_datetime(df['disconnectTime']).notna().all(), "disconnectTime 有无效值"
assert (df['ev_type'].isin([1, 2])).all(), "ev_type 必须为 1 或 2"
assert (df['day_type'].isin(range(8))).all(), "day_type 必须为 0-7"

# 范围检查
assert (df['SoC_init'] >= 0).all() and (df['SoC_init'] <= 1).all(), "SoC_init 超出 [0,1]"
assert (df['SoC_targ'] >= 0).all() and (df['SoC_targ'] <= 1).all(), "SoC_targ 超出 [0,1]"
assert (df['P_ch_max'] > 0).all(), "P_ch_max 必须 > 0"
assert (df['P_dis_max'] >= 0).all(), "P_dis_max 必须 >= 0"

print(f"验证通过: {len(df)} 条记录, {len(required)} 个必需列")
```

---

*规范版本：v1.2*
*最后更新：2026-05-06*
