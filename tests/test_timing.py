"""The rules that keep the morning score honest: no look-ahead, no repeated
observations, and change flags that do not fire on noise."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.feature_engineering import (
    FeatureOptions,
    build_feature_frame,
    build_test_change_analysis,
    score_frame,
    summarize_testing,
)

LEGACY = FeatureOptions(lag_load=False, test_day_baseline=False, count_complete_observations=False)
CUTOFF = pd.Timestamp("2026-01-15")


def _daily(season, config, options=None, sessions=None, wellness=None, trials=None) -> pd.DataFrame:
    testing, _ = summarize_testing(season["testing_long"] if trials is None else trials, season["athletes"])
    features = build_feature_frame(
        season["sessions"] if sessions is None else sessions,
        season["wellness"] if wellness is None else wellness,
        testing,
        season["athletes"],
        config["analytics"],
        options,
    )
    return score_frame(features, config["analytics"]).sort_values(["athlete_id", "date"]).reset_index(drop=True)


def _rewrite_the_future(season):
    """Change everything that is unknown on the morning of CUTOFF."""
    sessions = season["sessions"].copy()
    sessions.loc[sessions["date"] >= CUTOFF, "external_load_au"] *= 7  # includes that day's training
    wellness = season["wellness"].copy()
    wellness.loc[wellness["date"] > CUTOFF, "fatigue_1_10"] = 10
    trials = season["testing_long"].copy()
    trials.loc[trials["date"] > CUTOFF, "value"] *= 0.5
    return {"sessions": sessions, "wellness": wellness, "trials": trials}


def test_morning_score_ignores_everything_that_has_not_happened_yet(season, config) -> None:
    columns = ["athlete_id", "date", "readiness_score", "load_z", "cmj_z", "fatigue_z", "load_7d_sum"]
    original = _daily(season, config)
    rewritten = _daily(season, config, **_rewrite_the_future(season))
    known = original["date"] <= CUTOFF
    pd.testing.assert_frame_equal(original.loc[known, columns], rewritten.loc[known, columns])
    assert not original.loc[~known, "readiness_score"].equals(rewritten.loc[~known, "readiness_score"])


def test_the_look_ahead_check_can_actually_fail(season, config) -> None:
    """Positive control: the old same-day-load behaviour is caught by the check above."""
    original = _daily(season, config, LEGACY)
    rewritten = _daily(season, config, LEGACY, **_rewrite_the_future(season))
    that_morning = original["date"] == CUTOFF
    assert not np.allclose(original.loc[that_morning, "load_z"], rewritten.loc[that_morning, "load_z"])


def test_jump_baseline_counts_each_test_once(season, config, test_sessions) -> None:
    daily = _daily(season, config)
    athlete = daily[daily["athlete_id"] == "P01"]
    jumps = test_sessions.query("athlete_id == 'P01' and metric_name == 'jump_height_cm'").sort_values("date")
    window = int(config["analytics"]["test_baseline_sessions"])

    index = 20
    history = jumps["session_mean"].to_numpy()[max(0, index - window) : index]
    centre = np.median(history)
    scale = 1.4826 * np.median(np.abs(history - centre))
    expected = (jumps["session_mean"].iloc[index] - centre) / scale
    actual = athlete.loc[athlete["date"] == jumps["date"].iloc[index], "cmj_z"].item()
    assert actual == pytest.approx(expected)


def test_old_jump_tests_expire(season, config) -> None:
    daily = _daily(season, config)
    limit = config["analytics"]["test_signal_max_age_days"]
    assert daily.loc[daily["days_since_cmj"] > limit, "cmj_z"].isna().all()


def test_every_test_type_can_build_a_baseline(test_sessions) -> None:
    changes = build_test_change_analysis(test_sessions)
    evaluated = changes[changes["change_signal"] != "Building baseline"]
    assert set(evaluated["test_name"]) == set(test_sessions["test_name"])


def test_change_rule_fires_rarely(test_sessions) -> None:
    changes = build_test_change_analysis(test_sessions)
    evaluated = changes[changes["change_signal"] != "Building baseline"]
    rate = evaluated.groupby("test_name")["exceeds_threshold"].mean()
    assert rate.between(0.04, 0.16).all(), rate


def test_lower_time_counts_as_improvement(test_sessions) -> None:
    changes = build_test_change_analysis(test_sessions)
    faster = changes[(changes["metric_name"] == "time_s") & (changes["change_signal"] == "Improved")]
    assert not faster.empty
    assert (faster["raw_change"] < 0).all()
