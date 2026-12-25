import plotly.graph_objects as go
import streamlit as st
from labels import column_config, metric_label
from notes import metric_notes

from data import query, report_csv, review_date
from src.reporting import plots, theme

st.title("Testing lab")
metric_notes("Testing")
options = query("SELECT DISTINCT test_name, metric_name, unit FROM mart_test_change ORDER BY test_name, metric_name")
labels = [f"{r.test_name} · {metric_label(r.metric_name)} ({r.unit})" for r in options.itertuples()]
left, right = st.columns([2, 1])
choice = options.iloc[labels.index(left.selectbox("Test metric", labels, index=labels.index(
    next(label for label in labels if "Jump height" in label)), key="metric"))]

history = query(
    """SELECT t.*, a.display_name FROM mart_test_change t JOIN dim_athlete a USING (athlete_id)
       WHERE t.test_name = ? AND t.metric_name = ? AND t.date <= ? ORDER BY t.date""",
    (choice["test_name"], choice["metric_name"], review_date().isoformat()),
)
if history.empty:
    st.info("No test records up to this date.")
    st.stop()
athletes = sorted(history["display_name"].unique())
selected = right.selectbox("Highlight athlete", athletes, key="test_athlete")

figure = go.Figure()
for (athlete, _), block in history.groupby(["display_name", "side"]):
    if athlete != selected:
        figure.add_trace(go.Scatter(x=block["date"], y=block["session_mean"], mode="lines", showlegend=False,
                                    line=dict(color=theme.GRID, width=1), hoverinfo="skip"))
for side, block in history[history["display_name"] == selected].groupby("side"):
    color = theme.ORANGE if side == "Right" else theme.BLUE
    banded = block.dropna(subset=["baseline_mean", "signal_threshold"])
    if side == "Bilateral" and not banded.empty:
        figure.add_trace(go.Scatter(x=banded["date"], y=banded["baseline_mean"] + banded["signal_threshold"],
                                    mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
        figure.add_trace(go.Scatter(x=banded["date"], y=banded["baseline_mean"] - banded["signal_threshold"],
                                    mode="lines", line=dict(width=0), fill="tonexty",
                                    fillcolor="rgba(37,125,224,0.10)", name="Range of ordinary variation",
                                    hoverinfo="skip"))
    figure.add_trace(go.Scatter(x=block["date"], y=block["session_mean"], mode="lines+markers",
                                name=f"{selected} ({side})", line=dict(color=color, width=2),
                                marker=dict(size=7, color=[theme.CHANGE_COLORS[s] if s in ("Improved", "Declined")
                                                           else color for s in block["change_signal"]]),
                                customdata=block[["change_signal"]].to_numpy(),
                                hovertemplate="%{y:.3f}<br>%{customdata[0]}"))
figure.update_yaxes(title_text=f"{metric_label(choice['metric_name'])} ({choice['unit']})")
st.plotly_chart(plots.style(figure, 440, "Longitudinal results (other athletes in grey)"), width="stretch")
st.caption("Green and red markers are sessions outside the athlete's 90% prediction interval (improved / declined).")

st.subheader("Latest result per athlete")
latest = history.sort_values("date").groupby(["athlete_id", "side"], as_index=False).tail(1)
table = latest[["display_name", "side", "date", "change_signal", "performance_change_pct", "session_mean",
                "baseline_mean", "signal_threshold", "session_cv_pct"]].sort_values("display_name")
st.dataframe(table, hide_index=True, width="stretch", column_config=column_config(table.columns))

reliability = report_csv("statistics/reliability.csv")
if reliability is not None:
    st.subheader("Can this measurement be trusted?")
    row = reliability[(reliability["test_name"] == choice["test_name"])
                      & (reliability["metric_name"] == choice["metric_name"])].iloc[0]
    a, b, c, d = st.columns(4)
    a.metric("ICC(2,1)", f"{row['icc_2_1']:.2f}")
    b.metric("Within-session CV", f"{row['median_cv_pct']:.1f}%")
    c.metric("Standard error", f"{row['sem']:.3f} {choice['unit']}")
    d.metric("Minimal detectable change", f"{row['mdc95']:.3f} {choice['unit']}")
    st.caption("Trial-to-trial reliability across all sessions. Day-to-day reliability needs a test-retest study.")
