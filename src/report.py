"""Run SQL KPI views and export reproducible business intelligence summaries."""
import argparse
import csv
import json
from pathlib import Path
import sqlite3

SQL = Path(__file__).resolve().parents[1] / "sql" / "analytics.sql"
VIEWS = {
    "kpi_summary": "", "monthly_sales": " ORDER BY year_month",
    "category_sales": " ORDER BY revenue_cents DESC, category",
    "channel_sales": " ORDER BY revenue_cents DESC, channel",
    "region_sales": " ORDER BY revenue_cents DESC, region", "repeat_customers": "",
}


def export(db_path: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    report = {}
    if not db_path.is_file():
        raise FileNotFoundError("Run python -m src.pipeline first")
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SQL.read_text())
        for name, order in VIEWS.items():
            query = db.execute(f"SELECT * FROM {name}{order}")
            rows = [dict(row) for row in query]
            fields = [col[0] for col in query.description]
            with (output / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fields)
                writer.writeheader()
                writer.writerows(rows)
            report[name] = rows
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("warehouse/retail.sqlite3"))
    parser.add_argument("--output", type=Path, default=Path("warehouse/analytics"))
    args = parser.parse_args()
    print(json.dumps(export(args.database, args.output)["kpi_summary"][0], indent=2))
