from dataclasses import dataclass
from typing import Protocol


class EmbeddingError(Exception):
    def __init__(self, *, code: str, detail: str, retryable: bool) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.retryable = retryable


@dataclass(frozen=True)
class EmbeddingDescriptor:
    provider: str
    model: str
    version: str
    dimension: int
    normalized: bool


class EmbeddingProvider(Protocol):
    descriptor: EmbeddingDescriptor

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...
