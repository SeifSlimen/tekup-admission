"""Redis queue service for job consumption.

Mirrors the API's queue service for consuming jobs.
"""

import json
import logging
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from functools import lru_cache
from typing import Any

import redis
from redis import Redis

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class Job:
    """Represents a processing job from the queue."""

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
    """Service for consuming jobs from Redis queue."""

    # Redis key patterns (must match API's queue.py)
    QUEUE_KEY = "tekup:jobs"
    PROCESSING_KEY = "tekup:processing"
    RESULTS_KEY = "tekup:results:{job_id}"
    DLQ_KEY = "tekup:dlq"
    WORKER_KEY = "tekup:workers:{worker_id}"

    def __init__(self) -> None:
        """Initialize Redis connection."""
        self.redis: Redis = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
        )
        self.worker_id = f"worker-{settings.WORKER_ID}"
        self._check_connection()

    def _check_connection(self) -> None:
        """Verify Redis connection."""
        try:
            self.redis.ping()
            logger.info(f"Redis connected. Worker ID: {self.worker_id}")
        except redis.ConnectionError as e:
            logger.error(f"Redis connection failed: {e}")
            raise

    def claim_job(self, visibility_timeout: int | None = None) -> Job | None:
        """Claim the next job from the queue.

        Args:
            visibility_timeout: Seconds before job becomes visible again

        Returns:
            Job if available, None otherwise
        """
        if visibility_timeout is None:
            visibility_timeout = settings.WORKER_VISIBILITY_TIMEOUT

        # Atomically get and remove highest priority job
        result = self.redis.zpopmin(self.QUEUE_KEY, count=1)
        if not result:
            return None

        job_data, score = result[0]
        job = Job.from_dict(json.loads(job_data))
        job.worker_id = self.worker_id
        job.started_at = datetime.utcnow().isoformat()
        job.attempts += 1

        # Add to processing set with timeout score
        timeout_score = time.time() + visibility_timeout
        self.redis.zadd(
            self.PROCESSING_KEY,
            {json.dumps(job.to_dict()): timeout_score},
        )

        # Update heartbeat
        self._heartbeat()

        logger.info(f"Claimed job {job.id} (type={job.job_type}, attempt={job.attempts})")
        return job

    def complete_job(self, job: Job, result: dict | None = None) -> None:
        """Mark job as successfully completed.

        Args:
            job: The completed job
            result: Optional result data
        """
        self._remove_from_processing(job)

        # Store result
        if result:
            result_key = self.RESULTS_KEY.format(job_id=job.id)
            self.redis.hset(result_key, mapping={
                "status": "completed",
                "job_id": job.id,
                "document_id": job.document_id,
                "result": json.dumps(result),
                "completed_at": datetime.utcnow().isoformat(),
                "worker_id": self.worker_id,
            })
            self.redis.expire(result_key, 86400)  # 24 hour TTL

        logger.info(f"Completed job {job.id}")

    def fail_job(self, job: Job, error: str, requeue: bool = True) -> None:
        """Mark job as failed.

        Args:
            job: The failed job
            error: Error message
            requeue: Whether to requeue for retry
        """
        self._remove_from_processing(job)
        job.error = error

        if requeue and job.attempts < job.max_retries:
            # Requeue with exponential backoff
            delay = 2 ** job.attempts
            score = time.time() + delay
            self.redis.zadd(self.QUEUE_KEY, {json.dumps(job.to_dict()): score})
            logger.warning(
                f"Job {job.id} failed (attempt {job.attempts}/{job.max_retries}), "
                f"requeued with {delay}s delay: {error}"
            )
        else:
            # Move to dead letter queue
            self.redis.lpush(self.DLQ_KEY, json.dumps(job.to_dict()))
            logger.error(f"Job {job.id} moved to DLQ: {error}")

        # Store failure info
        result_key = self.RESULTS_KEY.format(job_id=job.id)
        self.redis.hset(result_key, mapping={
            "status": "failed",
            "job_id": job.id,
            "document_id": job.document_id,
            "error": error,
            "attempts": job.attempts,
            "failed_at": datetime.utcnow().isoformat(),
            "worker_id": self.worker_id,
        })
        self.redis.expire(result_key, 86400)

    def _remove_from_processing(self, job: Job) -> None:
        """Remove job from processing set."""
        processing = self.redis.zrange(self.PROCESSING_KEY, 0, -1)
        for job_data in processing:
            data = json.loads(job_data)
            if data.get("id") == job.id:
                self.redis.zrem(self.PROCESSING_KEY, job_data)
                break

    def _heartbeat(self) -> None:
        """Update worker heartbeat."""
        worker_key = self.WORKER_KEY.format(worker_id=self.worker_id)
        self.redis.setex(worker_key, 60, datetime.utcnow().isoformat())

    def get_queue_stats(self) -> dict:
        """Get queue statistics."""
        return {
            "pending": self.redis.zcard(self.QUEUE_KEY),
            "processing": self.redis.zcard(self.PROCESSING_KEY),
            "dead_letter": self.redis.llen(self.DLQ_KEY),
        }


@lru_cache
def get_queue_service() -> QueueService:
    """Get singleton queue service instance."""
    return QueueService()
