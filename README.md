# E-commerce Business Intelligence and ETL Pipeline

An end-to-end business intelligence portfolio project that transforms retail
transactions into an analytics-ready star schema, calculates SQL KPIs, and
presents the results in Excel and a Power BI reporting model. The same Python
pipeline runs locally or via AWS Lambda and Amazon S3; Athena can query the
cloud snapshots.

## Architecture

```mermaid
flowchart LR
    A["Raw CSV: orders, customers, products"] --> B["Python ETL"]
    B --> C["Validation and deduplication"]
    C --> Q["Quarantine + metrics"]
    C --> D["Fact order line + 3 dimensions"]
    D --> E["SQLite · SQL KPI views"]
    E --> F["Excel dashboard"]
    D --> G["Power BI · DAX measures"]
    S["Amazon S3 raw"] --> L["AWS Lambda ETL"]
    L --> T["S3 versioned curated snapshot"]
    T --> H["Amazon Athena SQL"]
    H --> G
```

## Dataset and business definitions

The included data is **synthetic**: 800 orders, 150 fictional customer IDs, 10 products,
five categories and three sales channels in Singapore. The deterministic generator
uses seed 42 for 2025. Each order can have multiple product lines; there are no names,
emails, addresses or other personal identifiers.

- **Order grain:** one unique line_id per row; order_id can repeat.
- **Revenue:** completed-order line quantity × unit price less discount, rounded
  half-up to integer SGD cents. Returned/cancelled orders recognize no net revenue.
- **Gross profit:** revenue minus product cost for completed order lines; excludes
  shipping, taxes, operating costs and other expenses.
- **AOV:** net revenue divided by distinct completed orders.
- **Returns:** returned orders divided by all distinct orders.
- **Repeat customer:** more than one completed order in the selected time period.
- **Data quality:** duplicate lines, invalid dates, nonpositive quantities, unknown
  dimension keys and out-of-bounds discounts are quarantined. Inconsistent order
  attributes are rejected. The first valid line ID is retained.

## Run locally (no API keys or cloud account)

Requires Python 3.11 or 3.12. All ETL/SQL/reporting tests use the Python standard library.

```bash
git clone https://github.com/prxxbu/ecommerce-business-intelligence.git
cd ecommerce-business-intelligence

# The sample CSV data is already included; optionally regenerate it.
python -m src.generate_data

# Clean, reconcile and load the star schema.
python -m src.pipeline

# Calculate business intelligence metrics using SQL.
python -m src.report

# Run automated tests.
python -m unittest discover -s tests -v
```

Generated files are under `warehouse/`: SQLite database, four curated CSV tables,
quarantine CSV, quality metrics JSON, and six SQL analytics extracts. Rerunning the
pipeline refreshes the same local snapshot, without appending duplicate rows.
Individual files replace the previous version after staging; cross-file replacement
is not atomic. The small pipeline reads input into memory and is not a distributed
big-data ETL engine.

## Star schema

| Table | Grain / columns |
|---|---|
| fact_order_line | Line ID, order ID, date, customer/product keys, channel, status, quantity and money in cents |
| dim_product | Product ID, product name, category, price and unit cost |
| dim_customer | Customer ID, region |
| dim_date | Calendar date, year, month, year-month, quarter |

Each dimension has a unique primary key; SQLite enforces foreign keys in the
warehouse load. SQL uses distinct order counts to avoid treating order lines as orders.

## Actual example results

| Metric | Result |
|---|---:|
| Raw order lines | 1,171 |
| Accepted lines | 1,166 |
| Rejected lines | 5 |
| Distinct orders | 800 |
| Completed orders | 711 |
| Net revenue | S$91,569.93 |
| Gross profit | S$41,912.43 |
| Gross margin | 45.77% |
| Average completed order value | S$128.79 |
| Returned orders | 58 (7.25%) |

Kitchen products are the highest revenue category (S$35,383.44).
Website is the highest-revenue channel (S$44,224.21). November is the highest
monthly revenue period (S$9,311.82). These results are from the synthetic dataset,
not real retailer performance.

Reproducible evidence: [quality metrics](docs/sample_quality_metrics.json) and
[SQL results](docs/sample_analytics.json).

## Excel and Power BI

![Actual Excel dashboard preview](docs/dashboard-preview.png)

- Open the actual [Excel dashboard](bi/ecommerce_sales_report.xlsx), which includes
  formula-linked KPIs, a monthly trend chart, category revenue chart, SQL Extract tab
  and a revenue reconciliation check. The snapshot is the included seed-42 data.
  To refresh this example for the same 12 months and categories, replace the SQL
  Extract inputs with the refreshed SQL summaries (convert cents to dollars).
  Extend the workbook ranges if the date or category coverage changes.
- Follow [Power BI setup](bi/POWER_BI.md) for the three model relationships,
  [DAX measures](bi/measures.dax), chart/slicer configuration and [theme](bi/powerbi-theme.json).
  The supplied CSV tables are directly importable after running the ETL.
  A native PBIX file and a live published workspace are not included.

## Optional AWS deployment

The AWS path uses a Python 3.12 Lambda function that downloads the raw CSV
extracts from S3, runs the same ETL code in temporary storage, and uploads a
versioned set of CSV tables plus a manifest. A unique run ID separates outputs.
Athena external tables and views expose each successful snapshot for SQL analysis.

**Costs and access:** use an authorised sandbox and an existing private S3 bucket
with Block Public Access and SSE-S3 enabled; Lambda, S3, Athena and CloudWatch can
incur charges. This example does not create a schedule, public endpoint or bucket.
No AWS credentials are committed. The Lambda adapter is tested using mocked S3,
but the stack and Athena statements have not been exercised in a live AWS account.

### 1. Package and upload

Prerequisites: configured AWS CLI, permission to create Lambda/IAM resources,
a private dedicated S3 bucket in the chosen region, and a zip command.

```bash
export AWS_DEFAULT_REGION=ap-southeast-1
export DATA_BUCKET=your-private-demo-bucket
mkdir -p build
zip -r build/ecommerce-etl.zip src -x '*/__pycache__/*'
aws s3 cp build/ecommerce-etl.zip "s3://$DATA_BUCKET/deployment/ecommerce-etl.zip"
aws s3 cp data/raw/ "s3://$DATA_BUCKET/raw/" --recursive
```

### 2. Deploy and invoke

```bash
aws cloudformation deploy --stack-name ecommerce-bi-demo \
  --template-file infra/lambda-stack.yaml --capabilities CAPABILITY_IAM \
  --parameter-overrides DataBucket="$DATA_BUCKET"
FUNCTION=$(aws cloudformation describe-stacks --stack-name ecommerce-bi-demo \
  --query 'Stacks[0].Outputs[?OutputKey==`FunctionName`].OutputValue | [0]' --output text)
aws lambda invoke --function-name "$FUNCTION" build/lambda-result.json
cat build/lambda-result.json
```

Check that the Lambda output contains a run ID and metrics, not an error.
Inspect the manifest at `s3://YOUR_BUCKET/curated/RUN_ID/manifest.json`.
Only use a run after the manifest has been uploaded.

### 3. Query Athena

In your Athena workgroup, configure an authorized query-results location in a
separate S3 prefix. Replace YOUR_BUCKET and RUN_ID in [sql/athena.sql](sql/athena.sql).
Run each statement separately. External tables point to a particular immutable
run snapshot; to switch to the next successful run, update each raw table's
LOCATION using ALTER TABLE, or recreate only these demo tables. The views cast
CSV string fields to usable data types. Connect your own Power BI Desktop client
to Athena if configured and authorized; see the BI guide.

### 4. Clean up

Delete the demo CloudFormation stack after use. In the dedicated demo bucket,
remove only the uploaded demo files under raw/, deployment/ and curated/ and your
demo query result objects when no longer needed. Drop the demo Athena views and
tables, and remove the demo Lambda log group if desired. Do not delete unrelated data.

```bash
aws cloudformation delete-stack --stack-name ecommerce-bi-demo
aws cloudformation wait stack-delete-complete --stack-name ecommerce-bi-demo
```

## Verification

Seven automated tests cover expected quality metrics, financial reconciliation,
distinct-order counts, rerun idempotence, malformed dimension protection, header
validation and the mocked S3 publication path. GitHub Actions runs the tests,
regenerates warehouse/analytics outputs, compares against saved evidence and
uploads a Power BI-ready artifact. The Excel dashboard was generated, rendered
and checked against SQL metrics. AWS and Power BI Desktop remain deployment/setup
examples requiring verification in their intended environments.

## Repository structure

```text
src/               Synthetic generator, portable ETL, SQL report and Lambda adapter
data/raw/          Synthetic sample input CSVs
sql/               SQLite KPI views and AWS Athena DDL/query
bi/                Excel dashboard, DAX, theme and Power BI setup
infra/             CloudFormation infrastructure
docs/              Actual demo metrics and query results
tests/             ETL, SQL and mocked AWS adapter tests
.github/workflows/ Continuous integration
```
