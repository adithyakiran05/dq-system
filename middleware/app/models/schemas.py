from typing import Any, Optional, Union
from pydantic import BaseModel, Field

# ----------------- Rules Schemas -----------------
class RuleApproveRequest(BaseModel):
    rule_id: int

class RuleApproveAllRequest(BaseModel):
    rule_ids: list[int]

class RuleRejectRequest(BaseModel):
    rule_id: int

class RuleRejectAllRequest(BaseModel):
    rule_ids: list[int]

class RuleUpdateRequest(BaseModel):
    rule_id: int
    rule_config: Union[dict[str, Any], str]

class ActiveRuleUpdateRequest(BaseModel):
    rule_config: Union[dict[str, Any], str]
    severity: Optional[str] = None

# ----------------- Config Schemas -----------------
class ConfigSaveRequest(BaseModel):
    config_text: str

class ConfigDeleteRequest(BaseModel):
    config_id: int

class PresignedUrlRequest(BaseModel):
    filename: Optional[str] = None
    contentType: Optional[str] = "application/pdf"

# ----------------- Database Insert Schemas -----------------
class DatabaseInsertRequest(BaseModel):
    tableName: str
    payload: dict[str, Any]

# ----------------- Generic Responses -----------------
class StandardResponse(BaseModel):
    status: str = "success"
    message: Optional[str] = None
    data: Optional[Any] = None

class ErrorResponse(BaseModel):
    status: str = "error"
    message: str
    detail: Optional[str] = None


# ----------------- Multi-Source Connector Schemas -----------------
class ConnectionTestRequest(BaseModel):
    source_type: str
    credentials: dict[str, Any]

class FetchSchemaRequest(BaseModel):
    source_type: Optional[str] = None
    credentials: Optional[dict[str, Any]] = None
    data_source_id: Optional[int] = None
    schema_name: Optional[str] = None

class FetchSampleRequest(BaseModel):
    source_type: Optional[str] = None
    credentials: Optional[dict[str, Any]] = None
    data_source_id: Optional[int] = None
    table_name: str
    schema_name: Optional[str] = None
    limit: Optional[int] = 25

class PushdownProfileRequest(BaseModel):
    source_type: Optional[str] = None
    credentials: Optional[dict[str, Any]] = None
    data_source_id: Optional[int] = None
    table_name: str
    column_name: str
    data_type: str
    schema_name: Optional[str] = None

class ProfileSourceRequest(BaseModel):
    source_type: Optional[str] = None
    credentials: Optional[dict[str, Any]] = None
    data_source_id: Optional[int] = None
    schema_name: Optional[str] = None

class PushdownAssertionRequest(BaseModel):
    source_type: Optional[str] = None
    credentials: Optional[dict[str, Any]] = None
    data_source_id: Optional[int] = None
    table_name: str
    column_name: str
    rule_type: str
    rule_config: dict[str, Any]
    schema_name: Optional[str] = None

# ----------------- Saved Data Sources Schemas -----------------
class DataSourceCreateRequest(BaseModel):
    connection_name: str
    source_type: str
    credentials: dict[str, Any]

# ----------------- Auth & Tenant Onboarding Schemas -----------------
class SignupRequest(BaseModel):
    organization_name: str
    email: str
    password: str
    full_name: Optional[str] = None

class ConfirmSignupRequest(BaseModel):
    email: str
    code: str

class LoginRequest(BaseModel):
    email: str
    password: str

# ----------------- Audit Runner Schemas -----------------
class AuditRunRequest(BaseModel):
    source_type: Optional[str] = None
    credentials: Optional[dict[str, Any]] = None
    table_name: str
    schema_name: Optional[str] = None
    data_source_id: Optional[int] = None

class BatchAuditRunRequest(BaseModel):
    source_type: Optional[str] = None
    credentials: Optional[dict[str, Any]] = None
    tables: Optional[list[str]] = None
    schema_name: Optional[str] = None
    data_source_id: Optional[int] = None

# ----------------- Self-Serve Alerts & Schedules Schemas -----------------
class AlertChannelCreateRequest(BaseModel):
    channel_name: str
    channel_type: str = "slack"  # 'slack' | 'webhook' | 'email'
    target: str
    min_severity: str = "HIGH"

class AuditScheduleCreateRequest(BaseModel):
    data_source_id: int
    table_name: str
    frequency: str = "daily"  # 'hourly' | 'daily' | 'weekly'
