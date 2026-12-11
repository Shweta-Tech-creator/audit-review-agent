"""Application configuration and environment settings."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from dotenv import load_dotenv

# Resolve project root directory
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()


class Settings:
    """Centralized application settings loaded from environment variables."""

    def __init__(self) -> None:
        self.base_dir: Path = BASE_DIR
        self.app_env: str = os.getenv("APP_ENV", "development")
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")

        # Gemini API
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        if not self.gemini_api_key:
            self.gemini_api_key = os.getenv("GOOGLE_API_KEY", "").strip()
        if self.gemini_api_key == "your_gemini_api_key_here":
            self.gemini_api_key = ""

        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.gemini_embedding_model: str = os.getenv(
            "GEMINI_EMBEDDING_MODEL", "text-embedding-004"
        )
        self.use_gemini_embeddings: bool = (
            os.getenv("USE_GEMINI_EMBEDDINGS", "false").lower() == "true"
        )

        # Data & Storage Paths
        self.data_dir: Path = BASE_DIR / "data"
        self.workpapers_dir: Path = self.data_dir / "workpapers"
        self.previous_year_dir: Path = self.data_dir / "previous_year"
        self.standards_dir: Path = self.data_dir / "standards"

        chroma_rel = os.getenv("CHROMA_PERSIST_DIR", "data/chroma_db")
        self.chroma_persist_dir: Path = (
            Path(chroma_rel) if Path(chroma_rel).is_absolute() else BASE_DIR / chroma_rel
        )

        sqlite_rel = os.getenv("SQLITE_DB_PATH", "data/audit_review.db")
        self.sqlite_db_path: Path = (
            Path(sqlite_rel) if Path(sqlite_rel).is_absolute() else BASE_DIR / sqlite_rel
        )

        audit_rel = os.getenv("AUDIT_LOG_PATH", "data/audit_trail.jsonl")
        self.audit_log_path: Path = (
            Path(audit_rel) if Path(audit_rel).is_absolute() else BASE_DIR / audit_rel
        )

        # Security & Guardrails
        self.default_client_id: str = os.getenv("DEFAULT_CLIENT_ID", "client_acme_corp")
        self.require_senior_approval: bool = (
            os.getenv("REQUIRE_SENIOR_APPROVAL", "true").lower() == "true"
        )

        # Chunking Defaults
        self.chunk_size: int = int(os.getenv("CHUNK_SIZE", "900"))
        self.chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "150"))

        self._ensure_directories()
        self._configure_logging()

    def _ensure_directories(self) -> None:
        for d in (
            self.data_dir,
            self.workpapers_dir,
            self.previous_year_dir,
            self.standards_dir,
            self.chroma_persist_dir,
            self.sqlite_db_path.parent,
            self.audit_log_path.parent,
        ):
            d.mkdir(parents=True, exist_ok=True)

    def _configure_logging(self) -> None:
        logging.basicConfig(
            level=getattr(logging, self.log_level.upper(), logging.INFO),
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)


settings = Settings()
