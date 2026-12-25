"""Interactive Plotly charts shared by the Streamlit app and the standalone HTML.

Rules followed throughout: one y-axis per chart, one unit per axis, colour
follows the entity, and status colours mean status.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.reporting import theme


def style(fig: go.Figure, height: int = 380, title: str | None = None) -> go.Figure:
    fig.update_layout(
        height=height,
        title=dict(text=title, x=0, xanchor="left", font=dict(size=15)) if title else None,
        font=dict(family=theme.FONT, color=theme.INK, size=12),
        paper_bgcolor=theme.SURFACE,
        plot_bgcolor=theme.SURFACE,
        margin=dict(l=10, r=10, t=60 if title else 20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1, title_text=""),
        hoverlabel=dict(bgcolor=theme.SURFACE, font=dict(family=theme.FONT)),
    )
    fig.update_xaxes(gridcolor=theme.GRID, linecolor=theme.BASELINE, zeroline=False)
    fig.update_yaxes(gridcolor=theme.GRID, linecolor=theme.BASELINE, zeroline=False)
    return fig


def status_board(today: pd.DataFrame) -> go.Figure:
    data = today.sort_values("readiness_score")
    fig = px.bar(
        data,
        x="readiness_score",
        y="display_name",
        orientation="h",
        color="readiness_status",
        color_discrete_map=theme.STATUS_COLORS,
        text="readiness_status",
        hover_data=["position_group", "top_contributing_factor", "data_confidence"],
        labels={"readiness_score": "Readiness score", "display_name": "", "readiness_status": "Status"},
    )
    fig.update_traces(textposition="inside", insidetextanchor="start", marker_line_width=0)
    fig.update_yaxes(categoryorder="array", categoryarray=data["display_name"].tolist()[::-1])
    fig.update_xaxes(range=[0, 100])
    return style(fig, max(300, 30 * len(data) + 90), "Individual status board")


def team_trend(team: pd.DataFrame) -> go.Figure:
    """Score and alert count in two stacked panels rather than on two axes."""
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.6, 0.4], vertical_spacing=0.12,
                        subplot_titles=("Team mean readiness score", "Athletes flagged"))
    fig.add_trace(go.Scatter(x=team["date"], y=team["mean_readiness_score"], mode="lines", name="Team mean",
                             line=dict(color=theme.BLUE, width=2)), row=1, col=1)
    fig.add_trace(go.Bar(x=team["date"], y=team["monitor_count"] + team["discuss_count"], name="Flagged",
                         marker_color=theme.INK_SECONDARY), row=2, col=1)
    fig.update_layout(showlegend=False, hovermode="x unified")
    return style(fig, 420)


def small_multiples(frame: pd.DataFrame, panels: list[tuple[str, str]], title: str | None = None) -> go.Figure:
    """One panel per measure, for measures whose units differ."""
    fig = make_subplots(rows=len(panels), cols=1, shared_xaxes=True, vertical_spacing=0.09,
                        subplot_titles=[label for _, label in panels])
    for row, (column, label) in enumerate(panels, start=1):
        data = frame.dropna(subset=[column])
        fig.add_trace(go.Scatter(x=data["date"], y=data[column], mode="lines+markers", name=label,
                                 line=dict(color=theme.BLUE, width=2), marker=dict(size=5)), row=row, col=1)
    fig.update_layout(showlegend=False, hovermode="x unified")
    return style(fig, 150 * len(panels) + 60, title)


def readiness_history(history: pd.DataFrame, normal: float, monitor: float) -> go.Figure:
    fig = go.Figure(go.Scatter(x=history["date"], y=history["readiness_score"], mode="lines+markers",
                               line=dict(color=theme.BLUE, width=2), marker=dict(size=5), name="Score"))
    for value, label in [(normal, "Monitor below"), (monitor, "Discuss below")]:
        fig.add_hline(y=value, line_dash="dash", line_width=1.5, line_color=theme.INK_SECONDARY,
                      annotation_text=f"{label} {value:.0f}", annotation_position="bottom left",
                      annotation_bgcolor="rgba(255,255,255,0.85)")
    fig.update_yaxes(range=[0, 103])
    return style(fig, 340, "Readiness score")


def load_history(history: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=history["date"], y=history["external_load_au"], name="Daily", marker_color=theme.MUTED))
    fig.add_trace(go.Scatter(x=history["date"], y=history["load_7d_mean"], name="7-day mean",
                             line=dict(color=theme.BLUE, width=2)))
    fig.add_trace(go.Scatter(x=history["date"], y=history["load_28d_mean"], name="28-day mean",
                             line=dict(color=theme.ORANGE, width=2)))
    fig.update_yaxes(title_text="External load (AU)")
    fig.update_layout(hovermode="x unified")
    return style(fig, 340, "External load up to the previous day")


def method_bars(summary: pd.DataFrame) -> go.Figure:
    data = summary.sort_values("average_precision")
    colors = [theme.BLUE if m == "test_day_baseline" else theme.INK_SECONDARY if m == "original" else theme.MUTED
              for m in data["method"]]
    fig = go.Figure(
        go.Bar(
            x=data["average_precision"], y=data["label"], orientation="h", marker_color=colors,
            text=data["average_precision"].map("{:.2f}".format), textposition="outside", cliponaxis=False,
            customdata=data[["recall", "precision"]].to_numpy(),
            hovertemplate="%{y}<br>Average precision %{x:.3f}<br>Recall %{customdata[0]:.0%}"
                          "<br>Precision %{customdata[1]:.0%}<extra></extra>",
        )
    )
    fig.update_xaxes(range=[0, float(data["average_precision"].max()) * 1.15],
                     title_text="Average precision on held-out seasons")
    return style(fig, 34 * len(data) + 100)


def budget_lines(curve: pd.DataFrame, methods: list[str], budget: float | None = None) -> go.Figure:
    colors = dict(zip(["test_day_baseline", "original", "logistic", "no_load"], theme.CATEGORICAL[:4], strict=True))
    colors["original"], colors["logistic"] = theme.ORANGE, theme.AQUA
    colors["no_load"] = theme.YELLOW
    fig = go.Figure()
    for method in methods:
        block = curve[curve["method"] == method].sort_values("budget")
        fig.add_trace(go.Scatter(x=block["budget"] * 100, y=block["recall"] * 100, mode="lines+markers",
                                 name=block["label"].iloc[0], line=dict(color=colors.get(method, theme.MUTED), width=2),
                                 marker=dict(size=8),
                                 customdata=block[["precision", "false_alerts_per_athlete_week"]].to_numpy(),
                                 hovertemplate="%{y:.0f}% caught<br>precision %{customdata[0]:.0%}"
                                               "<br>%{customdata[1]:.2f} false alerts per athlete-week"))
    if budget is not None:
        fig.add_vline(x=budget * 100, line_dash="dash", line_width=1.5, line_color=theme.INK_SECONDARY)
    fig.update_xaxes(title_text="Athlete-days flagged (%)")
    fig.update_yaxes(title_text="Disrupted days caught (%)", range=[0, 102])
    fig.update_layout(hovermode="x unified")
    return style(fig, 400)
