from typing import Optional
from fastapi import Request, HTTPException, status
import jwt
from jwt import PyJWKClient
from app.config import settings

PUBLIC_PATHS = {
    "/health",
    "/",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/api/v1/auth/signup",
    "/api/v1/auth/confirm",
    "/api/v1/auth/login",
}

_jwk_client: Optional[PyJWKClient] = None


def _get_jwk_client() -> PyJWKClient:
    global _jwk_client
    if _jwk_client is None:
        jwks_url = (
            f"https://cognito-idp.{settings.AWS_REGION}.amazonaws.com/"
            f"{settings.COGNITO_USER_POOL_ID}/.well-known/jwks.json"
        )
        _jwk_client = PyJWKClient(jwks_url)
    return _jwk_client


def decode_cognito_token(token: str) -> dict:
    """Verifies an AWS Cognito RS256 ID/Access JWT against the User Pool JWKS."""
    if not settings.COGNITO_USER_POOL_ID or not settings.COGNITO_CLIENT_ID:
        raise RuntimeError("AWS Cognito is not configured (COGNITO_USER_POOL_ID / COGNITO_CLIENT_ID missing)")

    jwk_client = _get_jwk_client()
    signing_key = jwk_client.get_signing_key_from_jwt(token)
    issuer = f"https://cognito-idp.{settings.AWS_REGION}.amazonaws.com/{settings.COGNITO_USER_POOL_ID}"

    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        audience=settings.COGNITO_CLIENT_ID,
        issuer=issuer,
    )


def resolve_tenant_and_user(request: Request) -> tuple[str, Optional[str]]:
    """
    Extracts tenant_id and user_id from the incoming request.
    Priority:
    1. Authorization Bearer Cognito JWT (verified via RS256 JWKS; reads custom:tenant_id and sub)
    2. X-Tenant-ID header (when not using Bearer JWT)
    3. Default tenant ID from settings
    """
    tenant_id = settings.DEFAULT_TENANT_ID
    user_id = None

    custom_tenant = request.headers.get("X-Tenant-ID")
    if custom_tenant:
        tenant_id = custom_tenant

    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = decode_cognito_token(token)
            tenant_id = (
                payload.get("custom:tenant_id")
                or payload.get("tenant_id")
                or tenant_id
            )
            user_id = payload.get("sub")
            request.state.user_email = payload.get("email")
            request.state.user_name = payload.get("name")
            request.state.user_role = payload.get("custom:role", "admin")
        except Exception:
            if settings.REQUIRE_AUTH or request.url.path not in PUBLIC_PATHS:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired Cognito authentication token",
                )
    elif settings.REQUIRE_AUTH and request.url.path not in PUBLIC_PATHS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials are required",
        )

    return tenant_id, user_id
