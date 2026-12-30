"""Tenant-scoped private storage adapters for local development and S3-compatible services."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID, uuid4

import boto3  # type: ignore[import-untyped]
from botocore.config import Config  # type: ignore[import-untyped]


class StorageError(RuntimeError):
    """An object storage operation failed."""


class PrivateObjectStorage(Protocol):
    """Backend contract for tenant-scoped private document objects."""

    def put(
        self,
        *,
        tenant_id: UUID,
        object_key: str,
        content: bytes,
        content_type: str,
        sha256: str,
    ) -> None: ...

    def get(self, *, tenant_id: UUID, object_key: str) -> bytes: ...

    def delete(self, *, tenant_id: UUID, object_key: str) -> None: ...


class ObjectNotFound(FileNotFoundError):
    """The requested private object does not exist."""


def _validated_parts(tenant_id: UUID, object_key: str) -> tuple[str, ...]:
    parts = tuple(object_key.split("/"))
    if (
        not object_key
        or object_key.startswith("/")
        or "\\" in object_key
        or any(part in {"", ".", ".."} for part in parts)
        or any("\x00" in part for part in parts)
        or parts[0] != str(tenant_id)
    ):
        raise PermissionError("Object key is outside the authenticated tenant namespace")
    return parts


class LocalFileStorage:
    """Atomic filesystem storage, permitted only for local development and tests."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError("Unable to initialize private local storage") from exc

    def _path(self, tenant_id: UUID, object_key: str) -> Path:
        path = self.root.joinpath(*_validated_parts(tenant_id, object_key)).resolve()
        if self.root not in path.parents:
            raise PermissionError("Object key escapes the private storage root")
        return path

    def put(
        self,
        *,
        tenant_id: UUID,
        object_key: str,
        content: bytes,
        content_type: str,
        sha256: str,
    ) -> None:
        del content_type
        path = self._path(tenant_id, object_key)
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(content)
            if hashlib.sha256(temporary.read_bytes()).hexdigest() != sha256:
                raise StorageError("Uploaded object checksum verification failed")
            temporary.replace(path)
        except OSError as exc:
            raise StorageError("Unable to write private local object") from exc
        finally:
            temporary.unlink(missing_ok=True)

    def get(self, *, tenant_id: UUID, object_key: str) -> bytes:
        path = self._path(tenant_id, object_key)
        try:
            return path.read_bytes()
        except FileNotFoundError:
            raise
        except OSError as exc:
            raise StorageError("Unable to read private object") from exc

    def delete(self, *, tenant_id: UUID, object_key: str) -> None:
        path = self._path(tenant_id, object_key)
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError("Unable to delete private object") from exc


class S3ObjectStorage:
    """Private S3, MinIO, or SeaweedFS storage with tenant-prefixed keys."""

    def __init__(
        self,
        *,
        client: Any,
        bucket: str,
        auto_create_bucket: bool = False,
        server_side_encryption: str | None = None,
    ) -> None:
        if not bucket:
            raise StorageError("S3_BUCKET is required")
        self.client = client
        self.bucket = bucket
        self.server_side_encryption = server_side_encryption
        if auto_create_bucket:
            self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception as exc:
            response = getattr(exc, "response", {})
            code = str(response.get("Error", {}).get("Code", ""))
            if code not in {"404", "NoSuchBucket", "NotFound"}:
                raise StorageError("Unable to verify private S3 bucket") from exc
            try:
                self.client.create_bucket(Bucket=self.bucket)
            except Exception as create_exc:
                raise StorageError("Unable to create private S3 bucket") from create_exc

    def put(
        self,
        *,
        tenant_id: UUID,
        object_key: str,
        content: bytes,
        content_type: str,
        sha256: str,
    ) -> None:
        _validated_parts(tenant_id, object_key)
        args: dict[str, Any] = {
            "Bucket": self.bucket,
            "Key": object_key,
            "Body": content,
            "ContentType": content_type,
            "Metadata": {"sha256": sha256, "tenant-id": str(tenant_id)},
        }
        if self.server_side_encryption:
            args["ServerSideEncryption"] = self.server_side_encryption
        try:
            self.client.put_object(**args)
        except Exception as exc:
            raise StorageError("Unable to upload object to private S3 storage") from exc

    def get(self, *, tenant_id: UUID, object_key: str) -> bytes:
        _validated_parts(tenant_id, object_key)
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=object_key)
            body = response["Body"]
            try:
                content = bytes(body.read())
            finally:
                body.close()
            metadata = response.get("Metadata", {})
            if metadata and metadata.get("tenant-id") != str(tenant_id):
                raise PermissionError("Stored object tenant metadata does not match")
            return content
        except PermissionError:
            raise
        except Exception as exc:
            response = getattr(exc, "response", {})
            code = str(response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise ObjectNotFound("Stored object not found") from exc
            raise StorageError("Unable to download object from private S3 storage") from exc

    def delete(self, *, tenant_id: UUID, object_key: str) -> None:
        _validated_parts(tenant_id, object_key)
        try:
            self.client.delete_object(Bucket=self.bucket, Key=object_key)
        except Exception as exc:
            raise StorageError("Unable to delete object from private S3 storage") from exc


def create_storage_from_env() -> PrivateObjectStorage:
    """Create the configured backend and prevent filesystem storage in production."""
    environment = os.getenv("APP_ENV", "development").lower()
    default_driver = "local" if environment in {"development", "test"} else "s3"
    driver = os.getenv("DOCUMENT_STORAGE_DRIVER", default_driver).lower()
    if driver == "local":
        if environment not in {"development", "test"}:
            raise StorageError("Local document storage is disabled outside development/test")
        root = os.getenv("DOCUMENT_STORAGE_PATH", "var/private-documents")
        return LocalFileStorage(root)
    if driver != "s3":
        raise StorageError("DOCUMENT_STORAGE_DRIVER must be 'local' or 's3'")

    endpoint = os.getenv("S3_ENDPOINT_URL") or None
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=os.getenv("S3_REGION", "us-east-1"),
        aws_access_key_id=os.getenv("S3_ACCESS_KEY") or None,
        aws_secret_access_key=os.getenv("S3_SECRET_KEY") or None,
        config=Config(
            s3={"addressing_style": os.getenv("S3_ADDRESSING_STYLE", "path")},
            retries={"max_attempts": 5, "mode": "standard"},
            connect_timeout=3,
            read_timeout=20,
        ),
    )
    encryption = os.getenv("S3_SERVER_SIDE_ENCRYPTION") or None
    if environment not in {"development", "test"} and encryption is None:
        encryption = "AES256"
    return S3ObjectStorage(
        client=client,
        bucket=os.getenv("S3_BUCKET", ""),
        auto_create_bucket=os.getenv("S3_AUTO_CREATE_BUCKET", "false").lower() == "true",
        server_side_encryption=encryption,
    )
