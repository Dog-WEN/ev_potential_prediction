#!/usr/bin/env python3
"""Build S2 day-ahead supervised learning datasets.

This script implements P1 only: it validates the cleaned S1 aggregation table,
constructs daily sliding-window samples, writes raw-valued NPZ datasets, and
records metadata/report files for downstream P2/P3 modeling.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml


DEFAULT_CONFIG = Path("S2_pred/configs/dataset.yaml")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build S2 P1 supervised datasets")
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG),
        help=f"Dataset config path (default: {DEFAULT_CONFIG})",
    )
    return parser.parse_args()


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def resolve_path(root: Path, path_value: str) -> Path:
    path = Path(path_value).expanduser()
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def load_config(config_path: Path) -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def require_columns(df: pd.DataFrame, required: list[str]) -> None:
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")


def validate_input(
    df: pd.DataFrame,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    datetime_col = cfg["columns"]["datetime"]
    day_type_col = cfg["columns"]["day_type"]
    state_cols = cfg["columns"]["state"]
    target_cols = cfg["columns"]["targets"]
    required_cols = [datetime_col, day_type_col, *state_cols, *target_cols]
    require_columns(df, required_cols)

    if df[datetime_col].isna().any():
        raise ValueError("datetime column contains null values")

    if df[datetime_col].duplicated().any():
        dup_count = int(df[datetime_col].duplicated().sum())
        raise ValueError(f"datetime column contains {dup_count} duplicate rows")

    if not df[datetime_col].is_monotonic_increasing:
        raise ValueError("datetime column must be sorted ascending")

    dt_minutes = int(cfg["dataset"]["dt_minutes"])
    expected_delta = pd.Timedelta(minutes=dt_minutes)
    deltas = df[datetime_col].diff().dropna()
    bad_delta_count = int((deltas != expected_delta).sum())
    if bad_delta_count:
        examples = deltas[deltas != expected_delta].head(5).astype(str).tolist()
        raise ValueError(
            f"Expected all intervals to be {expected_delta}; "
            f"found {bad_delta_count} bad intervals, examples={examples}"
        )

    expected_rows = (
        int((df[datetime_col].iloc[-1] - df[datetime_col].iloc[0]) / expected_delta) + 1
    )
    if len(df) != expected_rows:
        raise ValueError(f"Expected {expected_rows} continuous rows, found {len(df)}")

    slots_per_day = int(cfg["dataset"]["slots_per_day"])
    per_day_counts = df.groupby(df[datetime_col].dt.date).size()
    bad_days = per_day_counts[per_day_counts != slots_per_day]
    if not bad_days.empty:
        raise ValueError(
            "Every natural day must contain "
            f"{slots_per_day} rows; bad days={bad_days.head(10).to_dict()}"
        )

    valid_day_types = set(int(v) for v in cfg["features"]["day_type_values"])
    actual_day_types = set(int(v) for v in df[day_type_col].unique())
    invalid_day_types = sorted(actual_day_types - valid_day_types)
    if invalid_day_types:
        raise ValueError(f"Invalid day_type values: {invalid_day_types}")

    numeric_cols = [day_type_col, *state_cols, *target_cols]
    for col in numeric_cols:
        if df[col].isna().any():
            raise ValueError(f"{col} contains null values")

    negative_cols = []
    for col in [*state_cols, *target_cols]:
        if (df[col] < -1e-9).any():
            negative_cols.append(col)
    if negative_cols:
        raise ValueError(f"Unexpected negative values in columns: {negative_cols}")

    expected = cfg["dataset"].get("expected", {})
    checks = {
        "rows": len(df),
        "days": int(per_day_counts.shape[0]),
        "first_datetime": df[datetime_col].iloc[0].strftime("%Y-%m-%d %H:%M:%S"),
        "last_datetime": df[datetime_col].iloc[-1].strftime("%Y-%m-%d %H:%M:%S"),
    }
    for key, actual in checks.items():
        if key in expected and expected[key] != actual:
            raise ValueError(f"Expected {key}={expected[key]}, got {actual}")

    return {
        **checks,
        "duplicate_timestamps": 0,
        "missing_timestamps": 0,
        "days_not_96": 0,
    }


def add_time_features(df: pd.DataFrame, cfg: dict[str, Any]) -> tuple[pd.DataFrame, list[str], list[str]]:
    datetime_col = cfg["columns"]["datetime"]
    day_type_col = cfg["columns"]["day_type"]
    target_cols = cfg["columns"]["targets"]
    state_cols = cfg["columns"]["state"]

    out = df.copy()
    slots_per_day = int(cfg["dataset"]["slots_per_day"])
    month_period = int(cfg["features"]["cyclic"]["month_period"])
    day_type_values = [int(v) for v in cfg["features"]["day_type_values"]]
    weekend_day_types = set(int(v) for v in cfg["features"]["weekend_day_types"])
    special_day_type = int(cfg["features"]["special_day_type"])

    slot = out[datetime_col].dt.hour * 4 + (out[datetime_col].dt.minute // 15)
    out["slot_sin"] = np.sin(2 * np.pi * slot / slots_per_day)
    out["slot_cos"] = np.cos(2 * np.pi * slot / slots_per_day)

    month_index = out[datetime_col].dt.month - 1
    out["month_sin"] = np.sin(2 * np.pi * month_index / month_period)
    out["month_cos"] = np.cos(2 * np.pi * month_index / month_period)

    day_type_int = out[day_type_col].astype(int)
    day_type_cols = []
    for value in day_type_values:
        col = f"day_type_{value}"
        out[col] = (day_type_int == value).astype(float)
        day_type_cols.append(col)

    one_hot_sum = out[day_type_cols].sum(axis=1)
    if not np.allclose(one_hot_sum.to_numpy(), 1.0):
        raise ValueError("day_type one-hot columns must sum to 1 for every row")

    out["is_weekend"] = day_type_int.isin(weekend_day_types).astype(float)
    out["is_special_day"] = (day_type_int == special_day_type).astype(float)

    calendar_features = [
        "slot_sin",
        "slot_cos",
        "month_sin",
        "month_cos",
        *day_type_cols,
        "is_weekend",
        "is_special_day",
    ]
    hist_features = [*target_cols, *state_cols, *calendar_features]
    future_features = calendar_features

    if len(hist_features) != 22:
        raise ValueError(f"Expected 22 historical features, got {len(hist_features)}")
    if len(future_features) != 14:
        raise ValueError(f"Expected 14 future features, got {len(future_features)}")

    leakage_cols = set(target_cols) | set(state_cols)
    leaked = sorted(leakage_cols & set(future_features))
    if leaked:
        raise ValueError(f"Future features contain leakage columns: {leaked}")

    return out, hist_features, future_features


def daily_matrices(
    df: pd.DataFrame,
    cfg: dict[str, Any],
    hist_features: list[str],
    future_features: list[str],
) -> tuple[list[pd.Timestamp], dict[str, list[np.ndarray]]]:
    datetime_col = cfg["columns"]["datetime"]
    target_cols = cfg["columns"]["targets"]
    slots_per_day = int(cfg["dataset"]["slots_per_day"])

    dates = []
    hist_daily = []
    future_daily = []
    target_daily = []

    for date_value, day_df in df.groupby(df[datetime_col].dt.normalize(), sort=True):
        if len(day_df) != slots_per_day:
            raise ValueError(f"{date_value.date()} has {len(day_df)} rows")
        dates.append(pd.Timestamp(date_value))
        hist_daily.append(day_df[hist_features].to_numpy(dtype=np.float32))
        future_daily.append(day_df[future_features].to_numpy(dtype=np.float32))
        target_daily.append(day_df[target_cols].to_numpy(dtype=np.float32))

    return dates, {
        "hist": hist_daily,
        "future": future_daily,
        "target": target_daily,
    }


def split_boundaries(n_days: int, cfg: dict[str, Any]) -> dict[str, int]:
    ratios = cfg["dataset"]["split_ratios"]
    train_days = int(n_days * float(ratios["train"]))
    val_days = int(n_days * float(ratios["val"]))
    test_days = n_days - train_days - val_days
    if min(train_days, val_days, test_days) <= 0:
        raise ValueError(
            f"Invalid split sizes: train={train_days}, val={val_days}, test={test_days}"
        )
    return {
        "train_end_idx": train_days,
        "val_end_idx": train_days + val_days,
        "n_days": n_days,
        "train_days": train_days,
        "val_days": val_days,
        "test_days": test_days,
    }


def build_window_dataset(
    dates: list[pd.Timestamp],
    matrices: dict[str, list[np.ndarray]],
    window_days: int,
    cfg: dict[str, Any],
    boundaries: dict[str, int],
) -> dict[str, Any]:
    slots_per_day = int(cfg["dataset"]["slots_per_day"])
    forecast_steps = int(cfg["dataset"]["forecast_steps"])
    stride_days = int(cfg["dataset"]["sample_stride_days"])
    target_count = len(cfg["columns"]["targets"])

    if forecast_steps != slots_per_day:
        raise ValueError("P1 expects forecast_steps to equal slots_per_day")
    if stride_days != 1:
        raise ValueError("P1 currently expects sample_stride_days=1")

    split_indices: dict[str, list[int]] = {"train": [], "val": [], "test": []}
    X_hist: list[np.ndarray] = []
    X_future: list[np.ndarray] = []
    y: list[np.ndarray] = []
    target_dates: list[str] = []
    target_day_indices: list[int] = []

    for target_idx in range(window_days, len(dates), stride_days):
        hist = np.concatenate(matrices["hist"][target_idx - window_days:target_idx], axis=0)
        future = matrices["future"][target_idx]
        target = matrices["target"][target_idx]

        expected_hist_shape = (window_days * slots_per_day, 22)
        if hist.shape != expected_hist_shape:
            raise ValueError(f"Bad hist shape for target_idx={target_idx}: {hist.shape}")
        if future.shape != (forecast_steps, 14):
            raise ValueError(f"Bad future shape for target_idx={target_idx}: {future.shape}")
        if target.shape != (forecast_steps, target_count):
            raise ValueError(f"Bad target shape for target_idx={target_idx}: {target.shape}")

        X_hist.append(hist)
        X_future.append(future)
        y.append(target)
        target_dates.append(dates[target_idx].strftime("%Y-%m-%d"))
        target_day_indices.append(target_idx)

        if target_idx < boundaries["train_end_idx"]:
            split_indices["train"].append(len(target_dates) - 1)
        elif target_idx < boundaries["val_end_idx"]:
            split_indices["val"].append(len(target_dates) - 1)
        else:
            split_indices["test"].append(len(target_dates) - 1)

    X_hist_arr = np.stack(X_hist).astype(np.float32)
    X_future_arr = np.stack(X_future).astype(np.float32)
    y_arr = np.stack(y).astype(np.float32)
    target_dates_arr = np.array(target_dates, dtype="U10")
    target_day_indices_arr = np.array(target_day_indices, dtype=np.int32)

    result: dict[str, Any] = {
        "target_dates_all": target_dates_arr,
        "target_day_indices_all": target_day_indices_arr,
        "samples_total": int(len(target_dates_arr)),
    }

    for split, indices in split_indices.items():
        idx = np.array(indices, dtype=np.int64)
        result[f"X_hist_{split}"] = X_hist_arr[idx]
        result[f"X_future_{split}"] = X_future_arr[idx]
        result[f"y_{split}"] = y_arr[idx]
        result[f"target_dates_{split}"] = target_dates_arr[idx]
        result[f"target_day_indices_{split}"] = target_day_indices_arr[idx]

    validate_sample_alignment(result, dates, window_days, slots_per_day)
    return result


def validate_sample_alignment(
    dataset: dict[str, Any],
    dates: list[pd.Timestamp],
    window_days: int,
    slots_per_day: int,
) -> None:
    for split in ["train", "val", "test"]:
        X_hist = dataset[f"X_hist_{split}"]
        X_future = dataset[f"X_future_{split}"]
        y = dataset[f"y_{split}"]
        target_indices = dataset[f"target_day_indices_{split}"]
        if X_hist.shape[1] != window_days * slots_per_day:
            raise ValueError(f"{split} history steps mismatch: {X_hist.shape}")
        if X_future.shape[1] != slots_per_day:
            raise ValueError(f"{split} future steps mismatch: {X_future.shape}")
        if y.shape[1] != slots_per_day:
            raise ValueError(f"{split} target steps mismatch: {y.shape}")

        for target_idx in target_indices:
            target_date = dates[int(target_idx)]
            hist_end_date = dates[int(target_idx) - 1]
            if target_date - hist_end_date != pd.Timedelta(days=1):
                raise ValueError(
                    "History window must end on the day before target date; "
                    f"got hist_end={hist_end_date}, target={target_date}"
                )


def flatten_stats(array: np.ndarray, names: list[str]) -> dict[str, dict[str, float]]:
    if array.size == 0:
        return {name: {"mean": math.nan, "std": math.nan, "safe_std": math.nan} for name in names}
    flat = array.reshape(-1, array.shape[-1])
    means = flat.mean(axis=0)
    stds = flat.std(axis=0)
    return {
        name: {
            "mean": float(means[i]),
            "std": float(stds[i]),
            "safe_std": float(stds[i] if stds[i] > 1e-12 else 1.0),
        }
        for i, name in enumerate(names)
    }


def channel_stats(df: pd.DataFrame, target_cols: list[str]) -> dict[str, dict[str, float]]:
    stats = {}
    n = len(df)
    for col in target_cols:
        values = df[col].to_numpy(dtype=float)
        stats[col] = {
            "min": float(np.min(values)),
            "max": float(np.max(values)),
            "mean": float(np.mean(values)),
            "std": float(np.std(values)),
            "nonzero_ratio": float(np.count_nonzero(np.abs(values) > 1e-9) / n),
        }
    return stats


def date_range(values: np.ndarray) -> dict[str, str | None]:
    if len(values) == 0:
        return {"start": None, "end": None}
    return {"start": str(values[0]), "end": str(values[-1])}


def shape_list(array: np.ndarray) -> list[int]:
    return [int(x) for x in array.shape]


def write_npz(
    output_path: Path,
    dataset: dict[str, Any],
    hist_features: list[str],
    future_features: list[str],
    target_cols: list[str],
) -> None:
    payload = {
        key: value
        for key, value in dataset.items()
        if key.endswith(("_train", "_val", "_test")) or key.endswith("_all")
    }
    payload["feature_names_hist"] = np.array(hist_features, dtype="U32")
    payload["feature_names_future"] = np.array(future_features, dtype="U32")
    payload["target_names"] = np.array(target_cols, dtype="U32")
    np.savez_compressed(output_path, **payload)


def make_metadata(
    cfg: dict[str, Any],
    source_info: dict[str, Any],
    dataset: dict[str, Any],
    window_days: int,
    hist_features: list[str],
    future_features: list[str],
    target_cols: list[str],
    full_target_stats: dict[str, dict[str, float]],
) -> dict[str, Any]:
    metadata = {
        "version": "P1",
        "source": source_info,
        "window_days": window_days,
        "history_steps": window_days * int(cfg["dataset"]["slots_per_day"]),
        "forecast_steps": int(cfg["dataset"]["forecast_steps"]),
        "feature_names_hist": hist_features,
        "feature_names_future": future_features,
        "target_names": target_cols,
        "split": {},
        "shapes": {},
        "target_stats_full": full_target_stats,
        "train_scaler_stats": {
            "hist": flatten_stats(dataset["X_hist_train"], hist_features),
            "future": flatten_stats(dataset["X_future_train"], future_features),
            "target": flatten_stats(dataset["y_train"], target_cols),
        },
    }

    for split in ["train", "val", "test"]:
        metadata["split"][split] = {
            "samples": int(dataset[f"y_{split}"].shape[0]),
            "target_date_range": date_range(dataset[f"target_dates_{split}"]),
        }
        metadata["shapes"][split] = {
            "X_hist": shape_list(dataset[f"X_hist_{split}"]),
            "X_future": shape_list(dataset[f"X_future_{split}"]),
            "y": shape_list(dataset[f"y_{split}"]),
        }
    return metadata


def write_json(path: Path, data: dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def report_table(rows: list[list[Any]]) -> str:
    if not rows:
        return ""
    header = rows[0]
    sep = ["---"] * len(header)
    lines = [
        "| " + " | ".join(str(x) for x in header) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    for row in rows[1:]:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def write_report(
    report_path: Path,
    cfg: dict[str, Any],
    source_info: dict[str, Any],
    metadata_by_window: dict[int, dict[str, Any]],
    target_stats: dict[str, dict[str, float]],
) -> None:
    lines = [
        "# P1 监督学习样本构造报告",
        "",
        "## 1. 输入数据",
        "",
        report_table([
            ["项目", "结果"],
            ["输入文件", cfg["paths"]["input_csv"]],
            ["行数", source_info["rows"]],
            ["自然日数量", source_info["days"]],
            ["时间范围", f"{source_info['first_datetime']} 至 {source_info['last_datetime']}"],
            ["重复时间戳", source_info["duplicate_timestamps"]],
            ["缺失时间戳", source_info["missing_timestamps"]],
            ["非 96 点自然日", source_info["days_not_96"]],
        ]),
        "",
        "## 2. 样本文件",
        "",
    ]

    sample_rows = [["窗口", "样本总数", "训练", "验证", "测试", "X_hist", "X_future", "y"]]
    for window_days, metadata in metadata_by_window.items():
        sample_rows.append([
            f"{window_days} 天",
            sum(metadata["split"][s]["samples"] for s in ["train", "val", "test"]),
            metadata["split"]["train"]["samples"],
            metadata["split"]["val"]["samples"],
            metadata["split"]["test"]["samples"],
            metadata["shapes"]["train"]["X_hist"],
            metadata["shapes"]["train"]["X_future"],
            metadata["shapes"]["train"]["y"],
        ])
    lines.extend([report_table(sample_rows), ""])

    split_rows = [["窗口", "集合", "样本数", "目标日期范围"]]
    for window_days, metadata in metadata_by_window.items():
        for split in ["train", "val", "test"]:
            dr = metadata["split"][split]["target_date_range"]
            split_rows.append([
                f"{window_days} 天",
                split,
                metadata["split"][split]["samples"],
                f"{dr['start']} 至 {dr['end']}",
            ])
    lines.extend(["## 3. 切分日期", "", report_table(split_rows), ""])

    first_metadata = next(iter(metadata_by_window.values()))
    lines.extend([
        "## 4. 特征与目标",
        "",
        f"- 历史特征（{len(first_metadata['feature_names_hist'])} 维）："
        f"`{', '.join(first_metadata['feature_names_hist'])}`",
        f"- 未来已知特征（{len(first_metadata['feature_names_future'])} 维）："
        f"`{', '.join(first_metadata['feature_names_future'])}`",
        f"- 预测目标（{len(first_metadata['target_names'])} 维）："
        f"`{', '.join(first_metadata['target_names'])}`",
        "",
    ])

    target_rows = [["目标", "最小值", "最大值", "均值", "标准差", "非零比例"]]
    for target, stats in target_stats.items():
        target_rows.append([
            target,
            f"{stats['min']:.3f}",
            f"{stats['max']:.3f}",
            f"{stats['mean']:.3f}",
            f"{stats['std']:.3f}",
            f"{stats['nonzero_ratio']:.3%}",
        ])
    lines.extend(["## 5. 目标通道统计", "", report_table(target_rows), ""])

    lines.extend([
        "## 6. 校验结论",
        "",
        "- 时间戳唯一且完整连续，全部为 15 min 间隔。",
        "- 每个自然日均为 96 个点。",
        "- `day_type` 只包含 `0..7`，one-hot 后每行和为 1。",
        "- `X_future` 仅包含预测日前可知日历特征，不包含未来 `baseline`、`active_evs` 或预测目标。",
        "- 所有样本均满足历史窗口结束于目标日前一天，预测窗口从目标日 `00:00` 开始。",
        "- 输出数据保留原始数值；训练集均值和标准差已写入 metadata。",
        "",
    ])

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> None:
    args = parse_args()
    root = repo_root()
    config_path = resolve_path(root, args.config)
    cfg = load_config(config_path)

    input_path = resolve_path(root, cfg["paths"]["input_csv"])
    output_dir = resolve_path(root, cfg["paths"]["output_dir"])
    report_path = resolve_path(root, cfg["paths"]["report_path"])
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    datetime_col = cfg["columns"]["datetime"]
    target_cols = cfg["columns"]["targets"]

    df = pd.read_csv(input_path)
    df[datetime_col] = pd.to_datetime(df[datetime_col])
    df = df.sort_values(datetime_col).reset_index(drop=True)

    numeric_cols = [
        cfg["columns"]["day_type"],
        *cfg["columns"]["state"],
        *target_cols,
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="raise")

    source_info = validate_input(df, cfg)
    feature_df, hist_features, future_features = add_time_features(df, cfg)
    dates, matrices = daily_matrices(feature_df, cfg, hist_features, future_features)
    boundaries = split_boundaries(len(dates), cfg)
    target_stats = channel_stats(feature_df, target_cols)

    metadata_by_window: dict[int, dict[str, Any]] = {}
    for window_days in cfg["dataset"]["history_windows_days"]:
        window_days = int(window_days)
        dataset = build_window_dataset(dates, matrices, window_days, cfg, boundaries)

        output_path = output_dir / f"supervised_day_ahead_w{window_days}.npz"
        metadata_path = output_dir / f"supervised_day_ahead_w{window_days}_metadata.json"
        write_npz(output_path, dataset, hist_features, future_features, target_cols)

        metadata = make_metadata(
            cfg,
            source_info,
            dataset,
            window_days,
            hist_features,
            future_features,
            target_cols,
            target_stats,
        )
        metadata["output_npz"] = str(output_path.relative_to(root))
        write_json(metadata_path, metadata)
        metadata_by_window[window_days] = metadata

    write_report(report_path, cfg, source_info, metadata_by_window, target_stats)

    print(f"P1 dataset build complete. Report: {report_path}")
    for window_days, metadata in metadata_by_window.items():
        split = metadata["split"]
        print(
            f"  w{window_days}: "
            f"train={split['train']['samples']}, "
            f"val={split['val']['samples']}, "
            f"test={split['test']['samples']}"
        )


if __name__ == "__main__":
    main()
