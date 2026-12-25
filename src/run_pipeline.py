from __future__ import annotations

from src.build_warehouse import build_database
from src.export_static_dashboard import export_dashboard
from src.feature_engineering import engineer
from src.generate_demo_data import generate


def main() -> None:
    print("1/4 Generating synthetic, de-identified data...")
    generate()
    print("2/4 Engineering individualized features and analytical marts...")
    engineer()
    print("3/4 Building SQLite warehouse and SQL views...")
    build_database()
    print("4/4 Exporting standalone dashboard and action queue...")
    dashboard_path = export_dashboard()
    print(f"Pipeline complete. Open: {dashboard_path}")


if __name__ == "__main__":
    main()
