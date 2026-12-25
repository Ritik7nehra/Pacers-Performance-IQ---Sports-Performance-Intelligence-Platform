import numpy as np
import plotly.express as px
import streamlit as st
from labels import column_config
from notes import metric_notes

from data import query, report_csv, review_date
from src.reporting import plots, theme

st.title("Performance bridge")
st.caption("Descriptive only. Opponent, role, tactics and score state all move game output.")
metric_notes("Game performance")
games = query(
    """SELECT * FROM mart_game_readiness WHERE date <= ? AND minutes >= 10
       AND readiness_score IS NOT NULL AND performance_index_per36 IS NOT NULL ORDER BY date""",
    (review_date().isoformat(),),
)
if len(games) < 3:
    st.info("Not enough qualifying player-games up to this date.")
    st.stop()

position = st.selectbox("Position group", ["All", *sorted(games["position_group"].dropna().unique())], key="position")
shown = games if position == "All" else games[games["position_group"] == position]
rho = shown[["readiness_score", "performance_index_per36"]].corr(method="spearman").iloc[0, 1]
a, b, c = st.columns(3)
a.metric("Player-games", f"{len(shown):,}")
b.metric("Spearman association", f"{rho:.2f}" if np.isfinite(rho) else "—")
c.metric("Mean minutes", f"{shown['minutes'].mean():.1f}")

figure = px.scatter(shown, x="readiness_score", y="performance_index_per36", color="position_group",
                    color_discrete_map=theme.POSITION_COLORS, opacity=0.6,
                    hover_data=["display_name", "date", "minutes", "efg_pct", "readiness_status"],
                    labels={"readiness_score": "Readiness score that morning",
                            "performance_index_per36": "Performance index per 36", "position_group": "Position"})
figure.update_traces(marker=dict(size=8))
st.plotly_chart(plots.style(figure, 460), width="stretch")

within = report_csv("statistics/within_between.csv")
if within is not None:
    st.subheader("A better day for one athlete, or athletes who simply score higher?")
    st.caption("Mixed model over the whole season, performance index points per 10 readiness points.")
    within = within.assign(comparison=within["comparison"].map(
        {"within_athlete": "Same athlete, better day", "between_athletes": "Athlete against athlete"}))
    st.dataframe(within, hide_index=True, width="stretch", column_config=column_config(within.columns))
per_athlete = report_csv("statistics/per_athlete_associations.csv")
if per_athlete is not None:
    st.subheader("One test per athlete needs a multiple-comparison correction")
    raw_hits, kept = int((per_athlete["p_value"] < 0.05).sum()), int((per_athlete["p_value_bh"] < 0.05).sum())
    st.write(f"{raw_hits} athlete(s) look 'significant' at p < 0.05 before correction; {kept} after "
             "Benjamini-Hochberg.")
    names = query("SELECT athlete_id, display_name FROM dim_athlete")
    named = names.merge(per_athlete, on="athlete_id").drop(columns="athlete_id")
    st.dataframe(named, hide_index=True, width="stretch", column_config=column_config(named.columns))
