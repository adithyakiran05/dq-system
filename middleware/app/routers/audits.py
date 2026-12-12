from fastapi import APIRouter, HTTPException, Request, Query
from typing import Optional
from app.models.schemas import (
    StandardResponse,
    AuditRunRequest,
    BatchAuditRunRequest
)
from app.services.audit_service import audit_service
from app.services.data_sources_service import data_sources_service
from app.connectors import ConnectorError, ReadOnlyViolationError

router = APIRouter(prefix="/audits", tags=["Automated Pushdown Audits"])


def _resolve_audit_target(req, tenant_id: str) -> tuple[str, dict]:
    if req.data_source_id and not req.credentials:
        return data_sources_service.get_credentials(req.data_source_id, tenant_id=tenant_id)
    if not req.source_type or not req.credentials:
        raise HTTPException(
            status_code=400,
            detail="Provide either (source_type + credentials) or a saved data_source_id.",
        )
    return req.source_type, req.credentials


@router.post("/run", response_model=StandardResponse)
def run_table_audit(req: AuditRunRequest, request: Request):
    """
    Executes an automated pushdown audit for a table:
    Queries active rules for this tenant, evaluates them natively in the customer's warehouse,
    and logs violations and audit run telemetry into the central RDS PostgreSQL database.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        source_type, credentials = _resolve_audit_target(req, tenant_id)
        result = audit_service.run_table_audit(
            source_type=source_type,
            credentials=credentials,
            table_name=req.table_name,
            schema_name=req.schema_name,
            data_source_id=req.data_source_id,
            tenant_id=tenant_id
        )
        return StandardResponse(
            status="success",
            message=f"Audit completed for table '{req.table_name}' with {result['total_violations_found']} violation(s).",
            data=result
        )
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ReadOnlyViolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to execute audit: {str(e)}")

@router.post("/run-batch", response_model=StandardResponse)
def run_batch_audit(req: BatchAuditRunRequest, request: Request):
    """
    Executes pushdown audits across multiple tables in a single run.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        source_type, credentials = _resolve_audit_target(req, tenant_id)
        tables = req.tables or []
        
        batch_results = []
        total_eval = 0
        total_viol = 0

        for tbl in tables:
            res = audit_service.run_table_audit(
                source_type=source_type,
                credentials=credentials,
                table_name=tbl,
                schema_name=req.schema_name,
                data_source_id=req.data_source_id,
                tenant_id=tenant_id
            )
            total_eval += res.get("total_rules_evaluated", 0)
            total_viol += res.get("total_violations_found", 0)
            batch_results.append(res)

        return StandardResponse(
            status="success",
            message=f"Batch audit completed across {len(tables)} tables: {total_viol} total violation(s) found.",
            data={
                "tables_audited": len(tables),
                "total_rules_evaluated": total_eval,
                "total_violations_found": total_viol,
                "table_reports": batch_results
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Batch audit failed: {str(e)}")

@router.get("/history", response_model=StandardResponse)
def get_audit_history(request: Request, limit: int = Query(default=20, le=100)):
    """
    Fetches the audit history and execution duration stats for the current tenant.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        history = audit_service.get_audit_history(limit=limit, tenant_id=tenant_id)
        return StandardResponse(
            status="success",
            message=f"Retrieved {len(history)} audit run records",
            data=history
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/summary", response_model=StandardResponse)
def get_audit_summary(request: Request):
    """Returns aggregated outlier rates and violation distributions for charts."""
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        summary = audit_service.get_audit_summary(tenant_id=tenant_id)
        return StandardResponse(status="success", data=summary)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/violations", response_model=StandardResponse)
def get_violations(
    request: Request,
    table_name: Optional[str] = Query(default=None),
    limit: int = Query(default=100, le=500)
):
    """
    Fetches detected violations and offending values for the current tenant.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        violations = audit_service.get_violations(
            table_name=table_name,
            limit=limit,
            tenant_id=tenant_id
        )
        return StandardResponse(
            status="success",
            message=f"Retrieved {len(violations)} violation records",
            data=violations
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
