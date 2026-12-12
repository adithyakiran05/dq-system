import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Any
import httpx
from app.db.connection import get_db_cursor, fetch_all_as_dicts, fetch_one_as_dict

logger = logging.getLogger("middleware.services.alerts")

SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
FREQ_DELTA = {
    "hourly": timedelta(hours=1),
    "daily": timedelta(days=1),
    "weekly": timedelta(days=7),
}


class AlertsService:
    # ----------------- Alert Channels -----------------
    @staticmethod
    def list_channels(tenant_id: Optional[str] = None) -> list[dict]:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("""
                SELECT id, channel_name, channel_type, target, min_severity, is_active, created_at
                FROM alert_channels
                ORDER BY created_at DESC
            """)
            return fetch_all_as_dicts(cur)

    @staticmethod
    def create_channel(
        channel_name: str,
        channel_type: str,
        target: str,
        min_severity: str = "HIGH",
        tenant_id: Optional[str] = None,
    ) -> dict:
        c_type = channel_type.lower()
        if c_type not in ("slack", "webhook", "email"):
            raise ValueError("channel_type must be 'slack', 'webhook', or 'email'")
        sev = min_severity.upper()
        if sev not in SEVERITY_RANK:
            sev = "HIGH"

        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                """
                INSERT INTO alert_channels (channel_name, channel_type, target, min_severity)
                VALUES (%s, %s, %s, %s)
                RETURNING id, channel_name, channel_type, target, min_severity, is_active, created_at
                """,
                (channel_name.strip(), c_type, target.strip(), sev),
            )
            return fetch_one_as_dict(cur)

    @staticmethod
    def delete_channel(channel_id: int, tenant_id: Optional[str] = None) -> bool:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("DELETE FROM alert_channels WHERE id = %s RETURNING id", (channel_id,))
            return cur.fetchone() is not None

    @staticmethod
    def dispatch_alerts(tenant_id: Optional[str], audit_report: dict[str, Any]) -> int:
        """
        Sends Slack/Webhook notifications to a tenant's configured active alert channels
        when a pushdown audit detects violations meeting the channel's severity threshold.
        """
        total_violations = audit_report.get("total_violations_found", 0)
        if total_violations <= 0:
            return 0

        channels = [c for c in AlertsService.list_channels(tenant_id=tenant_id) if c.get("is_active")]
        if not channels:
            return 0

        failed_rules = [r for r in audit_report.get("rule_results", []) if not r.get("passed", True)]
        max_sev_rank = max(
            (SEVERITY_RANK.get((r.get("severity") or "MEDIUM").upper(), 2) for r in failed_rules),
            default=2,
        )

        table_name = audit_report.get("table_name", "unknown")
        run_id = audit_report.get("audit_run_id")
        summary_lines = [
            f"• *{r.get('column_name')}* (`{r.get('rule_type')}`, {r.get('severity')}): {r.get('violation_count')} violation(s)"
            for r in failed_rules[:5]
        ]

        sent = 0
        for ch in channels:
            min_rank = SEVERITY_RANK.get((ch.get("min_severity") or "HIGH").upper(), 3)
            if max_sev_rank < min_rank:
                continue

            c_type = ch.get("channel_type")
            target = ch.get("target")
            if c_type in ("slack", "webhook") and target.startswith("http"):
                payload = (
                    {
                        "text": (
                            f":rotating_light: *DQ Alert* | Table `{table_name}` "
                            f"(Run #{run_id}) found *{total_violations}* violation(s):\n"
                            + "\n".join(summary_lines)
                        )
                    }
                    if c_type == "slack"
                    else {
                        "event": "dq_violation_detected",
                        "tenant_id": tenant_id or "default",
                        "audit_run_id": run_id,
                        "table_name": table_name,
                        "total_violations_found": total_violations,
                        "failed_rules": failed_rules[:10],
                    }
                )
                try:
                    httpx.post(target, json=payload, timeout=5.0)
                    sent += 1
                except Exception as e:
                    logger.warning(f"Failed to send {c_type} alert to {target}: {e}")
        return sent

    # ----------------- Audit Schedules -----------------
    @staticmethod
    def list_schedules(tenant_id: Optional[str] = None) -> list[dict]:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("""
                SELECT s.id, s.data_source_id, d.connection_name, s.table_name,
                       s.frequency, s.is_active, s.last_run_at, s.next_run_at, s.created_at
                FROM audit_schedules s
                LEFT JOIN data_sources d ON d.id = s.data_source_id
                ORDER BY s.created_at DESC
            """)
            return fetch_all_as_dicts(cur)

    @staticmethod
    def create_schedule(
        data_source_id: int,
        table_name: str,
        frequency: str = "daily",
        tenant_id: Optional[str] = None,
    ) -> dict:
        freq = frequency.lower()
        if freq not in FREQ_DELTA:
            raise ValueError("frequency must be 'hourly', 'daily', or 'weekly'")

        next_run = datetime.now(timezone.utc) + FREQ_DELTA[freq]
        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                """
                INSERT INTO audit_schedules (data_source_id, table_name, frequency, next_run_at)
                VALUES (%s, %s, %s, %s)
                RETURNING id, data_source_id, table_name, frequency, is_active, last_run_at, next_run_at, created_at
                """,
                (data_source_id, table_name.strip(), freq, next_run),
            )
            return fetch_one_as_dict(cur)

    @staticmethod
    def toggle_schedule(schedule_id: int, is_active: bool, tenant_id: Optional[str] = None) -> bool:
        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                "UPDATE audit_schedules SET is_active = %s WHERE id = %s RETURNING id",
                (is_active, schedule_id),
            )
            return cur.fetchone() is not None

    @staticmethod
    def delete_schedule(schedule_id: int, tenant_id: Optional[str] = None) -> bool:
        with get_db_cursor(tenant_id) as cur:
            cur.execute("DELETE FROM audit_schedules WHERE id = %s RETURNING id", (schedule_id,))
            return cur.fetchone() is not None

    @staticmethod
    def run_due_schedules(tenant_id: Optional[str] = None) -> list[dict]:
        """Executes any active due audit schedules for the specified tenant (or all orgs)."""
        from app.services.data_sources_service import data_sources_service
        from app.services.audit_service import audit_service

        if tenant_id:
            tenant_ids = [tenant_id]
        else:
            with get_db_cursor("default") as cur:
                cur.execute("SELECT tenant_id FROM organizations;")
                tenant_ids = [r[0] for r in cur.fetchall()]

        executed = []
        now = datetime.now(timezone.utc)
        for tid in tenant_ids:
            with get_db_cursor(tid) as cur:
                cur.execute("""
                    SELECT id, data_source_id, table_name, frequency
                    FROM audit_schedules
                    WHERE is_active = TRUE AND next_run_at <= NOW()
                """)
                due_rows = fetch_all_as_dicts(cur)

            for row in due_rows:
                try:
                    src_type, creds = data_sources_service.get_credentials(row["data_source_id"], tenant_id=tid)
                    report = audit_service.run_table_audit(
                        source_type=src_type,
                        credentials=creds,
                        table_name=row["table_name"],
                        data_source_id=row["data_source_id"],
                        tenant_id=tid,
                    )
                    next_run = now + FREQ_DELTA.get(row["frequency"], timedelta(days=1))
                    with get_db_cursor(tid) as cur:
                        cur.execute(
                            "UPDATE audit_schedules SET last_run_at = NOW(), next_run_at = %s WHERE id = %s",
                            (next_run, row["id"]),
                        )
                    executed.append({"schedule_id": row["id"], "tenant_id": tid, "report": report})
                except Exception as e:
                    logger.warning(f"Scheduled audit {row['id']} failed for tenant '{tid}': {e}")
        return executed


alerts_service = AlertsService()
