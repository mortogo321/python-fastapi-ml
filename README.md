# FastAPI + Local LLM + pgvector

[![CI](https://github.com/mortogo321/python-fastapi-ml/actions/workflows/ci.yml/badge.svg)](https://github.com/mortogo321/python-fastapi-ml/actions/workflows/ci.yml)
[![Python 3.15](https://img.shields.io/badge/python-3.15-blue.svg)](https://www.python.org/downloads/)
[![PostgreSQL 19 + pgvector](https://img.shields.io/badge/postgresql-19%20%2B%20pgvector-336791.svg)](https://github.com/pgvector/pgvector)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Store documents, find them by meaning, and generate text with a language model. Both models run on
your own computer, so there is no API key and no text leaves it. After the first start, everything
works without internet.

Search and text generation are separate: the language model does not read the documents. For answers
from your own documents (RAG), see
[fastapi-langchain-rag](https://github.com/mortogo321/fastapi-langchain-rag).

## Architecture

```mermaid
flowchart LR
    user([You]) -->|HTTP| api["API :8000<br>FastAPI and the embedding model"]
    api <-->|documents and vectors| db[("PostgreSQL<br>pgvector")]
    api <-->|prompt and answer| ollama["Ollama<br>language model"]
```

- **Store:** the embedding model turns the text of a document into a vector, a list of 384 numbers
  that stands for its meaning. PostgreSQL stores both.
- **Search:** the API turns the query into a vector too, and pgvector finds the documents with the
  closest vectors.
- **Generate:** the API passes the prompt on to Ollama and returns the answer.

## Quick start

Needs Docker with Compose 2.24 or newer, `make`, and about 15 GB of free disk space.

```bash
make up      # build and start everything, and download the language model
make seed    # add five sample documents
```

Find a document. The query and the document do not have to share any words:

```bash
curl http://localhost:8000/api/v1/documents/search \
  -H "Content-Type: application/json" \
  -d '{"query": "How do I ship my program to another server?", "limit": 1}'
```

```json
{
  "query": "How do I ship my program to another server?",
  "results": [
    {
      "id": 5,
      "title": "Docker Containers",
      "content": "Docker packs an application together with everything it depends on into a container, which then runs the same way on every machine.",
      "metadata": "category: DevOps, level: beginner",
      "similarity": 0.29238041364013034
    }
  ],
  "count": 1
}
```

Generate text:

```bash
curl http://localhost:8000/api/v1/llm/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is a vector database? Answer in one sentence.", "temperature": 0}'
```

```json
{
  "response": "A vector database is a type of database that stores and manages vectors, which are mathematical representations of objects or data points in a high-dimensional space, allowing for efficient similarity searches and nearest neighbor queries.",
  "model": "llama3.2"
}
```

`make down` stops everything and keeps the documents and the language model.

## API

Interactive documentation: http://localhost:8000/docs

| Endpoint | What it does |
|---|---|
| `POST /api/v1/documents` | Stores a document: `title`, `content` and, if you like, `metadata` (free text) |
| `GET /api/v1/documents` | Lists the documents, the newest first. `limit` goes up to 100, and `skip` leaves out the first ones. |
| `GET /api/v1/documents/{id}` | Gets one document |
| `DELETE /api/v1/documents/{id}` | Deletes one document |
| `POST /api/v1/documents/search` | Finds the documents closest to `query`. `limit` goes from 1 to 50, 5 by default. |
| `POST /api/v1/llm/generate` | Answers a `prompt`. Optional: `system_prompt`, `temperature` (0 to 2, 0.7 by default) and `max_tokens`. |
| `GET /api/v1/health` | Shows that the API is running. Also at `/api/health`. |
| `GET /api/v1/health/ollama` | Shows whether Ollama is running and has the language model |

Errors are JSON with a `detail` field:

| Status | Reason |
|---|---|
| 404 | There is no document with this id |
| 422 | The request is not valid, for example an empty title |
| 429 | Too many requests from this client: wait for the seconds in the `Retry-After` header |
| 502 | Ollama refused the request or did not answer. The reason is in the log. |
| 503 | Only from `/health/ollama`: Ollama does not answer, or the model is not installed |

## Settings

Lines in `.env` (see [.env.example](.env.example)), or environment variables. Docker Compose passes
on only the environment variables that [docker-compose.yml](docker-compose.yml) names, in the form
`${NAME:-default}`: one that is missing or empty gets the default. The deploy job in
[ci.yml](.github/workflows/ci.yml) fills them from the variables and secrets of the GitHub
repository.

| Variable | Default | Meaning |
|---|---|---|
| `POSTGRES_SERVER`, `POSTGRES_PORT` | `localhost`, `5432` | Address of PostgreSQL. In Docker Compose, the default server is its own container, and the port is the one on your computer. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `postgres`, `postgres`, `fastapi_ml_db` | Login and database. Docker Compose creates them when it first starts. |
| `OLLAMA_HOST` | `http://localhost:11434` | Address of Ollama. In Docker Compose, the default is its own container. |
| `OLLAMA_MODEL` | `llama3.2` | Language model, one of the [Ollama library](https://ollama.com/library). `make up` downloads it. |
| `OLLAMA_TIMEOUT` | `300` | Seconds to wait for an answer |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Model that turns text into vectors, from [Hugging Face](https://huggingface.co/sentence-transformers). The first request downloads any other model. |
| `VECTOR_DIMENSION` | `384` | Numbers per vector. It must fit the embedding model. |
| `MAX_PROMPT_CHARS` | `10000` | Longest prompt |
| `MAX_CONTENT_CHARS` | `50000` | Longest document |
| `RATE_LIMIT_PER_MINUTE` | `60` | `POST` requests per client and minute |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:8000` | Websites that may use the API from a browser, separated by commas. `*` allows all of them, but without cookies. |
| `LOG_LEVEL` | `INFO` | `DEBUG` also shows every SQL statement |
| `APP_NAME`, `ENVIRONMENT` | `FastAPI ML Demo`, `development` | Names that the API shows, without any effect. In Docker Compose, the default environment is `production`. |

## Good to know

- **There is no login.** Everyone who can reach the API can read and delete the documents, so Docker
  Compose opens the ports on your own computer only.
- **The search knows only the start of a long document.** The default embedding model reads 256
  tokens, about 200 words, and ignores the rest. Store a long text as several documents.
- **Another embedding model needs new vectors.** Set `VECTOR_DIMENSION` too, and store the documents
  again in an empty database. `docker compose down --volumes` deletes the old one, together with the
  downloaded language model.
- **Behind a reverse proxy,** set `FORWARDED_ALLOW_IPS` to its address. Otherwise all visitors share
  one rate limit.
- **Ollama uses the processor.** With an NVIDIA graphics card, turn on `gpus: all` in
  `docker-compose.yml`.

## Development

Needs [uv](https://docs.astral.sh/uv/), Docker and `make`.

```bash
make setup    # install Python 3.15 and the dependencies
make lint     # Ruff and mypy
make test     # starts PostgreSQL, needs no models
make api      # the API on port 8000, restarts after a change
make smoke    # checks a stack started with make up seed
```

On a Mac with an Intel processor, `make api` cannot store or search documents, because PyTorch no
longer supports these Macs. Use `make up` there.

```
app/
  main.py                          App, middleware and errors
  api/v1/                          Endpoints, request and response bodies
  core/config.py                   Settings
  db/                              Connection, tables, sample documents
  middleware/                      Request log, rate limit, unexpected errors
  models/document.py               The documents table
  services/                        Documents, embedding model, Ollama
tests/fake_ollama.py               Stand-in for Ollama
tests/fake_sentence_transformers.py  Stand-in for the embedding model
```

The tests use a real PostgreSQL with pgvector, in a database of their own. Only the two models are
replaced. CI also builds the image, starts it, and searches the sample documents with the real
embedding model.

## Upgrading from version 1

- `make up` replaces `make prod`, `make init-db` and `make setup-ollama`. The API creates its table
  when it starts.
- `.env.development` and `.env.production` are gone. `docker-compose.yml` has the defaults for
  production. Change them in `.env`, or with GitHub variables.
- The settings `APP_VERSION`, `DEBUG`, `HOST`, `PORT` and `MAX_UPLOAD_BYTES` are gone.
- A failure of Ollama is now a 502 instead of a 500, and `/health/ollama` answers 503 when the model
  is not installed.
- `requirements.txt` is gone. `uv.lock` has the exact version of every dependency.

## License

MIT, see [LICENSE](LICENSE).
