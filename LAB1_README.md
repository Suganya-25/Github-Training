# Fabric Data Engineering | Session 1 of 5 - Lab 1

## Objective
Complete a source-to-target mapping and medallion architecture design, then generate and optimize SQL and PySpark transformations in a notebook.

## Lab Components

### 1. Source-to-Target Mapping
Defined in: `docs/source_to_target_mapping.md`

**Source System**: E-commerce Database
- Customers table
- Orders table  
- Order Items table
- Products table

**Target**: Analytics Lakehouse with medallion architecture

---

## 2. Medallion Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    RAW (Bronze Layer)                    │
│  - raw_customers, raw_orders, raw_order_items, raw_products │
│  - Minimal transformations, full audit trail             │
└─────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────┐
│                  CURATED (Silver Layer)                  │
│  - Cleaned, validated, deduplicated data                 │
│  - business_customers, business_orders, business_products│
│  - Quality checks applied, format standardized           │
└─────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────┐
│                 ANALYTICS (Gold Layer)                   │
│  - Aggregated, business-ready data                       │
│  - dim_customers, fact_orders, fact_order_summary       │
│  - Ready for BI and analytics tools                      │
└─────────────────────────────────────────────────────────┘
```

---

## 3. Lab Files
- `docs/source_to_target_mapping.md` - Detailed mapping documentation
- `data/sample_data.csv` - Sample source data
- `notebooks/transformation_lab.ipynb` - Jupyter notebook with transformations
- `sql/transformations.sql` - SQL transformation code
- `python/transformations.py` - PySpark transformation code

---

## 4. Getting Started
Run the notebook: `notebooks/transformation_lab.ipynb`

The notebook will:
1. Load sample data
2. Apply Bronze layer transformation (minimal cleanup)
3. Apply Silver layer transformation (data quality)
4. Apply Gold layer transformation (business aggregation)
5. Display results

---

## 5. Success Criteria
✓ Mapping document completed  
✓ Medallion architecture designed  
✓ Transformations run on sample data  
✓ Results match expected output  
✓ Code committed to git  
