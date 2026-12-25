"""One visual language for the dashboard, the figures and the reports.

Categorical hues are used in a fixed order and follow the entity, never its
rank. Status colours mean status only and always appear with their label.
"""

from __future__ import annotations

# Page chrome (headers, rules). Neutral on purpose: this project uses no team branding.
HEADER = "#1F2937"
ACCENT = "#6B7280"

# Categorical slots, colour-vision-safe in this order.
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
CATEGORICAL = [BLUE, ORANGE, AQUA, YELLOW]
POSITION_COLORS = {"Guard": BLUE, "Wing": ORANGE, "Big": AQUA}

STATUS_COLORS = {
    "Normal": "#0aac23",
    "Monitor": "#fbb315",
    "Discuss": "#dc3c3d",
    "Building baseline": "#8a8f98",
}
CHANGE_COLORS = {
    "Improved": "#0aac23",
    "Stable": "#8a8f98",
    "Declined": "#dc3c3d",
    "Building baseline": "#c9cdd3",
}

INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
BASELINE = "#c2c2c2"
MUTED = "#b9bec6"
SURFACE = "#ffffff"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'
