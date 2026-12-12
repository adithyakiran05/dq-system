from typing import Any, Dict, List
from .base import BaseConnector, ConnectorError
from .postgres import PostgresConnector
from .oracle import OracleConnector
from .mssql import MSSQLConnector
from .snowflake import SnowflakeConnector
from .databricks import DatabricksConnector

class ConnectorFactory:
    """
    Factory creating database connectors and publishing supported source specifications.
    """

    _CONNECTORS = {
        "postgres": PostgresConnector,
        "postgresql": PostgresConnector,
        "oracle": OracleConnector,
        "mssql": MSSQLConnector,
        "sqlserver": MSSQLConnector,
        "snowflake": SnowflakeConnector,
        "databricks": DatabricksConnector,
    }

    @classmethod
    def create(cls, source_type: str, credentials: Dict[str, Any]) -> BaseConnector:
        st = (source_type or "").lower().strip()
        connector_cls = cls._CONNECTORS.get(st)
        if not connector_cls:
            supported = ", ".join(sorted(set(cls._CONNECTORS.keys())))
            raise ConnectorError(f"Unsupported source type '{source_type}'. Supported: {supported}")
        return connector_cls(credentials)

    @classmethod
    def get_supported_sources(cls) -> List[Dict[str, Any]]:
        return [
            {
                "id": "postgres",
                "name": "PostgreSQL",
                "category": "Relational Database",
                "default_port": 5432,
                "driver": "pg8000 / psycopg",
                "description": "Amazon RDS, Aurora, Cloud SQL, or self-hosted PostgreSQL.",
                "fields": [
                    {"name": "host", "label": "Host / Endpoint", "type": "text", "required": True, "placeholder": "database.rds.amazonaws.com"},
                    {"name": "port", "label": "Port", "type": "number", "required": True, "default": 5432},
                    {"name": "database", "label": "Database Name", "type": "text", "required": True, "placeholder": "production_db"},
                    {"name": "user", "label": "Username", "type": "text", "required": True, "placeholder": "readonly_user"},
                    {"name": "password", "label": "Password", "type": "password", "required": True},
                    {"name": "ssl", "label": "Enable SSL", "type": "checkbox", "default": True}
                ]
            },
            {
                "id": "oracle",
                "name": "Oracle Database",
                "category": "Relational Database",
                "default_port": 1521,
                "driver": "python-oracledb (Thin Mode)",
                "description": "Oracle Database 12c, 19c, 21c, or Autonomous Database.",
                "fields": [
                    {"name": "host", "label": "Host / Endpoint", "type": "text", "required": True, "placeholder": "oracle.corp.local"},
                    {"name": "port", "label": "Port", "type": "number", "required": True, "default": 1521},
                    {"name": "service_name", "label": "Service Name / SID", "type": "text", "required": True, "placeholder": "ORCLPDB1"},
                    {"name": "user", "label": "Username", "type": "text", "required": True, "placeholder": "C##READONLY_USER"},
                    {"name": "password", "label": "Password", "type": "password", "required": True}
                ]
            },
            {
                "id": "mssql",
                "name": "Microsoft SQL Server",
                "category": "Relational Database",
                "default_port": 1433,
                "driver": "pymssql / pyodbc",
                "description": "Azure SQL Database, Amazon RDS for SQL Server, or on-premises MSSQL.",
                "fields": [
                    {"name": "host", "label": "Server / Host", "type": "text", "required": True, "placeholder": "sqlserver.database.windows.net"},
                    {"name": "port", "label": "Port", "type": "number", "required": True, "default": 1433},
                    {"name": "database", "label": "Database Name", "type": "text", "required": True, "placeholder": "analytics_db"},
                    {"name": "user", "label": "Username", "type": "text", "required": True, "placeholder": "sql_reader"},
                    {"name": "password", "label": "Password", "type": "password", "required": True}
                ]
            },
            {
                "id": "snowflake",
                "name": "Snowflake Data Cloud",
                "category": "Cloud Data Warehouse",
                "driver": "snowflake-connector-python",
                "description": "Snowflake on AWS, Azure, or GCP with virtual warehouse compute.",
                "fields": [
                    {"name": "account", "label": "Account Identifier", "type": "text", "required": True, "placeholder": "xy12345.us-east-1"},
                    {"name": "warehouse", "label": "Warehouse", "type": "text", "required": True, "placeholder": "COMPUTE_WH"},
                    {"name": "database", "label": "Database", "type": "text", "required": True, "placeholder": "ANALYTICS_PROD"},
                    {"name": "schema", "label": "Schema", "type": "text", "required": False, "placeholder": "PUBLIC", "default": "PUBLIC"},
                    {"name": "user", "label": "Username", "type": "text", "required": True, "placeholder": "dq_service_user"},
                    {"name": "password", "label": "Password", "type": "password", "required": True},
                    {"name": "role", "label": "Role (Optional)", "type": "text", "required": False, "placeholder": "READONLY_ROLE"}
                ]
            },
            {
                "id": "databricks",
                "name": "Databricks Lakehouse",
                "category": "Lakehouse / Spark",
                "driver": "databricks-sql-connector",
                "description": "Databricks Unity Catalog or Hive Metastore via SQL Warehouse.",
                "fields": [
                    {"name": "server_hostname", "label": "Server Hostname", "type": "text", "required": True, "placeholder": "dbc-12345678-abcd.cloud.databricks.com"},
                    {"name": "http_path", "label": "HTTP Path", "type": "text", "required": True, "placeholder": "/sql/1.0/warehouses/abcdef123456"},
                    {"name": "access_token", "label": "Personal Access Token (PAT)", "type": "password", "required": True},
                    {"name": "catalog", "label": "Catalog", "type": "text", "required": False, "placeholder": "main", "default": "hive_metastore"},
                    {"name": "schema", "label": "Schema / Database", "type": "text", "required": False, "placeholder": "default", "default": "default"}
                ]
            }
        ]

