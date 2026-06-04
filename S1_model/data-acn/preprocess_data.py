#!/usr/bin/env python3
"""
ACN-Data 数据清洗脚本

功能:
1. 读取原始数据 ACN-Data/jpl_1810_2004.csv
2. 修正时区转换 (GMT -> America/Los_Angeles)
3. 推断EV模型参数 (P_ch_max, SoC_init等)
4. 过滤无效数据
5. 输出清洗后的数据 cleaned_data.csv

作者: Claude
日期: 2026-04-20
"""

import pandas as pd
import numpy as np
from datetime import datetime, date

# =============================================================================
# 配置参数
# =============================================================================

# 输入输出路径
INPUT_PATH = '/Users/alone/PyProjects/EV/ACN-Data/jpl_1810_2004.csv'
OUTPUT_PATH = '/Users/alone/PyProjects/EV/S1_model/data-acn/cleaned_data.csv'

# 模型参数配置
SOC_TARG = 0.90            # 目标SOC
SOC_MIN = 0.10             # SOC下限
SOC_MAX = 0.90             # SOC上限
E_CAP_SMALL = 40.0         # 小电池容量 (kWh)
E_CAP_LARGE = 60.0         # 大电池容量 (kWh)
P_DIS_MAX = 3.3            # V2G放电功率 (kW)
V2G_RATIO = 0.5            # V2G用户比例
TARGET_TIMEZONE = 'America/Los_Angeles'  # 太平洋时区

# 充电功率分档阈值
P_CH_LOW = 3.3             # 低功率档 (kW)
P_CH_HIGH = 6.6            # 高功率档 (kW)
P_CH_THRESHOLD = 3.3       # 分档阈值 (kW)

# 数据过滤阈值
MIN_DURATION_HOURS = 0.5   # 最小停留时间 (30分钟)
MIN_KWH_DELIVERED = 1.0    # 最小充电量 (1kWh)
COVID_CUTOFF = '2020-03-13'  # COVID封锁起始日期，该日期及之后的数据剔除

# JPL 节假日日历（session数 < 10 的日期）
# day_type: 0=周日, 1-6=周一~周六, 7=节假日
JPL_HOLIDAYS = {
    # 2018
    date(2018, 11, 22), date(2018, 11, 23),  # Thanksgiving
    date(2018, 12, 24), date(2018, 12, 25), date(2018, 12, 26),
    date(2018, 12, 27), date(2018, 12, 28), date(2018, 12, 31),  # Winter Break
    # 2019
    date(2019, 1, 1),   # New Year
    date(2019, 1, 21),  # MLK Day
    date(2019, 2, 18),  # Presidents Day
    date(2019, 5, 27),  # Memorial Day
    date(2019, 7, 4), date(2019, 7, 5),  # Independence Day
    date(2019, 9, 2),   # Labor Day
    date(2019, 11, 28), date(2019, 11, 29),  # Thanksgiving
    date(2019, 12, 23), date(2019, 12, 24), date(2019, 12, 25),
    date(2019, 12, 26), date(2019, 12, 27), date(2019, 12, 30), 
    date(2019, 12, 31),  # Winter Break
    # 2020
    date(2020, 1, 1),   # New Year
    date(2020, 1, 20),  # MLK Day
    date(2020, 2, 17),  # Presidents Day
}


# =============================================================================
# 主函数
# =============================================================================

def main():
    print("=" * 60)
    print("ACN-Data 数据清洗")
    print("=" * 60)

    # -------------------------------------------------------------------------
    # 1. 读取原始数据
    # -------------------------------------------------------------------------
    print("\n[1/7] 读取原始数据...")
    df = pd.read_csv(INPUT_PATH)
    print(f"  原始记录数: {len(df)}")

    # -------------------------------------------------------------------------
    # 2. 时区转换
    # -------------------------------------------------------------------------
    print(f"\n[2/7] 时区转换 (GMT -> {TARGET_TIMEZONE})...")

    df['connectionTime'] = pd.to_datetime(df['connectionTime'], utc=True)
    df['disconnectTime'] = pd.to_datetime(df['disconnectTime'], utc=True)
    df['doneChargingTime'] = pd.to_datetime(df['doneChargingTime'], errors='coerce', utc=True)

    for col in ['connectionTime', 'disconnectTime', 'doneChargingTime']:
        df[f'{col}_local'] = df[col].dt.tz_convert(TARGET_TIMEZONE).dt.tz_localize(None)

    print(f"  GMT时间示例: {df['connectionTime'].iloc[0]}")
    print(f"  本地时间示例: {df['connectionTime_local'].iloc[0]}")

    # -------------------------------------------------------------------------
    # 3. 计算停留时间
    # -------------------------------------------------------------------------
    print("\n[3/7] 计算停留时间...")
    df['duration_hours'] = (df['disconnectTime_local'] - df['connectionTime_local']).dt.total_seconds() / 3600

    # -------------------------------------------------------------------------
    # 4. 数据过滤
    # -------------------------------------------------------------------------
    print(f"\n[4/7] 数据过滤...")

    df_filtered = df[
        (df['duration_hours'] >= MIN_DURATION_HOURS) &
        (df['kWhDelivered'] >= MIN_KWH_DELIVERED)
    ].copy()
    print(f"  停留>={MIN_DURATION_HOURS}h & 充电>={MIN_KWH_DELIVERED}kWh: {len(df)} -> {len(df_filtered)}")

    # 剔除COVID封锁期间数据
    df_filtered = df_filtered[df_filtered['connectionTime_local'] < COVID_CUTOFF].copy()
    print(f"  剔除COVID数据 (>={COVID_CUTOFF}): {len(df_filtered)} -> {len(df_filtered)}")

    print(f"  最终: {len(df_filtered)} ({len(df_filtered)/len(df)*100:.1f}%)")

    # -------------------------------------------------------------------------
    # 5. 推断模型参数
    # -------------------------------------------------------------------------
    print("\n[5/7] 推断EV模型参数...")

    # 5.1 P_ch_max: 基于实际充电功率分档
    print("  - 计算 P_ch_max...")
    charge_hours = (df_filtered['doneChargingTime_local'] - df_filtered['connectionTime_local']).dt.total_seconds() / 3600
    p_actual = df_filtered['kWhDelivered'] / charge_hours

    # 无法计算充电时长的记录（doneChargingTime缺失）默认为低功率
    no_charge_time = charge_hours.isna() | (charge_hours <= 0)
    n_no_charge_time = no_charge_time.sum()
    print(f"    doneChargingTime 缺失或无效: {n_no_charge_time} 条，默认设为 {P_CH_LOW} kW")

    df_filtered['P_ch_max'] = np.where(
        no_charge_time,
        P_CH_LOW,
        np.where(p_actual < P_CH_THRESHOLD, P_CH_LOW, P_CH_HIGH)
    )

    n_low = (df_filtered['P_ch_max'] == P_CH_LOW).sum()
    n_high = (df_filtered['P_ch_max'] == P_CH_HIGH).sum()
    print(f"    P_ch_max 分布: {P_CH_LOW}kW={n_low} ({n_low/len(df_filtered)*100:.1f}%), "
          f"{P_CH_HIGH}kW={n_high} ({n_high/len(df_filtered)*100:.1f}%)")

    # 5.2 P_dis_max
    df_filtered['P_dis_max'] = P_DIS_MAX

    # 5.3 E_cap: 默认40kWh，kWhDelivered>40则60kWh，>60则标记为错误
    print("  - 推断 E_cap...")
    n_error_kwh = (df_filtered['kWhDelivered'] > E_CAP_LARGE).sum()
    print(f"    kWhDelivered > {E_CAP_LARGE} kWh 的错误记录: {n_error_kwh} 条")

    df_filtered['E_cap'] = np.where(df_filtered['kWhDelivered'] > E_CAP_LARGE, np.nan,
                            np.where(df_filtered['kWhDelivered'] > E_CAP_SMALL, E_CAP_LARGE, E_CAP_SMALL))

    # 剔除错误记录
    n_before_error = len(df_filtered)
    df_filtered = df_filtered.dropna(subset=['E_cap']).copy()
    n_after_error = len(df_filtered)
    if n_before_error > n_after_error:
        print(f"    剔除错误记录: {n_before_error} -> {n_after_error} (剔除{n_before_error - n_after_error}条)")

    n_40 = (df_filtered['E_cap'] == E_CAP_SMALL).sum()
    n_60 = (df_filtered['E_cap'] == E_CAP_LARGE).sum()
    print(f"    E_cap 分布: {E_CAP_SMALL}kWh={n_40} ({n_40/len(df_filtered)*100:.1f}%), "
          f"{E_CAP_LARGE}kWh={n_60} ({n_60/len(df_filtered)*100:.1f}%)")

    # 5.4 ev_type: 按比例随机分配（在E_cap剔除错误记录之后，确保种子对应最终数据集）
    np.random.seed(42)
    n_samples = len(df_filtered)
    v2g_mask = np.random.random(n_samples) < V2G_RATIO
    df_filtered['ev_type'] = np.where(v2g_mask, 2, 1)
    n_v2g = v2g_mask.sum()
    print(f"    V2G用户: {n_v2g}/{n_samples} ({V2G_RATIO*100:.0f}%)")

    # 5.5 SoC 参数
    print("  - 推断 SoC 参数...")
    df_filtered['SoC_targ'] = SOC_TARG
    df_filtered['SoC_min'] = SOC_MIN
    df_filtered['SoC_max'] = SOC_MAX

    # SoC_init = 1 - kWhDelivered / E_cap（充电前的SOC）
    df_filtered['SoC_init'] = 1.0 - df_filtered['kWhDelivered'] / df_filtered['E_cap']
    df_filtered['SoC_init'] = df_filtered['SoC_init'].clip(lower=SOC_MIN, upper=SOC_MAX).round(2)
    df_filtered['kWhDelivered'] = df_filtered['kWhDelivered'].round(2)

    print(f"    SoC_init: mean={df_filtered['SoC_init'].mean():.2%}, median={df_filtered['SoC_init'].median():.2%}")
    print(f"    SoC_targ: {SOC_TARG:.0%} (固定)")

    # 5.6 day_type: 0=周日, 1-6=周一~周六, 7=节假日
    print("  - 计算 day_type...")
    df_filtered['day_type'] = df_filtered['connectionTime_local'].dt.weekday.apply(
        lambda w: 0 if w == 6 else w + 1  # 6(Sun)->0, 0(Mon)->1, ..., 5(Sat)->6
    )
    holiday_mask = df_filtered['connectionTime_local'].dt.date.isin(JPL_HOLIDAYS)
    df_filtered.loc[holiday_mask, 'day_type'] = 7
    for dt_val in range(8):
        n = (df_filtered['day_type'] == dt_val).sum()
        label = ['周日','周一','周二','周三','周四','周五','周六','节假日'][dt_val]
        print(f"    day_type={dt_val} ({label}): {n} sessions")

    # 5.7 其他字段
    df_filtered['user_id'] = df_filtered['userID'].fillna(-1).astype(str)

    # -------------------------------------------------------------------------
    # 6. 保存清洗后的数据
    # -------------------------------------------------------------------------
    print(f"\n[6/7] 保存清洗后的数据...")

    output_cols = [
        # 规范必需列
        'connectionTime_local', 'disconnectTime_local', 'doneChargingTime_local',
        'kWhDelivered', 'E_cap', 'SoC_init', 'SoC_targ', 'SoC_min', 'SoC_max',
        'P_ch_max', 'P_dis_max', 'ev_type', 'day_type',
        # 规范可选列
        'sessionID', 'user_id', 'spaceID', 'stationID',
        # 辅助列
        'duration_hours',
    ]

    df_output = df_filtered[output_cols].copy()

    # 重命名时间字段
    df_output.rename(columns={
        'connectionTime_local': 'connectionTime',
        'disconnectTime_local': 'disconnectTime',
        'doneChargingTime_local': 'doneChargingTime',
    }, inplace=True)

    df_output.to_csv(OUTPUT_PATH, index=False)
    print(f"  输出文件: {OUTPUT_PATH}")
    print(f"  记录数: {len(df_output)}")

    # -------------------------------------------------------------------------
    # 7. 统计摘要
    # -------------------------------------------------------------------------
    print("\n[7/7] 数据摘要")
    print("=" * 60)

    print(f"\n时间分布:")
    print(f"  停留时间: mean={df_output['duration_hours'].mean():.2f}h, median={df_output['duration_hours'].median():.2f}h")

    print(f"\n功率分布 (kW):")
    print(f"  P_ch_max: {P_CH_LOW}kW={n_low}, {P_CH_HIGH}kW={n_high}")
    print(f"  P_dis_max: {P_DIS_MAX} (统一)")

    print(f"\n电池容量 (kWh):")
    print(f"  E_cap={E_CAP_SMALL}: {n_40} ({n_40/len(df_output)*100:.1f}%)")
    print(f"  E_cap={E_CAP_LARGE}: {n_60} ({n_60/len(df_output)*100:.1f}%)")

    print(f"\nSOC分布:")
    print(f"  SoC_init: mean={df_output['SoC_init'].mean():.2%}, median={df_output['SoC_init'].median():.2%}")
    print(f"  SoC_targ: {SOC_TARG:.0%} (固定)")

    print(f"\n用户类型:")
    n_v2g_out = (df_output['ev_type'] == 2).sum()
    print(f"  Type II (V2G): {n_v2g_out}/{len(df_output)} ({n_v2g_out/len(df_output)*100:.0f}%)")

    print(f"\n错误记录:")
    print(f"  kWhDelivered > {E_CAP_LARGE} kWh: {n_error_kwh} 条 (已剔除)")
    print(f"  doneChargingTime 缺失: {n_no_charge_time} 条 (默认 {P_CH_LOW} kW)")

    print("\n" + "=" * 60)
    print("数据清洗完成!")
    print("=" * 60)


if __name__ == '__main__':
    main()
