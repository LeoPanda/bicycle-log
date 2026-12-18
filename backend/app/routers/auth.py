from fastapi import APIRouter, Depends

from app.core.auth import AuthenticatedUser, get_current_user
from app.schemas.auth import AuthMeResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me", response_model=AuthMeResponse)
def get_auth_me(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthMeResponse:
    """Return authenticated user profile and active auth mode."""
    return AuthMeResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        auth_mode=current_user.auth_mode,
    )
