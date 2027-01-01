"""Ticket creation, escalation rules, and customer scoped ticket reads."""
import re
import uuid

from app.db import database


HUMAN_REQUEST = re.compile(r"\b(human|real person|agent|someone|representative|supervisor|talk to a person)\b", re.I)
REFUND_DISPUTE = re.compile(r"\b(dispute|disputed|wrong|denied|refused|not received|chargeback|refund)\b.*\b(refund|money|charge|payment)\b|\b(refund|charge|payment)\b.*\b(dispute|disputed|wrong|denied|refused|not received|chargeback)\b", re.I)
ISSUE_HINT = re.compile(r"\b(problem|issue|broken|missing|late|lost|failed|not working|wrong|never arrived|didn't arrive)\b", re.I)


def escalation_reason(message: str, evidence_strong: bool, open_ticket_count: int, repeated_issue: bool = False) -> str | None:
    if HUMAN_REQUEST.search(message):
        return "customer_requested_human"
    if REFUND_DISPUTE.search(message):
        return "refund_dispute"
    if not evidence_strong:
        return "low_confidence"
    if repeated_issue or (open_ticket_count >= 2 and ISSUE_HINT.search(message)):
        return "repeated_unresolved_issue"
    return None


def summarize_history(messages: list[str], fallback: str = "Customer requested support.") -> str:
    clean = [" ".join(message.split()) for message in messages if message.strip()]
    if not clean:
        return fallback
    summary = " | ".join(clean[-5:])
    return summary[:1000]


def escalate(path: str, customer_id: str, message: str, reason: str, recent_messages: list[str]) -> dict:
    summary = summarize_history(recent_messages, message)
    subject = message.strip()[:100] or "Customer support request"
    with database(path) as conn:
        row = None
        if reason == "repeated_unresolved_issue":
            row = conn.execute("SELECT id FROM tickets WHERE customer_id=? AND status='open' AND escalated=1 ORDER BY updated_at DESC LIMIT 1",
                               (customer_id,)).fetchone()
        if row:
            ticket_id = row["id"]
            conn.execute("UPDATE tickets SET summary=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND customer_id=?",
                         (summary, ticket_id, customer_id))
        else:
            ticket_id = f"tkt_{uuid.uuid4().hex}"
            conn.execute("INSERT INTO tickets(id,customer_id,subject,status,summary,escalated) VALUES(?,?,?,'open',?,1)",
                         (ticket_id, customer_id, subject, summary))
    return {"id": ticket_id, "subject": subject, "status": "open", "summary": summary, "reason": reason}


def customer_ticket(path: str, customer_id: str, ticket_id: str) -> dict | None:
    with database(path) as conn:
        row = conn.execute("SELECT id,subject,status,summary,escalated,created_at,updated_at FROM tickets WHERE id=? AND customer_id=?",
                           (ticket_id, customer_id)).fetchone()
        if not row:
            return None
        replies = conn.execute("SELECT id,sender_user_id,body,created_at FROM ticket_replies WHERE ticket_id=? AND customer_id=? ORDER BY rowid",
                               (ticket_id, customer_id)).fetchall()
    result = dict(row)
    result["replies"] = [dict(reply) for reply in replies]
    return result

