"""Measure retrieval hit@k and escalation decision accuracy on the local set."""
import json
import tempfile
from pathlib import Path

from app.config import settings
from app.db import initialize
from app.retrieval import LocalSentenceTransformerEmbedder, get_onnx_embedder, retrieve
from app.ticketing import escalation_reason


def main() -> None:
    cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="memora-eval-") as tmp:
        path = str(Path(tmp) / "eval.sqlite3")
        initialize(path)
        with __import__("app.db", fromlist=["database"]).database(path) as conn:
            conn.execute("INSERT INTO customers(id,name,email) VALUES('eval_customer','Eval Customer','eval@example.test')")
        embedder = (get_onnx_embedder(settings.embedding_onnx_dir) if settings.embedding_onnx_dir
                    else LocalSentenceTransformerEmbedder(settings.embedding_model))
        hits = 0
        for case in cases["retrieval"]:
            sources = retrieve(path, "eval_customer", case["query"], embedder, top_k=settings.retrieval_top_k)
            hits += case["expected_source"] in {source.id for source in sources}
        retrieval_total = len(cases["retrieval"])
    escalation_correct = 0
    for case in cases["escalation"]:
        actual = escalation_reason(case["message"], case["evidence_strong"], case["open_tickets"], case["repeated_issue"]) is not None
        escalation_correct += actual == case["expected"]
    print(json.dumps({
        "retrieval_hit_at_k": {"k": settings.retrieval_top_k, "hits": hits, "total": retrieval_total,
                               "rate": round(hits / retrieval_total, 4) if retrieval_total else None},
        "escalation_accuracy": {"correct": escalation_correct, "total": len(cases["escalation"]),
                                "rate": round(escalation_correct / len(cases["escalation"]), 4) if cases["escalation"] else None},
    }, indent=2))


if __name__ == "__main__":
    main()
