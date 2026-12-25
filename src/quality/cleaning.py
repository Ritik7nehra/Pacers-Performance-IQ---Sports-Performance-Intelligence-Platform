"""Turn source exports into clean tables and record what happened to every row.

Rules, in order:

1. Read every file as text, so nothing is guessed at load time.
2. Standardise what has one safe meaning: ID spelling, known date formats,
   units, decimal commas, percent signs and category labels. Log each change.
3. Reject rows that cannot be tied to a real athlete, game and day.
4. Impossible values: reject the row if a valid copy of the same record exists.
   Otherwise blank the value if it may be missing, else reject the row.
5. Count exact re-sends once, then keep only the latest version of each record.

The data contracts run afterwards as an independent gate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from src.config import load_config
from src.paths import CLEAN_DIR, CONFIG_DIR, QUALITY_DIR, RAW_DIR

# The only date layouts the sources are documented to use. Slash dates are US month-first.
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y")
ATHLETE_PATTERN = re.compile(r"^P-?(\d{1,2})$")
SESSION_TYPES = {name.lower(): name for name in ["Game", "Practice", "Strength", "Recovery", "Shootaround", "Off"]}
TO_CM = {"in": 2.54, "m": 100.0}


@dataclass(frozen=True)
class Column:
    kind: str = "number"  # number | integer | athlete | date | session_type | text
    low: float | None = None
    high: float | None = None
    nullable: bool = True
    exclusive_low: bool = False
    fraction: bool = False  # may be written as a percentage


@dataclass(frozen=True)
class Source:
    files: tuple[str, ...]
    key: tuple[str, ...]
    columns: dict[str, Column]
    sort: tuple[str, ...] = ()
    optional_files: tuple[str, ...] = ()
    version_column: str | None = None  # read for ordering, not written out


ID = Column("athlete", nullable=False)
DAY = Column("date", nullable=False)
TEXT = Column("text")
LOAD = Column(low=0, nullable=False)
RATING = Column(low=1, high=10)
COUNT = Column(low=0)

SOURCES: dict[str, Source] = {
    "athletes": Source(("athletes.csv",), ("athlete_id",), {
        "athlete_id": ID, "height_cm": Column(low=0), "mass_kg": Column(low=0)}),
    "schedule": Source(("schedule.csv",), ("game_id",), {"date": DAY, "game_number": Column("integer", low=1)}),
    "sessions": Source(("sessions.csv",), ("athlete_id", "date"), {
        "date": DAY, "athlete_id": ID, "session_type": Column("session_type", nullable=False),
        "session_minutes": Column(low=0, high=240, nullable=False), "session_rpe": Column(low=0, high=10, nullable=False),
        "srpe_load_au": LOAD, "external_load_au": LOAD, "high_accel_count": COUNT, "high_decel_count": COUNT,
        "jump_count": COUNT, "high_speed_distance_m": COUNT,
    }, sort=("athlete_id", "date"), optional_files=("sessions_late.csv",)),
    "wellness": Source(("wellness.csv",), ("athlete_id", "date"), {
        "date": DAY, "athlete_id": ID, "sleep_hours": Column(low=0, high=16), "sleep_quality_1_10": RATING,
        "fatigue_1_10": RATING, "soreness_1_10": RATING, "stress_1_10": RATING, "mood_1_10": RATING,
        "survey_complete": Column("integer", low=0, high=1, nullable=False),
    }, sort=("athlete_id", "date"), version_column="submitted_at"),
    "testing_long": Source(("testing_long.csv",), ("test_session_id", "metric_name", "trial_number"), {
        "date": DAY, "athlete_id": ID, "trial_number": Column("integer", low=1, nullable=False),
        "value": Column(low=0, nullable=False, exclusive_low=True),
    }),
    "movement_trials": Source(("movement_trials.csv",), ("movement_trial_id",), {
        "date": DAY, "athlete_id": ID, "trial_number": Column("integer", low=1),
        **{name: Column() for name in [
            "knee_flexion_left_deg", "knee_flexion_right_deg", "hip_flexion_left_deg", "hip_flexion_right_deg",
            "trunk_lean_deg", "knee_separation_ratio", "landing_asymmetry_pct", "contact_time_ms"]},
        "movement_quality_score": Column(low=0, high=100), "pose_confidence": Column(low=0, high=1),
    }),
    "game_performance": Source(("game_performance.csv",), ("game_id", "athlete_id"), {
        "date": DAY, "athlete_id": ID, "minutes": Column(low=0, high=64), "efg_pct": Column(low=0, high=1.5, fraction=True),
        "usage_rate": Column(low=0, high=1, fraction=True),
        **{name: Column() for name in [
            "points", "assists", "rebounds", "turnovers", "deflections", "estimated_possessions",
            "performance_index_per36"]},
    }),
}

# Survey answers that must be present for a survey to count as complete.
REQUIRED_ANSWERS = ("sleep_hours", "fatigue_1_10", "soreness_1_10")


@dataclass
class Row:
    file: str
    file_order: int
    line: int
    raw: dict[str, str]
    values: dict[str, object] = field(default_factory=dict)
    changes: list[tuple[str, str, str, str]] = field(default_factory=list)  # column, rule, before, after
    identity_error: str | None = None
    value_errors: dict[str, str] = field(default_factory=dict)  # column -> reason


@dataclass
class CleaningResult:
    frames: dict[str, pd.DataFrame]
    rejected: pd.DataFrame
    corrections: pd.DataFrame
    summary: pd.DataFrame


def parse_athlete_id(text: str) -> str | None:
    match = ATHLETE_PATTERN.match(text.strip().upper())
    return f"P{int(match.group(1)):02d}" if match else None


def parse_date(text: str) -> date | None:
    for layout in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), layout).date()
        except ValueError:
            continue
    return None


def parse_number(text: str) -> tuple[float | None, str | None]:
    """Value and the rule used to read it. Raises ValueError when it is not a number."""
    stripped = text.strip()
    if stripped == "":
        return None, None
    rule = None
    if re.fullmatch(r"-?\d+,\d{1,2}", stripped):  # "1,234" could be a thousand
        stripped, rule = stripped.replace(",", "."), "decimal_comma"
    if stripped.endswith("%"):
        return round(float(stripped[:-1]) / 100, 6), "percent_to_fraction"
    value = float(stripped)
    if not math.isfinite(value):
        raise ValueError(text)
    return value, rule


def _convert_units(row: Row, name: str) -> None:
    """Unit mix-ups that can only mean one thing."""
    value = row.values.get(name)
    if value is None:
        return
    if name == "sleep_hours" and 120 <= value <= 960:  # 2 to 16 hours written as minutes
        converted = round(value / 60, 2)
        row.changes.append((name, "minutes_to_hours", row.raw[name], str(converted)))
        row.values[name] = converted
    if name != "value" or not row.raw.get("metric_name", "").endswith("_cm"):
        return
    unit = row.raw.get("unit", "")
    if unit not in (*TO_CM, "cm"):
        row.value_errors[name] = "unknown_unit"
    elif unit in TO_CM:
        converted = round(value * TO_CM[unit], 4)
        row.changes.append((name, "unit_to_cm", f"{row.raw[name]} {unit}", f"{converted} cm"))
        row.values[name], row.values["unit"] = converted, "cm"


def _parse(row: Row, columns: dict[str, Column]) -> None:
    for name, text in row.raw.items():
        spec = columns.get(name, TEXT)
        if spec.kind == "text":
            row.values.setdefault(name, text if text != "" else None)
        elif spec.kind == "athlete":
            parsed = parse_athlete_id(text)
            row.values[name] = parsed or text
            if parsed is None:
                row.identity_error = "unknown_athlete"
            elif parsed != text:
                row.changes.append((name, "athlete_id_format", text, parsed))
        elif spec.kind == "date":
            parsed_day = parse_date(text)
            row.values[name] = parsed_day.isoformat() if parsed_day else text
            if parsed_day is None:
                row.identity_error = row.identity_error or "unparseable_date"
            elif parsed_day.isoformat() != text:
                row.changes.append((name, "date_format", text, parsed_day.isoformat()))
        elif spec.kind == "session_type":
            label = SESSION_TYPES.get(text.strip().lower())
            row.values[name] = label or text
            if label is None:
                row.value_errors[name] = "unknown_category"
            elif label != text:
                row.changes.append((name, "category_label", text, label))
        else:
            try:
                value, rule = parse_number(text)
                if rule == "percent_to_fraction" and not spec.fraction:
                    raise ValueError(text)
            except ValueError:
                row.values[name], row.value_errors[name] = None, "non_numeric_value"
                continue
            row.values[name] = value
            if rule:
                row.changes.append((name, rule, text, str(value)))
            _convert_units(row, name)
            if name in row.value_errors:
                continue
            value = row.values[name]
            if value is None:
                if not spec.nullable:
                    row.value_errors[name] = "missing_required_value"
                continue
            too_low = spec.low is not None and (value <= spec.low if spec.exclusive_low else value < spec.low)
            if too_low or (spec.high is not None and value > spec.high):
                row.value_errors[name] = "out_of_range"


def _read(source: Source, raw_dir: Path) -> tuple[list[str], list[Row]]:
    """Column names and rows of one source. A file without the columns cleaning needs stops the run."""
    needed = {*source.key, *(name for name, spec in source.columns.items() if not spec.nullable)}
    header: list[str] = []
    rows: list[Row] = []
    for order, name in enumerate([*source.files, *source.optional_files]):
        path = raw_dir / name
        if not path.exists():
            if name in source.optional_files:
                continue
            raise FileNotFoundError(f"Required input is missing: {path}. Run `python -m src.run_pipeline`.")
        table = pd.read_csv(path, dtype=str, keep_default_na=False)
        absent = sorted(needed - set(table.columns))
        if absent:
            raise ValueError(f"{name} is missing required columns: {', '.join(absent)}")
        header = header or list(table.columns)
        rows += [Row(name, order, line, record) for line, record in enumerate(table.to_dict("records"), start=2)]
    return header, rows


class SourceCleaner:
    def __init__(self, name: str, source: Source) -> None:
        self.name, self.source = name, source
        self.rejected: list[dict] = []
        self.corrections: list[dict] = []

    def reject(self, row: Row, reason: str) -> None:
        self.rejected.append({"source": self.name, "file": row.file, "line": row.line, "reason": reason,
                              "record": json.dumps(row.raw, ensure_ascii=False)})

    def _resolve_bad_values(self, group: list[Row]) -> list[Row]:
        valid = [row for row in group if not row.value_errors]
        if valid:
            for row in group:
                if row.value_errors:
                    self.reject(row, next(iter(row.value_errors.values())))
            return valid
        kept = []
        for row in group:
            if not all(self.source.columns[c].nullable for c in row.value_errors):
                self.reject(row, next(iter(row.value_errors.values())))
                continue
            for column, reason in row.value_errors.items():
                row.changes.append((column, f"set_missing_{reason}", row.raw[column], ""))
                row.values[column] = None
            kept.append(row)
        return kept

    def _latest_version(self, group: list[Row]) -> Row:
        version = self.source.version_column
        distinct: list[Row] = []
        seen: set[tuple] = set()
        for row in group:
            fingerprint = tuple(sorted((k, str(v)) for k, v in row.values.items()))
            if fingerprint in seen:
                self.reject(row, "exact_duplicate")
            else:
                seen.add(fingerprint)
                distinct.append(row)
        winner = max(distinct, key=lambda r: (r.raw.get(version, "") if version else "", r.file_order, r.line))
        for row in distinct:
            if row is not winner:
                self.reject(row, "superseded_version")
        return winner

    def _check_survey_is_complete(self, row: Row) -> None:
        if self.name != "wellness" or row.values.get("survey_complete") != 1:
            return
        if any(row.values.get(column) is None for column in REQUIRED_ANSWERS):
            row.changes.append(("survey_complete", "survey_marked_incomplete", row.raw["survey_complete"], "0"))
            row.values["survey_complete"] = 0.0

    def clean(self, header: list[str], rows: list[Row], athletes: set[str], games: set[str],
              season: tuple[str, str]) -> pd.DataFrame:
        groups: dict[tuple, list[Row]] = {}
        for row in rows:
            _parse(row, self.source.columns)
            if row.identity_error is None and self.name != "athletes":
                if "athlete_id" in row.values and row.values["athlete_id"] not in athletes:
                    row.identity_error = "unknown_athlete"
                elif self.name == "game_performance" and row.values["game_id"] not in games:
                    row.identity_error = "unknown_game"
                elif "date" in row.values and not season[0] <= row.values["date"] <= season[1]:
                    row.identity_error = "date_outside_season"
            if row.identity_error:
                self.reject(row, row.identity_error)
                continue
            groups.setdefault(tuple(row.values[k] for k in self.source.key), []).append(row)

        kept = []
        for group in groups.values():
            survivors = self._resolve_bad_values(group)
            if survivors:
                kept.append(self._latest_version(survivors))
        kept.sort(key=lambda r: (r.file_order, r.line))
        if self.source.sort:
            kept.sort(key=lambda r: tuple(r.values[c] for c in self.source.sort))
        for row in kept:
            self._check_survey_is_complete(row)
            self.corrections += [
                {"source": self.name, "file": row.file, "line": row.line, "column": column, "rule": rule,
                 "before": before, "after": after}
                for column, rule, before, after in row.changes
            ]
        return self._frame(header, kept)

    def _frame(self, header: list[str], kept: list[Row]) -> pd.DataFrame:
        header = [c for c in header if c != self.source.version_column]
        frame = pd.DataFrame([{c: row.values.get(c) for c in header} for row in kept], columns=header)
        for column, spec in self.source.columns.items():
            if column in frame.columns and spec.kind in ("number", "integer"):
                dtype = "int64" if spec.kind == "integer" else "float64"
                frame[column] = pd.to_numeric(frame[column]).astype(dtype)
        return frame


def _missing_athlete_days(frames: dict[str, pd.DataFrame], name: str) -> int | None:
    """Athlete-days with no record at all. Only meaningful for the daily sources."""
    if name not in ("sessions", "wellness"):
        return None
    # The calendar both daily sources should cover: first to last day seen in either.
    dates = pd.concat([frames["sessions"]["date"], frames["wellness"]["date"]])
    if dates.empty:
        return None
    expected = len(pd.date_range(dates.min(), dates.max(), freq="D")) * len(frames["athletes"])
    return expected - len(frames[name].drop_duplicates(["athlete_id", "date"]))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_sources(
    raw_dir: Path = RAW_DIR,
    clean_dir: Path = CLEAN_DIR,
    quality_dir: Path = QUALITY_DIR,
    config_path: Path | None = None,
) -> CleaningResult:
    """Clean every source, write the clean tables and the quality records."""
    config = load_config(config_path or CONFIG_DIR / "settings.yaml")
    season = (str(config["data"]["start_date"]), str(config["data"]["end_date"]))
    clean_dir.mkdir(parents=True, exist_ok=True)
    quality_dir.mkdir(parents=True, exist_ok=True)

    frames: dict[str, pd.DataFrame] = {}
    rejected, corrections, summary, manifest = [], [], [], {}
    athletes: set[str] = set()
    games: set[str] = set()
    # Reference tables come first: the others are checked against them.
    for name, source in SOURCES.items():
        header, rows = _read(source, raw_dir)
        cleaner = SourceCleaner(name, source)
        frame = cleaner.clean(header, rows, athletes, games, season)
        frames[name] = frame
        if name == "athletes":
            athletes = set(frame["athlete_id"])
        if name == "schedule":
            games = set(frame["game_id"])

        output = clean_dir / f"{name}.csv"
        frame.to_csv(output, index=False)
        rejected += cleaner.rejected
        corrections += cleaner.corrections
        inputs = [f for f in [*source.files, *source.optional_files] if (raw_dir / f).exists()]
        late = {(r.file, r.line) for r in rows if r.file in source.optional_files}
        late_rejected = {(r["file"], r["line"]) for r in cleaner.rejected}
        summary.append({
            "source": name,
            "files": " + ".join(inputs),
            "rows_received": len(rows),
            "rows_rejected": len(cleaner.rejected),
            "rows_clean": len(frame),
            "late_rows_merged": len(late - late_rejected),
            "values_corrected": sum(not c["rule"].startswith("set_missing") for c in cleaner.corrections),
            "values_set_missing": sum(c["rule"].startswith("set_missing") for c in cleaner.corrections),
        })
        manifest[name] = {
            "inputs": {f: _sha256(raw_dir / f) for f in inputs},
            "output": _sha256(output),
            "rows_received": len(rows),
            "rows_clean": len(frame),
        }

    summary_frame = pd.DataFrame(summary)
    missing = [_missing_athlete_days(frames, name) for name in summary_frame["source"]]
    summary_frame["missing_athlete_days"] = pd.array(missing, dtype="Int64")
    rejected_frame = pd.DataFrame(rejected, columns=["source", "file", "line", "reason", "record"])
    corrections_frame = pd.DataFrame(corrections, columns=["source", "file", "line", "column", "rule", "before", "after"])

    rejected_frame.to_csv(quality_dir / "rejected_rows.csv", index=False)
    corrections_frame.to_csv(quality_dir / "corrections.csv", index=False)
    summary_frame.to_csv(quality_dir / "cleaning_summary.csv", index=False)
    (quality_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    history = summary_frame.drop(columns="files")
    history.insert(0, "run_at", datetime.now(UTC).isoformat(timespec="seconds"))
    history["output_sha256"] = [manifest[name]["output"] for name in history["source"]]
    history_path = quality_dir / "run_history.csv"
    history.to_csv(history_path, mode="a", header=not history_path.exists(), index=False)

    return CleaningResult(frames, rejected_frame, corrections_frame, summary_frame)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean the source files and record what changed.")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--clean-dir", type=Path, default=CLEAN_DIR)
    parser.add_argument("--quality-dir", type=Path, default=QUALITY_DIR)
    args = parser.parse_args()
    result = clean_sources(args.raw_dir, args.clean_dir, args.quality_dir)
    print(result.summary.drop(columns="files").to_string(index=False))


if __name__ == "__main__":
    main()
