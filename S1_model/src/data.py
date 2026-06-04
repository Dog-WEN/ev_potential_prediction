#!/usr/bin/env python3
"""
数据加载与EV实例创建工具

从原始CSV中加载充电会话数据，过滤可行session，创建EV实例。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .evmodel import EV, EVSpec


def load_sessions(data_path: str) -> pd.DataFrame:
    """加载清洗后的充电会话CSV"""
    return pd.read_csv(data_path)


def compute_t_arr_dep(
    connection_time: pd.Timestamp,
    disconnect_time: pd.Timestamp,
) -> tuple[float, float]:
    """从 connectionTime/disconnectTime 计算 t_arr/t_dep（相对小时，支持跨天）"""
    t_arr = connection_time.hour + connection_time.minute / 60
    t_dep = disconnect_time.hour + disconnect_time.minute / 60
    days_diff = (disconnect_time.date() - connection_time.date()).days
    t_dep += days_diff * 24
    return t_arr, t_dep


def get_feasible_sessions(df: pd.DataFrame, eta_ch: float = 0.95) -> pd.DataFrame:
    """过滤在当前参数设定下能量可行的session"""
    conn = pd.to_datetime(df['connectionTime'])
    disc = pd.to_datetime(df['disconnectTime'])
    duration_hours = (disc - conn).dt.total_seconds() / 3600

    E_init = df['SoC_init'] * df['E_cap']
    E_req = df['SoC_targ'] * df['E_cap']
    E_min = df['SoC_min'] * df['E_cap']
    E_max = df['SoC_max'] * df['E_cap']

    max_energy_at_departure = np.minimum(
        E_max,
        E_init + eta_ch * df['P_ch_max'] * duration_hours
    )
    feasible_mask = (
        (duration_hours > 0) &
        (E_init >= E_min) &
        (E_init <= E_max) &
        (E_req <= max_energy_at_departure + 1e-9)
    )
    return df[feasible_mask].copy()


def create_ev_from_session(
    session: pd.Series,
    t_arr: float,
    t_dep: float,
    dt: float = 0.25,
    eta_ch: float = 0.95,
    eta_dis: float = 0.95,
) -> EV:
    """从session数据行创建EV实例（t_arr/t_dep 由调用方提供）"""
    E_cap = session['E_cap']
    t_charge_done = session.get('t_charge_done')
    if t_charge_done is None and 'doneChargingTime' in session:
        done_time = pd.to_datetime(session.get('doneChargingTime'), errors='coerce')
        conn_time = pd.to_datetime(session.get('connectionTime'), errors='coerce')
        if pd.notna(done_time) and pd.notna(conn_time):
            t_charge_done = t_arr + (done_time - conn_time).total_seconds() / 3600

    spec = EVSpec(
        t_arr=t_arr,
        t_dep=t_dep,
        E_init=session['SoC_init'] * E_cap,
        E_req=session['SoC_targ'] * E_cap,
        E_cap=E_cap,
        P_ch_max=session['P_ch_max'],
        t_charge_done=t_charge_done,
        P_dis_max=session['P_dis_max'],
        ev_type=session.get('ev_type', 2 if session['P_dis_max'] > 0 else 1),
        eta_ch=eta_ch,
        eta_dis=eta_dis,
        E_min_ratio=session['SoC_min'],
        E_max_ratio=session['SoC_max'],
    )
    return EV(spec, dt=dt)


def select_sessions(
    df: pd.DataFrame,
    n_type_i: int = 2,
    n_type_ii: int = 2,
    min_duration_hours: float = 6.0,
    seed: int = 42,
    eta_ch: float = 0.95,
) -> pd.DataFrame:
    """选取若干代表性session用于可视化"""
    feasible = get_feasible_sessions(df, eta_ch=eta_ch)
    feasible = feasible[feasible['duration_hours'] >= min_duration_hours].copy()

    mask_i = feasible['ev_type'] == 1
    mask_ii = feasible['ev_type'] == 2
    df_i = feasible[mask_i].sample(
        min(n_type_i, mask_i.sum()),
        random_state=seed,
    )
    df_ii = feasible[mask_ii].sample(
        min(n_type_ii, mask_ii.sum()),
        random_state=seed + 1,
    )

    selected = pd.concat([df_i, df_ii], ignore_index=True)
    selected['label'] = [
        f"Type I #{idx + 1}" for idx in range(len(df_i))
    ] + [
        f"Type II #{idx + 1}" for idx in range(len(df_ii))
    ]
    return selected


def get_all_dates(df: pd.DataFrame) -> list:
    """获取从首日至末日的完整日历日期序列"""
    conn_dates = pd.to_datetime(df['connectionTime']).dt.normalize()
    if conn_dates.empty:
        return []
    return [pd.Timestamp(d) for d in pd.date_range(conn_dates.min(), conn_dates.max(), freq='D')]


def choose_target_days(df: pd.DataFrame, seed: int = 42) -> tuple:
    """随机选择连续两天（确保两天都有 session），返回 (day1, day2)"""
    conn_dates = pd.to_datetime(df['connectionTime']).dt.normalize()
    date_counts = conn_dates.value_counts()
    valid_dates = sorted(date_counts.index)
    consecutive_pairs = [
        (d1, d2) for d1, d2 in zip(valid_dates, valid_dates[1:])
        if (d2 - d1).days == 1
    ]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(consecutive_pairs))
    return consecutive_pairs[idx]


def build_multi_day_sessions(
    df: pd.DataFrame, start_day: pd.Timestamp, n_days: int = 2
) -> pd.DataFrame:
    """
    构建连续 n_days 天的站级 EV 集合

    选择在 [start_day, start_day + n_days) 内任意时刻在站的 session，
    并将时间转换为以 start_day 为零点的相对小时（0 ~ 24*n_days）。
    """
    df = df.copy()
    df['connectionTime'] = pd.to_datetime(df['connectionTime'])
    df['disconnectTime'] = pd.to_datetime(df['disconnectTime'])
    df['doneChargingTime'] = pd.to_datetime(df['doneChargingTime'], errors='coerce')

    day_start = start_day
    day_end = start_day + pd.Timedelta(days=n_days)

    overlap_mask = (df['disconnectTime'] > day_start) & (df['connectionTime'] < day_end)
    day_df = df[overlap_mask].copy()

    day_df['t_arr'] = (day_df['connectionTime'] - day_start).dt.total_seconds() / 3600
    day_df['t_dep'] = (day_df['disconnectTime'] - day_start).dt.total_seconds() / 3600
    day_df['t_charge_done'] = (
        day_df['doneChargingTime'] - day_start
    ).dt.total_seconds() / 3600
    return day_df
