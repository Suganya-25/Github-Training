# Lab 4: Capstone - Source to Lakehouse Architecture

**Session**: 4 of 5  
**Date**: 2026-12-04  
**Branch**: gt-fabric-4  
**Status**: CAPSTONE BUILD

---

## Table of Contents

1. [Executive Overview](#executive-overview)
2. [Source Systems](#source-systems)
3. [Source-to-Target Mapping](#source-to-target-mapping)
4. [Lakehouse Architecture](#lakehouse-architecture)
5. [Data Flow Design](#data-flow-design)
6. [Transformation Logic](#transformation-logic)
7. [Security and Access](#security-and-access)
8. [Error Handling Strategy](#error-handling-strategy)
9. [Performance Considerations](#performance-considerations)

---

## Executive Overview

The capstone pipeline demonstrates a **production-ready source-to-lakehouse architecture** that:
- Ingests data from multiple sources (CSV, database, API simulations)
- Applies medallion architecture (Bronze → Silver → Gold)
- Provides analytics-ready data in lakehouse format
- Implements error handling, retry logic, and schema evolution
- Maintains security and compliance controls

**Architecture Type**: **LAKEHOUSE** (hybrid of data lake and warehouse)
- **Data Lake Benefits**: Flexible schema, scalable storage, all data formats
- **Warehouse Benefits**: ACID transactions, schema enforcement, query performance

---

## Source Systems

### Source 1: Customer Master Data (CSV)

**File**: `data/sources/customers.csv`

**Schema**:
```
customer_id,first_name,last_name,email,phone,address,city,state,zip,country,created_date,customer_segment
1,John,Doe,john@example.com,555-0101,123 Main St,Springfield,IL,62701,USA,2024-01-01,Premium
2,Jane,Smith,jane@example.com,555-0102,456 Oak Ave,Springfield,IL,62702,USA,2024-02-15,Standard
...
```

**Characteristics**:
- 100 customers total
- Updated daily with new signups
- Incremental load by created_date
- PII sensitive (email, phone, address)

---

### Source 2: Order Transactions (Database Simulation - JSON)

**File**: `data/sources/orders.json`

**Schema**:
```json
{
  "order_id": 1001,
  "customer_id": 1,
  "order_date": "2024-06-01",
  "total_amount": 150.00,
  "currency": "USD",
  "status": "completed",
  "items_count": 2
}
```

**Characteristics**:
- 500+ orders total
- Updated hourly
- Incremental by order_date
- Business critical (revenue tracking)

---

### Source 3: Product Catalog (CSV)

**File**: `data/sources/products.csv`

**Schema**:
```
product_id,product_name,category,subcategory,price,cost,stock_quantity,is_active
101,Laptop,Electronics,Computers,1200.00,600.00,15,True
102,Mouse,Electronics,Peripherals,25.00,8.00,100,True
...
```

**Characteristics**:
- 50 products
- Weekly updates
- Incremental by is_active changes
- Master reference data

---

## Source-to-Target Mapping

### Bronze Layer (Raw Data - 1:1 from Source)

| Source | Target Table | Records | Columns | Load Type | Key |
|--------|--------------|---------|---------|-----------|-----|
| customers.csv | bronze_customers | 100 | 12 | Append | customer_id |
| orders.json | bronze_orders | 500+ | 8 | Append | order_id |
| products.csv | bronze_products | 50 | 8 | Merge | product_id |

**Bronze Layer Purpose**: Store raw data as-is with metadata

```
Bronze Tables:
- _load_date: Date when data was loaded
- _load_timestamp: Exact timestamp of load
- _source_name: Source system name
- All original columns unchanged
```

---

### Silver Layer (Cleansed & Business Rules)

| Bronze Table | Silver Table | Transformations | Records |
|---|---|---|---|
| bronze_customers | silver_customers | Dedup, standardize email, validate phone | 100 |
| bronze_orders | silver_orders | Join with products, validate amounts, flag disputes | 500+ |
| bronze_products | silver_products | Merge updates, track stock changes, calculate margins | 50 |

**Silver Layer Purpose**: Apply business rules and data quality

```
Silver Transformations:
1. Deduplication: Remove duplicate customer records
2. Standardization: Normalize email/phone formats
3. Validation: Ensure amounts > 0, dates valid
4. Business Rules: Flag high-value orders, track inactive customers
5. Enrichment: Calculate margins, classify orders by value
6. Flags: is_active, is_duplicate, quality_score
```

---

### Gold Layer (Analytics-Ready Dimensions & Facts)

| Silver Tables | Gold Table | Aggregation | Records | Purpose |
|---|---|---|---|---|
| silver_customers + silver_orders | gold_dim_customer | Customer attributes | 100 | Customer analytics |
| silver_orders + silver_products | gold_fact_orders | Order transactions | 500+ | Sales analytics |
| silver_products | gold_dim_product | Product details | 50 | Product analytics |

**Gold Layer Purpose**: Provide optimized analytics schema

```
Gold Dimensions (slowly changing):
- gold_dim_customer: Customer surrogate key, SCD Type 2 tracking
- gold_dim_product: Product surrogate key, SCD Type 2 tracking
- gold_dim_date: Date hierarchy (year, quarter, month)

Gold Facts (transactional):
- gold_fact_orders: Order facts with FK to dimensions, measures (amount, quantity)
```

---

## Lakehouse Architecture

### Lakehouse Design

```
Data Lakehouse
├── Bronze Layer (Raw Data Lake)
│   ├── Parquet format (compressed)
│   ├── Partitioned by _load_date
│   ├── 1:1 mapping from sources
│   └── Immutable (append-only)
│
├── Silver Layer (Cleaned Data Lake)
│   ├── Parquet format (sorted, optimized)
│   ├── Partitioned by _load_date and business key
│   ├── Business rules applied
│   ├── Deduplication, validation, enrichment
│   └── Incremental updates allowed
│
└── Gold Layer (Analytics Schema)
    ├── Parquet format (highly optimized)
    ├── Delta Lake with ACID transactions
    ├── Dimensions and Facts (star schema)
    ├── Sorted by key columns
    └── Query-optimized (indexes, partitioning)
```

### Lakehouse vs Warehouse

| Aspect | Data Warehouse | Data Lakehouse |
|--------|---|---|
| **Storage** | Proprietary | Parquet/Delta Lake |
| **Schema** | Fixed upfront | Flexible, evolves |
| **Data Types** | Structured only | All types (structured, semi-structured, unstructured) |
| **Scalability** | Vertical | Horizontal (distributed) |
| **Cost** | High $/GB | Low $/GB |
| **Query Performance** | Optimized | Optimized with proper design |
| **Data Governance** | Built-in | Requires layered approach |
| **This Architecture** | ✓ Applies | ✓ Primary storage |

**Our Choice: Lakehouse** because:
1. **Flexibility**: Handle schema changes easily
2. **Scalability**: Grow storage without cost explosion
3. **Governance**: Medallion layers provide structure
4. **Performance**: Optimized through layers (Bronze → Silver → Gold)
5. **Cost**: Open format (Parquet/Delta Lake) vs proprietary storage

---

## Data Flow Design

### Full Data Flow

```
Source Systems
    ↓
[Extract Module]
    ├─→ Extract from CSV
    ├─→ Extract from JSON
    └─→ Extract from API
    ↓
[Validation & Staging]
    ├─→ Schema validation
    ├─→ Row count checks
    └─→ Format verification
    ↓
[Bronze Layer Load]
    ├─→ Parquet storage (partitioned by _load_date)
    ├─→ Metadata (_load_date, _source_name)
    ├─→ Checkpoint save
    └─→ Quality baseline
    ↓
[Silver Layer Transform]
    ├─→ Data cleansing
    ├─→ Business rules
    ├─→ Deduplication
    ├─→ Validation & flagging
    └─→ Quality checks
    ↓
[Gold Layer Build]
    ├─→ Dimension tables (SCD Type 2)
    ├─→ Fact tables (transactions)
    ├─→ Aggregations (optional)
    └─→ Quality validation
    ↓
[Lakehouse Ready]
    ├─→ Analytics queries
    ├─→ BI Tool connections
    └─→ Data science access
```

### Incremental Load Strategy

**Checkpoint Management**:
```
checkpoint_lab4.json
{
  "last_load_date": "2026-12-04",
  "source_customers": {
    "last_max_created_date": "2026-12-04",
    "records_loaded": 100
  },
  "source_orders": {
    "last_max_order_date": "2026-12-04",
    "records_loaded": 500
  },
  "source_products": {
    "last_update": "2026-12-04",
    "records_loaded": 50
  }
}
```

**Load Type by Source**:
1. **Customers**: Append (new customers only, where created_date > checkpoint)
2. **Orders**: Append (new orders only, where order_date > checkpoint)
3. **Products**: Merge/Update (handle product updates and new products)

---

## Transformation Logic

### Bronze → Silver Transformations

#### Customer Transformations

```sql
-- Deduplication
ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY _load_timestamp DESC) = 1

-- Email standardization
LOWER(TRIM(email))

-- Phone format validation
REGEX_MATCH(phone, '^[0-9]{3}-[0-9]{4}$')

-- Flag duplicate detection
CASE WHEN COUNT(*) OVER (PARTITION BY email) > 1 THEN TRUE ELSE FALSE END

-- Quality score
(CASE WHEN email IS NOT NULL THEN 20 ELSE 0 END +
 CASE WHEN phone IS NOT NULL THEN 20 ELSE 0 END +
 CASE WHEN address IS NOT NULL THEN 20 ELSE 0 END +
 CASE WHEN created_date IS NOT NULL THEN 20 ELSE 0 END +
 CASE WHEN customer_segment IS NOT NULL THEN 20 ELSE 0 END) / 100.0
```

#### Order Transformations

```sql
-- Join with products to get price info
LEFT JOIN silver_products ON orders.product_id = products.product_id

-- Validate order amount
CASE WHEN total_amount > 0 THEN 'VALID' ELSE 'INVALID' END

-- Flag high-value orders
CASE WHEN total_amount > 500 THEN TRUE ELSE FALSE END

-- Revenue by currency
CASE currency
  WHEN 'USD' THEN total_amount
  WHEN 'EUR' THEN total_amount * 1.1  -- Conversion rate
  WHEN 'GBP' THEN total_amount * 1.25
  ELSE total_amount
END

-- Order classification
CASE
  WHEN total_amount > 500 THEN 'High-Value'
  WHEN total_amount > 100 THEN 'Medium-Value'
  ELSE 'Low-Value'
END
```

---

## Security and Access

### Data Classification

| Data | PII Level | Access | Encryption |
|------|-----------|--------|------------|
| customer_email, phone, address | HIGH (PII) | Analytics team, Admin | AES-256 |
| order_amounts | MEDIUM (Business) | Finance, Analytics | Standard |
| product_data | LOW (Public) | All users | None required |

### Role-Based Access

| Role | Bronze | Silver | Gold |
|------|--------|--------|------|
| Data Analyst | READ | READ | READ |
| Data Engineer | READ/WRITE | READ/WRITE | READ/WRITE |
| Analytics Lead | READ | READ | READ/WRITE |
| Admin | READ/WRITE | READ/WRITE | READ/WRITE |

### Audit Trail

```
Events logged:
- Data access (user, timestamp, table, records)
- Schema changes
- Load failures
- Quality check results
- PII access (encryption key)
```

---

## Error Handling Strategy

### Error Categories

1. **Extraction Errors** (source unavailable, format invalid)
   - Retry with exponential backoff (3 attempts)
   - Alert if all retries fail
   - Checkpoint not updated (rollback)

2. **Validation Errors** (schema mismatch, row count anomaly)
   - Log and flag invalid records
   - Continue with valid records
   - Quality check failure (stop if > threshold)

3. **Transformation Errors** (business rule violation, data anomaly)
   - Flag record with error details
   - Continue processing
   - Quarantine for manual review

4. **Load Errors** (write failure, disk full)
   - Rollback partial writes
   - Retry after cleanup
   - Page oncall if critical

### Recovery Procedures

**Checkpoint Recovery**:
```
If load fails at step X:
1. Restore checkpoint from last successful load
2. Resume from that checkpoint (skip X-1 steps)
3. Reprocess only new data since checkpoint
4. Validate results match expected state
5. Update checkpoint if successful
```

---

## Performance Considerations

### Partitioning Strategy

**Bronze Layer**:
```
/bronze/customers/year=2026/month=12/day=04/
/bronze/customers/year=2026/month=12/day=05/
```

**Benefits**:
- Faster queries (prune partitions)
- Easier incremental loads
- Parallel processing per partition

### Compression Strategy

```
Format      | Compression | Speed | Size  | Use Case
Parquet     | Snappy      | Fast  | 50%   | Bronze/Silver (balanced)
Parquet     | Gzip        | Slow  | 20%   | Archive/Historical
Parquet     | LZ4         | V.Fast| 60%   | Real-time (speed priority)
Delta Lake  | Snappy      | Fast  | 50%   | Gold (ACID + performance)
```

### Query Optimization

1. **Filter pushdown**: Apply WHERE clauses in Parquet reads
2. **Column pruning**: Select only needed columns
3. **Predicate pushdown**: Push filters to source
4. **Partitioning**: Query only needed date ranges
5. **Caching**: Cache hot tables (dimension tables)

---

## Validation Strategy

### Data Quality Checks

**Bronze Layer**: Row count, schema, format
**Silver Layer**: Business rules, deduplication, validation
**Gold Layer**: Referential integrity, aggregations, completeness

### Reconciliation

```
Bronze vs Silver:
- Row counts (allow 10% loss for duplicates)
- Amount totals match after conversions

Silver vs Gold:
- Dimension record counts
- Fact aggregations match Bronze
- No orphaned foreign keys
```

---

**Architecture Document Version**: 1.0  
**Status**: Ready for Implementation  
**Next Step**: Create ingestion pipeline
