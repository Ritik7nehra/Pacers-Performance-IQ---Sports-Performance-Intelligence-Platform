from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from jinja2 import Template

from src.paths import OUTPUT_DIR, PROCESSED_DIR


NAVY = "#002D62"
GOLD = "#FDBB30"
LIGHT_BLUE = "#BEC0C2"
STATUS_COLORS = {
    "Normal": "#2E7D32",
    "Monitor": "#ED9B00",
    "Discuss": "#C62828",
    "Building baseline": "#607D8B",
}


def _plot_html(fig: go.Figure, include_js: bool = False) -> str:
    fig.update_layout(
        font=dict(family="Arial, sans-serif", color="#17202A"),
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=30, r=20, t=55, b=35),
        legend_title_text="",
    )
    return fig.to_html(
        full_html=False,
        include_plotlyjs="inline" if include_js else False,
        config={"displaylogo": False, "responsive": True},
    )


def _safe_table(frame: pd.DataFrame, columns: list[str], labels: dict[str, str] | None = None) -> str:
    subset = frame[columns].copy()
    if labels:
        subset = subset.rename(columns=labels)
    return subset.to_html(index=False, classes="data-table", border=0, escape=True)


def export_dashboard(output_path: Path = OUTPUT_DIR / "pacers_performance_iq_demo.html") -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    daily = pd.read_csv(PROCESSED_DIR / "daily_status.csv", parse_dates=["date"])
    team = pd.read_csv(PROCESSED_DIR / "team_daily_summary.csv", parse_dates=["date"])
    tests = pd.read_csv(PROCESSED_DIR / "testing_change_analysis.csv", parse_dates=["date"])
    movement = pd.read_csv(PROCESSED_DIR / "movement_session_summary.csv", parse_dates=["date"])
    games = pd.read_csv(PROCESSED_DIR / "game_readiness.csv", parse_dates=["date"])
    quality = pd.read_csv(PROCESSED_DIR / "data_quality.csv")

    latest_date = daily["date"].max()
    latest = daily[daily["date"] == latest_date].sort_values(["readiness_status", "readiness_score"])
    action = latest[latest["readiness_status"].isin(["Discuss", "Monitor"])].copy()
    mean_readiness = float(latest["readiness_score"].mean())
    discuss_count = int((latest["readiness_status"] == "Discuss").sum())
    monitor_count = int((latest["readiness_status"] == "Monitor").sum())
    completion = float(latest["survey_complete"].fillna(0).mean() * 100.0)

    bar = px.bar(
        latest.sort_values("readiness_score"),
        x="readiness_score",
        y="display_name",
        orientation="h",
        color="readiness_status",
        color_discrete_map=STATUS_COLORS,
        hover_data=["position_group", "top_contributing_factor", "data_confidence"],
        title=f"Latest individualized readiness-support view — {latest_date:%B %d, %Y}",
        labels={"readiness_score": "Readiness-support score", "display_name": "Athlete"},
    )
    bar.update_xaxes(range=[0, 100], showgrid=True, gridcolor="#E8E8E8")
    bar.update_yaxes(categoryorder="total ascending")

    trend = go.Figure()
    trend.add_trace(
        go.Scatter(
            x=team["date"],
            y=team["mean_readiness_score"],
            mode="lines",
            name="Team mean",
            line=dict(color=NAVY, width=3),
        )
    )
    trend.add_trace(
        go.Scatter(
            x=team["date"],
            y=team["monitor_count"] + team["discuss_count"],
            mode="lines",
            name="Monitor + Discuss count",
            yaxis="y2",
            line=dict(color=GOLD, width=2),
        )
    )
    trend.update_layout(
        title="Team trend and daily attention count",
        yaxis=dict(title="Mean readiness-support score", range=[50, 100]),
        yaxis2=dict(title="Athletes requiring attention", overlaying="y", side="right", rangemode="tozero"),
    )

    latest_test_date = tests["date"].max()
    latest_tests = tests[(tests["date"] == latest_test_date) & (tests["metric_name"] == "jump_height_cm")].copy()
    test_fig = px.scatter(
        latest_tests,
        x="baseline_mean_28d",
        y="session_mean",
        color="change_signal",
        symbol="position_group",
        hover_name="athlete_id",
        hover_data=["performance_change_pct", "session_cv_pct"],
        title="CMJ current value vs. 28-day individual baseline",
        labels={"baseline_mean_28d": "28-day baseline (cm)", "session_mean": "Current session mean (cm)"},
    )
    finite = latest_tests[["baseline_mean_28d", "session_mean"]].to_numpy(dtype=float)
    finite = finite[np.isfinite(finite).all(axis=1)]
    if len(finite):
        low = float(np.min(finite)) - 1
        high = float(np.max(finite)) + 1
        test_fig.add_shape(type="line", x0=low, y0=low, x1=high, y1=high, line=dict(dash="dash", color="#666"))

    latest_movement_date = movement["date"].max()
    latest_move = movement[movement["date"] == latest_movement_date].sort_values("movement_quality_score")
    movement_fig = px.bar(
        latest_move,
        x="movement_quality_score",
        y="athlete_id",
        orientation="h",
        color="movement_flag",
        hover_data=["position_group", "landing_asymmetry_pct", "trunk_lean_deg", "pose_confidence"],
        title="Latest markerless movement-screening summary",
        labels={"movement_quality_score": "Transparent screening score", "athlete_id": "Athlete"},
    )
    movement_fig.update_xaxes(range=[0, 100])

    game_plot = games[(games["minutes"] >= 10) & games["readiness_score"].notna() & games["performance_index_per36"].notna()].copy()
    performance_fig = px.scatter(
        game_plot,
        x="readiness_score",
        y="performance_index_per36",
        color="position_group",
        hover_data=["athlete_id", "date", "minutes", "efg_pct", "readiness_status"],
        opacity=0.65,
        title="Readiness-to-game-performance bridge (descriptive association only)",
        labels={
            "readiness_score": "Pregame readiness-support score",
            "performance_index_per36": "Synthetic performance index per 36",
        },
    )

    if action.empty:
        action_html = '<p class="positive">No athletes are in Monitor or Discuss status on the latest demo date.</p>'
    else:
        action_html = _safe_table(
            action,
            [
                "display_name",
                "position_group",
                "readiness_score",
                "readiness_status",
                "top_contributing_factor",
                "data_confidence",
                "action_note",
            ],
            {
                "display_name": "Athlete",
                "position_group": "Position",
                "readiness_score": "Score",
                "readiness_status": "Status",
                "top_contributing_factor": "Primary reason",
                "data_confidence": "Confidence",
                "action_note": "Suggested staff workflow",
            },
        )

    quality_html = _safe_table(
        quality,
        ["dataset", "row_count", "key_null_pct", "duplicate_key_rows", "all_null_pct", "quality_status"],
        {
            "dataset": "Dataset",
            "row_count": "Rows",
            "key_null_pct": "Key null %",
            "duplicate_key_rows": "Duplicate key rows",
            "all_null_pct": "All-field null %",
            "quality_status": "Status",
        },
    )

    template = Template(
        """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pacers Performance IQ — Portfolio Demo</title>
<style>
:root { --navy: #002D62; --gold: #FDBB30; --ink: #17202A; --muted: #667085; --panel: #FFFFFF; --bg: #F4F6F8; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, sans-serif; background: var(--bg); color: var(--ink); }
header { background: linear-gradient(120deg, var(--navy), #174A7E); color: white; padding: 30px 5vw 24px; border-bottom: 6px solid var(--gold); }
header h1 { margin: 0 0 8px; font-size: clamp(28px, 4vw, 46px); }
header p { margin: 4px 0; max-width: 1050px; line-height: 1.5; }
.badge { display: inline-block; margin-top: 10px; padding: 6px 10px; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.35); border-radius: 999px; font-size: 13px; }
main { width: min(1500px, 94vw); margin: 22px auto 50px; }
.cards { display: grid; grid-template-columns: repeat(4, minmax(160px, 1fr)); gap: 14px; margin-bottom: 18px; }
.card, section { background: var(--panel); border-radius: 14px; box-shadow: 0 4px 16px rgba(16,24,40,.07); }
.card { padding: 17px; border-top: 4px solid var(--gold); }
.card .value { font-size: 30px; font-weight: 700; color: var(--navy); }
.card .label { margin-top: 5px; color: var(--muted); font-size: 14px; }
section { padding: 20px; margin: 18px 0; }
section h2 { margin: 0 0 8px; color: var(--navy); }
section .sub { color: var(--muted); margin: 0 0 15px; line-height: 1.45; }
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th { text-align: left; background: #EEF2F6; color: var(--navy); padding: 10px; position: sticky; top: 0; }
.data-table td { padding: 9px 10px; border-bottom: 1px solid #E8ECF0; vertical-align: top; }
.table-wrap { overflow-x: auto; max-height: 420px; }
.note { background: #FFF8E1; border-left: 5px solid var(--gold); padding: 14px 16px; line-height: 1.5; }
.positive { color: #236A2D; font-weight: 600; }
footer { color: var(--muted); font-size: 13px; line-height: 1.5; padding-top: 12px; }
@media (max-width: 900px) { .cards { grid-template-columns: 1fr 1fr; } .grid-2 { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .cards { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<header>
  <h1>Pacers Performance IQ</h1>
  <p>An end-to-end sports-performance intelligence portfolio project integrating athlete monitoring, testing reliability, markerless movement screening, SQL analytics, and staff-ready visualization.</p>
  <span class="badge">Unofficial synthetic-data demonstration — no real Pacers health or biometric data</span>
</header>
<main>
  <div class="cards">
    <div class="card"><div class="value">{{ mean_readiness }}</div><div class="label">Latest team mean readiness-support score</div></div>
    <div class="card"><div class="value">{{ discuss_count }}</div><div class="label">Discuss cases</div></div>
    <div class="card"><div class="value">{{ monitor_count }}</div><div class="label">Monitor cases</div></div>
    <div class="card"><div class="value">{{ completion }}%</div><div class="label">Latest wellness completion</div></div>
  </div>

  <section>
    <h2>Morning staff action queue</h2>
    <p class="sub">The system exposes the reason and data confidence. It supports a conversation; it does not make medical, participation, or clearance decisions.</p>
    <div class="table-wrap">{{ action_html | safe }}</div>
  </section>

  <section>{{ readiness_bar | safe }}</section>
  <section>{{ team_trend | safe }}</section>

  <div class="grid-2">
    <section>{{ test_plot | safe }}</section>
    <section>{{ movement_plot | safe }}</section>
  </div>

  <section>{{ performance_plot | safe }}</section>

  <section>
    <h2>Data quality and governance</h2>
    <p class="sub">Primary keys, required fields, expected optional missingness, source-system labels, and synthetic-data classification are tracked explicitly.</p>
    <div class="table-wrap">{{ quality_html | safe }}</div>
  </section>

  <section>
    <h2>Interpretation guardrails</h2>
    <div class="note">
      Individual baselines are preferred over universal thresholds. Test changes are compared with recent variability and within-session measurement noise. Markerless 2D outputs are screening features that require protocol control and validation; they are not equivalent to force plates, clinical examination, or laboratory 3D motion capture. The game bridge is descriptive and must not be interpreted causally.
    </div>
  </section>

  <footer>
    Generated from a deterministic synthetic season. Project owner: Ritik Nehra. Portfolio demonstration only; not affiliated with the Indiana Pacers, Pacers Sports & Entertainment, or the NBA.
  </footer>
</main>
</body>
</html>"""
    )

    html = template.render(
        mean_readiness=f"{mean_readiness:.1f}",
        discuss_count=discuss_count,
        monitor_count=monitor_count,
        completion=f"{completion:.0f}",
        action_html=action_html,
        readiness_bar=_plot_html(bar, include_js=True),
        team_trend=_plot_html(trend),
        test_plot=_plot_html(test_fig),
        movement_plot=_plot_html(movement_fig),
        performance_plot=_plot_html(performance_fig),
        quality_html=quality_html,
    )
    output_path.write_text(html, encoding="utf-8")
    action.to_csv(OUTPUT_DIR / "latest_staff_action_queue.csv", index=False)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a standalone HTML portfolio dashboard.")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR / "pacers_performance_iq_demo.html")
    args = parser.parse_args()
    path = export_dashboard(args.output)
    print(f"Exported dashboard: {path}")


if __name__ == "__main__":
    main()
