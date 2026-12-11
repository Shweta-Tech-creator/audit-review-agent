"""ChromaDB vector store manager with strict client/tenant isolation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, TypeVar

import chromadb

from config.settings import settings
from rag.embeddings import LocalHashEmbeddingFunction, get_embedding_function

logger = logging.getLogger(__name__)
T = TypeVar("T")


class VectorStoreManager:
    """Manages persistent ChromaDB collections for workpapers and accounting standards."""

    WORKPAPERS_COLLECTION = "audit_workpapers"
    STANDARDS_COLLECTION = "accounting_standards"

    def __init__(self, persist_dir: Path | None = None) -> None:
        self.persist_dir = persist_dir or settings.chroma_persist_dir
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.embedding_fn = get_embedding_function()
        self.client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._init_collections()

    def _init_collections(self) -> None:
        try:
            self.workpapers = self.client.get_or_create_collection(
                name=self.WORKPAPERS_COLLECTION,
                embedding_function=self.embedding_fn,
                metadata={"hnsw:space": "cosine"},
            )
            self.standards = self.client.get_or_create_collection(
                name=self.STANDARDS_COLLECTION,
                embedding_function=self.embedding_fn,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as exc:
            logger.warning(
                "Collection init with primary embedding failed (%s); switching to LocalHashEmbeddingFunction.",
                exc,
            )
            self.embedding_fn = LocalHashEmbeddingFunction()
            self.workpapers = self.client.get_or_create_collection(
                name=self.WORKPAPERS_COLLECTION,
                embedding_function=self.embedding_fn,
                metadata={"hnsw:space": "cosine"},
            )
            self.standards = self.client.get_or_create_collection(
                name=self.STANDARDS_COLLECTION,
                embedding_function=self.embedding_fn,
                metadata={"hnsw:space": "cosine"},
            )

    def _refresh_client(self, force_local_embeddings: bool = False) -> None:
        """Reopen PersistentClient and refresh collection handles after external updates."""
        if force_local_embeddings:
            self.embedding_fn = LocalHashEmbeddingFunction()
        try:
            chromadb.api.client.SharedSystemClient.clear_system_cache()
        except Exception:
            pass
        self.client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._init_collections()

    def _execute_resilient(self, fn: Callable[[], T]) -> T:
        """Run a ChromaDB operation, refreshing stale client/segments if needed."""
        try:
            return fn()
        except Exception as exc:
            logger.warning("ChromaDB operation failed (%s); refreshing client and retrying.", exc)
            self._refresh_client(force_local_embeddings=False)
            try:
                return fn()
            except Exception as retry_exc:
                logger.warning(
                    "Retry after refresh failed (%s); retrying with LocalHashEmbeddingFunction.",
                    retry_exc,
                )
                self._refresh_client(force_local_embeddings=True)
                return fn()

    def add_workpaper_chunks(self, chunks: list[dict[str, Any]]) -> int:
        """Upsert workpaper chunks into ChromaDB."""
        if not chunks:
            return 0
        ids = [c["id"] for c in chunks]
        docs = [c["text"] for c in chunks]
        metas = [c["metadata"] for c in chunks]
        self._execute_resilient(
            lambda: self.workpapers.upsert(ids=ids, documents=docs, metadatas=metas)
        )
        return len(chunks)

    def add_standard_chunks(self, chunks: list[dict[str, Any]]) -> int:
        """Upsert GAAP/IFRS standard chunks into ChromaDB."""
        if not chunks:
            return 0
        ids = [c["id"] for c in chunks]
        docs = [c["text"] for c in chunks]
        metas = [c["metadata"] for c in chunks]
        self._execute_resilient(
            lambda: self.standards.upsert(ids=ids, documents=docs, metadatas=metas)
        )
        return len(chunks)

    def query_workpapers(
        self,
        query: str,
        client_id: str,
        top_k: int = 5,
        document_id: str | None = None,
        year_type: str | None = None,
        reporting_period: str | None = None,
    ) -> dict[str, Any]:
        """Query workpaper chunks strictly filtered by client_id."""
        if not client_id:
            raise ValueError("client_id is required for tenant-isolated vector search.")

        filters: list[dict[str, Any]] = [{"client_id": {"$eq": client_id}}]
        if document_id:
            filters.append({"document_id": {"$eq": document_id}})
        if year_type:
            filters.append({"year_type": {"$eq": year_type}})
        if reporting_period:
            filters.append({"reporting_period": {"$eq": reporting_period}})

        where_clause: dict[str, Any] = (
            filters[0] if len(filters) == 1 else {"$and": filters}
        )

        def _do_query() -> dict[str, Any]:
            count = self.workpapers.count()
            if count == 0:
                return {"documents": [[]], "metadatas": [[]], "distances": [[]], "ids": [[]]}
            return self.workpapers.query(
                query_texts=[query],
                n_results=min(top_k, count),
                where=where_clause,
            )

        return self._execute_resilient(_do_query)

    def query_standards(
        self,
        query: str,
        top_k: int = 5,
        framework: str | None = None,
    ) -> dict[str, Any]:
        """Query GAAP/IFRS standards collection."""
        where_clause = {"framework": {"$eq": framework}} if framework else None

        def _do_query() -> dict[str, Any]:
            count = self.standards.count()
            if count == 0:
                return {"documents": [[]], "metadatas": [[]], "distances": [[]], "ids": [[]]}
            return self.standards.query(
                query_texts=[query],
                n_results=min(top_k, count),
                where=where_clause,
            )

        return self._execute_resilient(_do_query)

    def delete_document_chunks(self, document_id: str, is_standard: bool = False) -> None:
        """Delete all chunks belonging to a document_id."""
        try:
            self._execute_resilient(
                lambda: (self.standards if is_standard else self.workpapers).delete(
                    where={"document_id": {"$eq": document_id}}
                )
            )
        except Exception as exc:
            logger.warning("Failed deleting chunks for %s: %s", document_id, exc)


vector_store = VectorStoreManager()
