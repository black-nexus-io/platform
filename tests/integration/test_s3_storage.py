"""S3-compatible integration coverage for private tenant-scoped object storage."""

from __future__ import annotations

import hashlib
import os
from uuid import uuid4

import pytest

from app.storage import create_storage_from_env

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_S3_INTEGRATION") != "1",
    reason="Requires the S3-compatible object-storage service",
)


def test_s3_upload_checksum_tenant_isolation_and_download(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DOCUMENT_STORAGE_DRIVER", "s3")
    storage = create_storage_from_env()
    tenant_a, tenant_b = uuid4(), uuid4()
    key = f"{tenant_a}/integration/{uuid4()}.txt"
    content = b"private S3 evidence payload"
    digest = hashlib.sha256(content).hexdigest()

    storage.put(
        tenant_id=tenant_a,
        object_key=key,
        content=content,
        content_type="text/plain",
        sha256=digest,
    )
    try:
        assert storage.get(tenant_id=tenant_a, object_key=key) == content
        with pytest.raises(PermissionError):
            storage.get(tenant_id=tenant_b, object_key=key)
    finally:
        storage.delete(tenant_id=tenant_a, object_key=key)

    with pytest.raises(FileNotFoundError):
        storage.get(tenant_id=tenant_a, object_key=key)
