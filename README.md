# Memora

Memora is a small AI support assistant built with FastAPI, SQLite and a plain HTML/CSS/JavaScript client. It stores customer conversation history and useful per-customer memories, searches a small FAQ/policy base plus that customer's active memories, and hands uncertain or sensitive support cases to an agent.

## Setup

Requirements: Python 3.11 or newer. The local embedding model is loaded by `sentence-transformers` the first time it is used. Model files must be available locally or downloadable during setup.

An optional ONNX backend can run an exported sentence-transformers model locally. Install `.[onnx]`, place `tokenizer.json` and `onnx/model.onnx` from the same model under a directory, and set `MEMORA_EMBEDDING_ONNX_DIR` to that directory in `.env`. The MiniLM export uses mean pooling and normalized vectors.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
Copy-Item .env.example .env
```

Set `MEMORA_TOKEN_SECRET` in `.env` to a private random value before exposing the app beyond local development. The default LLM provider is the offline fake. To use an OpenAI-compatible endpoint, set `MEMORA_LLM_PROVIDER=openai_compatible`, `MEMORA_LLM_BASE_URL`, `MEMORA_LLM_MODEL`, and `MEMORA_LLM_API_KEY`.

Create synthetic demo accounts and records, then start the app:

```powershell
python -m app.seed
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. Demo logins:

| Role | Email | Password |
| --- | --- | --- |
| Customer | `ada@example.test` | `demo-customer-password` |
| Customer | `lin@example.test` | `demo-customer-password` |
| Agent | `agent@example.test` | `demo-agent-password` |

Run tests with `python -m pytest`.

## Architecture

```mermaid
flowchart LR
  Browser[HTML / CSS / JS] --> API[FastAPI routes]
  API --> Auth[Signed bearer token]
  API --> DB[(SQLite)]
  API --> Memory[Memory extraction and privacy filter]
  API --> Retrieval[Sentence Transformers + NumPy cosine search]
  Retrieval --> DB
  API --> LLM[LLM provider interface]
  LLM --> Fake[Offline fake provider]
  LLM --> Compatible[OpenAI-compatible API]
  API --> Ticket[Escalation rules and agent queue]
  Ticket --> DB
```

Customer identity comes from the verified token. Memory, conversation, message, and customer ticket queries are scoped to that identity. Agent routes require the agent role. Retrieved source IDs are checked against the evidence returned for that turn before citations are included in the response.

## Evaluation

The small evaluation set is in `eval/cases.json`. It measures retrieval hit@k over four synthetic policy queries and escalation decision accuracy over six labeled scenarios. Run it after the embedding model is available:

```powershell
python -m eval.run_eval
```

The script prints measured counts, rates, and the configured `k`; results depend on the embedding model and retrieval settings in `.env`. In the current workspace, the escalation decision subset was measured separately: **6/6 correct (100%)** on the six synthetic labeled cases. Retrieval hit@k was not measured because the available runtime could not load its installed NumPy extensions.

## Known limitations

- Memory extraction is deliberately conservative and rule-based. It will miss many useful facts and may produce overly broad notes.
- Sensitive-data filtering uses patterns, so it cannot identify every secret or personal detail. New messages are redacted before storage, but databases created before this behavior may contain older unredacted messages.
- This demo uses a signed bearer token without refresh or revocation. Configure a strong secret and use HTTPS for deployment.
- Local sentence-transformer model downloads, inference cost, and model availability are not managed by the app.
- The seeded knowledge base and evaluation set are tiny synthetic examples. They do not establish production retrieval or escalation quality.
- Agent authorization is role-based but has no organization or team partitioning.
- There is no rate limiting, audit log, streaming response, or production deployment configuration.

## Earlier prototype

The root main.py, requirements.txt and test_stage1.py are retained from the earlier Stage 1 prototype. The current application runs with uvicorn app.main:app and uses pyproject.toml for dependencies.
