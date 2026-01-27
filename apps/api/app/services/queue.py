"""Redis-based job queue service for async processing.

Implements a reliable job queue pattern with:
- Job enqueuing with priority support
- Job claiming with visibility timeout
- Result storage and retrieval
- Dead letter queue for failed jobs
"""

import json
import logging
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid4

import redis
from redis import Redis

from app.core.config import settings

logger = logging.getLogger(__name__)


class JobPriority(str, Enum):
    """Job priority levels."""

    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


@dataclass
class Job:
    """Represents a processing job in the queue."""

    id: str
    document_id: str
    job_type: str
    priority: str
    payload: dict
    created_at: str
    attempts: int = 0
    max_retries: int = 3
    worker_id: str | None = None
    started_at: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        """Convert job to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Job":
        """Create job from dictionary."""
        return cls(**data)


class QueueService:
    """Service for managing Redis-based job queue."""

    # Redis key patterns
    QUEUE_KEY = "tekup:jobs"  # Main job queue (sorted set by priority)
    PROCESSING_KEY = "tekup:processing"  # Jobs currently being processed
    RESULTS_KEY = "tekup:results:{job_id}"  # Job results (hash)
    DLQ_KEY = "tekup:dlq"  # Dead letter queue for failed jobs
    WORKER_KEY = "tekup:workers:{worker_id}"  # Worker heartbeat

    # Priority weights (lower = higher priority)
    PRIORITY_WEIGHTS = {
        JobPriority.HIGH: 1,
        JobPriority.NORMAL: 2,
        JobPriority.LOW: 3,
    }

    def __init__(self) -> None:
        """Initialize Redis connection."""
        self.redis: Redis = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
        )
        self._check_connection()

    def _check_connection(self) -> None:
        """Verify Redis connection is working."""
        try:
            self.redis.ping()
            logger.info("Redis connection established")
        except redis.ConnectionError as e:
            logger.error(f"Redis connection failed: {e}")
            raise

    def enqueue(
        self,
        document_id: UUID,
        job_type: str,
        payload: dict | None = None,
        priority: JobPriority = JobPriority.NORMAL,
        max_retries: int = 3,
    ) -> Job:
        """Add a new job to the queue.

        Args:
            document_id: UUID of the document to process
            job_type: Type of processing job (ocr, embedding, matching, full_pipeline)
            payload: Optional additional job data
            priority: Job priority level
            max_retries: Maximum retry attempts

        Returns:
            Created Job instance
        """
        job = Job(
            id=str(uuid4()),
            document_id=str(document_id),
            job_type=job_type,
            priority=priority.value,
            payload=payload or {},
            created_at=datetime.utcnow().isoformat(),
            max_retries=max_retries,
        )

        # Calculate score (priority + timestamp for FIFO within priority)
        weight = self.PRIORITY_WEIGHTS.get(priority, 2)
        score = weight * 1_000_000_000_000 + int(time.time() * 1000)

        # Add to queue
        pipe = self.redis.pipeline()
        pipe.zadd(self.QUEUE_KEY, {json.dumps(job.to_dict()): score})
        pipe.execute()

        logger.info(
            f"Enqueued job {job.id} for document {document_id}, "
            f"type={job_type}, priority={priority.value}"
        )
        return job

    def dequeue(
        self,
        worker_id: str,
        visibility_timeout: int | None = None,
    ) -> Job | None:
        """Claim the next job from the queue.

        Args:
            worker_id: Unique identifier for the claiming worker
            visibility_timeout: Seconds before job becomes visible again

        Returns:
            Job instance if available, None otherwise
        """
        if visibility_timeout is None:
            visibility_timeout = settings.JOB_VISIBILITY_TIMEOUT

        # Get and remove the highest priority job atomically
        result = self.redis.zpopmin(self.QUEUE_KEY, count=1)
        if not result:
            return None

        job_data, score = result[0]
        job = Job.from_dict(json.loads(job_data))
        job.worker_id = worker_id
        job.started_at = datetime.utcnow().isoformat()
        job.attempts += 1

        # Add to processing set with timeout score
        timeout_score = time.time() + visibility_timeout
        self.redis.zadd(
            self.PROCESSING_KEY,
            {json.dumps(job.to_dict()): timeout_score},
        )

        # Update worker heartbeat
        self._update_worker_heartbeat(worker_id)

        logger.info(f"Worker {worker_id} claimed job {job.id}")
        return job

    def complete(
        self,
        job: Job,
        result: dict | None = None,
    ) -> None:
        """Mark a job as successfully completed.

        Args:
            job: The job that was completed
            result: Optional result data to store
        """
        # Remove from processing set
        self._remove_from_processing(job)

        # Store result with TTL
        if result:
            result_key = self.RESULTS_KEY.format(job_id=job.id)
            self.redis.hset(result_key, mapping={
                "status": "completed",
                "job_id": job.id,
                "document_id": job.document_id,
                "result": json.dumps(result),
                "completed_at": datetime.utcnow().isoformat(),
            })
            self.redis.expire(result_key, settings.JOB_RESULT_TTL)

        logger.info(f"Job {job.id} completed successfully")

    def fail(
        self,
        job: Job,
        error: str,
        requeue: bool = True,
    ) -> None:
        """Mark a job as failed.

        Args:
            job: The job that failed
            error: Error message
            requeue: Whether to requeue for retry
        """
        # Remove from processing set
        self._remove_from_processing(job)

        job.error = error

        if requeue and job.attempts < job.max_retries:
            # Requeue with exponential backoff
            delay = 2 ** job.attempts  # 2, 4, 8 seconds
            score = time.time() + delay
            self.redis.zadd(self.QUEUE_KEY, {json.dumps(job.to_dict()): score})
            logger.warning(
                f"Job {job.id} failed (attempt {job.attempts}/{job.max_retries}), "
                f"requeued with {delay}s delay: {error}"
            )
        else:
            # Move to dead letter queue
            self.redis.lpush(self.DLQ_KEY, json.dumps(job.to_dict()))
            logger.error(
                f"Job {job.id} moved to DLQ after {job.attempts} attempts: {error}"
            )

        # Store failure result
        result_key = self.RESULTS_KEY.format(job_id=job.id)
        self.redis.hset(result_key, mapping={
            "status": "failed",
            "job_id": job.id,
            "document_id": job.document_id,
            "error": error,
            "attempts": job.attempts,
            "failed_at": datetime.utcnow().isoformat(),
        })
        self.redis.expire(result_key, settings.JOB_RESULT_TTL)

    def get_result(self, job_id: str) -> dict | None:
        """Get the result of a completed job.

        Args:
            job_id: Job UUID

        Returns:
            Result dictionary if available, None otherwise
        """
        result_key = self.RESULTS_KEY.format(job_id=job_id)
        data = self.redis.hgetall(result_key)
        if not data:
            return None

        if "result" in data:
            data["result"] = json.loads(data["result"])
        return data

    def get_queue_stats(self) -> dict:
        """Get queue statistics.

        Returns:
            Dictionary with queue metrics
        """
        return {
            "pending": self.redis.zcard(self.QUEUE_KEY),
            "processing": self.redis.zcard(self.PROCESSING_KEY),
            "dead_letter": self.redis.llen(self.DLQ_KEY),
        }

    def recover_stale_jobs(self, timeout: int = 300) -> int:
        """Recover jobs that have exceeded visibility timeout.

        Args:
            timeout: Seconds after which jobs are considered stale

        Returns:
            Number of jobs recovered
        """
        # Find jobs with expired timeout
        cutoff = time.time()
        stale_jobs = self.redis.zrangebyscore(
            self.PROCESSING_KEY,
            "-inf",
            cutoff,
        )

        recovered = 0
        for job_data in stale_jobs:
            job = Job.from_dict(json.loads(job_data))
            # Remove from processing
            self.redis.zrem(self.PROCESSING_KEY, job_data)
            # Requeue or move to DLQ
            self.fail(job, "Visibility timeout exceeded", requeue=True)
            recovered += 1

        if recovered > 0:
            logger.warning(f"Recovered {recovered} stale jobs")
        return recovered

    def get_document_jobs(self, document_id: UUID) -> list[dict]:
        """Get all jobs for a specific document.

        Args:
            document_id: Document UUID

        Returns:
            List of job data dictionaries
        """
        jobs = []
        doc_id_str = str(document_id)

        # Check pending queue
        pending = self.redis.zrange(self.QUEUE_KEY, 0, -1)
        for job_data in pending:
            job = json.loads(job_data)
            if job.get("document_id") == doc_id_str:
                job["status"] = "pending"
                jobs.append(job)

        # Check processing
        processing = self.redis.zrange(self.PROCESSING_KEY, 0, -1)
        for job_data in processing:
            job = json.loads(job_data)
            if job.get("document_id") == doc_id_str:
                job["status"] = "processing"
                jobs.append(job)

        return jobs

    def cancel_document_jobs(self, document_id: UUID) -> int:
        """Cancel all pending jobs for a document.

        Args:
            document_id: Document UUID

        Returns:
            Number of jobs cancelled
        """
        doc_id_str = str(document_id)
        cancelled = 0

        # Find and remove from pending queue
        pending = self.redis.zrange(self.QUEUE_KEY, 0, -1)
        for job_data in pending:
            job = json.loads(job_data)
            if job.get("document_id") == doc_id_str:
                self.redis.zrem(self.QUEUE_KEY, job_data)
                cancelled += 1

        if cancelled > 0:
            logger.info(f"Cancelled {cancelled} jobs for document {document_id}")
        return cancelled

    def _remove_from_processing(self, job: Job) -> None:
        """Remove a job from the processing set."""
        # Find and remove the job
        processing = self.redis.zrange(self.PROCESSING_KEY, 0, -1)
        for job_data in processing:
            data = json.loads(job_data)
            if data.get("id") == job.id:
                self.redis.zrem(self.PROCESSING_KEY, job_data)
                break

    def _update_worker_heartbeat(self, worker_id: str) -> None:
        """Update worker heartbeat timestamp."""
        worker_key = self.WORKER_KEY.format(worker_id=worker_id)
        self.redis.setex(worker_key, 60, datetime.utcnow().isoformat())


@lru_cache
def get_queue_service() -> QueueService:
    """Get singleton queue service instance.

    Returns:
        QueueService singleton
    """
    return QueueService()
