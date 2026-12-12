import os
import pg8000
from dotenv import load_dotenv

load_dotenv("middleware/.env")


def run_upgrade():
    print("--- Upgrading dq_profiles (Unique Constraint) & audit_runs (total_rows_checked) ---")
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

    # 1. Drop legacy single-tenant unique_table_col constraint if present
    cur.execute("ALTER TABLE dq_profiles DROP CONSTRAINT IF EXISTS unique_table_col;")
    print("   [OK] Dropped legacy single-tenant constraint unique_table_col (if present)")

    # 2. Deduplicate dq_profiles keeping latest id
    cur.execute("""
        DELETE FROM dq_profiles a
        USING dq_profiles b
        WHERE a.id < b.id
          AND a.organization_id = b.organization_id
          AND (a.data_source_id IS NOT DISTINCT FROM b.data_source_id)
          AND a.table_name = b.table_name
          AND a.column_name = b.column_name;
    """)
    print("   [OK] Deduplicated any existing dq_profiles rows")

    # 2. Add UNIQUE NULLS NOT DISTINCT constraint
    cur.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'uq_dq_profiles_org_src_tbl_col'
            ) THEN
                ALTER TABLE dq_profiles
                ADD CONSTRAINT uq_dq_profiles_org_src_tbl_col
                UNIQUE NULLS NOT DISTINCT (organization_id, data_source_id, table_name, column_name);
            END IF;
        END
        $$;
    """)
    print("   [OK] Added UNIQUE NULLS NOT DISTINCT constraint on dq_profiles")

    # 3. Add total_rows_checked to audit_runs
    cur.execute("""
        ALTER TABLE audit_runs
        ADD COLUMN IF NOT EXISTS total_rows_checked INTEGER DEFAULT 0;
    """)
    print("   [OK] Added total_rows_checked column to audit_runs")

    conn.close()
    print("SUCCESS: Schema upgrade complete!")


if __name__ == "__main__":
    run_upgrade()
