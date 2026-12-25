"""Data contracts: what each source file must look like before it is used.

The pipeline stops on a broken contract. A wrong number on a staff dashboard is
worse than no number.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pandera.pandas as pa

ATHLETE_ID = pa.Column(str, pa.Check.str_matches(r"^P\d{2}$"))
DATE = pa.Column("datetime64[ns]")


def _rating() -> pa.Column:
    return pa.Column(float, pa.Check.in_range(1, 10), nullable=True)


def _non_negative(nullable: bool = False) -> pa.Column:
    return pa.Column(float, pa.Check.ge(0), nullable=nullable, coerce=True)


CONTRACTS: dict[str, pa.DataFrameSchema] = {
    "athletes": pa.DataFrameSchema(
        {
            "athlete_id": pa.Column(str, pa.Check.str_matches(r"^P\d{2}$"), unique=True),
            "display_name": pa.Column(str),
            "position_group": pa.Column(str, pa.Check.isin(["Guard", "Wing", "Big"])),
            "data_classification": pa.Column(str, pa.Check.str_startswith("synthetic")),
        }
    ),
    "schedule": pa.DataFrameSchema(
        {
            "game_id": pa.Column(str, unique=True),
            "date": pa.Column("datetime64[ns]", unique=True),
            "location": pa.Column(str, pa.Check.isin(["Home", "Away"])),
        }
    ),
    "sessions": pa.DataFrameSchema(
        {
            "date": DATE,
            "athlete_id": ATHLETE_ID,
            "session_type": pa.Column(
                str, pa.Check.isin(["Game", "Practice", "Strength", "Recovery", "Shootaround", "Off"])
            ),
            "session_minutes": pa.Column(float, pa.Check.in_range(0, 240), coerce=True),
            "session_rpe": pa.Column(float, pa.Check.in_range(0, 10), coerce=True),
            "external_load_au": _non_negative(),
        },
        unique=["date", "athlete_id"],
    ),
    "wellness": pa.DataFrameSchema(
        {
            "date": DATE,
            "athlete_id": ATHLETE_ID,
            "sleep_hours": pa.Column(float, pa.Check.in_range(0, 16), nullable=True),
            "fatigue_1_10": _rating(),
            "soreness_1_10": _rating(),
            "stress_1_10": _rating(),
            "mood_1_10": _rating(),
            "survey_complete": pa.Column(int, pa.Check.isin([0, 1])),
        },
        unique=["date", "athlete_id"],
        checks=pa.Check(
            lambda f: (f["survey_complete"] == 0) | f[["sleep_hours", "fatigue_1_10", "soreness_1_10"]].notna().all(axis=1),
            error="A survey marked complete must contain sleep, fatigue and soreness.",
        ),
    ),
    "testing_long": pa.DataFrameSchema(
        {
            "test_session_id": pa.Column(str),
            "date": DATE,
            "athlete_id": ATHLETE_ID,
            "metric_name": pa.Column(str),
            "trial_number": pa.Column(int, pa.Check.ge(1)),
            "value": pa.Column(float, pa.Check.gt(0)),
        },
        unique=["test_session_id", "metric_name", "trial_number"],
    ),
    "movement_trials": pa.DataFrameSchema(
        {
            "movement_trial_id": pa.Column(str, unique=True),
            "athlete_id": ATHLETE_ID,
            "pose_confidence": pa.Column(float, pa.Check.in_range(0, 1)),
            "movement_quality_score": pa.Column(float, pa.Check.in_range(0, 100), coerce=True),
            "clinical_use": pa.Column(str, pa.Check.equal_to("screening_only_not_diagnostic")),
        }
    ),
    "game_performance": pa.DataFrameSchema(
        {
            "game_id": pa.Column(str),
            "athlete_id": ATHLETE_ID,
            "minutes": pa.Column(float, pa.Check.in_range(0, 64), coerce=True),
            "efg_pct": pa.Column(float, pa.Check.in_range(0, 1.5), nullable=True),
            "usage_rate": pa.Column(float, pa.Check.in_range(0, 1), coerce=True),
        },
        unique=["game_id", "athlete_id"],
    ),
}


@dataclass(frozen=True)
class ContractResult:
    dataset: str
    rows: int
    passed: bool
    detail: str


def check_frame(name: str, frame: pd.DataFrame) -> ContractResult:
    try:
        CONTRACTS[name].validate(frame, lazy=True)
    except pa.errors.SchemaErrors as error:
        cases = error.failure_cases[["column", "check", "failure_case"]].head(5)
        return ContractResult(name, len(frame), False, cases.to_string(index=False))
    return ContractResult(name, len(frame), True, "")


def check_references(frames: dict[str, pd.DataFrame]) -> list[ContractResult]:
    """Cross-table rules a single-table schema cannot express."""
    results = []
    athletes = set(frames["athletes"]["athlete_id"])
    for name in ["sessions", "wellness", "testing_long", "movement_trials", "game_performance"]:
        unknown = set(frames[name]["athlete_id"]) - athletes
        results.append(
            ContractResult(f"{name}→athletes", len(frames[name]), not unknown, f"unknown ids: {sorted(unknown)[:5]}" if unknown else "")
        )
    games = set(frames["schedule"]["game_id"])
    unknown_games = set(frames["game_performance"]["game_id"]) - games
    results.append(
        ContractResult("game_performance→schedule", len(frames["game_performance"]), not unknown_games,
                       f"unknown games: {sorted(unknown_games)[:5]}" if unknown_games else "")
    )
    per_day = frames["sessions"].groupby("athlete_id")["date"].agg(["count", "min", "max"])
    gaps = per_day[(per_day["max"] - per_day["min"]).dt.days + 1 != per_day["count"]]
    results.append(
        ContractResult("sessions: one row per athlete per calendar day", len(frames["sessions"]), gaps.empty,
                       "" if gaps.empty else f"athletes with missing days: {list(gaps.index)[:5]}")
    )
    return results


def validate_sources(frames: dict[str, pd.DataFrame], raise_on_failure: bool = True) -> list[ContractResult]:
    results = [check_frame(name, frames[name]) for name in CONTRACTS]
    if all(r.passed for r in results):
        results += check_references(frames)
    failures = [r for r in results if not r.passed]
    if failures and raise_on_failure:
        report = "\n\n".join(f"{r.dataset}:\n{r.detail}" for r in failures)
        raise ValueError(f"Data contract failed for {len(failures)} check(s).\n\n{report}")
    return results


def main() -> None:
    from src.feature_engineering import load_clean

    for result in validate_sources(load_clean(), raise_on_failure=False):
        print(f"{'PASS' if result.passed else 'FAIL'}  {result.dataset:<48} {result.rows:>7,} rows")
        if result.detail:
            print(result.detail)


if __name__ == "__main__":
    main()
