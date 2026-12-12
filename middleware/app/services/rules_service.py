import json
from typing import Optional
from app.db.connection import get_db_cursor, fetch_all_as_dicts, fetch_one_as_dict

class RulesService:
    @staticmethod
    def get_proposed_rules(tenant_id: Optional[str] = None) -> list[dict]:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("""
                SELECT * FROM dq_rules_proposed 
                WHERE status = 'proposed' 
                ORDER BY created_at DESC
            """)
            return fetch_all_as_dicts(cur)

    @staticmethod
    def approve_rule(rule_id: int, tenant_id: Optional[str] = None) -> bool:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("""
                INSERT INTO dq_rules (
                    data_source_id, table_name, column_name, rule_type, rule_config,
                    severity, confidence, generated_by, dq_type
                )
                SELECT 
                    data_source_id, table_name, column_name, rule_type, rule_config,
                    severity, confidence, generated_by, dq_type
                FROM dq_rules_proposed
                WHERE id = %s AND status = 'proposed'
            """, (rule_id,))

            cur.execute("UPDATE dq_rules_proposed SET status = 'approved' WHERE id = %s", (rule_id,))
            return True

    @staticmethod
    def approve_all_rules(rule_ids: list[int], tenant_id: Optional[str] = None) -> int:
        if not rule_ids:
            return 0

        with get_db_cursor(tenant_id) as cur:
            placeholders = ", ".join(["%s"] * len(rule_ids))
            cur.execute(f"""
                INSERT INTO dq_rules (
                    data_source_id, table_name, column_name, rule_type, rule_config,
                    severity, confidence, generated_by, dq_type
                )
                SELECT 
                    data_source_id, table_name, column_name, rule_type, rule_config,
                    severity, confidence, generated_by, dq_type
                FROM dq_rules_proposed
                WHERE id IN ({placeholders}) AND status = 'proposed'
            """, tuple(rule_ids))

            cur.execute(f"UPDATE dq_rules_proposed SET status = 'approved' WHERE id IN ({placeholders})", tuple(rule_ids))
            return len(rule_ids)

    @staticmethod
    def reject_rule(rule_id: int, tenant_id: Optional[str] = None) -> bool:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("UPDATE dq_rules_proposed SET status = 'rejected' WHERE id = %s", (rule_id,))
            return True

    @staticmethod
    def reject_all_rules(rule_ids: list[int], tenant_id: Optional[str] = None) -> int:
        if not rule_ids:
            return 0
        with get_db_cursor(tenant_id) as cur:
            placeholders = ", ".join(["%s"] * len(rule_ids))
            cur.execute(f"UPDATE dq_rules_proposed SET status = 'rejected' WHERE id IN ({placeholders})", tuple(rule_ids))
            return len(rule_ids)

    @staticmethod
    def update_rule(rule_id: int, rule_config: any, tenant_id: Optional[str] = None) -> bool:
        if isinstance(rule_config, dict):
            rule_config = json.dumps(rule_config)
            
        with get_db_cursor(tenant_id) as cur:
            cur.execute("UPDATE dq_rules_proposed SET rule_config = %s WHERE id = %s", (rule_config, rule_id))
            return True

    @staticmethod
    def get_summary(tenant_id: Optional[str] = None) -> dict:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("SELECT COUNT(*) as count FROM dq_rules")
            row = fetch_one_as_dict(cur)
            count = int(row.get("count", 0)) if row else 0
            return {"approvedCount": count}

    @staticmethod
    def get_history(tenant_id: Optional[str] = None) -> list[dict]:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("""
                SELECT 
                    DATE_TRUNC('minute', created_at) as generation_time,
                    generated_by,
                    COUNT(*) as total_generated,
                    SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) as approved_count,
                    SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) as rejected_count,
                    SUM(CASE WHEN status = 'proposed' THEN 1 ELSE 0 END) as pending_count,
                    STRING_AGG(DISTINCT table_name, ', ') as tables
                FROM dq_rules_proposed
                GROUP BY DATE_TRUNC('minute', created_at), generated_by
                ORDER BY generation_time DESC
            """)
            rows = fetch_all_as_dicts(cur)
            for r in rows:
                total = int(r.get("total_generated") or 0)
                app = int(r.get("approved_count") or 0)
                rej = int(r.get("rejected_count") or 0)
                pend = int(r.get("pending_count") or 0)
                r["approval_rate"] = round((app / total) * 100, 1) if total > 0 else 0.0
                r["rejection_rate"] = round((rej / total) * 100, 1) if total > 0 else 0.0
                r["pending_rate"] = round((pend / total) * 100, 1) if total > 0 else 0.0
            return rows

    @staticmethod
    def get_active_rules(tenant_id: Optional[str] = None) -> list[dict]:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("""
                SELECT r.id, r.data_source_id, ds.connection_name, r.table_name,
                       r.column_name, r.rule_type, r.rule_config, r.severity,
                       r.confidence, r.generated_by, r.dq_type, r.created_at
                FROM dq_rules r
                LEFT JOIN data_sources ds ON ds.id = r.data_source_id
                ORDER BY r.created_at DESC, r.id DESC
            """)
            return fetch_all_as_dicts(cur)

    @staticmethod
    def update_active_rule(
        rule_id: int,
        rule_config: any,
        severity: Optional[str] = None,
        tenant_id: Optional[str] = None,
    ) -> bool:
        if isinstance(rule_config, dict):
            rule_config = json.dumps(rule_config)
        with get_db_cursor(tenant_id) as cur:
            if severity:
                cur.execute(
                    "UPDATE dq_rules SET rule_config = %s::jsonb, severity = %s WHERE id = %s RETURNING id",
                    (rule_config, severity.upper(), rule_id),
                )
            else:
                cur.execute(
                    "UPDATE dq_rules SET rule_config = %s::jsonb WHERE id = %s RETURNING id",
                    (rule_config, rule_id),
                )
            return cur.fetchone() is not None

    @staticmethod
    def delete_active_rule(rule_id: int, tenant_id: Optional[str] = None) -> bool:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("DELETE FROM dq_rules WHERE id = %s RETURNING id", (rule_id,))
            return cur.fetchone() is not None

rules_service = RulesService()
