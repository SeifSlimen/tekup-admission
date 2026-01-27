"""MinIO storage service for document file operations.

Provides interface for:
- Downloading documents from uploads bucket
- Saving processed pages and extraction results to documents bucket
- Generating presigned URLs
"""

import io
import logging
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

logger = logging.getLogger(__name__)


class StorageService:
    """Service for MinIO object storage operations."""

    def __init__(self) -> None:
        """Initialize MinIO client."""
        self.client = Minio(
            endpoint=settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )
        self.uploads_bucket = settings.MINIO_BUCKET_UPLOADS
        self.documents_bucket = settings.MINIO_BUCKET_DOCUMENTS
        self._ensure_buckets()

    def _ensure_buckets(self) -> None:
        """Ensure required buckets exist."""
        for bucket in [self.uploads_bucket, self.documents_bucket]:
            try:
                if not self.client.bucket_exists(bucket):
                    self.client.make_bucket(bucket)
                    logger.info(f"Created bucket: {bucket}")
            except S3Error as e:
                logger.warning(f"Bucket check failed for {bucket}: {e}")

    def download_document(self, bucket: str, key: str) -> bytes:
        """Download a document from MinIO.

        Args:
            bucket: Bucket name
            key: Object key

        Returns:
            Document bytes
        """
        try:
            response = self.client.get_object(bucket, key)
            data = response.read()
            response.close()
            response.release_conn()
            logger.info(f"Downloaded {key} from {bucket} ({len(data)} bytes)")
            return data
        except S3Error as e:
            logger.error(f"Download failed for {bucket}/{key}: {e}")
            raise

    def upload_page_image(
        self,
        document_id: UUID,
        page_number: int,
        image_data: bytes,
        content_type: str = "image/png",
    ) -> str:
        """Upload a page image to the documents bucket.

        Args:
            document_id: Document UUID
            page_number: Page number (1-indexed)
            image_data: Image bytes
            content_type: MIME type

        Returns:
            Storage key of uploaded image
        """
        key = f"{document_id}/pages/page-{page_number:03d}.png"
        try:
            self.client.put_object(
                bucket_name=self.documents_bucket,
                object_name=key,
                data=io.BytesIO(image_data),
                length=len(image_data),
                content_type=content_type,
            )
            logger.debug(f"Uploaded page image: {key}")
            return key
        except S3Error as e:
            logger.error(f"Upload failed for page image {key}: {e}")
            raise

    def upload_preprocessed_image(
        self,
        document_id: UUID,
        page_number: int,
        image_data: bytes,
        suffix: str = "preprocessed",
    ) -> str:
        """Upload a preprocessed page image.

        Args:
            document_id: Document UUID
            page_number: Page number (1-indexed)
            image_data: Image bytes
            suffix: Filename suffix

        Returns:
            Storage key
        """
        key = f"{document_id}/pages/page-{page_number:03d}-{suffix}.png"
        try:
            self.client.put_object(
                bucket_name=self.documents_bucket,
                object_name=key,
                data=io.BytesIO(image_data),
                length=len(image_data),
                content_type="image/png",
            )
            return key
        except S3Error as e:
            logger.error(f"Upload failed for {key}: {e}")
            raise

    def upload_extraction_json(
        self,
        document_id: UUID,
        json_data: str,
    ) -> str:
        """Upload extraction results JSON.

        Args:
            document_id: Document UUID
            json_data: JSON string

        Returns:
            Storage key
        """
        key = f"{document_id}/extraction.json"
        data = json_data.encode("utf-8")
        try:
            self.client.put_object(
                bucket_name=self.documents_bucket,
                object_name=key,
                data=io.BytesIO(data),
                length=len(data),
                content_type="application/json",
            )
            logger.info(f"Uploaded extraction results: {key}")
            return key
        except S3Error as e:
            logger.error(f"Upload failed for {key}: {e}")
            raise

    def upload_debug_overlay(
        self,
        document_id: UUID,
        page_number: int,
        image_data: bytes,
    ) -> str:
        """Upload a debug overlay image showing detected regions.

        Args:
            document_id: Document UUID
            page_number: Page number
            image_data: Image bytes with annotations

        Returns:
            Storage key
        """
        key = f"{document_id}/debug/page-{page_number:03d}-overlay.png"
        try:
            self.client.put_object(
                bucket_name=self.documents_bucket,
                object_name=key,
                data=io.BytesIO(image_data),
                length=len(image_data),
                content_type="image/png",
            )
            return key
        except S3Error as e:
            logger.error(f"Upload failed for debug overlay {key}: {e}")
            raise

    def get_document_info(self, bucket: str, key: str) -> dict:
        """Get document metadata.

        Args:
            bucket: Bucket name
            key: Object key

        Returns:
            Dict with size, content_type, etag
        """
        try:
            stat = self.client.stat_object(bucket, key)
            return {
                "size": stat.size,
                "content_type": stat.content_type,
                "etag": stat.etag,
                "last_modified": stat.last_modified,
            }
        except S3Error as e:
            logger.error(f"Stat failed for {bucket}/{key}: {e}")
            raise


@lru_cache
def get_storage_service() -> StorageService:
    """Get singleton storage service instance."""
    return StorageService()
