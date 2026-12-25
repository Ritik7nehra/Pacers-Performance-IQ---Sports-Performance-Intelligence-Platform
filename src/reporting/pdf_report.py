"""One-page morning report that staff can read on a phone or print."""

from __future__ import annotations

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.paths import PROCESSED_DIR, REPORTS_DIR
from src.reporting import theme
from src.reporting.figures import RC
from src.reporting.kpis import action_queue, team_kpis

WIDTH = 7.3 * inch


def _trend_image(team: pd.DataFrame, as_of: pd.Timestamp) -> Image:
    window = team[(team["date"] > as_of - pd.Timedelta(days=60)) & (team["date"] <= as_of)]
    with plt.rc_context(RC):
        figure, (top, bottom) = plt.subplots(2, 1, figsize=(7.3, 3.0), sharex=True, height_ratios=[3, 2])
        top.plot(window["date"], window["mean_readiness_score"], color=theme.BLUE)
        top.set_title("Team mean readiness score, last 60 days", fontsize=10)
        bottom.bar(window["date"], window["monitor_count"] + window["discuss_count"], color=theme.INK_SECONDARY, width=0.8)
        bottom.set_title("Athletes flagged per day", fontsize=10)
        bottom.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
        bottom.grid(axis="x", visible=False)
        figure.tight_layout()
        buffer = io.BytesIO()
        figure.savefig(buffer, format="png", metadata={"Software": None})
        plt.close(figure)
    buffer.seek(0)
    return Image(buffer, width=WIDTH, height=3.0 * inch)


def build_report(daily: pd.DataFrame, team: pd.DataFrame, output_path: Path, as_of=None) -> Path:
    styles = getSampleStyleSheet()
    header_color = colors.HexColor(theme.HEADER)
    title = ParagraphStyle("title", parent=styles["Title"], textColor=header_color, alignment=0, fontSize=17, spaceAfter=2)
    heading = ParagraphStyle("heading", parent=styles["Heading3"], textColor=header_color, spaceBefore=10, spaceAfter=4)
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
    cell = ParagraphStyle("cell", parent=styles["BodyText"], fontSize=8.5, leading=10.5)

    kpi = team_kpis(daily, as_of)
    queue = action_queue(daily, kpi["as_of"])
    story = [
        Paragraph("Morning performance report", title),
        Paragraph(
            f"{kpi['as_of']:%A %d %B %Y} · {kpi['athletes']} athletes · synthetic portfolio data, "
            "not affiliated with any team",
            small,
        ),
        Spacer(1, 8),
    ]

    delta = kpi["alert_rate_7d_pct"] - kpi["alert_rate_prior_7d_pct"]
    tiles = [
        ["Discuss", "Monitor", "Team mean score", "Surveys in", "Alert rate, 7 days"],
        [
            str(kpi["discuss"]),
            str(kpi["monitor"]),
            f"{kpi['mean_score']:.0f}",
            f"{kpi['survey_completion_pct']:.0f}%",
            f"{kpi['alert_rate_7d_pct']:.0f}% ({delta:+.0f} pts)",
        ],
    ]
    tile_table = Table(tiles, colWidths=[WIDTH / 5] * 5)
    tile_table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#667085")),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 15),
                ("TEXTCOLOR", (0, 1), (-1, 1), header_color),
                ("LINEABOVE", (0, 0), (-1, 0), 2, colors.HexColor(theme.ACCENT)),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 12),
            ]
        )
    )
    story += [tile_table, Paragraph("Who to check in with", heading)]

    if queue.empty:
        story.append(Paragraph("No athlete is in Monitor or Discuss this morning.", styles["BodyText"]))
    else:
        rows = [["Athlete", "Status", "Score", "Primary reason", "Confidence"]]
        for row in queue.itertuples():
            rows.append(
                [
                    Paragraph(f"{row.display_name} ({row.position_group})", cell),
                    row.readiness_status,
                    f"{row.readiness_score:.0f}",
                    Paragraph(row.top_contributing_factor, cell),
                    row.data_confidence,
                ]
            )
        table = Table(rows, colWidths=[1.6 * inch, 0.8 * inch, 0.55 * inch, 3.35 * inch, 1.0 * inch], repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), header_color),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 1), (-1, -1), 0.5, colors.HexColor("#D9DDE3")),
        ]
        for index, status in enumerate(queue["readiness_status"], start=1):
            tint = {"Discuss": "#F4B8B8", "Monitor": "#FDE5A8"}[status]
            style.append(("BACKGROUND", (1, index), (1, index), colors.HexColor(tint)))
        table.setStyle(TableStyle(style))
        story.append(table)

    story += [
        Paragraph("Context", heading),
        _trend_image(team, kpi["as_of"]),
        Spacer(1, 6),
        Paragraph(
            "Scores compare each athlete with their own recent baseline, using only information available this "
            "morning. A flag is a prompt for a conversation. It is not a diagnosis, an injury prediction or a "
            "participation decision.",
            small,
        ),
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output_path), pagesize=letter, leftMargin=0.6 * inch, rightMargin=0.6 * inch,
        topMargin=0.55 * inch, bottomMargin=0.55 * inch, title="Morning performance report", invariant=1,
    )
    document.build(story)
    return output_path


def build(
    processed_dir: Path = PROCESSED_DIR, reports_dir: Path = REPORTS_DIR, output_path: Path | None = None, as_of=None
) -> Path:
    daily = pd.read_csv(processed_dir / "daily_status.csv", parse_dates=["date"])
    team = pd.read_csv(processed_dir / "team_daily_summary.csv", parse_dates=["date"])
    return build_report(daily, team, output_path or reports_dir / "morning_report.pdf", as_of)


if __name__ == "__main__":
    print(build())
