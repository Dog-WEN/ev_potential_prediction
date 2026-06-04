#!/usr/bin/env python3
"""
Norway 数据预处理脚本：OSL_S + TRO_R → S1_model 格式

功能:
1. 读取 Norway-Residential-Date 的 3 个数据集
2. 筛选 OSL_S 和 TRO_R 两个位置
3. 仅保留重叠时间范围 (2018-12-21 ~ 2020-01-31)
4. 映射字段到 S1_model DATASET_SPEC.md 格式
5. 输出 cleaned_data.csv

参考: S1_model/DATASET_SPEC.md v1.1
参考: S1_model/data/preprocess_data.py (ACN-Data 版本)

作者: Claude
日期: 2026-05-05
"""

import pandas as pd
import numpy as np
from pathlib import Path

# =============================================================================
# 配置
# =============================================================================

BASE_PATH = Path('/Users/alone/PyProjects/EV/Norway-Residential-Date')
OUTPUT_PATH = Path('/Users/alone/PyProjects/EV/S1_model/data-norway/cleaned_data.csv')

TARGET_LOCATIONS = ['OSL_S', 'TRO_R']
OVERLAP_START = '2018-12-21'
OVERLAP_END = '2020-01-31'

SOC_MIN = 0.15
SOC_MAX = 0.90
P_DIS_MAX = 3.5       # kW (暂不使用，保留 NaN)
V2G_RATIO = 0.5
MIN_DURATION_HOURS = 0.5   # 30 分钟
MIN_KWH_DELIVERED = 1.0    # 1 kWh


def read_csv(filepath: str) -> pd.DataFrame:
    """读取分号分隔、逗号小数的 CSV"""
    return pd.read_csv(filepath, sep=';', decimal=',', quotechar='"')


def main():
    print("=" * 60)
    print("Norway 数据预处理：OSL_S + TRO_R → S1_model 格式")
    print("=" * 60)

    # -------------------------------------------------------------------------
    # 1. 读取原始数据
    # -------------------------------------------------------------------------
    print("\n[1/9] 读取原始数据...")

    df1 = read_csv(str(BASE_PATH / 'Dataset1_charging_reports.csv'))
    df2 = read_csv(str(BASE_PATH / 'Dataset2_user_predictions.csv'))
    df3 = read_csv(str(BASE_PATH / 'Dataset3_session_predictions.csv'))

    print(f"  Dataset1: {len(df1)} 条")
    print(f"  Dataset2: {len(df2)} 条")
    print(f"  Dataset3: {len(df3)} 条")

    # -------------------------------------------------------------------------
    # 2. 筛选目标位置
    # -------------------------------------------------------------------------
    print(f"\n[2/9] 筛选位置: {TARGET_LOCATIONS}...")

    df = df1[df1['location'].isin(TARGET_LOCATIONS)].copy()
    n_osl = (df['location'] == 'OSL_S').sum()
    n_tro = (df['location'] == 'TRO_R').sum()
    print(f"  OSL_S: {n_osl} 条")
    print(f"  TRO_R: {n_tro} 条")
    print(f"  合计: {len(df)} 条")

    # -------------------------------------------------------------------------
    # 3. 时间范围过滤
    # -------------------------------------------------------------------------
    print(f"\n[3/9] 时间范围过滤: {OVERLAP_START} ~ {OVERLAP_END}...")

    df['plugin_time'] = pd.to_datetime(df['plugin_time'])
    df['plugout_time'] = pd.to_datetime(df['plugout_time'], errors='coerce')

    n_before = len(df)
    df = df[
        (df['plugin_time'] >= OVERLAP_START) &
        (df['plugin_time'] <= OVERLAP_END)
    ].copy()
    n_after = len(df)
    print(f"  {n_before} -> {n_after} (剔除 {n_before - n_after} 条)")

    # -------------------------------------------------------------------------
    # 4. 关联 Dataset2 (E_cap)
    # -------------------------------------------------------------------------
    print("\n[4/9] 关联用户预测数据 (E_cap)...")

    df2_clean = df2.dropna(subset=['battery_capacity', 'charging_power']).copy()
    user_cap = df2_clean.set_index('user_id')['battery_capacity'].to_dict()
    user_pch = df2_clean.set_index('user_id')['charging_power'].to_dict()

    n_missing_user = df['user_id'].isin(
        set(df['user_id']) - set(user_cap.keys())
    ).sum()
    print(f"  用户缺失 battery_capacity/charging_power: {n_missing_user} 条 (将被剔除)")

    df['E_cap'] = df['user_id'].map(user_cap)
    df['P_ch_max'] = df['user_id'].map(user_pch)

    # -------------------------------------------------------------------------
    # 5. 关联 Dataset3 (charging_time, SoC_start)
    # -------------------------------------------------------------------------
    print("\n[5/9] 关联会话预测数据 (charging_time, SoC_start)...")

    df3_clean = df3.dropna(subset=['charging_time']).copy()
    sess_charging = df3_clean.set_index('session_id')['charging_time'].to_dict()
    sess_soc = df3_clean.set_index('session_id')['SoC_start'].to_dict()

    n_missing_sess = ~df['session_id'].isin(sess_charging.keys())
    print(f"  会话缺失 charging_time: {n_missing_sess.sum()} 条 (将被剔除)")

    df['charging_time_h'] = df['session_id'].map(sess_charging)
    df['SoC_start_pct'] = df['session_id'].map(sess_soc)

    # -------------------------------------------------------------------------
    # 6. 缺失值过滤
    # -------------------------------------------------------------------------
    print("\n[6/9] 缺失值过滤...")

    n_before = len(df)

    # plugout_time 缺失
    df = df.dropna(subset=['plugout_time'])
    n_after_plugout = len(df)
    print(f"  plugout_time 缺失: 剔除 {n_before - n_after_plugout} 条")

    # charging_time 缺失
    df = df.dropna(subset=['charging_time_h'])
    n_after_charging = len(df)
    print(f"  charging_time 缺失: 剔除 {n_after_plugout - n_after_charging} 条")

    # E_cap / P_ch_max 缺失
    df = df.dropna(subset=['E_cap', 'P_ch_max'])
    n_after_ecap = len(df)
    print(f"  E_cap/P_ch_max 缺失: 剔除 {n_after_charging - n_after_ecap} 条")

    # SoC_start 缺失
    df = df.dropna(subset=['SoC_start_pct'])
    n_after_soc = len(df)
    print(f"  SoC_start 缺失: 剔除 {n_after_ecap - n_after_soc} 条")

    print(f"  缺失值过滤后: {n_before} -> {len(df)} (剔除 {n_before - len(df)} 条)")

    # -------------------------------------------------------------------------
    # 7. 字段映射与计算
    # -------------------------------------------------------------------------
    print("\n[7/9] 字段映射与计算...")

    # 时间字段
    df['connectionTime'] = df['plugin_time']
    df['disconnectTime'] = df['plugout_time']
    df['doneChargingTime'] = df['plugin_time'] + pd.to_timedelta(df['charging_time_h'], unit='h')

    # 能量
    df['kWhDelivered'] = df['energy_session'].astype(float)

    # SoC 参数
    df['SoC_init'] = df['SoC_start_pct'] / 100.0  # 百分比 -> 比例
    df['SoC_targ'] = df['SoC_init'] + df['kWhDelivered'] / df['E_cap']
    df['SoC_min'] = SOC_MIN
    df['SoC_max'] = SOC_MAX

    # SoC_targ > 1 处理: > 1.1 剔除，1~1.1 截断为 1
    n_soc_targ_gt1 = (df['SoC_targ'] > 1.0).sum()
    n_soc_targ_gt12 = (df['SoC_targ'] > 1.1).sum()
    print(f"  SoC_targ > 1: {n_soc_targ_gt1} 条")
    print(f"    > 1.1 剔除: {n_soc_targ_gt12} 条")
    print(f"    1~1.1 截断为 1: {n_soc_targ_gt1 - n_soc_targ_gt12} 条")
    df = df[df['SoC_targ'] <= 1.1].copy()
    df.loc[df['SoC_targ'] > 1.0, 'SoC_targ'] = 1.0

    # P_dis_max = P_ch_max (按用户精确赋值, 已在步骤 4 关联)
    df['P_dis_max'] = df['P_ch_max']

    # ev_type: 50% 随机分配
    np.random.seed(42)
    v2g_mask = np.random.random(len(df)) < V2G_RATIO
    df['ev_type'] = np.where(v2g_mask, 2, 1)

    # day_type: 0=周日, 1-6=周一~周六
    df['day_type'] = df['connectionTime'].dt.weekday.apply(
        lambda w: 0 if w == 6 else w + 1
    )

    # 可选列
    df['sessionID'] = df['session_id']
    df['user_id_out'] = df['user_id']
    df['stationID'] = df['location']

    # 停留时长
    df['duration_hours'] = (df['disconnectTime'] - df['connectionTime']).dt.total_seconds() / 3600

    # -------------------------------------------------------------------------
    # 8. 数据质量过滤
    # -------------------------------------------------------------------------
    print("\n[8/9] 数据质量过滤...")

    n_before = len(df)

    # 停留时间 < 30 分钟
    n_before_filter = len(df)
    df = df[df['duration_hours'] >= MIN_DURATION_HOURS].copy()
    n_after_duration = len(df)
    print(f"  停留 < {MIN_DURATION_HOURS}h: 剔除 {n_before_filter - n_after_duration} 条")

    # 充电量 < 1 kWh
    df = df[df['kWhDelivered'] >= MIN_KWH_DELIVERED].copy()
    n_after_kwh = len(df)
    print(f"  充电 < {MIN_KWH_DELIVERED}kWh: 剔除 {n_after_duration - n_after_kwh} 条")

    print(f"  最终: {n_before} -> {len(df)} (剔除 {n_before - len(df)} 条)")

    # -------------------------------------------------------------------------
    # 9. 输出
    # -------------------------------------------------------------------------
    print(f"\n[9/9] 保存清洗后的数据...")

    output_cols = [
        'connectionTime', 'disconnectTime', 'doneChargingTime',
        'kWhDelivered', 'E_cap', 'SoC_init', 'SoC_targ', 'SoC_min', 'SoC_max',
        'P_ch_max', 'P_dis_max', 'ev_type', 'day_type',
        'sessionID', 'user_id_out', 'stationID', 'duration_hours',
    ]

    df_out = df[output_cols].copy()
    df_out.rename(columns={'user_id_out': 'user_id'}, inplace=True)

    df_out.to_csv(OUTPUT_PATH, index=False)
    print(f"  输出文件: {OUTPUT_PATH}")
    print(f"  记录数: {len(df_out)}")

    # -------------------------------------------------------------------------
    # 统计摘要
    # -------------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("统计摘要")
    print("=" * 60)

    print(f"\n记录数: {len(df_out)}")
    print(f"时间范围: {df_out['connectionTime'].min()} ~ {df_out['connectionTime'].max()}")
    print(f"位置分布:")
    for loc in TARGET_LOCATIONS:
        n = (df_out['stationID'] == loc).sum()
        print(f"  {loc}: {n} ({n/len(df_out)*100:.1f}%)")

    print(f"\n停留时间:")
    print(f"  mean={df_out['duration_hours'].mean():.2f}h, median={df_out['duration_hours'].median():.2f}h")

    print(f"\n充电量:")
    print(f"  mean={df_out['kWhDelivered'].mean():.2f}kWh, median={df_out['kWhDelivered'].median():.2f}kWh")

    print(f"\nE_cap:")
    print(f"  mean={df_out['E_cap'].mean():.1f}kWh, median={df_out['E_cap'].median():.1f}kWh")

    print(f"\nSoC:")
    print(f"  SoC_init: mean={df_out['SoC_init'].mean():.2%}, median={df_out['SoC_init'].median():.2%}")
    print(f"  SoC_targ: mean={df_out['SoC_targ'].mean():.2%}, median={df_out['SoC_targ'].median():.2%}")

    print(f"\nev_type:")
    n_v2g = (df_out['ev_type'] == 2).sum()
    print(f"  Type II (V2G): {n_v2g}/{len(df_out)} ({n_v2g/len(df_out)*100:.0f}%)")

    print(f"\nday_type:")
    for dt_val in range(7):
        n = (df_out['day_type'] == dt_val).sum()
        label = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][dt_val]
        print(f"  {dt_val} ({label}): {n} ({n/len(df_out)*100:.1f}%)")

    print(f"\nP_ch_max (按用户赋值):")
    print(f"  mean={df_out['P_ch_max'].mean():.2f}kW, median={df_out['P_ch_max'].median():.2f}kW")
    print(f"  P25={df_out['P_ch_max'].quantile(0.25):.2f}kW, P75={df_out['P_ch_max'].quantile(0.75):.2f}kW")
    print(f"  P_dis_max = P_ch_max (相同)")

    print("\n" + "=" * 60)
    print("预处理完成!")
    print("=" * 60)


if __name__ == '__main__':
    main()
