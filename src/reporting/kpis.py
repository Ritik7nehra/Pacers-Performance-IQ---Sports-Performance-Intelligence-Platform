"""KPI definitions shared by the dashboard, Excel, PDF and memo.

Defined once so two reports can never disagree about what a number means.
See docs/KPI_CATALOG.md for the business wording.
"""

from __future__ import annotations

import pandas as pd

ALERT_STATUSES = ("Monitor", "Discuss")
# Readable names for test metrics, shared by the dashboard and the weekly report.
METRIC_LABELS = {
    "jump_height_cm": "Jump height",
    "countermovement_depth_cm": "Countermovement depth",
    "peak_braking_force_n_per_kg": "Peak braking force",
    "peak_power_w_per_kg": "Peak power",
    "rsi_mod": "RSI-mod",
    "peak_force_n_per_kg": "Peak force",
    "time_s": "Time",
}


def team_kpis(daily: pd.DataFrame, as_of: pd.Timestamp | None = None) -> dict:
    """Headline numbers for one morning, with the change against the week before."""
    as_of = pd.Timestamp(as_of) if as_of is not None else daily["date"].max()
    today = daily[daily["date"] == as_of]
    week = daily[(daily["date"] > as_of - pd.Timedelta(days=7)) & (daily["date"] <= as_of)]
    previous = daily[(daily["date"] > as_of - pd.Timedelta(days=14)) & (daily["date"] <= as_of - pd.Timedelta(days=7))]

    def alert_rate(frame: pd.DataFrame) -> float:
        scored = frame[frame["readiness_status"] != "Building baseline"]
        return float(scored["readiness_status"].isin(ALERT_STATUSES).mean() * 100) if len(scored) else float("nan")

    return {
        "as_of": as_of,
        "athletes": int(today["athlete_id"].nunique()),
        "mean_score": float(today["readiness_score"].mean()),
        "discuss": int((today["readiness_status"] == "Discuss").sum()),
        "monitor": int((today["readiness_status"] == "Monitor").sum()),
        "survey_completion_pct": float(today["survey_complete"].fillna(0).mean() * 100),
        "alert_rate_7d_pct": alert_rate(week),
        "alert_rate_prior_7d_pct": alert_rate(previous),
        "mean_score_7d": float(week["readiness_score"].mean()),
        "mean_score_prior_7d": float(previous["readiness_score"].mean()),
    }


def action_queue(daily: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of) if as_of is not None else daily["date"].max()
    today = daily[(daily["date"] == as_of) & daily["readiness_status"].isin(ALERT_STATUSES)].copy()
    order = {"Discuss": 0, "Monitor": 1}
    today["_order"] = today["readiness_status"].map(order)
    return today.sort_values(["_order", "readiness_score"]).drop(columns="_order")
