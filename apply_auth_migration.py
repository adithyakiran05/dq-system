import os
import pg8000
from dotenv import load_dotenv

load_dotenv("middleware/.env")


def run_auth_migration():
    print("--- Creating 'organizations' and 'users' tables in PostgreSQL RDS ---")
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
        CREATE TABLE IF NOT EXISTS organizations (
            id SERIAL PRIMARY KEY,
            tenant_id VARCHAR(64) UNIQUE NOT NULL,
            name VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            email VARCHAR(255) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            full_name VARCHAR(255),
            organization_id VARCHAR(64) NOT NULL REFERENCES organizations(tenant_id) ON DELETE CASCADE,
            role VARCHAR(32) DEFAULT 'admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_users_org_id ON users(organization_id);")

    # Seed 'default' organization so existing default-tenant data has a valid parent org
    cur.execute("""
        INSERT INTO organizations (tenant_id, name)
        VALUES ('default', 'Default Workspace')
        ON CONFLICT (tenant_id) DO NOTHING;
    """)

    # Grant application role access
    cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON organizations, users TO dq_app_user;")
    cur.execute("GRANT USAGE, SELECT ON SEQUENCE organizations_id_seq, users_id_seq TO dq_app_user;")

    conn.close()
    print("[OK] 'organizations' and 'users' tables ready and granted to 'dq_app_user'.")


if __name__ == "__main__":
    run_auth_migration()
