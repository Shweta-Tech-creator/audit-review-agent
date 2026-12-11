"""RAG package for document loading, chunking, embeddings, and ChromaDB retrieval."""

from rag.document_loader import extract_document
from rag.text_splitter import split_sections_into_chunks
from rag.vector_store import VectorStoreManager, vector_store
from rag.retriever import retrieve_standard_chunks, retrieve_workpaper_chunks

__all__ = [
    "extract_document",
    "split_sections_into_chunks",
    "VectorStoreManager",
    "vector_store",
    "retrieve_standard_chunks",
    "retrieve_workpaper_chunks",
]
