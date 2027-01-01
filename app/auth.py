import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from app.db import database


def hash_password(password: str, salt: bytes | None = None) -> str:
    if len(password) < 10:
        raise ValueError("Password must contain at least 10 characters")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, salt_hex, expected = encoded.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 310_000).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def issue_token(user: dict, secret: str, ttl_seconds: int = 3600, now: int | None = None) -> str:
    payload = {"sub": user["id"], "role": user["role"], "customer_id": user["customer_id"], "exp": (now or int(time.time())) + ttl_seconds}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    signature = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}"


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: str
    customer_id: str | None


def verify_token(token: str, secret: str, now: int | None = None) -> Principal:
    try:
        body, signature = token.split(".", 1)
        expected = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid token")
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        payload = json.loads(raw)
        if payload["exp"] <= (now or int(time.time())):
            raise ValueError("Expired token")
        if payload["role"] not in {"customer", "agent"}:
            raise ValueError("Invalid role")
        return Principal(payload["sub"], payload["role"], payload.get("customer_id"))
    except (KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("Invalid token") from exc


def authenticate(path: str, email: str, password: str) -> tuple[dict, str] | None:
    with database(path) as conn:
        row = conn.execute("SELECT id,email,password_hash,role,customer_id FROM users WHERE email = ?", (email.lower(),)).fetchone()
    if row is None or not verify_password(password, row["password_hash"]):
        return None
    return dict(row), ""

