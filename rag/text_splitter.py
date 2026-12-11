"""Text splitter preserving workpaper/standard metadata and page/section citations."""

from __future__ import annotations

from typing import Any
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config.settings import settings
from schemas.workpaper import WorkpaperSection


def split_sections_into_chunks(
    sections: list[WorkpaperSection],
    base_metadata: dict[str, Any],
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[dict[str, Any]]:
    """
    Split WorkpaperSection objects into overlapping chunks while preserving
    page_number, section_title, section_id, and tenant/document metadata.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size or settings.chunk_size,
        chunk_overlap=chunk_overlap or settings.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[dict[str, Any]] = []
    global_idx = 0

    for section in sections:
        split_texts = splitter.split_text(section.content)
        for local_idx, text in enumerate(split_texts):
            cleaned = text.strip()
            if not cleaned:
                continue
            chunk_id = f"{base_metadata['document_id']}_chunk_{global_idx}"
            meta = {
                **base_metadata,
                "section_id": section.section_id,
                "section_title": section.title,
                "page_number": int(section.page_number),
                "chunk_index": global_idx,
                "section_chunk_index": local_idx,
            }
            chunks.append(
                {
                    "id": chunk_id,
                    "text": cleaned,
                    "metadata": meta,
                }
            )
            global_idx += 1

    return chunks
