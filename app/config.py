import os
from dataclasses import dataclass
from pathlib import Path


def load_local_env() -> None:
    """Load simple KEY=VALUE settings from the project .env without overriding process env."""
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key.replace("_", "").isalnum():
            os.environ.setdefault(key, value)


load_local_env()


@dataclass(frozen=True)
class Settings:
    database_path: str = os.getenv("MEMORA_DB_PATH", "memora.sqlite3")
    token_secret: str = os.getenv("MEMORA_TOKEN_SECRET", "local-only-change-me")
    token_ttl_seconds: int = int(os.getenv("MEMORA_TOKEN_TTL_SECONDS", "3600"))
    llm_provider: str = os.getenv("MEMORA_LLM_PROVIDER", "fake")
    llm_base_url: str = os.getenv("MEMORA_LLM_BASE_URL", "https://api.openai.com/v1")
    llm_api_key: str = os.getenv("MEMORA_LLM_API_KEY", "")
    llm_model: str = os.getenv("MEMORA_LLM_MODEL", "gpt-4o-mini")
    embedding_model: str = os.getenv("MEMORA_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    embedding_onnx_dir: str = os.getenv("MEMORA_EMBEDDING_ONNX_DIR", "")
    retrieval_min_score: float = float(os.getenv("MEMORA_RETRIEVAL_MIN_SCORE", "0.22"))
    retrieval_top_k: int = int(os.getenv("MEMORA_RETRIEVAL_TOP_K", "4"))


settings = Settings()

