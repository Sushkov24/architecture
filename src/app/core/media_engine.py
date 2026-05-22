from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings


class MediaEngineError(Exception):
    pass


class MediaEngine:
    def __init__(self) -> None:
        self.client = boto3.client(
            "s3",
            region_name=settings.aws_region,
            endpoint_url=settings.aws_endpoint_url,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )

    def generate_upload_form(self, key: str, content_type: str, expires_in: int = 3600) -> dict[str, Any]:
        try:
            return self.client.generate_presigned_post(
                Bucket=settings.s3_bucket,
                Key=key,
                Fields={"Content-Type": content_type},
                Conditions=[{"Content-Type": content_type}],
                ExpiresIn=expires_in,
            )
        except (ClientError, BotoCoreError) as exc:
            raise MediaEngineError("Failed to generate presigned upload form") from exc


media_engine = MediaEngine()
