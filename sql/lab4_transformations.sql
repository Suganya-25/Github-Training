-- Lab 4: Capstone - Generated SQL Transformations
-- Auto-generated for Lakehouse Pipeline
-- Date: 2026-12-04


-- ============================================================
-- SILVER_CUSTOMER_TRANSFORM
-- ============================================================

        WITH customer_dedup AS (
            SELECT 
                customer_id,
                first_name,
                last_name,
                LOWER(TRIM(email)) as email,
                TRIM(phone) as phone,
                address,
                city,
                state,
                zip,
                country,
                created_date,
                customer_segment,
                _load_date,
                _load_timestamp,
                _source_name,
                ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY _load_timestamp DESC) as rn
            FROM bronze_customers
        ),
        customer_validation AS (
            SELECT 
                *,
                CASE WHEN email ~ '^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$' 
                     THEN 1 ELSE 0 END as is_valid_email,
                CASE WHEN phone ~ '^[0-9]{3}-[0-9]{4}$' 
                     THEN 1 ELSE 0 END as is_valid_phone,
                CASE WHEN COUNT(*) OVER (PARTITION BY email) > 1 
                     THEN 1 ELSE 0 END as is_duplicate
            FROM customer_dedup
            WHERE rn = 1  -- Keep only latest
        ),
        customer_quality AS (
            SELECT 
                *,
                ROUND((
                    CASE WHEN email IS NOT NULL THEN 20 ELSE 0 END +
                    CASE WHEN phone IS NOT NULL THEN 20 ELSE 0 END +
                    CASE WHEN address IS NOT NULL THEN 20 ELSE 0 END +
                    CASE WHEN created_date IS NOT NULL THEN 20 ELSE 0 END +
                    CASE WHEN customer_segment IS NOT NULL THEN 20 ELSE 0 END
                ) / 100.0, 2) as quality_score
            FROM customer_validation
        )
        SELECT * FROM customer_quality
        ORDER BY customer_id;
        

-- ============================================================
-- SILVER_ORDER_TRANSFORM
-- ============================================================

        WITH order_validation AS (
            SELECT 
                o.order_id,
                o.customer_id,
                o.order_date,
                o.total_amount,
                o.currency,
                o.status,
                o.items_count,
                CASE WHEN o.total_amount > 0 THEN 1 ELSE 0 END as is_valid_amount,
                CASE 
                    WHEN o.total_amount > 500 THEN 'High'
                    WHEN o.total_amount > 100 THEN 'Medium'
                    ELSE 'Low'
                END as order_value_class,
                o._load_date,
                o._load_timestamp,
                o._source_name
            FROM bronze_orders o
        ),
        order_enriched AS (
            SELECT 
                *,
                CASE 
                    WHEN currency = 'USD' THEN total_amount
                    WHEN currency = 'EUR' THEN total_amount * 1.1
                    WHEN currency = 'GBP' THEN total_amount * 1.25
                    ELSE total_amount
                END as amount_usd,
                ROUND((
                    CASE WHEN order_id IS NOT NULL THEN 25 ELSE 0 END +
                    CASE WHEN customer_id IS NOT NULL THEN 25 ELSE 0 END +
                    CASE WHEN total_amount IS NOT NULL THEN 25 ELSE 0 END +
                    CASE WHEN order_date IS NOT NULL THEN 25 ELSE 0 END
                ) / 100.0, 2) as quality_score
            FROM order_validation
        )
        SELECT * FROM order_enriched
        ORDER BY order_id;
        

-- ============================================================
-- GOLD_DIM_CUSTOMER
-- ============================================================

        WITH customer_scd2 AS (
            SELECT 
                ROW_NUMBER() OVER (ORDER BY sc.customer_id) as customer_sk,
                sc.customer_id,
                sc.first_name,
                sc.last_name,
                sc.email,
                sc.phone,
                sc.city,
                sc.state,
                sc.customer_segment,
                sc._load_timestamp as _valid_from,
                NULL as _valid_to,
                1 as _is_current
            FROM silver_customers sc
            WHERE sc.is_duplicate = 0
        )
        SELECT * FROM customer_scd2
        ORDER BY customer_sk;
        

-- ============================================================
-- GOLD_FACT_ORDERS
-- ============================================================

        WITH order_facts AS (
            SELECT 
                ROW_NUMBER() OVER (ORDER BY so.order_id) as order_sk,
                so.order_id,
                dc.customer_sk,
                so.order_date,
                so.total_amount,
                so.amount_usd,
                so.currency,
                so.status,
                so.order_value_class,
                so._load_timestamp
            FROM silver_orders so
            LEFT JOIN gold_dim_customer dc 
                ON so.customer_id = dc.customer_id 
                AND dc._is_current = 1
            WHERE so.is_valid_amount = 1
        )
        SELECT * FROM order_facts
        ORDER BY order_sk;
        

-- ============================================================
-- GOLD_AGGREGATION_DAILY_REVENUE
-- ============================================================

        SELECT 
            DATE(fo.order_date) as revenue_date,
            COUNT(*) as order_count,
            COUNT(DISTINCT fo.customer_sk) as unique_customers,
            ROUND(SUM(fo.amount_usd), 2) as total_revenue_usd,
            ROUND(AVG(fo.amount_usd), 2) as avg_order_value,
            fo.order_value_class,
            COUNT(*) FILTER (WHERE fo.status = 'completed') as completed_orders,
            COUNT(*) FILTER (WHERE fo.status = 'pending') as pending_orders,
            COUNT(*) FILTER (WHERE fo.status = 'cancelled') as cancelled_orders
        FROM gold_fact_orders fo
        GROUP BY DATE(fo.order_date), fo.order_value_class
        ORDER BY revenue_date DESC, order_value_class;
        

-- ============================================================
-- RECONCILIATION_BRONZE_VS_SILVER
-- ============================================================

        WITH bronze_counts AS (
            SELECT 
                'customers' as table_name,
                COUNT(*) as record_count,
                COUNT(DISTINCT customer_id) as unique_records
            FROM bronze_customers
            UNION ALL
            SELECT 
                'orders',
                COUNT(*),
                COUNT(DISTINCT order_id)
            FROM bronze_orders
        ),
        silver_counts AS (
            SELECT 
                'customers' as table_name,
                COUNT(*) as record_count,
                COUNT(DISTINCT customer_id) as unique_records
            FROM silver_customers
            UNION ALL
            SELECT 
                'orders',
                COUNT(*),
                COUNT(DISTINCT order_id)
            FROM silver_orders
        )
        SELECT 
            b.table_name,
            b.record_count as bronze_count,
            s.record_count as silver_count,
            (b.record_count - s.record_count) as difference,
            ROUND((s.record_count::float / b.record_count) * 100, 2) as silver_pct
        FROM bronze_counts b
        JOIN silver_counts s ON b.table_name = s.table_name
        ORDER BY b.table_name;
        

-- ============================================================
-- DATA_QUALITY_SUMMARY
-- ============================================================

        SELECT 
            'customers' as table_name,
            COUNT(*) as total_records,
            ROUND(AVG(quality_score), 2) as avg_quality_score,
            COUNT(*) FILTER (WHERE quality_score >= 0.9) as excellent_records,
            COUNT(*) FILTER (WHERE quality_score >= 0.7 AND quality_score < 0.9) as good_records,
            COUNT(*) FILTER (WHERE quality_score < 0.7) as poor_records,
            COUNT(*) FILTER (WHERE is_duplicate = 1) as duplicate_records
        FROM silver_customers
        UNION ALL
        SELECT 
            'orders',
            COUNT(*),
            ROUND(AVG(quality_score), 2),
            COUNT(*) FILTER (WHERE quality_score >= 0.9),
            COUNT(*) FILTER (WHERE quality_score >= 0.7 AND quality_score < 0.9),
            COUNT(*) FILTER (WHERE quality_score < 0.7),
            0
        FROM silver_orders
        ORDER BY table_name;
        

-- ============================================================
-- CREATE_INDEXES
-- ============================================================

        -- Dimension Indexes (fast lookups)
        CREATE INDEX idx_dim_customer_id ON gold_dim_customer(customer_id);
        CREATE INDEX idx_dim_product_id ON gold_dim_product(product_id);
        
        -- Fact Indexes (fast scans with filter)
        CREATE INDEX idx_fact_orders_customer_sk ON gold_fact_orders(customer_sk);
        CREATE INDEX idx_fact_orders_date ON gold_fact_orders(order_date);
        CREATE INDEX idx_fact_orders_status ON gold_fact_orders(status);
        
        -- Join Indexes (speed up common joins)
        CREATE INDEX idx_fact_orders_composite ON gold_fact_orders(customer_sk, order_date);
        
        -- Quality columns
        CREATE INDEX idx_silver_customer_quality ON silver_customers(quality_score);
        
