# Lab 2: Pipeline Design and Data Quality

## Overview
Session 2 focuses on building a **resilient data pipeline** with retry logic, incremental processing, and comprehensive data quality validation.

---

## 1. Pipeline Architecture

### 1.1 Core Components

```
┌─────────────────────────────────────────────────────────┐
│                    DATA PIPELINE                        │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ┌──────────────┐    ┌──────────────┐  ┌────────────┐  │
│  │   Extract    │───▶│  Incremental │──▶│ Transform  │  │
│  │   (Source)   │    │  Load Check  │  │  (Layers)  │  │
│  └──────────────┘    └──────────────┘  └────────────┘  │
│         │                   │                   │       │
│         └───────────────────┼───────────────────┘       │
│                             ▼                           │
│                   ┌──────────────────┐                   │
│                   │  Quality Checks  │                   │
│                   │  - Validation    │                   │
│                   │  - Reconciliation│                   │
│                   │  - Failure Diag. │                   │
│                   └──────────────────┘                   │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

### 1.2 Pipeline Layers

**Layer 1: Extraction**
- Read from source (CSV, database)
- Load timestamp tracking
- Initial validation

**Layer 2: Incremental Load**
- Compare current data with last run
- Track processed records
- Handle schema evolution
- Detect new/updated/deleted records

**Layer 3: Transformation**
- Apply medallion architecture (Bronze → Silver → Gold)
- Cleanse and validate data
- Apply business rules

**Layer 4: Quality & Validation**
- Data quality rules
- Reconciliation queries
- Failure detection
- Diagnostic reporting

---

## 2. Error Handling & Retry Strategy

### 2.1 Retry Mechanism

```
┌─────────────────┐
│  Execute Task   │
└────────┬────────┘
         │
         ▼
    ┌────────────┐
    │ Success?   │───Yes──▶ [Complete]
    └────┬───────┘
         │ No
         ▼
    ┌─────────────────────┐
    │ Retry < Max Count?  │───Yes──▶ Wait & Retry
    └────┬────────────────┘
         │ No
         ▼
    ┌──────────────┐
    │ Log Error &  │
    │ Diagnostic   │───────▶ [Failure Report]
    └──────────────┘
```

### 2.2 Error Types

| Error Type | Retry? | Max Retries | Action |
|-----------|--------|-------------|--------|
| Connection timeout | Yes | 3 | Exponential backoff |
| Data format error | No | 0 | Fail immediately |
| Partial load | Yes | 2 | Resume from checkpoint |
| Validation failure | No | 0 | Quarantine & report |

---

## 3. Incremental Load Design

### 3.1 Checkpoint Management

```python
{
  "last_run_date": "2024-03-15 10:30:00",
  "last_processed_id": 1000,
  "records_processed": 450,
  "status": "success",
  "schema_version": "2.0"
}
```

### 3.2 Change Detection

**Three-part change tracking:**
1. **Last Modified Date**: Track when records were updated
2. **Sequence Number**: Incremental ID for ordering
3. **Change Data Capture (CDC)**: Flag for insert/update/delete

---

## 4. Data Quality Framework

### 4.1 Quality Rules (by Layer)

**Bronze Layer:**
- Null count in key columns ≤ 0
- Duplicate key detection
- Format validation

**Silver Layer:**
- No null values in business keys
- Referential integrity checks
- Data type consistency
- Business logic validation

**Gold Layer:**
- Complete fact records
- Accurate aggregations
- Reconciliation to source

### 4.2 Reconciliation Queries

**Row Count Reconciliation:**
```sql
SELECT 'Bronze' as layer, COUNT(*) as record_count
UNION ALL
SELECT 'Silver', COUNT(*) FROM silver_layer
UNION ALL
SELECT 'Gold', COUNT(*) FROM gold_layer
```

**Sum Reconciliation:**
```sql
SELECT 'Source' as source, SUM(amount) as total
UNION ALL
SELECT 'Target', SUM(amount) FROM target_table
```

---

## 5. Schema Evolution Handling

### 5.1 Schema Change Detection

```python
# Compare current schema with baseline
def detect_schema_changes(current_schema, baseline_schema):
    new_columns = set(current_schema) - set(baseline_schema)
    removed_columns = set(baseline_schema) - set(current_schema)
    return {
        "new": new_columns,
        "removed": removed_columns,
        "changed": compare_types(current_schema, baseline_schema)
    }
```

### 5.2 Evolution Strategies

| Change | Strategy | Action |
|--------|----------|--------|
| New column (nullable) | Accept | Add to schema |
| New column (non-nullable) | Reject | Fail pipeline |
| Column removed | Log | Archive definition |
| Type change | Warn | Log & continue if compatible |

---

## 6. Failure Diagnosis

### 6.1 Seeded Failure Scenario

**Failure Type:** Duplicate key violation in Silver layer

**How it's triggered:**
- Insert duplicate customer records with same ID
- Pipeline attempts deduplication
- Failure point: ROW_NUMBER() deduplication fails
- Error: Duplicate key remains in Silver

### 6.2 Diagnostic Queries

**Identify failure source:**
```sql
SELECT customer_id, COUNT(*) as count
FROM silver_layer
GROUP BY customer_id
HAVING COUNT(*) > 1
```

**Trace lineage:**
```sql
SELECT bronze.customer_id, silver.customer_id, COUNT(*)
FROM bronze_layer bronze
LEFT JOIN silver_layer silver ON bronze.customer_id = silver.customer_id
WHERE silver.customer_id IS NULL
GROUP BY bronze.customer_id, silver.customer_id
```

---

## 7. Deliverables

| File | Purpose |
|------|---------|
| `pipeline.py` | Main pipeline class with retry logic |
| `quality_rules.sql` | Data quality validation queries |
| `reconciliation_queries.sql` | Reconciliation and diagnostics |
| `failure_diagnosis.py` | Failure scenario and analysis |
| `run_pipeline.py` | End-to-end pipeline execution |
| `test_pipeline.py` | Unit tests with failure scenarios |

---

## 8. Success Criteria

✅ Pipeline executes successfully with normal data  
✅ Incremental load correctly identifies changes  
✅ All quality checks pass (100% score)  
✅ Reconciliation queries verify data integrity  
✅ Seeded failure is properly caught and reported  
✅ Diagnostic queries identify root cause  
✅ Retry mechanism handles transient errors  
✅ Schema evolution is detected and logged  
✅ All code committed to `gt-fabric-2` branch  
✅ Screenshots showing git commit and test results  

---

## 9. Data Flow Summary

```
Input (CSV) → Extract → Incremental Check → Transform
    ↓             ↓             ↓                ↓
Checkpoint ← Save State ← Compare ← Apply Rules
    ↓             ↓             ↓                ↓
Quality Rules → Validation → Reconciliation → Reports
```

