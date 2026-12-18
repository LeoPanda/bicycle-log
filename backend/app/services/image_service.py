import io
import logging
import mimetypes
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, BinaryIO, Dict, List, Set, Tuple, Union

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps
from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import RESOLVED_DB_PATH
from app.models.stay_log import StayLogImage
from app.services.image_security import (
    extract_gcs_object_path,
    normalize_image_url,  # noqa: F401 - re-exported for callers
    sanitize_filename_stem,
    validate_external_image_url,  # noqa: F401 - re-exported for callers
    validate_image_object_path,
)

logger = logging.getLogger("app.services.image")

MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_IMAGE_PIXELS = 25_000_000
UPLOAD_CHUNK_SIZE = 64 * 1024

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError as e:
    logger.debug(f"pillow_heif not available, HEIC support disabled: {e}")

_BASE_DATA_DIR = os.path.dirname(RESOLVED_DB_PATH) if RESOLVED_DB_PATH else "./data"
UPLOAD_DIR = os.path.join(_BASE_DATA_DIR or ".", "uploads")


class ImageTooLargeError(ValueError):
    """Raised when an uploaded image exceeds MAX_IMAGE_UPLOAD_BYTES."""


def should_use_gcs() -> bool:
    return bool(settings.GCS_BUCKET_NAME_IMAGES) and (
        settings.ENV == "production" or bool(os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))
    )


def _get_gcs_bucket():
    from google.cloud import storage

    client = storage.Client()
    return client.bucket(settings.GCS_BUCKET_NAME_IMAGES)


async def read_upload_bytes_with_limit(
    upload_file: UploadFile,
    max_bytes: int = MAX_IMAGE_UPLOAD_BYTES,
) -> bytes:
    """Stream upload file in chunks and reject immediately once max_bytes is exceeded."""
    buffer = bytearray()
    while True:
        chunk = await upload_file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise ImageTooLargeError(
                f"アップロード画像サイズが上限 ({max_bytes // (1024 * 1024)}MB) を超過しています。"
            )
    return bytes(buffer)


def optimize_and_save_image(file_obj_or_bytes: Union[BinaryIO, bytes], filename: str) -> str:
    """Center crop to 700x700 square, compress to WebP 80%, and save to GCS or local storage."""
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    if isinstance(file_obj_or_bytes, bytes):
        if not file_obj_or_bytes:
            raise ValueError("アップロードされたファイルが空です。")
        if len(file_obj_or_bytes) > MAX_IMAGE_UPLOAD_BYTES:
            raise ImageTooLargeError("アップロード画像サイズが上限 (10MB) を超過しています。")
        file_stream: Union[BinaryIO, io.BytesIO] = io.BytesIO(file_obj_or_bytes)
    else:
        file_stream = file_obj_or_bytes
        if hasattr(file_stream, "seek"):
            try:
                file_stream.seek(0)
            except Exception as e:
                logger.debug(f"Stream seek failed: {e}")

    try:
        img: Image.Image = Image.open(file_stream)
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise ValueError("画像の画素数が上限 (25,000,000 ピクセル) を超過しています。")
    except Image.DecompressionBombError as e:
        logger.warning(f"Image decompression bomb blocked for '{filename}': {e}")
        raise ValueError("画像の画素数が上限 (25,000,000 ピクセル) を超過しています。")
    except ValueError:
        raise
    except Exception as e:
        logger.warning(f"Failed to identify image file '{filename}': {e}")
        raise ValueError("有効な画像ファイル（JPEG, PNG, WebP, HEIC等）を指定してください。")

    try:
        transposed = ImageOps.exif_transpose(img)
        if transposed is not None:
            img = transposed
    except Exception as e:
        logger.debug(f"exif_transpose skipped: {e}")

    width, height = img.size
    min_dim = min(width, height)
    left = (width - min_dim) / 2
    top = (height - min_dim) / 2
    img_cropped = img.crop((left, top, (width + min_dim) / 2, (height + min_dim) / 2))
    img_resized = img_cropped.resize((700, 700), Image.Resampling.LANCZOS)

    buffer = io.BytesIO()
    if img_resized.mode != "RGB":
        img_resized = img_resized.convert("RGB")
    img_resized.save(buffer, format="WEBP", quality=80)
    buffer.seek(0)

    safe_stem = sanitize_filename_stem(filename)
    unique_filename = f"{uuid.uuid4().hex}_{safe_stem}.webp"

    if should_use_gcs():
        object_path = f"stay_images/{unique_filename}"
        try:
            bucket = _get_gcs_bucket()
            blob = bucket.blob(object_path)
            blob.upload_from_file(buffer, content_type="image/webp")
            gcs_uri = f"gcs://{object_path}"
            logger.info(f"Uploaded optimized image to GCS: {gcs_uri}")
            return gcs_uri
        except Exception as e:
            if settings.ENV == "production":
                logger.error(f"GCS upload failed in production: {e}")
                raise RuntimeError(f"GCS image upload failed: {e}") from e
            logger.warning(f"GCS upload failed, falling back to local storage: {e}")

    local_path = os.path.join(UPLOAD_DIR, unique_filename)
    with open(local_path, "wb") as f:
        f.write(buffer.getvalue())

    local_url = f"/static/uploads/{unique_filename}"
    logger.info(f"Saved optimized image locally: {local_url}")
    return local_url


def _resolve_local_upload_candidates(clean_path: str) -> List[str]:
    real_upload_dir = os.path.realpath(UPLOAD_DIR)
    candidates = [os.path.join(real_upload_dir, clean_path)]
    if clean_path.startswith("stay_images/"):
        candidates.append(os.path.join(real_upload_dir, clean_path[len("stay_images/") :]))
    safe_paths: List[str] = []
    for cand in candidates:
        real_cand = os.path.realpath(cand)
        if os.path.commonpath([real_upload_dir, real_cand]) == real_upload_dir:
            safe_paths.append(real_cand)
    return safe_paths


def load_image_for_proxy(object_path: str) -> Tuple[bytes, str]:
    """Load image bytes and media type from private GCS bucket or local uploads directory."""
    clean_path = validate_image_object_path(object_path)

    if should_use_gcs():
        try:
            bucket = _get_gcs_bucket()
            blob = bucket.blob(clean_path)
            if blob.exists():
                content = blob.download_as_bytes()
                media_type = blob.content_type or mimetypes.guess_type(clean_path)[0] or "image/webp"
                return content, media_type
        except Exception as e:
            logger.warning(f"GCS proxy read failed for '{clean_path}': {e}")

    for local_cand in _resolve_local_upload_candidates(clean_path):
        if os.path.isfile(local_cand):
            with open(local_cand, "rb") as f:
                content = f.read()
            media_type = mimetypes.guess_type(local_cand)[0] or "image/webp"
            return content, media_type

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")


def delete_image_file(image_url: str) -> bool:
    """Delete physical image file from GCS or local uploads after DB commit."""
    if not image_url:
        return False
    url = image_url.strip()

    obj_path = extract_gcs_object_path(url)
    if obj_path:
        if should_use_gcs():
            try:
                from google.api_core.exceptions import NotFound

                bucket = _get_gcs_bucket()
                blob = bucket.blob(obj_path)
                blob.delete()
                return True
            except NotFound:
                return True
            except Exception as e:
                logger.warning(f"Failed to delete GCS image '{obj_path}': {e}")
                return False

        for local_cand in _resolve_local_upload_candidates(obj_path):
            if os.path.isfile(local_cand):
                try:
                    os.remove(local_cand)
                except OSError as e:
                    logger.warning(f"Failed to remove local image '{local_cand}': {e}")
                    return False
        return True

    if url.startswith("/static/uploads/"):
        rel = url[len("/static/uploads/") :].lstrip("/")
        try:
            clean_rel = validate_image_object_path(rel)
        except HTTPException:
            return False
        for local_cand in _resolve_local_upload_candidates(clean_rel):
            if os.path.isfile(local_cand):
                try:
                    os.remove(local_cand)
                except OSError as e:
                    logger.warning(f"Failed to remove local image '{local_cand}': {e}")
                    return False
        return True

    return False


def cleanup_orphan_images(
    session: Session,
    dry_run: bool = True,
    min_age_hours: int = 24,
    limit: int = 100,
) -> Dict[str, Any]:
    """Detect and optionally delete orphan image files unreferenced by stay_log_images."""
    db_urls = session.exec(select(StayLogImage.image_url)).all()
    referenced_gcs: Set[str] = set()
    referenced_local: Set[str] = set()

    for raw_url in db_urls:
        if not raw_url:
            continue
        url = raw_url.strip()
        obj_path = extract_gcs_object_path(url)
        if obj_path:
            referenced_gcs.add(obj_path)
            referenced_local.add(obj_path)
            if obj_path.startswith("stay_images/"):
                referenced_local.add(obj_path[len("stay_images/") :])
        elif url.startswith("/static/uploads/"):
            rel = url[len("/static/uploads/") :].lstrip("/")
            referenced_local.add(rel)

    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(hours=min_age_hours)
    scanned_count = 0
    orphan_paths: List[str] = []
    deleted_count = 0
    skipped_recent_count = 0

    if os.path.isdir(UPLOAD_DIR):
        for root_dir, _, files in os.walk(UPLOAD_DIR):
            for fname in sorted(files):
                if fname.startswith("."):
                    continue
                full_path = os.path.join(root_dir, fname)
                rel_path = os.path.relpath(full_path, UPLOAD_DIR).replace(os.sep, "/")
                scanned_count += 1
                if rel_path in referenced_local:
                    continue
                mtime = datetime.fromtimestamp(os.path.getmtime(full_path), tz=timezone.utc)
                if mtime > cutoff:
                    skipped_recent_count += 1
                    continue
                if len(orphan_paths) >= limit:
                    continue
                orphan_paths.append(rel_path)
                if not dry_run:
                    try:
                        os.remove(full_path)
                        deleted_count += 1
                    except OSError as e:
                        logger.warning(f"Failed to delete orphan local file '{full_path}': {e}")

    if should_use_gcs() and len(orphan_paths) < limit:
        try:
            from google.api_core.exceptions import NotFound

            bucket = _get_gcs_bucket()
            for blob in bucket.list_blobs(prefix="stay_images/"):
                scanned_count += 1
                if blob.name in referenced_gcs:
                    continue
                blob_time = blob.updated or blob.time_created
                if blob_time is not None:
                    if blob_time.tzinfo is None:
                        blob_time = blob_time.replace(tzinfo=timezone.utc)
                    if blob_time > cutoff:
                        skipped_recent_count += 1
                        continue
                if len(orphan_paths) >= limit:
                    continue
                orphan_paths.append(blob.name)
                if not dry_run:
                    try:
                        blob.delete()
                        deleted_count += 1
                    except NotFound:
                        deleted_count += 1
                    except Exception as e:
                        logger.warning(f"Failed to delete orphan GCS blob '{blob.name}': {e}")
        except Exception as e:
            logger.warning(f"GCS orphan scan failed: {e}")

    return {
        "dry_run": dry_run,
        "scanned_count": scanned_count,
        "orphan_count": len(orphan_paths),
        "deleted_count": deleted_count,
        "skipped_recent_count": skipped_recent_count,
        "orphan_paths": orphan_paths,
    }
