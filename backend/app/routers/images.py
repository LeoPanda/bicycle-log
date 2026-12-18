from fastapi import APIRouter, Depends, Response

from app.core.auth import get_current_user
from app.services.image_service import load_image_for_proxy

router = APIRouter(
    prefix="/api/images",
    tags=["images"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/{object_path:path}")
def get_protected_image(object_path: str):
    """Serve private GCS or local stay images behind IAP authentication."""
    content, media_type = load_image_for_proxy(object_path)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=86400"},
    )
