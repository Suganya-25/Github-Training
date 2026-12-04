# Production Runbook: Fabric Data Engineering Pipeline

**Version**: 1.0  
**Last Updated**: 2026-12-04  
**Author**: Data Engineering Team  
**Status**: PRODUCTION

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [System Architecture](#system-architecture)
3. [Operational Procedures](#operational-procedures)
4. [Monitoring and Alerting](#monitoring-and-alerting)
5. [Troubleshooting Guide](#troubleshooting-guide)
6. [Incident Response](#incident-response)
7. [Maintenance Schedule](#maintenance-schedule)
8. [Rollback Procedures](#rollback-procedures)
9. [Performance Baselines](#performance-baselines)
10. [Contact Information](#contact-information)

---

## Quick Start

### Prerequisites
- Python 3.14+ installed
- Pandas, numpy, hashlib available
- Git access to `d:\PP\Github-Training`
- Logs directory writable
- Audit directory writable

### Starting the Pipeline
```bash
cd d:\PP\Github-Training
python python/run_pipeline_lab2.py
```

### Expected Output
- Part 1: Normal pipeline (SUCCESS - 10 records)
- Part 2: Failure scenario (DETECTED - duplicates caught)
- Part 3: Validation (PASSED - 4/4 checks)
- **Status**: Pipeline ready for production after all checks PASS

### Monitoring Live Execution
```bash
# In separate terminal
tail -f logs/pipeline_*.log
```

---

## System Architecture

### Pipeline Components

**1. Data Layers (3-Layer Medallion)**
- **Bronze Layer**: Raw data ingestion with metadata (_load_date, _source_name, _load_timestamp)
- **Silver Layer**: Data cleansing, deduplication, business flags
- **Gold Layer**: Analytics-ready dimensions and facts

**2. Pipeline Processes**
- **Extract**: Read CSV/Excel with retry logic (max 3 attempts)
- **Transform**: Apply schema validation and business rules
- **Load**: Write to storage with checkpoint management
- **Quality Check**: Run 12+ automated checks per layer
- **Reconciliation**: Verify data integrity across layers

**3. State Management**
- **Checkpoint File**: `pipeline_lab3_checkpoint.json`
  - Last processed ID
  - Records processed count
  - Schema version and hash
  - Run timestamp and status
- **Incremental Load**: Resume from last checkpoint

**4. Logging Infrastructure**
- **Structured Logging**: JSON format for parsing
- **Audit Trail**: Complete access and operation history
- **Performance Metrics**: Operation timing and resource usage
- **Error Tracking**: Root cause analysis and remediation

---

## Operational Procedures

### Starting the Pipeline

**Procedure**: Normal Pipeline Execution
1. SSH to production server
2. Navigate to: `cd d:\PP\Github-Training`
3. Verify branch: `git status` (should show gt-fabric-3)
4. Run pipeline: `python python/run_pipeline_lab2.py`
5. Monitor output for 3 success indicators:
   - Part 1: "Part 1 Normal Pipeline - SUCCESS"
   - Part 2: "Part 2 Failure Scenario - DETECTED"
   - Part 3: "Validation - 4/4 PASSED"
6. Expected runtime: ~30 seconds
7. Check checkpoint: `cat pipeline_lab3_checkpoint.json`

**Success Criteria**:
- All 3 parts complete without errors
- Quality checks: 4/4 PASSED minimum
- Checkpoint file created with status: "success"

**Failure Criteria**:
- Any part shows "FAILED"
- Quality checks < 4/4 PASSED
- Checkpoint status: "error"

---

### Incremental Load Processing

**Procedure**: Resume from Checkpoint
1. Pipeline automatically loads checkpoint on startup
2. Identifies last_processed_id from checkpoint
3. Loads only new records where id > last_processed_id
4. Schema hash compared to baseline (detects changes)
5. If schema changed, log warning and continue
6. Process new records through all layers
7. Save updated checkpoint

**Manual Checkpoint Reset**
```bash
# If checkpoint is corrupted
rm pipeline_lab3_checkpoint.json
python python/run_pipeline_lab2.py  # Restarts from beginning
```

**Checkpoint Contents**
```json
{
  "last_run_date": "2026-12-04",
  "last_processed_id": 10,
  "records_processed": 10,
  "status": "success",
  "schema_version": "1.0",
  "schema_hash": "abc123..."
}
```

---

### Quality Check Verification

**Procedure**: Manual Quality Validation
1. After pipeline completes, verify output files:
   ```bash
   ls -la lab2_*.csv lab2_*.json lab2_*.txt
   ```

2. Check row counts:
   ```bash
   wc -l lab2_silver_layer_output.csv
   wc -l lab2_gold_dimension_output.csv
   ```

3. Verify no duplicates in output:
   ```bash
   cut -d',' -f1 lab2_silver_layer_output.csv | sort | uniq -c | sort -n
   ```

4. Review failure report:
   ```bash
   cat lab2_failure_analysis_report.txt
   ```

**Expected Results**:
- Silver layer: 10 records (no duplicates)
- Gold layer: 10 dimensions (with surrogate keys)
- Failure report: 2 duplicates detected and diagnosed
- Quality score: 100% PASS

---

## Monitoring and Alerting

### Real-time Monitoring

**Key Metrics to Track**
1. **Pipeline Execution Time**
   - Target: < 60 seconds
   - Alert if: > 120 seconds

2. **Quality Check Pass Rate**
   - Target: 100% PASS
   - Alert if: < 95%

3. **Record Processing Rate**
   - Target: > 100 records/second
   - Alert if: < 50 records/second

4. **Error Count**
   - Target: 0 critical errors
   - Alert if: > 0 critical or > 3 warnings

### Log Analysis

**Check for Errors**
```bash
grep -i "error\|failed" logs/pipeline_*.log
```

**Check Performance**
```bash
grep "duration_seconds" logs/pipeline_*.log | tail -20
```

**Check Audit Trail**
```bash
cat audit/audit_*.json | grep "user"
```

### Alert Thresholds

| Metric | Threshold | Action |
|--------|-----------|--------|
| Execution time | > 2 min | Investigate performance |
| Quality score | < 95% | Page oncall engineer |
| Error count | > 5 | Trigger incident response |
| Memory usage | > 2 GB | Optimize batch size |

---

## Troubleshooting Guide

### Problem: Pipeline Fails to Start

**Symptoms**:
- ModuleNotFoundError: No module named 'pipeline'
- Python path issues

**Solution**:
```bash
cd d:\PP\Github-Training
python -c "import sys; sys.path.insert(0, '.'); from python.pipeline import Pipeline; print('OK')"
```

If error persists:
1. Verify Python 3.14+ installed: `python --version`
2. Verify dependencies: `pip list | grep -E "pandas|numpy"`
3. Check working directory: `pwd` (should be project root)

---

### Problem: JSON Serialization Error

**Symptoms**:
- "TypeError: Object of type int64 is not JSON serializable"
- Occurs when saving checkpoint

**Solution**:
1. This is already fixed in pipeline.py
2. If error occurs, verify line in _save_checkpoint():
   ```python
   checkpoint_serializable[key] = value.item() if hasattr(value, 'item') else value
   ```
3. If not present, add this conversion

---

### Problem: Unicode/Encoding Error

**Symptoms**:
- "UnicodeEncodeError: 'charmap' codec can't encode character"
- Occurs on Windows terminals

**Solution**:
1. Remove all emoji/special characters from output
2. Use basic ASCII characters in print statements
3. Set Python encoding: `export PYTHONIOENCODING=utf-8`
4. Run pipeline: `python python/run_pipeline_lab2.py`

---

### Problem: Quality Check Failure

**Symptoms**:
- Quality checks show FAIL
- Messages like "FAIL: Duplicates found"

**Solution**:
1. Review failure_analysis_report.txt
2. Identify which quality check failed
3. Check root causes in report
4. Apply remediation script provided
5. Re-run pipeline

**Example**:
```bash
cat lab2_failure_analysis_report.txt | grep "Root Cause" -A 5
# Review remediation script in report
# Apply fixes
python python/run_pipeline_lab2.py
```

---

### Problem: Memory Usage Too High

**Symptoms**:
- Pipeline becomes very slow
- System near memory capacity

**Solution**:
1. Reduce batch size in pipeline
2. Process data in chunks instead of all at once
3. Clear checkpoint and restart with smaller dataset
4. Monitor memory with `top` or Task Manager

---

### Problem: Checkpoint Corruption

**Symptoms**:
- Error reading checkpoint.json
- Last_processed_id undefined

**Solution**:
```bash
# Option 1: Delete and restart
rm pipeline_lab3_checkpoint.json
python python/run_pipeline_lab2.py

# Option 2: Verify checkpoint format
python -c "import json; print(json.load(open('pipeline_lab3_checkpoint.json')))"

# Option 3: Restore from backup
cp pipeline_lab3_checkpoint.json.backup pipeline_lab3_checkpoint.json
```

---

## Incident Response

### Critical Incident (Priority 1)

**Trigger**: Quality score < 90% or > 5 errors

**Response Steps**:
1. **Immediate** (< 2 minutes):
   - Page oncall engineer
   - Stop pipeline if running: `Ctrl+C`
   - Preserve logs: `cp logs/pipeline_*.log logs/incident_backup_$(date +%s)/`

2. **Investigation** (< 10 minutes):
   - Review latest log entries: `tail -50 logs/pipeline_*.log`
   - Check error messages: `grep -i "error\|critical" logs/pipeline_*.log`
   - Review failure report: `cat lab2_failure_analysis_report.txt`

3. **Remediation** (< 30 minutes):
   - Follow troubleshooting guide appropriate to error
   - Apply suggested fixes
   - Test on dev environment if available
   - Document changes in incident log

4. **Recovery**:
   - Restart pipeline: `python python/run_pipeline_lab2.py`
   - Verify quality checks PASS
   - Confirm checkpoint saved
   - Create incident report

---

### Warning Incident (Priority 2)

**Trigger**: Quality score 95-99% or 3-5 warnings

**Response Steps**:
1. Monitor for 5 minutes
2. If worsens → escalate to Priority 1
3. If improves → continue monitoring
4. Investigate root cause
5. Plan fix for next maintenance window

---

## Maintenance Schedule

### Daily Maintenance (Every 24 Hours)

**Tasks**:
1. Verify pipeline ran successfully
2. Check log files for warnings
3. Monitor quality scores
4. Review audit trail for unusual access

**Commands**:
```bash
# Check last run
grep "Part 1 Normal Pipeline" logs/pipeline_*.log | tail -1

# Count warnings
grep -c "WARNING" logs/pipeline_*.log

# Review audit
wc -l audit/audit_*.json
```

---

### Weekly Maintenance (Every 7 Days)

**Tasks**:
1. Archive logs (> 7 days old)
2. Analyze performance trends
3. Review and update runbook if needed
4. Test backup and restore procedures

**Commands**:
```bash
# Archive old logs
find logs/ -name "*.log" -mtime +7 -exec gzip {} \;
find audit/ -name "*.json" -mtime +7 -exec gzip {} \;
```

---

### Monthly Maintenance (Every 30 Days)

**Tasks**:
1. Full system health check
2. Performance optimization review
3. Security audit and access review
4. Update documentation
5. Capacity planning review

---

## Rollback Procedures

### Rollback to Previous Version

**Procedure**:
1. Identify last good commit: `git log --oneline | head -1`
2. Create backup branch: `git branch backup_$(date +%s)`
3. Rollback: `git checkout <commit_hash>`
4. Verify: `git status`
5. Run test: `python python/run_pipeline_lab2.py`
6. If OK: Keep this version
7. If not OK: `git checkout gt-fabric-3` (return to latest)

**Example**:
```bash
# See all commits
git log --oneline -10

# Rollback to specific commit
git checkout 63f8a0b

# Verify it works
python python/run_pipeline_lab2.py

# If works, stay on it
# If not, return to main branch
git checkout gt-fabric-3
```

---

### Rollback Data to Last Checkpoint

**Procedure**:
1. Stop pipeline if running
2. Identify last good checkpoint timestamp
3. Restore from checkpoint:
   ```bash
   python python/run_pipeline_lab2.py
   # Will automatically resume from last checkpoint
   ```

**Data Files to Check**:
- `lab2_silver_layer_output.csv` - Silver layer output
- `lab2_gold_dimension_output.csv` - Gold layer output
- `pipeline_lab3_checkpoint.json` - Current state

---

## Performance Baselines

### Expected Performance Metrics

| Metric | Baseline | Good | Warning | Critical |
|--------|----------|------|---------|----------|
| Total execution time | 30 sec | < 60 sec | 60-120 sec | > 120 sec |
| Extract step | 2 sec | < 5 sec | 5-10 sec | > 10 sec |
| Quality check | 3 sec | < 10 sec | 10-30 sec | > 30 sec |
| Reconciliation | 2 sec | < 5 sec | 5-10 sec | > 10 sec |
| Memory peak | 50 MB | < 200 MB | 200-500 MB | > 500 MB |
| Quality score | 100% | >= 99% | 95-99% | < 95% |

### Benchmarking

**Run Baseline Test**:
```bash
time python python/run_pipeline_lab2.py 2>&1 | tee benchmark_$(date +%s).log
```

**Expected Output**:
```
real    0m30.123s
user    0m25.456s
sys     0m2.345s
Part 1 Normal Pipeline - SUCCESS
Part 2 Failure Scenario - DETECTED
Part 3 Validation - 4/4 PASSED
```

---

## Contact Information

### Support Escalation

**Level 1 - Support Team**
- Email: data-engineering-support@company.com
- Slack: #data-engineering
- Hours: Business hours
- Response: 4 hours

**Level 2 - Engineering Team**
- Email: data-engineers@company.com
- Slack: #data-engineering-escalation
- Hours: 24/7 on-call
- Response: 1 hour

**Level 3 - Architecture Team**
- Email: data-architecture@company.com
- Hours: Business hours + escalation
- Response: 2 hours

### Documentation Links
- Architecture Design: `docs/lab2_pipeline_design.md`
- Code Repository: `d:\PP\Github-Training`
- Quality Rules: `sql/quality_rules.sql`
- Reconciliation Queries: `sql/reconciliation_queries.sql`

### Emergency Contacts
- **On-call Engineer**: Check schedule at http://oncall.company.com
- **Director**: contact via Slack (DM)
- **Platform Team**: For infrastructure issues

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-12-04 | Initial production runbook |

---

**Last Updated**: 2026-12-04  
**Next Review**: 2026-12-11  
**Owner**: Data Engineering Team
