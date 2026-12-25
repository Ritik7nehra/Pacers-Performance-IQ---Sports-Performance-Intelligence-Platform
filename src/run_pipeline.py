"""Run the whole platform: source data → marts → warehouses → analysis → reports."""

from __future__ import annotations

import argparse
import os
import time
from collections.abc import Callable

from src.config import load_config
from src.paths import CLEAN_DIR, DBT_DIR, DUCKDB_PATH, OUTPUT_DIR, PROCESSED_DIR, REPORTS_DIR, ROOT


def dbt_variables(config: dict) -> dict:
    """The dbt model takes its parameters from settings.yaml, not its own copy."""
    analytics = config["analytics"]
    profile = analytics["scoring_profiles"]["weighted_mean"]
    return {
        "baseline_window_days": analytics["baseline_window_days"],
        "minimum_baseline_observations": analytics["minimum_baseline_observations"],
        "test_baseline_sessions": analytics["test_baseline_sessions"],
        "minimum_test_baseline": analytics["minimum_test_baseline"],
        "test_forward_fill_days": analytics["test_forward_fill_days"],
        "test_signal_max_age_days": analytics["test_signal_max_age_days"],
        "robust_z_cap": analytics["robust_z_cap"],
        "points_per_unit": profile["points_per_unit"],
        "normal_threshold": profile["normal"],
        "monitor_threshold": profile["monitor"],
        **{f"weight_{name}": value for name, value in analytics["readiness_weights"].items()},
        **{f"movement_{name}": value for name, value in analytics["movement"].items()},
    }


def run_dbt(config: dict) -> None:
    """Build and test the DuckDB models. Raises if any model or test fails."""
    os.environ.setdefault("DBT_SEND_ANONYMOUS_USAGE_STATS", "False")
    os.environ.setdefault("PPIQ_DUCKDB_PATH", str(DUCKDB_PATH))
    os.environ.setdefault("PPIQ_CLEAN_DIR", str(CLEAN_DIR))
    os.environ.setdefault("PPIQ_PROCESSED_DIR", str(PROCESSED_DIR))

    from dbt.cli.main import dbtRunner

    arguments = [
        "build",
        "--project-dir", str(DBT_DIR),
        "--profiles-dir", str(DBT_DIR),
        "--target-path", str(DBT_DIR / "target"),
        "--log-path", str(DBT_DIR / "logs"),
        "--quiet",
    ]
    if config["analytics"]["scoring_method"] == "weighted_mean":
        arguments += ["--vars", str(dbt_variables(config))]
    else:
        # The SQL model implements the weighted mean only.
        arguments += ["--exclude", "assert_matches_python_pipeline"]
    result = dbtRunner().invoke(arguments)
    if not result.success:
        raise RuntimeError(f"dbt build failed. Run `dbt build --project-dir dbt --profiles-dir dbt` for details. {result.exception or ''}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick", action="store_true",
        help="Fewer simulated seasons for CI and smoke tests. Reports go to outputs/quick_reports/.",
    )
    parser.add_argument("--skip-dbt", action="store_true", help="Skip the DuckDB/dbt build.")
    parser.add_argument("--skip-analysis", action="store_true", help="Data and warehouses only.")
    args = parser.parse_args(argv)
    os.chdir(ROOT)

    # Imported here so --help stays instant.
    from src.build_warehouse import build_database
    from src.export_static_dashboard import export_dashboard
    from src.feature_engineering import engineer
    from src.messy_feeds import export
    from src.quality.cleaning import clean_sources

    config = load_config()
    steps: list[tuple[str, Callable[[], object]]] = [
        ("Write synthetic source files, imperfections included", export),
        ("Clean the sources and log rejected rows", clean_sources),
        ("Check data contracts and build analytical marts", engineer),
        ("Build the SQLite warehouse", build_database),
    ]
    if not args.skip_dbt:
        steps.append(("Build and test the DuckDB models with dbt", lambda: run_dbt(config)))
    if not args.skip_analysis:
        from src.analytics import alert_evaluation, forecasting, statistics
        from src.reporting import (
            data_flow,
            data_model,
            excel_report,
            figures,
            memo,
            pdf_report,
            powerbi_export,
            weekly_report,
        )

        seasons = range(3000, 3004) if args.quick else range(3000, 3040)
        # A quick run must never overwrite the full results with low-sample numbers.
        reports = OUTPUT_DIR / "quick_reports" if args.quick else REPORTS_DIR
        steps += [
            ("Write the data-flow report", lambda: data_flow.build(reports_dir=reports)),
            ("Write the data-model document", lambda: data_model.build(reports_dir=reports)),
            ("Measure alert quality", lambda: alert_evaluation.run(reports / "alert_quality", quick=args.quick)),
            ("Run statistical analyses",
             lambda: statistics.run(output_dir=reports / "statistics", repeated_seeds=seasons)),
            ("Validate the fatigue forecast", lambda: forecasting.run(output_dir=reports / "forecasting")),
            ("Draw figures", lambda: figures.build_all(reports, reports / "figures")),
            ("Write Excel workbook", lambda: excel_report.build(reports_dir=reports)),
            ("Write PDF morning report", lambda: pdf_report.build(reports_dir=reports)),
            ("Write executive summary", lambda: memo.build(reports)),
            ("Write weekly report", lambda: weekly_report.build(reports_dir=reports)),
            ("Export Power BI tables", lambda: powerbi_export.export(reports_dir=reports)),
            ("Export standalone HTML dashboard", lambda: export_dashboard(reports_dir=reports)),
        ]

    started = time.perf_counter()
    for number, (title, step) in enumerate(steps, start=1):
        began = time.perf_counter()
        print(f"[{number:>2}/{len(steps)}] {title} ...", end=" ", flush=True)
        step()
        print(f"{time.perf_counter() - began:.1f}s")
    print(f"Pipeline complete in {time.perf_counter() - started:.0f}s.")
    if not args.skip_analysis:
        print(f"Reports: {reports.relative_to(ROOT)}/   Dashboard: streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
