"""
Lab 2: Failure Scenario and Diagnosis
Session 2 of 5: Pipelines and Data Quality

This module creates a seeded failure scenario and provides
diagnostic tools to identify and resolve the issue.
"""

import pandas as pd
from datetime import datetime
import sys

# Add current directory to path
sys.path.insert(0, '.')

from python.pipeline import Pipeline, FailureSimulator


class FailureDiagnosis:
    """Tools for diagnosing pipeline failures."""
    
    @staticmethod
    def inject_duplicate_failure(df: pd.DataFrame, key_column: str = "customer_id") -> pd.DataFrame:
        """
        Inject duplicate key failure into data.
        
        Failure Scenario: 
        - Some customers appear twice in the Silver layer
        - This breaks deduplication logic
        - Downstream fact tables may have incorrect aggregations
        """
        print("\n" + "="*70)
        print(" INJECTING SEEDED FAILURE: DUPLICATE KEY VIOLATION")
        print("="*70)
        
        # Inject duplicates into first 20% of data
        df_modified = df.copy()
        num_duplicates = max(1, len(df) // 5)
        
        duplicate_indices = df.sample(n=num_duplicates).index
        duplicate_rows = df.loc[duplicate_indices].copy()
        
        # Mark duplicates so we can track them
        duplicate_rows['_is_injected_duplicate'] = True
        df_modified['_is_injected_duplicate'] = False
        
        # Concatenate to create duplicates
        df_modified = pd.concat([df_modified, duplicate_rows], ignore_index=True)
        
        print(f" Failure injected: Added {len(duplicate_rows)} duplicate records")
        print(f" Total records before failure: {len(df)}")
        print(f" Total records after failure: {len(df_modified)}")
        print(f" Failure severity: HIGH (Data integrity compromised)")
        
        return df_modified
    
    @staticmethod
    def diagnose_duplicates(df: pd.DataFrame, key_column: str = "customer_id") -> dict:
        """
        Diagnose duplicate key issues.
        
        Returns:
            Dictionary with diagnostic information
        """
        print("\n" + "="*70)
        print(" RUNNING FAILURE DIAGNOSIS: DUPLICATE KEY ANALYSIS")
        print("="*70)
        
        diagnostic_report = {
            "failure_type": "Duplicate Key Violation",
            "detection_method": "GROUP BY with HAVING COUNT > 1",
            "analysis_timestamp": datetime.now().isoformat(),
            "findings": {},
            "root_causes": [],
            "recommendations": []
        }
        
        # Find duplicates
        duplicate_analysis = df.groupby(key_column).size()
        duplicates = duplicate_analysis[duplicate_analysis > 1]
        
        diagnostic_report["findings"]["total_records"] = len(df)
        diagnostic_report["findings"]["unique_records"] = df[key_column].nunique()
        diagnostic_report["findings"]["duplicate_count"] = len(duplicates)
        diagnostic_report["findings"]["duplicate_records_total"] = int(duplicates.sum())
        diagnostic_report["findings"]["deduplication_ratio"] = round(
            100 * (1 - len(df) / len(df.drop_duplicates(subset=[key_column]))), 2
        )
        
        print(f"\n DIAGNOSTIC FINDINGS:")
        print(f"  Total records: {diagnostic_report['findings']['total_records']}")
        print(f"  Unique {key_column} values: {diagnostic_report['findings']['unique_records']}")
        print(f"  Number of duplicate {key_column}s: {diagnostic_report['findings']['duplicate_count']}")
        print(f"  Total duplicate records: {diagnostic_report['findings']['duplicate_records_total']}")
        
        # Detailed duplicate analysis
        if len(duplicates) > 0:
            print(f"\n  Duplicate details:")
            for dup_id, count in duplicates.head(10).items():
                print(f"    - {key_column} '{dup_id}' appears {count} times")
        
        # Root cause analysis
        if diagnostic_report['findings']['duplicate_count'] > 0:
            diagnostic_report["root_causes"].append(
                "Silver layer deduplication failed - ROW_NUMBER() logic not applied"
            )
            diagnostic_report["root_causes"].append(
                "Data quality rule 'duplicate detection' should have failed"
            )
            diagnostic_report["root_causes"].append(
                "Checkpoint validation did not catch duplicates from previous run"
            )
            
            print(f"\n ROOT CAUSE ANALYSIS:")
            for i, cause in enumerate(diagnostic_report["root_causes"], 1):
                print(f"  {i}. {cause}")
        
        # Recommendations
        diagnostic_report["recommendations"].append(
            f"Apply deduplication: SELECT DISTINCT on {key_column} in Silver layer"
        )
        diagnostic_report["recommendations"].append(
            "Use ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY created_date DESC) = 1"
        )
        diagnostic_report["recommendations"].append(
            "Add quality check to detect and block duplicates before Gold layer"
        )
        diagnostic_report["recommendations"].append(
            "Implement referential integrity constraint on primary key"
        )
        
        print(f"\n RECOMMENDATIONS:")
        for i, rec in enumerate(diagnostic_report["recommendations"], 1):
            print(f"  {i}. {rec}")
        
        return diagnostic_report
    
    @staticmethod
    def trace_failure_impact(bronze_df: pd.DataFrame, 
                            silver_df: pd.DataFrame,
                            key_column: str = "customer_id") -> dict:
        """
        Trace how failure propagates through layers.
        
        Returns:
            Impact analysis across layers
        """
        print("\n" + "="*70)
        print(" TRACING FAILURE IMPACT ACROSS LAYERS")
        print("="*70)
        
        impact_analysis = {
            "bronze_records": len(bronze_df),
            "silver_records": len(silver_df),
            "records_added_in_silver": len(silver_df) - bronze_df[key_column].nunique(),
            "data_loss": 0,
            "data_duplication": 0,
            "cascading_failures": []
        }
        
        # Analyze record counts
        bronze_unique = bronze_df[key_column].nunique()
        silver_unique = silver_df[key_column].nunique()
        
        impact_analysis["bronze_unique"] = bronze_unique
        impact_analysis["silver_unique"] = silver_unique
        
        print(f"\n LAYER ANALYSIS:")
        print(f"  Bronze layer: {impact_analysis['bronze_records']} records")
        print(f"  Silver layer: {impact_analysis['silver_records']} records")
        print(f"  Expected Silver: {bronze_unique} unique records")
        print(f"  Actual Silver: {silver_unique} unique records")
        
        if impact_analysis['silver_records'] > bronze_unique:
            impact_analysis['data_duplication'] = impact_analysis['silver_records'] - bronze_unique
            print(f"    DATA DUPLICATION: +{impact_analysis['data_duplication']} extra records")
        
        # Identify cascading failures
        if impact_analysis['silver_records'] > bronze_unique:
            impact_analysis['cascading_failures'].append(
                "Gold layer aggregations will be INCORRECT (duplicates inflating counts/sums)"
            )
            impact_analysis['cascading_failures'].append(
                "Fact table row count will not match order count"
            )
            impact_analysis['cascading_failures'].append(
                "Revenue reconciliation will FAIL"
            )
            impact_analysis['cascading_failures'].append(
                "Dimension table updates may create incorrect history"
            )
        
        print(f"\n  CASCADING FAILURES:")
        for i, failure in enumerate(impact_analysis['cascading_failures'], 1):
            print(f"  {i}. {failure}")
        
        return impact_analysis
    
    @staticmethod
    def generate_remediation_script(key_column: str = "customer_id") -> str:
        """
        Generate SQL script to fix the failure.
        
        Returns:
            SQL remediation script
        """
        print("\n" + "="*70)
        print(" GENERATING REMEDIATION SCRIPT")
        print("="*70)
        
        remediation_script = f"""
-- REMEDIATION SCRIPT: Fix Duplicate Key Violation
-- Generated: {datetime.now().isoformat()}
-- Target: Silver Layer

-- Step 1: Identify and report duplicates
SELECT 'DIAGNOSIS' as step,
       {key_column},
       COUNT(*) as duplicate_count
FROM clean_customers
GROUP BY {key_column}
HAVING COUNT(*) > 1
ORDER BY duplicate_count DESC;

-- Step 2: Create deduplicated view using ROW_NUMBER
WITH deduplicated AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY {key_column} ORDER BY _load_timestamp DESC) as rn
    FROM clean_customers
)
SELECT * INTO clean_customers_fixed
FROM deduplicated
WHERE rn = 1;

-- Step 3: Validate fix
SELECT 'VALIDATION' as step,
       COUNT(*) as total_records,
       COUNT(DISTINCT {key_column}) as unique_records,
       CASE WHEN COUNT(*) = COUNT(DISTINCT {key_column}) THEN 'PASS' ELSE 'FAIL' END as deduplication_status
FROM clean_customers_fixed;

-- Step 4: Swap tables
-- ALTER TABLE clean_customers RENAME TO clean_customers_backup;
-- ALTER TABLE clean_customers_fixed RENAME TO clean_customers;

-- Step 5: Re-run quality checks and reconciliation
-- (Execute quality_rules.sql and reconciliation_queries.sql)
"""
        
        print(f"\nGenerated remediation script:")
        print(remediation_script)
        
        return remediation_script


def run_failure_scenario():
    """Execute the complete failure scenario and diagnosis."""
    
    print("\n" + "="*80)
    print("LAB 2: FAILURE SCENARIO AND DIAGNOSIS")
    print("Session 2 of 5: Pipelines and Data Quality")
    print("="*80)
    
    # Step 1: Load sample data
    print("\n STEP 1: Loading sample data...")
    try:
        customers = pd.read_csv("data/customers.csv")
        print(f" Loaded {len(customers)} customer records")
    except Exception as e:
        print(f" Failed to load data: {e}")
        return
    
    # Step 2: Create normal pipeline run
    print("\n STEP 2: Normal pipeline execution (baseline)...")
    pipeline = Pipeline()
    success, extracted = pipeline.extract_data("data/customers.csv")
    
    if success:
        schema_changes = pipeline.detect_schema_changes(extracted)
        incremental_data, stats = pipeline.incremental_load(extracted)
        quality_results = pipeline.apply_quality_rules(incremental_data, layer="silver_baseline")
    
    # Step 3: Inject failure
    print("\n STEP 3: Injecting seeded failure...")
    customers_with_failure = FailureDiagnosis.inject_duplicate_failure(extracted)
    
    # Step 4: Run quality checks on failed data
    print("\n STEP 4: Running quality checks on failed data...")
    pipeline_failed = Pipeline()
    quality_failed = pipeline_failed.apply_quality_rules(customers_with_failure, layer="silver_failed")
    
    # Step 5: Diagnose the failure
    print("\n STEP 5: Diagnosing the failure...")
    diagnostic_report = FailureDiagnosis.diagnose_duplicates(customers_with_failure)
    
    # Step 6: Trace impact
    print("\n STEP 6: Analyzing failure impact...")
    impact = FailureDiagnosis.trace_failure_impact(extracted, customers_with_failure)
    
    # Step 7: Generate remediation
    print("\n STEP 7: Generating remediation plan...")
    remediation = FailureDiagnosis.generate_remediation_script()
    
    # Step 8: Generate final report
    print("\n STEP 8: Generating diagnostic report...")
    
    report = f"""
{'='*80}
LAB 2: FAILURE DIAGNOSIS REPORT
{'='*80}

SCENARIO: Duplicate Key Violation in Silver Layer
===============================================

WHAT HAPPENED:
{'-'*80}
During the incremental load transformation, a data quality issue was introduced:
- Duplicate customer records appeared in the Silver layer
- This violates the deduplication rule that should have been applied
- The failure cascades to Gold layer aggregations

DIAGNOSTIC FINDINGS:
{'-'*80}
Total Records (after failure): {quality_failed['total_records']}
Unique Customer IDs: {quality_failed['total_records'] - len(customers_with_failure.drop_duplicates(subset=['customer_id']))}
Duplicate Records Found: {len(customers_with_failure) - customers_with_failure['customer_id'].nunique()}

Quality Check Results:
  - Row count check: {quality_failed['checks'].get('Row count check', {}).get('status', 'N/A')}
  - Duplicate check: FAIL  (Duplicates detected)
  - Null check: {'PASS' if 'Null check: customer_id' in quality_failed['checks'] else 'N/A'}

ROOT CAUSES:
{'-'*80}
1. ROW_NUMBER() OVER (PARTITION BY) logic not applied correctly
2. Deduplication step was skipped or failed silently
3. Quality check for duplicates did not block the data
4. Checkpoint management did not detect or prevent duplicate ingestion

CASCADING FAILURES:
{'-'*80}
Since duplicates exist in Silver layer:
- Gold layer fact tables will have inflated record counts
- Revenue aggregations will sum duplicate line items
- Customer dimension will have duplicate records with different surrogate keys
- Reconciliation queries will FAIL
- Business analytics will show incorrect metrics

REMEDIATION STEPS:
{'-'*80}
1. Apply deduplication using ROW_NUMBER():
   SELECT *
   FROM clean_customers
   WHERE row_number() OVER (PARTITION BY customer_id ORDER BY created_date DESC) = 1

2. Re-run quality checks to verify fix

3. Reconcile Gold layer with corrected Silver data

4. Update checkpoint to reflect successful remediation

PREVENTION MEASURES:
{'-'*80}
1. Add constraint: ALTER TABLE clean_customers ADD CONSTRAINT pk_customer_id PRIMARY KEY
2. Implement automated duplicate detection in pipeline quality checks
3. Create unit tests that verify zero duplicates after each transformation
4. Enable referential integrity checks before Gold layer creation

STATUS: FAILURE DETECTED AND DIAGNOSED 
RESOLUTION: MANUAL REMEDIATION REQUIRED

{'='*80}
"""
    
    print(report)
    
    # Save report to file
    with open("failure_diagnosis_report.txt", "w") as f:
        f.write(report)
    
    print("\n Report saved to: failure_diagnosis_report.txt")
    
    return diagnostic_report, impact


if __name__ == "__main__":
    diagnostic_report, impact = run_failure_scenario()
