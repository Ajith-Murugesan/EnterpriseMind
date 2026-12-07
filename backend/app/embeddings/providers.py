import asyncio
import hashlib
import math
import re
from functools import lru_cache

from app.core.config import get_settings
from app.embeddings.types import EmbeddingDescriptor, EmbeddingError

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


class HashEmbeddingProvider:
    def __init__(
        self,
        *,
        dimension: int,
        model: str,
        version: str,
        normalize: bool,
    ) -> None:
        self.descriptor = EmbeddingDescriptor(
            provider="hash",
            model=model,
            version=version,
            dimension=dimension,
            normalized=normalize,
        )

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        tokens = TOKEN_PATTERN.findall(text.casefold())
        if not tokens:
            raise EmbeddingError(
                code="embedding_text_empty",
                detail="Embedding input must contain searchable text.",
                retryable=False,
            )
        vector = [0.0] * self.descriptor.dimension
        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
            first = int.from_bytes(digest[:8], "big") % self.descriptor.dimension
            second = int.from_bytes(digest[8:], "big") % self.descriptor.dimension
            vector[first] += 1.0
            vector[second] += 0.5
        if self.descriptor.normalized:
            magnitude = math.sqrt(sum(value * value for value in vector))
            vector = [value / magnitude for value in vector]
        return vector


class SentenceTransformerEmbeddingProvider:
    def __init__(
        self,
        *,
        model: str,
        version: str,
        dimension: int,
        normalize: bool,
        batch_size: int,
    ) -> None:
        self.descriptor = EmbeddingDescriptor(
            provider="sentence-transformers",
            model=model,
            version=version,
            dimension=dimension,
            normalized=normalize,
        )
        self.batch_size = batch_size
        self._model = None

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts or any(not text.strip() for text in texts):
            raise EmbeddingError(
                code="embedding_text_empty",
                detail="Embedding input must contain searchable text.",
                retryable=False,
            )
        try:
            model = await self._load_model()
            vectors = await asyncio.to_thread(
                model.encode,
                texts,
                batch_size=self.batch_size,
                normalize_embeddings=self.descriptor.normalized,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except EmbeddingError:
            raise
        except Exception as error:
            raise EmbeddingError(
                code="embedding_inference_failed",
                detail="The configured embedding model could not generate vectors.",
                retryable=True,
            ) from error
        result = [vector.tolist() for vector in vectors]
        self._validate_dimensions(result)
        return result

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([text]))[0]

    async def _load_model(self):
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as error:
            raise EmbeddingError(
                code="embedding_dependency_missing",
                detail=(
                    "Install the backend 'embeddings' optional dependency to use "
                    "Sentence Transformers."
                ),
                retryable=False,
            ) from error
        try:
            self._model = await asyncio.to_thread(
                SentenceTransformer,
                self.descriptor.model,
            )
        except Exception as error:
            raise EmbeddingError(
                code="embedding_model_load_failed",
                detail="The configured embedding model could not be loaded.",
                retryable=True,
            ) from error
        model_dimension = self._model.get_sentence_embedding_dimension()
        if model_dimension != self.descriptor.dimension:
            raise EmbeddingError(
                code="embedding_dimension_mismatch",
                detail=(
                    f"Model dimension {model_dimension} does not match configured "
                    f"dimension {self.descriptor.dimension}."
                ),
                retryable=False,
            )
        return self._model

    def _validate_dimensions(self, vectors: list[list[float]]) -> None:
        if any(len(vector) != self.descriptor.dimension for vector in vectors):
            raise EmbeddingError(
                code="embedding_dimension_mismatch",
                detail="The embedding provider returned an unexpected vector dimension.",
                retryable=False,
            )


@lru_cache
def get_embedding_provider():
    settings = get_settings()
    if settings.embedding_provider == "sentence-transformers":
        return SentenceTransformerEmbeddingProvider(
            model=settings.embedding_model,
            version=settings.embedding_model_version,
            dimension=settings.embedding_dimension,
            normalize=settings.embedding_normalize,
            batch_size=settings.embedding_batch_size,
        )
    return HashEmbeddingProvider(
        dimension=settings.embedding_dimension,
        model=settings.embedding_model,
        version=settings.embedding_model_version,
        normalize=settings.embedding_normalize,
    )
