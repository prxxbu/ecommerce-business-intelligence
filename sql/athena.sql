-- Replace YOUR_BUCKET and RUN_ID with a successful manifest's S3 prefix.
-- Run statements separately in Athena. OpenCSVSerde reads strings; cast as needed.
CREATE DATABASE IF NOT EXISTS ecommerce_bi;

CREATE EXTERNAL TABLE IF NOT EXISTS ecommerce_bi.order_line_raw (
 line_id string, order_id string, order_date string, customer_id string,
 product_id string, channel string, status string, quantity string,
 discount_pct string, gross_cents string, net_revenue_cents string,
 cogs_cents string, gross_profit_cents string
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
STORED AS TEXTFILE
LOCATION 's3://YOUR_BUCKET/curated/RUN_ID/fact_order_line/'
TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS ecommerce_bi.product_raw (
 product_id string, product_name string, category string,
 unit_price_cents string, unit_cost_cents string
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
STORED AS TEXTFILE
LOCATION 's3://YOUR_BUCKET/curated/RUN_ID/dim_product/'
TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS ecommerce_bi.customer_raw (
 customer_id string, region string
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
STORED AS TEXTFILE
LOCATION 's3://YOUR_BUCKET/curated/RUN_ID/dim_customer/'
TBLPROPERTIES ('skip.header.line.count'='1');

CREATE EXTERNAL TABLE IF NOT EXISTS ecommerce_bi.date_raw (
 order_date string, year string, month_number string, year_month string, quarter string
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
STORED AS TEXTFILE
LOCATION 's3://YOUR_BUCKET/curated/RUN_ID/dim_date/'
TBLPROPERTIES ('skip.header.line.count'='1');

CREATE OR REPLACE VIEW ecommerce_bi.fact_order_line AS
SELECT line_id, order_id, CAST(order_date AS date) order_date,
 customer_id, product_id, channel, status, CAST(quantity AS bigint) quantity,
 CAST(discount_pct AS bigint) discount_pct, CAST(gross_cents AS bigint) gross_cents,
 CAST(net_revenue_cents AS bigint) net_revenue_cents, CAST(cogs_cents AS bigint) cogs_cents,
 CAST(gross_profit_cents AS bigint) gross_profit_cents
FROM ecommerce_bi.order_line_raw;

CREATE OR REPLACE VIEW ecommerce_bi.dim_product AS
SELECT product_id, product_name, category, CAST(unit_price_cents AS bigint) unit_price_cents,
 CAST(unit_cost_cents AS bigint) unit_cost_cents FROM ecommerce_bi.product_raw;

CREATE OR REPLACE VIEW ecommerce_bi.dim_customer AS SELECT * FROM ecommerce_bi.customer_raw;

CREATE OR REPLACE VIEW ecommerce_bi.dim_date AS
SELECT CAST(order_date AS date) order_date, CAST(year AS bigint) year,
 CAST(month_number AS bigint) month_number, year_month, CAST(quarter AS bigint) quarter
FROM ecommerce_bi.date_raw;

-- Monthly KPI query (currency amounts displayed in SGD).
SELECT d.year_month, COUNT(DISTINCT CASE WHEN f.status='completed' THEN f.order_id END) completed_orders,
 SUM(f.net_revenue_cents)/100.0 net_revenue_sgd,
 SUM(f.gross_profit_cents)/100.0 gross_profit_sgd
FROM ecommerce_bi.fact_order_line f JOIN ecommerce_bi.dim_date d ON f.order_date=d.order_date
GROUP BY d.year_month ORDER BY d.year_month;
