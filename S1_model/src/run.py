#!/usr/bin/env python3
"""
S1_model 主入口

用法:
    python -m S1_model.src.run                                      # 使用默认配置
    python -m S1_model.src.run --config S1_model/config/my.yaml     # 使用自定义配置
    python -m S1_model.src.run --no-plot                            # 只计算不绘图
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .data import (
    build_multi_day_sessions,
    choose_target_days,
    compute_t_arr_dep,
    create_ev_from_session,
    get_all_dates,
    get_feasible_sessions,
    load_sessions,
    select_sessions,
)
from .aggregator import Aggregator
from .visualization import (
    plot_comparison,
    plot_energy_boundaries,
    plot_ev_flexibility,
    plot_station_aggregation,
)


def load_config(config_path: Path) -> dict:
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def resolve_path(
    ev_root: Path,
    raw_path: str,
    label: str,
    must_exist: bool = True,
) -> Path:
    """Resolve config paths relative to the EV repository root."""
    if not raw_path:
        raise ValueError(f"{label} 路径不能为空")

    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = ev_root / path
    path = path.resolve()

    if must_exist and not path.exists():
        raise FileNotFoundError(
            f"{label} 不存在: {path}\n"
            f"请检查配置路径。相对路径会以 EV 根目录为基准: {ev_root}"
        )
    return path


def apply_model_overrides(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Apply runtime model settings that should override dataset defaults."""
    model = cfg.get('model', {})
    df = df.copy()

    if model.get('E_min_ratio') is not None:
        df['SoC_min'] = float(model['E_min_ratio'])
    if model.get('E_max_ratio') is not None:
        df['SoC_max'] = float(model['E_max_ratio'])

    return df


def infer_day_type(day: pd.Timestamp) -> int:
    """Map calendar weekday to DATASET_SPEC day_type: Sunday=0, Monday=1, ..., Saturday=6."""
    weekday = pd.Timestamp(day).weekday()
    return 0 if weekday == 6 else weekday + 1


def build_day_type_map(df: pd.DataFrame) -> dict[pd.Timestamp, int]:
    """Build date -> day_type map from cleaned session data, preserving holiday labels."""
    if 'day_type' not in df.columns:
        return {}

    day_type_df = pd.DataFrame({
        'date': pd.to_datetime(df['connectionTime']).dt.normalize(),
        'day_type': df['day_type'],
    }).dropna(subset=['date', 'day_type'])

    if day_type_df.empty:
        return {}

    mode_by_date = day_type_df.groupby('date')['day_type'].agg(
        lambda values: int(values.mode().iloc[0])
    )
    return {pd.Timestamp(date): int(day_type) for date, day_type in mode_by_date.items()}


def run_individual_ev(cfg: dict, out_dir: str, df, no_plot: bool):
    viz = cfg['visualization']['individual_ev']
    model = cfg['model']

    selected = select_sessions(
        df,
        n_type_i=viz['n_type_i'],
        n_type_ii=viz['n_type_ii'],
        min_duration_hours=viz['min_duration_hours'],
        seed=viz['seed'],
        eta_ch=model.get('eta_ch', 0.95),
    )
    print(f"  选取 {len(selected)} 个代表性 session")

    evs_with_labels = []
    for _, row in selected.iterrows():
        t_arr, t_dep = compute_t_arr_dep(
            pd.Timestamp(row['connectionTime']),
            pd.Timestamp(row['disconnectTime']),
        )
        ev = create_ev_from_session(row, t_arr, t_dep,
                                     dt=model['dt'],
                                     eta_ch=model['eta_ch'],
                                     eta_dis=model['eta_dis'])
        evs_with_labels.append((ev, row['label']))

        if not no_plot and row['label'].startswith('Type I'):
            plot_energy_boundaries(
                ev, row['label'],
                os.path.join(out_dir, f"ev_{row['label'].lower().replace(' ', '_')}_boundaries.png"),
            )

    if not no_plot and len(evs_with_labels) >= 2:
        type_i = next((e for e, l in evs_with_labels if 'Type I' in l), None)
        type_ii = next((e for e, l in evs_with_labels if 'Type II' in l), None)
        if type_i and type_ii:
            plot_comparison(type_i, type_ii, os.path.join(out_dir, 'ev_comparison.png'))

    if not no_plot:
        plot_dt = cfg['visualization']['plot_dt']
        time_grid_smooth = __import__('numpy').arange(0, 24 + 1e-9, plot_dt)
        plot_ev_flexibility(evs_with_labels, time_grid_smooth,
                            os.path.join(out_dir, 'ev_realtime_flexibility.png'))

    return evs_with_labels


def run_station_aggregation(cfg: dict, out_dir: str, df, no_plot: bool):
    model = cfg['model']
    agg_cfg = cfg['aggregation']
    durations = agg_cfg['durations']

    if agg_cfg['target_day'] == 'random':
        day1, day2 = choose_target_days(df, seed=model.get('seed', 42))
    else:
        day1 = __import__('pandas').Timestamp(agg_cfg['target_day'])
        day2 = day1 + __import__('pandas').Timedelta(days=1)

    target_days_str = f"{day1.strftime('%Y-%m-%d')} ~ {day2.strftime('%Y-%m-%d')}"
    print(f"  目标日期: {target_days_str}")

    day_df = build_multi_day_sessions(df, day1, n_days=2)
    n_total = len(day_df)

    # 按 type_ii_ratio 重新分配 Type I/II（只改 ev_type，不动 P_dis_max）
    type_ii_ratio = model.get('type_ii_ratio')
    if type_ii_ratio is not None and 0 <= type_ii_ratio <= 1:
        rng = __import__('numpy').random.default_rng(model.get('seed', 42))
        n_ii_target = round(n_total * type_ii_ratio)
        day_df = day_df.copy()
        day_df['ev_type'] = 1
        if n_ii_target > 0:
            ii_indices = rng.choice(n_total, size=n_ii_target, replace=False)
            day_df.iloc[ii_indices, day_df.columns.get_loc('ev_type')] = 2

    n_ii = (day_df['ev_type'] == 2).sum()
    print(f"  当日在线 session 数: {n_total}, Type II: {n_ii} ({n_ii/n_total:.0%})")

    aggregator = Aggregator(dt=model['dt'])
    for _, session in day_df.iterrows():
        ev = create_ev_from_session(session, session['t_arr'], session['t_dep'],
                                     dt=model['dt'],
                                     eta_ch=model['eta_ch'],
                                     eta_dis=model['eta_dis'])
        aggregator.add_ev(ev)

    result_df = aggregator.generate_series(start=0.0, end=48.0, durations=durations)

    csv_path = os.path.join(out_dir, 'station_aggregation.csv')
    result_df.to_csv(csv_path, index=False, float_format='%.2f')
    print(f"  聚合结果已保存: {csv_path}")

    if not no_plot:
        monotonic_ok = plot_station_aggregation(
            result_df, durations, target_days_str,
            os.path.join(out_dir, 'station_aggregation.png'),
        )
        print(f"  单调性检查: {'通过' if monotonic_ok else '未通过'}")

    return result_df


def run_full_aggregation(cfg: dict, out_dir: str, df):
    """逐日计算全时段聚合灵活性，输出宽表 CSV 供 S2 训练"""
    model = cfg['model']
    durations = cfg['aggregation']['durations']
    base_seed = model.get('seed', 42)
    type_ii_ratio = model.get('type_ii_ratio')

    all_dates = get_all_dates(df)
    day_type_by_date = build_day_type_map(df)
    print(f"  全时段聚合: {len(all_dates)} 天, "
          f"{all_dates[0].strftime('%Y-%m-%d')} ~ {all_dates[-1].strftime('%Y-%m-%d')}")

    all_parts = []
    for day_idx, day in enumerate(all_dates):
        day_df = build_multi_day_sessions(df, day, n_days=1)
        n_total = len(day_df)

        # type_ii_ratio 重分配（每天独立，种子可复现）
        if n_total > 0 and type_ii_ratio is not None and 0 <= type_ii_ratio <= 1:
            rng = np.random.default_rng(base_seed + day_idx)
            n_ii_target = round(n_total * type_ii_ratio)
            day_df = day_df.copy()
            day_df['ev_type'] = 1
            if n_ii_target > 0:
                ii_indices = rng.choice(n_total, size=n_ii_target, replace=False)
                day_df.iloc[ii_indices, day_df.columns.get_loc('ev_type')] = 2

        aggregator = Aggregator(dt=model['dt'])
        for _, session in day_df.iterrows():
            ev = create_ev_from_session(session, session['t_arr'], session['t_dep'],
                                         dt=model['dt'],
                                         eta_ch=model['eta_ch'],
                                         eta_dis=model['eta_dis'])
            aggregator.add_ev(ev)

        result = aggregator.generate_series(start=0.0, end=24.0, durations=durations)
        result = result[result['time'] < 24.0 - 1e-9].copy()

        # 转换为绝对 datetime
        result['datetime'] = day + pd.to_timedelta(result['time'], unit='h')

        # 长表转宽表
        baseline_rows = result[result['duration'] == 0.0][
            ['datetime', 'baseline', 'active_evs']
        ]
        day_key = pd.Timestamp(day).normalize()
        baseline_rows.insert(1, 'day_type', day_type_by_date.get(day_key, infer_day_type(day_key)))

        for d in durations:
            d_rows = result[result['duration'] == d][['datetime', 'up', 'down']]
            d_rows = d_rows.rename(columns={'up': f'up_{d}', 'down': f'down_{d}'})
            baseline_rows = baseline_rows.merge(d_rows, on='datetime', how='left')

        all_parts.append(baseline_rows)

        if (day_idx + 1) % 50 == 0:
            print(f"    已处理 {day_idx + 1}/{len(all_dates)} 天")

    full_df = pd.concat(all_parts, ignore_index=True)
    full_df = full_df.sort_values('datetime').reset_index(drop=True)

    # 填充 NaN（某天没有 EV 活跃的时间点）
    full_df = full_df.fillna(0.0)
    full_df['day_type'] = full_df['day_type'].astype(int)
    if full_df['datetime'].duplicated().any():
        n_dups = full_df['datetime'].duplicated().sum()
        raise ValueError(f"full_aggregation 出现重复 datetime: {n_dups} 条")

    csv_path = os.path.join(out_dir, 'full_aggregation.csv')
    full_df.to_csv(csv_path, index=False, float_format='%.2f')
    print(f"  全时段聚合结果已保存: {csv_path} ({len(full_df)} 行)")
    return full_df


def main():
    parser = argparse.ArgumentParser(description='S1_model 主入口')
    parser.add_argument('--config', default='S1_model/config/default.yaml',
                        help='配置文件路径 (默认: S1_model/config/default.yaml)')
    parser.add_argument('--no-plot', action='store_true',
                        help='只计算，不生成图片')
    args = parser.parse_args()

    ev_root = Path(__file__).resolve().parents[2]
    config_path = resolve_path(ev_root, args.config, '配置文件')
    cfg = load_config(config_path)

    output_root = resolve_path(ev_root, cfg['output']['dir'], '输出目录', must_exist=False)
    out_dir = output_root / config_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)

    # 保存配置快照
    snapshot_path = out_dir / 'config_snapshot.yaml'
    shutil.copy2(config_path, snapshot_path)

    data_path = resolve_path(ev_root, cfg['data']['path'], '数据文件')
    print(f"[S1] 配置: {config_path}")
    print(f"[S1] 数据: {data_path}")
    print(f"[S1] 输出: {out_dir}")
    print()

    # 加载数据
    df = apply_model_overrides(load_sessions(data_path), cfg)
    eta_ch = cfg['model'].get('eta_ch', 0.95)
    feasible = get_feasible_sessions(df, eta_ch=eta_ch)
    n_total = len(df)
    n_feasible = len(feasible)
    n_filtered = n_total - n_feasible
    keep_ratio = n_feasible / n_total if n_total else 0.0
    filter_ratio = n_filtered / n_total if n_total else 0.0

    print("[筛选摘要] 能量可行性筛选")
    print(f"  充电效率 eta_ch: {eta_ch}")
    print(f"  输入 session: {n_total}")
    print(f"  保留 session: {n_feasible} ({keep_ratio:.1%})")
    print(f"  筛掉 session: {n_filtered} ({filter_ratio:.1%})")

    if feasible.empty:
        raise ValueError(
            "没有可行 session。请检查数据集的 SoC_init/SoC_targ/SoC_min/SoC_max、"
            "P_ch_max、停留时间，或调整配置中的 model.E_min_ratio / model.E_max_ratio。"
        )

    print(f"[1/3] 个体EV灵活性")
    print(f"  总 session: {len(df)}, 可行 session: {len(feasible)}")
    run_individual_ev(cfg, out_dir, feasible, args.no_plot)
    print()

    print(f"[2/3] 站级聚合灵活性")
    run_station_aggregation(cfg, out_dir, feasible, args.no_plot)

    # 全时段聚合输出（S2 训练数据）
    if cfg['output'].get('full_series', False):
        print()
        print(f"[3/3] 全时段聚合（S2 训练数据）")
        run_full_aggregation(cfg, out_dir, feasible)

    print()
    print(f"[完成] 全部结果已保存到 {out_dir}/")


if __name__ == '__main__':
    main()
