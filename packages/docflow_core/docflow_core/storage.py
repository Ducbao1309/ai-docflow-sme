"""MinIO S3-compatible object storage with seamless local-disk dev fallback."""

import asyncio
from io import BytesIO
from pathlib import Path

from minio import Minio

from docflow_core.config import get_settings


class ObjectStorage:
    """Unified async object storage supporting MinIO S3 and local filesystem fallback."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._minio_client: Minio | None = None
        self._bucket_verified = False

    def _safe_local_path(self, key: str) -> Path:
        root = Path(self._settings.local_storage_dir).resolve()
        candidate = (root / key.lstrip("/")).resolve()
        if not str(candidate).startswith(str(root)):
            raise ValueError(f"Unsafe storage key outside root: {key}")
        return candidate

    def _get_minio(self) -> Minio:
        if self._minio_client is None:
            self._minio_client = Minio(
                self._settings.minio_endpoint,
                access_key=self._settings.minio_access_key,
                secret_key=self._settings.minio_secret_key,
                secure=self._settings.minio_secure,
            )
        return self._minio_client

    def _put_minio_sync(self, key: str, data: bytes, content_type: str) -> str:
        client = self._get_minio()
        bucket = self._settings.minio_bucket
        if not self._bucket_verified:
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
            self._bucket_verified = True
        client.put_object(
            bucket,
            key,
            BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return "minio"

    def _get_minio_sync(self, key: str) -> bytes:
        client = self._get_minio()
        response = client.get_object(self._settings.minio_bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    async def put_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Store bytes under `key` in MinIO (or local fallback in dev/auto mode)."""
        backend = self._settings.storage_backend.lower()
        if backend in {"minio", "auto"}:
            try:
                return await asyncio.to_thread(self._put_minio_sync, key, data, content_type)
            except Exception:
                if backend == "minio":
                    raise

        path = self._safe_local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
        return "local"

    async def get_bytes(self, key: str) -> bytes:
        """Retrieve raw bytes for `key` from local cache or MinIO bucket."""
        backend = self._settings.storage_backend.lower()
        local_path = self._safe_local_path(key)
        if backend == "local":
            return await asyncio.to_thread(local_path.read_bytes)

        if backend == "auto" and local_path.exists():
            return await asyncio.to_thread(local_path.read_bytes)

        try:
            return await asyncio.to_thread(self._get_minio_sync, key)
        except Exception:
            if backend == "minio":
                raise
            return await asyncio.to_thread(local_path.read_bytes)


_storage_singleton: ObjectStorage | None = None


def get_storage() -> ObjectStorage:
    """Return shared ObjectStorage instance."""
    global _storage_singleton
    if _storage_singleton is None:
        _storage_singleton = ObjectStorage()
    return _storage_singleton
