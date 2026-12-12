import os
import sys
import json
sys.path.insert(0, os.path.abspath("middleware"))

from app.services.audit_service import audit_service
from app.db.connection import get_db_cursor
from dotenv import load_dotenv

load_dotenv("middleware/.env")

def test_automated_audit_runner():
    print("==================================================================")
    print("      Testing Automated Pushdown Audit Runner (End-to-End)        ")
    print("==================================================================")

    test_tenant = "tenant_audit_test"
    other_tenant = "tenant_competitor"

    # 1. Setup active test rules for table 'actor'
    print(f"\n1. Seeding active test rules in RDS for tenant '{test_tenant}'...")
    with get_db_cursor(test_tenant) as cur:
        # Clean previous test rules if any
        cur.execute("DELETE FROM dq_rules WHERE table_name = 'actor';")
        cur.execute("DELETE FROM dq_violations WHERE table_name = 'actor';")
        cur.execute("DELETE FROM audit_runs WHERE table_name = 'actor';")

        # Rule 1: 'not_null' on first_name (Should PASS)
        cur.execute("""
            INSERT INTO dq_rules (table_name, column_name, rule_type, rule_config, severity, dq_type)
            VALUES ('actor', 'first_name', 'not_null', '{}'::jsonb, 'CRITICAL', 'Completeness');
        """)

        # Rule 2: 'min_length' = 30 on first_name (Should catch violations since actor names are short!)
        cur.execute("""
            INSERT INTO dq_rules (table_name, column_name, rule_type, rule_config, severity, dq_type)
            VALUES ('actor', 'first_name', 'min_length', '{"min_length": 30}'::jsonb, 'HIGH', 'Validity');
        """)
    print("   [OK] Active rules seeded into dq_rules.")

    # 2. Execute Pushdown Audit via Connector
    print(f"\n2. Executing Pushdown Audit on 'actor' table via PostgreSQL Connector...")
    creds = {
        "host": os.getenv("DB_HOST"),
        "port": int(os.getenv("DB_PORT", 5432)),
        "database": os.getenv("DB_NAME"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD")
    }

    report = audit_service.run_table_audit(
        source_type="postgresql",
        credentials=creds,
        table_name="actor",
        tenant_id=test_tenant
    )

    print("   [Audit Report]")
    print(f"   - Table: {report['table_name']}")
    print(f"   - Status: {report['status']}")
    print(f"   - Rules Evaluated: {report['total_rules_evaluated']}")
    print(f"   - Violations Detected: {report['total_violations_found']}")
    print(f"   - Execution Latency: {report['execution_duration_ms']}ms")
    print(f"   - Audit Run ID: {report['audit_run_id']}")

    assert report["total_rules_evaluated"] == 2, f"Expected 2 rules evaluated, got {report['total_rules_evaluated']}"
    assert report["total_violations_found"] > 0, "Expected short actor names to trigger min_length violation!"
    assert report["audit_run_id"] is not None, "Expected audit_run_id to be generated"

    # 3. Verify telemetry recorded in RDS
    print(f"\n3. Verifying records in audit_runs and dq_violations...")
    history = audit_service.get_audit_history(limit=5, tenant_id=test_tenant)
    print(f"   [OK] Found {len(history)} audit run(s) for '{test_tenant}'.")
    assert any(h["id"] == report["audit_run_id"] for h in history), "Audit run record missing from history!"

    violations = audit_service.get_violations(table_name="actor", tenant_id=test_tenant)
    print(f"   [OK] Found {len(violations)} violation record(s) logged in central metadata hub.")
    assert len(violations) > 0, "Violations should be logged into dq_violations."

    # 4. Multi-Tenant RLS Boundary Test: Competitor should see 0 runs and 0 violations
    print(f"\n4. Verifying Cross-Tenant Isolation under '{other_tenant}'...")
    competitor_history = audit_service.get_audit_history(limit=5, tenant_id=other_tenant)
    competitor_violations = audit_service.get_violations(table_name="actor", tenant_id=other_tenant)
    print(f"   [OK] '{other_tenant}' sees {len(competitor_history)} audit run(s) and {len(competitor_violations)} violation(s).")
    assert len(competitor_history) == 0, "SECURITY LEAK: Competitor saw another tenant's audit run!"
    assert len(competitor_violations) == 0, "SECURITY LEAK: Competitor saw another tenant's violations!"

    # 5. Clean up
    print(f"\n5. Cleaning up test data...")
    with get_db_cursor(test_tenant) as cur:
        cur.execute("DELETE FROM dq_rules WHERE table_name = 'actor';")
        cur.execute("DELETE FROM dq_violations WHERE table_name = 'actor';")
        cur.execute("DELETE FROM audit_runs WHERE table_name = 'actor';")
    print("   [OK] Test data cleaned up.")

    print("\n==================================================================")
    print("  ALL AUTOMATED AUDIT RUNNER ASSERTIONS PASSED WITH 100%!         ")
    print("==================================================================")

if __name__ == "__main__":
    test_automated_audit_runner()
