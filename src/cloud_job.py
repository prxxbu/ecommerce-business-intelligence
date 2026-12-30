"""AWS Lambda adapter: S3 raw extracts -> shared ETL -> versioned S3 tables."""
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

from src.pipeline import run

TABLES = ("fact_order_line", "dim_product", "dim_customer", "dim_date")


def process(s3, bucket, raw_prefix, curated_prefix, run_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", run_id):
        raise ValueError("Invalid run ID")
    base = f"{curated_prefix.strip('/')}/{run_id}"
    # Do not overwrite already published immutable run metadata.
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        raw, out = root / "raw", root / "out"
        raw.mkdir()
        for filename in ("orders.csv", "products.csv", "customers.csv"):
            s3.download_file(bucket, f"{raw_prefix.strip('/')}/{filename}", str(raw / filename))
        metrics = run(raw, out)
        for table in TABLES:
            s3.upload_file(str(out / f"{table}.csv"), bucket, f"{base}/{table}/data.csv")
        s3.upload_file(str(out / "quarantine.csv"), bucket, f"{base}/quality/quarantine.csv")
        s3.upload_file(str(out / "metrics.json"), bucket, f"{base}/quality/metrics.json")
        # Publish marker only after all data uploads complete. Athena should query
        # a run prefix only after seeing this marker.
        manifest = {"run_id": run_id, "prefix": base, "metrics": metrics}
        s3.put_object(Bucket=bucket, Key=f"{base}/manifest.json",
                      Body=json.dumps(manifest).encode(), ContentType="application/json")
    return manifest


def handler(event, context):
    import boto3
    # A new run identifier on every invocation avoids overwriting a prior run.
    return process(boto3.client("s3"), os.environ["DATA_BUCKET"],
                   os.environ.get("RAW_PREFIX", "raw"),
                   os.environ.get("CURATED_PREFIX", "curated"), uuid.uuid4().hex)
