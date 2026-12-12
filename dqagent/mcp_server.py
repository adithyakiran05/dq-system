import os
import json
import pg8000
from dotenv import load_dotenv

load_dotenv("dqagent/.env")
load_dotenv("middleware/.env")

def get_connection(tenant_id: str = "default"):
    """
    Connects to the PostgreSQL RDS database, assumes the application role 'dq_app_user',
    and scopes the session to 'tenant_id' for Row-Level Security (RLS).
    """
    conn = pg8000.connect(
        host=os.environ.get("DB_HOST"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME"),
        user=os.environ.get("DB_USER"),
        password=os.environ.get("DB_PASSWORD"),
        timeout=10
    )
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SET ROLE dq_app_user;")
    cur.execute("SELECT set_config('app.current_tenant_id', %s, false);", (tenant_id or "default",))
    return conn

def get_profiles(tenant_id: str = "default"):
    conn = get_connection(tenant_id)
    cur = conn.cursor()
    cur.execute("""
        SELECT
            table_name,
            column_name,
            data_type,
            total_rows,
            null_rate,
            distinct_rate,
            min_value,
            max_value,
            avg_value,
            stddev_value,
            min_length,
            max_length,
            sample_values
        FROM dq_profiles
    """)
    rows = cur.fetchall()
    conn.close()

    return json.dumps([
        {
            "table_name": r[0],
            "column_name": r[1],
            "data_type": r[2],
            "total_rows": r[3],
            "null_rate": float(r[4]) if r[4] is not None else None,
            "distinct_rate": float(r[5]) if r[5] is not None else None,
            "min_value": r[6],
            "max_value": r[7],
            "avg_value": float(r[8]) if r[8] is not None else None,
            "stddev_value": float(r[9]) if r[9] is not None else None,
            "min_length": r[10],
            "max_length": r[11],
            "sample_values": r[12]
        }
        for r in rows
    ], default=str)

def get_profile(table_name: str, column_name: str, tenant_id: str = "default"):
    conn = get_connection(tenant_id)
    cur = conn.cursor()
    cur.execute("""
        SELECT
            table_name,
            column_name,
            data_type,
            total_rows,
            null_rate,
            distinct_rate,
            min_value,
            max_value,
            avg_value,
            stddev_value,
            min_length,
            max_length,
            sample_values
        FROM dq_profiles
        WHERE table_name=%s
        AND column_name=%s
    """, (table_name, column_name))
    row = cur.fetchone()
    conn.close()
    return json.dumps(row, default=str)

def get_existing_rules(tenant_id: str = "default"):
    conn = get_connection(tenant_id)
    cur = conn.cursor()
    cur.execute("""
        SELECT
            table_name,
            column_name,
            rule_type
        FROM dq_rules
    """)
    rows = cur.fetchall()
    conn.close()
    return json.dumps(rows)

def save_rule(
    table_name: str,
    column_name: str,
    rule_type: str,
    severity: str,
    confidence: float,
    rule_config: str = "{}",
    dq_type: str = "general",
    tenant_id: str = "default"
):
    conn = get_connection(tenant_id)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO dq_rules_proposed(
            table_name,
            column_name,
            rule_type,
            rule_config,
            severity,
            confidence,
            generated_by,
            dq_type
        )
        VALUES(
            %s,%s,%s,%s,%s,%s,'bedrock-agent',%s
        )
    """,
    (
        table_name,
        column_name,
        rule_type,
        rule_config,
        severity,
        confidence,
        dq_type
    ))
    conn.close()
    return "saved"

def save_rules_bulk(rules_json: str, tenant_id: str = "default"):
    rules = json.loads(rules_json)
    conn = get_connection(tenant_id)
    cur = conn.cursor()
    inserted = 0

    for rule in rules:
        cur.execute("""
            INSERT INTO dq_rules_proposed(
                table_name,
                column_name,
                rule_type,
                rule_config,
                severity,
                confidence,
                generated_by,
                dq_type
            )
            VALUES(
                %s,%s,%s,%s,%s,%s,'bedrock-agent',%s
            )
        """,
        (
            rule["table_name"],
            rule["column_name"],
            rule["rule_type"],
            json.dumps(rule.get("rule_config", {})),
            rule.get("severity", "MEDIUM"),
            rule.get("confidence", 0.9),
            rule.get("dq_type", "general")
        ))
        inserted += 1

    conn.close()
    return f"Inserted {inserted} rules"

def save_custom_config(config_text: str, tenant_id: str = "default"):
    conn = get_connection(tenant_id)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO dq_custom_configs (config_text)
        VALUES (%s)
    """, (config_text,))
    conn.close()
    return "saved"

def get_all_configs_text(tenant_id: str = "default"):
    conn = get_connection(tenant_id)
    cur = conn.cursor()
    cur.execute("""
        SELECT config_text 
        FROM dq_custom_configs 
        ORDER BY created_at ASC 
    """)
    rows = cur.fetchall()
    conn.close()
    if rows:
        return "\n\n---\n\n".join([r[0] for r in rows])
    return ""
