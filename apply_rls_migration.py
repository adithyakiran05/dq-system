import os
import pg8000
from dotenv import load_dotenv

load_dotenv("middleware/.env")

def get_connection():
    return pg8000.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        timeout=10
    )

def run_migration():
    print("--- Connecting to PostgreSQL RDS to Apply Multi-Tenancy & RLS ---")
    conn = get_connection()
    conn.autocommit = True
    cur = conn.cursor()

    # 1. Ensure basic DQ tables exist first
    print("1. Verifying / Creating core DQ metadata tables...")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dq_profiles (
            id SERIAL PRIMARY KEY,
            table_name VARCHAR(255),
            column_name VARCHAR(255),
            data_type VARCHAR(100),
            total_rows INTEGER,
            null_count INTEGER,
            null_rate DECIMAL,
            distinct_count INTEGER,
            distinct_rate DECIMAL,
            min_value VARCHAR(255),
            max_value VARCHAR(255),
            avg_value DECIMAL,
            stddev_value DECIMAL,
            min_length INTEGER,
            max_length INTEGER,
            sample_values JSONB,
            profiled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dq_custom_configs (
            id SERIAL PRIMARY KEY,
            config_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dq_rules_proposed (
            id SERIAL PRIMARY KEY,
            table_name VARCHAR(255),
            column_name VARCHAR(255),
            rule_type VARCHAR(100),
            rule_config JSONB,
            severity VARCHAR(50),
            confidence DECIMAL,
            generated_by VARCHAR(255),
            dq_type VARCHAR(100),
            status VARCHAR(50) DEFAULT 'proposed',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dq_rules (
            id SERIAL PRIMARY KEY,
            table_name VARCHAR(255) NOT NULL,
            column_name VARCHAR(255) NOT NULL,
            rule_type VARCHAR(100) NOT NULL,
            rule_config JSONB,
            severity VARCHAR(50),
            confidence DECIMAL,
            generated_by VARCHAR(255),
            dq_type VARCHAR(100),
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dq_violations (
            id SERIAL PRIMARY KEY,
            table_name VARCHAR(255) NOT NULL,
            column_name VARCHAR(255) NOT NULL,
            rule_type VARCHAR(100) NOT NULL,
            offending_value TEXT,
            violation_details JSONB,
            detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            dq_type VARCHAR(100)
        );
    """)

    # 2. Add organization_id column to existing tables
    print("2. Adding organization_id column and indices...")
    target_tables = [
        "dq_profiles",
        "dq_custom_configs",
        "dq_rules_proposed",
        "dq_rules",
        "dq_violations"
    ]
    for table in target_tables:
        cur.execute(f"""
            ALTER TABLE {table} 
            ADD COLUMN IF NOT EXISTS organization_id VARCHAR(64) DEFAULT 'default';
        """)
        cur.execute(f"""
            CREATE INDEX IF NOT EXISTS idx_{table}_org_id ON {table}(organization_id);
        """)

    # 3. Create data_sources & audit_runs tables
    print("3. Creating data_sources & audit_runs tables...")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS data_sources (
            id SERIAL PRIMARY KEY,
            organization_id VARCHAR(64) NOT NULL DEFAULT 'default',
            connection_name VARCHAR(255) NOT NULL,
            source_type VARCHAR(50) NOT NULL,
            secrets_manager_arn VARCHAR(512),
            connection_metadata JSONB DEFAULT '{}',
            status VARCHAR(50) DEFAULT 'ACTIVE',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_data_sources_org_id ON data_sources(organization_id);")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_runs (
            id SERIAL PRIMARY KEY,
            organization_id VARCHAR(64) NOT NULL DEFAULT 'default',
            data_source_id INTEGER REFERENCES data_sources(id) ON DELETE CASCADE,
            table_name VARCHAR(255),
            total_rules_evaluated INTEGER DEFAULT 0,
            total_violations_found INTEGER DEFAULT 0,
            execution_duration_ms NUMERIC,
            status VARCHAR(50) DEFAULT 'COMPLETED',
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_audit_runs_org_id ON audit_runs(organization_id);")

    # 4. Enable Row-Level Security (RLS) and define policies
    print("4. Enabling Row-Level Security (RLS) across all metadata tables...")
    rls_tables = target_tables + ["data_sources", "audit_runs"]

    for table in rls_tables:
        # Enable RLS
        cur.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        # Enforce RLS even for table owners / superusers during session
        cur.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")

        # Drop existing policy if present, then recreate
        policy_name = f"tenant_isolation_{table}"
        cur.execute(f"DROP POLICY IF EXISTS {policy_name} ON {table};")
        cur.execute(f"""
            CREATE POLICY {policy_name} ON {table}
            FOR ALL
            USING (
                organization_id = NULLIF(current_setting('app.current_tenant_id', true), '')
            )
            WITH CHECK (
                organization_id = NULLIF(current_setting('app.current_tenant_id', true), '')
            );
        """)
        print(f"  [OK] RLS enabled and policy active on '{table}'")

    conn.close()
    print("\nSUCCESS: Multi-Tenancy & Row-Level Security migration applied cleanly to PostgreSQL RDS!")

if __name__ == "__main__":
    run_migration()

