"""Each contract must reject the fault it exists for."""

from __future__ import annotations

import pandas as pd
import pytest

from src.quality.contracts import validate_sources


def _broken(season, table: str, change) -> dict:
    frames = {name: frame.copy() for name, frame in season.items()}
    frames[table] = change(frames[table])
    return frames


def test_clean_season_passes(season) -> None:
    assert all(result.passed for result in validate_sources(season))


@pytest.mark.parametrize(
    ("table", "change"),
    [
        ("wellness", lambda f: pd.concat([f, f.head(1)], ignore_index=True)),
        ("wellness", lambda f: f.assign(sleep_hours=f["sleep_hours"].where(f.index != 0, 30.0))),
        ("wellness", lambda f: f.assign(fatigue_1_10=f["fatigue_1_10"].where(f.index != 0, 0.0))),
        ("sessions", lambda f: f.assign(external_load_au=-1.0)),
        ("sessions", lambda f: f.drop(index=f.index[10])),
        ("testing_long", lambda f: f.assign(athlete_id="P99")),
        ("game_performance", lambda f: f.assign(game_id="G999")),
        ("athletes", lambda f: f.drop(columns="position_group")),
    ],
    ids=["duplicate key", "impossible sleep", "rating out of scale", "negative load",
         "missing day", "unknown athlete", "unknown game", "missing column"],
)
def test_faults_are_rejected(season, table, change) -> None:
    with pytest.raises(ValueError, match="Data contract failed"):
        validate_sources(_broken(season, table, change))
