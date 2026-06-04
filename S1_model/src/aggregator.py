#!/usr/bin/env python3
"""
站级聚合器

功能:
1. 汇总站内EV的基线负荷
2. 计算不同时刻、持续时长下的上下调潜力
3. 生成站级时序结果
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List

import numpy as np
import pandas as pd

from .evmodel import EV


@dataclass
class AggregateResult:
    """单个时刻、持续时长下的站级聚合结果"""
    time: float
    duration: float
    baseline: float
    up: float
    down: float
    active_evs: int


class Aggregator:
    """站级聚合器"""

    DURATIONS = [0.5, 1.0, 3.0]

    def __init__(self, evs: Iterable[EV] | None = None, dt: float = 0.25):
        self.dt = dt
        self.evs: List[EV] = list(evs) if evs is not None else []

    def add_ev(self, ev: EV):
        """添加EV到聚合集合"""
        self.evs.append(ev)

    def get_active_evs(self, t: float, duration: float = 0.0) -> List[EV]:
        """
        获取在[t, t+duration]期间全程活跃的EV
        """
        active = []
        for ev in self.evs:
            if duration > 0:
                if ev.covers_interval(t, duration):
                    active.append(ev)
            elif ev.is_active(t):
                active.append(ev)
        return active

    def baseline_load(self, t: float) -> float:
        """站级基线负荷 [kW]"""
        return sum(ev.get_base_power(t) for ev in self.get_active_evs(t))

    def aggregate_flexibility(self, t: float, d: float) -> Dict[str, float]:
        """
        计算时刻t、持续时长d的站级灵活性
        """
        active_evs = self.get_active_evs(t, d)
        baseline = sum(ev.get_base_power(t) for ev in active_evs)

        total_up = 0.0
        total_down = 0.0

        for ev in active_evs:
            E_current = ev.get_baseline_energy(t)
            P_base = ev.get_base_power(t)
            P_up_inst, P_down_inst = ev.P_flexibility(t, E_current=E_current, P_base=P_base)

            if d > 0:
                P_up_sustain = max(0.0, (E_current - ev.E_latest(t + d)) * ev.spec.eta_dis / d)
                P_down_sustain = max(0.0, (ev.E_earliest(t + d) - E_current) / (ev.spec.eta_ch * d))
                P_up = min(P_up_inst, P_up_sustain)
                P_down = min(P_down_inst, P_down_sustain)
            else:
                P_up = P_up_inst
                P_down = P_down_inst

            total_up += P_up
            total_down += P_down

        return {
            'up': total_up,
            'down': total_down,
            'baseline': baseline,
            'active_evs': len(active_evs),
        }

    def generate_series(self, start: float = 0.0, end: float = 24.0,
                        durations: Iterable[float] | None = None) -> pd.DataFrame:
        """
        生成站级时序结果
        """
        durations = list(durations if durations is not None else self.DURATIONS)
        time_grid = np.arange(start, end + 1e-9, self.dt)

        rows = []
        for t in time_grid:
            baseline = self.baseline_load(t)
            active_count = len(self.get_active_evs(t))
            rows.append({
                'time': t,
                'duration': 0.0,
                'baseline': baseline,
                'up': 0.0,
                'down': 0.0,
                'active_evs': active_count,
            })

            for d in durations:
                if t + d > end + 1e-9:
                    continue
                result = self.aggregate_flexibility(t, d)
                rows.append({
                    'time': t,
                    'duration': d,
                    'baseline': result['baseline'],
                    'up': result['up'],
                    'down': result['down'],
                    'active_evs': result['active_evs'],
                })

        return pd.DataFrame(rows)
