import time
from typing import Any, Dict, List, Optional, Tuple
from .base import BaseConnector, ConnectorError
from .transpiler import SQLDialectTranspiler

class MSSQLConnector(BaseConnector):
    """
    Microsoft SQL Server Connector supporting Pushdown execution.
    Supports either pymssql or pyodbc.
    """
    def __init__(self, credentials: Dict[str, Any]):
        super().__init__(credentials)
        self.source_type = "mssql"
        self.host = credentials.get("host", "localhost")
        self.port = int(credentials.get("port", 1433))
        self.database = credentials.get("database", "master")
        self.user = credentials.get("user", "sa")
        self.password = credentials.get("password", "")

    def _get_connection(self):
        # Try pymssql first (pure-ish and easier cross-platform)
        try:
            import pymssql
            return pymssql.connect(
                server=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                login_timeout=10,
                as_dict=True
            )
        except ImportError:
            pass

        # Try pyodbc fallback
        try:
            import pyodbc
            conn_str = (
                f"DRIVER={{ODBC Driver 18 for SQL Server}};"
                f"SERVER={self.host},{self.port};"
                f"DATABASE={self.database};"
                f"UID={self.user};"
                f"PWD={self.password};"
                "TrustServerCertificate=yes;"
            )
            return pyodbc.connect(conn_str, timeout=10)
        except ImportError:
            raise ConnectorError(
                "SQL Server driver ('pymssql' or 'pyodbc') is not installed in the middleware environment. "
                "Please run: pip install pymssql"
            )
        except Exception as e:
            raise ConnectorError(f"Failed to connect to Microsoft SQL Server: {str(e)}")

    def test_connection(self) -> Dict[str, Any]:
        start = time.perf_counter()
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("SELECT @@VERSION AS version;")
            row = cur.fetchone()
            conn.close()
            latency = round((time.perf_counter() - start) * 1000, 2)
            version_str = row.get("version") if isinstance(row, dict) else (row[0] if row else "SQL Server")
            return {
                "success": True,
                "latency_ms": latency,
                "version": version_str,
                "message": f"Successfully connected to Microsoft SQL Server in {latency}ms."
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
            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            if rows and isinstance(rows[0], dict):
                return rows
            return [dict(zip(columns, row)) for row in rows]
        finally:
            conn.close()

    def fetch_tables(self, schema: Optional[str] = "dbo") -> List[Dict[str, Any]]:
        target_schema = schema or "dbo"
        sql = """
        SELECT 
            TABLE_NAME AS table_name,
            TABLE_SCHEMA AS schema,
            TABLE_TYPE AS table_type
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = %s
          AND TABLE_TYPE = 'BASE TABLE'
          AND TABLE_NAME NOT LIKE 'dq_%'
        ORDER BY TABLE_NAME;
        """
        rows, _ = self.run_query(sql, (target_schema,))
        return rows

    def fetch_columns(self, table_name: str, schema: Optional[str] = "dbo") -> List[Dict[str, Any]]:
        target_schema = schema or "dbo"
        sql = """
        SELECT 
            COLUMN_NAME AS column_name,
            DATA_TYPE AS data_type,
            IS_NULLABLE AS is_nullable,
            ORDINAL_POSITION AS ordinal_position
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = %s AND TABLE_SCHEMA = %s
        ORDER BY ORDINAL_POSITION;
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

    def fetch_sample(self, table_name: str, schema: Optional[str] = "dbo", limit: int = 25) -> List[Dict[str, Any]]:
        tbl = SQLDialectTranspiler.qualify_table(table_name, schema, self.source_type)
        sql = f"SELECT TOP {int(limit)} * FROM {tbl}"
        rows, _ = self.run_query(sql)
        return rows

    def compute_column_stats(self, table_name: str, column_name: str, data_type: str, schema: Optional[str] = "dbo") -> Dict[str, Any]:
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

    def execute_pushdown_assertion(self, table_name: str, column_name: str, rule_type: str, rule_config: Dict[str, Any], schema: Optional[str] = "dbo") -> Dict[str, Any]:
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

