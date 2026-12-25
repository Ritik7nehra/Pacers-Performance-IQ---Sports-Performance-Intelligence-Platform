from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "warehouse.sqlite"
NAVY = "#002D62"
GOLD = "#FDBB30"
STATUS_COLORS = {
    "Normal": "#2E7D32",
    "Monitor": "#ED9B00",
    "Discuss": "#C62828",
    "Building baseline": "#607D8B",
}

st.set_page_config(
    page_title="Pacers Performance IQ",
    page_icon="🏀",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    f"""
<style>
    .stApp {{ background-color: #F4F6F8; }}
    .block-container {{ padding-top: 1.25rem; padding-bottom: 2.5rem; }}
    h1, h2, h3 {{ color: {NAVY}; }}
    div[data-testid="stMetric"] {{
        background: white;
        border-radius: 12px;
        border-top: 4px solid {GOLD};
        padding: 12px;
        box-shadow: 0 3px 12px rgba(16,24,40,.06);
    }}
    .guardrail {{
        background: #FFF8E1;
        border-left: 5px solid {GOLD};
        padding: 12px 14px;
        border-radius: 4px;
        margin: 8px 0 16px;
    }}
    .small-muted {{ color: #667085; font-size: .88rem; }}
</style>
""",
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def query(sql: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    with sqlite3.connect(DATABASE) as connection:
        return pd.read_sql_query(sql, connection, params=params)


def parse_dates(frame: pd.DataFrame, columns: tuple[str, ...] = ("date",)) -> pd.DataFrame:
    result = frame.copy()
    for column in columns:
        if column in result.columns:
            result[column] = pd.to_datetime(result[column], errors="coerce")
    return result


def score_text(value: float | int | None) -> str:
    if value is None or not np.isfinite(float(value)):
        return "—"
    return f"{float(value):.1f}"


def style_figure(fig: go.Figure, height: int = 430) -> go.Figure:
    fig.update_layout(
        height=height,
        font=dict(family="Arial, sans-serif", color="#17202A"),
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=25, r=20, t=55, b=35),
        legend_title_text="",
    )
    return fig


if not DATABASE.exists():
    st.error("The warehouse is missing. Run `python -m src.run_pipeline` from the project root.")
    st.stop()

min_max = query("SELECT MIN(date) AS min_date, MAX(date) AS max_date FROM mart_daily_status")
min_date = pd.to_datetime(min_max.loc[0, "min_date"]).date()
max_date = pd.to_datetime(min_max.loc[0, "max_date"]).date()

with st.sidebar:
    st.markdown("## Pacers Performance IQ")
    st.caption("Unofficial portfolio demonstration using synthetic, de-identified athlete data.")
    selected_date = st.date_input(
        "Staff review date",
        value=max_date,
        min_value=min_date,
        max_value=max_date,
    )
    st.markdown("---")
    st.markdown("**Decision rule**")
    st.caption(
        "Flags trigger review and conversation. The application does not make medical, participation, or return-to-play decisions."
    )

st.title("Pacers Performance IQ")
st.markdown(
    "Sports-performance monitoring, athlete testing, movement assessment, SQL analytics, and staff-ready reporting in one reproducible system."
)
st.markdown(
    '<div class="guardrail"><strong>Interpretation guardrail:</strong> Individual baselines and measurement quality are shown alongside every flag. Markerless movement outputs are screening features, not diagnoses, and game relationships are descriptive rather than causal.</div>',
    unsafe_allow_html=True,
)

morning_tab, athlete_tab, testing_tab, movement_tab, performance_tab, quality_tab = st.tabs(
    [
        "Morning board",
        "Athlete 360",
        "Testing lab",
        "Movement",
        "Performance bridge",
        "Data quality",
    ]
)

with morning_tab:
    daily = parse_dates(
        query("SELECT * FROM mart_daily_status WHERE date = ?", (selected_date.isoformat(),))
    )
    if daily.empty:
        st.warning("No records are available for the selected date.")
    else:
        mean_score = daily["readiness_score"].mean()
        discuss_count = int((daily["readiness_status"] == "Discuss").sum())
        monitor_count = int((daily["readiness_status"] == "Monitor").sum())
        completion = float(daily["survey_complete"].fillna(0).mean() * 100)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Team mean score", score_text(mean_score))
        c2.metric("Discuss", discuss_count)
        c3.metric("Monitor", monitor_count)
        c4.metric("Wellness completion", f"{completion:.0f}%")

        action = daily[daily["readiness_status"].isin(["Discuss", "Monitor"])].copy()
        st.subheader("Staff action queue")
        if action.empty:
            st.success("No Monitor or Discuss cases on this date.")
        else:
            action = action.sort_values(["readiness_status", "readiness_score"])
            st.dataframe(
                action[
                    [
                        "display_name",
                        "position_group",
                        "readiness_score",
                        "readiness_status",
                        "top_contributing_factor",
                        "data_confidence",
                        "action_note",
                    ]
                ].rename(
                    columns={
                        "display_name": "Athlete",
                        "position_group": "Position",
                        "readiness_score": "Score",
                        "readiness_status": "Status",
                        "top_contributing_factor": "Primary reason",
                        "data_confidence": "Confidence",
                        "action_note": "Staff workflow",
                    }
                ),
                hide_index=True,
                use_container_width=True,
            )

        left, right = st.columns([1.25, 1])
        with left:
            readiness_fig = px.bar(
                daily.sort_values("readiness_score"),
                x="readiness_score",
                y="display_name",
                orientation="h",
                color="readiness_status",
                color_discrete_map=STATUS_COLORS,
                hover_data=["position_group", "top_contributing_factor", "data_confidence"],
                title="Individualized status board",
                labels={"readiness_score": "Readiness-support score", "display_name": "Athlete"},
            )
            readiness_fig.update_xaxes(range=[0, 100], gridcolor="#E8E8E8")
            readiness_fig.update_yaxes(categoryorder="total ascending")
            st.plotly_chart(style_figure(readiness_fig, 520), use_container_width=True)

        with right:
            trend_start = selected_date - timedelta(days=60)
            team = parse_dates(
                query(
                    "SELECT * FROM mart_team_daily WHERE date BETWEEN ? AND ? ORDER BY date",
                    (trend_start.isoformat(), selected_date.isoformat()),
                )
            )
            trend = go.Figure()
            trend.add_trace(
                go.Scatter(
                    x=team["date"],
                    y=team["mean_readiness_score"],
                    name="Team mean",
                    mode="lines",
                    line=dict(color=NAVY, width=3),
                )
            )
            trend.add_trace(
                go.Bar(
                    x=team["date"],
                    y=team["monitor_count"] + team["discuss_count"],
                    name="Attention count",
                    yaxis="y2",
                    marker_color=GOLD,
                    opacity=0.55,
                )
            )
            trend.update_layout(
                title="60-day team trend",
                yaxis=dict(title="Mean score", range=[45, 100]),
                yaxis2=dict(title="Attention count", overlaying="y", side="right", rangemode="tozero"),
            )
            st.plotly_chart(style_figure(trend, 520), use_container_width=True)

with athlete_tab:
    roster = query(
        "SELECT athlete_id, display_name, position_group, role_tier FROM dim_athlete ORDER BY display_name"
    )
    labels = {
        f"{row.display_name} · {row.position_group} · {row.role_tier}": row.athlete_id
        for row in roster.itertuples(index=False)
    }
    selected_label = st.selectbox("Athlete", list(labels.keys()))
    athlete_id = labels[selected_label]
    history_days = st.slider("History window", min_value=28, max_value=180, value=90, step=7)
    start_date = selected_date - timedelta(days=history_days)
    history = parse_dates(
        query(
            "SELECT * FROM mart_daily_status WHERE athlete_id = ? AND date BETWEEN ? AND ? ORDER BY date",
            (athlete_id, start_date.isoformat(), selected_date.isoformat()),
        )
    )

    if history.empty:
        st.info("No records for this athlete and date range.")
    else:
        latest_row = history.iloc[-1]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Current score", score_text(latest_row["readiness_score"]))
        c2.metric("Status", latest_row["readiness_status"])
        c3.metric("CMJ height", f"{latest_row['jump_height_cm']:.1f} cm" if pd.notna(latest_row["jump_height_cm"]) else "—")
        c4.metric("7-day load", f"{latest_row['load_7d_sum']:.0f} AU" if pd.notna(latest_row["load_7d_sum"]) else "—")
        st.caption(f"Primary reason: {latest_row['top_contributing_factor']} · Data confidence: {latest_row['data_confidence']}")

        col1, col2 = st.columns(2)
        with col1:
            readiness_line = px.line(
                history,
                x="date",
                y="readiness_score",
                markers=True,
                title="Readiness-support trend",
                labels={"date": "Date", "readiness_score": "Score"},
            )
            readiness_line.update_traces(line_color=NAVY)
            readiness_line.add_hline(y=80, line_dash="dash", line_color="#2E7D32")
            readiness_line.add_hline(y=65, line_dash="dash", line_color="#C62828")
            readiness_line.update_yaxes(range=[0, 100])
            st.plotly_chart(style_figure(readiness_line), use_container_width=True)
        with col2:
            load_line = px.line(
                history,
                x="date",
                y=["external_load_au", "load_7d_mean", "load_28d_mean"],
                title="Daily and rolling external-load context",
                labels={"value": "Load (AU)", "variable": "Series", "date": "Date"},
            )
            st.plotly_chart(style_figure(load_line), use_container_width=True)

        col3, col4 = st.columns(2)
        with col3:
            wellness_melt = history.melt(
                id_vars="date",
                value_vars=["fatigue_1_10", "soreness_1_10", "stress_1_10", "mood_1_10"],
                var_name="measure",
                value_name="value",
            )
            wellness_fig = px.line(
                wellness_melt,
                x="date",
                y="value",
                color="measure",
                title="Wellness components",
                labels={"value": "Self-report (1–10)", "date": "Date", "measure": "Measure"},
            )
            wellness_fig.update_yaxes(range=[0, 10])
            st.plotly_chart(style_figure(wellness_fig), use_container_width=True)
        with col4:
            cmj_fig = px.line(
                history.dropna(subset=["jump_height_cm"]),
                x="date",
                y=["jump_height_cm", "peak_power_w_per_kg"],
                title="Neuromuscular testing context",
                labels={"value": "Value", "date": "Date", "variable": "Metric"},
            )
            st.plotly_chart(style_figure(cmj_fig), use_container_width=True)

        latest_tests = parse_dates(
            query(
                """
                SELECT date, test_name, metric_name, side, session_mean, unit,
                       baseline_mean_28d, performance_change_pct, change_signal,
                       session_cv_pct
                FROM mart_test_change
                WHERE athlete_id = ? AND date <= ?
                ORDER BY date DESC
                LIMIT 20
                """,
                (athlete_id, selected_date.isoformat()),
            )
        )
        latest_move = parse_dates(
            query(
                """
                SELECT * FROM mart_movement_session
                WHERE athlete_id = ? AND date <= ?
                ORDER BY date DESC LIMIT 5
                """,
                (athlete_id, selected_date.isoformat()),
            )
        )
        c5, c6 = st.columns(2)
        with c5:
            st.markdown("#### Recent test signals")
            st.dataframe(latest_tests, hide_index=True, use_container_width=True)
        with c6:
            st.markdown("#### Recent movement screens")
            st.dataframe(
                latest_move[
                    [
                        "date",
                        "movement_quality_score",
                        "landing_asymmetry_pct",
                        "trunk_lean_deg",
                        "pose_confidence",
                        "movement_flag",
                    ]
                ] if not latest_move.empty else latest_move,
                hide_index=True,
                use_container_width=True,
            )

with testing_tab:
    test_options = query(
        "SELECT DISTINCT test_name, metric_name, unit FROM mart_test_change ORDER BY test_name, metric_name"
    )
    option_labels = [f"{row.test_name} · {row.metric_name} ({row.unit})" for row in test_options.itertuples(index=False)]
    selected_test_label = st.selectbox("Test metric", option_labels)
    selected_test_row = test_options.iloc[option_labels.index(selected_test_label)]
    selected_test = selected_test_row["test_name"]
    selected_metric = selected_test_row["metric_name"]

    test_history = parse_dates(
        query(
            """
            SELECT t.*, a.display_name
            FROM mart_test_change t
            JOIN dim_athlete a USING (athlete_id)
            WHERE t.test_name = ? AND t.metric_name = ? AND t.date <= ?
            ORDER BY t.date
            """,
            (selected_test, selected_metric, selected_date.isoformat()),
        )
    )
    latest_per_athlete = (
        test_history.sort_values("date").groupby(["athlete_id", "side"], as_index=False).tail(1)
        if not test_history.empty
        else test_history
    )
    left, right = st.columns([1.35, 1])
    with left:
        if test_history.empty:
            st.info("No test records are available.")
        else:
            test_line = px.line(
                test_history,
                x="date",
                y="session_mean",
                color="display_name",
                line_group="side",
                hover_data=["side", "change_signal", "performance_change_pct", "session_cv_pct"],
                title="Longitudinal test results",
                labels={"session_mean": f"{selected_metric} ({selected_test_row['unit']})", "date": "Date"},
            )
            st.plotly_chart(style_figure(test_line, 520), use_container_width=True)
    with right:
        st.markdown("#### Latest measurement-aware signals")
        if not latest_per_athlete.empty:
            st.dataframe(
                latest_per_athlete[
                    [
                        "display_name",
                        "side",
                        "session_mean",
                        "baseline_mean_28d",
                        "performance_change_pct",
                        "change_signal",
                        "session_cv_pct",
                    ]
                ],
                hide_index=True,
                use_container_width=True,
            )

    reliability = query(
        """
        SELECT * FROM mart_test_reliability
        WHERE test_name = ? AND metric_name = ?
        ORDER BY position_group
        """,
        (selected_test, selected_metric),
    )
    st.markdown("#### Protocol reliability by position group")
    st.dataframe(reliability, hide_index=True, use_container_width=True)
    st.caption(
        "A change is marked only after comparison with recent between-session variation and an estimate of within-session trial noise. Thresholds are demonstration logic and require staff validation."
    )

with movement_tab:
    movement_history = parse_dates(
        query(
            """
            SELECT m.*, a.display_name
            FROM mart_movement_session m
            JOIN dim_athlete a USING (athlete_id)
            WHERE m.date <= ?
            ORDER BY m.date
            """,
            (selected_date.isoformat(),),
        )
    )
    if movement_history.empty:
        st.info("No movement records are available.")
    else:
        latest_move_date = movement_history["date"].max()
        latest_move = movement_history[movement_history["date"] == latest_move_date]
        c1, c2 = st.columns(2)
        with c1:
            movement_bar = px.bar(
                latest_move.sort_values("movement_quality_score"),
                x="movement_quality_score",
                y="display_name",
                orientation="h",
                color="movement_flag",
                hover_data=["landing_asymmetry_pct", "trunk_lean_deg", "pose_confidence"],
                title=f"Latest screen — {latest_move_date:%B %d, %Y}",
                labels={"movement_quality_score": "Screening score", "display_name": "Athlete"},
            )
            movement_bar.update_xaxes(range=[0, 100])
            st.plotly_chart(style_figure(movement_bar, 520), use_container_width=True)
        with c2:
            movement_scatter = px.scatter(
                latest_move,
                x="landing_asymmetry_pct",
                y="trunk_lean_deg",
                size="contact_time_ms",
                color="position_group",
                hover_name="display_name",
                hover_data=["movement_quality_score", "knee_separation_ratio", "pose_confidence"],
                title="Movement-component review",
                labels={
                    "landing_asymmetry_pct": "Landing asymmetry (%)",
                    "trunk_lean_deg": "Trunk lean (degrees)",
                },
            )
            st.plotly_chart(style_figure(movement_scatter, 520), use_container_width=True)

        selected_move_athlete = st.selectbox(
            "Movement trend athlete",
            movement_history["display_name"].drop_duplicates().sort_values().tolist(),
        )
        athlete_movement = movement_history[movement_history["display_name"] == selected_move_athlete]
        movement_trend = px.line(
            athlete_movement,
            x="date",
            y=["movement_quality_score", "landing_asymmetry_pct", "trunk_lean_deg"],
            markers=True,
            title=f"Movement trend — {selected_move_athlete}",
            labels={"value": "Value", "date": "Date", "variable": "Metric"},
        )
        st.plotly_chart(style_figure(movement_trend), use_container_width=True)
        st.caption(
            "The included MediaPipe module exports joint-angle time series from standardized video. Camera placement, calibration, confidence filtering, and gold-standard validation are required before operational use."
        )

with performance_tab:
    games = parse_dates(
        query(
            """
            SELECT * FROM mart_game_readiness
            WHERE date <= ? AND minutes >= 10 AND readiness_score IS NOT NULL
              AND performance_index_per36 IS NOT NULL
            ORDER BY date
            """,
            (selected_date.isoformat(),),
        )
    )
    if games.empty:
        st.info("No qualifying player-games are available.")
    else:
        positions = ["All"] + sorted(games["position_group"].dropna().unique().tolist())
        selected_position = st.selectbox("Position group", positions)
        filtered_games = games if selected_position == "All" else games[games["position_group"] == selected_position]
        rho = filtered_games[["readiness_score", "performance_index_per36"]].corr(method="spearman").iloc[0, 1]
        c1, c2, c3 = st.columns(3)
        c1.metric("Player-games", f"{len(filtered_games):,}")
        c2.metric("Spearman association", f"{rho:.2f}" if np.isfinite(rho) else "—")
        c3.metric("Mean minutes", f"{filtered_games['minutes'].mean():.1f}")

        bridge = px.scatter(
            filtered_games,
            x="readiness_score",
            y="performance_index_per36",
            color="position_group",
            symbol="readiness_status",
            hover_data=["display_name", "date", "minutes", "efg_pct", "top_contributing_factor"],
            opacity=0.65,
            title="Pregame readiness-support score vs. synthetic game-performance index",
            labels={
                "readiness_score": "Pregame readiness-support score",
                "performance_index_per36": "Performance index per 36",
            },
        )
        st.plotly_chart(style_figure(bridge, 560), use_container_width=True)

        summary = (
            filtered_games.groupby(["position_group", "readiness_status"], dropna=False)
            .agg(
                player_games=("game_id", "count"),
                avg_minutes=("minutes", "mean"),
                avg_performance_index=("performance_index_per36", "mean"),
                avg_efg_pct=("efg_pct", "mean"),
            )
            .reset_index()
        )
        st.dataframe(summary, hide_index=True, use_container_width=True)
        st.caption(
            "This view is for hypothesis generation. It does not establish that readiness caused game performance; role, opponent, tactics, score state, and many unobserved factors remain."
        )

with quality_tab:
    quality = query("SELECT * FROM audit_data_quality ORDER BY dataset")
    catalog = query("SELECT * FROM meta_data_catalog ORDER BY layer, table_name")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Automated checks")
        st.dataframe(quality, hide_index=True, use_container_width=True)
    with c2:
        st.subheader("Warehouse catalog")
        st.dataframe(catalog, hide_index=True, use_container_width=True)
    st.markdown(
        """
**Governance built into the demo**

- Synthetic/de-identified athlete identifiers only.
- Explicit source-system and data-classification fields.
- Primary-key, missingness, duplicate, and freshness checks.
- No automated medical decision, injury probability, or return-to-play recommendation.
- Public game data can be added separately without pretending it contains private health context.
"""
    )
