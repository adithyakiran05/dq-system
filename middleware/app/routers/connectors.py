from fastapi import APIRouter, HTTPException, Request
from app.models.schemas import (
    StandardResponse,
    ConnectionTestRequest,
    FetchSchemaRequest,
    FetchSampleRequest,
    PushdownProfileRequest,
    ProfileSourceRequest,
    PushdownAssertionRequest
)
from app.connectors import ConnectorFactory, ConnectorError, ReadOnlyViolationError
from app.services.data_sources_service import data_sources_service
from app.services.database_service import database_service

router = APIRouter(prefix="/connectors", tags=["Multi-Source Connectors"])


def _resolve_connector(req, request: Request):
    tenant_id = getattr(request.state, "tenant_id", "default")
    if getattr(req, "data_source_id", None) and not req.credentials:
        source_type, creds = data_sources_service.get_credentials(req.data_source_id, tenant_id=tenant_id)
        return source_type, ConnectorFactory.create(source_type, creds)
    if not req.source_type or not req.credentials:
        raise HTTPException(
            status_code=400,
            detail="Provide either (source_type + credentials) or a saved data_source_id.",
        )
    return req.source_type, ConnectorFactory.create(req.source_type, req.credentials)

@router.get("/supported", response_model=StandardResponse)
def get_supported_connectors():
    """
    Returns specifications of all supported database engines and their
    required connection fields for frontend dynamic form rendering.
    """
    sources = ConnectorFactory.get_supported_sources()
    return StandardResponse(
        status="success",
        message="Retrieved supported database connectors",
        data=sources
    )

@router.post("/test", response_model=StandardResponse)
def test_connection(req: ConnectionTestRequest):
    """
    Tests connectivity to a customer data warehouse and validates read-only access.
    """
    try:
        connector = ConnectorFactory.create(req.source_type, req.credentials)
        res = connector.test_connection()
        status = "success" if res.get("success") else "error"
        return StandardResponse(status=status, message=res.get("message"), data=res)
    except ConnectorError as e:
        return StandardResponse(status="error", message=str(e), data={"success": False, "message": str(e)})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected connection error: {str(e)}")

@router.post("/tables", response_model=StandardResponse)
def fetch_tables(req: FetchSchemaRequest, request: Request):
    """
    Fetches the list of tables from the customer data warehouse.
    """
    try:
        source_type, connector = _resolve_connector(req, request)
        tables = connector.fetch_tables(schema=req.schema_name)
        return StandardResponse(
            status="success",
            message=f"Retrieved {len(tables)} tables from {source_type}",
            data=tables
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch tables: {str(e)}")

@router.post("/columns", response_model=StandardResponse)
def fetch_columns(req: FetchSampleRequest, request: Request):
    """
    Fetches the schema and column definitions for a given table.
    """
    try:
        _, connector = _resolve_connector(req, request)
        columns = connector.fetch_columns(table_name=req.table_name, schema=req.schema_name)
        return StandardResponse(
            status="success",
            message=f"Retrieved {len(columns)} columns for table '{req.table_name}'",
            data=columns
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch columns: {str(e)}")

@router.post("/sample", response_model=StandardResponse)
def fetch_sample(req: FetchSampleRequest, request: Request):
    """
    Fetches a small sample of records from the target table.
    """
    try:
        _, connector = _resolve_connector(req, request)
        sample = connector.fetch_sample(table_name=req.table_name, schema=req.schema_name, limit=req.limit or 25)
        return StandardResponse(
            status="success",
            message=f"Retrieved {len(sample)} sample records from table '{req.table_name}'",
            data=sample
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ReadOnlyViolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch sample records: {str(e)}")

@router.post("/profile", response_model=StandardResponse)
def pushdown_profile(req: PushdownProfileRequest, request: Request):
    """
    Executes a pushdown aggregation query directly on the customer's warehouse
    to calculate column statistical distributions without moving raw data.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        _, connector = _resolve_connector(req, request)
        stats = connector.compute_column_stats(
            table_name=req.table_name,
            column_name=req.column_name,
            data_type=req.data_type,
            schema=req.schema_name
        )
        stats.setdefault("table_name", req.table_name)
        stats.setdefault("column_name", req.column_name)
        stats.setdefault("data_type", req.data_type)
        database_service.save_profile(stats, tenant_id=tenant_id, data_source_id=req.data_source_id)
        return StandardResponse(
            status="success",
            message=f"Pushdown profiling completed for {req.table_name}.{req.column_name}",
            data=stats
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ReadOnlyViolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Pushdown profiling failed: {str(e)}")

@router.post("/assert", response_model=StandardResponse)
def pushdown_assertion(req: PushdownAssertionRequest, request: Request):
    """
    Executes a pushdown rule check directly inside the customer warehouse.
    Only violation counts and a few sample offending IDs/values are returned.
    """
    try:
        _, connector = _resolve_connector(req, request)
        result = connector.execute_pushdown_assertion(
            table_name=req.table_name,
            column_name=req.column_name,
            rule_type=req.rule_type,
            rule_config=req.rule_config,
            schema=req.schema_name
        )
        return StandardResponse(
            status="success",
            message="Pushdown assertion executed successfully",
            data=result
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ReadOnlyViolationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Pushdown assertion failed: {str(e)}")


@router.post("/profile-source", response_model=StandardResponse)
def profile_entire_source(req: ProfileSourceRequest, request: Request):
    """
    Profiles all tables and columns in a connected customer data source via pushdown SQL
    and saves the statistical summaries into dq_profiles under the tenant's RLS scope.
    """
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        _, connector = _resolve_connector(req, request)
        tables_profiled = 0
        columns_profiled = 0
        active_table_names = []
        with connector.open_session():
            tables = connector.fetch_tables(schema=req.schema_name)
            for tbl in tables:
                t_name = tbl["table_name"] if isinstance(tbl, dict) else tbl
                active_table_names.append(t_name)
                cols = connector.fetch_columns(table_name=t_name, schema=req.schema_name)
                tables_profiled += 1
                for col in cols:
                    c_name = col.get("column_name")
                    c_type = col.get("data_type", "text")
                    try:
                        stats = connector.compute_column_stats(
                            table_name=t_name,
                            column_name=c_name,
                            data_type=c_type,
                            schema=req.schema_name,
                        )
                        stats.setdefault("table_name", t_name)
                        stats.setdefault("column_name", c_name)
                        stats.setdefault("data_type", c_type)
                        database_service.save_profile(stats, tenant_id=tenant_id, data_source_id=req.data_source_id)
                        columns_profiled += 1
                    except Exception:
                        continue
        database_service.cleanup_stale_profiles(req.data_source_id, active_table_names, tenant_id=tenant_id)

        return StandardResponse(
            status="success",
            message=f"Profiled {columns_profiled} columns across {tables_profiled} tables.",
            data={"tables_profiled": tables_profiled, "columns_profiled": columns_profiled},
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Source profiling failed: {str(e)}")

