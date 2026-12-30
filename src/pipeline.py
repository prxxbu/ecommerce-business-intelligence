"""Validate raw CSV extracts and create a SQLite/CSV star-schema warehouse."""
import argparse
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import tempfile

from src.generate_data import (PRODUCT_FIELDS, CUSTOMER_FIELDS, ORDER_FIELDS,
                               CHANNELS, STATUSES, REGIONS, write_csv)

FACT_FIELDS = ["line_id", "order_id", "order_date", "customer_id", "product_id",
               "channel", "status", "quantity", "discount_pct", "gross_cents",
               "net_revenue_cents", "cogs_cents", "gross_profit_cents"]
DATE_FIELDS = ["order_date", "year", "month_number", "year_month", "quarter"]


def read_csv(path, fields):
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != fields:
            raise ValueError(f"Unexpected headers in {path.name}")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Malformed CSV record in {path.name}")
            yield {key: value.strip() for key, value in row.items()}


def integer(value, minimum, maximum):
    result = int(value)
    if not minimum <= result <= maximum:
        raise ValueError("out of bounds")
    return result


def load_dimensions(raw):
    products, customers = {}, {}
    for row in read_csv(raw / "products.csv", PRODUCT_FIELDS):
        key = row["product_id"]
        if not key or key in products or not row["product_name"] or not row["category"]:
            raise ValueError("Invalid or duplicate product")
        row["unit_price_cents"] = integer(row["unit_price_cents"], 1, 100_000_000)
        row["unit_cost_cents"] = integer(row["unit_cost_cents"], 0, 100_000_000)
        products[key] = row
    for row in read_csv(raw / "customers.csv", CUSTOMER_FIELDS):
        key = row["customer_id"]
        if not key or key in customers or row["region"] not in REGIONS:
            raise ValueError("Invalid or duplicate customer")
        customers[key] = row
    if not products or not customers:
        raise ValueError("Empty dimension")
    return products, customers


def clean_orders(raw, products, customers):
    seen, order_keys = set(), {}
    accepted, rejected = [], []
    for row in read_csv(raw / "orders.csv", ORDER_FIELDS):
        reason = None
        try:
            if not row["line_id"] or not row["order_id"]:
                raise ValueError("missing_id")
            if row["line_id"] in seen:
                raise ValueError("duplicate_line_id")
            try:
                day = date.fromisoformat(row["order_date"])
                if not 2000 <= day.year <= 2100:
                    raise ValueError()
            except ValueError:
                raise ValueError("invalid_date") from None
            if row["product_id"] not in products:
                raise ValueError("unknown_product")
            if row["customer_id"] not in customers:
                raise ValueError("unknown_customer")
            if row["channel"] not in CHANNELS or row["status"] not in STATUSES:
                raise ValueError("invalid_channel_or_status")
            try:
                quantity = integer(row["quantity"], 1, 1000)
            except ValueError:
                raise ValueError("invalid_quantity") from None
            try:
                discount = integer(row["discount_pct"], 0, 100)
            except ValueError:
                raise ValueError("invalid_discount") from None
            signature = (day.isoformat(), row["customer_id"], row["channel"], row["status"])
            if row["order_id"] in order_keys and order_keys[row["order_id"]] != signature:
                raise ValueError("inconsistent_order_header")
            p = products[row["product_id"]]
            gross = quantity * p["unit_price_cents"]
            # Integer cents, round half-up at line level; no floating point currency math.
            completed = row["status"] == "completed"
            revenue = (gross * (100 - discount) + 50) // 100 if completed else 0
            cost = quantity * p["unit_cost_cents"] if completed else 0
            accepted.append({**row, "order_date": day.isoformat(), "quantity": quantity,
                             "discount_pct": discount, "gross_cents": gross,
                             "net_revenue_cents": revenue, "cogs_cents": cost,
                             "gross_profit_cents": revenue - cost})
            seen.add(row["line_id"])
            order_keys[row["order_id"]] = signature
        except ValueError as exc:
            reason = str(exc)
        if reason:
            rejected.append({**row, "reject_reason": reason})
    return accepted, rejected


def calendar(facts):
    first = date(int(min(r["order_date"] for r in facts)[:4]), 1, 1)
    last = date(int(max(r["order_date"] for r in facts)[:4]), 12, 31)
    while first <= last:
        yield (first.isoformat(), first.year, first.month, first.strftime("%Y-%m"),
               (first.month - 1) // 3 + 1)
        first += timedelta(days=1)


DDL = """
PRAGMA foreign_keys = ON;
CREATE TABLE dim_product(product_id TEXT PRIMARY KEY, product_name TEXT NOT NULL,
 category TEXT NOT NULL, unit_price_cents INTEGER NOT NULL, unit_cost_cents INTEGER NOT NULL);
CREATE TABLE dim_customer(customer_id TEXT PRIMARY KEY, region TEXT NOT NULL);
CREATE TABLE dim_date(order_date TEXT PRIMARY KEY, year INTEGER NOT NULL,
 month_number INTEGER NOT NULL, year_month TEXT NOT NULL, quarter INTEGER NOT NULL);
CREATE TABLE fact_order_line(
 line_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, order_date TEXT NOT NULL REFERENCES dim_date(order_date),
 customer_id TEXT NOT NULL REFERENCES dim_customer(customer_id),
 product_id TEXT NOT NULL REFERENCES dim_product(product_id), channel TEXT NOT NULL,
 status TEXT NOT NULL, quantity INTEGER NOT NULL, discount_pct INTEGER NOT NULL,
 gross_cents INTEGER NOT NULL, net_revenue_cents INTEGER NOT NULL, cogs_cents INTEGER NOT NULL,
 gross_profit_cents INTEGER NOT NULL);
CREATE INDEX idx_fact_date ON fact_order_line(order_date);
CREATE INDEX idx_fact_product ON fact_order_line(product_id);
CREATE INDEX idx_fact_customer ON fact_order_line(customer_id);
"""


def run(raw: Path, output: Path):
    if raw.resolve() == output.resolve() or output.resolve() in raw.resolve().parents:
        raise ValueError("Output must be separate from raw input")
    products, customers = load_dimensions(raw)
    facts, rejects = clean_orders(raw, products, customers)
    if not facts:
        raise ValueError("No valid order lines; refusing to replace output")
    dates = list(calendar(facts))
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        stage = Path(temp)
        tables = {
            "dim_product": (PRODUCT_FIELDS, [[p[k] for k in PRODUCT_FIELDS] for p in products.values()]),
            "dim_customer": (CUSTOMER_FIELDS, [[c[k] for k in CUSTOMER_FIELDS] for c in customers.values()]),
            "dim_date": (DATE_FIELDS, dates),
            "fact_order_line": (FACT_FIELDS, [[row[k] for k in FACT_FIELDS] for row in facts]),
        }
        with sqlite3.connect(stage / "retail.sqlite3") as db:
            db.executescript(DDL)
            for table, (fields, rows) in tables.items():
                db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' for _ in fields)})", rows)
                write_csv(stage / f"{table}.csv", fields, rows)
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        rejects_fields = ORDER_FIELDS + ["reject_reason"]
        write_csv(stage / "quarantine.csv", rejects_fields, [[r[k] for k in rejects_fields] for r in rejects])
        metrics = {"input_lines": len(facts) + len(rejects), "accepted_lines": len(facts),
                   "rejected_lines": len(rejects), "distinct_orders": len({r["order_id"] for r in facts}),
                   "completed_orders": len({r["order_id"] for r in facts if r["status"] == "completed"}),
                   "net_revenue_cents": sum(r["net_revenue_cents"] for r in facts),
                   "cogs_cents": sum(r["cogs_cents"] for r in facts),
                   "gross_profit_cents": sum(r["gross_profit_cents"] for r in facts)}
        (stage / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
        for path in stage.iterdir():
            path.replace(output / path.name)
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--output", type=Path, default=Path("warehouse"))
    args = parser.parse_args()
    print(json.dumps(run(args.raw, args.output), indent=2))
