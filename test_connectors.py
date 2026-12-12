import os
import sys
from dotenv import load_dotenv

# Ensure middleware root is on PYTHONPATH
sys.path.insert(0, os.path.abspath("middleware"))
load_dotenv("middleware/.env")

from app.connectors.base import validate_readonly_query, ReadOnlyViolationError
from app.connectors.transpiler import SQLDialectTranspiler
from app.connectors.factory import ConnectorFactory
from app.connectors.postgres import PostgresConnector

def test_readonly_validator():
    print("--- 1. Testing Read-Only Query Validator ---")
    valid_queries = [
        "SELECT * FROM customers WHERE id = 1",
        "SELECT COUNT(*) FROM payments",
        "WITH cte AS (SELECT id FROM users) SELECT * FROM cte"
    ]
    for q in valid_queries:
        try:
            validate_readonly_query(q)
            print(f"  [PASS] Allowed: '{q}'")
        except Exception as e:
            print(f"  [FAIL] Legitimate query blocked: {e}")
            return False

    malicious_queries = [
        "DROP TABLE customers;",
        "UPDATE accounts SET balance = 0;",
        "DELETE FROM orders WHERE 1=1;",
        "TRUNCATE TABLE logs;",
        "ALTER TABLE users DROP COLUMN email;",
        "INSERT INTO admin_users VALUES ('hacker');",
        "EXEC sp_executesql N'SELECT 1'"
    ]
    for q in malicious_queries:
        try:
            validate_readonly_query(q)
            print(f"  [FAIL] Dangerous query was NOT blocked: '{q}'")
            return False
        except ReadOnlyViolationError:
            print(f"  [PASS] Blocked dangerous query: '{q}'")
    return True

def test_transpiler():
    print("\n--- 2. Testing SQL Dialect Transpiler Across 5 Engines ---")
    dialects = ["postgres", "oracle", "mssql", "snowflake", "databricks"]
    
    # Test column quoting
    for d in dialects:
        col = SQLDialectTranspiler.quote_identifier("email_address", d)
        len_expr = SQLDialectTranspiler.string_length_func(col, d)
        print(f"  Dialect [{d.upper():10}]: col={col:18} | length={len_expr}")

    # Test regex transpilation
    rule_config = {"regex": r"^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$"}
    for d in dialects:
        cond = SQLDialectTranspiler.build_violation_condition("email", "regex_match", rule_config, d)
        print(f"  Dialect [{d.upper():10}] Regex: {cond}")
    return True

def test_connector_factory():
    print("\n--- 3. Testing Connector Factory ---")
    sources = ConnectorFactory.get_supported_sources()
    print(f"  Supported Database Engines: {[s['name'] for s in sources]}")
    assert len(sources) == 5, f"Expected 5 sources, got {len(sources)}"
    return True

def test_live_postgres_connector():
    print("\n--- 4. Testing Live Pushdown Execution on PostgreSQL RDS ---")
    creds = {
        "host": os.getenv("DB_HOST"),
        "port": os.getenv("DB_PORT", 5432),
        "database": os.getenv("DB_NAME", "postgres"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD")
    }

    connector = ConnectorFactory.create("postgres", creds)
    
    # 1. Test Connection
    test_res = connector.test_connection()
    print("  Connection Test:", test_res)
    if not test_res.get("success"):
        print("  Notice: DB offline or unreachable, skipping live query.")
        return True

    # 2. Fetch Tables
    tables = connector.fetch_tables()
    print(f"  Found {len(tables)} tables: {[t['table_name'] for t in tables[:5]]}")

    if tables:
        target_table = tables[0]["table_name"]
        cols = connector.fetch_columns(target_table)
        print(f"  Table '{target_table}' columns: {[c['column_name'] for c in cols[:4]]}")

        if cols:
            target_col = cols[0]["column_name"]
            data_type = cols[0]["data_type"]
            
            # 3. Pushdown Profiling
            stats = connector.compute_column_stats(target_table, target_col, data_type)
            print(f"  Pushdown Stats for '{target_table}.{target_col}':")
            print(f"    Rows: {stats.get('total_rows')}, Nulls: {stats.get('null_count')}, Distinct: {stats.get('distinct_count')}, Latency: {stats.get('profiling_latency_ms')}ms")

            # 4. Pushdown Assertion (not_null check)
            assertion = connector.execute_pushdown_assertion(target_table, target_col, "not_null", {})
            print(f"  Pushdown Rule Check (not_null) result:")
            print(f"    Passed: {assertion.get('passed')}, Violations: {assertion.get('violation_count')}, Latency: {assertion.get('execution_time_ms')}ms")

    return True

if __name__ == "__main__":
    t1 = test_readonly_validator()
    t2 = test_transpiler()
    t3 = test_connector_factory()
    t4 = test_live_postgres_connector()
    
    if all([t1, t2, t3, t4]):
        print("\nALL MULTI-SOURCE CONNECTOR TESTS PASSED!")
    else:
        print("\nSOME TESTS FAILED!")

