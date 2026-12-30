from collections import Counter
import csv
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from src.generate_data import generate
from src.pipeline import run
from src.report import export


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw, self.output = self.root / "raw", self.root / "warehouse"
        generate(self.raw)

    def test_expected_dataset_and_quarantine(self):
        metrics = run(self.raw, self.output)
        self.assertEqual(metrics["input_lines"], 1171)
        self.assertEqual(metrics["accepted_lines"], 1166)
        self.assertEqual(metrics["rejected_lines"], 5)
        self.assertEqual(metrics["distinct_orders"], 800)
        with (self.output / "quarantine.csv").open() as f:
            reasons = Counter(r["reject_reason"] for r in csv.DictReader(f))
        self.assertEqual(reasons, Counter({"duplicate_line_id":1, "invalid_date":1,
            "invalid_quantity":1, "unknown_product":1, "invalid_discount":1}))

    def test_currency_and_sql_reconciliation(self):
        metrics = run(self.raw, self.output)
        report = export(self.output / "retail.sqlite3", self.output / "analytics")
        kpi = report["kpi_summary"][0]
        self.assertEqual(kpi["completed_orders"], 711)
        self.assertEqual(kpi["orders"], kpi["completed_orders"]+kpi["returned_orders"]+kpi["cancelled_orders"])
        self.assertEqual(kpi["revenue_cents"], 9156993)
        self.assertEqual(kpi["revenue_cents"], metrics["net_revenue_cents"])
        self.assertEqual(kpi["revenue_cents"] - kpi["cogs_cents"], kpi["profit_cents"])
        for table in ("monthly_sales", "category_sales", "channel_sales", "region_sales"):
            self.assertEqual(sum(r["revenue_cents"] for r in report[table]), kpi["revenue_cents"])
        self.assertEqual(len(report["monthly_sales"]), 12)
        with sqlite3.connect(self.output / "retail.sqlite3") as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("SELECT count(*) FROM fact_order_line WHERE status!='completed' AND net_revenue_cents!=0").fetchone()[0], 0)

    def test_rerun_idempotent(self):
        first = run(self.raw, self.output)
        second = run(self.raw, self.output)
        self.assertEqual(first, second)

    def test_invalid_dimension_does_not_replace_output(self):
        original = run(self.raw, self.output)
        path = self.raw / "products.csv"
        with path.open("a") as f:
            f.write("P01,Duplicate,Home,100,50\n")
        with self.assertRaises(ValueError):
            run(self.raw, self.output)
        self.assertEqual(json.loads((self.output / "metrics.json").read_text()), original)

    def test_header_error(self):
        (self.raw / "orders.csv").write_text("wrong,header\n1,2\n")
        with self.assertRaisesRegex(ValueError, "Unexpected headers"):
            run(self.raw, self.output)


if __name__ == "__main__":
    unittest.main()
