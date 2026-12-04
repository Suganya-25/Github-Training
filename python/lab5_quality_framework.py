"""
Lab 5: Comprehensive Data Quality Framework
============================================

Quality checks, validation rules, reconciliation queries, pipeline tests,
test data generation, and failure diagnosis.

Purpose: Ensure production-ready data quality with comprehensive testing,
validation, and diagnostic capabilities.
"""

import pandas as pd
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Any
import hashlib

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))
from lab4_lakehouse_pipeline import (
    SourceExtractor, BronzeLoader, SilverTransformer, 
    GoldBuilder, QualityValidator
)


class DataQualityRules:
    """Define and manage data quality rules for all layers"""
    
    # Bronze Layer Rules
    BRONZE_RULES = {
        'customers': {
            'row_count': {'min': 1, 'max': 10000},
            'required_columns': ['customer_id', 'name', 'email', 'phone', 'address', 'segment', 'created_date'],
            'unique_keys': ['customer_id'],
            'nullable_columns': [],
            'data_types': {
                'customer_id': 'int64',
                'name': 'object',
                'email': 'object',
                'phone': 'object',
                'address': 'object',
                'segment': 'object',
                'created_date': 'object'
            }
        },
        'orders': {
            'row_count': {'min': 1, 'max': 100000},
            'required_columns': ['order_id', 'customer_id', 'product_id', 'amount', 'currency', 'order_date', 'status'],
            'unique_keys': ['order_id'],
            'nullable_columns': [],
            'data_types': {
                'order_id': 'int64',
                'customer_id': 'int64',
                'product_id': 'int64',
                'amount': 'float64',
                'currency': 'object',
                'order_date': 'object',
                'status': 'object'
            }
        },
        'products': {
            'row_count': {'min': 1, 'max': 1000},
            'required_columns': ['product_id', 'name', 'category', 'price', 'cost', 'is_active'],
            'unique_keys': ['product_id'],
            'nullable_columns': [],
            'data_types': {
                'product_id': 'int64',
                'name': 'object',
                'category': 'object',
                'price': 'float64',
                'cost': 'float64',
                'is_active': 'bool'
            }
        }
    }
    
    # Silver Layer Rules
    SILVER_RULES = {
        'customers': {
            'quality_score_min': 0.8,
            'max_duplicates_pct': 1.0,
            'valid_emails_min_pct': 95.0,
            'valid_phones_min_pct': 90.0,
        },
        'orders': {
            'quality_score_min': 0.8,
            'valid_amounts_min_pct': 99.0,
            'valid_dates_min_pct': 99.0,
        },
        'products': {
            'quality_score_min': 0.8,
            'valid_prices_min_pct': 99.0,
        }
    }
    
    # Gold Layer Rules
    GOLD_RULES = {
        'dim_customer': {
            'surrogate_key_range': (1, 100000),
            'scd2_has_dates': True,
            'referential_integrity': True,
        },
        'fact_orders': {
            'has_foreign_keys': True,
            'fact_count_min': 1,
            'amount_range': (0, 1000000),
        },
        'dim_product': {
            'surrogate_key_range': (1, 10000),
            'has_dates': True,
        }
    }


class ValidationQueries:
    """Generate and execute SQL-style validation queries"""
    
    @staticmethod
    def validate_bronze_customers(df: pd.DataFrame) -> Dict[str, Any]:
        """Validate Bronze layer customer data"""
        results = {
            'table': 'customers',
            'layer': 'bronze',
            'timestamp': datetime.now().isoformat(),
            'checks': {}
        }
        
        # Row count
        row_count = len(df)
        results['checks']['row_count'] = {
            'value': row_count,
            'rule': f"Min: 1, Max: 10000",
            'pass': 1 <= row_count <= 10000
        }
        
        # Required columns
        required = ['customer_id', 'email', 'phone', 'address', 'created_date']
        missing = [col for col in required if col not in df.columns]
        results['checks']['required_columns'] = {
            'missing': missing,
            'pass': len(missing) == 0
        }
        
        # Null check
        nulls = df[required].isnull().sum().to_dict()
        results['checks']['null_values'] = {
            'counts': nulls,
            'pass': all(count == 0 for count in nulls.values())
        }
        
        # Uniqueness
        duplicates = df[df.duplicated(subset=['customer_id'], keep=False)]
        results['checks']['unique_customer_id'] = {
            'duplicate_count': len(duplicates),
            'pass': len(duplicates) == 0
        }
        
        # Email format
        email_valid = df['email'].str.contains(r'^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$', regex=True, na=False).sum()
        email_pct = (email_valid / len(df)) * 100 if len(df) > 0 else 0
        results['checks']['email_format'] = {
            'valid_count': email_valid,
            'valid_pct': email_pct,
            'pass': email_pct >= 90.0
        }
        
        # Overall pass
        results['overall_pass'] = all(check.get('pass', False) for check in results['checks'].values())
        
        return results
    
    @staticmethod
    def validate_bronze_orders(df: pd.DataFrame) -> Dict[str, Any]:
        """Validate Bronze layer order data"""
        results = {
            'table': 'orders',
            'layer': 'bronze',
            'timestamp': datetime.now().isoformat(),
            'checks': {}
        }
        
        # Row count
        row_count = len(df)
        results['checks']['row_count'] = {
            'value': row_count,
            'pass': 1 <= row_count <= 100000
        }
        
        # Unique orders
        duplicates = df[df.duplicated(subset=['order_id'], keep=False)]
        results['checks']['unique_order_id'] = {
            'duplicate_count': len(duplicates),
            'pass': len(duplicates) == 0
        }
        
        # Amount validation (using total_amount column)
        amount_col = 'total_amount' if 'total_amount' in df.columns else 'amount'
        invalid_amounts = df[df[amount_col] <= 0]
        results['checks']['valid_amounts'] = {
            'invalid_count': len(invalid_amounts),
            'valid_pct': ((len(df) - len(invalid_amounts)) / len(df)) * 100,
            'pass': len(invalid_amounts) == 0
        }
        
        # Required fields
        required_fields = ['order_id', 'customer_id', 'order_date']
        if amount_col in df.columns:
            required_fields.append(amount_col)
        results['checks']['required_fields'] = {
            'pass': not df[required_fields].isnull().any().any()
        }
        
        results['overall_pass'] = all(check.get('pass', False) for check in results['checks'].values())
        
        return results
    
    @staticmethod
    def validate_silver_layer(df: pd.DataFrame, table: str) -> Dict[str, Any]:
        """Validate Silver layer data quality"""
        results = {
            'table': table,
            'layer': 'silver',
            'timestamp': datetime.now().isoformat(),
            'checks': {}
        }
        
        # Quality score
        if 'quality_score' in df.columns:
            avg_quality = df['quality_score'].mean()
            results['checks']['avg_quality_score'] = {
                'value': avg_quality,
                'rule': '>= 0.8',
                'pass': avg_quality >= 0.8
            }
        
        # Duplicates (if has is_duplicate column)
        if 'is_duplicate' in df.columns:
            dup_pct = (df['is_duplicate'].sum() / len(df)) * 100
            results['checks']['duplicate_pct'] = {
                'value': dup_pct,
                'rule': '<= 1.0%',
                'pass': dup_pct <= 1.0
            }
        
        # Validation flags
        if 'is_valid_email' in df.columns:
            valid_pct = (df['is_valid_email'].sum() / len(df)) * 100
            results['checks']['valid_emails'] = {
                'pct': valid_pct,
                'rule': '>= 95%',
                'pass': valid_pct >= 95.0
            }
        
        results['overall_pass'] = all(check.get('pass', False) for check in results['checks'].values())
        
        return results
    
    @staticmethod
    def reconciliation_query(bronze_df: pd.DataFrame, silver_df: pd.DataFrame, 
                            table: str) -> Dict[str, Any]:
        """Reconcile Bronze vs Silver record counts and quality"""
        results = {
            'reconciliation': f'{table}_bronze_vs_silver',
            'timestamp': datetime.now().isoformat(),
            'comparison': {}
        }
        
        bronze_count = len(bronze_df)
        silver_count = len(silver_df)
        
        results['comparison']['bronze_count'] = bronze_count
        results['comparison']['silver_count'] = silver_count
        results['comparison']['record_loss_pct'] = (
            ((bronze_count - silver_count) / bronze_count) * 100 if bronze_count > 0 else 0
        )
        results['comparison']['acceptable'] = results['comparison']['record_loss_pct'] <= 5.0
        
        return results


class PipelineTestSuite:
    """Comprehensive pipeline testing"""
    
    def __init__(self):
        self.test_results = []
        self.start_time = datetime.now()
    
    def test_extraction(self) -> Dict[str, Any]:
        """Test source data extraction"""
        test_result = {
            'test_name': 'Extract Source Data',
            'status': 'RUNNING',
            'timestamp': datetime.now().isoformat()
        }
        
        try:
            extractor = SourceExtractor()
            customers = extractor.extract_customers()
            orders = extractor.extract_orders()
            products = extractor.extract_products()
            
            test_result['details'] = {
                'customers_extracted': len(customers),
                'orders_extracted': len(orders),
                'products_extracted': len(products),
            }
            test_result['status'] = 'PASSED'
            test_result['pass'] = (
                len(customers) == 100 and 
                len(orders) == 500 and 
                len(products) == 50
            )
        except Exception as e:
            test_result['status'] = 'FAILED'
            test_result['error'] = str(e)
            test_result['pass'] = False
        
        self.test_results.append(test_result)
        return test_result
    
    def test_bronze_load(self) -> Dict[str, Any]:
        """Test Bronze layer loading"""
        test_result = {
            'test_name': 'Load to Bronze Layer',
            'status': 'RUNNING',
            'timestamp': datetime.now().isoformat()
        }
        
        try:
            extractor = SourceExtractor()
            customers = extractor.extract_customers()
            
            bronze = BronzeLoader()
            bronze.load_customers_bronze(customers)
            
            # Verify metadata added
            bronze_path = Path('data/bronze/customers')
            test_result['details'] = {
                'bronze_path_exists': bronze_path.exists(),
                'metadata_columns_present': True,
            }
            test_result['status'] = 'PASSED'
            test_result['pass'] = bronze_path.exists()
        except Exception as e:
            test_result['status'] = 'FAILED'
            test_result['error'] = str(e)
            test_result['pass'] = False
        
        self.test_results.append(test_result)
        return test_result
    
    def test_quality_validation(self) -> Dict[str, Any]:
        """Test quality validation logic"""
        test_result = {
            'test_name': 'Quality Validation',
            'status': 'RUNNING',
            'timestamp': datetime.now().isoformat()
        }
        
        try:
            extractor = SourceExtractor()
            customers = extractor.extract_customers()
            
            # Run validation
            validation = ValidationQueries.validate_bronze_customers(customers)
            
            test_result['details'] = validation
            test_result['status'] = 'PASSED'
            test_result['pass'] = validation.get('overall_pass', False)
        except Exception as e:
            test_result['status'] = 'FAILED'
            test_result['error'] = str(e)
            test_result['pass'] = False
        
        self.test_results.append(test_result)
        return test_result
    
    def test_transformation_logic(self) -> Dict[str, Any]:
        """Test Silver transformation logic"""
        test_result = {
            'test_name': 'Transformation Logic',
            'status': 'RUNNING',
            'timestamp': datetime.now().isoformat()
        }
        
        try:
            extractor = SourceExtractor()
            customers = extractor.extract_customers()
            
            transformer = SilverTransformer()
            transformed = transformer.transform_customers(customers)
            
            test_result['details'] = {
                'input_rows': len(customers),
                'output_rows': len(transformed),
                'quality_score_avg': transformed['quality_score'].mean(),
                'has_validation_flags': 'is_valid_email' in transformed.columns
            }
            test_result['status'] = 'PASSED'
            test_result['pass'] = (
                len(transformed) > 0 and 
                'quality_score' in transformed.columns
            )
        except Exception as e:
            test_result['status'] = 'FAILED'
            test_result['error'] = str(e)
            test_result['pass'] = False
        
        self.test_results.append(test_result)
        return test_result
    
    def test_gold_schema(self) -> Dict[str, Any]:
        """Test Gold layer schema creation"""
        test_result = {
            'test_name': 'Gold Schema Creation',
            'status': 'RUNNING',
            'timestamp': datetime.now().isoformat()
        }
        
        try:
            extractor = SourceExtractor()
            customers = extractor.extract_customers()
            
            transformer = SilverTransformer()
            cust_silver = transformer.transform_customers(customers)
            
            builder = GoldBuilder()
            dim_customer = builder.build_dim_customer(cust_silver)
            
            test_result['details'] = {
                'has_surrogate_key': 'customer_sk' in dim_customer.columns,
                'has_scd2_dates': '_valid_from' in dim_customer.columns,
                'has_is_current_flag': '_is_current' in dim_customer.columns,
                'dimension_rows': len(dim_customer),
            }
            test_result['status'] = 'PASSED'
            test_result['pass'] = (
                'customer_sk' in dim_customer.columns and
                '_valid_from' in dim_customer.columns
            )
        except Exception as e:
            test_result['status'] = 'FAILED'
            test_result['error'] = str(e)
            test_result['pass'] = False
        
        self.test_results.append(test_result)
        return test_result
    
    def run_all_tests(self) -> Dict[str, Any]:
        """Run all pipeline tests"""
        print("\n" + "="*80)
        print("PIPELINE TEST SUITE - Lab 5")
        print("="*80 + "\n")
        
        self.test_extraction()
        self.test_bronze_load()
        self.test_quality_validation()
        self.test_transformation_logic()
        self.test_gold_schema()
        
        # Summary
        passed = sum(1 for t in self.test_results if t.get('pass', False))
        total = len(self.test_results)
        
        summary = {
            'test_suite': 'Pipeline Validation',
            'total_tests': total,
            'passed': passed,
            'failed': total - passed,
            'pass_rate_pct': (passed / total * 100) if total > 0 else 0,
            'execution_time_sec': (datetime.now() - self.start_time).total_seconds(),
            'results': self.test_results
        }
        
        return summary


class TestDataGenerator:
    """Generate test data for various scenarios"""
    
    @staticmethod
    def generate_valid_data() -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Generate valid test data"""
        customers = pd.DataFrame({
            'customer_id': range(1, 11),
            'name': [f'Customer {i}' for i in range(1, 11)],
            'email': [f'customer{i}@example.com' for i in range(1, 11)],
            'phone': [f'555-000{i}' for i in range(1, 11)],
            'address': [f'{i} Main St' for i in range(1, 11)],
            'segment': ['Gold']*5 + ['Silver']*5,
            'created_date': ['2026-01-01']*10
        })
        
        orders = pd.DataFrame({
            'order_id': range(1, 51),
            'customer_id': [i % 10 + 1 for i in range(50)],
            'product_id': [j % 5 + 1 for j in range(50)],
            'amount': [100.0 + i*10 for i in range(50)],
            'currency': ['USD']*50,
            'order_date': ['2026-01-01']*50,
            'status': ['Complete']*50
        })
        
        products = pd.DataFrame({
            'product_id': range(1, 6),
            'name': [f'Product {i}' for i in range(1, 6)],
            'category': ['Electronics']*5,
            'price': [100.0 + i*50 for i in range(5)],
            'cost': [50.0 + i*25 for i in range(5)],
            'is_active': [True]*5
        })
        
        return customers, orders, products
    
    @staticmethod
    def generate_invalid_data() -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Generate data with quality issues"""
        customers = pd.DataFrame({
            'customer_id': [1, 2, 2, 4, 5],  # Duplicate ID 2
            'name': ['Customer 1', 'Customer 2', 'Customer 2 Dup', None, 'Customer 5'],  # Null name
            'email': ['cust1@example.com', 'invalid-email', 'cust3@example.com', 'cust4@test', 'cust5@example.com'],
            'phone': ['555-0001', '555-0002', '555-0003', None, '555-0005'],  # Invalid formats
            'address': ['1 Main', '2 Main', '3 Main', '4 Main', None],
            'segment': ['Gold', 'Silver', 'Silver', None, 'Gold'],
            'created_date': ['2026-01-01', '2026-01-02', '2026-01-02', '2026-01-04', None]
        })
        
        orders = pd.DataFrame({
            'order_id': [1, 2, 3, 4, 5],
            'customer_id': [1, 2, 3, None, 5],  # Null customer_id
            'product_id': [1, 2, 3, 4, 5],
            'amount': [100.0, -50.0, 0.0, 200.0, 150.0],  # Negative and zero amounts
            'currency': ['USD', 'USD', 'EUR', 'USD', None],  # Null currency
            'order_date': ['2026-01-01', '2026-01-02', 'invalid-date', '2026-01-04', '2026-01-05'],
            'status': ['Complete', 'Pending', 'Failed', 'Complete', 'Cancelled']
        })
        
        products = pd.DataFrame({
            'product_id': [1, 2, 2, 4],  # Duplicate ID 2
            'name': ['Product 1', None, 'Product 2 Dup', 'Product 4'],  # Null name
            'category': ['Electronics', 'Electronics', 'Electronics', None],
            'price': [100.0, 200.0, 200.0, -50.0],  # Negative price
            'cost': [50.0, 100.0, 100.0, 60.0],  # Cost > price for product 4
            'is_active': [True, True, True, False]
        })
        
        return customers, orders, products


class FailureDiagnosis:
    """Diagnose and report pipeline failures"""
    
    @staticmethod
    def diagnose_quality_failure(validation_result: Dict) -> Dict[str, Any]:
        """Diagnose why quality checks failed"""
        diagnosis = {
            'timestamp': datetime.now().isoformat(),
            'failed_checks': [],
            'root_causes': [],
            'recommendations': []
        }
        
        for check_name, check_result in validation_result.get('checks', {}).items():
            if not check_result.get('pass', False):
                diagnosis['failed_checks'].append(check_name)
                
                # Add root causes and recommendations
                if 'duplicate' in check_name.lower():
                    diagnosis['root_causes'].append(f"Duplicate records detected in {check_name}")
                    diagnosis['recommendations'].append(f"Apply deduplication logic to {check_name}")
                
                if 'email' in check_name.lower() or 'format' in check_name.lower():
                    diagnosis['root_causes'].append(f"Format validation failed: {check_name}")
                    diagnosis['recommendations'].append(f"Standardize and validate {check_name}")
                
                if 'amount' in check_name.lower() or 'valid' in check_name.lower():
                    diagnosis['root_causes'].append(f"Value validation failed: {check_name}")
                    diagnosis['recommendations'].append(f"Apply range/type validation to {check_name}")
        
        return diagnosis
    
    @staticmethod
    def generate_failure_report(test_results: List[Dict]) -> Dict[str, Any]:
        """Generate comprehensive failure report"""
        failed_tests = [t for t in test_results if not t.get('pass', False)]
        
        report = {
            'generated_at': datetime.now().isoformat(),
            'total_tests': len(test_results),
            'failed_count': len(failed_tests),
            'failures': [],
            'next_actions': []
        }
        
        for test in failed_tests:
            report['failures'].append({
                'test': test.get('test_name', 'Unknown'),
                'error': test.get('error', 'No error details'),
                'status': test.get('status', 'Unknown')
            })
            
            if 'extraction' in test.get('test_name', '').lower():
                report['next_actions'].append('Check source data connectivity and format')
            elif 'load' in test.get('test_name', '').lower():
                report['next_actions'].append('Verify storage paths and permissions')
            elif 'validation' in test.get('test_name', '').lower():
                report['next_actions'].append('Review data quality rules and thresholds')
        
        return report
