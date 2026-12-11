"""Document loader for PDF, DOCX, and text/markdown audit documents."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Tuple

from docx import Document as DocxDocument
from pypdf import PdfReader

from schemas.workpaper import WorkpaperSection

logger = logging.getLogger(__name__)

SECTION_HEADING_RE = re.compile(
    r"^(?:section\s+\d+(?:\.\d+)*[:.\-\s]*.*|\d+(?:\.\d+)*\.\s+[A-Z].*|\d+(?:\.\d+)+\s+[A-Z].*|ASC\s+\d+[^\n]*|IFRS\s+\d+[^\n]*|IAS\s+\d+[^\n]*|[A-Z][A-Z\s/&,\-]{4,60})$"
)


def _split_page_into_sections(
    page_text: str, page_number: int, start_idx: int = 1
) -> list[WorkpaperSection]:
    """Split a single page's text into logical sections based on headings."""
    lines = [line.rstrip() for line in page_text.splitlines()]
    sections: list[WorkpaperSection] = []
    current_title = f"Page {page_number} - General"
    current_lines: list[str] = []
    sec_counter = start_idx

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current_lines:
                current_lines.append("")
            continue

        is_heading = (
            bool(SECTION_HEADING_RE.match(stripped))
            and len(stripped) <= 90
            and not stripped.endswith(".")
        )
        if is_heading and current_lines:
            body = "\n".join(current_lines).strip()
            if body:
                sections.append(
                    WorkpaperSection(
                        section_id=f"sec_{page_number}_{sec_counter}",
                        title=current_title,
                        page_number=page_number,
                        content=body,
                    )
                )
                sec_counter += 1
            current_title = stripped
            current_lines = []
        elif is_heading and not current_lines:
            current_title = stripped
        else:
            current_lines.append(stripped)

    remaining = "\n".join(current_lines).strip()
    if remaining:
        sections.append(
            WorkpaperSection(
                section_id=f"sec_{page_number}_{sec_counter}",
                title=current_title,
                page_number=page_number,
                content=remaining,
            )
        )
    return sections


def load_pdf(file_path: Path) -> Tuple[list[WorkpaperSection], str, int]:
    """Extract sections, full text, and page count from a PDF file."""
    reader = PdfReader(str(file_path))
    all_sections: list[WorkpaperSection] = []
    page_texts: list[str] = []

    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = raw_text.strip()
        if not cleaned:
            continue
        page_texts.append(f"[Page {idx}]\n{cleaned}")
        page_sections = _split_page_into_sections(cleaned, page_number=idx)
        all_sections.extend(page_sections)

    full_text = "\n\n".join(page_texts).strip()
    return all_sections, full_text, max(len(reader.pages), 1)


def load_docx(file_path: Path) -> Tuple[list[WorkpaperSection], str, int]:
    """Extract sections, full text, and estimated page count from a DOCX file."""
    doc = DocxDocument(str(file_path))
    sections: list[WorkpaperSection] = []
    current_title = "Document Overview"
    current_lines: list[str] = []
    sec_counter = 1
    approx_page = 1
    char_count = 0

    def flush_section() -> None:
        nonlocal sec_counter
        body = "\n".join(current_lines).strip()
        if body:
            sections.append(
                WorkpaperSection(
                    section_id=f"sec_docx_{sec_counter}",
                    title=current_title,
                    page_number=approx_page,
                    content=body,
                )
            )
            sec_counter += 1

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        is_heading = "heading" in style_name or (
            bool(SECTION_HEADING_RE.match(text)) and len(text) <= 90
        )

        if is_heading:
            flush_section()
            current_title = text
            current_lines = []
        else:
            current_lines.append(text)
            char_count += len(text)
            approx_page = max(1, (char_count // 2200) + 1)

    # Also extract tables so financial schedules inside DOCX tables are captured
    for t_idx, table in enumerate(doc.tables, start=1):
        table_rows: list[str] = []
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                table_rows.append(" | ".join(cells))
        if table_rows:
            current_lines.append(f"\n[Table {t_idx}]\n" + "\n".join(table_rows))

    flush_section()
    full_text = "\n\n".join(
        f"[{s.title} - Page {s.page_number}]\n{s.content}" for s in sections
    ).strip()
    return sections, full_text, max(approx_page, 1)


def load_text_file(file_path: Path) -> Tuple[list[WorkpaperSection], str, int]:
    """Extract sections from plain text or markdown files."""
    raw = file_path.read_text(encoding="utf-8", errors="replace").strip()
    if not raw:
        return [], "", 1
    sections = _split_page_into_sections(raw, page_number=1)
    return sections, raw, 1


def extract_document(file_path: Path) -> Tuple[list[WorkpaperSection], str, int]:
    """Dispatch document extraction based on file extension."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return load_pdf(file_path)
    if suffix == ".docx":
        return load_docx(file_path)
    if suffix in (".txt", ".md"):
        return load_text_file(file_path)
    raise ValueError(
        f"Unsupported file format '{suffix}'. Supported formats: PDF, DOCX, TXT, MD."
    )
