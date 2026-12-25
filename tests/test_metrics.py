from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.metrics import (
    absolute_asymmetry,
    joint_angle,
    movement_quality_score,
    readiness_result,
    rolling_robust_z,
)


def test_joint_angle_returns_ninety_degrees() -> None:
    angle = joint_angle((1, 0), (0, 0), (0, 1))
    assert math.isclose(angle, 90.0, abs_tol=1e-9)


def test_absolute_asymmetry_is_scale_normalized() -> None:
    assert math.isclose(absolute_asymmetry(90, 100), 10.0, abs_tol=1e-9)
    assert math.isclose(absolute_asymmetry(100, 90), 10.0, abs_tol=1e-9)


def test_rolling_robust_z_uses_prior_history_only() -> None:
    series = pd.Series([10.0] * 10 + [30.0])
    z = rolling_robust_z(series, window=10, min_periods=5)
    assert z.iloc[:5].isna().all()
    assert z.iloc[-1] > 5.0


def test_readiness_result_is_explainable_and_bounded() -> None:
    result = readiness_result(
        {
            "sleep_z": -2.0,
            "fatigue_z": 1.5,
            "soreness_z": 0.2,
            "cmj_z": -2.5,
            "rsi_z": -1.0,
            "load_z": 1.8,
        }
    )
    assert 0.0 <= result.score <= 100.0
    assert result.status in {"Monitor", "Discuss"}
    assert "baseline" in result.top_factor.lower()


def test_movement_quality_score_penalizes_worse_pattern() -> None:
    strong = movement_quality_score(100, 102, 8, 0.95)
    weak = movement_quality_score(80, 105, 28, 0.55)
    assert 0 <= weak < strong <= 100
