"""
Lab 4: Capstone - SQL Transformation and Optimization

Generates optimized SQL queries for data transformations and analytics.
Includes query templates, performance optimization, and query execution.
"""

import sys
from typing import Dict
sys.path.insert(0, '.')


class SQLGenerator:
    """Generate optimized SQL queries for transformations."""
    
    @staticmethod
    def generate_silver_customer_transform() -> str:
        """Generate SQL to transform Bronze customers to Silver."""
        return """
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
                CASE WHEN email ~ '^[a-z0-9._%+\\-]+@[a-z0-9.\\-]+\\.[a-z]{2,}$' 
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
        """
    
    @staticmethod
    def generate_silver_order_transform() -> str:
        """Generate SQL to transform Bronze orders to Silver with enrichment."""
        return """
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
        """
    
    @staticmethod
    def generate_gold_dim_customer() -> str:
        """Generate SQL to build customer dimension from Silver."""
        return """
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
        """
    
    @staticmethod
    def generate_gold_fact_orders() -> str:
        """Generate SQL to build order fact table with dimension joins."""
        return """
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
        """
    
    @staticmethod
    def generate_gold_aggregation_daily_revenue() -> str:
        """Generate SQL for daily revenue aggregation."""
        return """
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
        """
    
    @staticmethod
    def generate_reconciliation_bronze_vs_silver() -> str:
        """Generate reconciliation query comparing Bronze to Silver layers."""
        return """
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
        """
    
    @staticmethod
    def generate_data_quality_summary() -> str:
        """Generate data quality summary query."""
        return """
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
        """


class SQLOptimizer:
    """Optimize SQL queries for performance."""
    
    @staticmethod
    def optimization_tips() -> str:
        """Return SQL optimization best practices."""
        return """
        SQL OPTIMIZATION STRATEGIES FOR LAKEHOUSE
        ==========================================
        
        1. PARTITIONING
           - Partition large tables by date (_load_date)
           - Enables partition pruning in queries
           - Use WHERE _load_date >= '2026-12-04' to restrict scans
        
        2. CLUSTERING / SORTING
           - Sort fact tables by frequently joined column (customer_sk)
           - Sort dimension tables by surrogate key
           - Improves compression and query performance
        
        3. INDEXES
           - Create on frequently filtered columns (customer_id, order_id)
           - Create on join columns (customer_sk)
           - Use BITMAP indexes for low-cardinality columns (status)
        
        4. COLUMN PRUNING
           - SELECT only needed columns
           - Avoids unnecessary I/O
           - Improves cache efficiency
        
        5. PREDICATE PUSHDOWN
           - Apply filters early (before joins)
           - Push filters to source tables
           - Reduces data flowing through pipeline
        
        6. WINDOW FUNCTIONS
           - Use ROW_NUMBER() for deduplication (keeps first/last)
           - Use RANK() for ranking with gaps
           - Use DENSE_RANK() for ranking without gaps
           - Window functions can replace self-joins (better performance)
        
        7. CACHING
           - Cache dimension tables (small, referenced frequently)
           - Avoid caching fact tables (large)
           - Use materialized views for complex aggregations
        
        8. JOIN OPTIMIZATION
           - Join smaller tables first
           - Use INNER JOINs when possible (more efficient than OUTER)
           - Broadcast small dimension tables to workers (Spark)
        
        9. AGGREGATION OPTIMIZATION
           - Use GROUP BY with HAVING vs WHERE (HAVING after grouping)
           - Pre-aggregate in Silver layer when possible
           - Use approximate algorithms for large aggregations (HyperLogLog)
        
        10. EXECUTION PLANS
            - Use EXPLAIN to see query plan
            - Look for sequential scans (should be index scans)
            - Check for missing indexes or join inefficiencies
        """
    
    @staticmethod
    def create_indexes_sql() -> str:
        """Generate SQL to create recommended indexes."""
        return """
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
        """


class TransformationGenerator:
    """High-level transformation generation and documentation."""
    
    @staticmethod
    def generate_all_transformations() -> Dict[str, str]:
        """Generate all transformation SQL statements."""
        generator = SQLGenerator()
        return {
            'silver_customer_transform': generator.generate_silver_customer_transform(),
            'silver_order_transform': generator.generate_silver_order_transform(),
            'gold_dim_customer': generator.generate_gold_dim_customer(),
            'gold_fact_orders': generator.generate_gold_fact_orders(),
            'gold_aggregation_daily_revenue': generator.generate_gold_aggregation_daily_revenue(),
            'reconciliation_bronze_vs_silver': generator.generate_reconciliation_bronze_vs_silver(),
            'data_quality_summary': generator.generate_data_quality_summary(),
            'create_indexes': SQLOptimizer.create_indexes_sql(),
        }
    
    @staticmethod
    def save_sql_queries(output_file: str = 'sql/lab4_transformations.sql'):
        """Save all generated SQL queries to file."""
        from pathlib import Path
        
        queries = TransformationGenerator.generate_all_transformations()
        
        Path('sql').mkdir(exist_ok=True)
        
        with open(output_file, 'w') as f:
            f.write("-- Lab 4: Capstone - Generated SQL Transformations\n")
            f.write("-- Auto-generated for Lakehouse Pipeline\n")
            f.write("-- Date: 2026-12-04\n\n")
            
            for query_name, query_sql in queries.items():
                f.write(f"\n-- ============================================================\n")
                f.write(f"-- {query_name.upper()}\n")
                f.write(f"-- ============================================================\n")
                f.write(query_sql)
                f.write("\n")
        
        print(f"SQL queries saved to {output_file}")


if __name__ == "__main__":
    print("\n" + "="*80)
    print("LAB 4: SQL TRANSFORMATION AND OPTIMIZATION")
    print("="*80 + "\n")
    
    # Generate and display optimization tips
    print(SQLOptimizer.optimization_tips())
    
    # Save all SQL queries
    TransformationGenerator.save_sql_queries()
    
    print("\n" + "="*80)
    print("SQL generation complete - See sql/lab4_transformations.sql")
    print("="*80 + "\n")
