"""Unit tests for private, tenant-scoped object storage backends."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from app.storage import (
    LocalFileStorage,
    S3ObjectStorage,
    StorageError,
    create_storage_from_env,
)


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, dict[str, str]]] = {}
        self.created = False

    def head_bucket(self, *, Bucket: str) -> None:
        if not self.created:
            error = RuntimeError("bucket missing")
            error.response = {"Error": {"Code": "404"}}  # type: ignore[attr-defined]
            raise error

    def create_bucket(self, *, Bucket: str) -> None:
        self.created = True

    def put_object(self, **kwargs: Any) -> None:
        self.objects[(str(kwargs["Bucket"]), str(kwargs["Key"]))] = (
            bytes(kwargs["Body"]),
            dict(kwargs["Metadata"]),
        )

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        content, metadata = self.objects[(Bucket, Key)]
        return {"Body": BytesIO(content), "Metadata": metadata}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)


def test_local_storage_round_trip_and_tenant_boundary(tmp_path: Path) -> None:
    tenant_a, tenant_b = uuid4(), uuid4()
    key = f"{tenant_a}/case/document.pdf"
    storage = LocalFileStorage(tmp_path / "private")

    storage.put(
        tenant_id=tenant_a,
        object_key=key,
        content=b"private evidence",
        content_type="application/pdf",
        sha256=hashlib.sha256(b"private evidence").hexdigest(),
    )
    assert storage.get(tenant_id=tenant_a, object_key=key) == b"private evidence"
    with pytest.raises(PermissionError):
        storage.get(tenant_id=tenant_b, object_key=key)
    with pytest.raises(PermissionError):
        storage.put(
            tenant_id=tenant_a,
            object_key=f"{tenant_b}/case/other.pdf",
            content=b"cross-tenant",
            content_type="application/pdf",
            sha256=hashlib.sha256(b"private evidence").hexdigest(),
        )


def test_local_storage_rejects_path_traversal(tmp_path: Path) -> None:
    tenant = uuid4()
    storage = LocalFileStorage(tmp_path / "private")
    with pytest.raises(PermissionError):
        storage.get(tenant_id=tenant, object_key=f"{tenant}/../../secret.txt")


def test_s3_storage_round_trip_sets_tenant_and_checksum_metadata() -> None:
    tenant = uuid4()
    client = FakeS3()
    storage = S3ObjectStorage(client=client, bucket="private-documents", auto_create_bucket=True)
    key = f"{tenant}/case/document.pdf"

    storage.put(
        tenant_id=tenant,
        object_key=key,
        content=b"evidence",
        content_type="application/pdf",
        sha256="abc123",
    )
    assert client.created
    assert client.objects[("private-documents", key)] == (
        b"evidence",
        {"sha256": "abc123", "tenant-id": str(tenant)},
    )
    assert storage.get(tenant_id=tenant, object_key=key) == b"evidence"
    storage.delete(tenant_id=tenant, object_key=key)
    assert ("private-documents", key) not in client.objects


def test_s3_storage_rejects_cross_tenant_keys() -> None:
    tenant_a, tenant_b = uuid4(), uuid4()
    storage = S3ObjectStorage(client=FakeS3(), bucket="private-documents")
    with pytest.raises(PermissionError):
        storage.get(tenant_id=tenant_a, object_key=f"{tenant_b}/case/doc.pdf")


def test_storage_factory_disables_local_driver_in_production(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DOCUMENT_STORAGE_DRIVER", "local")
    monkeypatch.setenv("DOCUMENT_STORAGE_PATH", str(tmp_path))
    with pytest.raises(StorageError, match="disabled"):
        create_storage_from_env()


def test_local_driver_is_rejected_in_production(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DOCUMENT_STORAGE_DRIVER", "local")
    monkeypatch.setenv("DOCUMENT_STORAGE_PATH", str(tmp_path))
    with pytest.raises(StorageError, match="disabled"):
        create_storage_from_env()
