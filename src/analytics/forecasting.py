"""Forecast tomorrow morning's self-reported fatigue the evening before.

Why fatigue: it is collected daily and it is something a plan can act on. Every
feature is known the evening before (yesterday's and earlier data plus the
published schedule), and validation only ever trains on the past.

A model earns its place only if it beats the athlete's own recent median, which
needs no training at all.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.feature_engineering import load_clean
from src.paths import CLEAN_DIR, REPORTS_DIR

TARGET = "fatigue_1_10"
FEATURES = [
    "fatigue_prior",
    "soreness_prior",
    "sleep_prior",
    "fatigue_median_28d",
    "load_prior_day",
    "load_3d_mean",
    "load_7d_mean",
    "game_today",
    "away_today",
]
BASELINE = "Athlete's own 28-day median"


def build_dataset(sessions: pd.DataFrame, wellness: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    frame = sessions[["date", "athlete_id", "external_load_au"]].merge(
        wellness[["date", "athlete_id", "fatigue_1_10", "soreness_1_10", "sleep_hours"]],
        on=["date", "athlete_id"],
        how="left",
    )
    frame = frame.sort_values(["athlete_id", "date"]).reset_index(drop=True)
    by_athlete = frame.groupby("athlete_id")

    def prior(column: str) -> pd.Series:
        return by_athlete[column].shift(1)

    frame["fatigue_prior"] = prior("fatigue_1_10")
    frame["soreness_prior"] = prior("soreness_1_10")
    frame["sleep_prior"] = prior("sleep_hours")
    frame["load_prior_day"] = prior("external_load_au")
    for column, source, window, minimum in [
        ("fatigue_median_28d", "fatigue_prior", 28, 10),
        ("load_3d_mean", "load_prior_day", 3, 1),
        ("load_7d_mean", "load_prior_day", 7, 3),
    ]:
        rolled = frame.groupby("athlete_id")[source].rolling(window, min_periods=minimum)
        values = rolled.median() if "median" in column else rolled.mean()
        frame[column] = values.reset_index(level=0, drop=True)

    games = schedule.set_index("date")["location"]
    frame["game_today"] = frame["date"].isin(games.index).astype(int)
    frame["away_today"] = (frame["date"].map(games) == "Away").astype(int)
    return frame.dropna(subset=[TARGET, "fatigue_median_28d"]).reset_index(drop=True)


def candidate_models() -> dict:
    return {
        "Ridge regression": make_pipeline(
            SimpleImputer(strategy="median"), StandardScaler(), RidgeCV(alphas=np.logspace(-2, 3, 20))
        ),
        "Random forest": make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestRegressor(n_estimators=200, min_samples_leaf=20, random_state=0, n_jobs=2),
        ),
        "Gradient boosting": HistGradientBoostingRegressor(
            max_depth=3, learning_rate=0.03, max_iter=200, min_samples_leaf=30, random_state=0
        ),
    }


def walk_forward(data: pd.DataFrame, folds: int = 5) -> pd.DataFrame:
    """Expanding-window validation split by calendar date, never by row."""
    dates = np.array(sorted(data["date"].unique()))
    predictions = []
    for fold, (train_index, test_index) in enumerate(TimeSeriesSplit(n_splits=folds).split(dates), start=1):
        train = data[data["date"].isin(dates[train_index])]
        test = data[data["date"].isin(dates[test_index])]
        block = test[["date", "athlete_id", TARGET]].copy()
        block["fold"] = fold
        block["train_end"] = train["date"].max()
        block[BASELINE] = test["fatigue_median_28d"]
        block["Yesterday's value"] = test["fatigue_prior"].fillna(test["fatigue_median_28d"])
        for name, model in candidate_models().items():
            model.fit(train[FEATURES], train[TARGET])
            block[name] = model.predict(test[FEATURES])
        predictions.append(block)
    return pd.concat(predictions, ignore_index=True)


def score_models(predictions: pd.DataFrame, draws: int = 2000, seed: int = 0) -> pd.DataFrame:
    """MAE and RMSE, plus the MAE gain over the baseline with a day-level bootstrap."""
    names = [BASELINE, "Yesterday's value", *candidate_models()]
    actual = predictions[TARGET]
    rng = np.random.default_rng(seed)
    errors = {name: (predictions[name] - actual).abs() for name in names}
    rows = []
    for name in names:
        gain_by_day = (errors[BASELINE] - errors[name]).groupby(predictions["date"]).agg(["sum", "count"])
        picks = rng.integers(0, len(gain_by_day), size=(draws, len(gain_by_day)))
        totals = gain_by_day["sum"].to_numpy()[picks].sum(axis=1)
        counts = gain_by_day["count"].to_numpy()[picks].sum(axis=1)
        samples = totals / counts
        rows.append(
            {
                "model": name,
                "mae": float(mean_absolute_error(actual, predictions[name])),
                "rmse": float(np.sqrt(mean_squared_error(actual, predictions[name]))),
                "mae_gain_vs_baseline": float(errors[BASELINE].mean() - errors[name].mean()),
                "gain_ci_low": float(np.percentile(samples, 2.5)),
                "gain_ci_high": float(np.percentile(samples, 97.5)),
                "predictions": len(predictions),
            }
        )
    return pd.DataFrame(rows).sort_values("mae").reset_index(drop=True)


def feature_importance(data: pd.DataFrame, model_name: str, holdout_fraction: float = 0.2) -> pd.DataFrame:
    """Permutation importance on the final stretch of the season."""
    dates = np.array(sorted(data["date"].unique()))
    cut = dates[int(len(dates) * (1 - holdout_fraction))]
    train, test = data[data["date"] < cut], data[data["date"] >= cut]
    model = candidate_models()[model_name].fit(train[FEATURES], train[TARGET])
    result = permutation_importance(
        model, test[FEATURES], test[TARGET], scoring="neg_mean_absolute_error", n_repeats=20, random_state=0
    )
    return pd.DataFrame(
        {"feature": FEATURES, "mae_increase_when_shuffled": result.importances_mean, "sd": result.importances_std}
    ).sort_values("mae_increase_when_shuffled", ascending=False)


def run(clean_dir: Path = CLEAN_DIR, output_dir: Path = REPORTS_DIR / "forecasting") -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    tables = load_clean(clean_dir)
    data = build_dataset(tables["sessions"], tables["wellness"], tables["schedule"])
    predictions = walk_forward(data)
    scores = score_models(predictions)
    best_model = next(name for name in scores["model"] if name in candidate_models())
    importance = feature_importance(data, best_model)
    scores.round(5).to_csv(output_dir / "model_comparison.csv", index=False)
    predictions.round(4).to_csv(output_dir / "walk_forward_predictions.csv", index=False)
    importance.round(5).to_csv(output_dir / "feature_importance.csv", index=False)
    top = scores[scores["model"] == best_model].iloc[0]
    verdict = {
        "best_model": best_model,
        "best_mae": round(float(top["mae"]), 4),
        "baseline_mae": round(float(scores.loc[scores["model"] == BASELINE, "mae"].iloc[0]), 4),
        "beats_baseline": bool(top["gain_ci_low"] > 0),
    }
    (output_dir / "verdict.json").write_text(json.dumps(verdict, indent=2), encoding="utf-8")
    return {"scores": scores, "importance": importance, "verdict": verdict, "predictions": predictions}


def main() -> None:
    parser = argparse.ArgumentParser(description="Walk-forward fatigue forecasting.")
    parser.add_argument("--output-dir", type=Path, default=REPORTS_DIR / "forecasting")
    args = parser.parse_args()
    result = run(output_dir=args.output_dir)
    print(result["scores"].round(4).to_string(index=False))
    print(result["importance"].round(4).to_string(index=False))
    print(json.dumps(result["verdict"], indent=2))


if __name__ == "__main__":
    main()
