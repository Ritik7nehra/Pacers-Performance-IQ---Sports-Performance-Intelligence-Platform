from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import t as student_t

DEFAULT_WEIGHTS: dict[str, float] = {
    "sleep": 0.15,
    "fatigue": 0.15,
    "soreness": 0.15,
    "cmj": 0.25,
    "rsi": 0.15,
    "load": 0.15,
}

FACTOR_LABELS: dict[str, str] = {
    "sleep": "Sleep below personal baseline",
    "fatigue": "Fatigue above personal baseline",
    "soreness": "Soreness above personal baseline",
    "cmj": "CMJ height below personal baseline",
    "rsi": "RSI-mod below personal baseline",
    "load": "External load above personal baseline",
}


@dataclass(frozen=True)
class ReadinessResult:
    score: float
    status: str
    top_factor: str
    weighted_penalty: float


def rolling_robust_z(
    series: pd.Series,
    window: int = 28,
    min_periods: int = 10,
) -> pd.Series:
    """Calculate leakage-safe robust z-scores from prior observations only.

    The current observation is never included in its own baseline. Median and
    median absolute deviation (MAD) are used first; sample standard deviation
    is a fallback when the recent MAD is effectively zero.
    """
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    output = np.full(values.shape, np.nan, dtype=float)

    for i, value in enumerate(values):
        if not np.isfinite(value):
            continue
        history = values[max(0, i - window) : i]
        history = history[np.isfinite(history)]
        if history.size < min_periods:
            continue

        center = float(np.median(history))
        mad = float(np.median(np.abs(history - center)))
        scale = 1.4826 * mad
        if not np.isfinite(scale) or scale < 1e-8:
            scale = float(np.std(history, ddof=1)) if history.size > 1 else 0.0
        if not np.isfinite(scale) or scale < 1e-8:
            if np.isclose(value, center, atol=1e-12):
                output[i] = 0.0
            else:
                # A perfectly flat baseline contains no estimated variation.
                # Return a finite, clearly extreme signal rather than hiding
                # the change or emitting infinity.
                output[i] = float(np.sign(value - center) * 10.0)
        else:
            output[i] = (value - center) / scale

    return pd.Series(output, index=series.index, dtype=float)


def joint_angle(a: Sequence[float], b: Sequence[float], c: Sequence[float]) -> float:
    """Return angle ABC in degrees for 2D or 3D coordinates."""
    a_arr = np.asarray(a, dtype=float)
    b_arr = np.asarray(b, dtype=float)
    c_arr = np.asarray(c, dtype=float)
    ba = a_arr - b_arr
    bc = c_arr - b_arr
    denominator = np.linalg.norm(ba) * np.linalg.norm(bc)
    if denominator <= 1e-12:
        return float("nan")
    cosine = float(np.clip(np.dot(ba, bc) / denominator, -1.0, 1.0))
    return float(np.degrees(np.arccos(cosine)))


def vector_angle_from_vertical(vector: Sequence[float]) -> float:
    """Absolute angle in degrees between a 2D vector and image vertical."""
    vector_arr = np.asarray(vector, dtype=float)
    if vector_arr.shape[0] < 2 or np.linalg.norm(vector_arr[:2]) <= 1e-12:
        return float("nan")
    vertical = np.array([0.0, -1.0])
    vec = vector_arr[:2]
    cosine = float(np.clip(np.dot(vec, vertical) / np.linalg.norm(vec), -1.0, 1.0))
    angle = float(np.degrees(np.arccos(cosine)))
    return min(angle, 180.0 - angle)


def absolute_asymmetry(left: float, right: float) -> float:
    """Absolute inter-limb difference as a percentage of the larger magnitude."""
    denominator = max(abs(float(left)), abs(float(right)), 1e-12)
    return float(abs(float(left) - float(right)) / denominator * 100.0)


def signed_asymmetry(left: float, right: float) -> float:
    """Signed inter-limb difference; positive values indicate right > left."""
    denominator = max(abs(float(left)), abs(float(right)), 1e-12)
    return float((float(right) - float(left)) / denominator * 100.0)


def movement_quality_score(
    knee_flexion_left_deg: float,
    knee_flexion_right_deg: float,
    trunk_lean_deg: float,
    knee_separation_ratio: float,
) -> float:
    """Transparent non-clinical screening score for demonstration purposes.

    This is intentionally a simple, auditable heuristic. It is not a medical
    diagnosis, injury-risk probability, or substitute for 3D motion capture.
    """
    mean_knee = float(np.nanmean([knee_flexion_left_deg, knee_flexion_right_deg]))
    asymmetry = absolute_asymmetry(knee_flexion_left_deg, knee_flexion_right_deg)

    penalty = 0.0
    penalty += max(0.0, asymmetry - 5.0) * 1.2
    penalty += max(0.0, float(trunk_lean_deg) - 15.0) * 0.8
    penalty += max(0.0, 0.80 - float(knee_separation_ratio)) * 60.0
    penalty += max(0.0, 75.0 - mean_knee) * 0.35
    penalty += max(0.0, mean_knee - 125.0) * 0.20
    return float(np.clip(100.0 - penalty, 0.0, 100.0))


SCORING_METHODS = ("combined_z", "weighted_mean")

# Which robust z-score feeds each factor, and the direction that is a concern.
FACTOR_INPUTS: dict[str, tuple[str, float]] = {
    "sleep": ("sleep_z", -1.0),
    "fatigue": ("fatigue_z", 1.0),
    "soreness": ("soreness_z", 1.0),
    "cmj": ("cmj_z", -1.0),
    "rsi": ("rsi_z", -1.0),
    "load": ("load_z", 1.0),
}
LOAD_DEAD_BAND = 0.5


def concern_values(row: Mapping[str, float], z_cap: float | None = None) -> dict[str, float]:
    """One-sided deviation for every factor that has data.

    A factor with no usable value is left out rather than counted as zero, so a
    scoring method can tell "no concern" apart from "not measured".
    """
    values: dict[str, float] = {}
    for factor, (column, direction) in FACTOR_INPUTS.items():
        try:
            z = float(row.get(column))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if not np.isfinite(z):
            continue
        signed = direction * z
        if factor == "load":
            signed -= LOAD_DEAD_BAND
        concern = max(0.0, signed)
        values[factor] = min(concern, z_cap) if z_cap else concern
    return values


def combine_concerns(
    concerns: Mapping[str, float],
    weights: Mapping[str, float],
    method: str,
) -> float:
    """Turn per-factor concerns into one penalty.

    ``weighted_mean`` averages the factors, so one large deviation is diluted by
    five quiet ones. ``combined_z`` is a weighted Stouffer combination
    (sum of w*c divided by the root sum of squared weights over measured
    factors), which lets agreement between factors build up instead.
    """
    if method == "weighted_mean":
        return float(sum(weights.get(key, 0.0) * value for key, value in concerns.items()))
    if method == "combined_z":
        norm = float(np.sqrt(sum(weights.get(key, 0.0) ** 2 for key in concerns)))
        if norm <= 0:
            return 0.0
        return float(sum(weights.get(key, 0.0) * value for key, value in concerns.items()) / norm)
    raise ValueError(f"Unknown scoring method {method!r}; expected one of {SCORING_METHODS}.")


def readiness_result(
    row: Mapping[str, float],
    weights: Mapping[str, float] | None = None,
    normal_threshold: float = 80.0,
    monitor_threshold: float = 65.0,
    method: str = "weighted_mean",
    points_per_unit: float = 18.0,
    z_cap: float | None = None,
) -> ReadinessResult:
    """Calculate an explainable readiness-support score from robust z-scores.

    The score is a communication aid, not a clearance decision. Missing tests
    do not create a penalty; they are handled separately through data confidence.
    """
    w = dict(DEFAULT_WEIGHTS if weights is None else weights)
    if not np.isclose(sum(w.values()), 1.0, atol=1e-6):
        total = sum(w.values())
        if total <= 0:
            raise ValueError("Readiness weights must sum to a positive value.")
        w = {key: value / total for key, value in w.items()}

    concerns = concern_values(row, z_cap)
    penalty = combine_concerns(concerns, w, method)
    score = float(np.clip(100.0 - points_per_unit * penalty, 0.0, 100.0))

    if score >= normal_threshold:
        status = "Normal"
    elif score >= monitor_threshold:
        status = "Monitor"
    else:
        status = "Discuss"

    weighted = {key: w.get(key, 0.0) * value for key, value in concerns.items()}
    top_key = max(weighted, key=weighted.get) if weighted else None
    top_factor = (
        FACTOR_LABELS[top_key] if top_key and weighted[top_key] > 0 else "No material deviation"
    )
    return ReadinessResult(
        score=score,
        status=status,
        top_factor=top_factor,
        weighted_penalty=penalty,
    )


@dataclass(frozen=True)
class ChangeThreshold:
    baseline_mean: float
    baseline_sd: float
    half_width: float
    smallest_worthwhile_change: float
    threshold: float


def change_threshold(
    prior_means: Sequence[float],
    measurement_error: float,
    level: float = 0.90,
) -> ChangeThreshold:
    """How far a new session must sit from baseline before it counts as change.

    Uses a prediction interval for one more observation from the same athlete:
    ``t * s * sqrt(1 + 1/n)``. ``s`` is the between-session SD, floored at the
    measurement error of a session mean so a lucky tight baseline cannot make
    ordinary noise look real. The smallest worthwhile change (0.2 x SD) is a
    second, practical floor.
    """
    values = np.asarray(prior_means, dtype=float)
    values = values[np.isfinite(values)]
    if values.size < 2:
        nan = float("nan")
        return ChangeThreshold(nan, nan, nan, nan, nan)
    mean = float(values.mean())
    sd = float(values.std(ddof=1))
    floor = measurement_error if np.isfinite(measurement_error) else 0.0
    spread = max(sd, floor)
    t_value = float(student_t.ppf((1.0 + level) / 2.0, df=values.size - 1))
    half_width = t_value * spread * float(np.sqrt(1.0 + 1.0 / values.size))
    swc = 0.2 * sd
    return ChangeThreshold(mean, sd, half_width, swc, max(half_width, swc))


def coefficient_of_variation(values: Sequence[float]) -> float:
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size < 2:
        return float("nan")
    mean = float(np.mean(arr))
    if abs(mean) <= 1e-12:
        return float("nan")
    return float(np.std(arr, ddof=1) / abs(mean) * 100.0)
