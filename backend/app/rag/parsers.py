"""Document validation and text extraction for PDF, DOCX, TXT, and MD."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re

from docx import Document as DocxDocument
from pypdf import PdfReader


ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "md"}

ALLOWED_MIME_PREFIXES: dict[str, set[str]] = {
    "pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    "docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    "txt": {"text/plain", "application/octet-stream"},
    "md": {"text/markdown", "text/plain", "text/x-markdown", "application/octet-stream"},
}


class DocumentParseError(Exception):
    """Raised when an uploaded document is unsupported, corrupt, or has no extractable text."""


@dataclass
class ExtractedSection:
    """Extracted text segment with preserved page number and section title."""

    page_number: int
    section_title: str
    text: str


@dataclass
class ParsedDocument:
    """Result of parsing a validated document."""

    file_type: str
    page_count: int
    sections: list[ExtractedSection]


def clean_extracted_text(text: str) -> str:
    """Normalize whitespace while preserving code blocks, error codes, and URLs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def validate_file_type(filename: str, content_type: str | None) -> str:
    """Validate file extension and MIME type; return normalized extension."""
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentParseError(
            f"Unsupported file type '.{ext or 'none'}'. Allowed types: .pdf, .docx, .txt, .md."
        )
    if content_type:
        base_mime = content_type.split(";")[0].strip().lower()
        if base_mime and base_mime not in ALLOWED_MIME_PREFIXES[ext]:
            raise DocumentParseError(
                f"MIME type '{base_mime}' does not match '.{ext}' document."
            )
    return ext


def _parse_pdf(raw_bytes: bytes) -> ParsedDocument:
    try:
        reader = PdfReader(BytesIO(raw_bytes))
    except Exception as exc:
        raise DocumentParseError(f"Corrupt or unreadable PDF file: {exc}") from exc

    page_count = len(reader.pages)
    if page_count == 0:
        raise DocumentParseError("PDF file contains zero pages.")

    sections: list[ExtractedSection] = []
    for idx, page in enumerate(reader.pages, start=1):
        extracted = clean_extracted_text(page.extract_text() or "")
        if extracted:
            sections.append(
                ExtractedSection(
                    page_number=idx,
                    section_title=f"Page {idx}",
                    text=extracted,
                )
            )

    if not sections:
        raise DocumentParseError(
            "No extractable text found in PDF. Scanned/image-only PDFs require OCR, which is not enabled."
        )

    return ParsedDocument(file_type="pdf", page_count=page_count, sections=sections)


def _parse_docx(raw_bytes: bytes) -> ParsedDocument:
    try:
        doc = DocxDocument(BytesIO(raw_bytes))
    except Exception as exc:
        raise DocumentParseError(f"Corrupt or unreadable DOCX file: {exc}") from exc

    sections: list[ExtractedSection] = []
    current_heading = "General"
    buffer: list[str] = []

    for para in doc.paragraphs:
        text = clean_extracted_text(para.text)
        if not text:
            continue
        style_name = (para.style.name if para.style else "") or ""
        if style_name.lower().startswith("heading"):
            if buffer:
                sections.append(
                    ExtractedSection(
                        page_number=1,
                        section_title=current_heading,
                        text="\n\n".join(buffer),
                    )
                )
                buffer = []
            current_heading = text[:200]
        else:
            buffer.append(text)

    if buffer:
        sections.append(
            ExtractedSection(
                page_number=1,
                section_title=current_heading,
                text="\n\n".join(buffer),
            )
        )

    if not sections:
        raise DocumentParseError("DOCX document contains no extractable text.")

    return ParsedDocument(file_type="docx", page_count=1, sections=sections)


def _parse_text_or_markdown(raw_bytes: bytes, file_type: str) -> ParsedDocument:
    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        try:
            decoded = raw_bytes.decode("latin-1")
        except Exception as exc:
            raise DocumentParseError("Unable to decode text file.") from exc

    cleaned = clean_extracted_text(decoded)
    if not cleaned:
        raise DocumentParseError(f"{file_type.upper()} file is empty.")

    if file_type == "md":
        sections: list[ExtractedSection] = []
        current_heading = "General"
        buffer: list[str] = []
        for line in cleaned.split("\n"):
            heading_match = re.match(r"^(#{1,6})\s+(.+)$", line.strip())
            if heading_match:
                if buffer:
                    text_block = clean_extracted_text("\n".join(buffer))
                    if text_block:
                        sections.append(
                            ExtractedSection(
                                page_number=1,
                                section_title=current_heading,
                                text=text_block,
                            )
                        )
                    buffer = []
                current_heading = heading_match.group(2).strip()[:200]
            else:
                buffer.append(line)
        if buffer:
            text_block = clean_extracted_text("\n".join(buffer))
            if text_block:
                sections.append(
                    ExtractedSection(
                        page_number=1,
                        section_title=current_heading,
                        text=text_block,
                    )
                )
        if sections:
            return ParsedDocument(file_type="md", page_count=1, sections=sections)

    return ParsedDocument(
        file_type=file_type,
        page_count=1,
        sections=[ExtractedSection(page_number=1, section_title="General", text=cleaned)],
    )


def parse_document_bytes(
    *, filename: str, content_type: str | None, raw_bytes: bytes
) -> ParsedDocument:
    """Validate and extract structured sections from an uploaded file."""
    file_type = validate_file_type(filename, content_type)
    if len(raw_bytes) == 0:
        raise DocumentParseError("Uploaded file is empty.")

    if file_type == "pdf":
        return _parse_pdf(raw_bytes)
    if file_type == "docx":
        return _parse_docx(raw_bytes)
    return _parse_text_or_markdown(raw_bytes, file_type)
