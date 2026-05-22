import os
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError


class S3ServiceError(Exception):
    pass


class S3Service:
    def __init__(self) -> None:
        self.bucket_name = os.getenv("S3_BUCKET", "content-materials")
        self.region = os.getenv("AWS_REGION", "us-east-1")
        endpoint_url = os.getenv("AWS_ENDPOINT_URL")

        self.client = boto3.client(
            "s3",
            region_name=self.region,
            endpoint_url=endpoint_url,
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "test"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "test"),
        )

    def generate_presigned_post(
        self,
        key: str,
        content_type: str,
        expires_in: int = 3600,
    ) -> dict[str, Any]:
        try:
            return self.client.generate_presigned_post(
                Bucket=self.bucket_name,
                Key=key,
                Fields={"Content-Type": content_type},
                Conditions=[
                    {"Content-Type": content_type},
                    ["content-length-range", 1, 104857600],
                ],
                ExpiresIn=expires_in,
            )
        except (ClientError, BotoCoreError) as exc:
            raise S3ServiceError("Failed to generate presigned POST") from exc

    def generate_presigned_get_url(self, key: str, expires_in: int = 3600) -> str:
        try:
            return self.client.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": self.bucket_name, "Key": key},
                ExpiresIn=expires_in,
            )
        except (ClientError, BotoCoreError) as exc:
            raise S3ServiceError("Failed to generate presigned GET URL") from exc

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket_name)
        except (ClientError, BotoCoreError):
            try:
                self.client.create_bucket(Bucket=self.bucket_name)
            except (ClientError, BotoCoreError) as exc:
                raise S3ServiceError(f"Failed to ensure bucket '{self.bucket_name}'") from exc
