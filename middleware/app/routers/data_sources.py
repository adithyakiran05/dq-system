from fastapi import APIRouter, HTTPException, Request
from app.models.schemas import StandardResponse, DataSourceCreateRequest
from app.services.data_sources_service import data_sources_service
from app.connectors import ConnectorFactory, ConnectorError

router = APIRouter(prefix="/data-sources", tags=["Saved Data Sources"])


@router.get("", response_model=StandardResponse)
def list_data_sources(request: Request):
    """Lists all saved customer warehouse connections for the current tenant."""
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        sources = data_sources_service.list_data_sources(tenant_id=tenant_id)
        return StandardResponse(
            status="success",
            message=f"Retrieved {len(sources)} saved data source(s)",
            data=sources,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list data sources: {str(e)}")


@router.post("", response_model=StandardResponse)
def create_data_source(req: DataSourceCreateRequest, request: Request):
    """Tests connectivity and saves an encrypted customer data source under tenant RLS."""
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        connector = ConnectorFactory.create(req.source_type, req.credentials)
        test_res = connector.test_connection()
        if not test_res.get("success"):
            raise HTTPException(
                status_code=400,
                detail=f"Connection test failed: {test_res.get('message', 'Unknown error')}",
            )

        saved = data_sources_service.save_data_source(
            connection_name=req.connection_name,
            source_type=req.source_type,
            credentials=req.credentials,
            tenant_id=tenant_id,
        )
        return StandardResponse(
            status="success",
            message=f"Data source '{req.connection_name}' verified and saved securely.",
            data=saved,
        )
    except HTTPException:
        raise
    except ConnectorError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save data source: {str(e)}")


@router.post("/{source_id}/test", response_model=StandardResponse)
def test_saved_data_source(source_id: int, request: Request):
    """Tests connectivity of an already-saved data source using its encrypted credentials."""
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        source_type, creds = data_sources_service.get_credentials(source_id, tenant_id=tenant_id)
        connector = ConnectorFactory.create(source_type, creds)
        res = connector.test_connection()
        return StandardResponse(
            status="success" if res.get("success") else "error",
            message=res.get("message"),
            data=res,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to test saved data source: {str(e)}")


@router.delete("/{source_id}", response_model=StandardResponse)
def delete_data_source(source_id: int, request: Request):
    """Deletes a saved data source for the current tenant."""
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        deleted = data_sources_service.delete_data_source(source_id, tenant_id=tenant_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Data source {source_id} not found")
        return StandardResponse(status="success", message=f"Data source {source_id} deleted")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete data source: {str(e)}")
