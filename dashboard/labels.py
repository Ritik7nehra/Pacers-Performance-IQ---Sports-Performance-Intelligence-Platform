"""Readable headings and number formats for warehouse and report columns."""

from __future__ import annotations

import streamlit as st

METRIC_LABELS = {
    "jump_height_cm": "Jump height",
    "countermovement_depth_cm": "Countermovement depth",
    "peak_braking_force_n_per_kg": "Peak braking force",
    "peak_power_w_per_kg": "Peak power",
    "rsi_mod": "RSI-mod",
    "peak_force_n_per_kg": "Peak force",
    "time_s": "Time",
}

# column -> (heading, printf format or None)
_COLUMNS = {
    "display_name": ("Athlete", None),
    "athlete_id": ("Athlete ID", None),
    "position_group": ("Position", None),
    "side": ("Side", None),
    "test_name": ("Test", None),
    "metric_name": ("Metric", None),
    "session_mean": ("Result", "%.2f"),
    "baseline_mean": ("Baseline", "%.2f"),
    "signal_threshold": ("Needed to count (±)", "%.2f"),
    "performance_change_pct": ("Change (%)", "%+.1f"),
    "change_signal": ("Signal", None),
    "session_cv_pct": ("Trial CV (%)", "%.1f"),
    "movement_quality_score": ("Screening score", "%.0f"),
    "landing_asymmetry_pct": ("Asymmetry (%)", "%.1f"),
    "trunk_lean_deg": ("Trunk lean (°)", "%.1f"),
    "pose_confidence": ("Pose confidence", "%.2f"),
    "movement_flag": ("Flag", None),
    "comparison": ("Comparison", None),
    "index_points_per_10_score": ("Index points per 10 readiness", "%.2f"),
    "ci_low": ("95% low", "%.3f"),
    "ci_high": ("95% high", "%.3f"),
    "p_value": ("p", "%.3f"),
    "p_value_bh": ("p after correction", "%.3f"),
    "observations": ("Observations", None),
    "games": ("Games", None),
    "spearman_rho": ("Spearman rho", "%.2f"),
}


def column_config(columns) -> dict:
    """Streamlit column settings for whichever of these columns are known."""
    config = {}
    for name in columns:
        if name == "date":
            config[name] = st.column_config.DateColumn("Date")
        elif name in _COLUMNS:
            heading, fmt = _COLUMNS[name]
            config[name] = (st.column_config.NumberColumn(heading, format=fmt) if fmt
                            else st.column_config.Column(heading))
    return config


def metric_label(metric_name: str) -> str:
    return METRIC_LABELS.get(metric_name, metric_name)
