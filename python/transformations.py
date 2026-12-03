# ============================================================================
# MEDALLION ARCHITECTURE TRANSFORMATIONS - PYSPARK
# ============================================================================

import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col, when, upper, trim, lower, concat_ws, row_number, 
    current_timestamp, year, quarter, month, sum as spark_sum,
    count, avg, min as spark_min, max as spark_max, coalesce,
    date_trunc, regexp_replace, to_date
)
from pyspark.sql.window import Window
from datetime import datetime, timedelta

class MedallionTransformations:
    """Medallion Architecture ETL Transformations"""
    
    def __init__(self, spark):
        self.spark = spark
        
    # =========================================================================
    # BRONZE LAYER: Raw Data Load
    # =========================================================================
    
    def create_bronze_customers(self, customers_df):
        """Load raw customers to bronze layer with minimal transformation"""
        bronze_customers = customers_df.select(
            col('customer_id'),
            col('first_name'),
            col('last_name'),
            col('email'),
            col('phone'),
            col('country'),
            col('created_date'),
            current_timestamp().alias('_load_date'),
            col('_source_name')
        )
        return bronze_customers
    
    def create_bronze_orders(self, orders_df):
        """Load raw orders to bronze layer"""
        bronze_orders = orders_df.select(
            col('order_id'),
            col('customer_id'),
            col('order_date'),
            col('total_amount'),
            col('status'),
            current_timestamp().alias('_load_date'),
            col('_source_name')
        )
        return bronze_orders
    
    def create_bronze_order_items(self, order_items_df):
        """Load raw order items to bronze layer"""
        bronze_order_items = order_items_df.select(
            col('order_item_id'),
            col('order_id'),
            col('product_id'),
            col('quantity'),
            col('unit_price'),
            col('line_total'),
            current_timestamp().alias('_load_date'),
            col('_source_name')
        )
        return bronze_order_items
    
    def create_bronze_products(self, products_df):
        """Load raw products to bronze layer"""
        bronze_products = products_df.select(
            col('product_id'),
            col('product_name'),
            col('category'),
            col('price'),
            col('stock_quantity'),
            current_timestamp().alias('_load_date'),
            col('_source_name')
        )
        return bronze_products
    
    # =========================================================================
    # SILVER LAYER: Cleansed & Validated Data
    # =========================================================================
    
    def create_silver_customers(self, bronze_customers):
        """
        Transform bronze customers to silver layer:
        - Deduplication
        - Cleansing (trim, standardize)
        - Data quality validation
        - Add business flags (is_active)
        """
        window_spec = Window.partitionBy('customer_id').orderByDesc('created_date')
        
        silver_customers = (bronze_customers
            .filter(col('customer_id').isNotNull() & col('email').isNotNull())
            .withColumn('row_num', row_number().over(window_spec))
            .filter(col('row_num') == 1)
            .drop('row_num')
            .withColumn('first_name', trim(col('first_name')))
            .withColumn('last_name', trim(col('last_name')))
            .withColumn('email', lower(trim(col('email'))))
            .withColumn('phone', when(
                (col('phone').isNull()) | (col('phone') == ''), 
                None
            ).otherwise(col('phone')))
            .withColumn('country', coalesce(col('country'), 'Unknown'))
            .withColumn('is_active', 
                col('created_date') >= to_date(current_timestamp()) - 365*2
            )
            .withColumn('customer_key', 
                row_number().over(Window.orderBy('customer_id')))
            .withColumn('_dbt_updated_at', current_timestamp())
            .withColumn('_dbt_valid_from', to_date(current_timestamp()))
            .select(
                'customer_key', 'customer_id', 'first_name', 'last_name',
                'email', 'phone', 'country', 'created_date', 'is_active',
                '_dbt_updated_at', '_dbt_valid_from'
            )
        )
        return silver_customers
    
    def create_silver_orders(self, bronze_orders, bronze_order_items):
        """
        Transform bronze orders to silver layer:
        - Remove invalid records
        - Reconcile totals with line items
        - Standardize status values
        - Add data quality flags
        """
        # Aggregate order items for reconciliation
        order_summary = (bronze_order_items
            .groupBy('order_id')
            .agg(spark_sum('line_total').alias('calculated_total'),
                 count('order_item_id').alias('line_item_count'))
        )
        
        window_spec = Window.orderBy('order_id')
        
        silver_orders = (bronze_orders
            .join(order_summary, 'order_id', 'left')
            .withColumn('total_amount', 
                coalesce(col('calculated_total'), col('total_amount')))
            .withColumn('status', upper(trim(col('status'))))
            .withColumn('is_valid', 
                when((col('customer_id').isNotNull()) & 
                     (col('total_amount') >= 0) &
                     (col('order_date') <= to_date(current_timestamp())),
                     True
                ).otherwise(False)
            )
            .withColumn('order_key', row_number().over(window_spec))
            .withColumn('_dbt_updated_at', current_timestamp())
            .select(
                'order_key', 'order_id', 'customer_id', 'order_date',
                'total_amount', 'status', 'is_valid', 'line_item_count',
                '_dbt_updated_at'
            )
        )
        return silver_orders
    
    def create_silver_products(self, bronze_products):
        """
        Transform bronze products to silver layer:
        - Deduplication (keep latest)
        - Validation (price > 0)
        - Standardize names and categories
        """
        window_spec = Window.partitionBy('product_id').orderByDesc('_load_date')
        
        silver_products = (bronze_products
            .filter(col('product_id').isNotNull() & col('product_name').isNotNull())
            .withColumn('row_num', row_number().over(window_spec))
            .filter(col('row_num') == 1)
            .drop('row_num')
            .withColumn('product_name', trim(col('product_name')))
            .withColumn('category', upper(trim(col('category'))))
            .withColumn('is_valid_price', col('price') > 0)
            .withColumn('product_key', 
                row_number().over(Window.orderBy('product_id')))
            .withColumn('_dbt_updated_at', current_timestamp())
            .select(
                'product_key', 'product_id', 'product_name', 'category',
                'price', 'stock_quantity', 'is_valid_price', '_dbt_updated_at'
            )
        )
        return silver_products
    
    # =========================================================================
    # GOLD LAYER: Dimension & Fact Tables
    # =========================================================================
    
    def create_dim_customers(self, silver_customers):
        """Create customer dimension table"""
        dim_customers = (silver_customers
            .withColumn('full_name', 
                concat_ws(' ', col('first_name'), col('last_name')))
            .withColumn('created_year', year(col('created_date')))
            .withColumn('created_quarter', quarter(col('created_date')))
            .withColumn('created_month', month(col('created_date')))
            .select(
                'customer_key', 'customer_id', 'full_name', 'email', 'phone',
                'country', 'is_active', 'created_year', 'created_quarter',
                'created_month', '_dbt_updated_at'
            )
        )
        return dim_customers
    
    def create_dim_products(self, silver_products):
        """Create product dimension table"""
        dim_products = (silver_products
            .withColumn('price_range', 
                when(col('price') < 50, 'Budget')
                .when(col('price') < 300, 'Standard')
                .otherwise('Premium')
            )
            .select(
                'product_key', 'product_id', 'product_name', 'category',
                'price', 'price_range', 'stock_quantity', '_dbt_updated_at'
            )
        )
        return dim_products
    
    def create_fact_orders(self, silver_orders, bronze_order_items, 
                          dim_customers, dim_products):
        """Create orders fact table with dimensional keys"""
        # Join order items with dimensions
        fact_orders = (silver_orders
            .join(dim_customers, 'customer_id', 'inner')
            .join(bronze_order_items, 'order_id', 'inner')
            .join(dim_products.select('product_key', 'product_id'), 
                  'product_id', 'inner')
            .withColumn('order_month', date_trunc('month', col('order_date')))
            .withColumn('order_year', year(col('order_date')))
            .withColumn('order_quarter', quarter(col('order_date')))
            .select(
                'order_key', 'customer_key', 'product_key', 'order_id',
                'customer_id', 'product_id', 'order_date', 'order_month',
                'order_year', 'order_quarter', 'quantity', 'unit_price',
                'line_total', 'total_amount', 'status', 'is_valid',
                '_dbt_updated_at'
            )
        )
        return fact_orders
    
    def create_fact_order_summary(self, gold_fact_orders, 
                                  dim_customers, dim_products):
        """Create aggregated order summary fact table"""
        fact_summary = (gold_fact_orders
            .filter(col('is_valid') == True)
            .join(dim_customers, 'customer_key', 'inner')
            .join(dim_products, 'product_key', 'inner')
            .groupBy(
                'order_date', 'order_year', 'order_month',
                'customer_key', 'country', 'product_key', 'category', 'price_range'
            )
            .agg(
                count(col('order_id')).alias('total_orders'),
                spark_sum('quantity').alias('total_quantity'),
                spark_sum('line_total').alias('total_sales'),
                avg('unit_price').alias('avg_unit_price'),
                spark_min('unit_price').alias('min_unit_price'),
                spark_max('unit_price').alias('max_unit_price'),
                count(col('customer_id')).alias('unique_customers')
            )
        )
        return fact_summary
    
    # =========================================================================
    # DATA QUALITY & REPORTING
    # =========================================================================
    
    def get_layer_row_counts(self, bronze_customers, silver_customers,
                            bronze_orders, silver_orders,
                            bronze_products, silver_products):
        """Compare row counts across layers"""
        row_counts = {
            'Bronze Customers': bronze_customers.count(),
            'Silver Customers': silver_customers.count(),
            'Bronze Orders': bronze_orders.count(),
            'Silver Orders': silver_orders.count(),
            'Bronze Products': bronze_products.count(),
            'Silver Products': silver_products.count(),
        }
        return pd.DataFrame(list(row_counts.items()), 
                          columns=['Layer', 'Record Count'])
    
    def get_sales_by_product(self, fact_orders, dim_products):
        """Generate sales report by product"""
        sales_report = (fact_orders
            .join(dim_products, 'product_key', 'inner')
            .groupBy('product_name', 'category')
            .agg(
                count(col('order_id')).alias('order_count'),
                spark_sum('quantity').alias('total_quantity_sold'),
                spark_sum('line_total').alias('total_revenue')
            )
            .orderBy(col('total_revenue').desc())
        )
        return sales_report
    
    def get_customer_metrics(self, fact_orders, dim_customers):
        """Generate customer analytics"""
        customer_metrics = (fact_orders
            .join(dim_customers, 'customer_key', 'inner')
            .groupBy('customer_key', 'full_name', 'country')
            .agg(
                count(col('order_id')).alias('total_orders'),
                spark_sum('line_total').alias('lifetime_value'),
                avg('line_total').alias('avg_order_value'),
                spark_min('order_date').alias('first_order_date'),
                spark_max('order_date').alias('last_order_date')
            )
            .orderBy(col('lifetime_value').desc())
        )
        return customer_metrics


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

def run_medallion_pipeline(spark, customers_df, orders_df, 
                          order_items_df, products_df):
    """
    Execute complete medallion architecture pipeline
    
    Args:
        spark: SparkSession
        customers_df: Source customers DataFrame
        orders_df: Source orders DataFrame
        order_items_df: Source order items DataFrame
        products_df: Source products DataFrame
    
    Returns:
        Dictionary of all layer DataFrames
    """
    
    # Initialize transformer
    transformer = MedallionTransformations(spark)
    
    # Add source metadata
    customers_df = customers_df.withColumn('_source_name', lit('ecommerce_source'))
    orders_df = orders_df.withColumn('_source_name', lit('ecommerce_source'))
    order_items_df = order_items_df.withColumn('_source_name', lit('ecommerce_source'))
    products_df = products_df.withColumn('_source_name', lit('ecommerce_source'))
    
    # BRONZE LAYER
    print("Creating Bronze Layer...")
    bronze_customers = transformer.create_bronze_customers(customers_df)
    bronze_orders = transformer.create_bronze_orders(orders_df)
    bronze_order_items = transformer.create_bronze_order_items(order_items_df)
    bronze_products = transformer.create_bronze_products(products_df)
    
    # SILVER LAYER
    print("Creating Silver Layer...")
    silver_customers = transformer.create_silver_customers(bronze_customers)
    silver_orders = transformer.create_silver_orders(bronze_orders, bronze_order_items)
    silver_products = transformer.create_silver_products(bronze_products)
    
    # GOLD LAYER - Dimensions
    print("Creating Gold Layer - Dimensions...")
    dim_customers = transformer.create_dim_customers(silver_customers)
    dim_products = transformer.create_dim_products(silver_products)
    
    # GOLD LAYER - Facts
    print("Creating Gold Layer - Facts...")
    fact_orders = transformer.create_fact_orders(
        silver_orders, bronze_order_items, dim_customers, dim_products
    )
    fact_order_summary = transformer.create_fact_order_summary(
        fact_orders, dim_customers, dim_products
    )
    
    # DATA QUALITY REPORTS
    print("\n" + "="*60)
    print("DATA QUALITY METRICS")
    print("="*60)
    
    row_counts = transformer.get_layer_row_counts(
        bronze_customers, silver_customers,
        bronze_orders, silver_orders,
        bronze_products, silver_products
    )
    print("\nRow Counts by Layer:")
    print(row_counts.to_string(index=False))
    
    sales_report = transformer.get_sales_by_product(fact_orders, dim_products)
    print("\nSales by Product:")
    sales_report.show()
    
    customer_metrics = transformer.get_customer_metrics(fact_orders, dim_customers)
    print("\nTop Customers by Lifetime Value:")
    customer_metrics.show(5)
    
    return {
        'bronze': {
            'customers': bronze_customers,
            'orders': bronze_orders,
            'order_items': bronze_order_items,
            'products': bronze_products
        },
        'silver': {
            'customers': silver_customers,
            'orders': silver_orders,
            'products': silver_products
        },
        'gold': {
            'dim_customers': dim_customers,
            'dim_products': dim_products,
            'fact_orders': fact_orders,
            'fact_order_summary': fact_order_summary
        }
    }
