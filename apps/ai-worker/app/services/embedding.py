"""Embedding service using sentence-transformers.

Generates 384-dim embeddings using paraphrase-multilingual-MiniLM-L12-v2.
Frozen model per Section 10.3 - no retraining, learning via Correction Memory.
"""

import logging
from functools import lru_cache
from typing import Any

import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

# Lazy load to avoid import overhead
_model = None


def _get_model():
    """Lazy load the sentence transformer model."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL}")
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
        logger.info(f"Model loaded. Embedding dimension: {_model.get_sentence_embedding_dimension()}")
    return _model


class EmbeddingService:
    """Service for generating text embeddings.

    Uses paraphrase-multilingual-MiniLM-L12-v2 (384 dims).
    Supports EN and FR per project.md Section 10.1.
    """

    def __init__(self) -> None:
        """Initialize embedding service."""
        self._model = None
        self.model_name = settings.EMBEDDING_MODEL
        self.dimension = 384  # MiniLM-L12-v2

    @property
    def model(self):
        """Get the model (lazy loaded)."""
        if self._model is None:
            self._model = _get_model()
        return self._model

    def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text.

        Args:
            text: Input text (EN or FR)

        Returns:
            384-dimensional embedding as list of floats
        """
        if not text or not text.strip():
            return [0.0] * self.dimension

        embedding = self.model.encode(text, normalize_embeddings=True)
        return embedding.tolist()

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts.

        Args:
            texts: List of input texts

        Returns:
            List of 384-dimensional embeddings
        """
        if not texts:
            return []

        # Filter empty texts but keep track of indices
        valid_texts = []
        valid_indices = []
        for i, text in enumerate(texts):
            if text and text.strip():
                valid_texts.append(text)
                valid_indices.append(i)

        if not valid_texts:
            return [[0.0] * self.dimension for _ in texts]

        # Batch encode
        embeddings = self.model.encode(valid_texts, normalize_embeddings=True)

        # Reconstruct full list with zeros for empty texts
        result = [[0.0] * self.dimension for _ in texts]
        for i, idx in enumerate(valid_indices):
            result[idx] = embeddings[i].tolist()

        return result

    def cosine_similarity(self, embedding1: list[float], embedding2: list[float]) -> float:
        """Compute cosine similarity between two embeddings.

        Args:
            embedding1: First embedding
            embedding2: Second embedding

        Returns:
            Cosine similarity score (0-1)
        """
        a = np.array(embedding1)
        b = np.array(embedding2)

        # Embeddings are already normalized, so dot product = cosine similarity
        similarity = np.dot(a, b)

        # Clamp to [0, 1] for safety
        return float(max(0.0, min(1.0, similarity)))

    def embed_course(self, title: str, description: str | None = None) -> list[float]:
        """Generate embedding for a course (title + optional description).

        Args:
            title: Course title
            description: Optional course description

        Returns:
            384-dimensional embedding
        """
        if description:
            # Combine title and description with separator
            text = f"{title}. {description}"
        else:
            text = title

        return self.embed_text(text)


# Singleton instance
_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    """Get singleton embedding service instance."""
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service
