# AuditGuard AI — Enterprise Audit Workpaper Review Agent

An enterprise-grade AI-powered **Audit Workpaper Review Agent** built with **Google Gemini**, **LangGraph**, **LangChain**, **ChromaDB**, **Custom MCP Server**, **Pydantic**, and **Streamlit**.

> **Governance Notice:** This application assists auditors and senior reviewers by surfacing completeness gaps, standards compliance risks, and year-over-year variances with traceable citations. It **never** independently issues audit opinions or makes final audit sign-off decisions.

---

## Architecture Overview

```
Streamlit UI (app.py, frontend/*)
   │
   ├──► DocumentService (services/document_service.py)
   │       ├── PyPDF / python-docx Extraction (rag/document_loader.py)
   │       ├── Untrusted Input Sanitization (guardrails/security.py)
   │       ├── LangChain Text Splitter (rag/text_splitter.py)
   │       ├── ChromaDB Vector Store (rag/vector_store.py) [Tenant-isolated]
   │       └── SQLite + JSONL Audit Trail (guardrails/audit_logger.py)
   │
   └──► LangGraph Multi-Agent Workflow (agents/graph.py)
           ├── Load Workpaper (with failure routing)
           ├── Load Applicable Standards (via MCP Server tools)
           ├── [Parallel] Completeness Agent (agents/completeness_agent.py)
           ├── [Parallel] Standards Compliance Agent (agents/standards_agent.py)
           ├── [Parallel] Prior-Year Comparison Agent (agents/comparison_agent.py)
           ├── Identify Inconsistencies + Citation Validation (agents/review_agent.py)
           ├── Draft ReviewNotes (Pydantic validated)
           └── Senior Reviewer Approval Gate (Human-in-the-Loop)
```

---

## Project Structure

```
audit-review-agent/
├── app.py                     # Streamlit entry point (6 enterprise modules)
├── config/settings.py         # Environment & path configuration
├── frontend/                  # Dashboard, Upload, Standards, Review, Findings & Review Notes, Audit Logs
├── agents/                    # LangGraph state, graph, and 4 specialized agents
├── rag/                       # PDF/DOCX loader, splitter, embeddings, ChromaDB store & retriever
├── mcp_server/                # FastMCP server & 5 tenant-isolated audit tools
├── schemas/                   # Pydantic models (Workpaper, Inconsistency, ReviewNotes)
├── guardrails/                # Tenant isolation, prompt-injection defense, citation validation, audit log
├── services/                  # Gemini API wrapper & DocumentService
├── data/                      # Persisted workpapers, prior-year docs, standards, ChromaDB, SQLite
└── tests/                     # Pytest suite + 5-workpaper synthetic evaluation
```

---

## Setup & Installation

1. **Navigate to the project directory and activate the virtual environment:**
   ```bash
   cd audit-review-agent
   source .venv/bin/activate
   ```
   *(If creating a fresh venv: `python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`)*

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and add your `GEMINI_API_KEY`.
   - If `GEMINI_API_KEY` is not set, the system runs in **Deterministic Rule Engine** fallback mode so all workflows, RAG, MCP tools, and tests remain functional.

3. **Seed the 5 synthetic sample workpapers & GAAP/IFRS standards (optional demo data):**
   ```bash
   python tests/evaluation.py --seed-demo
   ```

4. **Launch the Streamlit Dashboard:**
   ```bash
   streamlit run app.py
   ```

5. **Run the Custom MCP Server standalone (stdio transport):**
   ```bash
   python -m mcp_server.server
   ```

---

## Running Tests & Evaluation

Run the automated test suite:
```bash
pytest -v tests/test_rag.py tests/test_guardrails.py tests/test_agents.py
```

Run the 5-workpaper evaluation benchmark:
```bash
python tests/evaluation.py
```

---

## Guardrails & Security Controls

- **Client/Tenant Isolation:** Every ChromaDB query and SQLite lookup requires and filters by `client_id`. Cross-tenant requests raise `TenantAccessError` and are logged as `security_alert`.
- **Prompt Injection Defense:** Uploaded documents are scanned and sanitized (`sanitize_untrusted_document`) and wrapped in `<untrusted_document>` tags before LLM prompting.
- **No Autonomous Audit Opinions:** Pydantic validators and output checks block audit opinion phrasing (e.g., *"unqualified audit opinion"*).
- **Evidence Traceability:** Every `Inconsistency` requires `workpaper_reference`, `standard_reference`, and `evidence` (or explicitly states `"Insufficient Evidence"`).
- **Human-in-the-Loop Gate:** `ReviewNotes` cannot be finalized or exported until a Senior Reviewer submits an `approved` decision.

---

## Known Limitations

- **Authoritative Standards:** The repository includes synthetic GAAP/IFRS summaries for testing. For production audits, upload authorized GAAP/IFRS standards into the **Standards Library**.
- **OCR for Scanned PDFs:** `pypdf` extracts embedded text from digital PDFs; scanned image-only PDFs would require an OCR preprocessing step (e.g., Tesseract or Gemini Vision).
- **Offline Embeddings:** When `USE_GEMINI_EMBEDDINGS=false` and Chroma's ONNX model is not cached locally, `LocalHashEmbeddingFunction` is used automatically as a deterministic fallback.
