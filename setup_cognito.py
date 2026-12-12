import os
import boto3
from pathlib import Path
from dotenv import load_dotenv

load_dotenv("middleware/.env")

REGION = os.getenv("AWS_REGION", "us-east-1")
POOL_NAME = "dq-platform-users"
CLIENT_NAME = "dq-platform-web-client"


def setup_cognito():
    client = boto3.client("cognito-idp", region_name=REGION)

    print(f"1. Checking existing Cognito User Pools in '{REGION}'...")
    pools = client.list_user_pools(MaxResults=60).get("UserPools", [])
    pool_id = next((p["Id"] for p in pools if p["Name"] == POOL_NAME), None)

    if not pool_id:
        print(f"   Creating User Pool '{POOL_NAME}'...")
        resp = client.create_user_pool(
            PoolName=POOL_NAME,
            UsernameAttributes=["email"],
            AutoVerifiedAttributes=["email"],
            Policies={
                "PasswordPolicy": {
                    "MinimumLength": 8,
                    "RequireUppercase": True,
                    "RequireLowercase": True,
                    "RequireNumbers": True,
                    "RequireSymbols": False,
                }
            },
            Schema=[
                {
                    "Name": "email",
                    "AttributeDataType": "String",
                    "Required": True,
                    "Mutable": True,
                },
                {
                    "Name": "tenant_id",
                    "AttributeDataType": "String",
                    "Mutable": False,
                    "StringAttributeConstraints": {"MinLength": "1", "MaxLength": "64"},
                },
                {
                    "Name": "role",
                    "AttributeDataType": "String",
                    "Mutable": True,
                    "StringAttributeConstraints": {"MinLength": "1", "MaxLength": "32"},
                },
            ],
        )
        pool_id = resp["UserPool"]["Id"]
        print(f"   [OK] Created User Pool: {pool_id}")
    else:
        print(f"   [OK] Found existing User Pool: {pool_id}")

    print(f"\n2. Checking App Client '{CLIENT_NAME}'...")
    clients = client.list_user_pool_clients(UserPoolId=pool_id, MaxResults=60).get("UserPoolClients", [])
    client_id = next((c["ClientId"] for c in clients if c["ClientName"] == CLIENT_NAME), None)

    if not client_id:
        c_resp = client.create_user_pool_client(
            UserPoolId=pool_id,
            ClientName=CLIENT_NAME,
            GenerateSecret=False,
            ExplicitAuthFlows=[
                "ALLOW_USER_PASSWORD_AUTH",
                "ALLOW_REFRESH_TOKEN_AUTH",
                "ALLOW_ADMIN_USER_PASSWORD_AUTH",
            ],
            ReadAttributes=["email", "name", "custom:tenant_id", "custom:role"],
            WriteAttributes=["email", "name", "custom:tenant_id", "custom:role"],
        )
        client_id = c_resp["UserPoolClient"]["ClientId"]
        print(f"   [OK] Created App Client: {client_id}")
    else:
        print(f"   [OK] Found existing App Client: {client_id}")

    # Persist to middleware/.env
    env_path = Path("middleware/.env")
    existing = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    lines = [
        line for line in existing.splitlines()
        if not line.startswith("COGNITO_USER_POOL_ID=") and not line.startswith("COGNITO_CLIENT_ID=")
    ]
    lines.append(f"COGNITO_USER_POOL_ID={pool_id}")
    lines.append(f"COGNITO_CLIENT_ID={client_id}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n3. [OK] Updated middleware/.env with COGNITO_USER_POOL_ID and COGNITO_CLIENT_ID")
    print(f"   COGNITO_USER_POOL_ID={pool_id}")
    print(f"   COGNITO_CLIENT_ID={client_id}")


if __name__ == "__main__":
    setup_cognito()
