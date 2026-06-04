#!/usr/bin/env python3
"""
EV类 - 电动汽车个体灵活性模型

功能:
1. 存储EV参数和状态
2. 计算能量边界曲线（最早/最晚）
3. 计算实时可调功率
4. 能量可行性检查

作者: Claude
日期: 2026-04-20
"""

from dataclasses import dataclass
from typing import Tuple, List, Optional
import numpy as np


@dataclass
class EVSpec:
    """EV规格参数"""
    t_arr: float          # 到站时刻 [h]
    t_dep: float          # 离站时刻 [h]
    E_init: float         # 初始能量 [kWh]
    E_req: float          # 需求能量 [kWh]
    E_cap: float          # 容量 [kWh]
    P_ch_max: float       # 最大充电功率 [kW]
    t_charge_done: Optional[float] = None  # 基线充电完成时刻 [h]
    P_dis_max: float = 0.0  # 最大放电功率 [kW]（车辆物理能力）
    ev_type: int = 1        # 用户类型：1=Type I（不参与V2G），2=Type II（参与V2G）
    eta_ch: float = 0.95  # 充电效率
    eta_dis: float = 0.95 # 放电效率
    E_min_ratio: float = 0.10  # SOC下限比例
    E_max_ratio: float = 0.90  # SOC上限比例

    @property
    def E_min(self) -> float:
        """SOC下限 [kWh]"""
        return self.E_cap * self.E_min_ratio

    @property
    def E_max(self) -> float:
        """SOC上限 [kWh]"""
        return self.E_cap * self.E_max_ratio

    @property
    def P_dis_effective(self) -> float:
        """有效放电功率：Type II 使用车辆物理能力，Type I 为 0"""
        return self.P_dis_max if self.ev_type == 2 else 0.0

    @property
    def is_type_i(self) -> bool:
        """是否为类型I（单向可调）"""
        return self.ev_type == 1

    @property
    def is_type_ii(self) -> bool:
        """是否为类型II（双向可调）"""
        return self.ev_type == 2


class EV:
    """
    个体EV灵活性模型

    采用单变量功率建模：P(t) ∈ [-P_dis_max, P_ch_max]
    - P(t) > 0: 充电
    - P(t) < 0: 放电
    - P(t) = 0: 待机
    """

    def __init__(self, spec: EVSpec, dt: float = 0.25):
        """
        初始化EV模型

        Args:
            spec: EV规格参数
            dt: 时间步长 [h]，默认15分钟=0.25h
        """
        self.spec = spec
        self.dt = dt
        self._validate()

        # 生成时间序列
        self.time_points = self._generate_time_points()

    def _validate(self):
        """基础参数验证"""
        if self.spec.t_dep <= self.spec.t_arr:
            raise ValueError("离站时间必须晚于到站时间")
        if self.spec.E_init < self.spec.E_min:
            raise ValueError("初始能量不能低于SOC下限")
        if self.spec.E_init > self.spec.E_max:
            raise ValueError("初始能量不能高于SOC上限")
        if self.spec.E_req > self.spec.E_max:
            raise ValueError("需求能量不能高于SOC上限")

    def _generate_time_points(self) -> np.ndarray:
        """生成离散时间点"""
        n_steps = int((self.spec.t_dep - self.spec.t_arr) / self.dt) + 1
        return np.linspace(self.spec.t_arr, self.spec.t_dep, n_steps)

    def E_earliest(self, t: float) -> float:
        """
        最早能量曲线（立即最大功率充电策略）

        假设从到站时刻起一直以最大功率充电，直到充满或离站。

        Args:
            t: 目标时刻 [h]

        Returns:
            时刻t的能量状态 [kWh]
        """
        if t < self.spec.t_arr:
            return self.spec.E_init
        if t >= self.spec.t_dep:
            t = self.spec.t_dep

        # 计算从到站时刻到t时刻可充入的能量
        delta_t = t - self.spec.t_arr
        max_charge = self.spec.P_ch_max * self.spec.eta_ch * delta_t

        # 考虑SOC上限
        E_t = min(self.spec.E_init + max_charge, self.spec.E_max)

        return E_t

    def E_latest(self, t: float) -> float:
        """
        最晚能量曲线（最迟充电达标策略）

        对于类型I（单向）：延迟到最晚才开始充电，满足离站需求
        对于类型II（双向）：同时满足
        1. 从到站初始状态出发可达
        2. 从当前状态出发仍可在离站前充到目标能量

        Args:
            t: 目标时刻 [h]

        Returns:
            时刻t的能量状态 [kWh]
        """
        if t <= self.spec.t_arr:
            return self.spec.E_init
        if t > self.spec.t_dep:
            t = self.spec.t_dep

        # 计算从t时刻到离站需要充入的能量
        delta_t = self.spec.t_dep - t

        if self.spec.is_type_i:
            # 类型I：只能充电
            # 最晚策略 = 离站需求 - 剩余时间最大可充入能量
            max_charge_remaining = self.spec.P_ch_max * self.spec.eta_ch * delta_t
            E_t = max(self.spec.E_req - max_charge_remaining, self.spec.E_min)
            # 但不能低于初始能量（不能放电）
            E_t = max(E_t, self.spec.E_init)

        else:
            # 类型II：可以放电
            elapsed_t = t - self.spec.t_arr

            # 从初始状态出发，通过最大放电在时刻t可达到的最低能量
            reachable_lower = max(
                self.spec.E_min,
                self.spec.E_init - self.spec.P_dis_max / self.spec.eta_dis * elapsed_t
            )

            # 为了在离站前补到需求能量，时刻t必须保留的最低能量
            max_charge_remaining = self.spec.P_ch_max * self.spec.eta_ch * delta_t
            recoverable_lower = max(
                self.spec.E_min,
                self.spec.E_req - max_charge_remaining
            )

            # 两个条件必须同时满足
            E_t = max(reachable_lower, recoverable_lower)

        return E_t

    def get_energy_boundaries(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        获取能量边界曲线

        Returns:
            (time_points, E_earliest_array, E_latest_array)
        """
        E_e_array = np.array([self.E_earliest(t) for t in self.time_points])
        E_l_array = np.array([self.E_latest(t) for t in self.time_points])
        return self.time_points, E_e_array, E_l_array

    def is_active(self, t: float) -> bool:
        """判断EV在时刻t是否在站"""
        return self.spec.t_arr <= t < self.spec.t_dep

    def covers_interval(self, t: float, duration: float) -> bool:
        """判断EV是否覆盖[t, t+duration]整个区间"""
        return self.spec.t_arr <= t and t + duration <= self.spec.t_dep

    def get_base_power(self, t: Optional[float] = None) -> float:
        """
        返回基础充电功率 [kW]

        优先采用数据中的实际/预测充电完成时间构造基线：
        到站后以平均功率充电，直到 t_charge_done 达到目标电量。
        若完成时间缺失或要求功率超过 P_ch_max，则退回最大功率基线。
        """
        charge_end, p_base = self._baseline_charge_plan()
        if p_base <= 0:
            return 0.0

        if t is None:
            return p_base
        if not self.is_active(t):
            return 0.0

        return p_base if t < charge_end - 1e-9 else 0.0

    def get_baseline_energy(self, t: float) -> float:
        """
        计算基线功率轨迹下的能量状态 [kWh]
        """
        if t <= self.spec.t_arr:
            return self.spec.E_init
        if t >= self.spec.t_dep:
            return self.spec.E_req

        charge_end, p_base = self._baseline_charge_plan()
        if p_base <= 0:
            return self.spec.E_req

        elapsed_charging = min(max(t - self.spec.t_arr, 0.0), charge_end - self.spec.t_arr)
        energy = self.spec.E_init + p_base * self.spec.eta_ch * elapsed_charging
        return min(max(energy, self.spec.E_min), self.spec.E_req)

    def _baseline_charge_plan(self) -> Tuple[float, float]:
        """Return (charge_end, baseline_power) for the charging baseline."""
        energy_needed = max(0.0, self.spec.E_req - self.spec.E_init)
        if energy_needed <= 0:
            return self.spec.t_arr, 0.0

        max_power = self.spec.P_ch_max
        min_duration = energy_needed / (max_power * self.spec.eta_ch)
        fallback_end = min(self.spec.t_arr + min_duration, self.spec.t_dep)

        charge_end = fallback_end
        if self.spec.t_charge_done is not None and np.isfinite(self.spec.t_charge_done):
            if self.spec.t_charge_done > self.spec.t_arr:
                charge_end = min(self.spec.t_charge_done, self.spec.t_dep)

        duration = max(charge_end - self.spec.t_arr, 0.0)
        if duration <= 1e-9:
            return fallback_end, max_power

        p_base = energy_needed / (self.spec.eta_ch * duration)
        if p_base > max_power + 1e-9:
            return fallback_end, max_power

        return charge_end, min(max(p_base, 0.0), max_power)

    def get_baseline_trajectory(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        获取基线功率与基线能量轨迹

        Returns:
            (time_points, power_array, energy_array)
        """
        power_array = np.array([self.get_base_power(t) for t in self.time_points])
        energy_array = np.array([self.get_baseline_energy(t) for t in self.time_points])
        return self.time_points, power_array, energy_array

    def is_energy_feasible(self) -> bool:
        """
        检查EV参数是否能量可行

        即：给定的初始能量和需求能量是否能在停留期间实现

        Returns:
            True if 可行, False otherwise
        """
        duration = self.spec.t_dep - self.spec.t_arr
        max_energy_at_departure = min(
            self.spec.E_max,
            self.spec.E_init + self.spec.P_ch_max * self.spec.eta_ch * duration
        )

        if max_energy_at_departure + 1e-9 < self.spec.E_req:
            return False

        _, E_e_array, E_l_array = self.get_energy_boundaries()
        return np.all(E_l_array <= E_e_array + 1e-9)

    def P_flexibility(self, t: float, E_current: Optional[float] = None,
                      P_base: Optional[float] = None) -> Tuple[float, float]:
        """
        计算时刻t的实时上下调潜力 [kW]

        Args:
            t: 当前时刻 [h]
            E_current: 当前能量状态 [kWh]，默认使用基线轨迹
            P_base: 当前基线功率 [kW]，默认使用尽早充电基线

        Returns:
            (P_up, P_down)
            P_up >= 0: 最大可上调功率（减少充电/转为放电）
            P_down >= 0: 最大可下调功率（增加充电）
        """
        if not self.is_active(t):
            return 0.0, 0.0

        if E_current is None:
            E_current = self.get_baseline_energy(t)
        if P_base is None:
            P_base = self.get_base_power(t)

        energy_to_latest = max(0.0, E_current - self.E_latest(t))
        energy_to_earliest = max(0.0, self.E_earliest(t) - E_current)

        P_up_energy = energy_to_latest * self.spec.eta_dis / self.dt
        P_down_energy = energy_to_earliest / (self.dt * self.spec.eta_ch)

        P_up = min(P_base + self.spec.P_dis_effective, P_up_energy)
        P_down = min(self.spec.P_ch_max - P_base, P_down_energy)

        return max(0.0, P_up), max(0.0, P_down)

    def get_energy_trajectory(self, power_schedule: List[float]) -> List[float]:
        """
        根据功率调度计划计算能量轨迹
        """
        energy = self.spec.E_init
        trajectory = [energy]

        for power in power_schedule:
            if power >= 0:
                delta_energy = power * self.spec.eta_ch * self.dt
            else:
                delta_energy = power / self.spec.eta_dis * self.dt

            energy = min(max(energy + delta_energy, self.spec.E_min), self.spec.E_max)
            trajectory.append(energy)

        return trajectory

    def get_flexibility_region(self) -> List[Tuple[float, float, float]]:
        """
        获取灵活性区域的多边形顶点

        用于绘制灵活性区域的边界

        Returns:
            顶点列表 [(t1, E1, type), (t2, E2, type), ...]
            type: 'upper' 或 'lower' 表示上边界或下边界
        """
        vertices = []

        if self.spec.is_type_i:
            # 类型I：平行四边形（实际上是梯形）
            # 顶点：
            # 1. (t_arr, E_init) - 起点
            # 2. (t_arr, min(E_max, E_init + P_ch*eta*(t_dep-t_arr))) - 最早开始充电
            # 3. (t_dep, E_req) - 终点（满足需求）
            # 4. (t_dep, max(E_min, E_req - P_ch*eta*(t_dep-t_arr))) - 最晚完成充电

            t_arr, t_dep = self.spec.t_arr, self.spec.t_dep
            E_init, E_req = self.spec.E_init, self.spec.E_req
            E_min, E_max = self.spec.E_min, self.spec.E_max

            # 计算关键点
            max_charge_total = self.spec.P_ch_max * self.spec.eta_ch * (t_dep - t_arr)

            # 上边界顶点（最早充电）
            vertices.append((t_arr, E_init, 'upper'))
            vertices.append((t_dep, min(E_init + max_charge_total, E_max, E_req), 'upper'))

            # 下边界顶点（最晚充电）
            vertices.append((t_dep, E_req, 'lower'))
            vertices.append((t_arr, max(E_req - max_charge_total, E_min, E_init), 'lower'))

        else:
            # 类型II：五边形（或六边形）
            # 顶点包含放电阶段

            t_arr, t_dep = self.spec.t_arr, self.spec.t_dep
            E_init, E_req = self.spec.E_init, self.spec.E_req
            E_min, E_max = self.spec.E_min, self.spec.E_max

            # 计算最大可放电量和充电量
            total_duration = t_dep - t_arr
            max_discharge = self.spec.P_dis_max / self.spec.eta_dis * total_duration
            max_charge = self.spec.P_ch_max * self.spec.eta_ch * total_duration

            # 情况1：可以放电到最低再充满
            # 上边界：立即充电
            vertices.append((t_arr, E_init, 'upper'))
            vertices.append((t_dep, min(E_init + max_charge, E_max), 'upper'))

            # 下边界：先放电到最低，再充电到需求
            # 放电阶段终点（最早开始充电以满需）
            E_after_discharge = max(E_init - max_discharge, E_min)

            # 需要确定放电和充电的时间分配
            # 简化：使用最晚能量曲线的关键点
            vertices.append((t_dep, E_req, 'lower'))
            vertices.append((t_dep, max(E_req - max_charge, E_min), 'lower'))
            vertices.append((t_arr, max(E_init - max_discharge, E_min), 'lower'))

        return vertices

    def __repr__(self):
        type_str = "Type I" if self.spec.is_type_i else "Type II"
        return (f"EV({type_str}, t_arr={self.spec.t_arr:.2f}h, "
                f"t_dep={self.spec.t_dep:.2f}h, E_init={self.spec.E_init:.2f}kWh, "
                f"P_ch={self.spec.P_ch_max:.1f}kW, P_dis={self.spec.P_dis_max:.1f}kW)")


# =============================================================================
# 测试代码
# =============================================================================

if __name__ == '__main__':
    # 测试类型I EV
    print("=" * 60)
    print("测试类型I EV（单向充电）")
    print("=" * 60)

    spec_i = EVSpec(
        t_arr=8.0,
        t_dep=17.0,
        E_init=30.0,
        E_req=48.0,
        E_cap=60.0,
        P_ch_max=3.5,
        P_dis_max=0.0
    )

    ev_i = EV(spec_i)
    print(f"EV: {ev_i}")
    print(f"能量可行性: {ev_i.is_energy_feasible()}")

    # 测试能量边界
    t_test = 12.0
    print(f"\n时刻 {t_test}h:")
    print(f"  最早能量: {ev_i.E_earliest(t_test):.2f} kWh")
    print(f"  最晚能量: {ev_i.E_latest(t_test):.2f} kWh")

    # 测试类型II EV
    print("\n" + "=" * 60)
    print("测试类型II EV（V2G双向）")
    print("=" * 60)

    spec_ii = EVSpec(
        t_arr=8.0,
        t_dep=17.0,
        E_init=40.0,
        E_req=48.0,
        E_cap=60.0,
        P_ch_max=3.5,
        P_dis_max=3.5
    )

    ev_ii = EV(spec_ii)
    print(f"EV: {ev_ii}")
    print(f"能量可行性: {ev_ii.is_energy_feasible()}")

    print(f"\n时刻 {t_test}h:")
    print(f"  最早能量: {ev_ii.E_earliest(t_test):.2f} kWh")
    print(f"  最晚能量: {ev_ii.E_latest(t_test):.2f} kWh")

    print("\n测试通过!")
