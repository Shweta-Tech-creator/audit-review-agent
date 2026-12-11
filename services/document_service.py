"""Document, standards, and review-notes persistence and ingestion service."""

from __future__ import annotations

import logging
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from config.settings import settings
from guardrails.audit_logger import audit_logger
from guardrails.security import sanitize_untrusted_document, validate_tenant_access
from rag.document_loader import extract_document
from rag.text_splitter import split_sections_into_chunks
from rag.vector_store import VectorStoreManager, vector_store
from schemas.review_notes import ReviewNotes
from schemas.workpaper import StandardClause, Workpaper, WorkpaperSection

logger = logging.getLogger(__name__)


class DocumentService:
    """Manages workpapers, accounting standards, and review notes in SQLite & ChromaDB."""

    def __init__(
        self,
        db_path: Path | None = None,
        store: VectorStoreManager | None = None,
    ) -> None:
        self.db_path = db_path or settings.sqlite_db_path
        self.store = store or vector_store
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workpapers (
                    document_id TEXT PRIMARY KEY,
                    client_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    reporting_period TEXT NOT NULL,
                    year_type TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    processing_status TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS standards (
                    standard_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    framework TEXT NOT NULL,
                    standard_code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS review_notes (
                    review_id TEXT PRIMARY KEY,
                    workpaper_id TEXT NOT NULL,
                    client_id TEXT NOT NULL,
                    reporting_period TEXT NOT NULL,
                    reviewer_status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    reviewed_at TEXT,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def ingest_workpaper(
        self,
        file_bytes: bytes,
        filename: str,
        client_id: str,
        document_type: str,
        reporting_period: str,
        year_type: Literal["current", "previous"] = "current",
        actor: str = "auditor",
    ) -> Workpaper:
        """Save, extract, sanitize, chunk, and index an uploaded workpaper."""
        doc_id = f"wp_{uuid.uuid4().hex[:10]}"
        target_dir = (
            settings.previous_year_dir
            if year_type == "previous"
            else settings.workpapers_dir
        ) / client_id
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(filename).name
        dest_path = target_dir / f"{doc_id}_{safe_name}"
        dest_path.write_bytes(file_bytes)

        try:
            sections, full_text, page_count = extract_document(dest_path)
            if not full_text.strip():
                raise ValueError("No extractable text found in document.")

            sanitized_text, injection_flags = sanitize_untrusted_document(
                full_text, client_id=client_id, document_id=doc_id
            )
            sanitized_sections: list[WorkpaperSection] = []
            for sec in sections:
                clean_sec_text, _ = sanitize_untrusted_document(
                    sec.content, client_id=client_id, document_id=doc_id
                )
                sanitized_sections.append(
                    sec.model_copy(update={"content": clean_sec_text or sec.content})
                )

            wp = Workpaper(
                document_id=doc_id,
                filename=safe_name,
                document_type=document_type,
                reporting_period=reporting_period,
                client_id=client_id,
                year_type=year_type,
                sections=sanitized_sections,
                extracted_content=sanitized_text,
                page_count=page_count,
                processing_status="processed",
                metadata={
                    "file_path": str(dest_path),
                    "injection_flags": injection_flags,
                },
            )

            chunks = split_sections_into_chunks(
                wp.sections,
                base_metadata={
                    "document_id": wp.document_id,
                    "filename": wp.filename,
                    "client_id": wp.client_id,
                    "document_type": wp.document_type,
                    "reporting_period": wp.reporting_period,
                    "year_type": wp.year_type,
                    "doc_category": (
                        "prior_workpaper"
                        if year_type == "previous"
                        else "current_workpaper"
                    ),
                },
            )
            self.store.add_workpaper_chunks(chunks)

            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO workpapers (
                        document_id, client_id, filename, document_type, reporting_period,
                        year_type, page_count, processing_status, uploaded_at, file_path, payload
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        wp.document_id,
                        wp.client_id,
                        wp.filename,
                        wp.document_type,
                        wp.reporting_period,
                        wp.year_type,
                        wp.page_count,
                        wp.processing_status,
                        wp.uploaded_at.isoformat(),
                        str(dest_path),
                        wp.model_dump_json(),
                    ),
                )
                conn.commit()

            audit_logger.log_event(
                event_type="workpaper_upload",
                client_id=client_id,
                actor=actor,
                document_id=wp.document_id,
                status="success",
                details={
                    "filename": wp.filename,
                    "year_type": year_type,
                    "document_type": document_type,
                    "reporting_period": reporting_period,
                    "chunks_indexed": len(chunks),
                    "injection_flags": injection_flags,
                },
            )
            return wp

        except Exception as exc:
            logger.error("Failed to ingest workpaper %s: %s", safe_name, exc)
            failed_wp = Workpaper(
                document_id=doc_id,
                filename=safe_name,
                document_type=document_type,
                reporting_period=reporting_period,
                client_id=client_id,
                year_type=year_type,
                sections=[],
                extracted_content="",
                page_count=1,
                processing_status="failed",
                metadata={"file_path": str(dest_path), "error": str(exc)},
            )
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO workpapers (
                        document_id, client_id, filename, document_type, reporting_period,
                        year_type, page_count, processing_status, uploaded_at, file_path, payload
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        failed_wp.document_id,
                        failed_wp.client_id,
                        failed_wp.filename,
                        failed_wp.document_type,
                        failed_wp.reporting_period,
                        failed_wp.year_type,
                        failed_wp.page_count,
                        failed_wp.processing_status,
                        failed_wp.uploaded_at.isoformat(),
                        str(dest_path),
                        failed_wp.model_dump_json(),
                    ),
                )
                conn.commit()

            audit_logger.log_event(
                event_type="workpaper_upload",
                client_id=client_id,
                actor=actor,
                document_id=doc_id,
                status="failed",
                details={"filename": safe_name, "error": str(exc)},
            )
            return failed_wp

    def ingest_standard(
        self,
        file_bytes: bytes,
        filename: str,
        framework: Literal["GAAP", "IFRS", "OTHER"],
        standard_code: str,
        title: str,
        actor: str = "admin",
    ) -> StandardClause:
        """Save, extract, chunk, and index an accounting standard document."""
        std_id = f"std_{uuid.uuid4().hex[:10]}"
        settings.standards_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(filename).name
        dest_path = settings.standards_dir / f"{std_id}_{safe_name}"
        dest_path.write_bytes(file_bytes)

        sections, full_text, _ = extract_document(dest_path)
        if not full_text.strip():
            raise ValueError("No extractable text found in standard document.")

        std = StandardClause(
            standard_id=std_id,
            filename=safe_name,
            framework=framework,
            standard_code=standard_code.strip(),
            title=title.strip(),
            sections=sections,
            extracted_content=full_text,
        )

        chunks = split_sections_into_chunks(
            std.sections,
            base_metadata={
                "document_id": std.standard_id,
                "filename": std.filename,
                "framework": std.framework,
                "standard_code": std.standard_code,
                "title": std.title,
                "doc_category": "standard",
            },
        )
        self.store.add_standard_chunks(chunks)

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO standards (
                    standard_id, filename, framework, standard_code, title,
                    uploaded_at, file_path, payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    std.standard_id,
                    std.filename,
                    std.framework,
                    std.standard_code,
                    std.title,
                    std.uploaded_at.isoformat(),
                    str(dest_path),
                    std.model_dump_json(),
                ),
            )
            conn.commit()

        audit_logger.log_event(
            event_type="standard_upload",
            client_id="global_standards",
            actor=actor,
            document_id=std.standard_id,
            status="success",
            details={
                "framework": framework,
                "standard_code": standard_code,
                "title": title,
                "chunks_indexed": len(chunks),
            },
        )
        return std

    def get_workpaper(self, document_id: str, client_id: str) -> Workpaper | None:
        """Fetch a single workpaper while enforcing tenant isolation."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT client_id, payload FROM workpapers WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        if not row:
            return None
        owner_client_id, payload = row
        validate_tenant_access(
            requested_client_id=owner_client_id,
            active_client_id=client_id,
            resource_id=document_id,
        )
        return Workpaper.model_validate_json(payload)

    def list_workpapers(
        self,
        client_id: str,
        year_type: str | None = None,
        document_type: str | None = None,
    ) -> list[Workpaper]:
        """List all workpapers belonging to the active client/tenant."""
        query = "SELECT payload FROM workpapers WHERE client_id = ?"
        params: list[Any] = [client_id]
        if year_type:
            query += " AND year_type = ?"
            params.append(year_type)
        if document_type:
            query += " AND document_type = ?"
            params.append(document_type)
        query += " ORDER BY uploaded_at DESC"

        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [Workpaper.model_validate_json(r[0]) for r in rows]

    def list_standards(self, framework: str | None = None) -> list[StandardClause]:
        """List all uploaded GAAP/IFRS standards."""
        query = "SELECT payload FROM standards"
        params: list[Any] = []
        if framework:
            query += " WHERE framework = ?"
            params.append(framework)
        query += " ORDER BY uploaded_at DESC"

        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [StandardClause.model_validate_json(r[0]) for r in rows]

    def save_review_notes(self, notes: ReviewNotes) -> None:
        """Persist ReviewNotes in SQLite."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO review_notes (
                    review_id, workpaper_id, client_id, reporting_period,
                    reviewer_status, created_at, reviewed_at, payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    notes.review_id,
                    notes.workpaper_id,
                    notes.client_id,
                    notes.reporting_period,
                    notes.reviewer_status,
                    notes.created_at.isoformat(),
                    notes.reviewed_at.isoformat() if notes.reviewed_at else None,
                    notes.model_dump_json(),
                ),
            )
            conn.commit()

    def list_review_notes(self, client_id: str) -> list[ReviewNotes]:
        """List all review notes for a client."""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT payload FROM review_notes WHERE client_id = ? ORDER BY created_at DESC",
                (client_id,),
            ).fetchall()
        return [ReviewNotes.model_validate_json(r[0]) for r in rows]

    def get_review_notes_by_workpaper(
        self, workpaper_id: str, client_id: str
    ) -> ReviewNotes | None:
        """Get the latest review notes for a specific workpaper."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT payload FROM review_notes
                WHERE workpaper_id = ? AND client_id = ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (workpaper_id, client_id),
            ).fetchone()
        return ReviewNotes.model_validate_json(row[0]) if row else None

    def update_reviewer_decision(
        self,
        review_id: str,
        client_id: str,
        decision: Literal["approved", "rejected", "changes_requested"],
        reviewer_name: str,
        comments: str = "",
    ) -> ReviewNotes:
        """Record senior reviewer approval, rejection, or change request."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT client_id, payload FROM review_notes WHERE review_id = ?",
                (review_id,),
            ).fetchone()
        if not row:
            raise ValueError(f"ReviewNotes '{review_id}' not found.")
        owner_client_id, payload = row
        validate_tenant_access(
            requested_client_id=owner_client_id,
            active_client_id=client_id,
            actor=reviewer_name,
            resource_id=review_id,
        )

        notes = ReviewNotes.model_validate_json(payload)
        updated = notes.model_copy(
            update={
                "reviewer_status": decision,
                "reviewer_name": reviewer_name.strip(),
                "reviewer_comments": comments.strip(),
                "reviewed_at": datetime.now(timezone.utc),
            }
        )
        # Re-validate with Pydantic
        validated = ReviewNotes.model_validate(updated.model_dump())
        self.save_review_notes(validated)

        audit_logger.log_event(
            event_type="reviewer_decision",
            client_id=client_id,
            actor=reviewer_name.strip(),
            document_id=validated.workpaper_id,
            status=decision,
            details={
                "review_id": review_id,
                "decision": decision,
                "comments": comments.strip(),
            },
        )
        return validated


document_service = DocumentService()
