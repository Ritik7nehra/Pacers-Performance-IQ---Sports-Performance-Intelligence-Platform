import streamlit as st

from data import needs_analysis, report_csv, report_json
from src.paths import FIGURES_DIR

st.title("Statistics and forecasting")
recovery = report_csv("statistics/effect_recovery.csv")
if recovery is None:
    needs_analysis()


def figure(name: str) -> None:
    path = FIGURES_DIR / f"{name}.png"
    if path.exists():
        st.image(str(path), width="stretch")


st.subheader("Can the methods recover effects we know are there?")
figure("effect_recovery")
st.dataframe(recovery, hide_index=True, width="stretch")
repeated = report_csv("statistics/repeated_seasons.csv")
if repeated is not None:
    st.markdown("**Across many simulated seasons** (is one miss bad luck or bias?)")
    st.dataframe(repeated, hide_index=True, width="stretch")
power = report_json("statistics/performance_power.json")
if power:
    st.warning(
        f"Power: detecting the recovery–shooting link needs about {power['player_games_needed_for_80pct_power']:,} "
        f"player-games; this season has {power['player_games_available']:,}."
    )

st.subheader("The test-change rule")
figure("change_rule_audit")

st.subheader("Forecasting next-morning fatigue")
figure("forecast_gain")
scores = report_csv("forecasting/model_comparison.csv")
if scores is not None:
    st.dataframe(scores, hide_index=True, width="stretch")
verdict = report_json("forecasting/verdict.json")
if verdict:
    if verdict["beats_baseline"]:
        st.success(f"{verdict['best_model']} beats the athlete's own 28-day median.")
    else:
        st.info("No model is reliably better than the athlete's own 28-day median, so none is deployed.")
