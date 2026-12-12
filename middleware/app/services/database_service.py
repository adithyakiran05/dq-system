import re
import json
from typing import Optional
from app.db.connection import get_db_cursor, fetch_all_as_dicts

IDENTIFIER_REGEX = re.compile(r"^[a-zA-Z0-9_]+$")

class DatabaseService:
    @staticmethod
    def get_profiles_grouped(tenant_id: str = "default", data_source_id: Optional[int] = None) -> dict:
        with get_db_cursor(tenant_id) as cur:
            if data_source_id is not None:
                cur.execute(
                    "SELECT * FROM dq_profiles WHERE data_source_id = %s ORDER BY table_name, column_name",
                    (data_source_id,),
                )
            else:
                cur.execute("SELECT * FROM dq_profiles ORDER BY table_name, column_name")
            rows = fetch_all_as_dicts(cur)

            grouped = {}
            for row in rows:
                t_name = row.get("table_name")
                if t_name not in grouped:
                    grouped[t_name] = []
                grouped[t_name].append(row)
            return grouped

    @staticmethod
    def insert_record(table_name: str, payload: dict, tenant_id: str = "default") -> dict:
        if not table_name or not payload:
            raise ValueError("Table name and non-empty payload are required")

        columns = list(payload.keys())
        values = list(payload.values())

        # Security: strictly validate table and column names
        if not IDENTIFIER_REGEX.match(table_name):
            raise ValueError(f"Invalid table name identifier: '{table_name}'")

        for col in columns:
            if not IDENTIFIER_REGEX.match(col):
                raise ValueError(f"Invalid column name identifier: '{col}'")

        columns_str = ", ".join(columns)
        placeholders = ", ".join(["%s"] * len(values))
        sql = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders}) RETURNING *"

        with get_db_cursor(tenant_id) as cur:
            cur.execute(sql, tuple(values))
            columns_ret = [desc[0] for desc in cur.description]
            row = cur.fetchone()
            return dict(zip(columns_ret, row)) if row else {}

    @staticmethod
    def save_profile(stats: dict, tenant_id: Optional[str] = None, data_source_id: Optional[int] = None) -> None:
        """Atomically upserts pushdown column profile statistics into dq_profiles under tenant RLS."""
        table_name = stats.get("table_name")
        column_name = stats.get("column_name")
        if not table_name or not column_name:
            return

        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                """
                INSERT INTO dq_profiles (
                    data_source_id, table_name, column_name, data_type, total_rows,
                    null_count, null_rate, distinct_count, distinct_rate,
                    min_value, max_value, avg_value, stddev_value,
                    min_length, max_length, sample_values, profiled_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, CURRENT_TIMESTAMP)
                ON CONFLICT ON CONSTRAINT uq_dq_profiles_org_src_tbl_col
                DO UPDATE SET
                    data_type = EXCLUDED.data_type,
                    total_rows = EXCLUDED.total_rows,
                    null_count = EXCLUDED.null_count,
                    null_rate = EXCLUDED.null_rate,
                    distinct_count = EXCLUDED.distinct_count,
                    distinct_rate = EXCLUDED.distinct_rate,
                    min_value = EXCLUDED.min_value,
                    max_value = EXCLUDED.max_value,
                    avg_value = EXCLUDED.avg_value,
                    stddev_value = EXCLUDED.stddev_value,
                    min_length = EXCLUDED.min_length,
                    max_length = EXCLUDED.max_length,
                    sample_values = EXCLUDED.sample_values,
                    profiled_at = CURRENT_TIMESTAMP
                """,
                (
                    data_source_id,
                    table_name,
                    column_name,
                    stats.get("data_type"),
                    stats.get("total_rows"),
                    stats.get("null_count"),
                    stats.get("null_rate"),
                    stats.get("distinct_count"),
                    stats.get("distinct_rate"),
                    str(stats["min_value"])[:255] if stats.get("min_value") is not None else None,
                    str(stats["max_value"])[:255] if stats.get("max_value") is not None else None,
                    stats.get("avg_value"),
                    stats.get("stddev_value"),
                    stats.get("min_length"),
                    stats.get("max_length"),
                    json.dumps(stats.get("sample_values", []), default=str),
                ),
            )

    @staticmethod
    def cleanup_stale_profiles(data_source_id: Optional[int], active_tables: list[str], tenant_id: Optional[str] = None) -> None:
        """Removes stale profile rows for tables that no longer exist in the source."""
        if data_source_id is None or not active_tables:
            return
        placeholders = ", ".join(["%s"] * len(active_tables))
        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                f"DELETE FROM dq_profiles WHERE data_source_id = %s AND table_name NOT IN ({placeholders})",
                (data_source_id, *active_tables),
            )

database_service = DatabaseService()
