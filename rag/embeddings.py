"""Embedding function provider for ChromaDB (Gemini or local deterministic fallback)."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from pathlib import Path
from typing import Any

from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from config.settings import settings

logger = logging.getLogger(__name__)


class LocalHashEmbeddingFunction(EmbeddingFunction[Documents]):
    """
    Lightweight, zero-network deterministic n-gram embedding function (384-dim)
    used when neither Gemini embeddings nor cached ONNX model weights are available.
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "local_hash_embedding"

    def get_config(self) -> dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "LocalHashEmbeddingFunction":
        return LocalHashEmbeddingFunction(dim=int(config.get("dim", 384)))

    def __call__(self, input: Documents) -> Embeddings:
        embeddings: Embeddings = []
        for text in input:
            vec = [0.0] * self.dim
            tokens = re.findall(r"[a-z0-9_]+", (text or "").lower())
            if not tokens:
                embeddings.append(vec)
                continue
            features = tokens + [
                f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)
            ]
            for feat in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self.dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            embeddings.append([v / norm for v in vec])
        return embeddings


class GeminiEmbeddingFunction(EmbeddingFunction[Documents]):
    """ChromaDB-compatible embedding function backed by Google Gemini API."""

    def __init__(self, api_key: str, model: str) -> None:
        from google import genai

        self.api_key = api_key
        self.model = model
        self.client = genai.Client(api_key=api_key)

    @staticmethod
    def name() -> str:
        return "gemini_embedding"

    def get_config(self) -> dict[str, Any]:
        return {"model": self.model}

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "GeminiEmbeddingFunction":
        return GeminiEmbeddingFunction(
            api_key=settings.gemini_api_key,
            model=str(config.get("model", settings.gemini_embedding_model)),
        )

    def __call__(self, input: Documents) -> Embeddings:
        response = self.client.models.embed_content(
            model=self.model,
            contents=list(input),
        )
        return [list(emb.values) for emb in response.embeddings]


def _has_cached_onnx_model() -> bool:
    onnx_dir = Path.home() / ".cache" / "chroma" / "onnx_models" / "all-MiniLM-L6-v2"
    model_file = onnx_dir / "model.onnx"
    tar_file = onnx_dir / "onnx.tar.gz"
    return (model_file.exists() and model_file.stat().st_size > 1_000_000) or (
        tar_file.exists() and tar_file.stat().st_size > 1_000_000
    )


def get_embedding_function() -> EmbeddingFunction[Any]:
    """
    Return the configured ChromaDB embedding function:
    1. Gemini embeddings if USE_GEMINI_EMBEDDINGS=true and GEMINI_API_KEY is set.
    2. ChromaDB's DefaultEmbeddingFunction if ONNX weights are already cached locally.
    3. LocalHashEmbeddingFunction for fast offline/sandboxed operation.
    """
    if settings.use_gemini_embeddings and settings.has_gemini_key:
        try:
            return GeminiEmbeddingFunction(
                api_key=settings.gemini_api_key,
                model=settings.gemini_embedding_model,
            )
        except Exception as exc:
            logger.warning(
                "Gemini embeddings unavailable (%s); falling back to local embeddings.",
                exc,
            )

    if _has_cached_onnx_model():
        try:
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

            return DefaultEmbeddingFunction()
        except Exception as exc:
            logger.warning("DefaultEmbeddingFunction unavailable (%s).", exc)

    return LocalHashEmbeddingFunction()
