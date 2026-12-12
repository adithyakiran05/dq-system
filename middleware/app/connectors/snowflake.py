import time
from typing import Any, Dict, List, Optional, Tuple
from .base import BaseConnector, ConnectorError
from .transpiler import SQLDialectTranspiler

class SnowflakeConnector(BaseConnector):
    """
    Snowflake Data Cloud Connector supporting Pushdown execution.
    Uses official snowflake-connector-python.
    """
    def __init__(self, credentials: Dict[str, Any]):
        super().__init__(credentials)
        self.source_type = "snowflake"
        self.account = credentials.get("account", "")
        self.user = credentials.get("user", "")
        self.password = credentials.get("password", "")
        self.warehouse = credentials.get("warehouse", "COMPUTE_WH")
        self.database = credentials.get("database", "")
        self.schema = credentials.get("schema", "PUBLIC")
        self.role = credentials.get("role")

    def _get_driver(self):
        try:
            import snowflake.connector
            return snowflake.connector
        except ImportError:
            raise ConnectorError(
                "Snowflake driver 'snowflake-connector-python' is not installed in the middleware environment. "
                "Please run: pip install snowflake-connector-python"
            )

    def _get_connection(self):
        sf = self._get_driver()
        try:
            conn_params = {
                "account": self.account,
                "user": self.user,
                "password": self.password,
                "warehouse": self.warehouse,
                "database": self.database,
                "schema": self.schema,
                "login_timeout": 15
            }
            if self.role:
                conn_params["role"] = self.role
            return sf.connect(**conn_params)
        except Exception as e:
            raise ConnectorError(f"Failed to connect to Snowflake: {str(e)}")

    def test_connection(self) -> Dict[str, Any]:
        start = time.perf_counter()
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("SELECT CURRENT_VERSION(), CURRENT_WAREHOUSE(), CURRENT_DATABASE();")
            row = cur.fetchone()
            conn.close()
            latency = round((time.perf_counter() - start) * 1000, 2)
            version_str = f"Snowflake {row[0]} (WH: {row[1]}, DB: {row[2]})" if row else "Snowflake"
            return {
                "success": True,
                "latency_ms": latency,
                "version": version_str,
                "message": f"Successfully connected to Snowflake in {latency}ms."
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
        target_schema = (schema or self.schema).upper()
        sql = f"""
        SELECT TABLE_NAME, TABLE_SCHEMA AS SCHEMA, TABLE_TYPE
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = '{target_schema}'
          AND TABLE_TYPE = 'BASE TABLE'
          AND TABLE_NAME NOT LIKE 'DQ_%'
        ORDER BY TABLE_NAME
        """
        rows, _ = self.run_query(sql)
        return rows

    def fetch_columns(self, table_name: str, schema: Optional[str] = None) -> List[Dict[str, Any]]:
        target_schema = (schema or self.schema).upper()
        target_table = table_name.upper()
        sql = f"""
        SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, ORDINAL_POSITION
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = '{target_schema}' AND TABLE_NAME = '{target_table}'
        ORDER BY ORDINAL_POSITION
        """
        rows, _ = self.run_query(sql)
        return [
            {
                "column_name": r["column_name"].lower(),
                "data_type": r["data_type"].lower(),
                "is_nullable": r["is_nullable"] == "YES",
                "ordinal_position": r["ordinal_position"]
            }
            for r in rows
        ]

    def fetch_sample(self, table_name: str, schema: Optional[str] = None, limit: int = 25) -> List[Dict[str, Any]]:
        tbl = SQLDialectTranspiler.qualify_table(table_name, schema or self.schema, self.source_type)
        sql = f"SELECT * FROM {tbl} LIMIT {int(limit)}"
        rows, _ = self.run_query(sql)
        return rows

    def compute_column_stats(self, table_name: str, column_name: str, data_type: str, schema: Optional[str] = None) -> Dict[str, Any]:
        sql = SQLDialectTranspiler.build_profiling_query(table_name, column_name, data_type, self.source_type, schema or self.schema)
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
            table_name, column_name, rule_type, rule_config, self.source_type, schema or self.schema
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

