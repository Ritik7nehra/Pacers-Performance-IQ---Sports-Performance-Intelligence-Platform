"""A fresh checkout, which is what a hosting service runs, builds its own data on the first visit."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

import pytest

from src.paths import ROOT

VISIT = """
from streamlit.testing.v1 import AppTest
app = AppTest.from_file("dashboard/app.py", default_timeout=600).run()
assert not app.exception, app.exception
assert not app.error, [item.value for item in app.error]
print(app.title[0].value)
"""


def test_a_fresh_checkout_builds_its_data_on_the_first_visit(tmp_path) -> None:
    listing = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True)
    if listing.returncode:
        pytest.skip("needs a git checkout to know which files a host would receive")
    for name in filter(None, listing.stdout.split("\0")):
        if (ROOT / name).is_file():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, tmp_path / name)
    assert not (tmp_path / "warehouse.sqlite").exists()

    # Other tests point dbt at their own folders; the copy must use its own.
    environment = {key: value for key, value in os.environ.items() if not key.startswith("PPIQ_")}
    visit = subprocess.run([sys.executable, "-c", VISIT], cwd=tmp_path, env=environment,
                           capture_output=True, text=True, timeout=900)

    assert visit.returncode == 0, visit.stdout[-2000:] + visit.stderr[-3000:]
    assert visit.stdout.strip().endswith("Morning board")
    assert (tmp_path / "warehouse.sqlite").exists() and (tmp_path / "warehouse.duckdb").exists()
