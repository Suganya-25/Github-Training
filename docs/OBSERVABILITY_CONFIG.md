# Observability Configuration

**Pipeline**: Fabric Data Engineering - Lab 3  
**Date**: 2026-12-04  
**Version**: 1.0  
**Status**: PRODUCTION

---

## Overview

This configuration defines the observability and monitoring setup for the production pipeline, including logging, metrics, tracing, and alerting.

---

## Logging Configuration

### Log Levels

```python
# logging_framework.py configuration

LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "class": "logging_framework.StructuredFormatter",
        },
        "console": {
            "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        }
    },
    "handlers": {
        "file": {
            "class": "logging.FileHandler",
            "formatter": "json",
            "filename": "logs/pipeline.log",
            "level": "DEBUG"
        },
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "console",
            "level": "INFO"
        }
    },
    "root": {
        "level": "DEBUG",
        "handlers": ["file", "console"]
    }
}
```

### Log Levels by Component

| Component | Level | Purpose |
|-----------|-------|---------|
| Pipeline | INFO | High-level progress |
| Transform | DEBUG | Data transformation details |
| Quality Check | DEBUG | Check execution and results |
| Errors | ERROR | Error conditions and exceptions |
| Audit | INFO | Access and security events |

---

## Metrics Collection

### Key Performance Indicators (KPIs)

```python
# metrics_config.py

METRICS = {
    "pipeline_execution_time": {
        "unit": "seconds",
        "threshold_warning": 120,
        "threshold_critical": 300,
        "aggregation": "last"
    },
    "records_processed": {
        "unit": "count",
        "threshold_warning": 0,  # No warning
        "threshold_critical": 0,  # No critical
        "aggregation": "sum"
    },
    "quality_check_pass_rate": {
        "unit": "percent",
        "threshold_warning": 95,
        "threshold_critical": 90,
        "aggregation": "last"
    },
    "memory_usage": {
        "unit": "MB",
        "threshold_warning": 400,
        "threshold_critical": 500,
        "aggregation": "max"
    },
    "cpu_usage": {
        "unit": "percent",
        "threshold_warning": 70,
        "threshold_critical": 80,
        "aggregation": "max"
    },
    "error_count": {
        "unit": "count",
        "threshold_warning": 3,
        "threshold_critical": 5,
        "aggregation": "sum"
    }
}
```

### Metrics Collection Points

```python
# In pipeline execution

@performance.track_operation("extract_data")
def extract():
    # Automatically tracks:
    # - Execution time
    # - Memory usage
    # - Success/failure

@performance.track_operation("quality_check")
def quality_check():
    # Automatically logs:
    # - Number of checks run
    # - Pass/fail counts
    # - Duration per check

@performance.track_operation("reconciliation")
def reconciliation():
    # Automatically logs:
    # - Record counts
    # - Matching rates
    # - Discrepancies found
```

---

## Alerting Configuration

### Alert Rules

```yaml
# alerts.yaml

alerts:
  - name: "Pipeline Execution Time Exceeded"
    condition: "pipeline_execution_time > 120"
    severity: "WARNING"
    action: "log_to_slack"
    message: "Pipeline exceeded 2 minutes (current: {{ value }}s)"

  - name: "Pipeline Failed"
    condition: "pipeline_status == 'FAILED'"
    severity: "CRITICAL"
    action: "page_oncall"
    message: "Production pipeline failed - immediate investigation required"

  - name: "Quality Score Degradation"
    condition: "quality_check_pass_rate < 95"
    severity: "WARNING"
    action: "log_to_slack"
    message: "Quality score dropped below 95% (current: {{ value }}%)"

  - name: "High Error Rate"
    condition: "error_count > 5"
    severity: "CRITICAL"
    action: "page_oncall"
    message: "Pipeline errors exceed threshold (count: {{ value }})"

  - name: "Memory Pressure"
    condition: "memory_usage > 400"
    severity: "WARNING"
    action: "log_to_slack"
    message: "Memory usage elevated ({{ value }} MB)"

  - name: "Audit Trail Anomaly"
    condition: "data_access_rate > baseline * 2"
    severity: "WARNING"
    action: "log_to_security"
    message: "Unusual data access pattern detected"
```

### Alert Channels

| Alert Level | Channels | Recipient |
|-------------|----------|-----------|
| INFO | Log file | /logs/pipeline.log |
| WARNING | Slack, Log | #data-engineering |
| CRITICAL | Slack, Email, Page | On-call engineer |
| SECURITY | Security log, Email | Security team |

---

## Dashboard Configuration

### Grafana Dashboard (If using Grafana)

```json
{
  "dashboard": {
    "title": "Data Pipeline - Production Monitoring",
    "panels": [
      {
        "title": "Pipeline Execution Time",
        "targets": [
          {
            "query": "pipeline_execution_time",
            "legend": "Execution time (seconds)"
          }
        ],
        "yaxis": {
          "format": "short",
          "label": "Seconds"
        }
      },
      {
        "title": "Quality Check Results",
        "targets": [
          {
            "query": "quality_check_pass_rate",
            "legend": "Pass rate (%)"
          }
        ]
      },
      {
        "title": "Records Processed",
        "targets": [
          {
            "query": "records_processed",
            "legend": "Record count"
          }
        ]
      },
      {
        "title": "Memory Usage",
        "targets": [
          {
            "query": "memory_usage",
            "legend": "Memory (MB)"
          }
        ]
      },
      {
        "title": "Error Count",
        "targets": [
          {
            "query": "error_count",
            "legend": "Errors"
          }
        ]
      }
    ]
  }
}
```

---

## Audit Trail Configuration

### Audit Events to Log

```python
# audit_config.py

AUDIT_EVENTS = {
    "PIPELINE_START": {
        "severity": "INFO",
        "fields": ["timestamp", "user", "version", "parameters"]
    },
    "PIPELINE_COMPLETE": {
        "severity": "INFO",
        "fields": ["timestamp", "user", "status", "records_processed", "duration"]
    },
    "PIPELINE_FAILURE": {
        "severity": "ERROR",
        "fields": ["timestamp", "user", "status", "error_message", "error_type"]
    },
    "DATA_ACCESS": {
        "severity": "INFO",
        "fields": ["timestamp", "user", "table", "records_accessed", "purpose", "query_hash"]
    },
    "QUALITY_CHECK_FAILURE": {
        "severity": "WARNING",
        "fields": ["timestamp", "check_name", "affected_records", "severity"]
    },
    "CONFIGURATION_CHANGE": {
        "severity": "WARNING",
        "fields": ["timestamp", "user", "config_key", "old_value", "new_value"]
    },
    "SECURITY_EVENT": {
        "severity": "CRITICAL",
        "fields": ["timestamp", "event_type", "user", "resource", "status"]
    }
}
```

---

## Tracing Configuration

### Distributed Tracing Setup

```python
# tracing_config.py

TRACING_CONFIG = {
    "enabled": True,
    "sample_rate": 1.0,  # Trace 100% of requests
    "exporters": {
        "jaeger": {
            "enabled": False,  # Enable when ready
            "host": "localhost",
            "port": 6831,
            "service_name": "fabric-pipeline"
        }
    },
    "spans": [
        "pipeline_execution",
        "data_extraction",
        "data_transformation",
        "quality_checks",
        "reconciliation",
        "checkpoint_save"
    ]
}
```

### Trace Structure

```python
from opentelemetry import trace

tracer = trace.get_tracer(__name__)

with tracer.start_as_current_span("pipeline_execution") as root_span:
    root_span.set_attribute("user", "data_engineer")
    root_span.set_attribute("version", "1.0")
    
    with tracer.start_as_current_span("extract_data") as extract_span:
        extract_span.set_attribute("records_count", 10)
        # ... extraction logic
    
    with tracer.start_as_current_span("transform_data") as transform_span:
        transform_span.set_attribute("layer", "silver")
        # ... transformation logic
    
    with tracer.start_as_current_span("quality_check") as qc_span:
        qc_span.set_attribute("checks_count", 4)
        qc_span.set_attribute("pass_rate", 1.0)
        # ... quality check logic
```

---

## Health Check Configuration

### Pipeline Health Endpoints

```python
# health_check.py

@app.route('/health', methods=['GET'])
def health_check():
    """Check if pipeline is healthy."""
    checks = {
        "checkpoint_readable": file_exists("pipeline_lab3_checkpoint.json"),
        "logs_writable": can_write_logs(),
        "audit_writable": can_write_audit(),
        "last_run_success": get_last_run_status() == "success",
        "last_run_time": get_last_run_datetime()
    }
    
    all_healthy = all(checks.values())
    
    return {
        "status": "healthy" if all_healthy else "unhealthy",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat()
    }, 200 if all_healthy else 503
```

### Health Check Intervals

| Check | Interval | Timeout | Action |
|-------|----------|---------|--------|
| Pipeline status | 5 minutes | 10 minutes | Alert if timeout |
| Logs writable | 1 hour | 2 minutes | Alert if write fails |
| Checkpoint valid | 10 minutes | 5 minutes | Alert if invalid |
| Latest run status | 5 minutes | 10 minutes | Alert if failure |

---

## Log Aggregation Configuration

### ELK Stack (Elasticsearch, Logstash, Kibana)

```yaml
# logstash.conf

input {
  file {
    path => "/logs/pipeline_*.log"
    start_position => "beginning"
    codec => "json"
  }
}

filter {
  if [level] == "ERROR" {
    mutate {
      add_field => { "[@metadata][index]" => "pipeline-errors" }
    }
  } else {
    mutate {
      add_field => { "[@metadata][index]" => "pipeline-logs" }
    }
  }
}

output {
  elasticsearch {
    hosts => ["localhost:9200"]
    index => "%{[@metadata][index]}-%{+YYYY.MM.dd}"
  }
}
```

---

## Retention Policy

### Log Retention

| Log Type | Retention | Storage |
|----------|-----------|---------|
| Application logs | 90 days | Local disk |
| Audit logs | 1 year | Archive (compressed) |
| Error logs | 180 days | Local disk |
| Debug logs | 30 days | Local disk |
| Metrics | 90 days | Metrics DB |
| Backups | 1 year | Offsite storage |

### Archival Strategy

```bash
#!/bin/bash
# archive_logs.sh - Archive old logs

DAYS=7

# Archive logs older than 7 days
find logs/ -name "*.log" -mtime +$DAYS -exec gzip {} \;
find logs/ -name "*.log.gz" -mtime +$DAYS -exec mv {} archive/ \;

# Archive audit logs
find audit/ -name "*.json" -mtime +30 -exec gzip {} \;
find audit/ -name "*.json.gz" -mtime +30 -exec mv {} archive/ \;

echo "Archival complete: $(date)"
```

---

## Configuration Summary

### Environment-Specific Settings

**Development**
```python
LOG_LEVEL = "DEBUG"
ALERT_ENABLED = False
METRICS_EXPORT = False
TRACING_SAMPLE_RATE = 0.1
```

**Staging**
```python
LOG_LEVEL = "INFO"
ALERT_ENABLED = True
METRICS_EXPORT = True
TRACING_SAMPLE_RATE = 0.5
```

**Production**
```python
LOG_LEVEL = "WARNING"
ALERT_ENABLED = True
METRICS_EXPORT = True
TRACING_SAMPLE_RATE = 1.0
```

---

## Validation Checklist

- [ ] Logging framework initialized
- [ ] Structured JSON logging working
- [ ] Performance metrics collected
- [ ] Audit trail recording
- [ ] Alerts configured
- [ ] Dashboard created
- [ ] Log aggregation setup (if applicable)
- [ ] Health checks passing
- [ ] Retention policy verified
- [ ] Alerts tested

---

**Document Version**: 1.0  
**Last Updated**: 2026-12-04  
**Next Review**: 2026-12-11
