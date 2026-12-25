import streamlit as st
from notes import metric_notes

from data import needs_analysis, report_csv, report_json
from src.reporting import plots

st.title("Alert quality")
metric_notes("Alert quality (simulation only)")
summary = report_csv("alert_quality/method_comparison.csv")
curve = report_csv("alert_quality/alert_budget_curve.csv")
meta = report_json("alert_quality/evaluation_meta.json")
if summary is None or curve is None or meta is None:
    needs_analysis()

st.markdown(
    f"The season is simulated, so the days each athlete was deliberately disrupted are known "
    f"({meta['base_rate']:.1%} of days). Thresholds are fitted on {meta['tuning_seasons']} tuning seasons; "
    f"everything below comes from {meta['evaluation_seasons']} separate seasons."
)
calibration = meta["calibration"]
before, after = calibration["original_pipeline_on_evaluation"], calibration["configured_thresholds_on_evaluation"]
a, b, c, d = st.columns(4)
a.metric("Disrupted days caught", f"{after['recall']:.0%}", f"{(after['recall'] - before['recall']) * 100:+.0f} pts")
b.metric("Flags that were right", f"{after['precision']:.0%}", f"{(after['precision'] - before['precision']) * 100:+.0f} pts")
c.metric("False flags per athlete-week", f"{after['false_alerts_per_athlete_week']:.2f}",
         f"{after['false_alerts_per_athlete_week'] - before['false_alerts_per_athlete_week']:+.2f}", delta_color="inverse")
d.metric("Athlete-days flagged", f"{after['alert_rate']:.0%}",
         f"{(after['alert_rate'] - before['alert_rate']) * 100:+.0f} pts", delta_color="off")
st.caption("Changes are against the original pipeline with its original thresholds.")

st.subheader("Scoring designs compared")
st.plotly_chart(plots.method_bars(summary), width="stretch")

st.subheader("What does a bigger alert list buy?")
names = dict(zip(summary["label"], summary["method"], strict=True))
chosen = st.multiselect("Methods", list(names),
                        default=[label for label, m in names.items() if m in ("test_day_baseline", "original", "logistic")],
                        max_selections=4, key="curve_methods")
if chosen:
    st.plotly_chart(plots.budget_lines(curve, [names[label] for label in chosen], meta["alert_budget"]), width="stretch")
with st.expander("Table view"):
    st.dataframe(summary, hide_index=True, width="stretch")
    scenario = report_csv("alert_quality/scenario_comparison.csv")
    if scenario is not None:
        st.markdown("**Do personal baselines matter?** Only if athletes actually differ:")
        st.dataframe(scenario, hide_index=True, width="stretch")
st.info("The simulator disrupts wellness, so self-report factors look especially strong. Treat this as a test of "
        "the scoring logic, not as evidence about real athletes.")
