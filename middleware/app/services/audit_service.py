import time
import json
import logging
from typing import Optional, Any
from app.db.connection import get_db_cursor, fetch_all_as_dicts, fetch_one_as_dict
from app.connectors import ConnectorFactory, ConnectorError, ReadOnlyViolationError

logger = logging.getLogger("middleware.services.audit")

class AuditService:
    @staticmethod
    def run_table_audit(
        source_type: str,
        credentials: dict[str, Any],
        table_name: str,
        schema_name: Optional[str] = None,
        data_source_id: Optional[int] = None,
        tenant_id: Optional[str] = None
    ) -> dict[str, Any]:
        """
        Executes an automated pushdown audit for a table:
        1. Loads active DQ rules from PostgreSQL RDS scoped to the tenant.
        2. Instantiates target warehouse connector.
        3. Executes pushdown assertions natively inside the customer's warehouse.
        4. Logs anomalies into dq_violations and writes an audit_runs summary record.
        """
        start_time = time.time()
        logger.info(f"Starting pushdown audit on table '{table_name}' ({source_type}) for tenant '{tenant_id or 'context'}'...")

        # 1. Fetch active rules for this table (and data_source_id if specified) from RDS
        with get_db_cursor(tenant_id) as cur:
            if data_source_id is not None:
                cur.execute("""
                    SELECT id, data_source_id, table_name, column_name, rule_type, rule_config, severity, dq_type
                    FROM dq_rules
                    WHERE table_name = %s AND (data_source_id = %s OR data_source_id IS NULL)
                    ORDER BY id ASC
                """, (table_name, data_source_id))
            else:
                cur.execute("""
                    SELECT id, data_source_id, table_name, column_name, rule_type, rule_config, severity, dq_type
                    FROM dq_rules
                    WHERE table_name = %s
                    ORDER BY id ASC
                """, (table_name,))
            rules = fetch_all_as_dicts(cur)

        if not rules:
            logger.info(f"No active rules found for table '{table_name}'. Skipping assertion execution.")
            return {
                "table_name": table_name,
                "status": "COMPLETED",
                "total_rules_evaluated": 0,
                "total_violations_found": 0,
                "execution_duration_ms": round((time.time() - start_time) * 1000, 2),
                "rule_results": [],
                "message": f"No active rules configured for table '{table_name}'."
            }

        # 2. Connect to customer's target data warehouse
        connector = ConnectorFactory.create(source_type, credentials)

        total_violations = 0
        rule_results = []
        violations_to_insert = []

        # 3. Execute pushdown assertions over a single reused warehouse session
        with connector.open_session():
            for rule in rules:
                rule_id = rule["id"]
                col_name = rule["column_name"]
                r_type = rule["rule_type"]
                r_config = rule.get("rule_config") or {}
                if isinstance(r_config, str):
                    try:
                        r_config = json.loads(r_config)
                    except Exception:
                        r_config = {}

                severity = rule.get("severity", "MEDIUM")
                dq_type = rule.get("dq_type", "General")

                try:
                    assert_res = connector.execute_pushdown_assertion(
                        table_name=table_name,
                        column_name=col_name,
                        rule_type=r_type,
                        rule_config=r_config,
                        schema=schema_name
                    )
                    
                    v_count = assert_res.get("violation_count", 0)
                    passed = assert_res.get("passed", True)
                    sample_violators = assert_res.get("sample_violations", [])

                    if v_count > 0:
                        total_violations += v_count
                        sample_offending = str(sample_violators[0]) if sample_violators else None
                        violations_to_insert.append((
                            data_source_id,
                            table_name,
                            col_name,
                            r_type,
                            sample_offending,
                            json.dumps({
                                "rule_id": rule_id,
                                "severity": severity,
                                "violation_count": v_count,
                                "sample_violations": sample_violators[:5],
                                "rule_config": r_config
                            }, default=str),
                            dq_type
                        ))

                    rule_results.append({
                        "rule_id": rule_id,
                        "column_name": col_name,
                        "rule_type": r_type,
                        "severity": severity,
                        "dq_type": dq_type,
                        "passed": passed,
                        "violation_count": v_count,
                        "sample_violations": sample_violators
                    })

                except Exception as e:
                    logger.error(f"Error asserting rule {rule_id} on {table_name}.{col_name}: {e}")
                    rule_results.append({
                        "rule_id": rule_id,
                        "column_name": col_name,
                        "rule_type": r_type,
                        "passed": False,
                        "error": str(e),
                        "violation_count": 0
                    })

        duration_ms = round((time.time() - start_time) * 1000, 2)

        # 4. Persist violations and audit run summary into RDS under RLS
        audit_run_id = None
        with get_db_cursor(tenant_id) as cur:
            # Insert violations
            if violations_to_insert:
                for v in violations_to_insert:
                    cur.execute("""
                        INSERT INTO dq_violations (
                            data_source_id, table_name, column_name, rule_type,
                            offending_value, violation_details, dq_type
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, v)

            # Record audit run
            cur.execute("""
                INSERT INTO audit_runs (
                    data_source_id, table_name, total_rules_evaluated,
                    total_violations_found, execution_duration_ms, status
                )
                VALUES (%s, %s, %s, %s, %s, 'COMPLETED')
                RETURNING id
            """, (data_source_id, table_name, len(rules), total_violations, duration_ms))
            row = cur.fetchone()
            audit_run_id = row[0] if row else None

        logger.info(
            f"Audit completed for '{table_name}': {len(rules)} evaluated, "
            f"{total_violations} violation(s) in {duration_ms}ms (Run ID: {audit_run_id})."
        )

        report = {
            "audit_run_id": audit_run_id,
            "table_name": table_name,
            "status": "COMPLETED",
            "total_rules_evaluated": len(rules),
            "total_violations_found": total_violations,
            "execution_duration_ms": duration_ms,
            "rule_results": rule_results,
            "alerts_dispatched": 0,
        }

        if total_violations > 0:
            try:
                from app.services.alerts_service import alerts_service
                report["alerts_dispatched"] = alerts_service.dispatch_alerts(tenant_id, report)
            except Exception as alert_err:
                logger.warning(f"Alert dispatch notice: {alert_err}")

        return report

    @staticmethod
    def get_audit_history(limit: int = 20, tenant_id: Optional[str] = None) -> list[dict]:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("""
                SELECT 
                    id, data_source_id, table_name, total_rules_evaluated,
                    total_violations_found, execution_duration_ms, status,
                    started_at, completed_at
                FROM audit_runs
                ORDER BY started_at DESC
                LIMIT %s
            """, (limit,))
            return fetch_all_as_dicts(cur)

    @staticmethod
    def get_violations(
        table_name: Optional[str] = None,
        limit: int = 100,
        tenant_id: Optional[str] = None
    ) -> list[dict]:
        with get_db_cursor(tenant_id) as cur:
            if table_name:
                cur.execute("""
                    SELECT id, table_name, column_name, rule_type,
                           offending_value, violation_details, detected_at, dq_type
                    FROM dq_violations
                    WHERE table_name = %s
                    ORDER BY detected_at DESC
                    LIMIT %s
                """, (table_name, limit))
            else:
                cur.execute("""
                    SELECT id, table_name, column_name, rule_type,
                           offending_value, violation_details, detected_at, dq_type
                    FROM dq_violations
                    ORDER BY detected_at DESC
                    LIMIT %s
                """, (limit,))
            return fetch_all_as_dicts(cur)

audit_service = AuditService()
