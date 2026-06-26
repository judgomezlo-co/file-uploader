import os
import re
from datetime import datetime, timezone

import boto3

from app.core.config import settings


def _get_client():
    kwargs: dict = {"region_name": settings.AWS_REGION}
    if settings.AWS_ENDPOINT_URL:
        # LocalStack or other local S3-compatible endpoint
        kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
        kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID or "test"
        kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY or "test"
    # In production: no kwargs needed — boto3 picks up the ECS Task IAM role automatically
    return boto3.client("s3", **kwargs)


def _safe_segment(value: str) -> str:
    """Allow only alphanumerics, dashes, underscores and dots in S3 key segments."""
    return re.sub(r"[^a-zA-Z0-9_\-.]", "_", value)


def build_s3_key(project_type: str, file_type: str, upload_id: str, filename: str) -> str:
    now = datetime.now(timezone.utc)
    safe_name = _safe_segment(os.path.basename(filename))
    return (
        f"{_safe_segment(project_type)}/{_safe_segment(file_type)}"
        f"/{now.year}/{now.month:02d}/{upload_id}_{safe_name}"
    )


def upload_bytes(data: bytes, key: str, content_type: str = "application/octet-stream") -> str:
    client = _get_client()
    client.put_object(
        Bucket=settings.AWS_BUCKET_NAME,
        Key=key,
        Body=data,
        ContentType=content_type,
    )
    return f"s3://{settings.AWS_BUCKET_NAME}/{key}"
