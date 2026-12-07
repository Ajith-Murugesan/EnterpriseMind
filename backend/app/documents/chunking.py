from dataclasses import dataclass

from app.core.config import get_settings
from app.documents.parsers import ParsedDocument


class ChunkingError(Exception):
    pass


@dataclass(frozen=True)
class ChunkData:
    index: int
    content: str
    page_number: int | None
    section: str | None


def chunk_document(parsed: ParsedDocument) -> list[ChunkData]:
    settings = get_settings()
    chunks: list[ChunkData] = []
    for section in parsed.sections:
        content = section.content
        start = 0
        while start < len(content):
            target_end = min(start + settings.document_chunk_size, len(content))
            end = target_end
            if target_end < len(content):
                boundary = max(
                    content.rfind("\n", start, target_end),
                    content.rfind(". ", start, target_end),
                    content.rfind(" ", start, target_end),
                )
                if boundary > start + settings.document_chunk_size // 2:
                    end = boundary + 1
            value = content[start:end].strip()
            if value:
                chunks.append(
                    ChunkData(
                        index=len(chunks),
                        content=value,
                        page_number=section.page_number,
                        section=section.section,
                    )
                )
            if len(chunks) > settings.document_max_chunks:
                raise ChunkingError("Document exceeds the configured maximum chunk count.")
            if end >= len(content):
                break
            start = max(start + 1, end - settings.document_chunk_overlap)
    if not chunks:
        raise ChunkingError("Document did not produce any indexable chunks.")
    return chunks
