# EV灵活性量化中的不确定性：调研总结

> 本文档总结EV灵活性建模中不确定性的研究现状，为后续可能的不确定性建模工作提供参考。

## 1. 不确定性的来源分类

### 1.1 行为不确定性（Behavioral Uncertainty）

| 不确定性来源 | 描述 | 典型变异范围 |
|------------|------|-------------|
| **到站时间** | 实际到站时间与计划偏差 | ±15-30分钟 |
| **离站时间** | 用户提前或延后离开 | ±10-20分钟 |
| **需求电量** | 实际充电需求与声明差异 | ±10-20% |
| **参与意愿** | 用户临时退出调度 | 5-15% |

**关键发现**：
- 小车队（<1000辆）不确定性是"重大问题"[^1]
- 声明的离站时间存在行为变异，导致调度计划不可行[^2]
- 简化驾驶模式（非基于真实数据）导致模型精度差

### 1.2 技术不确定性（Technical Uncertainty）

| 不确定性来源 | 描述 | 影响 |
|------------|------|------|
| **充电效率** | 温度、电池老化影响 | 效率波动±5% |
| **可用功率** | 电网电压波动 | 实际功率偏离额定值 |
| **SOC估计误差** | BMS估算误差 | ±3-5% |
| **电池容量衰减** | 长期使用后容量下降 | 年衰减2-3% |

### 1.3 外部不确定性（External Uncertainty）

- **电价波动**：实时电价与预测偏差
- **电网约束**：变压器容量实时变化
- **可再生能源出力**：风光波动性影响充电策略

## 2. 不确定性量化方法

### 2.1 概率包络（Probabilistic Envelopes）

将确定性能量边界扩展为概率形式：

```
P(E_min(t) ≤ E(t) ≤ E_max(t)) ≥ 1 - α
```

**特点**：
- 给定置信水平下的灵活性边界
- 需要历史数据统计分布
- 计算复杂度较高

### 2.2 分布鲁棒优化（DRO）

不假设具体分布，只利用矩信息（均值、方差）：

```
min max_{P∈D} E_P[f(x,ξ)]
```

其中 D 是模糊集（ambiguity set）

**特点**：
- 对分布假设不敏感
- 计算量较大
- 提供鲁棒性保证

### 2.3 场景生成方法

| 方法 | 描述 | 适用场景 |
|------|------|---------|
| **蒙特卡洛** | 随机抽样生成场景 | 有大量历史数据 |
| **拉丁超立方** | 分层抽样，覆盖更均匀 | 计算资源有限 |
| **情景树** | 多阶段场景结构 | 多阶段决策问题 |

### 2.4 不确定性集合（Uncertainty Sets）

**盒式不确定性集**：
```
U = {ξ : ξ_min ≤ ξ ≤ ξ_max}
```

**椭球不确定性集**：
```
U = {ξ : (ξ-μ)^T Σ^{-1} (ξ-μ) ≤ γ}
```

**关键问题**：现有方法"由于期望和方差的严格约束，不确定性集不够紧致"[^3]

## 3. 不确定性对聚合的影响

### 3.1 聚合偏差问题

**Muessel et al. (2022) 的核心发现**[^4]：
- 天真聚合（直接求和）高估车队灵活性约 **90%**
- 实际灵活性仅为天真估计的 **~10%**

**原因**：
- 个体EV的约束在聚合后产生复杂的耦合
- 不确定性在聚合过程中累积

### 3.2 可扩展聚合方法

**虚拟电池模型**（Virtual Battery）[^5]：
- 将偏差建模为虚拟储能单元
- 保持计算可扩展性
- 但"未能利用预留的灵活性容量来补偿日内调度偏差"

**内近似方法**（Inner Approximation）[^6]：
- 提供保守的可行域估计
- 保证鲁棒性
- 但可能过于保守，损失收益

## 4. 当前研究缺口

### 4.1 理论缺口

| 缺口 | 描述 |
|------|------|
| **概率保证缺失** | "现有方法没有理论上的概率保证"[^7] |
| **轨迹依赖的不确定性** | 灵活性包络的轨迹依赖性如何处理不确定性尚不清楚 |
| **自适应控制** | "不确定性环境下自适应控制的方法论未知"[^8] |

### 4.2 实践缺口

| 缺口 | 描述 |
|------|------|
| **实时操作** | 大多数模型是离线规划，缺乏实时调整能力 |
| **保守性vs收益权衡** | 保守投标策略"导致错失收益机会" |
| **小样本问题** | 新充电站历史数据不足时如何估计 |

## 5. 建议的不确定性建模路径

### 阶段1：敏感性分析（当前可实现）

```python
# 参数扰动分析
def sensitivity_analysis(base_params, perturbation=0.1):
    results = {}
    for param in ['t_arr', 't_dep', 'E_req', 'eta_ch']:
        for direction in [-1, 1]:
            perturbed = base_params.copy()
            perturbed[param] *= (1 + direction * perturbation)
            results[f"{param}_{direction}"] = calculate_flexibility(perturbed)
    return results
```

### 阶段2：场景分析（推荐下一步）

- 基于历史数据生成典型场景
- 评估不同场景下的灵活性范围
- 输出：灵活性区间而非点估计

### 阶段3：概率包络（长期目标）

- 建立概率灵活性包络
- 分位数预测（文档第三节已提及）
- 与日前预测模型结合

## 6. 关键参考文献

[^1]: Quantifying Aggregate Flexibility of EV Charging Stations (arXiv 2024)
[^2]: Methodologies and evaluations of energy flexibility for clusters of buildings (IEA EBC)
[^3]: Robust Aggregation of Electric Vehicle Flexibility (arXiv 2024)
[^4]: Muessel, Ruhnau & Madlener (2022) - Flexibility aggregation overestimation
[^5]: Efficient Quantification and Representation of Aggregate Flexibility (arXiv 2023)
[^6]: Robust Aggregation of Electric Vehicle Flexibility (arXiv 2024)
[^7]: Trajectory-Independent Flexibility Envelopes (arXiv 2025)
[^8]: Carbon-Aware Quantification of Real-Time Aggregate Power Flexibility (arXiv 2024)

---

*调研日期：2026-04-19*
*调研范围：近5年顶级期刊及arXiv预印本*
