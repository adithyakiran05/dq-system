import pg8000
import time
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple
from .base import BaseConnector, ConnectorError
from .transpiler import SQLDialectTranspiler

class PostgresConnector(BaseConnector):
    def __init__(self, credentials: Dict[str, Any]):
        super().__init__(credentials)
        self.source_type = "postgres"
        self.host = credentials.get("host", "localhost")
        self.port = int(credentials.get("port", 5432))
        self.database = credentials.get("database", "postgres")
        self.user = credentials.get("user", "postgres")
        self.password = credentials.get("password", "")
        self.ssl = credentials.get("ssl", True)
        self._persistent_conn = None

    @contextmanager
    def open_session(self):
        """Reuses a single PostgreSQL connection across multiple pushdown queries."""
        conn = self._get_connection()
        conn.autocommit = True
        self._persistent_conn = conn
        try:
            yield self
        finally:
            self._persistent_conn = None
            try:
                conn.close()
            except Exception:
                pass

    def _get_connection(self):
        try:
            return pg8000.connect(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                timeout=10
            )
        except Exception as e:
            raise ConnectorError(f"Failed to connect to PostgreSQL: {str(e)}")

    def test_connection(self) -> Dict[str, Any]:
        start = time.perf_counter()
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("SELECT version();")
            version_row = cur.fetchone()
            conn.close()
            latency = round((time.perf_counter() - start) * 1000, 2)
            return {
                "success": True,
                "latency_ms": latency,
                "version": version_row[0] if version_row else "PostgreSQL",
                "message": f"Successfully connected to PostgreSQL in {latency}ms."
            }
        except Exception as e:
            return {
                "success": False,
                "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                "version": None,
                "message": str(e)
            }

    def _execute_query(self, sql: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]:
        own_conn = self._persistent_conn is None
        conn = self._persistent_conn if not own_conn else self._get_connection()
        if own_conn:
            conn.autocommit = True
        cur = conn.cursor()
        try:
            cur.execute(sql, params or ())
            if cur.description is None:
                return []
            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return [dict(zip(columns, row)) for row in rows]
        finally:
            if own_conn:
                conn.close()

    def fetch_tables(self, schema: Optional[str] = "public") -> List[Dict[str, Any]]:
        target_schema = schema or "public"
        sql = """
        SELECT 
            table_name,
            table_schema AS schema,
            table_type
        FROM information_schema.tables
        WHERE table_schema = %s
          AND table_type = 'BASE TABLE'
          AND table_name NOT LIKE 'dq_%'
        ORDER BY table_name;
        """
        rows, _ = self.run_query(sql, (target_schema,))
        return rows

    def fetch_columns(self, table_name: str, schema: Optional[str] = "public") -> List[Dict[str, Any]]:
        target_schema = schema or "public"
        sql = """
        SELECT 
            column_name,
            data_type,
            is_nullable,
            ordinal_position
        FROM information_schema.columns
        WHERE table_name = %s AND table_schema = %s
        ORDER BY ordinal_position;
        """
        rows, _ = self.run_query(sql, (table_name, target_schema))
        return [
            {
                "column_name": r["column_name"],
                "data_type": r["data_type"],
                "is_nullable": r["is_nullable"] == "YES",
                "ordinal_position": r["ordinal_position"]
            }
            for r in rows
        ]

    def fetch_sample(self, table_name: str, schema: Optional[str] = "public", limit: int = 25) -> List[Dict[str, Any]]:
        tbl = SQLDialectTranspiler.qualify_table(table_name, schema, self.source_type)
        sql = f"SELECT * FROM {tbl} LIMIT {int(limit)}"
        rows, _ = self.run_query(sql)
        return rows

    def compute_column_stats(self, table_name: str, column_name: str, data_type: str, schema: Optional[str] = "public") -> Dict[str, Any]:
        sql = SQLDialectTranspiler.build_profiling_query(table_name, column_name, data_type, self.source_type, schema)
        rows, latency_ms = self.run_query(sql)
        if not rows:
            return {}
        stats = rows[0]
        total = stats.get("total_rows") or 0
        nulls = stats.get("null_count") or 0
        distinct = stats.get("distinct_count") or 0
        return {
            "table_name": table_name,
            "column_name": column_name,
            "data_type": data_type,
            **stats,
            "null_rate": round(nulls / total, 4) if total > 0 else 0.0,
            "distinct_rate": round(distinct / total, 4) if total > 0 else 0.0,
            "profiling_latency_ms": latency_ms
        }

    def execute_pushdown_assertion(self, table_name: str, column_name: str, rule_type: str, rule_config: Dict[str, Any], schema: Optional[str] = "public") -> Dict[str, Any]:
        queries = SQLDialectTranspiler.build_pushdown_assertion_query(
            table_name, column_name, rule_type, rule_config, self.source_type, schema
        )
        
        count_rows, latency_ms = self.run_query(queries["count_sql"])
        sample_rows, _ = self.run_query(queries["sample_sql"])

        total_violations = 0
        total_rows = None

        if count_rows:
            res = count_rows[0]
            total_violations = res.get("total_violations") or 0
            total_rows = res.get("total_rows")

        violation_rate = round(total_violations / total_rows, 4) if total_rows and total_rows > 0 else (1.0 if total_violations > 0 else 0.0)

        return {
            "passed": total_violations == 0,
            "violation_count": total_violations,
            "total_rows": total_rows,
            "violation_rate": violation_rate,
            "sample_violations": [s.get("offending_value") for s in sample_rows],
            "executed_sql": queries["count_sql"],
            "execution_time_ms": latency_ms
        }

