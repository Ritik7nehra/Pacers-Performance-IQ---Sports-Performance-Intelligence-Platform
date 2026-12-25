"""Cleaning is checked two ways: against the list of problems that were injected,
and on small hand-written files for the cases that lose information."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.generate_demo_data import generate
from src.messy_feeds import LATE_SESSIONS_FILE, export
from src.paths import ROOT
from src.quality.cleaning import SOURCES, clean_sources, parse_athlete_id, parse_date, parse_number
from src.reporting.data_flow import render, summarise

# Every kind of problem the exports contain. If one stops being injected, this list fails the test.
INJECTED = [
    ("wellness", "superseded_version"), ("wellness", "athlete_id_format"), ("wellness", "date_format"),
    ("wellness", "decimal_comma"), ("wellness", "minutes_to_hours"), ("wellness", "exact_duplicate"),
    ("wellness", "unknown_athlete"), ("wellness", "unparseable_date"), ("wellness", "date_outside_season"),
    ("sessions", "athlete_id_format"), ("sessions", "category_label"), ("sessions", "exact_duplicate"),
    ("sessions", "out_of_range"),
    ("testing_long", "unit_to_cm"), ("testing_long", "athlete_id_format"), ("testing_long", "exact_duplicate"),
    ("testing_long", "non_numeric_value"), ("testing_long", "out_of_range"),
    ("movement_trials", "athlete_id_format"), ("movement_trials", "date_format"),
    ("movement_trials", "exact_duplicate"), ("movement_trials", "out_of_range"),
    ("game_performance", "athlete_id_format"), ("game_performance", "percent_to_fraction"),
    ("game_performance", "exact_duplicate"), ("game_performance", "unknown_game"),
    ("game_performance", "unknown_athlete"),
]


def _source_of(file_name: str) -> str:
    return "sessions" if file_name == LATE_SESSIONS_FILE else file_name.removesuffix(".csv")


@pytest.fixture(scope="module")
def faults(pipeline) -> pd.DataFrame:
    frame = pd.read_csv(pipeline["truth"] / "injected_faults.csv", keep_default_na=False)
    frame["source"] = frame["file"].map(_source_of)
    return frame


@pytest.fixture(scope="module")
def logged(pipeline) -> pd.DataFrame:
    rejected = pd.read_csv(pipeline["quality"] / "rejected_rows.csv")
    rejected = rejected.assign(outcome="rejected", rule=rejected["reason"], column="")
    changed = pd.read_csv(pipeline["quality"] / "corrections.csv").assign(outcome="corrected")
    columns = ["source", "file", "line", "outcome", "rule", "column"]
    return pd.concat([rejected[columns], changed[columns]], ignore_index=True)


def _places(frame: pd.DataFrame) -> set[tuple]:
    return set(frame[["file", "line", "outcome", "rule", "column"]].itertuples(index=False, name=None))


def test_every_kind_of_problem_is_injected(faults) -> None:
    present = set(faults[faults["outcome"] != "merged"][["source", "rule"]].itertuples(index=False, name=None))
    assert present == set(INJECTED)
    assert faults["rule"].eq("late_arrival").any()


@pytest.mark.parametrize(("source", "rule"), INJECTED, ids=[f"{s}-{r}" for s, r in INJECTED])
def test_injected_problem_is_caught_on_exactly_the_affected_rows(faults, logged, source, rule) -> None:
    expected = faults[(faults["source"] == source) & (faults["rule"] == rule)]
    found = logged[(logged["source"] == source) & (logged["rule"] == rule)]
    assert len(expected) >= 3
    assert _places(found) == _places(expected)


def test_nothing_else_is_rejected_or_changed(faults, logged) -> None:
    assert _places(logged) == _places(faults[faults["outcome"] != "merged"])


def test_late_rows_are_merged(pipeline, faults) -> None:
    late = pd.read_csv(pipeline["raw"] / LATE_SESSIONS_FILE, dtype=str)
    clean = pd.read_csv(pipeline["clean"] / "sessions.csv", dtype=str)
    main = pd.read_csv(pipeline["raw"] / "sessions.csv", dtype=str)
    only_late = late[~late["session_id"].isin(main["session_id"])]
    assert len(only_late) == int((faults["rule"] == "late_arrival").sum()) > 0
    assert set(only_late["session_id"]) <= set(clean["session_id"])


def test_clean_tables_equal_the_simulated_season(pipeline, tmp_path) -> None:
    """Every injected problem is recoverable, so cleaning must give back the original files exactly."""
    generate(tmp_path / "expected", ground_truth_dir=tmp_path / "truth")
    for name in SOURCES:
        expected = (tmp_path / "expected" / f"{name}.csv").read_bytes()
        assert (pipeline["clean"] / f"{name}.csv").read_bytes() == expected, name


def test_the_same_seed_writes_the_same_source_files(pipeline, tmp_path) -> None:
    export(tmp_path / "raw", truth_dir=tmp_path / "truth")
    for path in sorted(pipeline["raw"].glob("*.csv")):
        assert (tmp_path / "raw" / path.name).read_bytes() == path.read_bytes(), path.name


def test_zero_fault_rate_needs_no_cleaning(tmp_path) -> None:
    export(tmp_path / "raw", truth_dir=tmp_path / "truth", fault_rate=0)
    result = clean_sources(tmp_path / "raw", tmp_path / "clean", tmp_path / "quality")
    assert result.rejected.empty
    assert result.corrections.empty


def test_cleaning_twice_gives_the_same_output_and_keeps_history(pipeline, tmp_path) -> None:
    for _ in range(2):
        clean_sources(pipeline["raw"], tmp_path / "clean", tmp_path / "quality")
    history = pd.read_csv(tmp_path / "quality" / "run_history.csv")
    assert len(history) == 2 * len(SOURCES)
    assert history.groupby("source")["output_sha256"].nunique().eq(1).all()


def test_committed_data_flow_document_is_current(pipeline) -> None:
    committed = (ROOT / "docs" / "DATA_FLOW.md").read_text(encoding="utf-8")
    assert render(summarise(pipeline["quality"])) == committed, "Run `python -m src.run_pipeline` and commit."


@pytest.mark.parametrize(("text", "expected"), [
    ("P01", "P01"), (" p01 ", "P01"), ("P-7", "P07"), ("p15", "P15"), ("TEST01", None), ("P100", None), ("", None),
])
def test_athlete_id_spellings(text, expected) -> None:
    assert parse_athlete_id(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("2025-10-05", "2025-10-05"), ("10/05/2025", "2025-10-05"), ("05-Oct-2025", "2025-10-05"),
    ("31/02/2026", None), ("13/10/2025", None), ("yesterday", None),
])
def test_known_date_formats_only(text, expected) -> None:
    parsed = parse_date(text)
    assert (parsed.isoformat() if parsed else None) == expected


def test_numbers_are_read_with_the_rule_that_was_needed() -> None:
    assert parse_number("7,25") == (7.25, "decimal_comma")
    assert parse_number("52.3%") == (0.523, "percent_to_fraction")
    assert parse_number("") == (None, None)
    for text in ["ERR", "nan", "inf", "1,234", "1,234.5"]:
        with pytest.raises(ValueError):
            parse_number(text)


# Hand-written files: what happens when the right value cannot be recovered.

WELLNESS = ("date,athlete_id,sleep_hours,sleep_quality_1_10,fatigue_1_10,soreness_1_10,stress_1_10,"
            "mood_1_10,survey_complete,source_system,submitted_at\n")
SESSIONS = ("session_id,date,athlete_id,session_type,session_minutes,session_rpe,srpe_load_au,"
            "external_load_au,high_accel_count,high_decel_count,jump_count,high_speed_distance_m,game_id,"
            "source_system\n")


def _session(day: int, kind: str = "Practice", minutes: str = "60", load: str = "300") -> str:
    return f"P01-202510{day:02d},2025-10-{day:02d},P01,{kind},{minutes},5,300,{load},1,1,1,100,,demo\n"


def _survey(day: int, sleep: str = "8", fatigue: str = "4", at: str = "07:30") -> str:
    return f"2025-10-{day:02d},P01,{sleep},7,{fatigue},3,2,6,1,demo,2025-10-{day:02d}T{at}:00\n"


@pytest.fixture(scope="module")
def lossy(tmp_path_factory) -> dict:
    base: Path = tmp_path_factory.mktemp("lossy")
    raw = base / "raw"
    raw.mkdir()
    (raw / "athletes.csv").write_text("athlete_id,height_cm,mass_kg\nP01,200,95\n")
    (raw / "schedule.csv").write_text("game_id,date,game_number\nG001,2025-10-04,1\n")
    (raw / "wellness.csv").write_text(
        WELLNESS
        + _survey(1, sleep="30")  # impossible, only copy
        + _survey(2, fatigue="tired")  # not a number, only copy
        + _survey(3, fatigue="4") + _survey(3, fatigue="99", at="09:00")  # the later copy is broken
    )
    (raw / "sessions.csv").write_text(
        SESSIONS + _session(1, minutes="999") + _session(2, kind="Yoga") + _session(3, load="") + _session(5)
    )
    (raw / "sessions_late.csv").write_text(SESSIONS + _session(5, load="450"))
    (raw / "testing_long.csv").write_text("test_session_id,date,athlete_id,metric_name,trial_number,value,unit\n")
    (raw / "movement_trials.csv").write_text("movement_trial_id,date,athlete_id,pose_confidence\n")
    (raw / "game_performance.csv").write_text("game_id,date,athlete_id,efg_pct\nG001,2025-10-04,P01,\n")
    result = clean_sources(raw, base / "clean", base / "quality")
    return {"result": result, **result.frames}


def _reasons(lossy: dict, source: str) -> list[str]:
    rejected = lossy["result"].rejected
    return sorted(rejected.loc[rejected["source"] == source, "reason"])


def test_unrecoverable_answer_is_blanked_and_the_survey_marked_incomplete(lossy) -> None:
    wellness = lossy["wellness"].set_index("date")
    assert pd.isna(wellness.loc["2025-10-01", "sleep_hours"])
    assert wellness.loc["2025-10-01", "survey_complete"] == 0
    assert pd.isna(wellness.loc["2025-10-02", "fatigue_1_10"])
    assert wellness.loc["2025-10-02", "sleep_hours"] == 8
    rules = set(lossy["result"].corrections["rule"])
    assert {"set_missing_out_of_range", "set_missing_non_numeric_value"} <= rules


def test_broken_resubmission_does_not_replace_a_good_answer(lossy) -> None:
    assert lossy["wellness"].set_index("date").loc["2025-10-03", "fatigue_1_10"] == 4
    assert _reasons(lossy, "wellness") == ["out_of_range"]


def test_record_without_a_required_value_is_rejected(lossy) -> None:
    assert _reasons(lossy, "sessions") == [
        "missing_required_value", "out_of_range", "superseded_version", "unknown_category"]
    assert list(lossy["sessions"]["date"]) == ["2025-10-05"]


def test_late_batch_replaces_the_earlier_row(lossy) -> None:
    assert lossy["sessions"]["external_load_au"].tolist() == [450]


def test_rejected_rows_keep_the_original_text(lossy) -> None:
    rejected = lossy["result"].rejected
    assert rejected["record"].str.contains("Yoga").any()
    assert rejected["line"].ge(2).all()


def test_missing_days_are_counted_not_filled(lossy) -> None:
    summary = lossy["result"].summary.set_index("source")
    # One athlete over 1 to 5 October: surveys cover days 1 to 3, the only session left is day 5.
    assert summary.loc["sessions", "missing_athlete_days"] == 4
    assert summary.loc["wellness", "missing_athlete_days"] == 2
    assert len(lossy["sessions"]) == 1
    assert len(lossy["wellness"]) == 3


def test_marking_a_survey_incomplete_is_logged(lossy) -> None:
    changes = lossy["result"].corrections
    assert (changes["rule"] == "survey_marked_incomplete").sum() == 2
    assert lossy["result"].summary.set_index("source").loc["wellness", "values_set_missing"] == 2


def _write_minimal_sources(raw: Path, **overrides: str) -> None:
    files = {
        "athletes": "athlete_id\nP01\n",
        "schedule": "game_id,date\nG001,2025-10-04\n",
        "sessions": SESSIONS + _session(1),
        "wellness": WELLNESS + _survey(1),
        "testing_long": "test_session_id,date,athlete_id,metric_name,trial_number,value,unit\n",
        "movement_trials": "movement_trial_id,date,athlete_id\n",
        "game_performance": "game_id,date,athlete_id,efg_pct,minutes\n",
    } | overrides
    raw.mkdir()
    for name, text in files.items():
        (raw / f"{name}.csv").write_text(text)


def test_missing_column_stops_the_run_and_names_it(tmp_path) -> None:
    _write_minimal_sources(tmp_path / "raw", game_performance="game_id,date,efg_pct\n")
    with pytest.raises(ValueError, match="game_performance.csv is missing required columns: athlete_id"):
        clean_sources(tmp_path / "raw", tmp_path / "clean", tmp_path / "quality")


def test_unknown_length_unit_is_rejected_not_read_as_centimetres(tmp_path) -> None:
    header = "test_session_id,date,athlete_id,metric_name,trial_number,value,unit\n"
    rows = "".join(f"T1,2025-10-01,P01,jump_height_cm,{n},{value},{unit}\n"
                   for n, value, unit in [(1, "500", "mm"), (2, "20", "in")])
    _write_minimal_sources(tmp_path / "raw", testing_long=header + rows)
    result = clean_sources(tmp_path / "raw", tmp_path / "clean", tmp_path / "quality")
    assert result.rejected["reason"].tolist() == ["unknown_unit"]
    assert result.frames["testing_long"]["value"].tolist() == [50.8]


def test_percent_sign_is_only_accepted_where_a_fraction_belongs(tmp_path) -> None:
    games = "game_id,date,athlete_id,efg_pct,minutes\nG001,2025-10-04,P01,50%,30%\n"
    _write_minimal_sources(tmp_path / "raw", game_performance=games)
    result = clean_sources(tmp_path / "raw", tmp_path / "clean", tmp_path / "quality")
    game = result.frames["game_performance"].iloc[0]
    assert game["efg_pct"] == 0.5
    assert pd.isna(game["minutes"])
    assert "set_missing_non_numeric_value" in set(result.corrections["rule"])


def test_empty_source_keeps_its_columns(tmp_path) -> None:
    _write_minimal_sources(tmp_path / "raw")
    clean_sources(tmp_path / "raw", tmp_path / "clean", tmp_path / "quality")
    assert (tmp_path / "clean" / "movement_trials.csv").read_text() == "movement_trial_id,date,athlete_id\n"


def test_optional_empty_value_stays_empty_without_a_log_entry(lossy) -> None:
    assert lossy["game_performance"]["efg_pct"].isna().all()
    assert not (lossy["result"].corrections["source"] == "game_performance").any()
