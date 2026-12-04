"""
Lab 3: Production Readiness - Logging and Observability Framework

Comprehensive logging framework for data pipeline with structured logging,
performance tracking, error handling, and audit trails.
"""

import logging
import json
import time
import sys
from datetime import datetime
from pathlib import Path
from functools import wraps
from typing import Any, Callable, Dict, Optional
import hashlib


class StructuredFormatter(logging.Formatter):
    """Format logs as structured JSON for better parsing and analysis."""
    
    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON."""
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "thread": record.thread,
            "thread_name": record.threadName,
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        # Add custom fields if present
        if hasattr(record, 'extra_data'):
            log_data.update(record.extra_data)
        
        return json.dumps(log_data)


class PipelineLogger:
    """Production-grade logging for data pipeline operations."""
    
    def __init__(self, name: str, log_dir: str = "logs"):
        """Initialize pipeline logger with file and console handlers.
        
        Args:
            name: Logger name (usually module or class name)
            log_dir: Directory for log files
        """
        self.name = name
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)
        
        # Remove existing handlers to avoid duplicates
        self.logger.handlers = []
        
        # Create formatters
        json_formatter = StructuredFormatter()
        console_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        # File handler (DEBUG level, structured JSON)
        file_handler = logging.FileHandler(
            self.log_dir / f"pipeline_{name}_{datetime.now():%Y%m%d_%H%M%S}.log"
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(json_formatter)
        self.logger.addHandler(file_handler)
        
        # Console handler (INFO level, human readable)
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(console_formatter)
        self.logger.addHandler(console_handler)
    
    def log_with_context(self, level: int, message: str, **context):
        """Log with additional context data.
        
        Args:
            level: Logging level (logging.INFO, logging.DEBUG, etc.)
            message: Log message
            **context: Additional context fields to include in log
        """
        record = self.logger.makeRecord(
            self.logger.name, level, "(unknown file)", 0, message, (), None
        )
        record.extra_data = context
        self.logger.handle(record)
    
    def debug(self, msg: str, **context):
        """Debug level logging."""
        self.log_with_context(logging.DEBUG, msg, **context)
    
    def info(self, msg: str, **context):
        """Info level logging."""
        self.log_with_context(logging.INFO, msg, **context)
    
    def warning(self, msg: str, **context):
        """Warning level logging."""
        self.log_with_context(logging.WARNING, msg, **context)
    
    def error(self, msg: str, **context):
        """Error level logging."""
        self.log_with_context(logging.ERROR, msg, **context)
    
    def critical(self, msg: str, **context):
        """Critical level logging."""
        self.log_with_context(logging.CRITICAL, msg, **context)


class PerformanceTracker:
    """Track and log performance metrics for pipeline operations."""
    
    def __init__(self, logger: PipelineLogger):
        """Initialize performance tracker.
        
        Args:
            logger: PipelineLogger instance
        """
        self.logger = logger
        self.metrics: Dict[str, Dict[str, Any]] = {}
    
    def track_operation(self, operation_name: str):
        """Decorator to track operation performance.
        
        Args:
            operation_name: Name of operation to track
        """
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def wrapper(*args, **kwargs):
                start_time = time.time()
                start_memory = self._get_memory_usage()
                
                try:
                    self.logger.info(
                        f"Operation '{operation_name}' started",
                        operation=operation_name,
                        timestamp=datetime.utcnow().isoformat()
                    )
                    
                    result = func(*args, **kwargs)
                    
                    end_time = time.time()
                    end_memory = self._get_memory_usage()
                    duration = end_time - start_time
                    memory_delta = end_memory - start_memory
                    
                    self.metrics[operation_name] = {
                        "duration_seconds": duration,
                        "memory_delta_mb": memory_delta,
                        "status": "SUCCESS",
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    
                    self.logger.info(
                        f"Operation '{operation_name}' completed",
                        operation=operation_name,
                        duration_seconds=duration,
                        memory_delta_mb=memory_delta,
                        status="SUCCESS"
                    )
                    
                    return result
                    
                except Exception as e:
                    end_time = time.time()
                    duration = end_time - start_time
                    
                    self.metrics[operation_name] = {
                        "duration_seconds": duration,
                        "status": "FAILED",
                        "error": str(e),
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    
                    self.logger.error(
                        f"Operation '{operation_name}' failed",
                        operation=operation_name,
                        error=str(e),
                        duration_seconds=duration,
                        status="FAILED"
                    )
                    raise
            
            return wrapper
        return decorator
    
    def _get_memory_usage(self) -> float:
        """Get current memory usage in MB."""
        try:
            import psutil
            process = psutil.Process()
            return process.memory_info().rss / 1024 / 1024
        except ImportError:
            return 0.0
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """Get summary of all tracked metrics.
        
        Returns:
            Dictionary of metrics summary
        """
        return {
            "operations": len(self.metrics),
            "metrics": self.metrics,
            "generated_at": datetime.utcnow().isoformat()
        }
    
    def export_metrics(self, filepath: str):
        """Export metrics to JSON file.
        
        Args:
            filepath: Path to export metrics to
        """
        with open(filepath, 'w') as f:
            json.dump(self.get_metrics_summary(), f, indent=2)


class AuditTrail:
    """Maintain audit trail for data operations (privacy/compliance)."""
    
    def __init__(self, logger: PipelineLogger, audit_dir: str = "audit"):
        """Initialize audit trail.
        
        Args:
            logger: PipelineLogger instance
            audit_dir: Directory for audit logs
        """
        self.logger = logger
        self.audit_dir = Path(audit_dir)
        self.audit_dir.mkdir(exist_ok=True)
        self.audit_log = []
    
    def log_access(self, user: str, action: str, resource: str, 
                   status: str, details: Optional[Dict] = None):
        """Log access event for audit trail.
        
        Args:
            user: User performing action
            action: Action performed (READ, WRITE, DELETE, etc.)
            resource: Resource accessed
            status: Status of action (SUCCESS, FAILED)
            details: Additional details about the action
        """
        audit_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "user": user,
            "action": action,
            "resource": resource,
            "status": status,
            "details": details or {}
        }
        
        self.audit_log.append(audit_entry)
        
        self.logger.info(
            f"Audit event: {action} on {resource}",
            audit_user=user,
            audit_action=action,
            audit_resource=resource,
            audit_status=status
        )
    
    def log_data_access(self, user: str, table: str, records_accessed: int,
                        query_hash: str, purpose: str):
        """Log data access with PII tracking.
        
        Args:
            user: User accessing data
            table: Table accessed
            records_accessed: Number of records accessed
            query_hash: Hash of query (for reproducibility)
            purpose: Purpose of data access
        """
        audit_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "event_type": "DATA_ACCESS",
            "user": user,
            "table": table,
            "records_accessed": records_accessed,
            "query_hash": query_hash,
            "purpose": purpose
        }
        
        self.audit_log.append(audit_entry)
        
        self.logger.info(
            f"Data access logged: {user} accessed {records_accessed} records from {table}",
            audit_event="DATA_ACCESS",
            user=user,
            table=table,
            records_accessed=records_accessed,
            purpose=purpose
        )
    
    def export_audit_trail(self, filepath: Optional[str] = None) -> str:
        """Export audit trail to JSON file.
        
        Args:
            filepath: Optional filepath, defaults to audit/{timestamp}.json
        
        Returns:
            Path to exported audit file
        """
        if filepath is None:
            filepath = str(self.audit_dir / f"audit_{datetime.now():%Y%m%d_%H%M%S}.json")
        
        with open(filepath, 'w') as f:
            json.dump(self.audit_log, f, indent=2)
        
        self.logger.info(
            f"Audit trail exported to {filepath}",
            audit_file=filepath,
            entries_count=len(self.audit_log)
        )
        
        return filepath


class ErrorContext:
    """Provide rich error context for debugging and troubleshooting."""
    
    def __init__(self, logger: PipelineLogger):
        """Initialize error context handler.
        
        Args:
            logger: PipelineLogger instance
        """
        self.logger = logger
    
    def log_error_with_context(self, error: Exception, operation: str,
                               context: Optional[Dict] = None):
        """Log error with full context for debugging.
        
        Args:
            error: Exception that occurred
            operation: Operation where error occurred
            context: Additional context about the error
        """
        error_context = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "operation": operation,
            "timestamp": datetime.utcnow().isoformat(),
            "context": context or {}
        }
        
        self.logger.error(
            f"Error in '{operation}': {str(error)}",
            error_type=type(error).__name__,
            operation=operation,
            error_details=error_context
        )
        
        return error_context
    
    def suggest_remediation(self, error: Exception, operation: str) -> Dict[str, str]:
        """Suggest remediation steps based on error type.
        
        Args:
            error: Exception that occurred
            operation: Operation where error occurred
        
        Returns:
            Dictionary with remediation suggestions
        """
        error_type = type(error).__name__
        error_msg = str(error)
        
        remediation = {
            "error_type": error_type,
            "operation": operation,
            "suggestions": []
        }
        
        # Common error patterns and remediation
        if "JSON" in error_msg or "serializable" in error_msg:
            remediation["suggestions"].append(
                "Check data types for JSON serialization (convert numpy types to native Python)"
            )
        
        if "Unicode" in error_msg or "encoding" in error_msg:
            remediation["suggestions"].append(
                "Check terminal encoding and remove special characters from output"
            )
        
        if "Module" in error_type or "Import" in error_msg:
            remediation["suggestions"].append(
                "Verify sys.path includes project directory; run with sys.path.insert(0, '.')"
            )
        
        if "Connection" in error_type or "timeout" in error_msg.lower():
            remediation["suggestions"].append(
                "Check database connection; verify network connectivity; review connection pool"
            )
        
        if "Memory" in error_type or "out of memory" in error_msg.lower():
            remediation["suggestions"].append(
                "Reduce batch size; implement data streaming; check for memory leaks"
            )
        
        self.logger.warning(
            f"Remediation suggested for {error_type} in '{operation}'",
            error_type=error_type,
            operation=operation,
            remediation=remediation
        )
        
        return remediation


if __name__ == "__main__":
    # Example usage
    logger = PipelineLogger("pipeline")
    performance = PerformanceTracker(logger)
    audit = AuditTrail(logger)
    error_handler = ErrorContext(logger)
    
    logger.info("Pipeline logging initialized", version="1.0", environment="production")
    
    @performance.track_operation("sample_operation")
    def sample_work():
        logger.debug("Doing sample work", batch_size=100)
        time.sleep(0.1)
        return "Done"
    
    result = sample_work()
    logger.info(f"Result: {result}")
    
    # Log audit event
    audit.log_access("admin", "EXECUTE", "pipeline.py", "SUCCESS", 
                    {"script": "run_pipeline_lab3.py"})
    
    # Export metrics and audit
    performance.export_metrics("logs/metrics.json")
    audit.export_audit_trail()
    
    logger.info("Example complete")
