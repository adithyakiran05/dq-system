import re
import uuid
from typing import Optional
import boto3
from botocore.exceptions import ClientError
from app.config import settings
from app.db.connection import get_db_cursor, fetch_one_as_dict
from app.core.security import decode_cognito_token


def _slugify_tenant(org_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", org_name.lower()).strip("_")[:24] or "tenant"
    return f"{slug}_{uuid.uuid4().hex[:6]}"


class AuthService:
    @staticmethod
    def _cognito():
        if not settings.COGNITO_USER_POOL_ID or not settings.COGNITO_CLIENT_ID:
            raise ValueError("AWS Cognito is not configured on the server.")
        return boto3.client("cognito-idp", region_name=settings.AWS_REGION)

    @staticmethod
    def signup(
        organization_name: str,
        email: str,
        password: str,
        full_name: Optional[str] = None,
    ) -> dict:
        clean_email = email.strip().lower()
        clean_org = organization_name.strip()
        if not clean_org:
            raise ValueError("Organization name is required")
        if "@" not in clean_email:
            raise ValueError("Valid email address is required")

        tenant_id = _slugify_tenant(clean_org)
        cognito = AuthService._cognito()

        user_attrs = [
            {"Name": "email", "Value": clean_email},
            {"Name": "custom:tenant_id", "Value": tenant_id},
            {"Name": "custom:role", "Value": "admin"},
        ]
        if full_name and full_name.strip():
            user_attrs.append({"Name": "name", "Value": full_name.strip()})

        try:
            resp = cognito.sign_up(
                ClientId=settings.COGNITO_CLIENT_ID,
                Username=clean_email,
                Password=password,
                UserAttributes=user_attrs,
            )
        except ClientError as e:
            code = e.response["Error"]["Code"]
            msg = e.response["Error"]["Message"]
            if code == "UsernameExistsException":
                raise ValueError("An account with this email already exists in Cognito.")
            if code == "InvalidPasswordException":
                raise ValueError(f"Password does not meet Cognito policy: {msg}")
            raise ValueError(msg)

        # Register the organization in our central RDS metadata hub
        with get_db_cursor("default") as cur:
            cur.execute(
                """
                INSERT INTO organizations (tenant_id, name)
                VALUES (%s, %s)
                ON CONFLICT (tenant_id) DO NOTHING
                RETURNING id, tenant_id, name;
                """,
                (tenant_id, clean_org),
            )
            org_row = fetch_one_as_dict(cur)

        return {
            "needs_confirmation": not resp.get("UserConfirmed", False),
            "email": clean_email,
            "user_sub": resp.get("UserSub"),
            "organization": {
                "id": org_row["id"] if org_row else None,
                "tenant_id": tenant_id,
                "name": clean_org,
            },
        }

    @staticmethod
    def confirm_signup(email: str, code: str) -> dict:
        clean_email = email.strip().lower()
        cognito = AuthService._cognito()
        try:
            cognito.confirm_sign_up(
                ClientId=settings.COGNITO_CLIENT_ID,
                Username=clean_email,
                ConfirmationCode=code.strip(),
            )
            return {"confirmed": True, "email": clean_email}
        except ClientError as e:
            raise ValueError(e.response["Error"]["Message"])

    @staticmethod
    def login(email: str, password: str) -> dict:
        clean_email = email.strip().lower()
        cognito = AuthService._cognito()
        try:
            resp = cognito.initiate_auth(
                ClientId=settings.COGNITO_CLIENT_ID,
                AuthFlow="USER_PASSWORD_AUTH",
                AuthParameters={"USERNAME": clean_email, "PASSWORD": password},
            )
        except ClientError as e:
            code = e.response["Error"]["Code"]
            msg = e.response["Error"]["Message"]
            if code == "UserNotConfirmedException":
                raise ValueError("Please verify your email with the 6-digit Cognito code first.")
            if code in ("NotAuthorizedException", "UserNotFoundException"):
                raise ValueError("Invalid email or password.")
            raise ValueError(msg)

        auth_result = resp.get("AuthenticationResult", {})
        id_token = auth_result.get("IdToken")
        claims = decode_cognito_token(id_token)
        tenant_id = claims.get("custom:tenant_id") or "default"

        org_name = tenant_id
        with get_db_cursor("default") as cur:
            cur.execute("SELECT name FROM organizations WHERE tenant_id = %s;", (tenant_id,))
            row = fetch_one_as_dict(cur)
            if row:
                org_name = row["name"]

        return {
            "token": id_token,
            "access_token": auth_result.get("AccessToken"),
            "refresh_token": auth_result.get("RefreshToken"),
            "user": {
                "sub": claims.get("sub"),
                "email": claims.get("email", clean_email),
                "full_name": claims.get("name"),
                "role": claims.get("custom:role", "admin"),
                "tenant_id": tenant_id,
            },
            "organization": {
                "tenant_id": tenant_id,
                "name": org_name,
            },
        }

    @staticmethod
    def get_org_name(tenant_id: str) -> str:
        with get_db_cursor("default") as cur:
            cur.execute("SELECT name FROM organizations WHERE tenant_id = %s;", (tenant_id,))
            row = fetch_one_as_dict(cur)
            return row["name"] if row else tenant_id


auth_service = AuthService()
