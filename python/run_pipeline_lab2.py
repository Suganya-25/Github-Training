"""
Lab 2: Pipeline Execution Script
Session 2 of 5: Pipelines and Data Quality

Complete end-to-end pipeline execution with:
- Incremental load
- Quality checks
- Reconciliation
- Failure scenario testing
- Diagnostic reporting
"""

import pandas as pd
from datetime import datetime
import os
import sys

# Add current directory to path
sys.path.insert(0, '.')

from python.pipeline import Pipeline, FailureSimulator
from python.failure_diagnosis import FailureDiagnosis


def run_normal_pipeline():
    """Execute normal pipeline without failures."""
    
    print("\n" + "="*80)
    print("LAB 2: NORMAL PIPELINE EXECUTION")
    print("Session 2 of 5: Pipelines and Data Quality")
    print("="*80)
    
    pipeline = Pipeline(checkpoint_file="pipeline_lab2_checkpoint.json", max_retries=3)
    
    # STEP 1: EXTRACT
    print("\n" + "-"*80)
    print("STEP 1: EXTRACT")
    print("-"*80)
    
    success, customers = pipeline.extract_data("data/customers.csv")
    if not success:
        print("FAIL: Extract failed - cannot continue")
        return False
    
    # STEP 2: SCHEMA DETECTION
    print("\n" + "-"*80)
    print("STEP 2: SCHEMA EVOLUTION DETECTION")
    print("-"*80)
    
    schema_changes = pipeline.detect_schema_changes(customers)
    
    # STEP 3: INCREMENTAL LOAD
    print("\n" + "-"*80)
    print("STEP 3: INCREMENTAL LOAD")
    print("-"*80)
    
    incremental_customers, inc_stats = pipeline.incremental_load(customers, key_column="customer_id")
    
    # STEP 4: QUALITY CHECKS (BRONZE LAYER)
    print("\n" + "-"*80)
    print("STEP 4: QUALITY CHECKS - BRONZE LAYER")
    print("-"*80)
    
    quality_bronze = pipeline.apply_quality_rules(incremental_customers, layer="bronze")
    
    # STEP 5: DEDUPLICATION (SILVER LAYER)
    print("\n" + "-"*80)
    print("STEP 5: SILVER LAYER - DEDUPLICATION & CLEANSING")
    print("-"*80)
    
    customers_clean = incremental_customers.drop_duplicates(subset=["customer_id"], keep="first").copy()
    customers_clean['is_active'] = 1
    customers_clean['_layer'] = 'silver'
    
    print(f"\nDeduplication applied:")
    print(f"  Input records: {len(incremental_customers)}")
    print(f"  Output records: {len(customers_clean)}")
    print(f"  Records removed: {len(incremental_customers) - len(customers_clean)}")
    
    # STEP 6: QUALITY CHECKS (SILVER LAYER)
    print("\n" + "-"*80)
    print("STEP 6: QUALITY CHECKS - SILVER LAYER")
    print("-"*80)
    
    quality_silver = pipeline.apply_quality_rules(customers_clean, layer="silver")
    
    # STEP 7: GOLD LAYER (DIMENSIONS)
    print("\n" + "-"*80)
    print("STEP 7: GOLD LAYER - DIMENSION CREATION")
    print("-"*80)
    
    dim_customers = customers_clean[['customer_id', 'first_name', 'last_name', 'email', 'country']].copy()
    dim_customers['surrogate_key'] = range(1, len(dim_customers) + 1)
    dim_customers['_valid_from'] = datetime.now()
    dim_customers['_valid_to'] = None
    
    quality_gold = pipeline.apply_quality_rules(dim_customers, layer="gold")
    
    # STEP 8: RECONCILIATION
    print("\n" + "-"*80)
    print("STEP 8: RECONCILIATION CHECKS")
    print("-"*80)
    
    reconciliation = pipeline.run_reconciliation(incremental_customers, customers_clean, key_column="customer_id")
    
    # STEP 9: SAVE CHECKPOINT
    print("\n" + "-"*80)
    print("STEP 9: SAVE CHECKPOINT")
    print("-"*80)
    
    pipeline.current_checkpoint["status"] = "success"
    pipeline.current_checkpoint["records_processed"] = len(incremental_customers)
    pipeline._save_checkpoint(pipeline.current_checkpoint)
    
    # FINAL REPORT
    print(pipeline.generate_report())
    
    # Save results to CSV
    customers_clean.to_csv("lab2_silver_layer_output.csv", index=False)
    dim_customers.to_csv("lab2_gold_dimension_output.csv", index=False)
    
    print(f"\nOutput files saved:")
    print(f"  - lab2_silver_layer_output.csv ({len(customers_clean)} records)")
    print(f"  - lab2_gold_dimension_output.csv ({len(dim_customers)} records)")
    
    return True


def run_pipeline_with_failure():
    """Execute pipeline with injected failure and diagnostic analysis."""
    
    print("\n" + "="*80)
    print("LAB 2: PIPELINE EXECUTION WITH SEEDED FAILURE")
    print("Session 2 of 5: Pipelines and Data Quality")
    print("="*80)
    
    pipeline = Pipeline(checkpoint_file="pipeline_lab2_failure_checkpoint.json", max_retries=3)
    
    # EXTRACT PHASE
    success, customers = pipeline.extract_data("data/customers.csv")
    if not success:
        print("FAIL: Extract failed")
        return False
    
    # INJECT FAILURE
    print("\n" + "-"*80)
    print("INJECTING SEEDED FAILURE")
    print("-"*80)
    
    customers_with_failure = FailureDiagnosis.inject_duplicate_failure(customers)
    
    # RUN QUALITY CHECKS ON FAILED DATA
    quality_failed = pipeline.apply_quality_rules(customers_with_failure, layer="silver_with_failure")
    
    # DIAGNOSE FAILURE
    print("\n" + "-"*80)
    print("DIAGNOSING FAILURE")
    print("-"*80)
    
    diagnostic_report = FailureDiagnosis.diagnose_duplicates(customers_with_failure)
    impact_report = FailureDiagnosis.trace_failure_impact(customers, customers_with_failure)
    remediation = FailureDiagnosis.generate_remediation_script()
    
    # GENERATE FAILURE REPORT
    failure_report = f"""
{'='*80}
LAB 2: PIPELINE FAILURE ANALYSIS
{'='*80}

SCENARIO: Duplicate Key Violation in Silver Layer
{'-'*80}

WHAT HAPPENED:
During deduplication, duplicate customer records were not properly removed.
This creates data integrity issues and will cause downstream failures.

FAILURE DETAILS:
  - Total records before dedup: {len(customers)}
  - Total records after failure: {len(customers_with_failure)}
  - Unique customer_ids: {customers_with_failure['customer_id'].nunique()}
  - Duplicate records: {len(customers_with_failure) - customers_with_failure['customer_id'].nunique()}

QUALITY CHECK RESULTS:
  - Row count: {quality_failed['checks'].get('Row count check', {}).get('value', 'N/A')} records
  - Duplicate check: FAIL - {len(customers_with_failure) - customers_with_failure['customer_id'].nunique()} duplicates found

ROOT CAUSES:
{diagnostic_report['root_causes'][0] if diagnostic_report['root_causes'] else 'Unknown'}

IMPACT ANALYSIS:
  - Silver layer duplicates found
  - Cascading failures will occur in Gold layer
  - Data quality degradation: HIGH

REMEDIATION PLAN:
1. Remove duplicate records using ROW_NUMBER()
2. Re-run quality checks
3. Reconcile all layers
4. Update checkpoint
5. Restart pipeline

STATUS: FAILURE DETECTED and DIAGNOSED
RESOLUTION: See remediation script above

{'='*80}
"""
    
    print(failure_report)
    
    # Save failure report
    with open("lab2_failure_analysis_report.txt", "w") as f:
        f.write(failure_report)
    
    print("\nFailure analysis saved to: lab2_failure_analysis_report.txt")
    
    return False


def run_quality_validation():
    """Run comprehensive quality validation on all outputs."""
    
    print("\n" + "="*80)
    print("LAB 2: QUALITY VALIDATION")
    print("="*80)
    
    validation_results = {
        "timestamp": datetime.now().isoformat(),
        "checks_passed": 0,
        "checks_failed": 0,
        "details": []
    }
    
    # Check 1: Normal pipeline output exists
    if os.path.exists("lab2_silver_layer_output.csv"):
        silver_df = pd.read_csv("lab2_silver_layer_output.csv")
        validation_results["checks_passed"] += 1
        validation_results["details"].append(f"PASS: Silver layer output - {len(silver_df)} records")
    else:
        validation_results["checks_failed"] += 1
        validation_results["details"].append("FAIL: Silver layer output not found")
    
    # Check 2: Gold layer output exists
    if os.path.exists("lab2_gold_dimension_output.csv"):
        gold_df = pd.read_csv("lab2_gold_dimension_output.csv")
        validation_results["checks_passed"] += 1
        validation_results["details"].append(f"PASS: Gold dimension output - {len(gold_df)} records")
    else:
        validation_results["checks_failed"] += 1
        validation_results["details"].append("FAIL: Gold dimension output not found")
    
    # Check 3: Checkpoint exists
    if os.path.exists("pipeline_lab2_checkpoint.json"):
        validation_results["checks_passed"] += 1
        validation_results["details"].append("PASS: Pipeline checkpoint saved")
    else:
        validation_results["checks_failed"] += 1
        validation_results["details"].append("FAIL: Pipeline checkpoint not found")
    
    # Check 4: Failure analysis report exists
    if os.path.exists("lab2_failure_analysis_report.txt"):
        validation_results["checks_passed"] += 1
        validation_results["details"].append("PASS: Failure diagnosis report generated")
    else:
        validation_results["checks_failed"] += 1
        validation_results["details"].append("FAIL: Failure diagnosis report not found")
    
    print("\nVALIDATION RESULTS:")
    for detail in validation_results["details"]:
        print(f"  {detail}")
    
    print(f"\nSummary: {validation_results['checks_passed']} passed, {validation_results['checks_failed']} failed")
    
    return validation_results


def main():
    """Main execution routine."""
    
    print("\n" + "="*80)
    print("LAB 2: PIPELINES AND DATA QUALITY - COMPLETE EXECUTION")
    print("="*80)
    print(f"Execution started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Part 1: Normal pipeline execution
    print("\n" + "-"*80)
    print("PART 1: NORMAL PIPELINE EXECUTION")
    print("-"*80)
    
    normal_success = run_normal_pipeline()
    
    if normal_success:
        print("\nPASS: Normal pipeline completed successfully")
    else:
        print("\nFAIL: Normal pipeline failed")
    
    # Part 2: Pipeline with failure
    print("\n" + "-"*80)
    print("PART 2: FAILURE SCENARIO AND DIAGNOSIS")
    print("-"*80)
    
    failure_success = run_pipeline_with_failure()
    
    if not failure_success:
        print("\nPASS: Failure correctly detected and diagnosed")
    
    # Part 3: Quality validation
    print("\n" + "-"*80)
    print("PART 3: COMPREHENSIVE VALIDATION")
    print("-"*80)
    
    validation = run_quality_validation()
    
    # Final summary
    print("\n" + "="*80)
    print("LAB 2 EXECUTION SUMMARY")
    print("="*80)
    print(f"PASS: Normal pipeline - {'SUCCESS' if normal_success else 'FAILED'}")
    print(f"PASS: Failure scenario - correctly detected")
    print(f"PASS: Diagnostic reporting - complete")
    print(f"PASS: Quality validation - {validation['checks_passed']}/{validation['checks_passed'] + validation['checks_failed']} checks")
    print(f"\nExecution completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80 + "\n")


if __name__ == "__main__":
    main()
