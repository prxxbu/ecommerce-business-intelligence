# Power BI reporting model

The repository provides a tested CSV star schema and DAX measure definitions.
A native .pbix report has not been authored or validated because Power BI
Desktop is not available in the development environment. The Excel workbook
is an actual, formula-linked dashboard for the same SQL output.

## Build the report in Power BI Desktop (Windows)

1. From the repository root, run `python -m src.pipeline`.
2. Open Power BI Desktop. Use Get Data > Text/CSV to import these four files
   from the generated `warehouse/` folder, and name the queries exactly:
   - `fact_order_line.csv` → `fact_order_line`
   - `dim_product.csv` → `dim_product`
   - `dim_customer.csv` → `dim_customer`
   - `dim_date.csv` → `dim_date`
3. In Power Query, set all IDs and category/channel/status/region to Text;
   both order_date columns to Date; quantities, cent amounts, discount_pct,
   year, month_number and quarter to Whole Number. Keep year_month as Text.
4. In Model view create three one-to-many, single-direction relationships
   from each dimension to the fact table:
   - dim_date[order_date] → fact_order_line[order_date]
   - dim_product[product_id] → fact_order_line[product_id]
   - dim_customer[customer_id] → fact_order_line[customer_id]
5. Mark dim_date as a date table using order_date. The generated date dimension
   contains all dates of the full calendar year.
6. Add each measure from `measures.dax` via New measure (one at a time).
   Format dollar measures as SGD currency with 2 decimals, percentage measures
   as percentages and counts as whole numbers.
7. Import `powerbi-theme.json` from View > Themes > Browse for themes.

## Report pages

### Sales overview
- KPI cards: Net Revenue (SGD), Completed Orders, Average Order Value (SGD),
  Gross Profit (SGD), Gross Margin %.
- Line chart: dim_date[year_month] and Net Revenue (SGD), ordered chronologically.
- Column chart: Net Revenue (SGD) by dim_product[category], descending.
- Slicers: year_month, category, channel and region.

### Operations and customer insights
- Bar chart: Orders, Returned Orders and Return Rate % by channel.
- Matrix: region, Completed Orders, Net Revenue (SGD), Gross Profit (SGD).
- Cards: Purchasing Customers, Repeat Customers and Repeat Customer Rate %.
- Table: product_name, Units Sold, Net Revenue (SGD), Gross Profit (SGD).

Do not add per-category distinct order counts to obtain a grand total:
one order can contain multiple categories. DAX computes distinct orders
within the current filter context, including category/region slicers.
Returned and cancelled orders have zero recognized revenue and COGS.

## Verification targets (no filters, included dataset)

- Total orders: 800; completed: 711; returned: 58; cancelled: 31.
- Revenue: S$91,569.93; gross profit: S$41,912.43; margin: 45.77%.
- Average completed-order value: S$128.79; return rate: 7.25%.
- Purchasing customers: 150; repeat customers: 144 (96%).
- Compare against `docs/sample_analytics.json`.

For AWS integration, run the Athena DDL and connect Power BI Desktop through
the Amazon Athena ODBC connector using your own credentials and configured
query results bucket. Use the equivalent integer-typed warehouse tables
or cast raw Athena string columns before creating measures. No live service
connection or published Power BI workspace is included.
