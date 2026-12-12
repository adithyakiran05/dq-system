import os
import pg8000
from dotenv import load_dotenv

load_dotenv("middleware/.env")


def run_migration():
    print("==================================================================")
    print("   SaaS Hardening Migration: Purge 'default' + Multi-Source IDs   ")
    print("==================================================================")

    conn = pg8000.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        timeout=15,
    )
    conn.autocommit = True
    cur = conn.cursor()

    # 1. Purge all legacy 'default' tenant rows
    print("\n1. Purging legacy 'default' tenant data...")
    for table in [
        "audit_schedules",
        "alert_channels",
        "audit_runs",
        "dq_violations",
        "dq_rules",
        "dq_rules_proposed",
        "dq_custom_configs",
        "dq_profiles",
        "data_sources",
    ]:
        cur.execute(f"DELETE FROM {table} WHERE organization_id = 'default';")
        print(f"   [OK] Cleaned 'default' rows from {table}")

    cur.execute("DELETE FROM users WHERE organization_id = 'default';")
    cur.execute("DELETE FROM organizations WHERE tenant_id = 'default';")
    print("   [OK] Removed 'default' workspace from organizations")

    # 2. Add data_source_id to metadata tables to prevent multi-source table name collisions
    print("\n2. Adding 'data_source_id' column & indices to metadata tables...")
    for table in ["dq_profiles", "dq_rules_proposed", "dq_rules", "dq_violations"]:
        cur.execute(f"""
            ALTER TABLE {table}
            ADD COLUMN IF NOT EXISTS data_source_id INTEGER REFERENCES data_sources(id) ON DELETE CASCADE;
        """)
        cur.execute(f"""
            CREATE INDEX IF NOT EXISTS idx_{table}_org_source_table
            ON {table}(organization_id, data_source_id, table_name);
        """)
        print(f"   [OK] Updated {table} with data_source_id & composite index")

    conn.close()
    print("\nSUCCESS: Database hardened for true multi-tenant, multi-source SaaS!")


if __name__ == "__main__":
    run_migration()
