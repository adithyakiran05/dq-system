import os
import sys
sys.path.insert(0, os.path.abspath("middleware"))

from dotenv import load_dotenv
load_dotenv("middleware/.env")

from app.services.data_sources_service import data_sources_service
from app.services.audit_service import audit_service
from app.connectors import ConnectorFactory
from app.db.connection import get_db_cursor


def run_e2e_test():
    print("==================================================================")
    print("   E2E Test: Saved Data Sources + Emulated customer_db + Audits   ")
    print("==================================================================")

    tenant_demo = "tenant_demo"
    tenant_other = "tenant_other"

    creds = {
        "host": os.getenv("DB_HOST"),
        "port": int(os.getenv("DB_PORT", 5432)),
        "database": "customer_db",
        "user": "customer_readonly",
        "password": "CustomerRead123!",
    }

    # 1. Save customer_db data source under tenant_demo
    print("\n1. Saving 'Customer Production DB' under 'tenant_demo'...")
    saved = data_sources_service.save_data_source(
        connection_name="Customer Production DB",
        source_type="postgresql",
        credentials=creds,
        tenant_id=tenant_demo,
    )
    source_id = saved["id"]
    print(f"   [OK] Saved Data Source ID={source_id}, storage={saved['secret_storage']}")
    assert "password" not in str(saved), "SECURITY LEAK: password appeared in sanitized response!"

    # 2. Verify RLS isolation on data_sources
    print("\n2. Verifying RLS isolation on 'data_sources'...")
    other_list = data_sources_service.list_data_sources(tenant_id=tenant_other)
    assert not any(s["id"] == source_id for s in other_list), "SECURITY LEAK: tenant_other saw tenant_demo's data source!"
    print(f"   [OK] '{tenant_other}' sees 0 data sources belonging to '{tenant_demo}'.")

    # 3. Resolve encrypted credentials and run Pushdown Profiling on customer_db
    print("\n3. Resolving encrypted credentials & running Pushdown Profiling on 'customer_db'...")
    src_type, resolved_creds = data_sources_service.get_credentials(source_id, tenant_id=tenant_demo)
    connector = ConnectorFactory.create(src_type, resolved_creds)
    tables = connector.fetch_tables()
    table_names = [t["table_name"] if isinstance(t, dict) else t for t in tables]
    print(f"   [OK] Discovered tables in customer_db: {table_names}")
    assert {"customers", "orders", "products", "transactions"}.issubset(set(table_names))

    stats = connector.compute_column_stats("orders", "discount_pct", "numeric")
    print(f"   [OK] Pushdown profile orders.discount_pct -> total_rows={stats.get('total_rows')}, max={stats.get('max_value')}")

    # 4. Seed active rules and execute Pushdown Audit via AuditService
    print("\n4. Seeding active rules and running Pushdown Audit on 'orders'...")
    with get_db_cursor(tenant_demo) as cur:
        cur.execute("DELETE FROM dq_rules WHERE table_name = 'orders';")
        cur.execute("DELETE FROM dq_violations WHERE table_name = 'orders';")
        cur.execute("DELETE FROM audit_runs WHERE table_name = 'orders';")
        cur.execute("""
            INSERT INTO dq_rules (table_name, column_name, rule_type, rule_config, severity, dq_type)
            VALUES
              ('orders', 'discount_pct', 'max_value', '{"max_value": 0.30}'::jsonb, 'CRITICAL', 'Accuracy'),
              ('orders', 'total_amount', 'min_value', '{"min_value": 0}'::jsonb, 'HIGH', 'Accuracy');
        """)

    report = audit_service.run_table_audit(
        source_type=src_type,
        credentials=resolved_creds,
        table_name="orders",
        data_source_id=source_id,
        tenant_id=tenant_demo,
    )
    print(
        f"   [OK] Audit Run #{report['audit_run_id']} completed in {report['execution_duration_ms']}ms: "
        f"{report['total_rules_evaluated']} rules evaluated, {report['total_violations_found']} violation(s) caught."
    )
    assert report["total_rules_evaluated"] == 2
    assert report["total_violations_found"] >= 3, "Expected discount_pct > 0.30 and negative total_amount violations!"

    # 5. Clean up test tenant artifacts
    print("\n5. Cleaning up 'tenant_demo' test artifacts...")
    with get_db_cursor(tenant_demo) as cur:
        cur.execute("DELETE FROM dq_rules WHERE table_name = 'orders';")
        cur.execute("DELETE FROM dq_violations WHERE table_name = 'orders';")
        cur.execute("DELETE FROM audit_runs WHERE table_name = 'orders';")
    data_sources_service.delete_data_source(source_id, tenant_id=tenant_demo)
    print("   [OK] Cleaned up test data.")

    # 6. Register customer_db under 'default' tenant if not already registered
    existing_default = data_sources_service.list_data_sources(tenant_id="default")
    if not any(s["connection_name"] == "Customer Production DB (Read-Only)" for s in existing_default):
        default_saved = data_sources_service.save_data_source(
            connection_name="Customer Production DB (Read-Only)",
            source_type="postgresql",
            credentials=creds,
            tenant_id="default",
        )
        print(f"   [OK] Registered 'Customer Production DB (Read-Only)' (ID={default_saved['id']}) for default tenant.")

    print("\n==================================================================")
    print("     ALL E2E CUSTOMER_DB + SAVED DATA SOURCE TESTS PASSED!        ")
    print("==================================================================")


if __name__ == "__main__":
    run_e2e_test()
