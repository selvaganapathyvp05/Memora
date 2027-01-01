"""Local vector encoding and customer-scoped cosine retrieval."""
import json
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import numpy as np

from app.db import database


KNOWLEDGE_SEED = [
    ("kb_shipping", "Shipping and tracking", "Orders normally leave the warehouse within two business days. Tracking links appear in the order confirmation email after dispatch.", "shipping"),
    ("kb_refunds", "Refund policy", "Refund requests can be submitted within 30 days of delivery. Approved refunds are returned to the original payment method. Disputed refunds need review by a support agent.", "refunds"),
    ("kb_cancel", "Order cancellation", "An order can be cancelled before it enters warehouse processing. Contact support if processing has started.", "orders"),
    ("kb_hours", "Support hours", "The support team is available Monday through Friday, 9 AM to 5 PM Pacific Time.", "support"),
]


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


class LocalSentenceTransformerEmbedder:
    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None

    def encode(self, texts: list[str]) -> np.ndarray:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return np.asarray(self._model.encode(texts, normalize_embeddings=True), dtype=np.float32)


class OnnxSentenceTransformerEmbedder:
    """Run a sentence-transformers MiniLM ONNX export with mean pooling."""

    def __init__(self, model_dir: str):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        directory = Path(model_dir)
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.session = ort.InferenceSession(str(directory / "onnx" / "model.onnx"), providers=["CPUExecutionProvider"])

    def encode(self, texts: list[str]) -> np.ndarray:
        encoded = self.tokenizer.encode_batch(texts)
        inputs = {
            "input_ids": np.asarray([item.ids for item in encoded], dtype=np.int64),
            "attention_mask": np.asarray([item.attention_mask for item in encoded], dtype=np.int64),
            "token_type_ids": np.asarray([item.type_ids for item in encoded], dtype=np.int64),
        }
        feed = {item.name: inputs[item.name] for item in self.session.get_inputs()}
        token_embeddings = self.session.run(None, feed)[0]
        mask = inputs["attention_mask"][..., None].astype(np.float32)
        pooled = (token_embeddings * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1e-9)
        return np.asarray(pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9), dtype=np.float32)


@lru_cache(maxsize=2)
def get_onnx_embedder(model_dir: str) -> OnnxSentenceTransformerEmbedder:
    return OnnxSentenceTransformerEmbedder(model_dir)


@dataclass(frozen=True)
class Source:
    id: str
    type: str
    title: str
    content: str
    score: float


def seed_knowledge(path: str) -> None:
    with database(path) as conn:
        for item in KNOWLEDGE_SEED:
            conn.execute("INSERT OR IGNORE INTO knowledge_documents(id,title,content,category) VALUES(?,?,?,?)", item)


def _cosine_scores(query: np.ndarray, candidates: np.ndarray) -> np.ndarray:
    query = np.asarray(query, dtype=np.float32).reshape(-1)
    candidates = np.asarray(candidates, dtype=np.float32)
    qnorm = np.linalg.norm(query)
    norms = np.linalg.norm(candidates, axis=1)
    denom = norms * qnorm
    return np.divide(candidates @ query, denom, out=np.zeros_like(norms), where=denom > 0)


def retrieve(path: str, customer_id: str, query: str, embedder: Embedder, top_k: int = 4) -> list[Source]:
    """Refresh vectors for the small local corpus and return scoped top-k evidence."""
    seed_knowledge(path)
    with database(path) as conn:
        docs = conn.execute("SELECT id,title,content FROM knowledge_documents").fetchall()
        memories = conn.execute("SELECT id,fact AS content,category AS title FROM memories WHERE customer_id=? AND active=1", (customer_id,)).fetchall()
    records = [("knowledge", row["id"], row["title"], row["content"]) for row in docs]
    records.extend(("memory", row["id"], f"Customer memory: {row['title']}", row["content"]) for row in memories)
    if not records:
        return []
    vectors = embedder.encode([record[3] for record in records])
    query_vector = embedder.encode([query])[0]
    scores = _cosine_scores(query_vector, vectors)
    with database(path) as conn:
        for record, vector in zip(records, vectors):
            source_type, source_id = record[0], record[1]
            conn.execute("DELETE FROM embeddings WHERE source_type=? AND source_id=? AND (customer_id=? OR customer_id IS NULL)",
                         (source_type, source_id, customer_id if source_type == "memory" else None))
            conn.execute("INSERT INTO embeddings(id,source_type,source_id,customer_id,vector_json) VALUES(?,?,?,?,?)",
                         (f"emb_{uuid.uuid4().hex}", source_type, source_id, customer_id if source_type == "memory" else None,
                          json.dumps(np.asarray(vector, dtype=float).tolist())))
    ranked = sorted(zip(scores.tolist(), records), key=lambda pair: pair[0], reverse=True)[:top_k]
    return [Source(id=record[1], type=record[0], title=record[2], content=record[3], score=float(score))
            for score, record in ranked]


def verify_citations(answer: str, retrieved: list[Source]) -> tuple[str, list[str]]:
    """Keep only inline [source_id] markers matching this turn's retrieved evidence."""
    import re
    allowed = {source.id for source in retrieved}
    found: list[str] = []

    def replace(match):
        source_id = match.group(1)
        if source_id in allowed:
            if source_id not in found:
                found.append(source_id)
            return match.group(0)
        return ""

    cleaned = re.sub(r"\[([A-Za-z0-9_-]+)\]", replace, answer)
    return cleaned, found

