import os
import json
import uuid
import hmac
import hashlib
import base64
import logging
from typing import Any, Optional
import boto3
from botocore.exceptions import ClientError, BotoCoreError
from app.config import settings
from app.db.connection import get_db_cursor, fetch_all_as_dicts, fetch_one_as_dict

logger = logging.getLogger("middleware.services.data_sources")

SENSITIVE_KEYS = {"password", "secret", "token", "access_token", "private_key", "api_key"}


def _derive_keystream(secret_key: str, nonce: bytes, length: int) -> bytes:
    """Derives a deterministic keystream from JWT_SECRET and a random nonce using SHA-256."""
    stream = bytearray()
    counter = 0
    while len(stream) < length:
        block = hmac.new(
            secret_key.encode("utf-8"),
            nonce + counter.to_bytes(4, "big"),
            hashlib.sha256,
        ).digest()
        stream.extend(block)
        counter += 1
    return bytes(stream[:length])


def _encrypt_local_secret(payload: dict[str, Any]) -> str:
    """Encrypts sensitive credential fields locally using HMAC-authenticated stream cipher."""
    raw = json.dumps(payload).encode("utf-8")
    nonce = os.urandom(16)
    keystream = _derive_keystream(settings.JWT_SECRET, nonce, len(raw))
    ciphertext = bytes(a ^ b for a, b in zip(raw, keystream))
    tag = hmac.new(settings.JWT_SECRET.encode("utf-8"), nonce + ciphertext, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")


def _decrypt_local_secret(token: str) -> dict[str, Any]:
    """Verifies HMAC and decrypts locally encrypted credential fields."""
    blob = base64.urlsafe_b64decode(token.encode("ascii"))
    nonce, tag, ciphertext = blob[:16], blob[16:48], blob[48:]
    expected_tag = hmac.new(settings.JWT_SECRET.encode("utf-8"), nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Credential integrity check failed (invalid HMAC)")
    keystream = _derive_keystream(settings.JWT_SECRET, nonce, len(ciphertext))
    raw = bytes(a ^ b for a, b in zip(ciphertext, keystream))
    return json.loads(raw.decode("utf-8"))


class DataSourcesService:
    @staticmethod
    def _secrets_client():
        return boto3.client("secretsmanager", region_name=settings.AWS_REGION)

    @staticmethod
    def save_data_source(
        connection_name: str,
        source_type: str,
        credentials: dict[str, Any],
        tenant_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Stores a customer data source in PostgreSQL RDS under RLS.
        Sensitive fields are stored in AWS Secrets Manager (with authenticated local
        envelope encryption fallback if Secrets Manager IAM permissions are absent).
        """
        effective_tenant = tenant_id or "default"
        public_meta = {}
        secret_payload = {}

        for k, v in credentials.items():
            if k.lower() in SENSITIVE_KEYS:
                secret_payload[k] = v
            else:
                public_meta[k] = v

        secrets_arn = None
        if secret_payload:
            secret_name = f"dq-platform/{effective_tenant}/{uuid.uuid4().hex[:12]}"
            try:
                client = DataSourcesService._secrets_client()
                resp = client.create_secret(
                    Name=secret_name,
                    Description=f"DQ Platform credentials for {connection_name} (tenant: {effective_tenant})",
                    SecretString=json.dumps(secret_payload),
                )
                secrets_arn = resp.get("ARN")
                public_meta["_secret_mode"] = "aws_secrets_manager"
                logger.info(f"Stored secret in AWS Secrets Manager: {secrets_arn}")
            except (ClientError, BotoCoreError, Exception) as e:
                logger.warning(f"AWS Secrets Manager unavailable ({e}); using encrypted envelope fallback.")
                public_meta["_secret_mode"] = "encrypted_envelope"
                public_meta["_encrypted_secret"] = _encrypt_local_secret(secret_payload)

        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                """
                INSERT INTO data_sources (
                    connection_name, source_type, secrets_manager_arn, connection_metadata, status
                )
                VALUES (%s, %s, %s, %s::jsonb, 'ACTIVE')
                RETURNING id, connection_name, source_type, secrets_manager_arn, connection_metadata, status, created_at
                """,
                (connection_name, source_type.lower(), secrets_arn, json.dumps(public_meta)),
            )
            row = fetch_one_as_dict(cur)
            return DataSourcesService._sanitize_row(row)

    @staticmethod
    def _sanitize_row(row: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
        if not row:
            return None
        meta = row.get("connection_metadata") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:
                meta = {}
        safe_meta = {k: v for k, v in meta.items() if not k.startswith("_")}
        return {
            "id": row["id"],
            "connection_name": row["connection_name"],
            "source_type": row["source_type"],
            "metadata": safe_meta,
            "secret_storage": meta.get("_secret_mode", "none"),
            "status": row.get("status", "ACTIVE"),
            "created_at": row.get("created_at"),
        }

    @staticmethod
    def list_data_sources(tenant_id: Optional[str] = None) -> list[dict[str, Any]]:
        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                """
                SELECT id, connection_name, source_type, secrets_manager_arn, connection_metadata, status, created_at
                FROM data_sources
                ORDER BY created_at DESC
                """
            )
            rows = fetch_all_as_dicts(cur)
            return [DataSourcesService._sanitize_row(r) for r in rows]

    @staticmethod
    def get_credentials(data_source_id: int, tenant_id: Optional[str] = None) -> tuple[str, dict[str, Any]]:
        """Resolves full connection credentials for a saved data_source_id (tenant-scoped by RLS)."""
        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                """
                SELECT id, source_type, secrets_manager_arn, connection_metadata
                FROM data_sources
                WHERE id = %s
                """,
                (data_source_id,),
            )
            row = fetch_one_as_dict(cur)

        if not row:
            raise ValueError(f"Data source ID {data_source_id} not found for current tenant")

        meta = row.get("connection_metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)

        creds = {k: v for k, v in meta.items() if not k.startswith("_")}
        secret_mode = meta.get("_secret_mode")

        if secret_mode == "aws_secrets_manager" and row.get("secrets_manager_arn"):
            client = DataSourcesService._secrets_client()
            resp = client.get_secret_value(SecretId=row["secrets_manager_arn"])
            creds.update(json.loads(resp["SecretString"]))
        elif secret_mode == "encrypted_envelope" and meta.get("_encrypted_secret"):
            creds.update(_decrypt_local_secret(meta["_encrypted_secret"]))

        return row["source_type"], creds

    @staticmethod
    def delete_data_source(data_source_id: int, tenant_id: Optional[str] = None) -> bool:
        with get_db_cursor(tenant_id) as cur:
            cur.execute(
                "DELETE FROM data_sources WHERE id = %s RETURNING secrets_manager_arn",
                (data_source_id,),
            )
            row = cur.fetchone()
            if not row:
                return False
            arn = row[0]

        if arn:
            try:
                DataSourcesService._secrets_client().delete_secret(
                    SecretId=arn, ForceDeleteWithoutRecovery=True
                )
            except Exception as e:
                logger.warning(f"Could not delete Secrets Manager secret {arn}: {e}")
        return True


data_sources_service = DataSourcesService()
