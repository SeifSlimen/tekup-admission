"""MinIO object storage service for document management.

Provides async interface for:
- File upload/download with streaming support
- Presigned URL generation for direct browser access
- Bucket management and lifecycle operations
"""

import io
import hashlib
import logging
from datetime import timedelta
from functools import lru_cache
from typing import BinaryIO
from uuid import UUID

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

logger = logging.getLogger(__name__)


class MinIOService:
    """Service for interacting with MinIO object storage."""

    BUCKET_UPLOADS = "uploads"
    BUCKET_DOCUMENTS = "documents"
    BUCKET_REPORTS = "reports"

    def __init__(self) -> None:
        """Initialize MinIO client with settings."""
        self.client = Minio(
            endpoint=settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )
        self._ensure_buckets()

    def _ensure_buckets(self) -> None:
        """Create required buckets if they don't exist."""
        for bucket in [self.BUCKET_UPLOADS, self.BUCKET_DOCUMENTS, self.BUCKET_REPORTS]:
            try:
                if not self.client.bucket_exists(bucket):
                    self.client.make_bucket(bucket)
                    logger.info(f"Created bucket: {bucket}")
            except S3Error as e:
                logger.error(f"Failed to create bucket {bucket}: {e}")
                raise

    def upload_file(
        self,
        bucket: str,
        object_name: str,
        data: BinaryIO,
        size: int,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """Upload a file to MinIO.

        Args:
            bucket: Target bucket name
            object_name: Object key/path in bucket
            data: File-like object to upload
            size: Size of the file in bytes
            content_type: MIME type of the file

        Returns:
            dict with bucket, key, etag, size
        """
        try:
            result = self.client.put_object(
                bucket_name=bucket,
                object_name=object_name,
                data=data,
                length=size,
                content_type=content_type,
            )
            logger.info(f"Uploaded {object_name} to {bucket}, etag: {result.etag}")
            return {
                "bucket": bucket,
                "key": object_name,
                "etag": result.etag,
                "size": size,
            }
        except S3Error as e:
            logger.error(f"Upload failed for {object_name}: {e}")
            raise

    def upload_bytes(
        self,
        bucket: str,
        object_name: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """Upload bytes data to MinIO.

        Args:
            bucket: Target bucket name
            object_name: Object key/path in bucket
            data: Bytes to upload
            content_type: MIME type of the file

        Returns:
            dict with bucket, key, etag, size
        """
        return self.upload_file(
            bucket=bucket,
            object_name=object_name,
            data=io.BytesIO(data),
            size=len(data),
            content_type=content_type,
        )

    def download_file(self, bucket: str, object_name: str) -> bytes:
        """Download a file from MinIO.

        Args:
            bucket: Source bucket name
            object_name: Object key/path in bucket

        Returns:
            File contents as bytes
        """
        try:
            response = self.client.get_object(bucket, object_name)
            data = response.read()
            response.close()
            response.release_conn()
            return data
        except S3Error as e:
            logger.error(f"Download failed for {object_name}: {e}")
            raise

    def get_presigned_url(
        self,
        bucket: str,
        object_name: str,
        expires: timedelta | None = None,
        response_content_type: str | None = None,
    ) -> str:
        """Generate a presigned URL for direct browser access.

        Args:
            bucket: Bucket name
            object_name: Object key/path
            expires: URL expiration time (default: 1 hour)
            response_content_type: Optional content-type header override

        Returns:
            Presigned URL string
        """
        if expires is None:
            expires = timedelta(hours=1)

        try:
            extra_query_params = {}
            if response_content_type:
                extra_query_params["response-content-type"] = response_content_type

            url = self.client.presigned_get_object(
                bucket_name=bucket,
                object_name=object_name,
                expires=expires,
                extra_query_params=extra_query_params if extra_query_params else None,
            )
            return url
        except S3Error as e:
            logger.error(f"Presigned URL generation failed for {object_name}: {e}")
            raise

    def get_presigned_upload_url(
        self,
        bucket: str,
        object_name: str,
        expires: timedelta | None = None,
    ) -> str:
        """Generate a presigned URL for direct upload.

        Args:
            bucket: Bucket name
            object_name: Object key/path
            expires: URL expiration time (default: 15 minutes)

        Returns:
            Presigned upload URL string
        """
        if expires is None:
            expires = timedelta(minutes=15)

        try:
            url = self.client.presigned_put_object(
                bucket_name=bucket,
                object_name=object_name,
                expires=expires,
            )
            return url
        except S3Error as e:
            logger.error(f"Presigned upload URL generation failed: {e}")
            raise

    def delete_object(self, bucket: str, object_name: str) -> None:
        """Delete an object from MinIO.

        Args:
            bucket: Bucket name
            object_name: Object key/path
        """
        try:
            self.client.remove_object(bucket, object_name)
            logger.info(f"Deleted {object_name} from {bucket}")
        except S3Error as e:
            logger.error(f"Delete failed for {object_name}: {e}")
            raise

    def object_exists(self, bucket: str, object_name: str) -> bool:
        """Check if an object exists in MinIO.

        Args:
            bucket: Bucket name
            object_name: Object key/path

        Returns:
            True if object exists, False otherwise
        """
        try:
            self.client.stat_object(bucket, object_name)
            return True
        except S3Error as e:
            if e.code == "NoSuchKey":
                return False
            raise

    def generate_storage_key(
        self,
        document_id: UUID,
        filename: str,
        prefix: str = "",
    ) -> str:
        """Generate a unique storage key for a document.

        Args:
            document_id: Document UUID
            filename: Original filename
            prefix: Optional path prefix

        Returns:
            Storage key in format: prefix/document_id/hash_filename
        """
        # Create hash of filename for uniqueness
        name_hash = hashlib.md5(filename.encode()).hexdigest()[:8]
        # Extract extension
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        # Build key
        parts = [prefix] if prefix else []
        parts.append(str(document_id))
        parts.append(f"{name_hash}.{ext}" if ext else name_hash)
        return "/".join(parts)

    def copy_to_processed(
        self,
        source_bucket: str,
        source_key: str,
        document_id: UUID,
    ) -> dict:
        """Copy a file from uploads to documents bucket after processing.

        Args:
            source_bucket: Source bucket (usually 'uploads')
            source_key: Source object key
            document_id: Document UUID for new key generation

        Returns:
            dict with new bucket and key
        """
        try:
            # Get source object info
            stat = self.client.stat_object(source_bucket, source_key)
            
            # Generate new key in documents bucket
            filename = source_key.rsplit("/", 1)[-1]
            new_key = self.generate_storage_key(document_id, filename, "processed")

            # Copy object
            from minio.commonconfig import CopySource
            
            self.client.copy_object(
                bucket_name=self.BUCKET_DOCUMENTS,
                object_name=new_key,
                source=CopySource(source_bucket, source_key),
            )

            logger.info(f"Copied {source_key} to {self.BUCKET_DOCUMENTS}/{new_key}")
            return {
                "bucket": self.BUCKET_DOCUMENTS,
                "key": new_key,
            }
        except S3Error as e:
            logger.error(f"Copy failed: {e}")
            raise


@lru_cache
def get_minio_service() -> MinIOService:
    """Get singleton MinIO service instance.

    Returns:
        MinIOService singleton
    """
    return MinIOService()
