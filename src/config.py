"""Load ``config/settings.yaml`` once and hand out plain dictionaries."""

from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.paths import CONFIG_DIR


@lru_cache(maxsize=8)
def _read(path: str) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Return a private copy of the configuration, safe for callers to mutate."""
    return copy.deepcopy(_read(str(path or CONFIG_DIR / "settings.yaml")))
