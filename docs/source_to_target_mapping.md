# Source-to-Target Mapping Document

## 1. Source System Analysis

### Source: E-Commerce OLTP Database

#### Table: `source.customers`
| Column | Type | Description | Business Rule |
|--------|------|-------------|----------------|
| customer_id | INT | Unique identifier | PK, Not Null |
| first_name | VARCHAR(100) | Customer first name | Not Null |
| last_name | VARCHAR(100) | Customer last name | Not Null |
| email | VARCHAR(100) | Email address | Unique, Not Null |
| phone | VARCHAR(20) | Phone number | Nullable |
| country | VARCHAR(50) | Country | Nullable |
| created_date | DATETIME | Account creation date | Not Null |

#### Table: `source.orders`
| Column | Type | Description | Business Rule |
|--------|------|-------------|----------------|
| order_id | INT | Unique order identifier | PK, Not Null |
| customer_id | INT | Customer reference | FK, Not Null |
| order_date | DATETIME | Order placement date | Not Null |
| total_amount | DECIMAL(10,2) | Total order amount | Not Null |
| status | VARCHAR(20) | Order status | IN('Pending','Completed','Cancelled') |

#### Table: `source.order_items`
| Column | Type | Description | Business Rule |
|--------|------|-------------|----------------|
| order_item_id | INT | Unique item identifier | PK, Not Null |
| order_id | INT | Order reference | FK, Not Null |
| product_id | INT | Product reference | FK, Not Null |
| quantity | INT | Item quantity | Not Null, >0 |
| unit_price | DECIMAL(10,2) | Price per unit | Not Null, >0 |
| line_total | DECIMAL(10,2) | Quantity * unit_price | Not Null |

#### Table: `source.products`
| Column | Type | Description | Business Rule |
|--------|------|-------------|----------------|
| product_id | INT | Unique product identifier | PK, Not Null |
| product_name | VARCHAR(200) | Product name | Not Null |
| category | VARCHAR(100) | Product category | Not Null |
| price | DECIMAL(10,2) | Standard product price | Not Null, >0 |
| stock_quantity | INT | Available inventory | Not Null, >=0 |

---

## 2. Target Architecture - Medallion Lakehouse

### BRONZE LAYER (Raw Data)
**Purpose**: Persist source data as-is with minimal transformations

#### Table: `bronze.raw_customers`
- Same schema as source (1:1)
- Added columns: `_load_date` (ingestion timestamp), `_source_name` (data source identifier)
- No data quality rules applied
- Full audit trail maintained

#### Table: `bronze.raw_orders`
- Same schema as source
- Added columns: `_load_date`, `_source_name`
- Track all order status changes

#### Table: `bronze.raw_order_items`
- Same schema as source
- Added columns: `_load_date`, `_source_name`

#### Table: `bronze.raw_products`
- Same schema as source
- Added columns: `_load_date`, `_source_name`

**Data Quality**: None applied at this layer

---

### SILVER LAYER (Cleaned & Validated Data)
**Purpose**: Cleansed, deduplicated, validated data ready for analytics

#### Table: `silver.business_customers`
**Transformations Applied:**
- Remove duplicates (keep latest `created_date`)
- Standardize email to lowercase
- Validate phone format (remove if invalid)
- Trim whitespace from names
- Remove records with null `customer_id` or `email`
- Add flags: `is_active` (based on recent orders)

**New Columns:**
- `customer_key` - Surrogate key
- `is_active` - Boolean flag
- `_dbt_updated_at` - Last transformation timestamp
- `_dbt_valid_from` - SCD Type 2 validity start
- `_dbt_valid_to` - SCD Type 2 validity end

#### Table: `silver.business_orders`
**Transformations Applied:**
- Remove invalid orders (null customer_id or negative amounts)
- Validate order_date <= current_date
- Recalculate totals from order_items (reconciliation)
- Standardize status values (uppercase)
- Identify and flag duplicate orders (same customer, same date, similar amount)

**New Columns:**
- `order_key` - Surrogate key
- `is_valid` - Data quality flag
- `_dbt_updated_at` - Transformation timestamp

#### Table: `silver.business_products`
**Transformations Applied:**
- Remove duplicate products (keep latest version)
- Validate price > 0
- Standardize category names
- Remove products with null `product_id` or `product_name`

**New Columns:**
- `product_key` - Surrogate key
- `_dbt_updated_at` - Transformation timestamp

---

### GOLD LAYER (Business-Ready Analytics)
**Purpose**: Aggregated, dimensional data ready for BI and reporting

#### Dimension Table: `gold.dim_customers`
**Source**: `silver.business_customers`

| Column | Transformation |
|--------|-----------------|
| customer_key | From silver (surrogate) |
| customer_id | From source |
| full_name | CONCAT(first_name, ' ', last_name) |
| email | From silver (cleaned) |
| country | From source (default to 'Unknown' if null) |
| is_active | From silver |
| created_year | YEAR(created_date) |
| created_quarter | QUARTER(created_date) |

#### Dimension Table: `gold.dim_products`
**Source**: `silver.business_products`

| Column | Transformation |
|--------|-----------------|
| product_key | From silver (surrogate) |
| product_id | From source |
| product_name | From source (cleaned) |
| category | From source (standardized) |
| price_range | CASE WHEN price < 50 THEN 'Budget' WHEN price < 200 THEN 'Standard' ELSE 'Premium' END |

#### Fact Table: `gold.fact_orders`
**Source**: `silver.business_orders` → `silver.business_order_items`

| Column | Transformation |
|--------|-----------------|
| order_key | From silver orders |
| customer_key | FK to dim_customers |
| product_key | FK to dim_products |
| order_date | From source |
| order_month | DATE_TRUNC('month', order_date) |
| quantity | From order_items |
| unit_price | From order_items |
| line_total | From order_items (validated) |
| order_status | From silver orders |

#### Aggregate Table: `gold.fact_order_summary`
**Source**: `gold.fact_orders` aggregated

| Column | Transformation |
|--------|-----------------|
| order_date | Aggregation dimension |
| customer_key | Aggregation dimension |
| product_key | Aggregation dimension |
| category | From dim_products |
| total_quantity | SUM(quantity) |
| total_sales | SUM(line_total) |
| order_count | COUNT(*) |
| avg_order_value | AVG(line_total) |

---

## 3. Data Flow Diagram

```
SOURCE OLTP DATABASE
├── customers
├── orders
├── order_items
└── products
       ↓↓↓↓ (Full load / incremental CDC)
BRONZE LAYER (Raw)
├── raw_customers
├── raw_orders
├── raw_order_items
└── raw_products
       ↓↓↓↓ (SCD2, Deduplication, Validation)
SILVER LAYER (Cleansed)
├── business_customers
├── business_orders
└── business_products
       ↓↓↓↓ (Dimension modeling, Aggregation)
GOLD LAYER (Analytics)
├── dim_customers
├── dim_products
├── fact_orders
└── fact_order_summary
       ↓↓↓↓
BI TOOLS & ANALYTICS
├── Power BI
├── Tableau
└── Custom Reports
```

---

## 4. Transformation Rules Summary

| Layer | Key Operations | Quality Gates |
|-------|-----------------|----------------|
| Bronze → Silver | Dedup, Cleanse, Validate | Remove invalids, standardize formats |
| Silver → Gold | Dimension modeling, Aggregation | Join validation, FK checks |
| Gold | BI-ready analytics | Additive only, no data loss |

---

## 5. Data Quality Metrics

### Bronze Layer
- Ingestion success rate: 100%
- Record count matches source

### Silver Layer
- Duplicate removal rate (track removed %)
- NULL value elimination rate
- Data type validation pass rate (>99%)

### Gold Layer
- Fact-dimension join success rate (>99%)
- Aggregation reconciliation (sum validation)

