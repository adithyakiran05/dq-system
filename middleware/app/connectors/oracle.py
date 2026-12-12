import time
from typing import Any, Dict, List, Optional, Tuple
from .base import BaseConnector, ConnectorError
from .transpiler import SQLDialectTranspiler

class OracleConnector(BaseConnector):
    """
    Oracle Database Connector supporting Pushdown execution.
    Uses official python-oracledb in thin mode (requires no Oracle Client binaries).
    """
    def __init__(self, credentials: Dict[str, Any]):
        super().__init__(credentials)
        self.source_type = "oracle"
        self.host = credentials.get("host", "localhost")
        self.port = int(credentials.get("port", 1521))
        self.service_name = credentials.get("service_name") or credentials.get("database") or "ORCL"
        self.user = credentials.get("user", "")
        self.password = credentials.get("password", "")

    def _get_driver(self):
        try:
            import oracledb
            return oracledb
        except ImportError:
            raise ConnectorError(
                "Oracle driver 'oracledb' is not installed in the middleware environment. "
                "Please run: pip install oracledb"
            )

    def _get_connection(self):
        oracledb = self._get_driver()
        try:
            dsn = f"{self.host}:{self.port}/{self.service_name}"
            return oracledb.connect(
                user=self.user,
                password=self.password,
                dsn=dsn,
                tcp_connect_timeout=10.0
            )
        except Exception as e:
            raise ConnectorError(f"Failed to connect to Oracle Database: {str(e)}")

    def test_connection(self) -> Dict[str, Any]:
        start = time.perf_counter()
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("SELECT banner FROM v$version WHERE ROWNUM = 1")
            version_row = cur.fetchone()
            conn.close()
            latency = round((time.perf_counter() - start) * 1000, 2)
            return {
                "success": True,
                "latency_ms": latency,
                "version": version_row[0] if version_row else "Oracle Database",
                "message": f"Successfully connected to Oracle Database in {latency}ms."
            }
        except Exception as e:
            return {
                "success": False,
                "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                "version": None,
                "message": str(e)
            }

    def _execute_query(self, sql: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        cur = conn.cursor()
        try:
            cur.execute(sql, params or ())
            if cur.description is None:
                conn.close()
                return []
            columns = [desc[0].lower() for desc in cur.description]
            rows = cur.fetchall()
            return [dict(zip(columns, row)) for row in rows]
        finally:
            conn.close()

    def fetch_tables(self, schema: Optional[str] = None) -> List[Dict[str, Any]]:
        target_schema = (schema or self.user).upper()
        sql = """
        SELECT table_name, owner AS schema, 'TABLE' AS table_type
        FROM all_tables
        WHERE owner = :1
          AND table_name NOT LIKE 'DQ_%'
        ORDER BY table_name
        """
        rows, _ = self.run_query(sql, (target_schema,))
        return rows

    def fetch_columns(self, table_name: str, schema: Optional[str] = None) -> List[Dict[str, Any]]:
        target_schema = (schema or self.user).upper()
        target_table = table_name.upper()
        sql = """
        SELECT column_name, data_type, nullable AS is_nullable, column_id AS ordinal_position
        FROM all_tab_columns
        WHERE owner = :1 AND table_name = :2
        ORDER BY column_id
        """
        rows, _ = self.run_query(sql, (target_schema, target_table))
        return [
            {
                "column_name": r["column_name"].lower(),
                "data_type": r["data_type"].lower(),
                "is_nullable": r["is_nullable"] == "Y",
                "ordinal_position": r["ordinal_position"]
            }
            for r in rows
        ]

    def fetch_sample(self, table_name: str, schema: Optional[str] = None, limit: int = 25) -> List[Dict[str, Any]]:
        tbl = SQLDialectTranspiler.qualify_table(table_name, schema, self.source_type)
        sql = f"SELECT * FROM {tbl} WHERE ROWNUM <= {int(limit)}"
        rows, _ = self.run_query(sql)
        return rows

    def compute_column_stats(self, table_name: str, column_name: str, data_type: str, schema: Optional[str] = None) -> Dict[str, Any]:
        sql = SQLDialectTranspiler.build_profiling_query(table_name, column_name, data_type, self.source_type, schema)
        rows, latency_ms = self.run_query(sql)
        if not rows:
            return {}
        stats = rows[0]
        total = stats.get("total_rows") or 0
        nulls = stats.get("null_count") or 0
        distinct = stats.get("distinct_count") or 0
        return {
            **stats,
            "null_rate": round(nulls / total, 4) if total > 0 else 0.0,
            "distinct_rate": round(distinct / total, 4) if total > 0 else 0.0,
            "profiling_latency_ms": latency_ms
        }

    def execute_pushdown_assertion(self, table_name: str, column_name: str, rule_type: str, rule_config: Dict[str, Any], schema: Optional[str] = None) -> Dict[str, Any]:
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

