-- Lab 2: Reconciliation and Failure Diagnosis Queries
-- Session 2 of 5: Pipelines and Data Quality
--
-- Comprehensive reconciliation queries to verify data integrity
-- across all medallion layers and diagnose pipeline failures

-- ============================================================================
-- PART 1: ROW COUNT RECONCILIATION
-- ============================================================================

-- Reconciliation: Count records at each layer
SELECT 'Count Reconciliation' as check_type,
       'Bronze' as layer,
       COUNT(*) as record_count,
       COUNT(DISTINCT customer_id) as unique_records,
       ROUND(100.0 * COUNT(DISTINCT customer_id) / COUNT(*), 2) as dedup_percentage
FROM raw_customers
UNION ALL
SELECT 'Count Reconciliation',
       'Silver',
       COUNT(*),
       COUNT(DISTINCT customer_id),
       ROUND(100.0 * COUNT(DISTINCT customer_id) / COUNT(*), 2)
FROM clean_customers
UNION ALL
SELECT 'Count Reconciliation',
       'Gold-Facts',
       COUNT(*),
       COUNT(DISTINCT order_id),
       ROUND(100.0 * COUNT(DISTINCT order_id) / COUNT(*), 2)
FROM fact_orders
UNION ALL
SELECT 'Count Reconciliation',
       'Gold-Dims-Cust',
       COUNT(*),
       COUNT(DISTINCT customer_id),
       100.0
FROM dim_customers
UNION ALL
SELECT 'Count Reconciliation',
       'Gold-Dims-Prod',
       COUNT(*),
       COUNT(DISTINCT product_id),
       100.0
FROM dim_products;

-- ============================================================================
-- PART 2: SUM RECONCILIATION (Revenue)
-- ============================================================================

-- Reconciliation: Order amount totals
SELECT 'Sum Reconciliation - Orders' as check_type,
       'Bronze' as layer,
       SUM(CAST(total_amount AS DECIMAL(10, 2))) as total_amount,
       COUNT(*) as record_count
FROM raw_orders
UNION ALL
SELECT 'Sum Reconciliation - Orders',
       'Silver',
       SUM(CAST(total_amount AS DECIMAL(10, 2))),
       COUNT(*)
FROM clean_orders
UNION ALL
SELECT 'Sum Reconciliation - Orders',
       'Gold-Facts',
       SUM(CAST(total_amount AS DECIMAL(10, 2))),
       COUNT(*)
FROM fact_orders;

-- Reconciliation: Order items detail
SELECT 'Sum Reconciliation - Details' as check_type,
       'Bronze' as layer,
       SUM(CAST(line_total AS DECIMAL(10, 2))) as total_line_items,
       COUNT(*) as line_item_count
FROM raw_order_items
UNION ALL
SELECT 'Sum Reconciliation - Details',
       'Silver',
       SUM(CAST(line_total AS DECIMAL(10, 2))),
       COUNT(*)
FROM clean_order_items;

-- ============================================================================
-- PART 3: DUPLICATE DETECTION AND DIAGNOSIS
-- ============================================================================

-- Find duplicates in Bronze layer
SELECT 'Duplicate Analysis - Bronze' as analysis_type,
       customer_id,
       COUNT(*) as duplicate_count,
       'FAIL' as status,
       STRING_AGG(CAST(ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY customer_id) AS VARCHAR), ', ') as row_numbers
FROM raw_customers
GROUP BY customer_id
HAVING COUNT(*) > 1
ORDER BY duplicate_count DESC;

-- Find duplicates in Silver layer (should be 0)
SELECT 'Duplicate Analysis - Silver' as analysis_type,
       customer_id,
       COUNT(*) as duplicate_count,
       CASE WHEN COUNT(*) > 1 THEN 'FAIL' ELSE 'PASS' END as status
FROM clean_customers
GROUP BY customer_id
HAVING COUNT(*) > 1;

-- ============================================================================
-- PART 4: NULL VALUE DIAGNOSIS
-- ============================================================================

-- Find null values in key columns
SELECT 'Null Analysis - Bronze' as analysis_type,
       'Raw Customers' as table_name,
       SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) as null_customer_id,
       SUM(CASE WHEN first_name IS NULL THEN 1 ELSE 0 END) as null_first_name,
       SUM(CASE WHEN email IS NULL THEN 1 ELSE 0 END) as null_email,
       COUNT(*) as total_records,
       CASE 
           WHEN SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) > 0 THEN 'FAIL'
           ELSE 'PASS'
       END as quality_status
FROM raw_customers
UNION ALL
SELECT 'Null Analysis - Silver',
       'Clean Customers',
       SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END),
       SUM(CASE WHEN first_name IS NULL THEN 1 ELSE 0 END),
       SUM(CASE WHEN email IS NULL THEN 1 ELSE 0 END),
       COUNT(*),
       CASE 
           WHEN SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) > 0 THEN 'FAIL'
           ELSE 'PASS'
       END
FROM clean_customers;

-- ============================================================================
-- PART 5: REFERENTIAL INTEGRITY CHECKS
-- ============================================================================

-- Check: All orders have valid customers
SELECT 'Referential Integrity' as check_type,
       'Orders to Customers' as relationship,
       COUNT(DISTINCT o.order_id) as orders_in_silver,
       COUNT(DISTINCT CASE 
           WHEN o.customer_id IN (SELECT customer_id FROM clean_customers)
           THEN o.order_id
       END) as valid_references,
       COUNT(DISTINCT CASE 
           WHEN o.customer_id NOT IN (SELECT customer_id FROM clean_customers)
           THEN o.order_id
       END) as invalid_references,
       CASE 
           WHEN COUNT(DISTINCT CASE 
               WHEN o.customer_id NOT IN (SELECT customer_id FROM clean_customers)
               THEN o.order_id
           END) = 0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM clean_orders o;

-- Check: All order items have valid orders
SELECT 'Referential Integrity',
       'Order Items to Orders',
       COUNT(DISTINCT oi.order_item_id),
       COUNT(DISTINCT CASE 
           WHEN oi.order_id IN (SELECT order_id FROM clean_orders)
           THEN oi.order_item_id
       END),
       COUNT(DISTINCT CASE 
           WHEN oi.order_id NOT IN (SELECT order_id FROM clean_orders)
           THEN oi.order_item_id
       END),
       CASE 
           WHEN COUNT(DISTINCT CASE 
               WHEN oi.order_id NOT IN (SELECT order_id FROM clean_orders)
               THEN oi.order_item_id
           END) = 0 THEN 'PASS'
           ELSE 'FAIL'
       END
FROM clean_order_items oi;

-- ============================================================================
-- PART 6: ORDER AMOUNT RECONCILIATION (LINE ITEMS vs ORDER TOTAL)
-- ============================================================================

-- Reconcile order totals with line item sums
SELECT 'Order Amount Reconciliation' as check_type,
       o.order_id,
       o.total_amount as order_total,
       SUM(oi.line_total) as line_items_total,
       o.total_amount - SUM(oi.line_total) as difference,
       CASE 
           WHEN ABS(o.total_amount - SUM(oi.line_total)) <= 0.01 THEN 'PASS'
           ELSE 'FAIL'
       END as reconciliation_status
FROM clean_orders o
LEFT JOIN clean_order_items oi ON o.order_id = oi.order_id
GROUP BY o.order_id, o.total_amount
ORDER BY ABS(o.total_amount - SUM(oi.line_total)) DESC;

-- ============================================================================
-- PART 7: LINEAGE TRACKING (TRACING FAILURES)
-- ============================================================================

-- Trace a customer through all layers
SELECT 'Lineage Tracing' as analysis_type,
       1 as layer_order,
       'Bronze' as layer,
       COUNT(*) as record_count,
       COUNT(DISTINCT customer_id) as distinct_ids
FROM raw_customers
UNION ALL
SELECT 'Lineage Tracing',
       2,
       'Silver',
       COUNT(*),
       COUNT(DISTINCT customer_id)
FROM clean_customers
UNION ALL
SELECT 'Lineage Tracing',
       3,
       'Gold-Dimension',
       COUNT(*),
       COUNT(DISTINCT customer_id)
FROM dim_customers
ORDER BY layer_order;

-- Identify records lost between layers
SELECT 'Lost Records Analysis' as analysis_type,
       b.customer_id,
       'In Bronze' as found_in_bronze,
       CASE WHEN c.customer_id IS NOT NULL THEN 'Yes' ELSE 'No' END as found_in_silver,
       CASE WHEN d.customer_id IS NOT NULL THEN 'Yes' ELSE 'No' END as found_in_gold
FROM raw_customers b
LEFT JOIN clean_customers c ON b.customer_id = c.customer_id
LEFT JOIN dim_customers d ON b.customer_id = d.customer_id
WHERE c.customer_id IS NULL OR d.customer_id IS NULL
ORDER BY b.customer_id;

-- ============================================================================
-- PART 8: SCHEMA CONSISTENCY CHECK
-- ============================================================================

-- Check data type consistency
SELECT 'Schema Consistency' as check_type,
       COUNT(*) as total_records,
       COUNT(DISTINCT TYPEOF(customer_id)) as customer_id_types,
       COUNT(DISTINCT TYPEOF(total_amount)) as amount_types,
       CASE 
           WHEN COUNT(DISTINCT TYPEOF(customer_id)) = 1 AND COUNT(DISTINCT TYPEOF(total_amount)) = 1 
           THEN 'PASS'
           ELSE 'FAIL'
       END as consistency_status
FROM clean_orders;

-- ============================================================================
-- PART 9: FAILURE IMPACT ANALYSIS
-- ============================================================================

-- Impact of a failure in Bronze → Silver transformation
SELECT 'Failure Impact Analysis' as analysis_type,
       'If duplicates exist in Silver' as failure_scenario,
       COUNT(*) as affected_records,
       COUNT(DISTINCT customer_id) as affected_customers,
       ROUND(100.0 * (COUNT(*) - COUNT(DISTINCT customer_id)) / COUNT(*), 2) as failure_percentage
FROM clean_customers;

-- Impact if referential integrity fails
SELECT 'Failure Impact Analysis',
       'If customer references fail',
       COUNT(DISTINCT CASE 
           WHEN o.customer_id NOT IN (SELECT customer_id FROM clean_customers)
           THEN o.order_id
       END) as affected_orders,
       COUNT(*) as total_orders,
       ROUND(100.0 * COUNT(DISTINCT CASE 
           WHEN o.customer_id NOT IN (SELECT customer_id FROM clean_customers)
           THEN o.order_id
       END) / COUNT(*), 2) as failure_percentage
FROM clean_orders o;

-- ============================================================================
-- PART 10: RECOVERY RECOMMENDATIONS
-- ============================================================================

-- Query to identify records needing reprocessing
SELECT 'Recovery Plan' as recommendation_type,
       'Reprocess duplicates' as action,
       COUNT(*) as affected_records
FROM raw_customers
WHERE customer_id IN (
    SELECT customer_id 
    FROM clean_customers 
    GROUP BY customer_id 
    HAVING COUNT(*) > 1
);

-- Query to identify orphaned records
SELECT 'Recovery Plan',
       'Remove orphaned orders',
       COUNT(DISTINCT o.order_id) as orphaned_count
FROM clean_orders o
WHERE o.customer_id NOT IN (SELECT customer_id FROM clean_customers);

-- ============================================================================
-- PART 11: COMPLETENESS SCORECARD
-- ============================================================================

-- Overall data quality scorecard
SELECT 'Completeness Scorecard' as scorecard_type,
       'Bronze Layer' as layer,
       COUNT(*) as records,
       ROUND(100.0, 2) as completeness_pct,
       'Raw data ingestion' as stage
FROM raw_customers
UNION ALL
SELECT 'Completeness Scorecard',
       'Silver Layer',
       COUNT(*),
       ROUND(100.0 * COUNT(DISTINCT customer_id) / COUNT(*), 2),
       'After deduplication & cleansing'
FROM clean_customers
UNION ALL
SELECT 'Completeness Scorecard',
       'Gold Layer',
       COUNT(*),
       100.0,
       'Analytics-ready'
FROM fact_orders;

-- ============================================================================
-- PART 12: PIPELINE HEALTH CHECK
-- ============================================================================

-- Overall pipeline health status
SELECT 'Pipeline Health Check' as check_category,
       COUNT(DISTINCT CASE WHEN _load_date = CAST(GETDATE() AS DATE) THEN 1 END) as today_loads,
       COUNT(DISTINCT CASE WHEN _source_name IS NOT NULL THEN 1 END) as source_systems,
       MAX(_load_timestamp) as latest_pipeline_run,
       CASE 
           WHEN MAX(_load_timestamp) >= DATEADD(DAY, -1, GETDATE()) THEN 'HEALTHY'
           WHEN MAX(_load_timestamp) >= DATEADD(DAY, -7, GETDATE()) THEN 'WARNING'
           ELSE 'CRITICAL'
       END as health_status
FROM raw_customers;
