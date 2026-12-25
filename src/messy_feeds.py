"""Write the simulated season as imperfect source exports.

Real feeds arrive with re-sent rows, hand-typed IDs, several date and number
formats, mixed units and late batches. This module adds those problems on
purpose and records every one, so the cleaning step can be checked against a
known answer. The record goes to the simulator's answer-key folder; nothing in
the cleaning step reads it.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config
from src.generate_demo_data import simulate
from src.paths import CONFIG_DIR, GROUND_TRUTH_DIR, RAW_DIR

LATE_SESSIONS_FILE = "sessions_late.csv"
FAULTS_FILE = "injected_faults.csv"
# Keeps the fault random stream separate from the season's, so faults never change the season itself.
SEED_OFFSET = 10_000


def _as_text(frame: pd.DataFrame) -> pd.DataFrame:
    """Every cell exactly as the clean CSV writer would print it."""
    printable = frame.copy()
    for column in printable.columns:
        if pd.api.types.is_datetime64_any_dtype(printable[column]):
            printable[column] = printable[column].dt.strftime("%Y-%m-%d")
    return pd.read_csv(StringIO(printable.to_csv(index=False)), dtype=str, keep_default_na=False)


class Feed:
    """One source table being made imperfect. Each original row gets at most one kind of fault."""

    def __init__(self, frame: pd.DataFrame, rng: np.random.Generator, rate: float) -> None:
        self.rows: list[dict[str, str]] = _as_text(frame).to_dict("records")
        self.columns = list(frame.columns)
        self.rng, self.rate = rng, rate
        self.untouched = set(range(len(self.rows)))
        self.faults: dict[int, list[tuple[str, str, str]]] = {}  # row -> (outcome, rule, column)
        self.before: dict[int, list[tuple[dict, list]]] = {}
        self.after: dict[int, list[tuple[dict, list]]] = {}
        self.late: set[int] = set()

    def pick(self, eligible: Callable[[dict], bool] = lambda row: True, share: float = 1.0) -> list[int]:
        if self.rate <= 0:
            return []
        candidates = sorted(i for i in self.untouched if eligible(self.rows[i]))
        size = min(len(candidates), max(3, round(self.rate * share * len(self.rows))))
        chosen = sorted(int(i) for i in self.rng.choice(candidates, size=size, replace=False))
        self.untouched -= set(chosen)
        return chosen

    def edit(self, column: str, rule: str, change: Callable[[str], str], **kwargs) -> None:
        eligible = kwargs.pop("eligible", lambda row: row[column] != "")
        for i in self.pick(eligible, **kwargs):
            self.rows[i] = {**self.rows[i], column: change(self.rows[i][column])}
            self.faults.setdefault(i, []).append(("corrected", rule, column))

    def add_junk(self, reason: str, changes: dict[str, str], share: float = 0.25) -> None:
        """An extra row that should be rejected, inserted after a genuine one."""
        for i in self.pick(share=share):
            junk = {**self.rows[i], **changes}
            self.after.setdefault(i, []).append((junk, [("rejected", reason, "")]))

    def resend(self, share: float = 1.0) -> None:
        for i in self.pick(share=share):
            self.after.setdefault(i, []).append((dict(self.rows[i]), [("rejected", "exact_duplicate", "")]))

    def files(self, name: str, late_name: str | None = None) -> tuple[dict[str, list[dict]], list[dict]]:
        """Rows per output file, and where every injected fault ended up."""
        ordered: dict[str, list[tuple[dict, list]]] = {f: [] for f in [name, late_name] if f}
        for i, row in enumerate(self.rows):
            target = late_name if i in self.late else name
            ordered[target].extend(
                [*self.before.get(i, []), (row, self.faults.get(i, [])), *self.after.get(i, [])]
            )
        # A few rows are sent again with the late batch: in both files, to be counted once.
        if late_name:
            overlap = self.pick(share=0.25)
            ordered[late_name].extend(
                (dict(self.rows[i]), [("rejected", "exact_duplicate", "")]) for i in overlap
            )

        files, log = {}, []
        for file_name, entries in ordered.items():
            files[file_name] = [row for row, _ in entries]
            for line, (_, faults) in enumerate(entries, start=2):  # line 1 is the header
                log += [
                    {"file": file_name, "line": line, "outcome": outcome, "rule": rule, "column": column}
                    for outcome, rule, column in faults
                ]
        return files, log


def _athlete_variant(rng: np.random.Generator) -> Callable[[str], str]:
    def change(value: str) -> str:
        number = int(value[1:])
        return [value.lower(), f"P-{number:02d}", f" {value} ", f"p{number}"][rng.integers(4)]

    return change


def _date_variant(rng: np.random.Generator) -> Callable[[str], str]:
    def change(value: str) -> str:
        return pd.Timestamp(value).strftime(["%m/%d/%Y", "%d-%b-%Y"][rng.integers(2)])

    return change


def _wellness(frame: pd.DataFrame, rng: np.random.Generator, rate: float) -> Feed:
    feed = Feed(frame, rng, rate)
    feed.columns = [*feed.columns, "submitted_at"]
    feed.rows = [{**row, "submitted_at": f"{row['date']}T07:30:00"} for row in feed.rows]

    # Athletes who resubmit: the first answer is wrong, the later one is the real one.
    for i in feed.pick(lambda row: row["survey_complete"] == "1"):
        fatigue = float(feed.rows[i]["fatigue_1_10"])
        wrong = fatigue + 2 if fatigue <= 8 else fatigue - 2
        first = {**feed.rows[i], "fatigue_1_10": str(round(wrong, 2)),
                 "submitted_at": feed.rows[i]["submitted_at"].replace("07:30", "06:40")}
        feed.before.setdefault(i, []).append((first, [("rejected", "superseded_version", "")]))

    feed.edit("athlete_id", "athlete_id_format", _athlete_variant(rng))
    feed.edit("date", "date_format", _date_variant(rng))
    feed.edit("sleep_hours", "decimal_comma", lambda v: v.replace(".", ","), eligible=lambda r: "." in r["sleep_hours"])
    feed.edit("sleep_hours", "minutes_to_hours", lambda v: f"{float(v) * 60:.1f}")
    feed.resend()
    feed.add_junk("unknown_athlete", {"athlete_id": "P99"})
    feed.add_junk("unknown_athlete", {"athlete_id": "TEST01"})
    feed.add_junk("unparseable_date", {"date": "31/02/2026"})
    feed.add_junk("date_outside_season", {"date": "2031-01-01"})
    return feed


def _sessions(frame: pd.DataFrame, rng: np.random.Generator, rate: float) -> Feed:
    feed = Feed(frame, rng, rate)
    feed.edit("athlete_id", "athlete_id_format", _athlete_variant(rng))
    feed.edit("session_type", "category_label",
              lambda v: [v.upper(), f"{v.lower()} ", f" {v}"][rng.integers(3)])
    feed.late = set(feed.pick(share=3.0))
    feed.resend()
    feed.add_junk("out_of_range", {"external_load_au": "-999"})
    return feed


def _testing(frame: pd.DataFrame, rng: np.random.Generator, rate: float) -> Feed:
    feed = Feed(frame, rng, rate)
    for unit, factor, digits in [("in", 1 / 2.54, 7), ("m", 1 / 100, 8)]:
        for i in feed.pick(lambda row: row["metric_name"].endswith("_cm")):
            value = float(feed.rows[i]["value"]) * factor
            feed.rows[i] = {**feed.rows[i], "value": f"{value:.{digits}f}", "unit": unit}
            feed.faults.setdefault(i, []).append(("corrected", "unit_to_cm", "value"))
    feed.edit("athlete_id", "athlete_id_format", _athlete_variant(rng))
    feed.resend()
    feed.add_junk("non_numeric_value", {"value": "ERR"})
    feed.add_junk("out_of_range", {"value": "0"})
    return feed


def _movement(frame: pd.DataFrame, rng: np.random.Generator, rate: float) -> Feed:
    feed = Feed(frame, rng, rate)
    feed.edit("athlete_id", "athlete_id_format", _athlete_variant(rng))
    feed.edit("date", "date_format", _date_variant(rng))
    feed.resend()
    feed.add_junk("out_of_range", {"pose_confidence": "1.7"}, share=1.0)
    return feed


def _games(frame: pd.DataFrame, rng: np.random.Generator, rate: float) -> Feed:
    feed = Feed(frame, rng, rate)
    feed.edit("athlete_id", "athlete_id_format", _athlete_variant(rng))
    feed.edit("efg_pct", "percent_to_fraction", lambda v: f"{float(v) * 100:.1f}%")
    feed.resend()
    feed.add_junk("unknown_game", {"game_id": "G999"}, share=0.5)
    feed.add_junk("unknown_athlete", {"athlete_id": "P99"}, share=0.5)
    return feed


def export(
    raw_dir: Path = RAW_DIR,
    truth_dir: Path | None = None,
    config_path: Path | None = None,
    fault_rate: float | None = None,
) -> pd.DataFrame:
    """Simulate the configured season, write messy exports, return the list of faults."""
    config = load_config(config_path or CONFIG_DIR / "settings.yaml")
    rate = float(config["messy_feeds"]["fault_rate"] if fault_rate is None else fault_rate)
    truth_dir = truth_dir or (GROUND_TRUTH_DIR if raw_dir == RAW_DIR else raw_dir.parent / "ground_truth")
    raw_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)

    season = simulate(config["data"])
    rng = np.random.default_rng(int(config["data"]["seed"]) + SEED_OFFSET)

    # Reference tables are the master lists that cleaning checks against, so they stay as they are.
    for name in ["athletes", "schedule"]:
        _as_text(season[name]).to_csv(raw_dir / f"{name}.csv", index=False)
    season["ground_truth_events"].assign(date=lambda f: f["date"].dt.strftime("%Y-%m-%d")).to_csv(
        truth_dir / "ground_truth_events.csv", index=False
    )

    log: list[dict] = []
    builders = [
        ("wellness", _wellness), ("sessions", _sessions), ("testing_long", _testing),
        ("movement_trials", _movement), ("game_performance", _games),
    ]
    for name, build in builders:
        feed = build(season[name], rng, rate)
        late_name = LATE_SESSIONS_FILE if name == "sessions" else None
        files, faults = feed.files(f"{name}.csv", late_name)
        for file_name, rows in files.items():
            pd.DataFrame(rows, columns=feed.columns).to_csv(raw_dir / file_name, index=False)
        if late_name:
            log += [{"file": late_name, "line": line, "outcome": "merged", "rule": "late_arrival", "column": ""}
                    for line in range(2, 2 + len(feed.late))]
        log += faults

    faults_table = pd.DataFrame(log)
    faults_table.to_csv(truth_dir / FAULTS_FILE, index=False)
    return faults_table


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the synthetic season as imperfect source files.")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    args = parser.parse_args()
    faults = export(args.raw_dir)
    print(f"Wrote source files to {args.raw_dir} with {len(faults):,} injected problems:")
    print(faults.groupby(["rule"]).size().to_string())


if __name__ == "__main__":
    main()
