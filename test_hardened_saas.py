import os
import sys
import uuid
import boto3
sys.path.insert(0, os.path.abspath("middleware"))

from dotenv import load_dotenv
load_dotenv("middleware/.env")
load_dotenv("dqagent/.env")

from app.config import settings
settings.REQUIRE_AUTH = True

from fastapi.testclient import TestClient
from app.main import app
from app.db.connection import get_db_cursor


def run_hardened_test():
    print("==================================================================")
    print("   Hardened SaaS Verification: Zero-Trust Auth + Multi-Source     ")
    print("==================================================================")

    client = TestClient(app)
    cognito = boto3.client("cognito-idp", region_name=settings.AWS_REGION)
    unique = uuid.uuid4().hex[:6]
    email = f"saas_e2e_{unique}@example.com"
    org_name = f"Hardened Corp {unique}"
    tenant_id = None

    try:
        # 1. Verify REQUIRE_AUTH blocks unauthenticated & spoofed X-Tenant-ID requests
        print("\n1. Verifying Zero-Trust JWT enforcement (blocking unauthenticated/spoofed requests)...")
        r_unauth = client.get("/api/v1/data-sources", headers={"X-Tenant-ID": "victim_tenant"})
        assert r_unauth.status_code == 401, f"Expected 401, got {r_unauth.status_code}"
        print("   [OK] Spoofed X-Tenant-ID without Cognito JWT rejected with 401 Unauthorized.")

        # 2. Signup + Confirm + Login via Cognito
        print("\n2. Signing up & authenticating via AWS Cognito...")
        s_resp = client.post("/api/v1/auth/signup", json={
            "organization_name": org_name,
            "email": email,
            "password": "StrongPassword123",
            "full_name": "DevOps Lead"
        })
        assert s_resp.status_code == 200, s_resp.text
        tenant_id = s_resp.json()["data"]["organization"]["tenant_id"]

        cognito.admin_confirm_sign_up(UserPoolId=settings.COGNITO_USER_POOL_ID, Username=email)
        l_resp = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
        assert l_resp.status_code == 200, l_resp.text
        token = l_resp.json()["data"]["token"]
        auth_headers = {"Authorization": f"Bearer {token}"}
        print(f"   [OK] Authenticated as tenant '{tenant_id}'.")

        # 3. Save test_customer_db
        print("\n3. Saving 'test_customer_db' data source...")
        ds_resp = client.post("/api/v1/data-sources", headers=auth_headers, json={
            "connection_name": "Test Customer Warehouse",
            "source_type": "postgresql",
            "credentials": {
                "host": os.getenv("DB_HOST"),
                "port": 5432,
                "database": "test_customer_db",
                "user": "test_readonly",
                "password": "TestRead123!"
            }
        })
        assert ds_resp.status_code == 200, ds_resp.text
        ds_id = ds_resp.json()["data"]["id"]
        print(f"   [OK] Saved data source ID={ds_id} in Secrets Manager.")

        # 4. Fast Pushdown Profile Entire Source (with connection reuse!)
        print("\n4. Running fast pushdown profile-source on 'test_customer_db'...")
        prof_resp = client.post("/api/v1/connectors/profile-source", headers=auth_headers, json={"data_source_id": ds_id})
        assert prof_resp.status_code == 200, prof_resp.text
        print(f"   [OK] {prof_resp.json()['message']}")

        # 5. Trigger Native ECS AI Rule Synthesis
        print("\n5. Triggering native Bedrock/Groq Rule Synthesis...")
        trig_resp = client.post("/api/v1/triggers/agent", headers=auth_headers, json={"data_source_id": ds_id, "table_name": "orders_ledger"})
        assert trig_resp.status_code == 200, trig_resp.text
        print(f"   [OK] {trig_resp.json()['message']}")

        rules_resp = client.get("/api/v1/rules", headers=auth_headers)
        assert rules_resp.status_code == 200
        proposed = rules_resp.json()["data"]
        print(f"   [OK] Proposed rules generated for orders_ledger: {len(proposed)}")
        assert len(proposed) > 0, "Expected AI agent to generate rules for orders_ledger!"

        # 6. Approve first rule & run Pushdown Audit
        print("\n6. Approving rule & executing pushdown audit...")
        rule_id = proposed[0]["id"]
        app_resp = client.post("/api/v1/rules/approve", headers=auth_headers, json={"rule_id": rule_id})
        assert app_resp.status_code == 200

        aud_resp = client.post("/api/v1/audits/run", headers=auth_headers, json={"data_source_id": ds_id, "table_name": "orders_ledger"})
        assert aud_resp.status_code == 200, aud_resp.text
        print(f"   [OK] Audit completed: {aud_resp.json()['message']}")

        # 7. Dashboard check
        dash_resp = client.get("/api/v1/dashboard/tables", headers=auth_headers)
        assert dash_resp.status_code == 200
        assert any(t["data_source_id"] == ds_id for t in dash_resp.json()["data"])
        print("   [OK] Dashboard tables scoped to data_source_id cleanly.")

    finally:
        print("\n8. Cleaning up test tenant & Cognito user...")
        try:
            cognito.admin_delete_user(UserPoolId=settings.COGNITO_USER_POOL_ID, Username=email)
        except Exception:
            pass
        if tenant_id:
            with get_db_cursor(tenant_id) as cur:
                cur.execute("DELETE FROM data_sources;")
            with get_db_cursor("default") as cur:
                cur.execute("DELETE FROM organizations WHERE tenant_id = %s;", (tenant_id,))
        print("   [OK] Cleaned up.")

    print("\n==================================================================")
    print("   ALL HARDENED SAAS E2E ASSERTIONS PASSED 100%!                  ")
    print("==================================================================")


if __name__ == "__main__":
    run_hardened_test()
