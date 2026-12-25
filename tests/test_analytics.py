from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.analytics import alert_evaluation, forecasting, statistics
from src.paths import ROOT


def test_icc_matches_an_independent_implementation() -> None:
    pingouin = pytest.importorskip("pingouin")
    rng = np.random.default_rng(1)
    matrix = rng.normal(50, 5, (30, 1)) + rng.normal(0, 2, (30, 3)) + np.array([0.0, 0.5, 1.0])
    long = pd.DataFrame(matrix).stack().reset_index()
    long.columns = ["subject", "trial", "value"]
    reference = pingouin.intraclass_corr(long, targets="subject", raters="trial", ratings="value")
    values = dict(zip(reference["Type"], reference["ICC"], strict=True))
    ours = statistics.intraclass_correlation(matrix)
    two_way = values.get("ICC(A,1)", values.get("ICC2"))
    consistency = values.get("ICC(C,1)", values.get("ICC3"))
    assert ours["icc_2_1"] == pytest.approx(two_way, abs=1e-6)
    assert ours["icc_3_1"] == pytest.approx(consistency, abs=1e-6)


def test_sample_size_matches_published_value() -> None:
    assert statistics.required_sample_size(0.3) == 85  # 80% power, two-sided 0.05
    with pytest.raises(ValueError):
        statistics.required_sample_size(0.0)


def test_large_planted_effects_are_recovered(season) -> None:
    table = statistics.effect_recovery(season).set_index("term")
    assert table.loc["away_game", "estimate"] == pytest.approx(-0.35, abs=0.08)


def test_operating_point_on_a_known_case() -> None:
    scores = np.array([0.9, 0.8, 0.2, 0.1])
    labels = np.array([True, False, True, False])
    point = alert_evaluation.operating_point(scores, labels, 0.5)
    assert (point["alert_rate"], point["recall"], point["precision"]) == (0.5, 0.5, 0.5)


@pytest.fixture(scope="module")
def evaluation(config):
    return alert_evaluation.evaluate(config, tuning_seeds=(1000, 1001), evaluation_seeds=(2000, 2001, 2002))


def test_timing_fixes_improve_the_alert_list(evaluation) -> None:
    summary = evaluation["summary"].set_index("method")
    assert set(summary.index) == set(alert_evaluation.METHOD_LABELS)
    assert summary.loc["test_day_baseline", "average_precision"] > summary.loc["original", "average_precision"]


def test_tuning_and_evaluation_seasons_never_overlap() -> None:
    assert not set(alert_evaluation.TUNING_SEEDS) & set(alert_evaluation.EVALUATION_SEEDS)


def test_only_the_evaluation_can_see_the_answer_key() -> None:
    allowed = {"generate_demo_data.py", "messy_feeds.py", "alert_evaluation.py", "paths.py"}
    for path in [*ROOT.glob("src/**/*.py"), *ROOT.glob("dashboard/**/*.py"), *ROOT.glob("dbt/models/**/*.*")]:
        if path.name in allowed or not path.is_file():
            continue
        assert "ground_truth" not in path.read_text(encoding="utf-8"), path


def test_forecast_folds_train_only_on_the_past(season) -> None:
    data = forecasting.build_dataset(season["sessions"], season["wellness"], season["schedule"])
    predictions = forecasting.walk_forward(data, folds=3)
    starts = predictions.groupby("fold")["date"].min()
    ends = predictions.groupby("fold")["date"].max()
    assert (starts.to_numpy()[1:] > ends.to_numpy()[:-1]).all()
    assert predictions["date"].min() > data["date"].min()
