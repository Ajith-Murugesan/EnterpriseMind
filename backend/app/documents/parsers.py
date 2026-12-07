import io
import re
import zipfile
from dataclasses import dataclass
from typing import Protocol

from docx import Document as DocxDocument
from pypdf import PdfReader


class DocumentParseError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class ParsedSection:
    content: str
    page_number: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class ParsedDocument:
    text: str
    sections: list[ParsedSection]
    metadata: dict[str, object]


class DocumentParser(Protocol):
    def parse(self, content: bytes) -> ParsedDocument: ...


def normalize_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\u0000", "")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in value.split("\n")]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


class TextParser:
    def parse(self, content: bytes) -> ParsedDocument:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise DocumentParseError(
                "invalid_text_encoding",
                "Text documents must use UTF-8 encoding.",
            ) from error
        normalized = normalize_text(text)
        _require_content(normalized)
        return ParsedDocument(
            text=normalized,
            sections=[ParsedSection(content=normalized)],
            metadata={"encoding": "utf-8"},
        )


class PdfParser:
    def parse(self, content: bytes) -> ParsedDocument:
        try:
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted:
                raise DocumentParseError(
                    "encrypted_document",
                    "Encrypted PDF documents are not supported.",
                )
            sections = [
                ParsedSection(
                    content=normalize_text(page.extract_text() or ""),
                    page_number=index,
                )
                for index, page in enumerate(reader.pages, start=1)
            ]
        except DocumentParseError:
            raise
        except Exception as error:
            raise DocumentParseError(
                "corrupt_document",
                "The PDF could not be parsed.",
            ) from error
        sections = [section for section in sections if section.content]
        text = "\n\n".join(section.content for section in sections)
        _require_content(text)
        return ParsedDocument(
            text=text,
            sections=sections,
            metadata={"page_count": len(reader.pages)},
        )


class DocxParser:
    def parse(self, content: bytes) -> ParsedDocument:
        try:
            document = DocxDocument(io.BytesIO(content))
        except Exception as error:
            raise DocumentParseError(
                "corrupt_document",
                "The DOCX document could not be parsed.",
            ) from error
        sections: list[ParsedSection] = []
        current_heading: str | None = None
        for paragraph in document.paragraphs:
            text = normalize_text(paragraph.text)
            if not text:
                continue
            if paragraph.style and paragraph.style.name.startswith("Heading"):
                current_heading = text
            sections.append(ParsedSection(content=text, section=current_heading))
        for table in document.tables:
            rows = [
                " | ".join(normalize_text(cell.text) for cell in row.cells)
                for row in table.rows
            ]
            table_text = normalize_text("\n".join(rows))
            if table_text:
                sections.append(ParsedSection(content=table_text, section=current_heading))
        text = "\n\n".join(section.content for section in sections)
        _require_content(text)
        return ParsedDocument(
            text=text,
            sections=sections,
            metadata={
                "paragraph_count": len(document.paragraphs),
                "table_count": len(document.tables),
            },
        )


def parser_for_extension(extension: str) -> DocumentParser:
    if extension == ".pdf":
        return PdfParser()
    if extension == ".docx":
        return DocxParser()
    if extension in {".txt", ".md", ".markdown"}:
        return TextParser()
    raise DocumentParseError("unsupported_format", "The document format is not supported.")


def detect_mime_type(extension: str, content: bytes) -> str:
    if extension == ".pdf" and content.startswith(b"%PDF-"):
        return "application/pdf"
    if extension == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" in names and "word/document.xml" in names:
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        except zipfile.BadZipFile:
            pass
    if extension in {".txt", ".md", ".markdown"} and b"\x00" not in content:
        try:
            content.decode("utf-8-sig")
            return "text/markdown" if extension in {".md", ".markdown"} else "text/plain"
        except UnicodeDecodeError:
            pass
    raise DocumentParseError(
        "mime_mismatch",
        "The file content does not match its supported extension.",
    )


def _require_content(text: str) -> None:
    if not text.strip():
        raise DocumentParseError(
            "empty_document",
            "The document does not contain extractable text.",
        )
