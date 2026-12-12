import io
import uuid
import logging
from fastapi import APIRouter, File, Request, UploadFile, HTTPException
from pypdf import PdfReader
from app.services.configs_service import configs_service
from app.services.aws_service import aws_service
from app.config import settings
from app.models.schemas import (
    StandardResponse,
    ConfigSaveRequest,
    ConfigDeleteRequest,
    PresignedUrlRequest
)

logger = logging.getLogger("middleware.router.configs")
router = APIRouter(prefix="/configs", tags=["Configurations"])

@router.get("", response_model=StandardResponse)
def list_configs(request: Request):
    tenant_id = getattr(request.state, "tenant_id", "default")
    try:
        configs = configs_service.list_configs(tenant_id=tenant_id)
        return StandardResponse(status="success", data=configs)
    except Exception as e:
        logger.warning(f"Could not reach RDS database for configs: {e}")
        return StandardResponse(
            status="db_offline",
            message=f"AWS RDS Database unreachable: {str(e)}",
            data=[]
        )

@router.post("", response_model=StandardResponse)
def save_config(body: ConfigSaveRequest, request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        config_id = configs_service.save_config(body.config_text, tenant_id=tenant_id)
        return StandardResponse(status="success", message="Configuration saved", data={"id": config_id})
    except Exception as e:
        return StandardResponse(status="error", message=str(e))

@router.delete("/{config_id}", response_model=StandardResponse)
def delete_config_by_id(config_id: int, request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        configs_service.delete_config(config_id, tenant_id=tenant_id)
        return StandardResponse(status="success", message="Configuration deleted")
    except Exception as e:
        return StandardResponse(status="error", message=str(e))

@router.post("/delete", response_model=StandardResponse)
def delete_config_post(body: ConfigDeleteRequest, request: Request):
    try:
        tenant_id = getattr(request.state, "tenant_id", "default")
        configs_service.delete_config(body.config_id, tenant_id=tenant_id)
        return StandardResponse(status="success", message="Configuration deleted")
    except Exception as e:
        return StandardResponse(status="error", message=str(e))

@router.post("/presigned-url", response_model=StandardResponse)
def get_presigned_url(body: PresignedUrlRequest):
    try:
        result = aws_service.generate_presigned_upload_url(
            filename=body.filename,
            content_type=body.contentType
        )
        return StandardResponse(status="success", data=result)
    except Exception as e:
        return StandardResponse(status="error", message=str(e))


@router.post("/upload", response_model=StandardResponse)
async def upload_config_file(request: Request, file: UploadFile = File(...)):
    """
    Uploads and parses a domain policy file (.pdf, .txt, .md, .csv) directly in middleware,
    archives it to tenant-scoped S3 (best-effort), and saves extracted rules to dq_custom_configs under RLS.
    """
    tenant_id = getattr(request.state, "tenant_id", "default")
    filename = file.filename or "policy.txt"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("pdf", "txt", "md", "csv"):
        raise HTTPException(status_code=400, detail="Unsupported file type. Upload .pdf, .txt, .md, or .csv.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File exceeds 5MB limit.")

    try:
        if ext == "pdf":
            reader = PdfReader(io.BytesIO(raw_bytes))
            extracted = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        else:
            extracted = raw_bytes.decode("utf-8", errors="replace").strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse file content: {str(e)}")

    if not extracted:
        raise HTTPException(status_code=400, detail="No readable text found in uploaded file.")

    # Best-effort tenant-partitioned S3 archive
    if aws_service.s3_client and settings.S3_BUCKET_NAME:
        try:
            s3_key = f"tenants/{tenant_id}/configs/{uuid.uuid4().hex[:8]}-{filename}"
            aws_service.s3_client.put_object(
                Bucket=settings.S3_BUCKET_NAME,
                Key=s3_key,
                Body=raw_bytes,
                ContentType=file.content_type or "application/octet-stream",
            )
        except Exception as s3_err:
            logger.warning(f"S3 archive skipped: {s3_err}")

    labeled_text = f"[Uploaded Policy: {filename}]\n{extracted}"
    config_id = configs_service.save_config(labeled_text, tenant_id=tenant_id)
    return StandardResponse(
        status="success",
        message=f"Parsed and saved policy from '{filename}'.",
        data={"id": config_id, "filename": filename, "chars": len(extracted)},
    )
