"""Static figures for the README, the notebooks and the PDF report."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.paths import FIGURES_DIR, REPORTS_DIR
from src.reporting import theme

RC = {
    "figure.facecolor": theme.SURFACE,
    "axes.facecolor": theme.SURFACE,
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Arial", "DejaVu Sans"],
    "font.size": 10,
    "text.color": theme.INK,
    "axes.labelcolor": theme.INK_SECONDARY,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.edgecolor": theme.BASELINE,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": theme.GRID,
    "grid.linewidth": 0.8,
    "xtick.color": theme.INK_SECONDARY,
    "ytick.color": theme.INK_SECONDARY,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "lines.linewidth": 2.0,
    "legend.frameon": False,
    "savefig.dpi": 160,
    "savefig.bbox": "tight",
}


def method_comparison(summary: pd.DataFrame) -> plt.Figure:
    """Average precision per method, with the shipped method emphasised."""
    with plt.rc_context(RC):
        data = summary.sort_values("average_precision")
        fig, ax = plt.subplots(figsize=(8.6, 5.0))
        colors = [
            theme.BLUE if m == "test_day_baseline" else theme.INK_SECONDARY if m == "original" else theme.MUTED
            for m in data["method"]
        ]
        positions = np.arange(len(data))
        ax.barh(positions, data["average_precision"], color=colors, height=0.62)
        ax.errorbar(
            data["average_precision"], positions,
            xerr=[data["average_precision"] - data["average_precision_ci_low"],
                  data["average_precision_ci_high"] - data["average_precision"]],
            fmt="none", ecolor=theme.INK, elinewidth=1, capsize=2,
        )
        for position, row in zip(positions, data.itertuples(), strict=True):
            ax.text(row.average_precision_ci_high + 0.008, position, f"{row.average_precision:.2f}",
                    va="center", fontsize=9, color=theme.INK)
        ax.set_yticks(positions, data["label"])
        ax.grid(axis="y", visible=False)
        ax.set_xlim(0, float(data["average_precision_ci_high"].max()) * 1.12)
        ax.set_xlabel("Average precision on held-out seasons (higher is better, 95% interval)")
        ax.set_title("Which scoring design finds the disrupted days?", pad=12)
    return fig


def budget_curve(curve: pd.DataFrame) -> plt.Figure:
    """Share of disrupted days caught as staff accept more alerts."""
    # (method, label, colour, vertical nudge in points so end labels never collide)
    series = [
        ("original", "Original pipeline", theme.ORANGE, -7),
        ("test_day_baseline", "Shipped", theme.BLUE, 7),
        ("logistic", "Needs labels (upper reference)", theme.AQUA, 0),
    ]
    with plt.rc_context(RC):
        fig, ax = plt.subplots(figsize=(8.6, 4.4))
        for method, label, color, nudge in series:
            block = curve[curve["method"] == method].sort_values("budget")
            ax.plot(block["budget"] * 100, block["recall"] * 100, color=color, marker="o", markersize=5,
                    markeredgecolor=theme.SURFACE, markeredgewidth=1.2, label=label)
            ax.annotate(label, (block["budget"].iloc[-1] * 100, block["recall"].iloc[-1] * 100),
                        xytext=(8, nudge), textcoords="offset points", va="center", fontsize=9, color=theme.INK)
        ax.axvline(10, color=theme.INK_SECONDARY, linewidth=1.2, linestyle=(0, (6, 4)))
        ax.text(10.4, 6, "10% alert budget", fontsize=9, color=theme.INK_SECONDARY)
        ax.set_xlim(0, 40)
        ax.set_ylim(0, 100)
        ax.set_xlabel("Athlete-days flagged (%)")
        ax.set_ylabel("Disrupted days caught (%)")
        ax.set_title("Catch rate against alert burden", pad=12)
    return fig


def effect_recovery(recovery: pd.DataFrame) -> plt.Figure:
    """One panel per effect because the units differ."""
    with plt.rc_context(RC):
        fig, axes = plt.subplots(len(recovery), 1, figsize=(8.6, 0.95 * len(recovery) + 0.8))
        for ax, row in zip(np.atleast_1d(axes), recovery.itertuples(), strict=True):
            ax.plot([row.ci_low, row.ci_high], [0, 0], color=theme.BLUE, linewidth=2)
            ax.plot(row.estimate, 0, "o", color=theme.BLUE, markersize=8, markeredgecolor=theme.SURFACE)
            ax.plot(row.planted_effect, 0, "|", color=theme.INK, markersize=18, markeredgewidth=2.2)
            ax.axvline(0, color=theme.INK_SECONDARY, linewidth=1, linestyle=(0, (6, 4)))
            span = [row.ci_low, row.ci_high, row.planted_effect, 0.0]
            pad = (max(span) - min(span)) * 0.12
            ax.set_xlim(min(span) - pad, max(span) + pad)
            ax.set_yticks([])
            ax.grid(axis="y", visible=False)
            ax.spines["left"].set_visible(False)
            ax.set_title(f"{row.question}  ({row.unit})", fontsize=10, fontweight="normal", pad=2)
            ax.tick_params(axis="x", labelsize=8)
        fig.suptitle("Planted effects (black tick) against estimates with 95% intervals",
                     x=0.01, ha="left", fontweight="bold", fontsize=12)
        fig.tight_layout()
    return fig


def change_rule_audit(audit: pd.DataFrame) -> plt.Figure:
    with plt.rc_context(RC):
        tests = ["CMJ", "Sprint10m", "COD505", "IMTP"]
        rules = list(dict.fromkeys(audit["rule"]))
        fig, ax = plt.subplots(figsize=(8.6, 3.8))
        width = 0.34
        for index, (rule, color) in enumerate(zip(rules, [theme.ORANGE, theme.BLUE], strict=True)):
            block = audit[audit["rule"] == rule].set_index("test_name").reindex(tests)
            x = np.arange(len(tests)) + (index - 0.5) * (width + 0.02)
            values = block["flag_rate_pct"]
            ax.bar(x, values.fillna(0), width=width, color=color, label=rule)
            for xpos, value in zip(x, values, strict=True):
                ax.text(xpos, (0 if pd.isna(value) else value) + 1.2,
                        "never ran" if pd.isna(value) else f"{value:.0f}%", ha="center", fontsize=9)
        ax.set_xticks(np.arange(len(tests)), tests)
        ax.set_ylim(0, 70)
        ax.grid(axis="x", visible=False)
        ax.set_ylabel("Sessions called a real change (%)")
        ax.set_title("Test-change rule, before and after", pad=12)
        ax.legend(loc="upper right", fontsize=9)
    return fig


def forecast_gain(scores: pd.DataFrame) -> plt.Figure:
    with plt.rc_context(RC):
        data = scores[scores["mae_gain_vs_baseline"] != 0].sort_values("mae_gain_vs_baseline")
        fig, ax = plt.subplots(figsize=(8.6, 2.9))
        positions = np.arange(len(data))
        ax.hlines(positions, data["gain_ci_low"], data["gain_ci_high"], color=theme.BLUE, linewidth=2)
        ax.plot(data["mae_gain_vs_baseline"], positions, "o", color=theme.BLUE, markersize=8,
                markeredgecolor=theme.SURFACE)
        ax.axvline(0, color=theme.INK_SECONDARY, linewidth=1.2, linestyle=(0, (6, 4)))
        ax.set_yticks(positions, data["model"])
        ax.set_ylim(-0.6, len(data) - 0.4)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("Error reduction vs the athlete's 28-day median (fatigue points; right of line is better)")
        ax.set_title("Does a model beat the simple baseline?", pad=12)
    return fig


def build_all(reports_dir: Path = REPORTS_DIR, figures_dir: Path = FIGURES_DIR) -> list[Path]:
    figures_dir.mkdir(parents=True, exist_ok=True)
    plan = {
        "alert_method_comparison": (method_comparison, "alert_quality/method_comparison.csv"),
        "alert_budget_curve": (budget_curve, "alert_quality/alert_budget_curve.csv"),
        "effect_recovery": (effect_recovery, "statistics/effect_recovery.csv"),
        "change_rule_audit": (change_rule_audit, "statistics/change_rule_audit.csv"),
        "forecast_gain": (forecast_gain, "forecasting/model_comparison.csv"),
    }
    written = []
    for name, (builder, source) in plan.items():
        figure = builder(pd.read_csv(reports_dir / source))
        path = figures_dir / f"{name}.png"
        with plt.rc_context(RC):
            figure.savefig(path, metadata={"Software": None})
        plt.close(figure)
        written.append(path)
    return written


if __name__ == "__main__":
    for path in build_all():
        print(path)
