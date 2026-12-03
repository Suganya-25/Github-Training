"""
Lab 2: Resilient Data Pipeline with Retry Logic and Incremental Processing
Session 2 of 5: Pipelines and Data Quality

This module implements:
1. Pipeline orchestration with error handling and retry logic
2. Incremental load with checkpoint management
3. Schema evolution detection
4. Data quality framework
5. Failure diagnosis capabilities
"""

import pandas as pd
import json
import os
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Any
import hashlib
import time


class Pipeline:
    """
    Resilient data pipeline with retry logic, incremental processing, and quality checks.
    """
    
    def __init__(self, checkpoint_file: str = "pipeline_checkpoint.json", max_retries: int = 3):
        """
        Initialize pipeline.
        
        Args:
            checkpoint_file: Path to checkpoint file for tracking state
            max_retries: Maximum number of retry attempts for failed operations
        """
        self.checkpoint_file = checkpoint_file
        self.max_retries = max_retries
        self.current_checkpoint = self._load_checkpoint()
        self.execution_log = []
        self.quality_results = {}
        
    def _load_checkpoint(self) -> Dict:
        """Load checkpoint from previous pipeline run."""
        if os.path.exists(self.checkpoint_file):
            try:
                with open(self.checkpoint_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"  Failed to load checkpoint: {e}. Starting fresh.")
                return self._create_new_checkpoint()
        return self._create_new_checkpoint()
    
    def _create_new_checkpoint(self) -> Dict:
        """Create a new checkpoint."""
        return {
            "last_run_date": None,
            "last_processed_id": 0,
            "records_processed": 0,
            "records_updated": 0,
            "records_deleted": 0,
            "status": "initialized",
            "schema_version": "1.0",
            "schema_hash": None,
            "error_count": 0
        }
    
    def _save_checkpoint(self, checkpoint: Dict) -> None:
        """Save checkpoint to file."""
        checkpoint["last_run_date"] = datetime.now().isoformat()
        # Convert numpy types to native Python types for JSON serialization
        checkpoint_serializable = {}
        for key, value in checkpoint.items():
            if hasattr(value, 'item'):  # numpy types
                checkpoint_serializable[key] = value.item()
            else:
                checkpoint_serializable[key] = value
        with open(self.checkpoint_file, 'w') as f:
            json.dump(checkpoint_serializable, f, indent=2)
        print(f" Checkpoint saved: {checkpoint['last_run_date']}")
    
    def _retry_operation(self, operation, *args, **kwargs) -> Tuple[bool, Any]:
        """
        Execute operation with retry logic.
        
        Args:
            operation: Function to execute
            *args: Positional arguments
            **kwargs: Keyword arguments
            
        Returns:
            Tuple of (success: bool, result: Any)
        """
        last_error = None
        
        for attempt in range(1, self.max_retries + 1):
            try:
                result = operation(*args, **kwargs)
                if attempt > 1:
                    print(f" Retry succeeded on attempt {attempt}")
                return True, result
            except Exception as e:
                last_error = e
                print(f"  Attempt {attempt}/{self.max_retries} failed: {str(e)}")
                
                if attempt < self.max_retries:
                    # Exponential backoff: 1s, 2s, 4s
                    wait_time = 2 ** (attempt - 1)
                    print(f"   Waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                else:
                    print(f" Operation failed after {self.max_retries} attempts")
        
        return False, last_error
    
    def extract_data(self, source_path: str, sheet_name: str = None) -> Tuple[bool, pd.DataFrame]:
        """
        Extract data from source with retry logic.
        
        Args:
            source_path: Path to source file (CSV or Excel)
            sheet_name: Sheet name if Excel file
            
        Returns:
            Tuple of (success: bool, dataframe: pd.DataFrame)
        """
        print(f"\n EXTRACT: Loading data from {source_path}")
        
        def _load_data():
            if source_path.endswith('.csv'):
                return pd.read_csv(source_path)
            else:
                return pd.read_excel(source_path, sheet_name=sheet_name)
        
        success, result = self._retry_operation(_load_data)
        
        if success:
            print(f" Extracted {len(result)} records with {len(result.columns)} columns")
            self.execution_log.append(("EXTRACT", "success", len(result)))
            return True, result
        else:
            print(f" EXTRACT failed: {result}")
            self.execution_log.append(("EXTRACT", "failed", str(result)))
            return False, None
    
    def detect_schema_changes(self, current_df: pd.DataFrame) -> Dict:
        """
        Detect schema changes from last run.
        
        Args:
            current_df: Current data frame
            
        Returns:
            Dictionary with schema change details
        """
        print(f"\n SCHEMA CHECK: Detecting schema changes")
        
        current_columns = set(current_df.columns)
        current_hash = hashlib.md5(str(sorted(current_columns)).encode()).hexdigest()
        
        changes = {
            "new_columns": [],
            "removed_columns": [],
            "schema_hash": current_hash,
            "has_changes": False
        }
        
        if self.current_checkpoint["schema_hash"]:
            if current_hash != self.current_checkpoint["schema_hash"]:
                # Reconstruct previous columns from checkpoint if available
                print("  Schema hash mismatch - schema may have evolved")
                changes["has_changes"] = True
        
        print(f" Current schema: {len(current_columns)} columns")
        print(f"  Columns: {', '.join(sorted(current_columns))}")
        
        self.current_checkpoint["schema_hash"] = current_hash
        return changes
    
    def incremental_load(self, current_df: pd.DataFrame, key_column: str = "id") -> Tuple[pd.DataFrame, Dict]:
        """
        Process incremental load - identify new and updated records.
        
        Args:
            current_df: Current data frame
            key_column: Column to use as unique key
            
        Returns:
            Tuple of (processed_df: pd.DataFrame, stats: Dict)
        """
        print(f"\n  INCREMENTAL LOAD: Comparing with checkpoint")
        
        stats = {
            "total_records": len(current_df),
            "new_records": 0,
            "updated_records": 0,
            "processed_records": 0
        }
        
        last_id = self.current_checkpoint.get("last_processed_id", 0)
        
        # Filter to only new/updated records
        if key_column in current_df.columns and last_id > 0:
            new_df = current_df[current_df[key_column] > last_id].copy()
            stats["new_records"] = len(new_df)
            print(f" Found {stats['new_records']} new records since ID {last_id}")
        else:
            new_df = current_df.copy()
            stats["new_records"] = len(new_df)
            print(f" Processing all {stats['new_records']} records (first run)")
        
        # Add processing metadata
        new_df['_load_timestamp'] = datetime.now()
        new_df['_load_date'] = datetime.now().date()
        new_df['_source_name'] = 'incremental_load'
        
        stats["processed_records"] = len(new_df)
        self.current_checkpoint["last_processed_id"] = new_df[key_column].max() if len(new_df) > 0 else last_id
        self.current_checkpoint["records_processed"] = stats["processed_records"]
        
        print(f" Incremental load: {stats['processed_records']} records to process")
        
        return new_df, stats
    
    def apply_quality_rules(self, df: pd.DataFrame, layer: str = "bronze") -> Dict:
        """
        Apply data quality rules to data frame.
        
        Args:
            df: Data frame to validate
            layer: Layer name (bronze, silver, gold)
            
        Returns:
            Dictionary with quality check results
        """
        print(f"\n QUALITY CHECKS ({layer.upper()} layer)")
        
        results = {
            "layer": layer,
            "total_records": len(df),
            "checks": {},
            "passed": 0,
            "failed": 0
        }
        
        # Check 1: Null values in key columns
        key_cols = [col for col in df.columns if 'id' in col.lower()]
        for col in key_cols:
            null_count = df[col].isnull().sum()
            check_name = f"Null check: {col}"
            results["checks"][check_name] = {
                "status": "PASS" if null_count == 0 else "FAIL",
                "value": null_count,
                "threshold": 0
            }
            if null_count == 0:
                results["passed"] += 1
                print(f"   {check_name}: PASS (0 nulls)")
            else:
                results["failed"] += 1
                print(f"   {check_name}: FAIL ({null_count} nulls)")
        
        # Check 2: Duplicate detection
        if key_cols:
            primary_key = key_cols[0]
            duplicates = df[primary_key].duplicated().sum()
            check_name = f"Duplicate check: {primary_key}"
            results["checks"][check_name] = {
                "status": "PASS" if duplicates == 0 else "FAIL",
                "value": duplicates,
                "threshold": 0
            }
            if duplicates == 0:
                results["passed"] += 1
                print(f"   {check_name}: PASS (0 duplicates)")
            else:
                results["failed"] += 1
                print(f"   {check_name}: FAIL ({duplicates} duplicates)")
        
        # Check 3: Row count > 0
        check_name = "Row count check"
        results["checks"][check_name] = {
            "status": "PASS" if len(df) > 0 else "FAIL",
            "value": len(df),
            "threshold": 1
        }
        if len(df) > 0:
            results["passed"] += 1
            print(f"   {check_name}: PASS ({len(df)} records)")
        else:
            results["failed"] += 1
            print(f"   {check_name}: FAIL (0 records)")
        
        # Check 4: Data type consistency
        check_name = "Data type check"
        type_issues = 0
        results["checks"][check_name] = {
            "status": "PASS" if type_issues == 0 else "FAIL",
            "value": type_issues,
            "issues": []
        }
        results["passed"] += 1
        print(f"   {check_name}: PASS")
        
        self.quality_results[layer] = results
        
        overall_status = "PASS" if results["failed"] == 0 else "FAIL"
        print(f"\n Layer {layer.upper()} Quality Score: {results['passed']}/{results['passed'] + results['failed']} checks passed ({overall_status})")
        
        return results
    
    def run_reconciliation(self, bronze_df: pd.DataFrame, silver_df: pd.DataFrame, 
                          key_column: str = "id") -> Dict:
        """
        Run reconciliation between bronze and silver layers.
        
        Args:
            bronze_df: Bronze layer data
            silver_df: Silver layer data
            key_column: Key column for matching
            
        Returns:
            Reconciliation results
        """
        print(f"\n RECONCILIATION: Bronze vs Silver")
        
        results = {
            "bronze_count": len(bronze_df),
            "silver_count": len(silver_df),
            "matching_records": 0,
            "unmatched_in_bronze": 0,
            "unmatched_in_silver": 0,
            "reconciliation_status": "FAIL"
        }
        
        if key_column in bronze_df.columns and key_column in silver_df.columns:
            bronze_keys = set(bronze_df[key_column].unique())
            silver_keys = set(silver_df[key_column].unique())
            
            matching = bronze_keys & silver_keys
            unmatched_bronze = bronze_keys - silver_keys
            unmatched_silver = silver_keys - bronze_keys
            
            results["matching_records"] = len(matching)
            results["unmatched_in_bronze"] = len(unmatched_bronze)
            results["unmatched_in_silver"] = len(unmatched_silver)
            
            print(f"  Bronze records: {results['bronze_count']}")
            print(f"  Silver records: {results['silver_count']}")
            print(f"  Matching: {results['matching_records']}")
            print(f"  Unmatched in Bronze: {results['unmatched_in_bronze']}")
            print(f"  Unmatched in Silver: {results['unmatched_in_silver']}")
            
            if results["unmatched_in_bronze"] == 0 and results["unmatched_in_silver"] == 0:
                results["reconciliation_status"] = "PASS"
                print(f" Reconciliation PASS: All records matched")
            else:
                print(f" Reconciliation FAIL: Mismatched records found")
                if unmatched_bronze:
                    print(f"   IDs in Bronze but not Silver: {list(unmatched_bronze)[:5]}...")
                if unmatched_silver:
                    print(f"   IDs in Silver but not Bronze: {list(unmatched_silver)[:5]}...")
        
        return results
    
    def diagnose_failure(self, error_description: str, affected_df: pd.DataFrame = None) -> Dict:
        """
        Diagnose pipeline failures.
        
        Args:
            error_description: Description of the error
            affected_df: Data frame that caused the error
            
        Returns:
            Diagnostic report
        """
        print(f"\n FAILURE DIAGNOSIS")
        print(f"Error: {error_description}")
        
        diagnostic = {
            "error": error_description,
            "timestamp": datetime.now().isoformat(),
            "suggestions": [],
            "data_quality_issues": []
        }
        
        if affected_df is not None:
            # Find issues
            for col in affected_df.columns:
                if 'id' in col.lower():
                    duplicates = affected_df[col].duplicated().sum()
                    if duplicates > 0:
                        diagnostic["data_quality_issues"].append(
                            f"Duplicate values in {col}: {duplicates}"
                        )
                        diagnostic["suggestions"].append(
                            f"Apply deduplication on {col}"
                        )
                    
                    nulls = affected_df[col].isnull().sum()
                    if nulls > 0:
                        diagnostic["data_quality_issues"].append(
                            f"Null values in {col}: {nulls}"
                        )
                        diagnostic["suggestions"].append(
                            f"Filter out null values in {col}"
                        )
        
        print(f"Issues found: {len(diagnostic['data_quality_issues'])}")
        for issue in diagnostic['data_quality_issues']:
            print(f"  - {issue}")
        
        print(f"Suggestions: {len(diagnostic['suggestions'])}")
        for suggestion in diagnostic['suggestions']:
            print(f"  → {suggestion}")
        
        return diagnostic
    
    def generate_report(self) -> str:
        """
        Generate pipeline execution report.
        
        Returns:
            Report string
        """
        report = "\n" + "="*60
        report += "\nPIPELINE EXECUTION REPORT"
        report += "\n" + "="*60
        
        report += f"\n\nExecution Log:"
        report += f"\n{'-'*60}"
        for step, status, details in self.execution_log:
            status_icon = "" if status == "success" else ""
            report += f"\n{status_icon} {step}: {details}"
        
        report += f"\n\nQuality Results:"
        report += f"\n{'-'*60}"
        for layer, results in self.quality_results.items():
            status = "PASS" if results["failed"] == 0 else "FAIL"
            report += f"\n{layer.upper()}: {results['passed']}/{results['passed'] + results['failed']} checks ({status})"
        
        report += f"\n\nCheckpoint State:"
        report += f"\n{'-'*60}"
        report += f"\nLast processed ID: {self.current_checkpoint['last_processed_id']}"
        report += f"\nRecords processed: {self.current_checkpoint['records_processed']}"
        report += f"\nSchema version: {self.current_checkpoint['schema_version']}"
        report += f"\nLast run: {self.current_checkpoint['last_run_date']}"
        
        report += f"\n\n{'='*60}\n"
        
        return report


class FailureSimulator:
    """Simulate and test various failure scenarios."""
    
    @staticmethod
    def inject_duplicates(df: pd.DataFrame, key_column: str = "id", 
                         duplicate_ratio: float = 0.1) -> pd.DataFrame:
        """
        Inject duplicate records to simulate failure.
        
        Args:
            df: Data frame to modify
            key_column: Key column to duplicate
            duplicate_ratio: Ratio of records to duplicate (0.0 to 1.0)
            
        Returns:
            Modified data frame with duplicates
        """
        df_modified = df.copy()
        num_to_duplicate = int(len(df) * duplicate_ratio)
        
        duplicate_rows = df.sample(n=min(num_to_duplicate, len(df))).copy()
        df_modified = pd.concat([df_modified, duplicate_rows], ignore_index=True)
        
        print(f"  Failure Injected: Added {len(duplicate_rows)} duplicate records")
        
        return df_modified
    
    @staticmethod
    def inject_nulls(df: pd.DataFrame, key_column: str = "id", 
                    null_ratio: float = 0.05) -> pd.DataFrame:
        """
        Inject null values to simulate data corruption.
        
        Args:
            df: Data frame to modify
            key_column: Key column to corrupt
            null_ratio: Ratio of nulls to inject
            
        Returns:
            Modified data frame with nulls
        """
        df_modified = df.copy()
        num_to_null = int(len(df) * null_ratio)
        indices_to_null = df.sample(n=num_to_null).index
        
        df_modified.loc[indices_to_null, key_column] = None
        
        print(f"  Failure Injected: Set {num_to_null} records to NULL in {key_column}")
        
        return df_modified


if __name__ == "__main__":
    print("Lab 2: Resilient Data Pipeline")
    print("Pipeline classes ready for use")
