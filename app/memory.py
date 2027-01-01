"""Conservative local memory extraction and customer-scoped CRUD."""
import re
import uuid
from dataclasses import dataclass

from app.db import database


SENSITIVE_PATTERNS = [
    re.compile(r"\b(password|passcode|pin|cvv|cvc|security code|social security|ssn|credit card|debit card|card number)\b", re.I),
    re.compile(r"\b\d{13,19}\b"),
    re.compile(r"\b\d{3}[-.]\d{2}[-.]\d{4}\b"),
    re.compile(r"\b\+?\d[\d\s().-]{8,}\d\b"),
    re.compile(r"\b\S+@\S+\.\S+\b"),
    re.compile(r"\b(my address is|i live at|street address)\b", re.I),
]
REDACT_PATTERNS = [
    (re.compile(r"\b(password|passcode|pin|cvv|cvc|security code|social security|ssn|card number)\s*(?:is|:)?\s*[^,;.!?]*", re.I), "[REDACTED]"),
    (re.compile(r"\b\d{13,19}\b"), "[REDACTED]"),
    (re.compile(r"\b\d{3}[-.]\d{2}[-.]\d{4}\b"), "[REDACTED]"),
    (re.compile(r"\b\+?\d[\d\s().-]{8,}\d\b"), "[REDACTED]"),
    (re.compile(r"\b\S+@\S+\.\S+\b"), "[REDACTED]"),
    (re.compile(r"\b(my address is|i live at|street address)\s+[^,;.!?]*", re.I), "[REDACTED ADDRESS]"),
]


@dataclass(frozen=True)
class MemoryFact:
    key: str
    category: str
    fact: str


def is_sensitive(text: str) -> bool:
    return any(pattern.search(text) for pattern in SENSITIVE_PATTERNS)


def redact_sensitive(text: str) -> str:
    for pattern, replacement in REDACT_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def extract_facts(text: str) -> list[MemoryFact]:
    """Extract a small set of explicit preferences/issues; never store the raw message."""
    if is_sensitive(text):
        return []
    clean = " ".join(text.strip().split())
    candidates: list[MemoryFact] = []
    match = re.search(r"\b(?:i prefer|i'd prefer|i would prefer)\s+(?:to\s+)?([^.!?]{2,100})", clean, re.I)
    if match:
        preference = match.group(1).strip(" ,")
        if re.search(r"\b(email|phone|text|sms|call)\b", preference, re.I):
            key = "contact_channel"
        else:
            key = "preference_" + re.sub(r"\W+", "_", preference.lower()).strip("_")[:48]
        candidates.append(MemoryFact(key, "preference", f"Prefers {preference}."))

    match = re.search(r"\b(?:i am|i'm)\s+(vegan|vegetarian|gluten[- ]free|dairy[- ]free)\b", clean, re.I)
    if match:
        value = match.group(1).lower().replace("-", " ")
        candidates.append(MemoryFact("dietary_preference", "preference", f"Follows a {value} diet."))

    match = re.search(r"\b(?:my|the)\s+(delivery|package|order|shipment)\s+(?:issue|problem)\s+(?:is|was)\s+([^.!?]{3,140})", clean, re.I)
    if match:
        subject = match.group(1).lower()
        details = match.group(2).strip(" ,")
        candidates.append(MemoryFact("issue_delivery" if subject in {"delivery", "package", "shipment"} else "issue_order",
                                     "issue", f"Current {subject} issue: {details}."))
    match = re.search(r"\b(?:remember that|please remember)\s+([^.!?]{4,140})", clean, re.I)
    if match and not candidates:
        detail = match.group(1).strip(" ,")
        candidates.append(MemoryFact("user_note_" + re.sub(r"\W+", "_", detail.lower())[:40], "note", detail + "."))
    return candidates


def save_facts(path: str, customer_id: str, facts: list[MemoryFact]) -> list[str]:
    saved_ids = []
    with database(path) as conn:
        for fact in facts:
            existing = conn.execute("SELECT id FROM memories WHERE customer_id=? AND memory_key=? AND active=1 ORDER BY updated_at DESC LIMIT 1",
                                    (customer_id, fact.key)).fetchone()
            if existing:
                conn.execute("UPDATE memories SET fact=?,category=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND customer_id=?",
                             (fact.fact, fact.category, existing["id"], customer_id))
                saved_ids.append(existing["id"])
            else:
                memory_id = f"mem_{uuid.uuid4().hex}"
                conn.execute("INSERT INTO memories(id,customer_id,fact,category,memory_key) VALUES(?,?,?,?,?)",
                             (memory_id, customer_id, fact.fact, fact.category, fact.key))
                saved_ids.append(memory_id)
    return saved_ids


def list_memories(path: str, customer_id: str) -> list[dict]:
    with database(path) as conn:
        rows = conn.execute("SELECT id,fact,category,confidence,created_at,updated_at FROM memories WHERE customer_id=? AND active=1 ORDER BY updated_at DESC",
                            (customer_id,)).fetchall()
    return [dict(row) for row in rows]


def delete_memory(path: str, customer_id: str, memory_id: str) -> bool:
    with database(path) as conn:
        cursor = conn.execute("UPDATE memories SET active=0,updated_at=CURRENT_TIMESTAMP WHERE id=? AND customer_id=? AND active=1",
                              (memory_id, customer_id))
        conn.execute("DELETE FROM embeddings WHERE source_type='memory' AND source_id=? AND customer_id=?", (memory_id, customer_id))
        return cursor.rowcount == 1

