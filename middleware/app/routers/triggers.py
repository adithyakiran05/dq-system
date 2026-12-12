from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Body, Request, HTTPException
from app.models.schemas import StandardResponse
from app.services.agent_service import agent_service
from app.services.data_sources_service import data_sources_service
from app.services.database_service import database_service
from app.services.audit_service import audit_service
from app.connectors import ConnectorFactory

router = APIRouter(prefix="/triggers", tags=["Autonomous Triggers"])


@router.post("/profiler", response_model=StandardResponse)
def trigger_profiler(request: Request, body: Optional[dict] = Body(default=None)):
    """
    Runs pushdown profiling across the tenant's saved data sources (or a specific data_source_id)
    and persists column stats into dq_profiles under RLS.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        req_source_id = (body or {}).get("data_source_id")

        sources = data_sources_service.list_data_sources(tenant_id=tenant_id)
        if req_source_id is not None:
            sources = [s for s in sources if s["id"] == int(req_source_id)]
        if not sources:
            raise HTTPException(
                status_code=400,
                detail="No saved data sources found. Connect and save a database first.",
            )

        total_tables = 0
        total_cols = 0
        for src in sources:
            src_type, creds = data_sources_service.get_credentials(src["id"], tenant_id=tenant_id)
            connector = ConnectorFactory.create(src_type, creds)
            with connector.open_session():
                tables = connector.fetch_tables()
                for tbl in tables:
                    t_name = tbl["table_name"] if isinstance(tbl, dict) else tbl
                    cols = connector.fetch_columns(table_name=t_name)
                    total_tables += 1
                    for col in cols:
                        try:
                            stats = connector.compute_column_stats(
                                table_name=t_name,
                                column_name=col.get("column_name"),
                                data_type=col.get("data_type", "text"),
                            )
                            stats.setdefault("table_name", t_name)
                            stats.setdefault("column_name", col.get("column_name"))
                            stats.setdefault("data_type", col.get("data_type", "text"))
                            database_service.save_profile(stats, tenant_id=tenant_id, data_source_id=src["id"])
                            total_cols += 1
                        except Exception:
                            continue

        return StandardResponse(
            status="success",
            message=f"Profiled {total_cols} columns across {total_tables} table(s).",
            data={"tables_profiled": total_tables, "columns_profiled": total_cols},
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/checker", response_model=StandardResponse)
def trigger_checker(request: Request, body: Optional[dict] = Body(default=None)):
    """
    Executes pushdown audits across all active rules for the tenant's saved data sources.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        sources = data_sources_service.list_data_sources(tenant_id=tenant_id)
        if not sources:
            raise HTTPException(
                status_code=400,
                detail="No saved data sources found for this workspace.",
            )

        total_eval = 0
        total_viol = 0
        runs = []
        for src in sources:
            src_type, creds = data_sources_service.get_credentials(src["id"], tenant_id=tenant_id)
            profiles = database_service.get_profiles_grouped(tenant_id=tenant_id, data_source_id=src["id"])
            for table_name in profiles.keys():
                report = audit_service.run_table_audit(
                    source_type=src_type,
                    credentials=creds,
                    table_name=table_name,
                    data_source_id=src["id"],
                    tenant_id=tenant_id,
                )
                total_eval += report.get("total_rules_evaluated", 0)
                total_viol += report.get("total_violations_found", 0)
                runs.append(report)

        return StandardResponse(
            status="success",
            message=f"Audit complete: evaluated {total_eval} rule(s), found {total_viol} violation(s).",
            data={"total_rules_evaluated": total_eval, "total_violations_found": total_viol, "runs": runs},
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/agent", response_model=StandardResponse)
async def trigger_agent(
    request: Request,
    background_tasks: BackgroundTasks,
    body: Optional[dict] = Body(default=None),
):
    """
    Triggers native Bedrock/Groq rule synthesis directly inside ECS Middleware
    scoped to the caller's Cognito tenant_id.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        data_source_id = (body or {}).get("data_source_id")
        table_name = (body or {}).get("table_name")

        profiles, _ = agent_service.get_synthesis_inputs(
            tenant_id=tenant_id,
            data_source_id=int(data_source_id) if data_source_id is not None else None,
            table_name=table_name,
        )
        if not profiles:
            raise HTTPException(
                status_code=400,
                detail="No profiled columns found for this workspace. Run 'Profile All Tables' in Database first.",
            )

        background_tasks.add_task(
            agent_service.synthesize_rules_background,
            tenant_id,
            int(data_source_id) if data_source_id is not None else None,
            table_name,
        )
        return StandardResponse(
            status="success",
            message=f"AI Rule Synthesis started for {len(profiles)} profiled column(s). Rules will appear shortly.",
            data={"columns_queued": len(profiles), "tenant_id": tenant_id},
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
