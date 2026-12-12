import time
from typing import Any, Dict, List, Optional, Tuple
from .base import BaseConnector, ConnectorError
from .transpiler import SQLDialectTranspiler

class DatabricksConnector(BaseConnector):
    """
    Databricks Lakehouse Connector supporting Pushdown execution.
    Uses official databricks-sql-connector via SQL Warehouse HTTP endpoints.
    """
    def __init__(self, credentials: Dict[str, Any]):
        super().__init__(credentials)
        self.source_type = "databricks"
        self.server_hostname = credentials.get("server_hostname", "")
        self.http_path = credentials.get("http_path", "")
        self.access_token = credentials.get("access_token", "")
        self.catalog = credentials.get("catalog", "hive_metastore")
        self.schema = credentials.get("schema", "default")

    def _get_driver(self):
        try:
            from databricks import sql
            return sql
        except ImportError:
            raise ConnectorError(
                "Databricks driver 'databricks-sql-connector' is not installed in the middleware environment. "
                "Please run: pip install databricks-sql-connector"
            )

    def _get_connection(self):
        dbsql = self._get_driver()
        try:
            return dbsql.connect(
                server_hostname=self.server_hostname,
                http_path=self.http_path,
                access_token=self.access_token,
                catalog=self.catalog,
                schema=self.schema
            )
        except Exception as e:
            raise ConnectorError(f"Failed to connect to Databricks: {str(e)}")

    def test_connection(self) -> Dict[str, Any]:
        start = time.perf_counter()
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("SELECT current_catalog(), current_schema(), current_version();")
            row = cur.fetchone()
            conn.close()
            latency = round((time.perf_counter() - start) * 1000, 2)
            version_str = f"Databricks (Catalog: {row[0]}, Schema: {row[1]})" if row else "Databricks Lakehouse"
            return {
                "success": True,
                "latency_ms": latency,
                "version": version_str,
                "message": f"Successfully connected to Databricks SQL Warehouse in {latency}ms."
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
        target_schema = schema or self.schema
        sql = f"SHOW TABLES IN `{self.catalog}`.`{target_schema}`"
        rows, _ = self.run_query(sql)
        return [
            {
                "table_name": r.get("tablename") or r.get("table_name"),
                "schema": target_schema,
                "table_type": "MANAGED" if not r.get("istemporary") else "TEMPORARY"
            }
            for r in rows
            if not str(r.get("tablename", "")).startswith("dq_")
        ]

    def fetch_columns(self, table_name: str, schema: Optional[str] = None) -> List[Dict[str, Any]]:
        target_schema = schema or self.schema
        sql = f"DESCRIBE TABLE `{self.catalog}`.`{target_schema}`.`{table_name}`"
        rows, _ = self.run_query(sql)
        cols = []
        for idx, r in enumerate(rows, start=1):
            col_name = r.get("col_name")
            data_type = r.get("data_type")
            if col_name and not col_name.startswith("#") and data_type:
                cols.append({
                    "column_name": col_name,
                    "data_type": data_type,
                    "is_nullable": True,
                    "ordinal_position": idx
                })
        return cols

    def fetch_sample(self, table_name: str, schema: Optional[str] = None, limit: int = 25) -> List[Dict[str, Any]]:
        target_schema = schema or self.schema
        sql = f"SELECT * FROM `{self.catalog}`.`{target_schema}`.`{table_name}` LIMIT {int(limit)}"
        rows, _ = self.run_query(sql)
        return rows

    def compute_column_stats(self, table_name: str, column_name: str, data_type: str, schema: Optional[str] = None) -> Dict[str, Any]:
        target_schema = schema or self.schema
        sql = SQLDialectTranspiler.build_profiling_query(table_name, column_name, data_type, self.source_type, target_schema)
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
        target_schema = schema or self.schema
        queries = SQLDialectTranspiler.build_pushdown_assertion_query(
            table_name, column_name, rule_type, rule_config, self.source_type, target_schema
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

