"""Where sealed blobs are kept: files in local and test, an S3 bucket in staging and production.

Besides uploaded files the store holds the records that a person's deletion happened
(`erased/`, `undone/`), which a restored backup is checked against; a task's own disk loses
them at each deploy, so a deployed API needs the bucket (ADR 0022).
"""

from typing import TYPE_CHECKING
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from pa_sakha_core.documents import BlobObject, BlobStore, LocalBlobStore
from pa_sakha_core.settings import Settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

S3_CONFIG = Config(
    retries={"max_attempts": 3, "mode": "standard"},
    connect_timeout=3,
    read_timeout=10,
)
DELETE_BATCH = 1000  # the most keys one delete request takes


class S3BlobStore:
    """Sealed blobs as objects in one bucket; the bucket encrypts them again at rest."""

    def __init__(self, client: S3Client, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def put(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)

    def get(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                raise FileNotFoundError(key) from error
            raise

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def keys(self, prefix: str) -> list[str]:
        found: list[str] = []
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=prefix
        )
        for page in pages:
            found.extend(item.get("Key", "") for item in page.get("Contents", []))
        return sorted(found)

    def file_users(self) -> list[UUID]:
        users: list[UUID] = []
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Delimiter="/"
        )
        for page in pages:
            for item in page.get("CommonPrefixes", []):
                prefix = item.get("Prefix", "").removesuffix("/")
                try:
                    user_id = UUID(prefix)
                except ValueError:
                    continue
                if str(user_id) == prefix:
                    users.append(user_id)
        return sorted(users)

    def objects(self, prefix: str) -> list[BlobObject]:
        found: list[BlobObject] = []
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=prefix
        )
        for page in pages:
            for item in page.get("Contents", []):
                key, modified_at = item.get("Key"), item.get("LastModified")
                if key is not None and modified_at is not None:
                    found.append(BlobObject(key, modified_at))
        return sorted(found, key=lambda item: item.key)

    def delete_user(self, user_id: UUID) -> None:
        found = self.keys(f"{user_id}/")
        for start in range(0, len(found), DELETE_BATCH):
            self.client.delete_objects(
                Bucket=self.bucket,
                Delete={
                    "Objects": [{"Key": key} for key in found[start : start + DELETE_BATCH]],
                    "Quiet": True,
                },
            )


def create_blob_store(settings: Settings) -> BlobStore:
    """The bucket when `PA_SAKHA_BLOB_BUCKET` is set, files under `blob_dir` otherwise."""
    if settings.blob_bucket is None:
        if settings.environment in ("staging", "production"):
            raise RuntimeError(
                f"{settings.environment} needs PA_SAKHA_BLOB_BUCKET: a task's disk is lost at "
                "each deploy, and with it the record of what people deleted"
            )
        return LocalBlobStore(settings.blob_dir)
    client: S3Client = boto3.client("s3", config=S3_CONFIG)  # pyright: ignore[reportUnknownMemberType]
    return S3BlobStore(client, settings.blob_bucket)
