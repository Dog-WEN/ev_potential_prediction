#!/usr/bin/env python3
"""
S1_model 全部绘图函数

包含三类可视化：
1. 个体EV能量边界
2. 多EV实时灵活性
3. 站级聚合灵活性

所有函数接收数据参数 + 输出路径，不自行加载数据。
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .evmodel import EV


# =============================================================================
# 个体EV能量边界
# =============================================================================


def plot_energy_boundaries(ev: EV, session_id: str, output_path: str):
    """绘制EV的能量边界曲线（最早/最晚 + 灵活性区域填充）"""
    time_points, E_e_array, E_l_array = ev.get_energy_boundaries()

    fig, ax = plt.subplots(figsize=(12, 8))

    ax.fill_between(time_points, E_l_array, E_e_array,
                    alpha=0.3, color='blue', label='Flexibility Region')
    ax.plot(time_points, E_e_array, 'b-', linewidth=2, label='Earliest Energy (E_e)')
    ax.plot(time_points, E_l_array, 'r-', linewidth=2, label='Latest Energy (E_l)')

    ax.plot(ev.spec.t_arr, ev.spec.E_init, 'go', markersize=10,
            label=f'Start (t_arr={ev.spec.t_arr:.2f}h, E_init={ev.spec.E_init:.2f}kWh)')
    ax.plot(ev.spec.t_dep, ev.spec.E_req, 'mo', markersize=10,
            label=f'End (t_dep={ev.spec.t_dep:.2f}h, E_req={ev.spec.E_req:.2f}kWh)')

    ax.axhline(y=ev.spec.E_min, color='gray', linestyle='--', alpha=0.5,
               label=f'SOC Min ({ev.spec.E_min:.1f}kWh)')
    ax.axhline(y=ev.spec.E_max, color='gray', linestyle='--', alpha=0.5,
               label=f'SOC Max ({ev.spec.E_max:.1f}kWh)')
    ax.axvline(x=ev.spec.t_arr, color='green', linestyle=':', alpha=0.5)
    ax.axvline(x=ev.spec.t_dep, color='magenta', linestyle=':', alpha=0.5)

    ev_type = "Type I (Charge-only)" if ev.spec.is_type_i else "Type II (Bidirectional/V2G)"
    ax.set_title(f'EV Energy Boundaries\nSession: {session_id}\n{ev_type}',
                 fontsize=14, fontweight='bold')
    ax.set_xlabel('Time [hours]', fontsize=12)
    ax.set_ylabel('Energy [kWh]', fontsize=12)
    ax.legend(loc='best', fontsize=9)
    ax.grid(True, alpha=0.3)

    param_text = (
        f"EV Parameters:\n"
        f"  t_arr = {ev.spec.t_arr:.2f}h\n"
        f"  t_dep = {ev.spec.t_dep:.2f}h\n"
        f"  E_init = {ev.spec.E_init:.2f}kWh\n"
        f"  E_req = {ev.spec.E_req:.2f}kWh\n"
        f"  E_cap = {ev.spec.E_cap:.1f}kWh\n"
        f"  P_ch_max = {ev.spec.P_ch_max:.1f}kW\n"
        f"  P_dis_max = {ev.spec.P_dis_max:.1f}kW\n"
        f"  Duration = {ev.spec.t_dep - ev.spec.t_arr:.2f}h"
    )
    ax.text(0.02, 0.98, param_text, transform=ax.transAxes,
            fontsize=10, verticalalignment='top',
            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()


def plot_comparison(type_i_ev: EV, type_ii_ev: EV, output_path: str):
    """对比绘制类型I和类型II的能量边界"""
    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    evs = [type_i_ev, type_ii_ev]
    titles = ['Type I (Charge-only)\nFeasible Region',
              'Type II (Bidirectional/V2G)\nFeasible Region']

    for idx, (ev, title) in enumerate(zip(evs, titles)):
        ax = axes[idx]
        time_points, E_e_array, E_l_array = ev.get_energy_boundaries()

        ax.fill_between(time_points, E_l_array, E_e_array,
                        alpha=0.3, color='blue', label='Flexibility Region')
        ax.plot(time_points, E_e_array, 'b-', linewidth=2, label='Earliest Energy (E_e)')
        ax.plot(time_points, E_l_array, 'r-', linewidth=2, label='Latest Energy (E_l)')
        ax.plot(ev.spec.t_arr, ev.spec.E_init, 'go', markersize=10, label='Start')
        ax.plot(ev.spec.t_dep, ev.spec.E_req, 'mo', markersize=10, label='End')
        ax.axhline(y=ev.spec.E_min, color='gray', linestyle='--', alpha=0.5)
        ax.axhline(y=ev.spec.E_max, color='gray', linestyle='--', alpha=0.5)

        ax.set_title(title, fontsize=12, fontweight='bold')
        ax.set_xlabel('Time [hours]', fontsize=11)
        ax.set_ylabel('Energy [kWh]', fontsize=11)
        ax.legend(loc='best', fontsize=8)
        ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()


# =============================================================================
# 多EV实时灵活性
# =============================================================================


def _get_flex_series(ev: EV, time_grid: np.ndarray) -> Tuple[np.ndarray, ...]:
    """计算单台EV在时间网格上的基线/上调/下调/功率范围"""
    up, down, baseline = [], [], []
    for t in time_grid:
        p_base = ev.get_base_power(t)
        p_up, p_down = ev.P_flexibility(t, P_base=p_base)
        baseline.append(p_base)
        up.append(p_up)
        down.append(p_down)

    baseline = np.array(baseline)
    up = np.array(up)
    down = np.array(down)
    return baseline, up, down, baseline - up, baseline + down


def plot_ev_flexibility(
    evs_with_labels: List[Tuple[EV, str]],
    time_grid: np.ndarray,
    output_path: str,
):
    """
    绘制多台EV的基线功率及最高/最低可达功率

    Args:
        evs_with_labels: [(EV实例, 标签), ...]
        time_grid: 时间网格
        output_path: 输出路径
    """
    fig, axes = plt.subplots(2, 1, figsize=(14, 10), sharex=True)
    colors = ['#1f77b4', '#2ca02c', '#d62728', '#ff7f0e', '#9467bd', '#8c564b']

    for idx, (ev, label) in enumerate(evs_with_labels):
        baseline, up, down, power_min, power_max = _get_flex_series(ev, time_grid)
        color = colors[idx % len(colors)]

        axes[0].plot(time_grid, power_max, color=color, linewidth=2, label=label)
        axes[0].plot(time_grid, baseline, color=color, linewidth=1.2,
                     linestyle='--', alpha=0.85)
        axes[1].plot(time_grid, power_min, color=color, linewidth=2, label=label)
        axes[1].plot(time_grid, baseline, color=color, linewidth=1.2,
                     linestyle='--', alpha=0.85)

    axes[0].set_title('Maximum Reachable Power of Multiple EVs',
                      fontsize=14, fontweight='bold')
    axes[0].set_ylabel('Power Max [kW]')
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(loc='upper right', fontsize=8)

    axes[1].set_title('Minimum Reachable Power of Multiple EVs',
                      fontsize=14, fontweight='bold')
    axes[1].set_xlabel('Time of Day [h]')
    axes[1].set_ylabel('Power Min [kW]')
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(loc='upper right', fontsize=8)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()


# =============================================================================
# 站级聚合灵活性
# =============================================================================


def plot_station_aggregation(
    result_df: pd.DataFrame,
    durations: List[float],
    target_days: str,
    output_path: str,
):
    """
    绘制站级聚合负荷包络线和上下调灵活性

    Args:
        result_df: Aggregator.generate_series() 的输出，含 time/duration/baseline/up/down 列
        durations: 持续时长列表
        target_days: 日期范围字符串，如 "2019-05-03 ~ 2019-05-04"
        output_path: 输出路径
    """
    baseline_df = result_df[result_df['duration'] == 0.0].copy()
    duration_dfs = {
        d: result_df[result_df['duration'] == d].copy()
        for d in durations
    }

    # 单调性检查
    monotonic_ok = True
    merged = duration_dfs[durations[0]][['time', 'up', 'down']].rename(
        columns={'up': f'up_{durations[0]}', 'down': f'down_{durations[0]}'}
    )
    for d in durations[1:]:
        temp = duration_dfs[d][['time', 'up', 'down']].rename(
            columns={'up': f'up_{d}', 'down': f'down_{d}'}
        )
        merged = merged.merge(temp, on='time', how='inner')

    for small, large in zip(durations[:-1], durations[1:]):
        up_ok = (merged[f'up_{small}'] + 1e-9 >= merged[f'up_{large}']).all()
        down_ok = (merged[f'down_{small}'] + 1e-9 >= merged[f'down_{large}']).all()
        monotonic_ok = monotonic_ok and up_ok and down_ok
        print(f"  持续时长 {small}h -> {large}h 单调性: "
              f"up={'OK' if up_ok else 'FAIL'}, down={'OK' if down_ok else 'FAIL'}")

    # 计算 power_min / power_max
    for d in durations:
        duration_dfs[d]['power_min'] = (
            duration_dfs[d]['baseline'] - duration_dfs[d]['up']
        )
        duration_dfs[d]['power_max'] = (
            duration_dfs[d]['baseline'] + duration_dfs[d]['down']
        )

    # 绘图
    fig, axes = plt.subplots(3, 1, figsize=(15, 12), sharex=True)
    colors = {0.5: '#1f77b4', 1.0: '#ff7f0e', 3.0: '#2ca02c'}
    xticks = np.arange(0, 49, 4)

    axes[0].plot(baseline_df['time'], baseline_df['baseline'],
                 color='black', linewidth=2.2, label='Baseline')
    axes[0].set_title(f'Station Load Envelope ({target_days})',
                      fontsize=14, fontweight='bold')
    axes[0].set_ylabel('Load [kW]')
    axes[0].grid(True, alpha=0.3)

    for d in durations:
        c = colors.get(d, '#333333')
        axes[0].plot(duration_dfs[d]['time'], duration_dfs[d]['power_max'],
                     label=f'Max load ({d:.1f}h)', color=c, linewidth=2)
        axes[0].plot(duration_dfs[d]['time'], duration_dfs[d]['power_min'],
                     label=f'Min load ({d:.1f}h)', color=c, linewidth=2, linestyle='--')
        axes[1].plot(duration_dfs[d]['time'], duration_dfs[d]['up'],
                     label=f'{d:.1f}h', color=c, linewidth=2)
        axes[2].plot(duration_dfs[d]['time'], duration_dfs[d]['down'],
                     label=f'{d:.1f}h', color=c, linewidth=2)

    axes[0].legend(ncol=3, fontsize=8)
    axes[1].set_title('Aggregated Upward Flexibility', fontsize=13, fontweight='bold')
    axes[1].set_ylabel('Upward [kW]')
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(title='Duration')

    axes[2].set_title('Aggregated Downward Flexibility', fontsize=13, fontweight='bold')
    axes[2].set_xlabel('Time [h]')
    axes[2].set_ylabel('Downward [kW]')
    axes[2].grid(True, alpha=0.3)
    axes[2].legend(title='Duration')

    for ax in axes:
        ax.set_xticks(xticks)
        ax.set_xlim(0, 48)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()

    return monotonic_ok
