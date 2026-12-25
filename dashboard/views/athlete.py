import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from labels import column_config, metric_label
from notes import metric_notes

from data import query, review_date, thresholds
from src.config import load_config
from src.metrics import FACTOR_LABELS, concern_values
from src.reporting import plots, theme

st.title("Athlete 360")
metric_notes("Athlete readiness", "Workload")
as_of = pd.Timestamp(review_date())
roster = query("SELECT athlete_id, display_name, position_group, role_tier FROM dim_athlete ORDER BY display_name")
labels = {f"{r.display_name} · {r.position_group} · {r.role_tier}": r.athlete_id for r in roster.itertuples()}
left, right = st.columns([2, 1])
athlete_id = labels[left.selectbox("Athlete", list(labels), key="athlete")]
days = right.slider("History (days)", 28, 196, 90, step=7)

history = query(
    "SELECT * FROM mart_daily_status WHERE athlete_id = ? AND date BETWEEN ? AND ? ORDER BY date",
    (athlete_id, (as_of - pd.Timedelta(days=days)).strftime("%Y-%m-%d"), as_of.strftime("%Y-%m-%d")),
)
if history.empty:
    st.info("No records for this athlete and date range.")
    st.stop()
latest = history.iloc[-1]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Score", "—" if pd.isna(latest["readiness_score"]) else f"{latest['readiness_score']:.0f}")
c2.metric("Status", latest["readiness_status"])
c3.metric("Latest jump", "—" if pd.isna(latest["jump_height_cm"]) else f"{latest['jump_height_cm']:.1f} cm")
if pd.notna(latest["days_since_cmj"]):
    age = int(latest["days_since_cmj"])
    c3.caption("Tested today" if age == 0 else f"Tested {age} day{'s' if age > 1 else ''} ago")
c4.metric("Data confidence", latest["data_confidence"])

# --- Why this score -----------------------------------------------------------
analytics = load_config()["analytics"]
profile = analytics["scoring_profiles"]["weighted_mean"]
concerns = concern_values(latest.to_dict(), analytics["robust_z_cap"])
total_weight = sum(analytics["readiness_weights"].values())
rows = [
    {"factor": FACTOR_LABELS[name],
     "points": profile["points_per_unit"] * analytics["readiness_weights"][name] / total_weight * value,
     "sd": value}
    for name, value in concerns.items()
]
if rows and latest["readiness_status"] != "Building baseline":
    breakdown = pd.DataFrame(rows).sort_values("points")
    figure = go.Figure(
        go.Bar(x=breakdown["points"], y=breakdown["factor"], orientation="h", marker_color=theme.BLUE,
               customdata=breakdown["sd"], hovertemplate="%{x:.1f} points<br>%{customdata:.1f} robust SD<extra></extra>")
    )
    figure.update_xaxes(title_text="Points taken off the score", rangemode="tozero",
                        range=[0, max(10.0, breakdown["points"].max() * 1.1)])
    st.plotly_chart(plots.style(figure, 250, "Why this score"), width="stretch")
    missing = sorted(set(FACTOR_LABELS) - set(concerns))
    if missing:
        st.caption(f"Not measured on this date: {', '.join(missing)}.")

normal, monitor = thresholds()
left, right = st.columns(2)
left.plotly_chart(plots.readiness_history(history, normal, monitor), width="stretch")
right.plotly_chart(plots.load_history(history), width="stretch")

left, right = st.columns(2)
left.plotly_chart(
    plots.small_multiples(history, [("sleep_hours", "Sleep (hours)"), ("fatigue_1_10", "Fatigue (1–10)"),
                                    ("soreness_1_10", "Soreness (1–10)")], "Wellness"),
    width="stretch",
)
# One point per real test: the daily mart carries values forward between tests.
jumps = query(
    """SELECT date, metric_name, session_mean FROM mart_test_session
       WHERE athlete_id = ? AND test_name = 'CMJ' AND date BETWEEN ? AND ? ORDER BY date""",
    (athlete_id, (as_of - pd.Timedelta(days=days)).strftime("%Y-%m-%d"), as_of.strftime("%Y-%m-%d")),
)
if jumps.empty:
    right.info("No jump tests in this window.")
else:
    tests = jumps.pivot_table(index="date", columns="metric_name", values="session_mean").reset_index()
    right.plotly_chart(
        plots.small_multiples(tests, [("jump_height_cm", "Jump height (cm)"), ("rsi_mod", "RSI-mod"),
                                      ("peak_power_w_per_kg", "Peak power (W/kg)")], "Jump tests (test days only)"),
        width="stretch",
    )

left, right = st.columns(2)
with left:
    st.subheader("Recent test signals")
    signals = query(
        """SELECT date, test_name, metric_name, change_signal, performance_change_pct, session_mean, baseline_mean, side
           FROM mart_test_change WHERE athlete_id = ? AND date <= ? ORDER BY date DESC, test_name LIMIT 20""",
        (athlete_id, as_of.strftime("%Y-%m-%d")),
    )
    signals["metric_name"] = signals["metric_name"].map(metric_label)
    st.dataframe(signals, hide_index=True, width="stretch", column_config=column_config(signals.columns))
with right:
    st.subheader("Recent movement screens")
    screens = query(
        """SELECT date, movement_flag, movement_quality_score, landing_asymmetry_pct, trunk_lean_deg, pose_confidence
           FROM mart_movement_session WHERE athlete_id = ? AND date <= ? ORDER BY date DESC LIMIT 6""",
        (athlete_id, as_of.strftime("%Y-%m-%d")),
    )
    st.dataframe(screens, hide_index=True, width="stretch", column_config=column_config(screens.columns))
