# Performance Optimization Guide

**Pipeline**: Fabric Data Engineering - Lab 3  
**Date**: 2026-12-04  
**Version**: 1.0

---

## Overview

This guide documents performance optimization strategies for the data pipeline, including baseline metrics, optimization techniques, and monitoring approaches.

---

## Baseline Performance Metrics

### Current Baseline (Lab 2 - 10 Records)

| Component | Baseline | Target | Optimized |
|-----------|----------|--------|-----------|
| Total execution time | 30 seconds | < 60 sec | < 45 sec |
| Extract step | 2 seconds | < 5 sec | < 2 sec |
| Transform (Bronze) | 1 second | < 5 sec | < 1 sec |
| Transform (Silver) | 2 seconds | < 5 sec | < 2 sec |
| Quality checks | 3 seconds | < 10 sec | < 3 sec |
| Reconciliation | 2 seconds | < 5 sec | < 2 sec |
| Load (Gold) | 2 seconds | < 5 sec | < 2 sec |
| Checkpoint save | 1 second | < 3 sec | < 1 sec |
| **Total Memory** | 50 MB | < 200 MB | < 100 MB |
| **Peak Memory** | 80 MB | < 500 MB | < 200 MB |

---

## Performance Optimization Strategies

### 1. Data Processing Optimization

**Batch Processing**
```python
# Instead of processing all records at once
df = load_all_data()  # Could be very large

# Process in chunks
BATCH_SIZE = 1000
for i in range(0, len(df), BATCH_SIZE):
    batch = df.iloc[i:i+BATCH_SIZE]
    process_batch(batch)
    save_batch_results(batch)
```

**Benefits**:
- Reduces memory footprint (only batch in memory)
- Enables parallel processing
- Easier to resume on failure

**Current Implementation**: Not implemented (single batch processing)
**Optimization Potential**: 30-40% memory reduction

---

**Pandas Optimization**
```python
# Use appropriate data types
df['id'] = df['id'].astype('int32')  # Instead of int64 (saves 50% memory)
df['status'] = df['status'].astype('category')  # For categorical data

# Use chunked reading for large files
df = pd.read_csv('large_file.csv', chunksize=10000)

# Avoid unnecessary copies
df_filtered = df[df['age'] > 18]  # Uses view, not copy
```

**Benefits**:
- 20-50% memory reduction with appropriate dtypes
- Faster processing with optimized types
- Better cache utilization

**Current Implementation**: Basic optimization in place
**Optimization Potential**: 20-30% improvement

---

### 2. SQL Query Optimization

**Index Strategy**
```sql
-- Create indexes on frequently queried columns
CREATE INDEX idx_customer_id ON bronze_layer(customer_id);
CREATE INDEX idx_order_date ON bronze_layer(order_date);
CREATE INDEX idx_silver_customer_id ON silver_layer(customer_id, _load_timestamp);

-- Composite index for common filters
CREATE INDEX idx_silver_composite ON silver_layer(customer_id, is_active, _load_timestamp);
```

**Benefits**:
- 10-100x faster queries
- Reduced CPU usage
- Better resource utilization

**Current Implementation**: Not implemented (CSV-based, no SQL indexes)
**Optimization Potential**: Major when moving to database

---

**Query Optimization Techniques**
```sql
-- SLOW: Multiple joins
SELECT o.order_id, c.name, p.name
FROM orders o
JOIN customers c ON o.customer_id = c.id
JOIN products p ON o.product_id = p.id
WHERE o.order_date > '2026-01-01'

-- FAST: Pre-filtered joins
WITH recent_orders AS (
  SELECT order_id, customer_id, product_id
  FROM orders
  WHERE order_date > '2026-01-01'
)
SELECT o.order_id, c.name, p.name
FROM recent_orders o
JOIN customers c ON o.customer_id = c.id
JOIN products p ON o.product_id = p.id
```

**Benefits**:
- 20-50% faster complex queries
- Lower memory usage for joins
- Better execution plans

---

### 3. Pipeline Architecture Optimization

**Checkpoint Strategy** (Already Implemented)
```python
# Resume from last checkpoint instead of reprocessing
checkpoint = load_checkpoint()
start_id = checkpoint['last_processed_id']

# Only process new records
new_records = df[df['id'] > start_id]
process_records(new_records)

# Save updated checkpoint
save_checkpoint({'last_processed_id': df['id'].max()})
```

**Benefits**:
- Skip already-processed records (up to 90% reduction on incremental runs)
- Resume on failure without reprocessing
- Reduce redundant computation

**Current Implementation**: Fully implemented
**Optimization Potential**: Already optimized for incremental loads

---

**Parallel Processing**
```python
from multiprocessing import Pool

# Process chunks in parallel
def process_chunk(chunk):
    return apply_transformations(chunk)

with Pool(processes=4) as pool:
    results = pool.map(process_chunk, chunks)

# Combine results
df_processed = pd.concat(results, ignore_index=True)
```

**Benefits**:
- 3-4x speedup on 4-core systems
- Better CPU utilization
- Linear scaling with cores

**Current Implementation**: Not implemented
**Optimization Potential**: 50-75% reduction in execution time (for large datasets)

---

### 4. I/O Optimization

**File Format Selection**
```python
# CSV: Slow, human-readable
df.to_csv('output.csv')  # ~1-2 MB/sec throughput

# Parquet: Fast, compressed, schema-aware
df.to_parquet('output.parquet')  # ~5-10 MB/sec throughput

# JSON: Flexible but slow for large data
df.to_json('output.json')  # ~0.5-1 MB/sec throughput
```

**Benefits**:
- 5-10x faster I/O with Parquet
- 50% compression (Parquet vs CSV)
- Better type preservation

**Current Implementation**: CSV format
**Optimization Potential**: 5-10x I/O improvement with Parquet

---

**Compression Strategy**
```python
# Without compression
df.to_csv('output.csv')

# With compression
df.to_csv('output.csv.gz', compression='gzip')
df.to_parquet('output.parquet', compression='snappy')
```

**Benefits**:
- 50-80% space savings
- Slight speed reduction (trade-off)
- Easier for archival and backups

---

### 5. Memory Optimization

**Memory-Efficient Data Structures**
```python
# Instead of storing full DataFrame
# Use iterator pattern for large datasets
def process_large_file(filepath):
    for chunk in pd.read_csv(filepath, chunksize=10000):
        result = apply_transformations(chunk)
        yield result
        # chunk is automatically garbage collected

# Process without loading entire dataset
for chunk_result in process_large_file('large.csv'):
    save_results(chunk_result)
```

**Benefits**:
- Process multi-GB files with limited memory
- Constant memory usage regardless of dataset size
- Enable streaming architectures

---

**Garbage Collection Optimization**
```python
import gc

# Manual garbage collection at strategic points
processed = []
for chunk in chunks:
    result = process_chunk(chunk)
    processed.append(result)
    gc.collect()  # Free memory immediately

# Combine results after garbage collection
final_df = pd.concat(processed)
```

**Benefits**:
- Prevent memory spikes
- More predictable memory usage
- Better for long-running processes

---

## Optimization Priority Matrix

| Optimization | Effort | Impact | Priority |
|---|---|---|---|
| Batch processing | Medium | High | 1 |
| Parquet format | Low | High | 1 |
| Parallel processing | Medium | Very High | 2 |
| SQL indexes | Low | Very High | 2 |
| Data type optimization | Low | Medium | 3 |
| Compression | Low | Medium | 3 |
| Query optimization | Medium | High | 2 |

---

## Monitoring and Validation

### Performance Metrics Collection

```python
import time
from logging_framework import PerformanceTracker, PipelineLogger

logger = PipelineLogger("pipeline")
performance = PerformanceTracker(logger)

@performance.track_operation("data_extraction")
def extract_data(filepath):
    df = pd.read_csv(filepath)
    return df

# Metrics automatically collected:
# - Execution time
# - Memory usage delta
# - Success/failure status
# - Timestamp

# Export for analysis
performance.export_metrics("metrics.json")
```

---

### Performance Trending

**Weekly Performance Report**
```python
import json
from pathlib import Path

def generate_performance_report():
    metrics_files = Path("metrics").glob("*.json")
    all_metrics = []
    
    for metrics_file in metrics_files:
        with open(metrics_file) as f:
            all_metrics.append(json.load(f))
    
    # Calculate trends
    for operation in ["extract", "transform", "quality_check"]:
        times = [m[operation]["duration"] for m in all_metrics if operation in m]
        avg_time = sum(times) / len(times)
        trend = "IMPROVING" if times[-1] < avg_time else "DEGRADING"
        print(f"{operation}: {avg_time:.2f}s (trend: {trend})")
```

**Output Example**:
```
extract: 2.1s (trend: IMPROVING)
transform_bronze: 1.2s (trend: STABLE)
transform_silver: 2.3s (trend: DEGRADING)
quality_check: 2.8s (trend: STABLE)
reconciliation: 1.9s (trend: IMPROVING)
```

---

### Performance Alerts

**Alert Thresholds**
```python
def check_performance_thresholds(metrics):
    thresholds = {
        "extraction": 5,      # seconds
        "transformation": 10,  # seconds
        "quality_check": 10,   # seconds
        "total_execution": 60, # seconds
        "memory_peak": 500,    # MB
    }
    
    for operation, threshold in thresholds.items():
        if metrics[operation] > threshold:
            logger.warning(
                f"Performance degradation: {operation} took {metrics[operation]}s "
                f"(threshold: {threshold}s)"
            )
```

---

## Optimization Roadmap

### Phase 1 (Immediate - 0-2 weeks)
- [x] Establish baseline metrics
- [ ] Implement batch processing
- [ ] Switch to Parquet format
- [ ] Enable data type optimization

**Expected Improvement**: 30-40%

---

### Phase 2 (Short-term - 2-4 weeks)
- [ ] Implement parallel processing
- [ ] Optimize SQL queries
- [ ] Add compression
- [ ] Memory profiling and fixes

**Expected Improvement**: 50-70%

---

### Phase 3 (Medium-term - 1-2 months)
- [ ] Move to database (SQL Server)
- [ ] Create indexes and query plans
- [ ] Implement streaming architecture
- [ ] Load testing at scale

**Expected Improvement**: 80%+

---

## Configuration

### Performance Tuning Parameters

```python
# pipeline_config.py

# Batch processing
BATCH_SIZE = 1000           # Records per batch
BATCH_TIMEOUT = 60          # Seconds before flush

# Parallel processing
NUM_WORKERS = 4             # Parallel workers
CHUNK_SIZE = 10000          # Records per chunk

# Memory management
MAX_MEMORY_MB = 500         # Maximum memory to use
GC_INTERVAL = 100000        # Records between GC

# File I/O
FILE_FORMAT = 'parquet'     # CSV, parquet, or json
COMPRESSION = 'snappy'      # gzip, snappy, or none
BUFFER_SIZE = 65536         # I/O buffer size

# Query optimization
QUERY_TIMEOUT = 300         # Seconds
INDEX_STRATEGY = 'composite' # Indexing approach
```

---

## Benchmarking Script

```bash
#!/bin/bash
# benchmark.sh - Run performance benchmarks

echo "Starting performance benchmarks..."
echo "Date: $(date)"

# Run multiple times and average
for run in {1..3}; do
    echo "Run $run..."
    time python python/run_pipeline_lab2.py
done

# Analyze metrics
python - << 'EOF'
import json
from pathlib import Path

metrics = []
for f in Path("metrics").glob("*.json"):
    with open(f) as file:
        metrics.append(json.load(file))

print(f"\nMetrics Summary ({len(metrics)} runs):")
print(f"Average execution time: {sum(m['total_duration'] for m in metrics) / len(metrics):.2f}s")
print(f"Average memory: {sum(m['memory_peak'] for m in metrics) / len(metrics):.2f} MB")
EOF
```

---

## Best Practices

1. **Always measure before optimizing** - Establish baseline
2. **Profile before optimizing** - Find bottlenecks
3. **Optimize incrementally** - Change one thing at a time
4. **Validate results** - Ensure correctness after optimization
5. **Document changes** - Keep performance notes updated
6. **Monitor in production** - Track real-world performance

---

**Document Version**: 1.0  
**Last Updated**: 2026-12-04  
**Next Review**: 2026-12-11
