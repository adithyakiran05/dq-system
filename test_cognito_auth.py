import os
import sys
import uuid
import boto3
sys.path.insert(0, os.path.abspath("middleware"))

from dotenv import load_dotenv
load_dotenv("middleware/.env")

from fastapi.testclient import TestClient
from app.main import app
from app.config import settings
from app.db.connection import get_db_cursor


def run_cognito_test():
    print("==================================================================")
    print("       Testing AWS Cognito-Only Tenant Signup, Login & JWKS       ")
    print("==================================================================")

    client = TestClient(app)
    cognito = boto3.client("cognito-idp", region_name=settings.AWS_REGION)
    unique = uuid.uuid4().hex[:6]
    test_email = f"cognito_test_{unique}@example.com"
    org_name = f"Cognito SaaS {unique}"

    try:
        # 1. Signup via FastAPI -> Cognito
        print(f"\n1. Testing POST /api/v1/auth/signup for '{org_name}'...")
        resp = client.post("/api/v1/auth/signup", json={
            "organization_name": org_name,
            "email": test_email,
            "password": "StrongPassword123",
            "full_name": "Cognito Admin",
        })
        assert resp.status_code == 200, f"Signup failed: {resp.text}"
        data = resp.json()["data"]
        tenant_id = data["organization"]["tenant_id"]
        print(f"   [OK] Cognito user created; tenant_id='{tenant_id}' stored in custom:tenant_id.")

        # 2. Confirm user via Cognito Admin API (simulates 6-digit email confirmation)
        print("\n2. Confirming user in Cognito User Pool...")
        cognito.admin_confirm_sign_up(
            UserPoolId=settings.COGNITO_USER_POOL_ID,
            Username=test_email,
        )
        print("   [OK] User confirmed in Cognito.")

        # 3. Login via FastAPI -> Cognito USER_PASSWORD_AUTH
        print("\n3. Testing POST /api/v1/auth/login...")
        login_resp = client.post("/api/v1/auth/login", json={
            "email": test_email,
            "password": "StrongPassword123",
        })
        assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
        login_data = login_resp.json()["data"]
        id_token = login_data["token"]
        assert login_data["organization"]["tenant_id"] == tenant_id
        print("   [OK] Cognito issued RS256 IdToken with tenant claim.")

        # 4. Verify RS256 JWKS validation on /api/v1/auth/me
        print("\n4. Testing GET /api/v1/auth/me with Cognito IdToken...")
        me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {id_token}"})
        assert me_resp.status_code == 200, f"/me failed: {me_resp.text}"
        assert me_resp.json()["data"]["user"]["email"] == test_email
        assert me_resp.headers.get("X-Tenant-ID") == tenant_id
        print(f"   [OK] RS256 JWKS verified! X-Tenant-ID={tenant_id}.")

        # 5. Tampered JWT rejection
        print("\n5. Testing tampered JWT rejection...")
        bad_resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
        assert bad_resp.status_code == 401, f"Expected 401, got {bad_resp.status_code}"
        print("   [OK] Invalid JWT rejected with HTTP 401.")
    finally:
        print("\n6. Cleaning up test Cognito user & RDS organization...")
        try:
            cognito.admin_delete_user(
                UserPoolId=settings.COGNITO_USER_POOL_ID,
                Username=test_email,
            )
        except Exception:
            pass
        try:
            with get_db_cursor("default") as cur:
                cur.execute("DELETE FROM organizations WHERE name = %s;", (org_name,))
        except Exception:
            pass
        print("   [OK] Cleaned up.")

    print("\n==================================================================")
    print("      AWS COGNITO-ONLY AUTHENTICATION PASSED 100%!                ")
    print("==================================================================")


if __name__ == "__main__":
    run_cognito_test()
