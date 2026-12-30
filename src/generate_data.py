"""Generate a deterministic, fictional SGD retail dataset."""
import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
import random

PRODUCTS = [
    ("P01", "Desk Lamp", "Home", 4590, 2300),
    ("P02", "Storage Basket", "Home", 1890, 790),
    ("P03", "Cookware Set", "Kitchen", 11990, 6600),
    ("P04", "Travel Mug", "Kitchen", 2490, 1100),
    ("P05", "Wireless Mouse", "Electronics", 4990, 2800),
    ("P06", "USB Hub", "Electronics", 3990, 2100),
    ("P07", "Running Cap", "Sports", 2990, 1200),
    ("P08", "Yoga Mat", "Sports", 3990, 1750),
    ("P09", "Notebook", "Stationery", 750, 320),
    ("P10", "Pen Set", "Stationery", 1290, 550),
]
PRODUCT_FIELDS = ["product_id", "product_name", "category", "unit_price_cents", "unit_cost_cents"]
CUSTOMER_FIELDS = ["customer_id", "region"]
ORDER_FIELDS = ["line_id", "order_id", "order_date", "customer_id", "product_id",
                "channel", "status", "quantity", "discount_pct"]
CHANNELS = ("Website", "Marketplace", "Mobile App")
STATUSES = ("completed", "returned", "cancelled")
REGIONS = ("Central", "East", "North", "North-East", "West")


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        writer.writerows(rows)


def generate(output: Path, seed: int = 42, order_count: int = 800):
    if order_count < 12:
        raise ValueError("Generate at least 12 orders")
    rng = random.Random(seed)
    customers = [(f"C{i:04}", rng.choice(REGIONS)) for i in range(1, 151)]
    lines = []
    for i in range(1, order_count + 1):
        day = date(2025, 1, 1) + timedelta(days=rng.randrange(365))
        order = f"O{i:05}"
        customer, _ = rng.choice(customers)
        channel = rng.choices(CHANNELS, [50, 32, 18])[0]
        status = rng.choices(STATUSES, [88, 7, 5])[0]
        for j, product in enumerate(rng.sample(PRODUCTS, rng.choices([1, 2, 3], [65, 25, 10])[0]), 1):
            lines.append([f"{order}-{j}", order, day.isoformat(), customer, product[0],
                          channel, status, rng.randint(1, 4), rng.choice([0, 0, 5, 10, 15, 20])])
    # Deliberate duplicate and malformed rows to demonstrate quarantine.
    bad = [lines[0].copy()]
    for key, index, value in [("BAD-DATE", 2, "bad-date"), ("BAD-QTY", 7, -2),
                              ("BAD-PRODUCT", 4, "UNKNOWN"), ("BAD-DISCOUNT", 8, 110)]:
        row = lines[0].copy()
        row[0], row[1], row[index] = key, key, value
        bad.append(row)
    write_csv(output / "products.csv", PRODUCT_FIELDS, PRODUCTS)
    write_csv(output / "customers.csv", CUSTOMER_FIELDS, customers)
    write_csv(output / "orders.csv", ORDER_FIELDS, [*lines, *bad])
    return len(lines) + len(bad)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/raw"))
    parser.add_argument("--orders", type=int, default=800)
    args = parser.parse_args()
    print(f"Generated {generate(args.output, order_count=args.orders)} raw order lines")
