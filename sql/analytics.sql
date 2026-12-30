-- SQLite KPI views. All monetary amounts are integer SGD cents until display.
CREATE VIEW IF NOT EXISTS kpi_summary AS
SELECT COUNT(*) AS order_lines,
       COUNT(DISTINCT order_id) AS orders,
       COUNT(DISTINCT CASE WHEN status='completed' THEN order_id END) AS completed_orders,
       COUNT(DISTINCT CASE WHEN status='returned' THEN order_id END) AS returned_orders,
       COUNT(DISTINCT CASE WHEN status='cancelled' THEN order_id END) AS cancelled_orders,
       SUM(net_revenue_cents) AS revenue_cents, SUM(cogs_cents) AS cogs_cents,
       SUM(gross_profit_cents) AS profit_cents,
       1.0*SUM(net_revenue_cents)/NULLIF(COUNT(DISTINCT CASE WHEN status='completed' THEN order_id END),0) AS aov_cents,
       1.0*SUM(gross_profit_cents)/NULLIF(SUM(net_revenue_cents),0) AS gross_margin
FROM fact_order_line;

CREATE VIEW IF NOT EXISTS monthly_sales AS
SELECT d.year_month,
       COUNT(DISTINCT CASE WHEN f.status='completed' THEN f.order_id END) AS completed_orders,
       SUM(CASE WHEN f.status='completed' THEN f.quantity ELSE 0 END) AS units_sold,
       SUM(f.net_revenue_cents) AS revenue_cents,
       SUM(f.cogs_cents) AS cogs_cents,
       SUM(f.gross_profit_cents) AS profit_cents
FROM fact_order_line f JOIN dim_date d USING(order_date)
GROUP BY d.year_month;

CREATE VIEW IF NOT EXISTS category_sales AS
SELECT p.category, SUM(f.net_revenue_cents) AS revenue_cents,
       SUM(f.cogs_cents) AS cogs_cents, SUM(f.gross_profit_cents) AS profit_cents,
       SUM(CASE WHEN f.status='completed' THEN f.quantity ELSE 0 END) AS units_sold
FROM fact_order_line f JOIN dim_product p USING(product_id)
GROUP BY p.category;

CREATE VIEW IF NOT EXISTS channel_sales AS
SELECT channel, COUNT(DISTINCT order_id) AS orders,
       COUNT(DISTINCT CASE WHEN status='completed' THEN order_id END) AS completed_orders,
       COUNT(DISTINCT CASE WHEN status='returned' THEN order_id END) AS returned_orders,
       SUM(net_revenue_cents) AS revenue_cents, SUM(gross_profit_cents) AS profit_cents
FROM fact_order_line GROUP BY channel;

CREATE VIEW IF NOT EXISTS region_sales AS
SELECT c.region, COUNT(DISTINCT CASE WHEN f.status='completed' THEN f.order_id END) AS completed_orders,
       SUM(f.net_revenue_cents) AS revenue_cents, SUM(f.gross_profit_cents) AS profit_cents
FROM fact_order_line f JOIN dim_customer c USING(customer_id) GROUP BY c.region;

-- Distinct orders by category cannot be summed across categories.
CREATE VIEW IF NOT EXISTS repeat_customers AS
WITH customer_orders AS (
 SELECT customer_id, COUNT(DISTINCT order_id) AS completed_orders
 FROM fact_order_line WHERE status='completed' GROUP BY customer_id
)
SELECT COUNT(*) AS purchasing_customers, SUM(CASE WHEN completed_orders>1 THEN 1 ELSE 0 END) AS repeat_customers,
       1.0*SUM(CASE WHEN completed_orders>1 THEN 1 ELSE 0 END)/NULLIF(COUNT(*),0) AS repeat_rate
FROM customer_orders;
