from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from src.metrics import (
    LOAD_DEAD_BAND,
    absolute_asymmetry,
    change_threshold,
    combine_concerns,
    concern_values,
    joint_angle,
    movement_quality_score,
    readiness_result,
    rolling_robust_z,
    signed_asymmetry,
)


def test_joint_angle_returns_ninety_degrees() -> None:
    angle = joint_angle((1, 0), (0, 0), (0, 1))
    assert math.isclose(angle, 90.0, abs_tol=1e-9)


def test_absolute_asymmetry_is_scale_normalized() -> None:
    assert math.isclose(absolute_asymmetry(90, 100), 10.0, abs_tol=1e-9)
    assert math.isclose(absolute_asymmetry(100, 90), 10.0, abs_tol=1e-9)
    assert signed_asymmetry(90, 100) > 0 > signed_asymmetry(100, 90)


def test_rolling_robust_z_uses_prior_history_only() -> None:
    series = pd.Series([10.0] * 10 + [30.0])
    z = rolling_robust_z(series, window=10, min_periods=5)
    assert z.iloc[:5].isna().all()
    assert z.iloc[-1] > 5.0


def test_rolling_robust_z_never_uses_later_values() -> None:
    series = pd.Series(np.random.default_rng(0).normal(10, 2, 60))
    changed = series.copy()
    changed.iloc[40:] += 100
    pd.testing.assert_series_equal(rolling_robust_z(series).iloc[:40], rolling_robust_z(changed).iloc[:40])


def test_concerns_are_one_sided_and_capped() -> None:
    row = {"sleep_z": 2.0, "fatigue_z": 9.0, "soreness_z": -1.0, "cmj_z": -2.0, "rsi_z": np.nan, "load_z": 1.5}
    concerns = concern_values(row, z_cap=6.0)
    assert concerns["sleep"] == 0.0  # more sleep is not a concern
    assert concerns["fatigue"] == 6.0
    assert concerns["soreness"] == 0.0
    assert concerns["cmj"] == 2.0
    assert "rsi" not in concerns  # not measured is different from "fine"
    assert concerns["load"] == pytest.approx(1.5 - LOAD_DEAD_BAND)


def test_combining_methods() -> None:
    concerns = {"a": 2.0, "b": 2.0}
    weights = {"a": 0.5, "b": 0.5}
    assert combine_concerns(concerns, weights, "weighted_mean") == pytest.approx(2.0)
    assert combine_concerns(concerns, weights, "combined_z") == pytest.approx(2.0 * math.sqrt(2))
    with pytest.raises(ValueError, match="Unknown scoring method"):
        combine_concerns(concerns, weights, "magic")


def test_change_threshold_is_a_prediction_interval() -> None:
    prior = [10.0, 11.0, 9.0, 10.0]
    result = change_threshold(prior, measurement_error=0.0, level=0.90)
    expected = 2.353363 * np.std(prior, ddof=1) * math.sqrt(1 + 1 / 4)
    assert result.baseline_mean == pytest.approx(10.0)
    assert result.threshold == pytest.approx(expected, rel=1e-5)


def test_change_threshold_never_drops_below_measurement_error() -> None:
    flat = change_threshold([10.0, 10.0, 10.0], measurement_error=0.5)
    assert flat.threshold > 0.5
    assert math.isnan(change_threshold([10.0], measurement_error=0.5).threshold)


def test_readiness_result_is_explainable_and_bounded() -> None:
    result = readiness_result(
        {"sleep_z": -2.0, "fatigue_z": 1.5, "soreness_z": 0.2, "cmj_z": -2.5, "rsi_z": -1.0, "load_z": 1.8}
    )
    assert 0.0 <= result.score <= 100.0
    assert result.status in {"Monitor", "Discuss"}
    assert "baseline" in result.top_factor.lower()


def test_readiness_with_nothing_measured_is_normal() -> None:
    result = readiness_result({})
    assert (result.score, result.status, result.top_factor) == (100.0, "Normal", "No material deviation")


def test_movement_quality_score_penalizes_worse_pattern() -> None:
    strong = movement_quality_score(100, 102, 8, 0.95)
    weak = movement_quality_score(80, 105, 28, 0.55)
    assert 0 <= weak < strong <= 100
