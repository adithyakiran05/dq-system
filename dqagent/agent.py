import os
import json
import time
import logging
import uvicorn
from fastapi import FastAPI, Request, BackgroundTasks
import boto3
from dotenv import load_dotenv
from groq import Groq
import httpx
import mcp_server

load_dotenv()
load_dotenv("middleware/.env")

logger = logging.getLogger("dqagent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

app = FastAPI(title="Autonomous DQ Rule Synthesis Agent")

def call_llm_hybrid(system_prompt: str, user_content: str) -> str:
    """
    Executes rule synthesis using AWS Bedrock Converse API as primary native engine,
    with automatic zero-downtime failover to Groq if AWS Bedrock is throttled or quotas are reached.
    """
    # 1. Primary: AWS Bedrock Converse API
    region = os.getenv("AWS_REGION", "us-east-1")
    bedrock = boto3.client("bedrock-runtime", region_name=region)
    bedrock_candidates = ["meta.llama3-8b-instruct-v1:0", "mistral.mistral-7b-instruct-v0:2"]

    for model_id in bedrock_candidates:
        try:
            logger.info(f"Synthesizing rules via AWS Bedrock Converse ({model_id})...")
            # To ensure maximum compatibility across models that may or may not support explicit system params:
            combined_prompt = f"System Instructions:\n{system_prompt}\n\nUser Task:\n{user_content}"
            response = bedrock.converse(
                modelId=model_id,
                messages=[{"role": "user", "content": [{"text": combined_prompt}]}],
                inferenceConfig={"temperature": 0.1, "maxTokens": 2048}
            )
            raw_text = response["output"]["message"]["content"][0]["text"]
            logger.info(f"Received {len(raw_text)} chars from Bedrock {model_id}.")
            return raw_text
        except Exception as bedrock_err:
            logger.warning(f"Bedrock ({model_id}) unavailable or throttled: {bedrock_err}. Trying fallback...")

    # 2. Resilient Fallback: Groq Fast-Inference
    groq_api_key = os.getenv("GROQ_API_KEY")
    if groq_api_key:
        try:
            logger.info("Executing failover inference via Groq Engine (qwen/qwen3.8-27b)...")
            http_client = httpx.Client(verify=False)
            groq_client = Groq(api_key=groq_api_key, http_client=http_client)
            chat_completion = groq_client.chat.completions.create(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                model="qwen/qwen3.8-27b",
                temperature=0.1,
                max_tokens=2048
            )
            raw_text = chat_completion.choices[0].message.content
            logger.info(f"Received {len(raw_text)} chars from Groq fallback.")
            return raw_text
        except Exception as groq_err:
            logger.error(f"Groq fallback failed: {groq_err}")
            raise

    raise RuntimeError("Both AWS Bedrock and Groq inference providers failed.")

def process_profiles_background(profiles_list: list, system_prompt: str, tenant_id: str = "default"):
    """
    Batches profiles, invokes hybrid AI engine, validates generated rules
    against statistical profiles, and persists approved candidates to PostgreSQL RDS with RLS.
    """
    chunk_size = 6
    batches = [profiles_list[i:i + chunk_size] for i in range(0, len(profiles_list), chunk_size)]
    total_saved = 0

    logger.info(f"Processing {len(profiles_list)} profiles in {len(batches)} batch(es) for tenant '{tenant_id}'...")

    for idx, batch in enumerate(batches, 1):
        retries = 2
        while retries >= 0:
            try:
                logger.info(f"Batch {idx}/{len(batches)} (Tenant: {tenant_id}) starting...")
                generated_rules_json = call_llm_hybrid(system_prompt, json.dumps(batch))

                # Clean markdown fencing if output by model
                if "```json" in generated_rules_json:
                    generated_rules_json = generated_rules_json.split("```json")[1].split("```")[0].strip()
                elif "```" in generated_rules_json:
                    generated_rules_json = generated_rules_json.split("```")[1].split("```")[0].strip()

                raw_rules = json.loads(generated_rules_json)
                valid_rules = []

                for rule in raw_rules:
                    # Validate rule against column statistical profile
                    profile = next(
                        (p for p in batch if p.get('table_name') == rule.get('table_name') and p.get('column_name') == rule.get('column_name')),
                        None
                    )
                    if not profile:
                        continue

                    rt = rule.get('rule_type')
                    dt = (profile.get('data_type') or '').lower()

                    # Guard 1: Do not propose 'not_null' if table is already significantly null
                    if rt == 'not_null' and (profile.get('null_rate') or 0) > 0.05:
                        continue

                    # Guard 2: Reject 'unique' if column distinct rate is under 95%
                    if rt == 'unique' and (profile.get('distinct_rate') or 0) < 0.95:
                        continue

                    # Guard 3: Reject 'unique' on date/timestamp columns
                    if rt == 'unique' and ('date' in dt or 'time' in dt):
                        continue

                    # Guard 4: Require valid regex pattern for regex_match
                    if rt == 'regex_match' and not rule.get('rule_config', {}).get('regex'):
                        continue

                    valid_rules.append(rule)

                if valid_rules:
                    mcp_server.save_rules_bulk(json.dumps(valid_rules), tenant_id=tenant_id)
                    total_saved += len(valid_rules)
                    logger.info(f"Saved {len(valid_rules)} validated rule(s) from batch {idx} for tenant '{tenant_id}'.")

                break
            except Exception as e:
                logger.warning(f"Error in batch {idx}: {e}")
                retries -= 1
                if retries >= 0:
                    time.sleep(2)

    logger.info(f"Rule synthesis completed. Total rules persisted for '{tenant_id}': {total_saved}")

@app.get("/ping")
async def ping():
    return {"status": "ok", "service": "dq-agent-runtime", "engine": "bedrock-hybrid"}

@app.post("/configs")
async def save_config(request: Request):
    try:
        body = await request.json()
        config_text = body.get("config_text", "")
        tenant_id = body.get("tenant_id") or request.headers.get("X-Tenant-ID") or "default"
        mcp_server.save_custom_config(config_text, tenant_id=tenant_id)
        return {"status": "success", "message": "Config saved", "tenant_id": tenant_id}
    except Exception as e:
        import traceback
        return {"status": "error", "message": str(e), "traceback": traceback.format_exc()}

@app.post("/invocations")
async def generate_rules(request: Request, background_tasks: BackgroundTasks):
    try:
        body = {}
        try:
            body = await request.json()
        except Exception:
            pass

        tenant_id = body.get("tenant_id") or request.headers.get("X-Tenant-ID") or "default"
        target_table = body.get("table_name")

        # 1. Fetch statistical profiles scoped to this tenant
        profiles_json = mcp_server.get_profiles(tenant_id=tenant_id)
        all_profiles = json.loads(profiles_json)

        # Filter out system tables and optionally filter by target table
        ignore_tables = {"dq_rules", "dq_profiles", "dq_violations", "dq_rules_proposed", "data_sources", "audit_runs"}
        profiles_list = [p for p in all_profiles if p.get("table_name") not in ignore_tables]
        if target_table:
            profiles_list = [p for p in profiles_list if p.get("table_name") == target_table]

        if not profiles_list:
            return {
                "status": "warning",
                "message": f"No profiled columns found for tenant '{tenant_id}'."
            }

        # 2. System prompt enforcing the 6 Core DQ Dimensions
        system_prompt = """
        You are an expert Data Quality Architect. Analyze the database profiles and synthesize data quality rules covering the 6 core dimensions:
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
        """

        # Ingest unstructured business domain constraints if present
        custom_config = mcp_server.get_all_configs_text(tenant_id=tenant_id)
        if custom_config and custom_config.strip():
            system_prompt += f"""

            DOMAIN BUSINESS CONSTRAINTS TO ENFORCE FOR TENANT:
            {custom_config.strip()}

            Ensure your synthesized rules strictly adhere to these domain constraints.
            """

        # 3. Queue synthesis task in background
        background_tasks.add_task(process_profiles_background, profiles_list, system_prompt, tenant_id)

        return {
            "status": "success",
            "tenant_id": tenant_id,
            "message": f"Synthesizing rules for {len(profiles_list)} columns across tenant '{tenant_id}'. Synthesis task queued in background."
        }

    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": str(e),
            "traceback": traceback.format_exc()
        }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
