from fastapi import APIRouter, HTTPException, Request, status
from app.models.schemas import StandardResponse, SignupRequest, ConfirmSignupRequest, LoginRequest
from app.services.auth_service import auth_service

router = APIRouter(prefix="/auth", tags=["AWS Cognito Authentication"])


@router.post("/signup", response_model=StandardResponse)
def signup(req: SignupRequest):
    """Registers a new organization and admin user in AWS Cognito (sends 6-digit verification email)."""
    try:
        result = auth_service.signup(
            organization_name=req.organization_name,
            email=req.email,
            password=req.password,
            full_name=req.full_name,
        )
        return StandardResponse(
            status="success",
            message=f"Verification code sent to {result['email']}. Confirm to activate workspace '{result['organization']['name']}'.",
            data=result,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Signup failed: {str(e)}")


@router.post("/confirm", response_model=StandardResponse)
def confirm_signup(req: ConfirmSignupRequest):
    """Confirms a user's email with the 6-digit AWS Cognito verification code."""
    try:
        result = auth_service.confirm_signup(email=req.email, code=req.code)
        return StandardResponse(
            status="success",
            message="Email confirmed! You can now sign in to your workspace.",
            data=result,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Confirmation failed: {str(e)}")


@router.post("/login", response_model=StandardResponse)
def login(req: LoginRequest):
    """Authenticates via AWS Cognito USER_PASSWORD_AUTH and returns the Cognito IdToken."""
    try:
        result = auth_service.login(email=req.email, password=req.password)
        return StandardResponse(
            status="success",
            message="Authenticated via AWS Cognito.",
            data=result,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Login failed: {str(e)}")


@router.get("/me", response_model=StandardResponse)
def get_me(request: Request):
    """Returns the currently authenticated Cognito user and organization."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    tenant_id = getattr(request.state, "tenant_id", "default")
    org_name = auth_service.get_org_name(tenant_id)
    return StandardResponse(
        status="success",
        data={
            "user": {
                "sub": user_id,
                "email": getattr(request.state, "user_email", None),
                "full_name": getattr(request.state, "user_name", None),
                "role": getattr(request.state, "user_role", "admin"),
                "tenant_id": tenant_id,
            },
            "organization": {
                "tenant_id": tenant_id,
                "name": org_name,
            },
        },
    )
