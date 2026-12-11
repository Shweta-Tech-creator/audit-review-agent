"""Compliance audit logger writing to SQLite and append-only JSONL."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import uuid

from config.settings import settings

logger = logging.getLogger(__name__)


class AuditLogger:
    """Append-only compliance audit trail for all system actions."""

    def __init__(
        self,
        db_path: Path | None = None,
        jsonl_path: Path | None = None,
    ) -> None:
        self.db_path = db_path or settings.sqlite_db_path
        self.jsonl_path = jsonl_path or settings.audit_log_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    log_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    client_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    document_id TEXT,
                    status TEXT NOT NULL,
                    details TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def log_event(
        self,
        event_type: str,
        client_id: str,
        actor: str = "system",
        document_id: str | None = None,
        status: str = "success",
        details: dict[str, Any] | str | None = None,
    ) -> str:
        """Record an immutable audit event in SQLite and JSONL."""
        log_id = f"log_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now(timezone.utc).isoformat()
        details_str = (
            json.dumps(details, default=str)
            if isinstance(details, dict)
            else str(details or "")
        )

        record = {
            "log_id": log_id,
            "timestamp": timestamp,
            "event_type": event_type,
            "client_id": client_id,
            "actor": actor,
            "document_id": document_id,
            "status": status,
            "details": details if isinstance(details, dict) else {"message": details_str},
        }

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO audit_logs (
                        log_id, timestamp, event_type, client_id, actor, document_id, status, details
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        log_id,
                        timestamp,
                        event_type,
                        client_id,
                        actor,
                        document_id,
                        status,
                        details_str,
                    ),
                )
                conn.commit()

            with self.jsonl_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, default=str) + "\n")
        except Exception as exc:
            logger.error("Failed to write audit log: %s", exc)

        return log_id

    def get_logs(
        self,
        client_id: str | None = None,
        event_type: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Query audit logs, optionally filtered by client_id and event_type."""
        query = "SELECT log_id, timestamp, event_type, client_id, actor, document_id, status, details FROM audit_logs"
        conditions: list[str] = []
        params: list[Any] = []

        if client_id:
            conditions.append("client_id = ?")
            params.append(client_id)
        if event_type:
            conditions.append("event_type = ?")
            params.append(event_type)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["details"] = json.loads(item["details"])
            except Exception:
                pass
            results.append(item)
        return results


audit_logger = AuditLogger()
