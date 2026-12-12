from fastapi import APIRouter, HTTPException, Request
from app.models.schemas import (
    StandardResponse,
    AlertChannelCreateRequest,
    AuditScheduleCreateRequest,
)
from app.services.alerts_service import alerts_service

router = APIRouter(prefix="/alerts", tags=["Self-Serve Alerts & Schedules"])


@router.get("/channels", response_model=StandardResponse)
def list_alert_channels(request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        channels = alerts_service.list_channels(tenant_id=tenant_id)
        return StandardResponse(status="success", data=channels)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/channels", response_model=StandardResponse)
def create_alert_channel(req: AlertChannelCreateRequest, request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        channel = alerts_service.create_channel(
            channel_name=req.channel_name,
            channel_type=req.channel_type,
            target=req.target,
            min_severity=req.min_severity,
            tenant_id=tenant_id,
        )
        return StandardResponse(status="success", message="Alert channel saved", data=channel)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/channels/{channel_id}", response_model=StandardResponse)
def delete_alert_channel(channel_id: int, request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        deleted = alerts_service.delete_channel(channel_id, tenant_id=tenant_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Alert channel not found")
        return StandardResponse(status="success", message="Alert channel deleted")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/schedules", response_model=StandardResponse)
def list_audit_schedules(request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        schedules = alerts_service.list_schedules(tenant_id=tenant_id)
        return StandardResponse(status="success", data=schedules)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/schedules", response_model=StandardResponse)
def create_audit_schedule(req: AuditScheduleCreateRequest, request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        schedule = alerts_service.create_schedule(
            data_source_id=req.data_source_id,
            table_name=req.table_name,
            frequency=req.frequency,
            tenant_id=tenant_id,
        )
        return StandardResponse(status="success", message="Audit schedule created", data=schedule)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/schedules/{schedule_id}", response_model=StandardResponse)
def delete_audit_schedule(schedule_id: int, request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        deleted = alerts_service.delete_schedule(schedule_id, tenant_id=tenant_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Audit schedule not found")
        return StandardResponse(status="success", message="Audit schedule deleted")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/schedules/run-due", response_model=StandardResponse)
def run_due_schedules(request: Request):
    """Triggers any due audit schedules (can be called by AWS EventBridge or manually)."""
    try:
        tenant_id = getattr(request.state, "tenant_id", None)
        executed = alerts_service.run_due_schedules(tenant_id=tenant_id)
        return StandardResponse(
            status="success",
            message=f"Executed {len(executed)} due audit schedule(s).",
            data=executed,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
