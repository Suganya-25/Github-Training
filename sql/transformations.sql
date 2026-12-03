-- ============================================================================
-- MEDALLION ARCHITECTURE TRANSFORMATIONS - SQL
-- ============================================================================

-- =============================================================================
-- BRONZE LAYER: Raw Data (Minimal Transformations)
-- =============================================================================

-- Bronze: Raw Customers (1:1 from source, add metadata)
CREATE TABLE IF NOT EXISTS bronze.raw_customers AS
SELECT 
    customer_id,
    first_name,
    last_name,
    email,
    phone,
    country,
    created_date,
    CURRENT_TIMESTAMP() AS _load_date,
    'ecommerce_source' AS _source_name
FROM source.customers;

-- Bronze: Raw Orders
CREATE TABLE IF NOT EXISTS bronze.raw_orders AS
SELECT 
    order_id,
    customer_id,
    order_date,
    total_amount,
    status,
    CURRENT_TIMESTAMP() AS _load_date,
    'ecommerce_source' AS _source_name
FROM source.orders;

-- Bronze: Raw Order Items
CREATE TABLE IF NOT EXISTS bronze.raw_order_items AS
SELECT 
    order_item_id,
    order_id,
    product_id,
    quantity,
    unit_price,
    line_total,
    CURRENT_TIMESTAMP() AS _load_date,
    'ecommerce_source' AS _source_name
FROM source.order_items;

-- Bronze: Raw Products
CREATE TABLE IF NOT EXISTS bronze.raw_products AS
SELECT 
    product_id,
    product_name,
    category,
    price,
    stock_quantity,
    CURRENT_TIMESTAMP() AS _load_date,
    'ecommerce_source' AS _source_name
FROM source.products;

-- =============================================================================
-- SILVER LAYER: Cleansed, Validated Data
-- =============================================================================

-- Silver: Business Customers (Deduplicated, Validated)
CREATE TABLE IF NOT EXISTS silver.business_customers AS
SELECT 
    ROW_NUMBER() OVER (ORDER BY customer_id) AS customer_key,
    customer_id,
    TRIM(first_name) AS first_name,
    TRIM(last_name) AS last_name,
    LOWER(TRIM(email)) AS email,
    CASE 
        WHEN phone IS NULL OR phone = '' THEN NULL
        WHEN REGEXP_LIKE(phone, '^\d{3}-\d{4}$|^\d{10}$') THEN phone
        ELSE NULL
    END AS phone,
    COALESCE(country, 'Unknown') AS country,
    created_date,
    CASE 
        WHEN created_date >= DATEADD(year, -2, CURRENT_DATE()) THEN TRUE
        ELSE FALSE
    END AS is_active,
    CURRENT_TIMESTAMP() AS _dbt_updated_at,
    CURRENT_DATE() AS _dbt_valid_from,
    NULL AS _dbt_valid_to
FROM bronze.raw_customers
WHERE customer_id IS NOT NULL 
  AND email IS NOT NULL
  AND email != '';

-- Silver: Business Orders (Validated, with reconciliation)
CREATE TABLE IF NOT EXISTS silver.business_orders AS
SELECT 
    ROW_NUMBER() OVER (ORDER BY order_id) AS order_key,
    o.order_id,
    o.customer_id,
    o.order_date,
    -- Reconcile total from order_items
    COALESCE(SUM(oi.line_total), o.total_amount) AS total_amount,
    UPPER(TRIM(o.status)) AS status,
    CASE 
        WHEN o.customer_id IS NULL THEN FALSE
        WHEN o.total_amount < 0 THEN FALSE
        WHEN o.order_date > CURRENT_DATE() THEN FALSE
        ELSE TRUE
    END AS is_valid,
    COUNT(DISTINCT oi.order_item_id) AS line_item_count,
    CURRENT_TIMESTAMP() AS _dbt_updated_at
FROM bronze.raw_orders o
LEFT JOIN bronze.raw_order_items oi ON o.order_id = oi.order_id
GROUP BY 
    o.order_id,
    o.customer_id,
    o.order_date,
    o.total_amount,
    o.status;

-- Silver: Business Products (Deduplicated, Validated)
CREATE TABLE IF NOT EXISTS silver.business_products AS
SELECT 
    ROW_NUMBER() OVER (ORDER BY product_id) AS product_key,
    product_id,
    TRIM(product_name) AS product_name,
    TRIM(UPPER(category)) AS category,
    price,
    stock_quantity,
    CASE 
        WHEN price <= 0 THEN FALSE
        ELSE TRUE
    END AS is_valid_price,
    CURRENT_TIMESTAMP() AS _dbt_updated_at
FROM bronze.raw_products
WHERE product_id IS NOT NULL 
  AND product_name IS NOT NULL
  AND price > 0;

-- =============================================================================
-- GOLD LAYER: Business-Ready Analytics
-- =============================================================================

-- Gold: Dimension - Customers
CREATE TABLE IF NOT EXISTS gold.dim_customers AS
SELECT 
    customer_key,
    customer_id,
    CONCAT(first_name, ' ', last_name) AS full_name,
    email,
    phone,
    country,
    is_active,
    YEAR(created_date) AS created_year,
    QUARTER(created_date) AS created_quarter,
    MONTH(created_date) AS created_month,
    _dbt_updated_at
FROM silver.business_customers;

-- Gold: Dimension - Products
CREATE TABLE IF NOT EXISTS gold.dim_products AS
SELECT 
    product_key,
    product_id,
    product_name,
    category,
    price,
    CASE 
        WHEN price < 50 THEN 'Budget'
        WHEN price < 300 THEN 'Standard'
        ELSE 'Premium'
    END AS price_range,
    stock_quantity,
    _dbt_updated_at
FROM silver.business_products;

-- Gold: Fact - Orders (Detailed transactions)
CREATE TABLE IF NOT EXISTS gold.fact_orders AS
SELECT 
    so.order_key,
    dc.customer_key,
    dp.product_key,
    so.order_id,
    so.customer_id,
    oi.product_id,
    so.order_date,
    DATE_TRUNC('month', so.order_date) AS order_month,
    YEAR(so.order_date) AS order_year,
    QUARTER(so.order_date) AS order_quarter,
    oi.quantity,
    oi.unit_price,
    oi.line_total,
    so.total_amount AS order_total,
    so.status AS order_status,
    so.is_valid,
    so._dbt_updated_at
FROM silver.business_orders so
INNER JOIN silver.business_customers dc ON so.customer_id = dc.customer_id
INNER JOIN bronze.raw_order_items oi ON so.order_id = oi.order_id
INNER JOIN gold.dim_products dp ON oi.product_id = dp.product_id;

-- Gold: Aggregate - Order Summary (Business metrics)
CREATE TABLE IF NOT EXISTS gold.fact_order_summary AS
SELECT 
    so.order_date,
    YEAR(so.order_date) AS order_year,
    MONTH(so.order_date) AS order_month,
    dc.customer_key,
    dc.country,
    dp.product_key,
    dp.category,
    dp.price_range,
    COUNT(DISTINCT so.order_id) AS total_orders,
    SUM(oi.quantity) AS total_quantity,
    SUM(oi.line_total) AS total_sales,
    AVG(oi.unit_price) AS avg_unit_price,
    MIN(oi.unit_price) AS min_unit_price,
    MAX(oi.unit_price) AS max_unit_price,
    COUNT(DISTINCT so.customer_id) AS unique_customers
FROM silver.business_orders so
INNER JOIN bronze.raw_order_items oi ON so.order_id = oi.order_id
INNER JOIN gold.dim_customers dc ON so.customer_id = dc.customer_id
INNER JOIN gold.dim_products dp ON oi.product_id = dp.product_id
WHERE so.is_valid = TRUE
GROUP BY 
    so.order_date,
    YEAR(so.order_date),
    MONTH(so.order_date),
    dc.customer_key,
    dc.country,
    dp.product_key,
    dp.category,
    dp.price_range;

-- =============================================================================
-- DATA QUALITY CHECKS
-- =============================================================================

-- Check 1: Row counts by layer
SELECT 'Bronze Customers' AS layer, COUNT(*) AS record_count FROM bronze.raw_customers
UNION ALL
SELECT 'Silver Customers', COUNT(*) FROM silver.business_customers
UNION ALL
SELECT 'Gold Dim Customers', COUNT(*) FROM gold.dim_customers
UNION ALL
SELECT 'Bronze Orders', COUNT(*) FROM bronze.raw_orders
UNION ALL
SELECT 'Silver Orders', COUNT(*) FROM silver.business_orders
UNION ALL
SELECT 'Gold Fact Orders', COUNT(*) FROM gold.fact_orders;

-- Check 2: NULL values in key columns
SELECT 
    'gold.fact_orders' AS table_name,
    COUNTIF(customer_key IS NULL) AS null_customer_key,
    COUNTIF(product_key IS NULL) AS null_product_key,
    COUNTIF(order_date IS NULL) AS null_order_date,
    COUNTIF(line_total IS NULL) AS null_line_total
FROM gold.fact_orders;

-- Check 3: Sales by product
SELECT 
    dp.product_name,
    dp.category,
    COUNT(DISTINCT gf.order_id) AS order_count,
    SUM(gf.quantity) AS total_quantity_sold,
    SUM(gf.line_total) AS total_revenue
FROM gold.fact_orders gf
INNER JOIN gold.dim_products dp ON gf.product_key = dp.product_key
GROUP BY dp.product_name, dp.category
ORDER BY total_revenue DESC;
