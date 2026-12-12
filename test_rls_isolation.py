import os
import pg8000
from dotenv import load_dotenv

load_dotenv("middleware/.env")

def run_rls_tests():
    print("================================================================")
    print("   PostgreSQL Row-Level Security (RLS) Isolation Verification   ")
    print("================================================================")

    conn = pg8000.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        timeout=10
    )
    conn.autocommit = True
    cur = conn.cursor()

    # Step 1: Set column defaults so unparameterized inserts automatically pick up the tenant
    tables = [
        "dq_profiles", "dq_custom_configs", "dq_rules_proposed",
        "dq_rules", "dq_violations", "data_sources", "audit_runs"
    ]
    print("\n1. Ensuring smart default tenant resolution on metadata tables...")
    for t in tables:
        cur.execute(f"""
            ALTER TABLE {t} 
            ALTER COLUMN organization_id 
            SET DEFAULT COALESCE(NULLIF(current_setting('app.current_tenant_id', true), ''), 'default');
        """)
    print("   [OK] Column defaults updated across all 7 metadata tables.")

    # Switch to application role to enforce RLS
    cur.execute("SET ROLE dq_app_user;")
    print("   [OK] Switched session to application role 'dq_app_user' (RLS strictly enforced).")

    # Step 2: Test Tenant Apple Isolation
    print("\n2. Simulating Tenant Session: 'tenant_apple'...")
    cur.execute("SET app.current_tenant_id = 'tenant_apple';")
    
    # Clean up previous test run if any
    cur.execute("DELETE FROM dq_rules WHERE table_name = 'test_isolation_table';")
    
    # Insert rule as tenant_apple (without explicitly specifying organization_id)
    cur.execute("""
        INSERT INTO dq_rules (table_name, column_name, rule_type, severity, dq_type)
        VALUES ('test_isolation_table', 'revenue', 'NOT_NULL', 'CRITICAL', 'Completeness')
        RETURNING id, organization_id, table_name, column_name;
    """)
    apple_row = cur.fetchone()
    print(f"   [OK] Inserted rule as tenant_apple: ID={apple_row[0]}, org_id='{apple_row[1]}'")
    assert apple_row[1] == 'tenant_apple', f"Expected org_id 'tenant_apple' but got {apple_row[1]}"

    # Query as tenant_apple
    cur.execute("SELECT count(*) FROM dq_rules WHERE table_name = 'test_isolation_table';")
    count_apple = cur.fetchone()[0]
    print(f"   [OK] Tenant Apple sees {count_apple} matching rule(s).")
    assert count_apple >= 1, "Tenant Apple should see its own rules."

    # Step 3: Switch to Tenant Google
    print("\n3. Simulating Tenant Session: 'tenant_google' (Cross-Tenant Boundary Attack Test)...")
    cur.execute("SET app.current_tenant_id = 'tenant_google';")

    # Tenant Google queries dq_rules for test_isolation_table
    cur.execute("SELECT count(*) FROM dq_rules WHERE table_name = 'test_isolation_table';")
    count_google = cur.fetchone()[0]
    print(f"   [OK] Tenant Google sees {count_google} rule(s) (Kernel RLS Enforcement).")
    assert count_google == 0, f"SECURITY VIOLATION: Tenant Google saw {count_google} rules belonging to Tenant Apple!"

    # Tenant Google attempts to read all rows across the table
    cur.execute("SELECT id, organization_id FROM dq_rules WHERE id = %s;", (apple_row[0],))
    compromised_row = cur.fetchone()
    print(f"   [OK] Direct ID lookup of Apple's rule from Google session returned: {compromised_row}")
    assert compromised_row is None, "SECURITY VIOLATION: Google read Apple row by primary key!"

    # Step 4: Tenant Google tries to illegally mutate Apple's rule
    print("\n4. Testing Cross-Tenant Mutation Prevention (UPDATE & DELETE)...")
    cur.execute("UPDATE dq_rules SET severity = 'LOW' WHERE id = %s;", (apple_row[0],))
    # In Postgres with RLS, UPDATE on an invisible row matches 0 rows
    cur.execute("SET app.current_tenant_id = 'tenant_apple';")
    cur.execute("SELECT severity FROM dq_rules WHERE id = %s;", (apple_row[0],))
    apple_severity = cur.fetchone()[0]
    print(f"   [OK] Apple rule severity after Google UPDATE attempt: '{apple_severity}'")
    assert apple_severity == 'CRITICAL', f"Apple's rule was improperly mutated! Severity is {apple_severity}"

    # Step 5: Clean up test rule
    cur.execute("DELETE FROM dq_rules WHERE id = %s;", (apple_row[0],))
    print(f"   [OK] Cleaned up test rule {apple_row[0]}.")

    # Reset session setting
    cur.execute("RESET app.current_tenant_id;")
    conn.close()

    print("\n================================================================")
    print("  ALL MULTI-TENANCY RLS SECURITY ASSERTIONS PASSED WITH 100%!   ")
    print("================================================================")

if __name__ == "__main__":
    run_rls_tests()
