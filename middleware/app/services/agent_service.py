import os
import json
import time
import logging
from typing import Optional
import boto3
import httpx
from app.config import settings
from app.db.connection import get_db_cursor, fetch_all_as_dicts

logger = logging.getLogger("middleware.services.agent")

SYSTEM_PROMPT = """
You are an expert Data Quality Architect. Analyze the database column profiles and synthesize data quality rules covering the 6 core dimensions:
Completeness, Uniqueness, Validity, Accuracy, Consistency, and Timeliness.

RULE FORMATTING RULES:
1. ONLY use these rule_type values: "not_null", "unique", "min_value", "max_value", "accepted_values", "regex_match", "min_length", "max_length", "freshness".
2. Do NOT generate "unique" if distinct_rate is less than 0.95.
3. Do NOT generate "not_null" if null_rate is greater than 0.05.
4. "rule_config" formats:
   - min_value / max_value: {"min_value": X} or {"max_value": Y}
   - accepted_values: {"values": ["A", "B", ...]}
   - regex_match: {"regex": "^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\\.[a-zA-Z0-9-.]+$"}
   - min_length / max_length: {"min_length": X} or {"max_length": Y}
   - freshness: {"max_days_old": X}
5. "dq_type" MUST be one of:
   - "Completeness" (for not_null)
   - "Uniqueness" (for unique)
   - "Validity" (for regex_match, accepted_values, min_length, max_length)
   - "Accuracy" (for min_value, max_value)
   - "Consistency" (for foreign key / ID alignment)
   - "Timeliness" (for freshness on dates/timestamps)

Return ONLY a valid JSON array of objects with keys:
[
  {
    "table_name": "string",
    "column_name": "string",
    "rule_type": "string",
    "severity": "CRITICAL" | "HIGH" | "MEDIUM" | "LOW",
    "confidence": 0.95,
    "rule_config": {},
    "dq_type": "string"
  }
]
Do not include markdown prose or commentary.
""".strip()


def call_llm_hybrid(system_prompt: str, user_content: str) -> str:
    """
    Executes rule synthesis via AWS Bedrock Converse API with automatic
    zero-downtime failover to Groq if Bedrock is throttled or unavailable.
    """
    bedrock = boto3.client("bedrock-runtime", region_name=settings.AWS_REGION)
    bedrock_candidates = [
        "meta.llama3-8b-instruct-v1:0",
        "mistral.mistral-7b-instruct-v0:2",
        "amazon.nova-micro-v1:0",
    ]
    combined_prompt = f"System Instructions:\n{system_prompt}\n\nColumn Profiles JSON:\n{user_content}"

    for model_id in bedrock_candidates:
        try:
            logger.info(f"Synthesizing rules via AWS Bedrock Converse ({model_id})...")
            response = bedrock.converse(
                modelId=model_id,
                messages=[{"role": "user", "content": [{"text": combined_prompt}]}],
                inferenceConfig={"temperature": 0.1, "maxTokens": 2048},
            )
            return response["output"]["message"]["content"][0]["text"]
        except Exception as bedrock_err:
            logger.warning(f"Bedrock ({model_id}) unavailable/throttled: {bedrock_err}")

    groq_api_key = os.getenv("GROQ_API_KEY")
    if groq_api_key:
        logger.info("Executing failover inference via Groq (qwen/qwen3.8-27b)...")
        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {groq_api_key}", "Content-Type": "application/json"},
            json={
                "model": "qwen/qwen3.8-27b",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                "temperature": 0.1,
                "max_tokens": 2048,
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    raise RuntimeError("All LLM inference providers failed or are throttled.")


class AgentService:
    @staticmethod
    def get_synthesis_inputs(
        tenant_id: str,
        data_source_id: Optional[int] = None,
        table_name: Optional[str] = None,
    ) -> tuple[list[dict], str]:
        with get_db_cursor(tenant_id) as cur:
            query = """
                SELECT data_source_id, table_name, column_name, data_type, total_rows,
                       null_rate, distinct_rate, min_value, max_value, avg_value,
                       stddev_value, min_length, max_length, sample_values
                FROM dq_profiles
                WHERE 1=1
            """
            params = []
            if data_source_id is not None:
                query += " AND data_source_id = %s"
                params.append(data_source_id)
            if table_name:
                query += " AND table_name = %s"
                params.append(table_name)
            cur.execute(query, tuple(params))
            profiles = fetch_all_as_dicts(cur)

            cur.execute("SELECT config_text FROM dq_custom_configs ORDER BY created_at ASC")
            configs = [r[0] for r in cur.fetchall() if r[0]]
            custom_text = "\n\n---\n\n".join(configs)

        return profiles, custom_text

    @staticmethod
    def synthesize_rules_background(
        tenant_id: str,
        data_source_id: Optional[int] = None,
        table_name: Optional[str] = None,
    ) -> int:
        profiles, custom_text = AgentService.get_synthesis_inputs(
            tenant_id=tenant_id,
            data_source_id=data_source_id,
            table_name=table_name,
        )
        if not profiles:
            logger.info(f"No profiles found for tenant '{tenant_id}'; skipping synthesis.")
            return 0

        prompt = SYSTEM_PROMPT
        if custom_text.strip():
            prompt += f"\n\nDOMAIN BUSINESS CONSTRAINTS TO ENFORCE:\n{custom_text.strip()}"

        # Group by data_source_id so each batch keeps its exact source ID
        by_source: dict[Optional[int], list[dict]] = {}
        for p in profiles:
            ds_id = p.get("data_source_id")
            by_source.setdefault(ds_id, []).append(p)

        total_saved = 0
        for ds_id, ds_profiles in by_source.items():
            # Strip Decimal/non-JSON types for LLM serialization
            clean_profiles = json.loads(json.dumps(ds_profiles, default=str))
            batches = [clean_profiles[i:i + 6] for i in range(0, len(clean_profiles), 6)]

            for idx, batch in enumerate(batches, 1):
                for attempt in range(2):
                    try:
                        raw = call_llm_hybrid(prompt, json.dumps(batch))
                        if "```json" in raw:
                            raw = raw.split("```json")[1].split("```")[0].strip()
                        elif "```" in raw:
                            raw = raw.split("```")[1].split("```")[0].strip()

                        parsed_rules = json.loads(raw)
                        valid_rules = []
                        for rule in parsed_rules:
                            prof = next(
                                (
                                    p for p in batch
                                    if p.get("table_name") == rule.get("table_name")
                                    and p.get("column_name") == rule.get("column_name")
                                ),
                                None,
                            )
                            if not prof:
                                continue

                            rt = rule.get("rule_type")
                            dt = (prof.get("data_type") or "").lower()
                            null_rate = float(prof.get("null_rate") or 0)
                            distinct_rate = float(prof.get("distinct_rate") or 0)

                            if rt == "not_null" and null_rate > 0.05:
                                continue
                            if rt == "unique" and (distinct_rate < 0.95 or "date" in dt or "time" in dt):
                                continue
                            if rt == "regex_match" and not (rule.get("rule_config") or {}).get("regex"):
                                continue

                            valid_rules.append(rule)

                        if valid_rules:
                            with get_db_cursor(tenant_id) as cur:
                                for rule in valid_rules:
                                    cur.execute(
                                        """
                                        SELECT 1 FROM dq_rules_proposed
                                        WHERE status = 'proposed'
                                          AND (data_source_id IS NOT DISTINCT FROM %s)
                                          AND table_name = %s
                                          AND column_name = %s
                                          AND rule_type = %s
                                        LIMIT 1
                                        """,
                                        (ds_id, rule["table_name"], rule["column_name"], rule["rule_type"]),
                                    )
                                    if cur.fetchone():
                                        continue
                                    cur.execute(
                                        """
                                        INSERT INTO dq_rules_proposed (
                                            data_source_id, table_name, column_name, rule_type,
                                            rule_config, severity, confidence, generated_by, dq_type
                                        )
                                        VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, 'bedrock-hybrid', %s)
                                        """,
                                        (
                                            ds_id,
                                            rule["table_name"],
                                            rule["column_name"],
                                            rule["rule_type"],
                                            json.dumps(rule.get("rule_config", {})),
                                            rule.get("severity", "MEDIUM"),
                                            rule.get("confidence", 0.9),
                                            rule.get("dq_type", "Validity"),
                                        ),
                                    )
                                    total_saved += 1
                        break
                    except Exception as e:
                        logger.warning(f"Batch {idx} attempt {attempt + 1} failed: {e}")
                        time.sleep(1)

        logger.info(f"AgentService synthesized {total_saved} rule(s) for tenant '{tenant_id}'.")
        return total_saved


agent_service = AgentService()
