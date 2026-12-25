from __future__ import annotations

import argparse
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config
from src.metrics import movement_quality_score
from src.paths import CONFIG_DIR, RAW_DIR


@dataclass(frozen=True)
class AthleteProfile:
    athlete_id: str
    display_name: str
    position_group: str
    role_tier: str
    dominant_side: str
    height_cm: float
    mass_kg: float
    base_minutes: float
    cmj_base: float
    rsi_base: float
    power_base: float


def _clip(value: float, lower: float, upper: float) -> float:
    return float(np.clip(value, lower, upper))


def _round_frame(frame: pd.DataFrame, decimals: int = 3) -> pd.DataFrame:
    numeric = frame.select_dtypes(include=["number"]).columns
    frame[numeric] = frame[numeric].round(decimals)
    return frame


def build_roster(rng: np.random.Generator, roster_size: int) -> tuple[list[AthleteProfile], pd.DataFrame]:
    groups = (["Guard"] * 5 + ["Wing"] * 5 + ["Big"] * 5)[:roster_size]
    base_minutes_template = [34, 33, 31, 29, 28, 26, 24, 22, 18, 15, 11, 8, 5, 2, 0]
    role_tiers = ["Core"] * 4 + ["Rotation"] * 6 + ["Development"] * max(0, roster_size - 10)
    profiles: list[AthleteProfile] = []
    rows: list[dict[str, object]] = []

    for idx, group in enumerate(groups):
        athlete_id = f"P{idx + 1:02d}"
        if group == "Guard":
            height = rng.normal(190, 4)
            mass = rng.normal(87, 5)
            cmj_base = rng.normal(52, 3)
            rsi_base = rng.normal(0.55, 0.05)
            power_base = rng.normal(58, 3)
        elif group == "Wing":
            height = rng.normal(200, 4)
            mass = rng.normal(98, 6)
            cmj_base = rng.normal(55, 3)
            rsi_base = rng.normal(0.58, 0.05)
            power_base = rng.normal(60, 3)
        else:
            height = rng.normal(209, 4)
            mass = rng.normal(111, 7)
            cmj_base = rng.normal(48, 3)
            rsi_base = rng.normal(0.50, 0.04)
            power_base = rng.normal(55, 3)

        profile = AthleteProfile(
            athlete_id=athlete_id,
            display_name=f"Athlete {idx + 1:02d}",
            position_group=group,
            role_tier=role_tiers[idx] if idx < len(role_tiers) else "Development",
            dominant_side="Right" if rng.random() < 0.82 else "Left",
            height_cm=float(height),
            mass_kg=float(mass),
            base_minutes=float(base_minutes_template[idx]),
            cmj_base=float(cmj_base),
            rsi_base=float(rsi_base),
            power_base=float(power_base),
        )
        profiles.append(profile)
        rows.append(
            {
                "athlete_id": profile.athlete_id,
                "display_name": profile.display_name,
                "position_group": profile.position_group,
                "role_tier": profile.role_tier,
                "dominant_side": profile.dominant_side,
                "height_cm": profile.height_cm,
                "mass_kg": profile.mass_kg,
                "data_classification": "synthetic_deidentified_demo",
            }
        )

    return profiles, _round_frame(pd.DataFrame(rows), 1)


def build_schedule(dates: pd.DatetimeIndex, rng: np.random.Generator) -> pd.DataFrame:
    game_indices: list[int] = []
    cursor = 2
    while cursor < len(dates):
        game_indices.append(cursor)
        cursor += int(rng.choice([2, 2, 3, 3, 3, 4]))

    rows: list[dict[str, object]] = []
    for sequence, date_idx in enumerate(game_indices, start=1):
        rows.append(
            {
                "game_id": f"G{sequence:03d}",
                "date": dates[date_idx],
                "opponent_code": f"OPP-{(sequence - 1) % 29 + 1:02d}",
                "location": "Home" if sequence % 2 else "Away",
                "game_number": sequence,
            }
        )
    return pd.DataFrame(rows)


def assign_day_type(
    dates: pd.DatetimeIndex,
    schedule: pd.DataFrame,
    rng: np.random.Generator,
) -> dict[pd.Timestamp, str]:
    game_dates = set(pd.to_datetime(schedule["date"]))
    day_type: dict[pd.Timestamp, str] = {}
    for date in dates:
        if date in game_dates:
            day_type[date] = "Game"
        elif date - pd.Timedelta(days=1) in game_dates:
            day_type[date] = "Recovery"
        elif date + pd.Timedelta(days=1) in game_dates:
            day_type[date] = "Shootaround"
        elif date.dayofweek == 6 and rng.random() < 0.60:
            day_type[date] = "Off"
        else:
            day_type[date] = str(rng.choice(["Practice", "Practice", "Strength", "Off"], p=[0.48, 0.22, 0.20, 0.10]))
    return day_type


def build_sessions(
    profiles: Iterable[AthleteProfile],
    dates: pd.DatetimeIndex,
    schedule: pd.DataFrame,
    day_type: dict[pd.Timestamp, str],
    rng: np.random.Generator,
) -> pd.DataFrame:
    game_lookup = {pd.Timestamp(row.date): row.game_id for row in schedule.itertuples(index=False)}
    rows: list[dict[str, object]] = []

    session_defaults = {
        "Practice": (90, 6.0, 6.2),
        "Strength": (60, 5.2, 4.8),
        "Recovery": (40, 2.5, 2.1),
        "Shootaround": (50, 3.2, 2.8),
        "Off": (0, 0.0, 0.0),
    }

    for profile in profiles:
        position_accel = {"Guard": 1.18, "Wing": 1.02, "Big": 0.84}[profile.position_group]
        position_jump = {"Guard": 0.90, "Wing": 1.06, "Big": 1.20}[profile.position_group]
        role_factor = 0.55 + min(profile.base_minutes, 34.0) / 52.0

        for date in dates:
            kind = day_type[date]
            game_id = game_lookup.get(date)
            if kind == "Game":
                if profile.base_minutes <= 0:
                    minutes = 0.0
                else:
                    availability_draw = rng.random()
                    if availability_draw < 0.035:
                        minutes = 0.0
                    else:
                        minutes = _clip(rng.normal(profile.base_minutes, 4.0), 0.0, 42.0)
                duration = minutes
                session_rpe = _clip(rng.normal(7.6, 0.8) + minutes / 80.0, 0.0, 10.0) if minutes > 0 else 0.0
                intensity = 10.5
            else:
                base_duration, base_rpe, intensity = session_defaults[kind]
                if base_duration == 0:
                    duration = 0.0
                    session_rpe = 0.0
                else:
                    duration = _clip(rng.normal(base_duration, 9.0), 15.0, 130.0)
                    session_rpe = _clip(rng.normal(base_rpe, 0.7), 1.0, 9.5)

            external_load = max(
                0.0,
                duration * intensity * (0.82 + 0.24 * role_factor) * rng.normal(1.0, 0.08),
            )
            srpe_load = duration * session_rpe
            high_accels = max(0.0, external_load / 35.0 * position_accel + rng.normal(0, 2.5))
            high_decels = max(0.0, external_load / 38.0 * position_accel + rng.normal(0, 2.5))
            jumps = max(0.0, external_load / 28.0 * position_jump + rng.normal(0, 3.0))
            high_speed_distance = max(0.0, external_load * 0.35 * position_accel + rng.normal(0, 18))

            rows.append(
                {
                    "session_id": f"{profile.athlete_id}-{date:%Y%m%d}",
                    "date": date,
                    "athlete_id": profile.athlete_id,
                    "session_type": kind,
                    "session_minutes": duration,
                    "session_rpe": session_rpe,
                    "srpe_load_au": srpe_load,
                    "external_load_au": external_load,
                    "high_accel_count": high_accels,
                    "high_decel_count": high_decels,
                    "jump_count": jumps,
                    "high_speed_distance_m": high_speed_distance,
                    "game_id": game_id,
                    "source_system": "synthetic_tracking_demo",
                }
            )

    return _round_frame(pd.DataFrame(rows), 2)


def reporting_styles(
    profiles: Iterable[AthleteProfile], seed: int, heterogeneity: float
) -> dict[str, dict[str, float]]:
    """Give each athlete a habitual level and a noisiness of self-report.

    Real athletes do not share one "normal": one habitually sleeps 7 h and rates
    fatigue high, another sleeps 8.5 h and rarely reports above 3. ``heterogeneity``
    scales how different athletes are (0 reproduces an identical-athlete roster).
    A separate random stream is used so the rest of the season is unchanged.
    """
    rng = np.random.default_rng([seed, 7919])
    styles: dict[str, dict[str, float]] = {}
    for profile in profiles:
        sleep, fatigue, soreness, stress = rng.normal(0.0, 1.0, size=4)
        spread = rng.uniform(-0.3, 0.45)
        styles[profile.athlete_id] = {
            "sleep_offset": 0.45 * heterogeneity * float(sleep),
            "fatigue_offset": 0.70 * heterogeneity * float(fatigue),
            "soreness_offset": 0.70 * heterogeneity * float(soreness),
            "stress_offset": 0.60 * heterogeneity * float(stress),
            "noise_scale": float(np.exp(heterogeneity * spread)),
        }
    return styles


def build_wellness(
    profiles: Iterable[AthleteProfile],
    dates: pd.DatetimeIndex,
    sessions: pd.DataFrame,
    schedule: pd.DataFrame,
    rng: np.random.Generator,
    styles: dict[str, dict[str, float]] | None = None,
    events: list[dict[str, object]] | None = None,
) -> pd.DataFrame:
    game_locations = {
        pd.Timestamp(row.date): row.location for row in schedule.itertuples(index=False)
    }
    rows: list[dict[str, object]] = []

    session_lookup = sessions.set_index(["athlete_id", "date"])["external_load_au"].to_dict()
    for profile in profiles:
        eligible = np.arange(25, max(26, len(dates) - 5))
        shock_count = min(5, len(eligible))
        shock_dates = set(dates[rng.choice(eligible, size=shock_count, replace=False)]) if shock_count else set()
        recent_loads: list[float] = []
        style = (styles or {}).get(
            profile.athlete_id,
            {"sleep_offset": 0.0, "fatigue_offset": 0.0, "soreness_offset": 0.0,
             "stress_offset": 0.0, "noise_scale": 1.0},
        )
        noise = style["noise_scale"]
        if events is not None:
            events.extend(
                {"athlete_id": profile.athlete_id, "date": day, "event_type": "simulated_disruption"}
                for day in sorted(shock_dates)
            )

        def report(centre, sd, offset, lo, hi, shift, noise=noise) -> float:
            """One self-reported value: habitual level + context shift + personal noise."""
            deviation = rng.normal(centre, sd) - centre
            return _clip(centre + offset + noise * deviation + shift, lo, hi)

        for date in dates:
            current_load = float(session_lookup.get((profile.athlete_id, date), 0.0))
            prior_3d = float(np.mean(recent_loads[-3:])) if recent_loads else 0.0
            prior_7d = float(np.mean(recent_loads[-7:])) if recent_loads else 0.0
            travel_penalty = 0.35 if game_locations.get(date) == "Away" else 0.0
            shock = 1.7 if date in shock_dates else 0.0

            sleep = report(7.8, 0.55, style["sleep_offset"], 4.5, 10.0,
                           -prior_3d / 1800.0 - travel_penalty - 0.35 * shock)
            sleep_quality = report(8.0, 0.8, 0.0, 1.0, 10.0, -prior_3d / 850.0 - 0.6 * shock)
            fatigue = report(2.7, 0.7, style["fatigue_offset"], 1.0, 10.0, prior_3d / 420.0 + 1.05 * shock)
            soreness = report(2.5, 0.7, style["soreness_offset"], 1.0, 10.0, prior_7d / 700.0 + 0.95 * shock)
            stress = report(2.7, 0.8, style["stress_offset"], 1.0, 10.0, travel_penalty + 0.45 * shock)
            mood = report(8.0, 0.7, 0.0, 1.0, 10.0, -0.22 * (fatigue - 3.0) - 0.18 * shock)

            complete = rng.random() >= 0.018
            if not complete:
                sleep = sleep_quality = fatigue = soreness = stress = mood = float("nan")

            rows.append(
                {
                    "date": date,
                    "athlete_id": profile.athlete_id,
                    "sleep_hours": sleep,
                    "sleep_quality_1_10": sleep_quality,
                    "fatigue_1_10": fatigue,
                    "soreness_1_10": soreness,
                    "stress_1_10": stress,
                    "mood_1_10": mood,
                    "survey_complete": int(complete),
                    "source_system": "synthetic_wellness_demo",
                }
            )
            recent_loads.append(current_load)

    return _round_frame(pd.DataFrame(rows), 2)


def build_testing(
    profiles: Iterable[AthleteProfile],
    dates: pd.DatetimeIndex,
    wellness: pd.DataFrame,
    sessions: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    wellness_lookup = wellness.set_index(["athlete_id", "date"]).to_dict("index")
    load_lookup = sessions.set_index(["athlete_id", "date"])["external_load_au"].to_dict()
    rows: list[dict[str, object]] = []

    cmj_dates = [date for date in dates if date.dayofweek in (1, 4)]
    monthly_dates = [date for date in dates if date.day <= 7 and date.dayofweek == 2]

    def add_trials(
        profile: AthleteProfile,
        date: pd.Timestamp,
        test_name: str,
        metric_name: str,
        unit: str,
        center: float,
        trial_sd: float,
        trials: int,
        device: str,
        side: str = "Bilateral",
    ) -> None:
        for trial in range(1, trials + 1):
            rows.append(
                {
                    "test_session_id": f"{profile.athlete_id}-{date:%Y%m%d}-{test_name}-{side}",
                    "date": date,
                    "athlete_id": profile.athlete_id,
                    "test_name": test_name,
                    "metric_name": metric_name,
                    "trial_number": trial,
                    "side": side,
                    "value": rng.normal(center, trial_sd),
                    "unit": unit,
                    "device": device,
                    "source_system": "synthetic_testing_demo",
                }
            )

    for profile in profiles:
        for date in cmj_dates:
            wellbeing = wellness_lookup.get((profile.athlete_id, date), {})
            fatigue = float(wellbeing.get("fatigue_1_10", 3.0))
            soreness = float(wellbeing.get("soreness_1_10", 3.0))
            if not np.isfinite(fatigue):
                fatigue = 3.0
            if not np.isfinite(soreness):
                soreness = 3.0
            prior_load = float(load_lookup.get((profile.athlete_id, date - pd.Timedelta(days=1)), 0.0))
            neuromuscular_penalty = 0.75 * (fatigue - 3.0) + 0.45 * (soreness - 3.0) + prior_load / 1400.0

            jump_height = profile.cmj_base - neuromuscular_penalty + rng.normal(0, 0.7)
            rsi_mod = profile.rsi_base - neuromuscular_penalty / 115.0 + rng.normal(0, 0.008)
            peak_power = profile.power_base - neuromuscular_penalty / 3.0 + rng.normal(0, 0.6)
            depth = 31.0 + {"Guard": -1.5, "Wing": 0.0, "Big": 2.0}[profile.position_group] + rng.normal(0, 1.1)
            braking_force = 23.5 + {"Guard": -0.5, "Wing": 0.2, "Big": 1.1}[profile.position_group] + rng.normal(0, 0.5)

            add_trials(profile, date, "CMJ", "jump_height_cm", "cm", jump_height, 0.65, 3, "dual_force_plate")
            add_trials(profile, date, "CMJ", "rsi_mod", "m/s", rsi_mod, 0.012, 3, "dual_force_plate")
            add_trials(profile, date, "CMJ", "peak_power_w_per_kg", "W/kg", peak_power, 0.75, 3, "dual_force_plate")
            add_trials(profile, date, "CMJ", "countermovement_depth_cm", "cm", depth, 0.75, 3, "dual_force_plate")
            add_trials(profile, date, "CMJ", "peak_braking_force_n_per_kg", "N/kg", braking_force, 0.35, 3, "dual_force_plate")

        for date in monthly_dates:
            speed_base = {"Guard": 1.70, "Wing": 1.76, "Big": 1.86}[profile.position_group]
            cod_base = {"Guard": 2.25, "Wing": 2.32, "Big": 2.44}[profile.position_group]
            strength_base = {"Guard": 30.0, "Wing": 32.5, "Big": 35.5}[profile.position_group]
            add_trials(profile, date, "Sprint10m", "time_s", "s", speed_base + rng.normal(0, 0.025), 0.018, 2, "timing_gates")
            add_trials(profile, date, "IMTP", "peak_force_n_per_kg", "N/kg", strength_base + rng.normal(0, 0.7), 0.45, 3, "force_plate")
            dominant_bonus = -0.025
            for side in ("Left", "Right"):
                side_adjustment = dominant_bonus if side == profile.dominant_side else 0.015
                add_trials(
                    profile,
                    date,
                    "COD505",
                    "time_s",
                    "s",
                    cod_base + side_adjustment + rng.normal(0, 0.025),
                    0.020,
                    2,
                    "timing_gates",
                    side=side,
                )

    frame = pd.DataFrame(rows)
    frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
    return _round_frame(frame, 4)


def build_movement_trials(
    profiles: Iterable[AthleteProfile],
    dates: pd.DatetimeIndex,
    wellness: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    wellness_lookup = wellness.set_index(["athlete_id", "date"]).to_dict("index")
    movement_dates = list(dates[10::14])
    rows: list[dict[str, object]] = []

    for profile in profiles:
        for date in movement_dates:
            wellbeing = wellness_lookup.get((profile.athlete_id, date), {})
            fatigue = float(wellbeing.get("fatigue_1_10", 3.0))
            if not np.isfinite(fatigue):
                fatigue = 3.0
            for trial in (1, 2):
                base_knee = {"Guard": 98.0, "Wing": 101.0, "Big": 104.0}[profile.position_group]
                left_knee = base_knee - 0.8 * (fatigue - 3.0) + rng.normal(0, 3.0)
                right_knee = base_knee - 0.8 * (fatigue - 3.0) + rng.normal(0, 3.0)
                hip_left = 80.0 - 0.6 * (fatigue - 3.0) + rng.normal(0, 3.0)
                hip_right = 80.0 - 0.6 * (fatigue - 3.0) + rng.normal(0, 3.0)
                trunk = 10.5 + 0.9 * max(0.0, fatigue - 4.0) + rng.normal(0, 2.0)
                separation = 0.95 - 0.025 * max(0.0, fatigue - 4.0) + rng.normal(0, 0.035)
                contact = 235.0 + 8.0 * (fatigue - 3.0) + rng.normal(0, 13.0)
                asymmetry = abs(left_knee - right_knee) / max(abs(left_knee), abs(right_knee), 1.0) * 100.0
                quality = movement_quality_score(left_knee, right_knee, trunk, separation)
                confidence = _clip(rng.normal(0.92, 0.035), 0.70, 0.99)

                rows.append(
                    {
                        "movement_trial_id": f"{profile.athlete_id}-{date:%Y%m%d}-DJ-{trial}",
                        "date": date,
                        "athlete_id": profile.athlete_id,
                        "movement_type": "Drop jump landing",
                        "trial_number": trial,
                        "camera_view": "Frontal + sagittal demo",
                        "knee_flexion_left_deg": left_knee,
                        "knee_flexion_right_deg": right_knee,
                        "hip_flexion_left_deg": hip_left,
                        "hip_flexion_right_deg": hip_right,
                        "trunk_lean_deg": trunk,
                        "knee_separation_ratio": separation,
                        "landing_asymmetry_pct": asymmetry,
                        "contact_time_ms": contact,
                        "movement_quality_score": quality,
                        "pose_confidence": confidence,
                        "source_system": "synthetic_markerless_demo",
                        "clinical_use": "screening_only_not_diagnostic",
                    }
                )

    return _round_frame(pd.DataFrame(rows), 3)


def build_game_performance(
    profiles: Iterable[AthleteProfile],
    schedule: pd.DataFrame,
    sessions: pd.DataFrame,
    wellness: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    session_lookup = sessions.set_index(["athlete_id", "date"]).to_dict("index")
    wellness_lookup = wellness.set_index(["athlete_id", "date"]).to_dict("index")
    rows: list[dict[str, object]] = []

    for game in schedule.itertuples(index=False):
        game_date = pd.Timestamp(game.date)
        for profile in profiles:
            session = session_lookup.get((profile.athlete_id, game_date), {})
            minutes = float(session.get("session_minutes", 0.0))
            wellbeing = wellness_lookup.get((profile.athlete_id, game_date), {})
            fatigue = float(wellbeing.get("fatigue_1_10", 3.0))
            soreness = float(wellbeing.get("soreness_1_10", 3.0))
            sleep = float(wellbeing.get("sleep_hours", 7.7))
            if not np.isfinite(fatigue):
                fatigue = 3.0
            if not np.isfinite(soreness):
                soreness = 3.0
            if not np.isfinite(sleep):
                sleep = 7.7

            if minutes <= 0.1:
                points = assists = rebounds = turnovers = deflections = 0.0
                efg = float("nan")
                usage = 0.0
                possessions = 0.0
                performance_index = float("nan")
            else:
                recovery_signal = 0.18 * (sleep - 7.5) - 0.13 * (fatigue - 3.0) - 0.09 * (soreness - 3.0)
                role_scoring = 0.34 + profile.base_minutes / 95.0
                scoring_rate = max(0.10, role_scoring * (1.0 + recovery_signal / 5.0))
                points = max(0.0, rng.normal(minutes * scoring_rate, max(1.5, np.sqrt(minutes) * 0.8)))
                assists_rate = {"Guard": 0.22, "Wing": 0.12, "Big": 0.08}[profile.position_group]
                rebound_rate = {"Guard": 0.10, "Wing": 0.18, "Big": 0.27}[profile.position_group]
                assists = max(0.0, rng.normal(minutes * assists_rate, 1.0))
                rebounds = max(0.0, rng.normal(minutes * rebound_rate, 1.2))
                turnovers = max(0.0, rng.normal(minutes * (0.045 + profile.base_minutes / 1500.0), 0.7))
                deflections = max(0.0, rng.normal(minutes * 0.055, 0.6))
                efg = _clip(rng.normal(0.545 + recovery_signal / 30.0, 0.085), 0.20, 0.90)
                usage = _clip(rng.normal(0.14 + profile.base_minutes / 180.0, 0.035), 0.08, 0.36)
                possessions = minutes * rng.normal(2.08, 0.07)
                raw_impact = points + 1.5 * assists + 1.2 * rebounds + 2.0 * deflections - 2.0 * turnovers
                performance_index = raw_impact / minutes * 36.0

            rows.append(
                {
                    "game_id": game.game_id,
                    "date": game_date,
                    "athlete_id": profile.athlete_id,
                    "opponent_code": game.opponent_code,
                    "location": game.location,
                    "minutes": minutes,
                    "points": points,
                    "assists": assists,
                    "rebounds": rebounds,
                    "turnovers": turnovers,
                    "deflections": deflections,
                    "efg_pct": efg,
                    "usage_rate": usage,
                    "estimated_possessions": possessions,
                    "performance_index_per36": performance_index,
                    "source_system": "synthetic_boxscore_demo",
                }
            )

    return _round_frame(pd.DataFrame(rows), 3)


def write_csv(frame: pd.DataFrame, name: str, output_dir: Path) -> None:
    path = output_dir / name
    serializable = frame.copy()
    for column in serializable.columns:
        if pd.api.types.is_datetime64_any_dtype(serializable[column]):
            serializable[column] = serializable[column].dt.strftime("%Y-%m-%d")
    serializable.to_csv(path, index=False)


def simulate(
    settings: dict, seed: int | None = None, heterogeneity: float | None = None
) -> dict[str, pd.DataFrame]:
    """Simulate one season in memory. ``settings`` is the ``data`` config block."""
    seed = int(settings["seed"] if seed is None else seed)
    heterogeneity = float(
        settings.get("athlete_heterogeneity", 0.0) if heterogeneity is None else heterogeneity
    )
    rng = np.random.default_rng(seed)
    dates = pd.date_range(settings["start_date"], settings["end_date"], freq="D")

    profiles, athletes = build_roster(rng, int(settings["roster_size"]))
    schedule = build_schedule(dates, rng)
    day_type = assign_day_type(dates, schedule, rng)
    sessions = build_sessions(profiles, dates, schedule, day_type, rng)
    events: list[dict[str, object]] = []
    styles = reporting_styles(profiles, seed, heterogeneity)
    wellness = build_wellness(profiles, dates, sessions, schedule, rng, styles, events)
    testing = build_testing(profiles, dates, wellness, sessions, rng)
    movement = build_movement_trials(profiles, dates, wellness, rng)
    games = build_game_performance(profiles, schedule, sessions, wellness, rng)

    return {
        "athletes": athletes,
        "schedule": schedule,
        "sessions": sessions,
        "wellness": wellness,
        "testing_long": testing,
        "movement_trials": movement,
        "game_performance": games,
        "ground_truth_events": pd.DataFrame(events),
    }


def generate(
    output_dir: Path,
    config_path: Path | None = None,
    ground_truth_dir: Path | None = None,
) -> dict[str, pd.DataFrame]:
    """Simulate the configured season and write it as error-free CSV files.

    This is the known-good version of the data. The pipeline itself starts from the
    imperfect exports written by ``src.messy_feeds``.

    The simulator's answer key goes to a separate folder so the analytical
    pipeline cannot pick it up by accident.
    """
    config = load_config(config_path or CONFIG_DIR / "settings.yaml")
    frames = simulate(config["data"])
    output_dir.mkdir(parents=True, exist_ok=True)
    truth_dir = ground_truth_dir or output_dir.parent / "ground_truth"
    truth_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        target = truth_dir if name == "ground_truth_events" else output_dir
        write_csv(frame, f"{name}.csv", target)
    return frames


def main() -> None:
    from src.messy_feeds import export

    parser = argparse.ArgumentParser(description="Generate the synthetic source files the pipeline starts from.")
    parser.add_argument("--output-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--config", type=Path, default=CONFIG_DIR / "settings.yaml")
    args = parser.parse_args()
    faults = export(args.output_dir, config_path=args.config)
    print(f"Wrote synthetic source files to {args.output_dir} with {len(faults):,} injected problems.")


if __name__ == "__main__":
    main()
