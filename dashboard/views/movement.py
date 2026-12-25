import plotly.express as px
import streamlit as st
from notes import metric_notes

from data import query, review_date
from src.reporting import plots, theme

FLAG_COLORS = {
    "Within recent pattern": theme.STATUS_COLORS["Normal"],
    "Monitor movement trial": theme.STATUS_COLORS["Monitor"],
    "Discuss movement trial": theme.STATUS_COLORS["Discuss"],
    "Low confidence - review video": theme.STATUS_COLORS["Building baseline"],
}

st.title("Movement screening")
st.caption("Simulated values, not measured from video. A real 2D video screen needs camera and plane-specific "
           "validation and is never a diagnosis.")
metric_notes("Movement (simulated values)")
movement = query(
    """SELECT m.*, a.display_name FROM mart_movement_session m JOIN dim_athlete a USING (athlete_id)
       WHERE m.date <= ? ORDER BY m.date""",
    (review_date().isoformat(),),
)
if movement.empty:
    st.info("No movement screens up to this date.")
    st.stop()
latest = movement[movement["date"] == movement["date"].max()]

left, right = st.columns(2)
bars = px.bar(latest.sort_values("movement_quality_score"), x="movement_quality_score", y="display_name",
              orientation="h", color="movement_flag", color_discrete_map=FLAG_COLORS,
              hover_data=["landing_asymmetry_pct", "trunk_lean_deg", "pose_confidence"],
              labels={"movement_quality_score": "Screening score", "display_name": "", "movement_flag": "Flag"})
bars.update_xaxes(range=[0, 100])
left.plotly_chart(plots.style(bars, 520, f"Latest screen: {latest['date'].max():%d %b %Y}"), width="stretch")
scatter = px.scatter(latest, x="landing_asymmetry_pct", y="trunk_lean_deg", color="position_group",
                     color_discrete_map=theme.POSITION_COLORS, hover_name="display_name",
                     hover_data=["movement_quality_score", "knee_separation_ratio", "pose_confidence"],
                     labels={"landing_asymmetry_pct": "Landing asymmetry (%)", "trunk_lean_deg": "Trunk lean (degrees)",
                             "position_group": "Position"})
scatter.update_traces(marker=dict(size=11, line=dict(width=2, color=theme.SURFACE)))
right.plotly_chart(plots.style(scatter, 520, "Components"), width="stretch")

athlete = st.selectbox("Trend for", sorted(movement["display_name"].unique()), key="movement_athlete")
st.plotly_chart(
    plots.small_multiples(movement[movement["display_name"] == athlete],
                          [("movement_quality_score", "Screening score"), ("landing_asymmetry_pct", "Asymmetry (%)"),
                           ("trunk_lean_deg", "Trunk lean (degrees)")]),
    width="stretch",
)
