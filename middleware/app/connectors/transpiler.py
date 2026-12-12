import json
from typing import Any, Dict, List, Optional

class SQLDialectTranspiler:
    """
    Translates generic Data Quality rule assertions and profiling queries
    into dialect-specific Pushdown SQL for PostgreSQL, Oracle, SQL Server,
    Snowflake, and Databricks.
    """

    DIALECTS = ["postgres", "oracle", "mssql", "snowflake", "databricks"]

    @classmethod
    def quote_identifier(cls, name: str, dialect: str) -> str:
        """Applies dialect-specific identifier quoting."""
        d = dialect.lower()
        if d == "mssql":
            return f"[{name}]"
        elif d == "databricks":
            return f"`{name}`"
        elif d == "oracle":
            return f'"{name.upper()}"'
        else: # postgres, snowflake
            return f'"{name}"'

    @classmethod
    def qualify_table(cls, table_name: str, schema: Optional[str], dialect: str) -> str:
        """Returns fully qualified and quoted table name."""
        t = cls.quote_identifier(table_name, dialect)
        if schema:
            s = cls.quote_identifier(schema, dialect)
            return f"{s}.{t}"
        return t

    @classmethod
    def cast_to_text(cls, col_quoted: str, dialect: str) -> str:
        """Casts column to text string for length or format checking."""
        d = dialect.lower()
        if d == "postgres":
            return f"{col_quoted}::text"
        elif d == "oracle":
            return f"TO_CHAR({col_quoted})"
        elif d == "mssql":
            return f"CAST({col_quoted} AS VARCHAR(MAX))"
        elif d == "snowflake":
            return f"TO_VARCHAR({col_quoted})"
        elif d == "databricks":
            return f"CAST({col_quoted} AS STRING)"
        return f"CAST({col_quoted} AS VARCHAR)"

    @classmethod
    def string_length_func(cls, col_quoted: str, dialect: str) -> str:
        """Returns the length function for the dialect."""
        text_col = cls.cast_to_text(col_quoted, dialect)
        d = dialect.lower()
        if d == "mssql":
            return f"LEN({text_col})"
        return f"LENGTH({text_col})"

    @classmethod
    def build_violation_condition(
        cls, column_name: str, rule_type: str, rule_config: Dict[str, Any], dialect: str
    ) -> Optional[str]:
        """
        Builds the WHERE clause condition that flags VIOLATING records.
        """
        col = cls.quote_identifier(column_name, dialect)
        rt = rule_type.lower()
        d = dialect.lower()

        # 1. Nullness
        if rt in ("not_null", "null_values"):
            return f"{col} IS NULL"

        # 2. Value Range (Min / Max)
        if rt in ("min_value", "max_value", "min_max_value", "value_range"):
            min_val = rule_config.get("min_value", rule_config.get("min"))
            max_val = rule_config.get("max_value", rule_config.get("max"))
            conds = []
            if min_val is not None:
                conds.append(f"{col} < {min_val}")
            if max_val is not None:
                conds.append(f"{col} > {max_val}")
            return " OR ".join(conds) if conds else None

        # 3. String Length Range
        if "length" in rt:
            min_len = rule_config.get("min_length", rule_config.get("min"))
            max_len = rule_config.get("max_length", rule_config.get("max"))
            len_expr = cls.string_length_func(col, dialect)
            conds = []
            if min_len is not None:
                conds.append(f"{len_expr} < {min_len}")
            if max_len is not None:
                conds.append(f"{len_expr} > {max_len}")
            return " OR ".join(conds) if conds else None

        # 4. Accepted Values / Enumeration
        if rt in ("accepted_values", "enum_values", "allowed_values"):
            values = rule_config.get("values", rule_config.get("allowed_values", []))
            if not values:
                return None
            escaped = [f"'{str(v).replace('\'', '\'\'')}'" for v in values]
            val_list = ", ".join(escaped)
            text_col = cls.cast_to_text(col, dialect)
            return f"({text_col} NOT IN ({val_list}) AND {col} IS NOT NULL)"

        # 5. Regular Expression Match
        if rt in ("regex_match", "regex_pattern", "format_check"):
            regex = rule_config.get("regex", rule_config.get("pattern"))
            if not regex:
                return None
            escaped_regex = regex.replace("'", "''")
            text_col = cls.cast_to_text(col, dialect)

            if d == "postgres":
                return f"({text_col} !~ '{escaped_regex}' AND {col} IS NOT NULL)"
            elif d in ("oracle", "snowflake"):
                return f"(NOT REGEXP_LIKE({text_col}, '{escaped_regex}') AND {col} IS NOT NULL)"
            elif d == "databricks":
                return f"(NOT ({text_col} RLIKE '{escaped_regex}') AND {col} IS NOT NULL)"
            elif d == "mssql":
                # SQL Server doesn't support full regex natively without CLR; fallback to LIKE
                return f"({text_col} NOT LIKE '{escaped_regex}' AND {col} IS NOT NULL)"

        # 6. Freshness / Timeliness
        if rt in ("freshness", "timeliness", "max_days_old"):
            days = rule_config.get("max_days_old", rule_config.get("days", 30))
            if d == "postgres":
                return f"({col} < NOW() - INTERVAL '{days} days')"
            elif d == "oracle":
                return f"({col} < SYSDATE - {days})"
            elif d == "mssql":
                return f"({col} < DATEADD(day, -{days}, GETDATE()))"
            elif d == "snowflake":
                return f"({col} < DATEADD(day, -{days}, CURRENT_TIMESTAMP()))"
            elif d == "databricks":
                return f"({col} < DATE_SUB(CURRENT_TIMESTAMP(), {days}))"

        return None

    @classmethod
    def build_pushdown_assertion_query(
        cls,
        table_name: str,
        column_name: str,
        rule_type: str,
        rule_config: Dict[str, Any],
        dialect: str,
        schema: Optional[str] = None,
        sample_limit: int = 10
    ) -> Dict[str, str]:
        """
        Builds the complete query to count total rows, violation counts,
        and retrieve a small sample of offending values directly inside the warehouse.
        """
        qualified_table = cls.qualify_table(table_name, schema, dialect)
        col = cls.quote_identifier(column_name, dialect)
        rt = rule_type.lower()
        d = dialect.lower()

        # Handle uniqueness specially (group by count > 1)
        if "unique" in rt:
            count_sql = f"""
            SELECT COUNT(*) AS total_violations FROM (
                SELECT {col} FROM {qualified_table}
                WHERE {col} IS NOT NULL
                GROUP BY {col}
                HAVING COUNT(*) > 1
            ) dupes
            """.strip()

            if d == "mssql":
                sample_sql = f"""
                SELECT TOP {sample_limit} {col} AS offending_value, COUNT(*) AS occurrences
                FROM {qualified_table}
                WHERE {col} IS NOT NULL
                GROUP BY {col}
                HAVING COUNT(*) > 1
                ORDER BY occurrences DESC
                """.strip()
            elif d == "oracle":
                sample_sql = f"""
                SELECT {col} AS offending_value, COUNT(*) AS occurrences
                FROM {qualified_table}
                WHERE {col} IS NOT NULL
                GROUP BY {col}
                HAVING COUNT(*) > 1 AND ROWNUM <= {sample_limit}
                ORDER BY occurrences DESC
                """.strip()
            else:
                sample_sql = f"""
                SELECT {col} AS offending_value, COUNT(*) AS occurrences
                FROM {qualified_table}
                WHERE {col} IS NOT NULL
                GROUP BY {col}
                HAVING COUNT(*) > 1
                ORDER BY occurrences DESC
                LIMIT {sample_limit}
                """.strip()

            return {"count_sql": count_sql, "sample_sql": sample_sql}

        # For all other rules:
        condition = cls.build_violation_condition(column_name, rule_type, rule_config, dialect)
        if not condition:
            condition = "1=0" # no violations condition found

        count_sql = f"""
        SELECT 
            COUNT(*) AS total_rows,
            COUNT(CASE WHEN {condition} THEN 1 END) AS total_violations
        FROM {qualified_table}
        """.strip()

        if d == "mssql":
            sample_sql = f"""
            SELECT TOP {sample_limit} {col} AS offending_value
            FROM {qualified_table}
            WHERE {condition}
            """.strip()
        elif d == "oracle":
            sample_sql = f"""
            SELECT {col} AS offending_value
            FROM {qualified_table}
            WHERE {condition} AND ROWNUM <= {sample_limit}
            """.strip()
        else:
            sample_sql = f"""
            SELECT {col} AS offending_value
            FROM {qualified_table}
            WHERE {condition}
            LIMIT {sample_limit}
            """.strip()

        return {"count_sql": count_sql, "sample_sql": sample_sql}

    @classmethod
    def build_profiling_query(
        cls,
        table_name: str,
        column_name: str,
        data_type: str,
        dialect: str,
        schema: Optional[str] = None
    ) -> str:
        """
        Builds a single pushdown aggregation query to compute statistical profiles.
        """
        qualified_table = cls.qualify_table(table_name, schema, dialect)
        col = cls.quote_identifier(column_name, dialect)
        dt = data_type.lower()
        is_numeric = any(n in dt for n in ["int", "num", "dec", "float", "double", "real"])

        min_expr = f"MIN({col})"
        max_expr = f"MAX({col})"
        avg_expr = f"AVG({col})" if is_numeric else "NULL"
        stddev_expr = f"STDDEV({col})" if is_numeric else "NULL"
        len_func = cls.string_length_func(col, dialect)
        min_len_expr = f"MIN({len_func})"
        max_len_expr = f"MAX({len_func})"

        return f"""
        SELECT
            COUNT(*) AS total_rows,
            COUNT(CASE WHEN {col} IS NULL THEN 1 END) AS null_count,
            COUNT(DISTINCT {col}) AS distinct_count,
            {min_expr} AS min_value,
            {max_expr} AS max_value,
            {avg_expr} AS avg_value,
            {stddev_expr} AS stddev_value,
            {min_len_expr} AS min_length,
            {max_len_expr} AS max_length
        FROM {qualified_table}
        """.strip()

