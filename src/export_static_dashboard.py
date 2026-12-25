"""Export a self-contained HTML dashboard that opens without a server."""

from __future__ import annotations

import argparse
import html
from pathlib import Path

import pandas as pd
from jinja2 import Template

from src.paths import OUTPUT_DIR, PROCESSED_DIR, REPORTS_DIR
from src.reporting import plots, theme
from src.reporting.kpis import action_queue, team_kpis

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pacers Performance IQ: portfolio demo</title>
<style>
:root { --header: {{ header }}; --accent: {{ accent }}; --ink: #191919; --muted: #667085; --bg: #f5f6f8; }
* { box-sizing: border-box; }
body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--bg); color: var(--ink); }
header { background: var(--header); color: white; padding: 26px 5vw 20px; border-bottom: 5px solid var(--accent); }
header h1 { margin: 0 0 6px; font-size: clamp(26px, 4vw, 40px); }
header p { margin: 4px 0; max-width: 900px; line-height: 1.5; }
.badge { display: inline-block; margin-top: 8px; padding: 5px 10px; border: 1px solid rgba(255,255,255,.4); border-radius: 999px; font-size: 13px; }
main { width: min(1280px, 94vw); margin: 20px auto 48px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.card, section { background: white; border-radius: 12px; box-shadow: 0 2px 10px rgba(16,24,40,.06); }
.card { padding: 14px 16px; border-top: 3px solid var(--accent); }
.card .value { font-size: 30px; font-weight: 600; color: var(--header); }
.card .label { color: var(--muted); font-size: 13px; }
section { padding: 18px; margin: 16px 0; min-width: 0; }
h2 { margin: 0 0 6px; font-size: 19px; color: var(--header); }
.sub { color: var(--muted); margin: 0 0 12px; line-height: 1.5; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { text-align: left; background: #eef2f6; color: var(--header); padding: 9px; }
td { padding: 8px 9px; border-bottom: 1px solid #e8ecf0; vertical-align: top; }
.note { background: #f3f4f6; border-left: 5px solid var(--accent); padding: 12px 14px; line-height: 1.55; }
footer { color: var(--muted); font-size: 13px; }
</style>
</head>
<body>
<header>
  <h1>Pacers Performance IQ</h1>
  <p>Athlete monitoring, testing reliability, movement screening and measured alert quality, as of {{ as_of }}.</p>
  <span class="badge">Unofficial synthetic-data demonstration: no real Pacers health or biometric data</span>
</header>
<main>
  <div class="cards">
    {% for card in cards %}<div class="card"><div class="value">{{ card.value }}</div><div class="label">{{ card.label }}</div></div>{% endfor %}
  </div>
  <section>
    <h2>Morning action queue</h2>
    <p class="sub">Each flag shows its reason and data confidence. It starts a conversation and makes no medical or participation decision.</p>
    <div class="table-wrap">{{ action_html | safe }}</div>
  </section>
  <section>{{ board | safe }}</section>
  <section>{{ trend | safe }}</section>
  {% if methods %}
  <section>
    <h2>How good are the alerts?</h2>
    <p class="sub">The season is simulated, so the days each athlete was deliberately disrupted are known. Scoring designs are compared at the same alert budget on seasons that were not used for tuning.</p>
    {{ methods | safe }}
  </section>
  {% endif %}
  <section>
    <h2>Data quality</h2>
    <div class="table-wrap">{{ quality_html | safe }}</div>
  </section>
  <section>
    <h2>Interpretation guardrails</h2>
    <div class="note">Athletes are compared with their own recent baselines, using only information available that morning. Test changes must fall outside a prediction interval before they are called changes. Markerless movement outputs are screening features, not diagnoses. Game relationships are descriptive, not causal.</div>
  </section>
  <footer>Deterministic synthetic season. Project owner: Ritik Nehra. Not affiliated with the Indiana Pacers, Pacers Sports &amp; Entertainment or the NBA.</footer>
</main>
</body>
</html>"""


def _table(frame: pd.DataFrame, columns: dict[str, str]) -> str:
    subset = frame[list(columns)].rename(columns=columns)
    return subset.to_html(index=False, border=0, escape=True, float_format=lambda v: f"{v:.1f}")


def export_dashboard(
    output_path: Path = OUTPUT_DIR / "pacers_performance_iq_demo.html",
    processed_dir: Path = PROCESSED_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    daily = pd.read_csv(processed_dir / "daily_status.csv", parse_dates=["date"])
    team = pd.read_csv(processed_dir / "team_daily_summary.csv", parse_dates=["date"])
    quality = pd.read_csv(processed_dir / "data_quality.csv")
    comparison = reports_dir / "alert_quality" / "method_comparison.csv"

    kpi = team_kpis(daily)
    queue = action_queue(daily)
    today = daily[daily["date"] == kpi["as_of"]]

    def figure_html(figure, include_js: bool = False) -> str:
        return figure.to_html(
            full_html=False, include_plotlyjs="inline" if include_js else False,
            config={"displaylogo": False, "responsive": True},
        )

    if queue.empty:
        action_html = "<p>No athlete is in Monitor or Discuss status this morning.</p>"
    else:
        action_html = _table(
            queue,
            {"display_name": "Athlete", "position_group": "Position", "readiness_score": "Score",
             "readiness_status": "Status", "top_contributing_factor": "Primary reason",
             "data_confidence": "Confidence", "action_note": "Suggested next step"},
        )

    page = Template(PAGE, autoescape=True).render(
        header=theme.HEADER,
        accent=theme.ACCENT,
        as_of=html.unescape(f"{kpi['as_of']:%d %B %Y}"),
        cards=[
            {"value": kpi["discuss"], "label": "Discuss this morning"},
            {"value": kpi["monitor"], "label": "Monitor this morning"},
            {"value": f"{kpi['mean_score']:.1f}", "label": "Team mean readiness score"},
            {"value": f"{kpi['survey_completion_pct']:.0f}%", "label": "Wellness surveys completed"},
            {"value": f"{kpi['alert_rate_7d_pct']:.0f}%", "label": "Athlete-days flagged, last 7 days"},
        ],
        action_html=action_html,
        board=figure_html(plots.status_board(today), include_js=True),
        trend=figure_html(plots.team_trend(team)),
        methods=figure_html(plots.method_bars(pd.read_csv(comparison))) if comparison.exists() else "",
        quality_html=_table(
            quality,
            {"dataset": "Dataset", "row_count": "Rows", "key_null_pct": "Key null %",
             "duplicate_key_rows": "Duplicate keys", "all_null_pct": "All-field null %", "quality_status": "Status"},
        ),
    )
    output_path.write_text(page, encoding="utf-8")
    queue.to_csv(output_path.parent / "latest_staff_action_queue.csv", index=False)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a standalone HTML dashboard.")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR / "pacers_performance_iq_demo.html")
    args = parser.parse_args()
    print(f"Exported dashboard: {export_dashboard(args.output)}")


if __name__ == "__main__":
    main()
