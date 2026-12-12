import re
import time
from abc import ABC, abstractmethod
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

class ReadOnlyViolationError(Exception):
    """Raised when an attempted SQL query violates strict read-only execution."""
    pass

class ConnectorError(Exception):
    """Base exception for data source connector failures."""
    pass

def validate_readonly_query(sql: str) -> None:
    """
    Strict security validator enforcing Zero Write / Zero Mutate on customer warehouses.
    Rejects any query containing modifying DDL, DML, or administrative commands.
    """
    clean_sql = re.sub(r"--.*?$", "", sql, flags=re.MULTILINE)
    clean_sql = re.sub(r"/\*.*?\*/", "", clean_sql, flags=re.DOTALL).strip()
    
    first_token = clean_sql.split()[0].upper() if clean_sql.split() else ""
    if first_token not in ("SELECT", "WITH", "EXPLAIN"):
        raise ReadOnlyViolationError(
            f"Prohibited query type '{first_token}'. Only SELECT and WITH queries are permitted."
        )

    prohibited_keywords = [
        r"\bINSERT\s+INTO\b",
        r"\bUPDATE\b",
        r"\bDELETE\s+FROM\b",
        r"\bDROP\s+(TABLE|VIEW|DATABASE|SCHEMA|PROCEDURE|FUNCTION|INDEX)\b",
        r"\bALTER\s+(TABLE|VIEW|DATABASE|SCHEMA|USER|ROLE)\b",
        r"\bTRUNCATE\b",
        r"\bCREATE\s+(TABLE|VIEW|DATABASE|SCHEMA|INDEX|PROCEDURE|FUNCTION)\b",
        r"\bGRANT\b",
        r"\bREVOKE\b",
        r"\bEXEC\b",
        r"\bEXECUTE\b",
        r"\bCALL\b",
        r"\bMERGE\s+INTO\b",
    ]
    
    for pattern in prohibited_keywords:
        if re.search(pattern, clean_sql, re.IGNORECASE):
            raise ReadOnlyViolationError(
                f"Prohibited operation detected matching pattern: {pattern}. Write operations are blocked."
            )

class BaseConnector(ABC):
    """
    Abstract Base Class for Enterprise Data Warehouse Connectors.
    Implements Pushdown Execution ensuring raw data never leaves customer perimeters.
    """
    def __init__(self, credentials: Dict[str, Any]):
        self.credentials = credentials
        self.source_type = "unknown"

    @contextmanager
    def open_session(self):
        """Optional session scope to reuse a single warehouse connection across batch queries."""
        yield self

    @abstractmethod
    def test_connection(self) -> Dict[str, Any]:
        """
        Tests connectivity and verifies read-only access.
        Returns: { 'success': bool, 'latency_ms': float, 'version': str, 'message': str }
        """
        pass

    @abstractmethod
    def fetch_tables(self, schema: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Fetches tables available in the connected database/schema.
        Returns: [ { 'table_name': str, 'schema': str, 'table_type': str, 'row_count_estimate': int } ]
        """
        pass

    @abstractmethod
    def fetch_columns(self, table_name: str, schema: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Fetches column metadata for a target table.
        Returns: [ { 'column_name': str, 'data_type': str, 'is_nullable': bool, 'ordinal_position': int } ]
        """
        pass

    @abstractmethod
    def fetch_sample(self, table_name: str, schema: Optional[str] = None, limit: int = 25) -> List[Dict[str, Any]]:
        """
        Fetches a small sample of rows for user inspection.
        Returns: List of row dictionaries.
        """
        pass

    @abstractmethod
    def compute_column_stats(self, table_name: str, column_name: str, data_type: str, schema: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes pushdown aggregation to profile column distributions without moving raw data.
        Returns: { 'total_rows': int, 'null_count': int, 'null_rate': float, 'distinct_count': int, ... }
        """
        pass

    @abstractmethod
    def execute_pushdown_assertion(self, table_name: str, column_name: str, rule_type: str, rule_config: Dict[str, Any], schema: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes pushdown SQL for a given DQ rule assertion.
        Returns: {
            'passed': bool,
            'violation_count': int,
            'total_rows': int,
            'violation_rate': float,
            'sample_violations': list,
            'executed_sql': str,
            'execution_time_ms': float
        }
        """
        pass

    def run_query(self, sql: str, params: Optional[Tuple] = None) -> Tuple[List[Dict[str, Any]], float]:
        """
        Enforces read-only validation and executes the query with timing.
        """
        validate_readonly_query(sql)
        start_time = time.perf_counter()
        results = self._execute_query(sql, params)
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return results, latency_ms

    @abstractmethod
    def _execute_query(self, sql: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]:
        """Internal driver-specific query executor returning a list of dicts."""
        pass

