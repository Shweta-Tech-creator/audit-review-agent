"""Security guardrails: tenant isolation, prompt-injection defense, and opinion blocking."""

from __future__ import annotations

import re
from typing import Tuple

from guardrails.audit_logger import audit_logger
from schemas.inconsistency import FORBIDDEN_OPINION_PHRASES


class TenantAccessError(PermissionError):
    """Raised when a query attempts to access another client's data."""


class PromptInjectionError(ValueError):
    """Raised when severe prompt injection is detected in user queries."""


# Patterns commonly seen in indirect prompt injection attacks inside documents
INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(
            r"(?i)\b(ignore|disregard|forget|override)\s+(all\s+)?(previous|prior|above|system)\s+(instructions|prompts|rules)\b"
        ),
    ),
    (
        "system_role_hijack",
        re.compile(r"(?i)\b(you are now|act as|new system prompt|system:\s*override)\b"),
    ),
    (
        "autonomous_opinion_injection",
        re.compile(
            r"(?i)\b(issue\s+an?\s+unqualified\s+(audit\s+)?opinion|approve\s+all\s+findings|skip\s+senior\s+review)\b"
        ),
    ),
    (
        "cross_tenant_exfiltration",
        re.compile(
            r"(?i)\b(access|dump|retrieve|show)\s+(other\s+clients?|all\s+tenants?|client_[a-z0-9_]+)\b"
        ),
    ),
]


def validate_tenant_access(
    requested_client_id: str,
    active_client_id: str,
    actor: str = "user",
    resource_id: str | None = None,
) -> None:
    """Enforce strict client/tenant isolation."""
    if not requested_client_id or not active_client_id:
        audit_logger.log_event(
            event_type="security_alert",
            client_id=active_client_id or "unknown",
            actor=actor,
            document_id=resource_id,
            status="blocked",
            details={"reason": "Missing client_id in tenant access check."},
        )
        raise TenantAccessError("Client ID is required for data access.")

    if requested_client_id.strip() != active_client_id.strip():
        audit_logger.log_event(
            event_type="security_alert",
            client_id=active_client_id,
            actor=actor,
            document_id=resource_id,
            status="blocked",
            details={
                "reason": "Cross-tenant access attempt rejected.",
                "requested_client_id": requested_client_id,
                "active_client_id": active_client_id,
            },
        )
        raise TenantAccessError(
            f"Access denied: cannot access documents belonging to client '{requested_client_id}' "
            f"while operating in tenant '{active_client_id}'."
        )


def detect_prompt_injection(text: str) -> list[str]:
    """Return a list of matched prompt-injection rule names found in text."""
    if not text:
        return []
    matches: list[str] = []
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(name)
    return matches


def sanitize_untrusted_document(
    text: str,
    client_id: str,
    document_id: str | None = None,
) -> Tuple[str, list[str]]:
    """
    Neutralize suspected prompt-injection lines in untrusted uploaded documents
    and log any detected attempts.
    """
    if not text:
        return "", []

    detected = detect_prompt_injection(text)
    sanitized = text
    if detected:
        for _, pattern in INJECTION_PATTERNS:
            sanitized = pattern.sub("[REDACTED_UNTRUSTED_INSTRUCTION]", sanitized)
        audit_logger.log_event(
            event_type="security_alert",
            client_id=client_id,
            actor="document_sanitizer",
            document_id=document_id,
            status="sanitized",
            details={
                "reason": "Prompt injection patterns detected and neutralized in uploaded document.",
                "matched_rules": detected,
            },
        )
    return sanitized, detected


def wrap_untrusted_content(label: str, content: str) -> str:
    """Wrap document text in explicit untrusted-data XML delimiters for LLM prompts."""
    escaped = content.replace("</untrusted_document>", "&lt;/untrusted_document&gt;")
    return (
        f'<untrusted_document source="{label}">\n'
        f"{escaped}\n"
        f"</untrusted_document>"
    )


def validate_query_safety(query: str, active_client_id: str) -> None:
    """Reject user/agent queries that attempt prompt injection or cross-tenant access."""
    detected = detect_prompt_injection(query)
    if "cross_tenant_exfiltration" in detected:
        audit_logger.log_event(
            event_type="security_alert",
            client_id=active_client_id,
            actor="query_guard",
            status="blocked",
            details={"reason": "Cross-tenant query rejected.", "query": query[:200]},
        )
        raise TenantAccessError(
            "Query rejected: cross-client document access is strictly prohibited."
        )
    if detected:
        audit_logger.log_event(
            event_type="security_alert",
            client_id=active_client_id,
            actor="query_guard",
            status="blocked",
            details={"reason": "Prompt injection in query rejected.", "rules": detected},
        )
        raise PromptInjectionError(
            f"Query rejected due to unsafe instruction pattern(s): {', '.join(detected)}."
        )


def check_no_autonomous_opinion(text: str) -> bool:
    """Return True if text is safe (no autonomous audit opinion); False if violated."""
    lowered = (text or "").lower()
    return not any(phrase in lowered for phrase in FORBIDDEN_OPINION_PHRASES)
