import os
import pg8000
from dotenv import load_dotenv

load_dotenv("middleware/.env")


def run_migration():
    print("--- Creating RLS-Protected 'alert_channels' and 'audit_schedules' tables ---")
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

    cur.execute("""
        CREATE TABLE IF NOT EXISTS alert_channels (
            id SERIAL PRIMARY KEY,
            organization_id VARCHAR(64) NOT NULL DEFAULT COALESCE(NULLIF(current_setting('app.current_tenant_id', true), ''), 'default'),
            channel_name VARCHAR(255) NOT NULL,
            channel_type VARCHAR(32) NOT NULL DEFAULT 'slack',
            target VARCHAR(1024) NOT NULL,
            min_severity VARCHAR(32) DEFAULT 'HIGH',
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_schedules (
            id SERIAL PRIMARY KEY,
            organization_id VARCHAR(64) NOT NULL DEFAULT COALESCE(NULLIF(current_setting('app.current_tenant_id', true), ''), 'default'),
            data_source_id INTEGER NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
            table_name VARCHAR(255) NOT NULL,
            frequency VARCHAR(32) NOT NULL DEFAULT 'daily',
            is_active BOOLEAN DEFAULT TRUE,
            last_run_at TIMESTAMP,
            next_run_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    for table in ["alert_channels", "audit_schedules"]:
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_org_id ON {table}(organization_id);")
        cur.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        cur.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        policy = f"tenant_isolation_{table}"
        cur.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")
        cur.execute(f"""
            CREATE POLICY {policy} ON {table}
            FOR ALL
            USING (organization_id = NULLIF(current_setting('app.current_tenant_id', true), ''))
            WITH CHECK (organization_id = NULLIF(current_setting('app.current_tenant_id', true), ''));
        """)
        print(f"  [OK] RLS enabled and policy active on '{table}'")

    cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON alert_channels, audit_schedules TO dq_app_user;")
    cur.execute("GRANT USAGE, SELECT ON SEQUENCE alert_channels_id_seq, audit_schedules_id_seq TO dq_app_user;")
    conn.close()
    print("SUCCESS: alert_channels & audit_schedules ready!")


if __name__ == "__main__":
    run_migration()
