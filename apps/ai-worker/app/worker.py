"""AI Worker main worker class.

Redis consumer loop that processes OCR jobs.
"""

import asyncio
import logging
import signal
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.pipeline.normalize import DocumentNormalizer, NormalizationResult
from app.pipeline.ocr import OCRExtractor
from app.pipeline.output import ExtractionOutputBuilder, ExtractionResult
from app.pipeline.preprocess import ImagePreprocessor, QualityIssue
from app.services.database import get_database_service
from app.services.queue import get_queue_service
from app.services.storage import get_storage_service

logger = logging.getLogger(__name__)


class DocumentWorker:
    """Worker that processes document OCR jobs from Redis queue."""

    def __init__(self) -> None:
        """Initialize worker."""
        self.worker_id = settings.WORKER_ID
        self.running = False

        # Services (lazy init)
        self._queue = None
        self._storage = None
        self._database = None

        # Pipeline components (lazy init)
        self._normalizer = None
        self._preprocessor = None
        self._ocr_extractor = None

        logger.info(f"DocumentWorker initialized: {self.worker_id}")

    async def initialize(self) -> None:
        """Initialize services and pipeline components."""
        logger.info("Initializing worker services...")

        # Initialize services
        self._queue = get_queue_service()
        self._storage = get_storage_service()
        self._database = get_database_service()

        await self._queue.connect()
        await self._database.connect()

        # Initialize pipeline (OCR is heavy, load once)
        logger.info("Loading pipeline components...")
        self._normalizer = DocumentNormalizer()
        self._preprocessor = ImagePreprocessor()
        self._ocr_extractor = OCRExtractor()

        logger.info("Worker initialization complete")

    async def shutdown(self) -> None:
        """Shutdown worker gracefully."""
        logger.info("Shutting down worker...")
        self.running = False

        if self._queue:
            await self._queue.disconnect()
        if self._database:
            await self._database.disconnect()

        logger.info("Worker shutdown complete")

    async def run(self) -> None:
        """Main worker loop."""
        self.running = True
        logger.info(f"Starting worker loop (poll interval: {settings.POLL_INTERVAL}s)")

        while self.running:
            try:
                # Try to claim a job
                job = await self._queue.claim_job(self.worker_id)

                if job:
                    logger.info(f"Processing job: {job.document_id}")
                    await self._process_job(job.document_id, job.storage_key)
                else:
                    # No jobs available, wait before polling again
                    await asyncio.sleep(settings.POLL_INTERVAL)

            except asyncio.CancelledError:
                logger.info("Worker loop cancelled")
                break
            except Exception as e:
                logger.exception(f"Error in worker loop: {e}")
                # Backoff on error
                await asyncio.sleep(settings.POLL_INTERVAL * 2)

    async def _process_job(self, document_id: UUID, storage_key: str) -> None:
        """Process a single OCR job.

        Args:
            document_id: Document UUID
            storage_key: MinIO storage key
        """
        try:
            # Update status to processing
            await self._database.update_document_status(document_id, "ocr_processing")

            # Run OCR pipeline
            result = await self._run_pipeline(document_id, storage_key)

            # Store extraction result
            await self._store_result(document_id, result)

            # Mark job complete
            await self._queue.complete_job(document_id)

            # Update document status based on result
            if result.status == "failed":
                await self._database.update_document_status(
                    document_id, "ocr_failed", error=result.error
                )
            elif result.status == "needs_review":
                await self._database.update_document_status(document_id, "needs_review")
            else:
                await self._database.update_document_status(document_id, "ocr_complete")

            logger.info(f"Job completed: {document_id} (status: {result.status})")

        except Exception as e:
            logger.exception(f"Job failed: {document_id}")

            # Mark job failed in queue
            await self._queue.fail_job(document_id, str(e))

            # Update document status
            await self._database.update_document_status(
                document_id, "ocr_failed", error=str(e)
            )

    async def _run_pipeline(
        self, document_id: UUID, storage_key: str
    ) -> ExtractionResult:
        """Run the full OCR pipeline.

        Args:
            document_id: Document UUID
            storage_key: MinIO storage key

        Returns:
            ExtractionResult
        """
        builder = ExtractionOutputBuilder(document_id)

        with TemporaryDirectory(prefix="tekup_ocr_") as temp_dir:
            temp_path = Path(temp_dir)

            # Download document
            logger.info(f"Downloading document: {storage_key}")
            doc_path = temp_path / "document"
            await self._storage.download_document(storage_key, doc_path)

            # Normalize (PDF to images)
            logger.info("Normalizing document...")
            norm_result = self._normalizer.normalize(doc_path)

            if not norm_result.success:
                return builder.build_error_result(
                    f"Normalization failed: {norm_result.error}"
                )

            logger.info(f"Normalized {len(norm_result.pages)} pages")

            # Process each page
            for page in norm_result.pages:
                await self._process_page(document_id, builder, page, temp_path)

        return builder.build()

    async def _process_page(
        self,
        document_id: UUID,
        builder: ExtractionOutputBuilder,
        page,
        temp_path: Path,
    ) -> None:
        """Process a single page.

        Args:
            document_id: Document UUID
            builder: Output builder
            page: NormalizedPage from normalizer
            temp_path: Temp directory path
        """
        page_num = page.page_number
        logger.info(f"Processing page {page_num}...")

        # Quality check
        quality_result = self._preprocessor.check_quality(page.image)

        if not quality_result.passed:
            issues = [i.value for i in quality_result.issues]
            logger.warning(f"Page {page_num} quality issues: {issues}")

            # Check for fatal issues
            if QualityIssue.LOW_DPI in quality_result.issues:
                # Still process but flag
                pass

        # Preprocess image
        processed_image = self._preprocessor.preprocess(page.image)

        # Save processed page image
        processed_path = temp_path / f"page_{page_num}.png"
        import cv2
        cv2.imwrite(str(processed_path), processed_image)

        # Upload page image to MinIO
        image_key = f"{document_id}/pages/page_{page_num}.png"
        await self._storage.upload_page_image(processed_path, image_key)

        # Store page record in database
        await self._database.create_document_page(
            document_id=document_id,
            page_number=page_num,
            image_key=image_key,
            dpi=quality_result.estimated_dpi,
        )

        # Run OCR extraction
        logger.info(f"Running OCR on page {page_num}...")
        ocr_result = self._ocr_extractor.extract_tables(processed_image)

        # Add to builder
        builder.add_page(
            page_number=page_num,
            image_key=image_key,
            table_result=ocr_result,
            quality_check=quality_result,
        )

        logger.info(
            f"Page {page_num}: {ocr_result.tables_found} tables, "
            f"{len(ocr_result.rows)} rows, conf={ocr_result.overall_confidence:.2f}"
        )

    async def _store_result(
        self, document_id: UUID, result: ExtractionResult
    ) -> None:
        """Store extraction result.

        Args:
            document_id: Document UUID
            result: Extraction result
        """
        # Upload extraction JSON to MinIO
        extraction_key = f"{document_id}/extraction.json"
        await self._storage.upload_extraction_json(result.to_json(), extraction_key)

        # Store each row in database
        for page in result.pages:
            for row in page.rows:
                await self._database.create_extraction(
                    document_id=document_id,
                    page_number=row.page_number,
                    row_index=row.row_index,
                    raw_subject=row.raw_subject_text,
                    raw_grade=row.raw_grade_text,
                    normalized_subject=row.normalized_subject,
                    normalized_grade=row.normalized_grade,
                    parsed_grade=row.parsed_grade_value,
                    confidence=row.combined_confidence,
                    bbox_data={
                        "subject": row.subject_bbox,
                        "grade": row.grade_bbox,
                    },
                )

        logger.info(
            f"Stored extraction: {result.total_rows} rows, "
            f"key={extraction_key}"
        )


def setup_signal_handlers(worker: DocumentWorker) -> None:
    """Setup signal handlers for graceful shutdown.

    Args:
        worker: Worker instance
    """

    def signal_handler(signum, frame):
        logger.info(f"Received signal {signum}, initiating shutdown...")
        worker.running = False

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)


async def main() -> None:
    """Main entry point."""
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    logger.info("=" * 60)
    logger.info("TEKUP Admission AI Worker")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Worker ID: {settings.WORKER_ID}")
    logger.info("=" * 60)

    worker = DocumentWorker()
    setup_signal_handlers(worker)

    try:
        await worker.initialize()
        await worker.run()
    finally:
        await worker.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
