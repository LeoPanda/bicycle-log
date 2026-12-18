import ipaddress
import logging
import os
import re
import socket
import unicodedata
from typing import Optional, Union
from urllib.parse import unquote, urlparse

from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger("app.services.image_security")

_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal", "metadata"}


def sanitize_filename_stem(filename: str) -> str:
    """Sanitize filename using basename and ASCII normalization."""
    base = os.path.basename(filename or "image")
    stem, _ = os.path.splitext(base)
    ascii_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_stem).strip("_-")
    return cleaned[:40] or "image"


def normalize_image_url(image_url: str) -> str:
    """Normalize gcs:// and legacy self-bucket GCS URLs to /api/images/<object_path>."""
    if not image_url:
        return image_url
    url = image_url.strip()
    if url.startswith("gcs://"):
        obj_path = url[len("gcs://") :].lstrip("/")
        return f"/api/images/{obj_path}"
    bucket = (settings.GCS_BUCKET_NAME_IMAGES or "").strip()
    if bucket:
        gcs_prefix = f"https://storage.googleapis.com/{bucket}/"
        if url.startswith(gcs_prefix):
            obj_path = url[len(gcs_prefix) :].lstrip("/")
            return f"/api/images/{obj_path}"
    return url


def extract_gcs_object_path(image_url: str) -> Optional[str]:
    if not image_url:
        return None
    url = image_url.strip()
    if url.startswith("gcs://"):
        return url[len("gcs://") :].lstrip("/")
    bucket = (settings.GCS_BUCKET_NAME_IMAGES or "").strip()
    if bucket:
        gcs_prefix = f"https://storage.googleapis.com/{bucket}/"
        if url.startswith(gcs_prefix):
            return url[len(gcs_prefix) :].lstrip("/")
    if url.startswith("/api/images/"):
        return url[len("/api/images/") :].lstrip("/")
    return None


def validate_image_object_path(object_path: str) -> str:
    """Validate proxy object path against path traversal and malformed inputs."""
    if not object_path or object_path.startswith("/") or "\\" in object_path or "\x00" in object_path:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid image path")
    unquoted = unquote(object_path)
    if unquoted.startswith("/") or "\\" in unquoted or "\x00" in unquoted:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid image path")
    for candidate in (object_path, unquoted):
        parts = candidate.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid image path")
    return unquoted


def _is_disallowed_ip(ip_obj: Union[ipaddress.IPv4Address, ipaddress.IPv6Address]) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
        return _is_disallowed_ip(ip_obj.ipv4_mapped)
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or str(ip_obj) == "169.254.169.254"
        or not ip_obj.is_global
    )


def validate_external_image_url(image_url: str) -> str:
    """Validate image_url against scheme restrictions and SSRF targets."""
    url = (image_url or "").strip()
    if not url or any(ch in url for ch in ("\r", "\n", "\x00")) or "\\" in url:
        raise ValueError("不正な画像URLです。")

    if url.startswith(("/static/uploads/", "/api/images/")):
        parsed_rel = urlparse(url)
        if parsed_rel.scheme or parsed_rel.netloc:
            raise ValueError("不正な画像パスです。")
        rel_parts = unquote(parsed_rel.path).split("/")
        if any(part == ".." for part in rel_parts):
            raise ValueError("不正な画像パスです。")
        return url

    parsed = urlparse(url)
    allowed_schemes = {"https"}
    if settings.DEBUG and settings.ALLOW_HTTP_IMAGE_URL:
        allowed_schemes.add("http")

    if parsed.scheme.lower() not in allowed_schemes:
        raise ValueError("image_url は https:// 形式のみ指定できます。")
    if parsed.username or parsed.password:
        raise ValueError("認証情報を含む画像URLは許可されていません。")

    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        raise ValueError("有効なホスト名を指定してください。")
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith((".localhost", ".local", ".internal")):
        raise ValueError("内部ホストへの画像URLは許可されていません。")

    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if _is_disallowed_ip(ip_obj):
            raise ValueError("プライベートまたは予約済みIPアドレスへの画像URLは許可されていません。")
        return url

    try:
        addr_infos = socket.getaddrinfo(hostname, None)
        for info in addr_infos:
            raw_ip = str(info[4][0]).split("%", 1)[0]
            resolved_ip = ipaddress.ip_address(raw_ip)
            if _is_disallowed_ip(resolved_ip):
                raise ValueError("プライベートまたは予約済みIPアドレスへ解決されるURLは許可されていません。")
    except socket.gaierror as exc:
        logger.warning(f"DNS resolution skipped for image_url host '{hostname}': {exc}")

    return url
