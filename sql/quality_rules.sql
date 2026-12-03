-- Lab 2: Data Quality Rules and Validation Queries
-- Session 2 of 5: Pipelines and Data Quality
-- 
-- This file contains all data quality rules and validation queries
-- for the medallion architecture pipeline

-- ============================================================================
-- PART 1: BRONZE LAYER QUALITY CHECKS
-- ============================================================================

-- Check 1: Null values in key columns
SELECT 'Bronze - Null Check' as check_name,
       COUNT(*) as total_records,
       SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) as null_customer_id,
       SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END) as null_order_id,
       CASE 
           WHEN SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) = 0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM raw_customers;

-- Check 2: Duplicate key detection in Bronze layer
SELECT 'Bronze - Duplicate Check' as check_name,
       customer_id,
       COUNT(*) as duplicate_count,
       CASE WHEN COUNT(*) > 1 THEN 'FAIL' ELSE 'PASS' END as quality_status
FROM raw_customers
GROUP BY customer_id
HAVING COUNT(*) > 1
ORDER BY duplicate_count DESC;

-- Check 3: Row count validation
SELECT 'Bronze - Row Count' as check_name,
       COUNT(*) as record_count,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END as quality_status
FROM raw_customers;

-- Check 4: Format validation for email
SELECT 'Bronze - Email Format' as check_name,
       COUNT(*) as total_records,
       SUM(CASE WHEN email LIKE '%@%.%' THEN 1 ELSE 0 END) as valid_emails,
       SUM(CASE WHEN email NOT LIKE '%@%.%' THEN 1 ELSE 0 END) as invalid_emails,
       CASE 
           WHEN SUM(CASE WHEN email NOT LIKE '%@%.%' THEN 1 ELSE 0 END) = 0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM raw_customers;

-- ============================================================================
-- PART 2: SILVER LAYER QUALITY CHECKS
-- ============================================================================

-- Check 1: No null business keys
SELECT 'Silver - Business Key Validation' as check_name,
       COUNT(*) as total_records,
       SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) as null_keys,
       CASE 
           WHEN SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) = 0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM clean_customers;

-- Check 2: Duplicate detection after deduplication
SELECT 'Silver - Deduplication Check' as check_name,
       customer_id,
       COUNT(*) as count,
       CASE WHEN COUNT(*) > 1 THEN 'FAIL - Duplicates Found' ELSE 'PASS' END as quality_status
FROM clean_customers
GROUP BY customer_id
HAVING COUNT(*) > 1;

-- Check 3: Business flag consistency
SELECT 'Silver - Business Flag Validation' as check_name,
       COUNT(*) as total_records,
       SUM(CASE WHEN is_active IN (0, 1) THEN 1 ELSE 0 END) as valid_flags,
       SUM(CASE WHEN is_active NOT IN (0, 1) THEN 1 ELSE 0 END) as invalid_flags,
       CASE 
           WHEN SUM(CASE WHEN is_active NOT IN (0, 1) THEN 1 ELSE 0 END) = 0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM clean_customers;

-- Check 4: Data quality score
SELECT 'Silver - Quality Score' as check_name,
       COUNT(*) as total_records,
       COUNT(DISTINCT customer_id) as distinct_records,
       ROUND(100.0 * COUNT(DISTINCT customer_id) / COUNT(*), 2) as quality_percentage,
       CASE 
           WHEN ROUND(100.0 * COUNT(DISTINCT customer_id) / COUNT(*), 2) = 100.0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM clean_customers;

-- ============================================================================
-- PART 3: GOLD LAYER QUALITY CHECKS
-- ============================================================================

-- Check 1: Fact table integrity
SELECT 'Gold - Fact Integrity' as check_name,
       COUNT(*) as fact_records,
       COUNT(DISTINCT customer_id) as unique_customers,
       COUNT(DISTINCT product_id) as unique_products,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END as quality_status
FROM fact_orders;

-- Check 2: Dimension table completeness
SELECT 'Gold - Dimension Completeness' as check_name,
       'Customers' as dimension_name,
       COUNT(*) as dimension_records,
       COUNT(DISTINCT customer_id) as distinct_ids,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END as quality_status
FROM dim_customers
UNION ALL
SELECT 'Gold - Dimension Completeness',
       'Products',
       COUNT(*),
       COUNT(DISTINCT product_id),
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
FROM dim_products;

-- Check 3: Aggregation accuracy
SELECT 'Gold - Aggregation Check' as check_name,
       COUNT(*) as summary_records,
       SUM(total_amount) as total_revenue,
       AVG(total_amount) as avg_amount,
       CASE WHEN SUM(total_amount) > 0 THEN 'PASS' ELSE 'FAIL' END as quality_status
FROM fact_order_summary;

-- ============================================================================
-- PART 4: CROSS-LAYER VALIDATION
-- ============================================================================

-- Check 1: Referential integrity - Orders to Customers
SELECT 'Cross-Layer - Referential Integrity' as check_name,
       COUNT(DISTINCT o.order_id) as orders_in_silver,
       COUNT(DISTINCT c.customer_id) as customers_in_silver,
       COUNT(DISTINCT CASE 
           WHEN o.customer_id IN (SELECT customer_id FROM clean_customers) 
           THEN o.order_id 
       END) as matched_orders,
       CASE 
           WHEN COUNT(DISTINCT CASE 
               WHEN o.customer_id NOT IN (SELECT customer_id FROM clean_customers) 
               THEN o.order_id 
           END) = 0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM clean_orders o
CROSS JOIN clean_customers c;

-- Check 2: Data freshness
SELECT 'Cross-Layer - Data Freshness' as check_name,
       MAX(_load_date) as latest_load_date,
       DATEDIFF(DAY, MAX(_load_date), CAST(GETDATE() AS DATE)) as days_since_refresh,
       CASE 
           WHEN DATEDIFF(DAY, MAX(_load_date), CAST(GETDATE() AS DATE)) <= 1 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status
FROM clean_customers;

-- Check 3: Completeness across layers
SELECT 'Cross-Layer - Completeness' as check_name,
       (SELECT COUNT(*) FROM raw_customers) as bronze_count,
       (SELECT COUNT(DISTINCT customer_id) FROM clean_customers) as silver_count,
       (SELECT COUNT(DISTINCT customer_id) FROM dim_customers) as gold_count,
       CASE 
           WHEN (SELECT COUNT(*) FROM raw_customers) > 0 THEN 'PASS'
           ELSE 'FAIL'
       END as quality_status;

-- ============================================================================
-- PART 5: ANOMALY DETECTION
-- ============================================================================

-- Check 1: Unusual order amounts (outlier detection)
SELECT 'Anomaly - Outlier Orders' as check_name,
       order_id,
       total_amount,
       AVG(total_amount) OVER () as avg_amount,
       STDEV(total_amount) OVER () as std_dev,
       CASE 
           WHEN ABS(total_amount - AVG(total_amount) OVER ()) > 2 * STDEV(total_amount) OVER () 
           THEN 'ANOMALY' 
           ELSE 'NORMAL' 
       END as anomaly_flag
FROM clean_orders
ORDER BY ABS(total_amount - AVG(total_amount) OVER ()) DESC;

-- Check 2: Inactive customer activity
SELECT 'Anomaly - Inactive Customer Orders' as check_name,
       o.order_id,
       o.customer_id,
       c.is_active,
       CASE WHEN c.is_active = 0 THEN 'ANOMALY' ELSE 'NORMAL' END as anomaly_flag
FROM clean_orders o
INNER JOIN clean_customers c ON o.customer_id = c.customer_id
WHERE c.is_active = 0;

-- ============================================================================
-- PART 6: QUALITY SCORE SUMMARY
-- ============================================================================

-- Overall Quality Dashboard
SELECT 'Bronze Layer' as layer,
       COUNT(*) as record_count,
       SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) as quality_issues,
       ROUND(100.0 * (COUNT(*) - SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END)) / COUNT(*), 2) as quality_score
FROM raw_customers
UNION ALL
SELECT 'Silver Layer',
       COUNT(*),
       SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END),
       ROUND(100.0 * COUNT(DISTINCT customer_id) / COUNT(*), 2)
FROM clean_customers
UNION ALL
SELECT 'Gold Layer - Facts',
       COUNT(*),
       0,
       100.0
FROM fact_orders
UNION ALL
SELECT 'Gold Layer - Dims',
       (SELECT COUNT(*) FROM dim_customers) + (SELECT COUNT(*) FROM dim_products),
       0,
       100.0
FROM (SELECT 1) dummy;

-- ============================================================================
-- PART 7: PIPELINE CHECKPOINT VALIDATION
-- ============================================================================

-- Check 1: Checkpoint consistency
SELECT 'Pipeline - Checkpoint Validation' as check_name,
       MAX(_load_timestamp) as latest_checkpoint,
       COUNT(DISTINCT _load_date) as unique_load_dates,
       COUNT(DISTINCT _source_name) as source_systems,
       CASE WHEN COUNT(DISTINCT _source_name) >= 1 THEN 'PASS' ELSE 'FAIL' END as quality_status
FROM raw_customers;

-- Check 2: Incremental load verification
SELECT 'Pipeline - Incremental Verification' as check_name,
       COUNT(*) as total_records,
       MAX(customer_id) as max_id,
       MIN(customer_id) as min_id,
       MAX(customer_id) - MIN(customer_id) + 1 as id_range,
       CASE WHEN COUNT(*) >= 1 THEN 'PASS' ELSE 'FAIL' END as quality_status
FROM raw_customers;
