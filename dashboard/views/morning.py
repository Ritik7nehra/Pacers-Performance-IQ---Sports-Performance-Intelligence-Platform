import pandas as pd
import streamlit as st
from notes import metric_notes

from data import query, review_date, thresholds
from src.reporting import plots
from src.reporting.kpis import action_queue, team_kpis

as_of = pd.Timestamp(review_date())
daily = query(
    "SELECT * FROM mart_daily_status WHERE date BETWEEN ? AND ?",
    ((as_of - pd.Timedelta(days=60)).strftime("%Y-%m-%d"), as_of.strftime("%Y-%m-%d")),
)
today = daily[daily["date"] == as_of]

st.title("Morning board")
metric_notes("Athlete readiness")
if today.empty:
    st.warning("No records for this date.")
    st.stop()

kpi = team_kpis(daily, as_of)


def delta(current: float, previous: float, unit: str) -> str | None:
    if pd.isna(current) or pd.isna(previous):
        return None
    return f"{current - previous:+.0f} {unit}"


columns = st.columns(5)
columns[0].metric("Discuss", kpi["discuss"])
columns[1].metric("Monitor", kpi["monitor"])
columns[2].metric("Mean score", "—" if pd.isna(kpi["mean_score"]) else f"{kpi['mean_score']:.0f}")
columns[3].metric("Surveys in", f"{kpi['survey_completion_pct']:.0f}%")
columns[4].metric(
    "Flag rate, 7d",
    "—" if pd.isna(kpi["alert_rate_7d_pct"]) else f"{kpi['alert_rate_7d_pct']:.0f}%",
    delta(kpi["alert_rate_7d_pct"], kpi["alert_rate_prior_7d_pct"], "pts"),
    delta_color="inverse",
    help="Share of athlete-days flagged in the last 7 days; the change is against the 7 days before.",
)

st.subheader("Who to check in with")
queue = action_queue(daily, as_of)
if queue.empty:
    st.success("No athlete is in Monitor or Discuss on this date.")
else:
    st.dataframe(
        queue[["display_name", "position_group", "readiness_status", "readiness_score", "top_contributing_factor",
               "data_confidence", "action_note"]],
        hide_index=True,
        width="stretch",
        column_config={
            "display_name": "Athlete",
            "position_group": "Position",
            "readiness_status": "Status",
            "readiness_score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.0f"),
            "top_contributing_factor": "Primary reason",
            "data_confidence": "Confidence",
            "action_note": "Suggested next step",
        },
    )

left, right = st.columns([1.2, 1])
with left:
    st.plotly_chart(plots.status_board(today.dropna(subset=["readiness_score"])), width="stretch")
with right:
    team = query(
        "SELECT * FROM mart_team_daily WHERE date BETWEEN ? AND ? ORDER BY date",
        ((as_of - pd.Timedelta(days=60)).strftime("%Y-%m-%d"), as_of.strftime("%Y-%m-%d")),
    )
    st.plotly_chart(plots.team_trend(team), width="stretch")

with st.expander("What if the thresholds were different?"):
    normal, monitor = thresholds()
    scored = daily.dropna(subset=["readiness_score"])
    new_normal = st.slider("Flag when the score is below", 50, 95, int(normal), key="what_if_normal")
    new_discuss = st.slider("Discuss when the score is below", 30, new_normal, min(int(monitor), new_normal), key="what_if_discuss")
    today_scores = today.dropna(subset=["readiness_score"])
    a, b, c = st.columns(3)
    a.metric("Flagged today", int((today_scores["readiness_score"] < new_normal).sum()),
             f"{int((today_scores['readiness_score'] < new_normal).sum()) - len(queue):+d} vs current")
    b.metric("Of which Discuss", int((today_scores["readiness_score"] < new_discuss).sum()))
    c.metric("Flag rate, last 60 days",
             f"{(scored['readiness_score'] < new_normal).mean() * 100:.0f}%" if len(scored) else "—")
    st.caption("This preview changes nothing. To change the rule, edit config/settings.yaml and see Alert quality for what it costs.")
