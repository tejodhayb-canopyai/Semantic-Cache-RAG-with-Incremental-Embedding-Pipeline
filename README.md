# Multi-Layer Semantic Cache for RAG (Qdrant)

Two-layer semantic cache in front of your RAG/tool pipeline:

| Layer | Type | Storage | Purpose |
|-------|------|---------|---------|
| **L1** | Query cache | Qdrant | Similar question → same answer |
| **L2** | Tool cache | Qdrant | Tool params exact + semantic → cached tool result |

## High-level architecture (C4 - Component level)

### System context

```text
┌───────────────┐        ┌──────────────┐        ┌────────────────────┐
│  UserClient   │ ─────▶ │   CacheAPI   │ ─────▶ │  AgentOrchestrator │
└───────────────┘        └──────────────┘        └──────────┬─────────┘
                                                            │
                                                            ▼
                                                  ┌────────────────────────┐
                                                  │ SemanticCachePipeline  │
                                                  └──────────┬────────────┘
                                                             │
        ┌──────────────────────────┐                         │
        │      AdminClient         │ ────────┐                │
        └──────────────────────────┘         ▼                │
                                     ┌──────────────────┐     │
                                     │ CacheInvalidation│ ────┘
                                     └──────────────────┘

                        ┌───────────────┐
                        │  L1QueryCache │ ───────┐
                        └───────────────┘        │
                                                 ▼
                        ┌───────────────┐   ┌──────────────┐
                        │  L2ToolCache  │ ─▶│  QdrantVector│
                        └───────────────┘   │      DB      │
                                             │  (L1/L2/KB) │
                        ┌───────────────┐   └──────────────┘
                        │  Retriever    │ ───────────▲
                        └───────────────┘            │
                                                     │
                        ┌───────────────┐        ┌───────────────┐
                        │ RAGIngestion  │ ─────▶ │ KnowledgeBase │
                        └───────────────┘        └───────────────┘

                        ┌───────────────┐        ┌───────────────────┐
                        │  LLMGenerator │ ─────▶ │   LLMProvider     │
                        └───────────────┘        └───────────────────┘

                        ┌───────────────┐        ┌───────────────────┐
                        │ ToolExecutor  │ ─────▶ │   ExternalTools   │
                        └───────────────┘        └───────────────────┘
```

```mermaid
flowchart LR
    User[UserClient] --> API[CacheAPI]
    Admin[AdminClient] --> Invalidation[CacheInvalidation]

    API --> Agent[AgentOrchestrator]
    Agent --> Pipeline[SemanticCachePipeline]

    Pipeline --> L1[L1QueryCache]
    Pipeline --> L2[L2ToolCache]
    Pipeline --> Retriever[RAGRetriever]
    Pipeline --> Generator[LLMGenerator]
    Pipeline --> Tools[ToolExecutor]

    L1 --> QueryRepo[QueryCacheRepository]
    L2 --> ToolRepo[ToolCacheRepository]

    QueryRepo --> L1Coll[L1CacheCollection]
    ToolRepo --> L2Coll[L2ToolCollection]
    Retriever --> KBColl[KnowledgeBaseCollection]
    Ingestion[RAGIngestion] --> KBColl

    Generator --> LLM[LLMProvider]
    Tools --> External[ExternalTools]

    Invalidation --> L1Coll
    Invalidation --> L2Coll

    subgraph QdrantDB[QdrantVectorDB]
        L1Coll
        L2Coll
        KBColl
    end
```

### Component responsibilities
- **CacheAPI**: HTTP entry point for query and cache invalidation.
- **SemanticCachePipeline**: Orchestrates L1 query cache, RAG flow, and L2 tool cache.
- **L1QueryCache**: Vector similarity lookup for prior query responses.
- **L2ToolCache**: Exact + semantic parameter match for tool results.
- **RAGRetriever**: Fetches relevant knowledge chunks.
- **LLMGenerator**: Generates final response from query + chunks.
- **ToolExecutor**: Executes external tools on cache miss.
- **QdrantVectorDB**: Stores vectors + payloads for L1/L2 caches.

## Proposed tech stack and key design decisions

### Tech stack
- **Python + FastAPI** for API layer.
- **Qdrant** for vector search and payload storage.
- **OpenAI or SentenceTransformers** for embeddings (same model as retriever).
- **Pydantic** for request/response and cache entry schemas.

### Key design decisions
- **Semantic-only caching**: No exact-match cache; all hits use vector similarity.
- **Two-layer cache**: L1 (query responses) and L2 (tool results) only.
- **Repository pattern**: `QueryCacheRepository` and `ToolCacheRepository` for DB independence.
- **Best-effort, non-blocking**: Cache miss falls through to RAG/tools; no hard dependency.
- **TTL-based staleness**: Per-layer TTL and tool-type TTL guidance.

## How the design addresses the use cases

- **Repeated or similar queries**: L1 returns cached LLM response based on semantic similarity.
- **Repeated tool calls**: L2 returns cached tool result using exact hash and semantic fallback.
- **Latency reduction**: Avoids repeated vector retrieval, tool execution, and LLM calls.
- **Cost control**: Cuts redundant external API/DB/tool usage and LLM invocations.
- **Scalability**: Qdrant-backed similarity search scales across high query volume.

## Spec implementation and flow (meeting summary)

### What the spec requires
- **Semantic cache only**: vector similarity, no exact string cache.
- **Two layers**: L1 Query Cache (full responses) and L2 Tool Cache (tool results).
- **Repository pattern**: swappable vector DBs.
- **TTL guidance**: tool results expire by tool type.

### How we implemented it
- **L1 Query Cache**: `QueryCacheEntry` stored in Qdrant with query embedding + response payload.
  - Lookup uses similarity threshold **0.90**.
- **L2 Tool Cache**: `ToolCacheEntry` stored in Qdrant with parameter embedding + tool result.
  - Exact match via `sha256(json({"tool": tool_name, "params": params}))`, semantic fallback via parameter embedding.
- **ToolCaching alignment**: L2 applies cacheability rules (INFORMATIONAL vs COMMAND) with TTL guidance, plus VAAC-style admission and value-aware eviction.
- **Repositories**: `QueryCacheRepository` and `ToolCacheRepository` interfaces with Qdrant-only implementations.
- **Best-effort**: cache misses fall through to retriever, generator, or tool executor.

### Code flow at a glance
1. **Query path**: L1 lookup → if miss, Retriever + LLM Generator → write L1.
2. **Tool path**: L2 lookup (exact, then semantic) → if miss, execute tool → write L2.

### Example walkthrough
- **Query cache hit**: “How do I reset my password?” embeds → similarity ≥ 0.90 → return cached response (no retriever/LLM).
- **Tool cache hit**: `weather_tool` with `{"city":"Paris","units":"C"}` → exact hash match → return cached tool result.
- **Tool cache semantic hit**: params differ slightly → semantic match on parameter embedding → return cached tool result.

## Project structure

### Top-level view

```
Semantic_Cache_RAG/
├── api/                    # FastAPI backend for chat, auth, admin cache APIs
├── cache_agent/            # RAG agent, incremental ingestion, manifest, invalidation
├── config/                 # YAML config for cache, Qdrant, classification rules
├── data/                   # Active KB documents + manifest.db
├── data_excluded/          # Files kept outside ingestion/demo corpus
├── docs/                   # Architecture/spec/audit documents
├── frontend_static/        # Next.js/React frontend UI
├── scripts/                # Utility commands for running, inspecting, admin setup
├── src/semantic_cache/     # Core reusable semantic cache library
├── tests/                  # Pytest coverage for cache, manifest, incremental pipeline
├── README.md               # Runbook + architecture notes
├── .env                    # Local environment variables/secrets
├── docker-compose.yml      # Qdrant container setup
├── pyproject.toml          # Python package/dependency metadata
└── requirements.txt        # Python dependency list
```

For demo purposes, the repo is easiest to explain as four layers:

1. **Frontend UI**: `frontend_static/`
2. **Backend API**: `api/`
3. **Agent + incremental KB pipeline**: `cache_agent/`
4. **Reusable semantic cache library**: `src/semantic_cache/`

### `api/` — FastAPI backend

```text
api/
├── main.py                 # FastAPI app entry point
├── chat_service.py         # Connects API chat requests to the agent/cache flow
├── schemas.py              # Request/response models
├── auth.py                 # Auth helpers
├── database.py             # DB setup for users/auth
├── models.py               # User/auth DB models
├── dependencies.py         # Shared FastAPI dependencies
├── routers/
│   ├── auth.py             # Login/register/current-user endpoints
│   ├── chat.py             # Chat endpoint
│   ├── history.py          # Chat history endpoints
│   └── admin/
│       ├── cache.py        # Admin cache listing/clearing endpoints
│       └── users.py        # Admin user management
└── adapters/
    └── a2a_executor.py     # Adapter-style integration code
```

This is the HTTP layer. The browser talks to `api/`, and `api/` calls the
agent/cache system.

### `frontend_static/` — Web UI

```text
frontend_static/
├── app/
│   ├── (auth)/             # Login/register/callback pages
│   └── (chat)/             # Chat UI and admin cache page
├── components/             # React UI components: chat, messages, sidebar, forms
├── components/ui/          # Reusable UI primitives: button, input, sheet, etc.
├── lib/
│   ├── api.ts              # Frontend API client
│   ├── types.ts            # Shared frontend types
│   ├── utils.ts            # UI helpers
│   ├── okta.ts             # Okta-related auth helper
│   └── salesforce-oauth.ts # Salesforce OAuth helper
├── package.json            # Frontend dependencies/scripts
└── next.config.ts          # Next.js config
```

This is the demo interface: chat page, login/register, and `/admin/cache` for
L1/L2 cache inspection. For explanation purposes, ignore generated folders such
as `frontend_static/node_modules/` and `frontend_static/.next/`.

### `cache_agent/` — Agent + incremental KB pipeline

```text
cache_agent/
├── ingestion.py            # CLI entry: python -m cache_agent.ingestion
├── change_detector.py      # SHA-256 document fingerprinting; new/modified/unchanged
├── incremental_indexer.py  # Chunking, embedding, stale vector retirement, Qdrant writes
├── incremental_pipeline.py # Orchestrates added/modified/skipped/deleted report
├── cache_invalidator.py    # Clears semantic cache on modified/deleted docs
├── classification.py       # Chunk sensitivity/RBAC classification
├── orchestrator.py         # Routes user requests to HR or tech support agents
├── main.py                 # Terminal interactive agent entry
├── context.py              # Shared request/context helpers
├── manifest/
│   ├── models.py           # DocumentState: content_hash, embedded_at, chunk_ids, chunk_hashes
│   ├── repository.py       # Manifest interface
│   ├── sqlite_store.py     # SQLite implementation backed by data/manifest.db
│   └── factory.py          # Creates configured manifest store
├── subagents/
│   ├── hr_agent.py         # HR RAG agent
│   ├── hr_tools.py         # kb_search tool using Qdrant KB
│   ├── tech_support_agent.py
│   └── tech_support_tools.py
└── utils/
    ├── state.py
    ├── tools.py
    └── nodes.py
```

This is the living knowledge base pipeline. Key spec mappings:

| Spec concept | File |
|--------------|------|
| Stage 1: Change detection | `cache_agent/change_detector.py` |
| Stage 2: Differential embedding | `cache_agent/incremental_indexer.py` |
| Stage 3: Stale vector retirement | `cache_agent/incremental_indexer.py` |
| Stage 4: Change report + cache signal | `cache_agent/incremental_pipeline.py`, `cache_agent/cache_invalidator.py` |
| Manifest storage | `cache_agent/manifest/*` |
| CLI ingest command | `cache_agent/ingestion.py` |

### `src/semantic_cache/` — Core semantic cache library

```text
src/semantic_cache/
├── facade.py               # SemanticCache public API used by app/agent
├── embedding.py            # Embedding wrapper/provider
├── cache_factory.py        # Chooses backend repository
├── tools.py                # Tool-related helpers
├── config/
│   ├── loader.py           # Loads YAML/env config
│   ├── schemas.py          # Pydantic config schemas
│   └── settings.py         # Runtime settings access
├── layers/
│   ├── l1_semantic.py      # L1 query/answer cache
│   ├── l2_tool.py          # L2 tool result cache
│   └── base.py             # Base cache layer abstraction
├── repositories/
│   ├── cache_repository.py # Backend interface
│   ├── qdrant_cache.py     # Qdrant cache implementation
│   ├── faiss_cache.py      # FAISS cache implementation
│   └── redis_cache.py      # Redis cache implementation
├── stores/
│   └── qdrant_store.py     # KB vector store used by ingestion/search
└── models/
    └── schemas.py          # Cache entry/query schemas
```

This is the reusable caching engine. It owns L1/L2 cache behavior and the
backend repository pattern.

Important distinction:

- `src/semantic_cache/repositories/qdrant_cache.py` stores **semantic cache** entries.
- `src/semantic_cache/stores/qdrant_store.py` stores/searches **KB document chunks**.

Both use Qdrant, but they serve different purposes.

### `config/` — Runtime configuration

```text
config/
├── cache_config.yaml        # Main cache/Qdrant/embedding/ingestion config
└── classification_rules.yaml # Rules for chunk sensitivity classification
```

This is where non-secret behavior is configured: Qdrant collections, embedding
model, thresholds, TTLs, ingestion manifest path, and classification rules.
Secrets and local overrides live in `.env`.

### `data/` and `data_excluded/` — Knowledge corpus

```text
data/
├── manifest.db              # SQLite manifest for incremental ingestion
├── public/                  # Public KB documents
└── hr/                      # HR policy/confidential KB documents

data_excluded/
└── uic_regulations.txt      # Demo/holding-area file outside ingestion
```

`data/` is the live corpus scanned by ingestion. `.txt`, `.pdf`, and `.docx`
files are loaded. `manifest.db` records document hashes, chunk ids, chunk
hashes, and embedded timestamps. If a file disappears from `data/`, the pipeline
detects it as **Deleted**.

`data_excluded/` is useful during demos: files here are outside ingestion, so
moving or copying one into `data/public/` makes it appear as **Added** on the
next ingest run.

### `scripts/` — Operational helpers

```text
scripts/
├── run_web.py               # Starts FastAPI backend
├── create_admin.py          # Creates admin user
├── create_user.py           # Creates regular user
├── list_cache.py            # Lists L1/L2 semantic cache entries
├── clear_cache.py           # Clears cache
├── invalidate_cache.py      # Invalidates specific cache entries
├── inspect_kb_document.py   # Inspects Qdrant KB chunks for a document_id
├── test_ingest_flow.py      # Post-ingest flow test
├── test_questions.py        # Question test helper
├── run_cache_test.py        # Cache test helper
└── generate_report_slides.py # Reporting/slides helper
```

Most useful demo commands:

```powershell
python scripts\run_web.py
python scripts\create_admin.py admin admin@example.com admin123
python scripts\list_cache.py --l1
python scripts\list_cache.py --l2
python scripts\inspect_kb_document.py public/uic_regulations.txt --manifest
```

### `tests/` — Verification

```text
tests/
├── test_incremental.py      # Incremental ingest, stale vector retirement, invalidator tests
├── test_manifest.py         # Manifest storage tests
└── test_layers/
    ├── test_l1.py           # L1 cache tests
    └── test_l2.py           # L2 cache tests
```

Important command:

```powershell
python -m pytest tests/test_incremental.py -v
```

### `docs/` — Architecture and audit notes

```text
docs/
├── C4_ARCHITECTURE.md
├── SPEC_ALIGNMENT_AUDIT.md
├── TECHNICAL_SPECIFICATION.md
└── OPENAI_500_ANALYSIS.md
```

These files capture architecture, spec alignment, implementation notes, and
analysis artifacts.

### Generated/local folders to ignore in demos

```text
.venv/                         # Local Python environment
frontend_static/node_modules/   # Frontend dependencies
frontend_static/.next/          # Next.js build/dev output
__pycache__/                    # Python bytecode caches
```

These are local runtime/build artifacts, not product architecture.

### Meeting summary

The frontend lives in `frontend_static/`, the FastAPI backend lives in `api/`,
the RAG agent and incremental ingestion pipeline live in `cache_agent/`, and
the reusable L1/L2 semantic cache library lives in `src/semantic_cache/`. The
live documents are under `data/`, the manifest tracks document and chunk hashes,
and Qdrant stores three collections: KB vectors, L1 query cache, and L2 tool
cache. The `scripts/` folder contains the operational commands used for
ingestion, cache inspection, and Qdrant chunk verification.

## Local setup and demo runbook

The commands below assume Windows PowerShell and the repo path
`F:\ITShoulders\Semantic_Cache_RAG`. Adjust the path if your checkout lives
elsewhere.

### 1. Create or verify `.env`

Copy `.env.example` to `.env` if needed, then set the values used by the local
demo:

```env
SEMANTIC_CACHE_BACKEND=qdrant
QDRANT_HOST=localhost
QDRANT_PORT=6333
QDRANT_COLLECTION_L1=semantic_cache_l1
QDRANT_COLLECTION_L2=tool_cache_l2
QDRANT_COLLECTION_KB=knowledge_base_kb

KB_DATA_DIR=data
KB_CHUNK_SIZE=1000
KB_CHUNK_OVERLAP=200
KB_MANIFEST_SNAPSHOT_LIMIT=0

EMBEDDING_MODEL=openai
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_API_KEY=your-openai-key

JWT_SECRET_KEY=your-secret-key-change-in-production
DATABASE_URL=sqlite+aiosqlite:///./data/users.db
```

`KB_MANIFEST_SNAPSHOT_LIMIT=0` keeps normal ingest output short. For demo runs
where you want to show manifest hashes and chunk counts, override it in the
current terminal:

```powershell
$env:KB_MANIFEST_SNAPSHOT_LIMIT='60'
```

### 2. Install Python dependencies

From the repo root:

```powershell
cd F:\ITShoulders\Semantic_Cache_RAG
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

If `.venv` does not exist yet, create it first:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

### 3. Start Qdrant

If Qdrant is not already running:

```powershell
cd F:\ITShoulders\Semantic_Cache_RAG
docker compose up -d
```

Open the dashboard at:

```text
http://localhost:6333/dashboard
```

The local setup uses three Qdrant collections:

| Collection | Purpose |
|------------|---------|
| `knowledge_base_kb` | KB chunk vectors used by RAG search |
| `semantic_cache_l1` | L1 query/answer semantic cache |
| `tool_cache_l2` | L2 tool-result semantic cache |

### 4. Run KB ingestion

Put `.txt`, `.pdf`, or `.docx` files under `data/` or set `KB_DATA_DIR`.
Then run:

```powershell
cd F:\ITShoulders\Semantic_Cache_RAG
.\.venv\Scripts\Activate.ps1
python -m cache_agent.ingestion
```

Expected first-run output after a clean manifest/Qdrant KB collection:

```text
Incremental ingestion report:
  Added: N, Modified: 0, Skipped: 0, Deleted: 0
Total documents processed: N
```

To clear the configured namespace in the manifest and KB vectors, then re-ingest:

```powershell
python -m cache_agent.ingestion --clear
```

Use `--clear` only when you intentionally want a fresh rebuild for that
namespace.

### 5. Create an admin user

The web app has a chat UI and an admin cache panel. Create an admin account:

```powershell
cd F:\ITShoulders\Semantic_Cache_RAG
.\.venv\Scripts\Activate.ps1
python scripts\create_admin.py admin admin@example.com admin123
```

Change the username, email, and password for shared environments.

### 6. Run the web app with two terminals

**Terminal 1: FastAPI backend**

```powershell
cd F:\ITShoulders\Semantic_Cache_RAG
.\.venv\Scripts\Activate.ps1
python scripts\run_web.py
```

Backend URL:

```text
http://localhost:8000
```

API docs are usually available at:

```text
http://localhost:8000/docs
```

**Terminal 2: React frontend**

```powershell
cd F:\ITShoulders\Semantic_Cache_RAG\frontend_static
npm install
npm run dev
```

Open:

```text
http://localhost:3000
```

Log in with the admin user to view chat metadata and the cache admin page:

```text
http://localhost:3000/admin/cache
```

### 7. Optional terminal-only agent

For a quick CLI-only test without the browser:

```powershell
cd F:\ITShoulders\Semantic_Cache_RAG
.\.venv\Scripts\Activate.ps1
python -m cache_agent.main
```

## Integration (plug the cache into your agent)

The semantic cache is a **library** that agents import and call. The agent is the host; the cache is plugged in.

```python
from semantic_cache import SemanticCache

cache = SemanticCache()  # uses SEMANTIC_CACHE_BACKEND from .env

# L1: query/answer cache
answer = cache.lookup_query(query)
if answer is None:
    answer = my_agent(query)  # your RAG logic
    cache.put_query(query, answer)

# L2: tool cache
result = cache.lookup_tool("kb_search", {"query": "payroll policy"})
if result is None:
    result = my_tool("kb_search", {"query": "payroll policy"})
    cache.put_tool("kb_search", {"query": "payroll policy"}, result)
```

- `lookup_query(query)` → cached answer or `None`
- `put_query(query, answer, metadata?, user_id?)` → store
- `lookup_tool(tool_name, params, tool_type?, user_id?)` → cached result or `None`
- `put_tool(tool_name, params, result, metadata?, tool_type?, user_id?)` → store
- `invalidate(layer, entry_id)` → remove one entry

## Incremental ingestion verification

The incremental pipeline validates four behaviors:

1. **Change detection**: classify each document as added, modified, skipped, or deleted.
2. **Differential embedding**: embed only added/modified documents; skipped documents do not call the embedder.
3. **Index surgery**: retire stale Qdrant points for modified or deleted documents.
4. **Downstream notification**: invalidate semantic cache namespaces when documents are modified or deleted.

### Helpful inspection commands

List L1/L2 semantic cache entries:

```powershell
python scripts\list_cache.py
python scripts\list_cache.py --l1
python scripts\list_cache.py --l2
```

Inspect all Qdrant KB points for one document:

```powershell
python scripts\inspect_kb_document.py public/uic_regulations.txt
```

Inspect Qdrant points and compare them with manifest `chunk_ids` and
`chunk_hashes`:

```powershell
python scripts\inspect_kb_document.py public/uic_regulations.txt --manifest
```

`point count` means the number of Qdrant points whose payload has
`document_id == <that doc id>`. In this KB, one document chunk equals one Qdrant
point.

### Clean-slate demo setup

For a clean demo, reset the state first:

1. In the Qdrant dashboard, clear or delete:
   - `knowledge_base_kb`
   - `semantic_cache_l1`
   - `tool_cache_l2`
2. Delete `data/manifest.db`.
3. Keep Qdrant running.
4. Optionally enable the manifest snapshot table:

```powershell
$env:KB_MANIFEST_SNAPSHOT_LIMIT='60'
```

### Stage 1 and Stage 2 demo: added, skipped, modified, deleted

Run a fresh ingest:

```powershell
python -m cache_agent.ingestion
```

Expected cold-start shape:

```text
Added: 12, Modified: 0, Skipped: 0, Deleted: 0
```

Add a new supported file under `data/`, for example
`data/public/uic_regulations.txt`, then run:

```powershell
python -m cache_agent.ingestion
```

Expected shape:

```text
Added: 1, Modified: 0, Skipped: 12, Deleted: 0
```

Only the new file is embedded; the unchanged files are hash-matched and skipped.

Edit that same file and run:

```powershell
python -m cache_agent.ingestion
```

Expected shape:

```text
Added: 0, Modified: 1, Skipped: 12, Deleted: 0
```

Delete that file from `data/` and run:

```powershell
python -m cache_agent.ingestion
```

Expected shape:

```text
Added: 0, Modified: 0, Skipped: 12, Deleted: 1
```

`Total documents processed` is the sum of `Added + Modified + Skipped + Deleted`
for that run. It is not the number of files currently on disk.

### Stage 3 demo: Qdrant index surgery

Before modifying a document, inspect its current Qdrant chunks:

```powershell
python scripts\inspect_kb_document.py public/uic_regulations.txt --manifest
```

Record:

- `point count`
- `chunk_index`
- `qdrant_point_id`
- `logical_chunk_id`
- `sha256(text)[:16]`
- manifest `chunk_hash`

Modify the document and ingest again:

```powershell
python -m cache_agent.ingestion
```

Inspect the same document:

```powershell
python scripts\inspect_kb_document.py public/uic_regulations.txt --manifest
```

Passing signs:

- Qdrant `point count` matches the new manifest `total_chunks`.
- `chunk_index` has no gaps or duplicates, for example `[0, 1, 2]`.
- Deleted documents show `point count: 0`.
- Qdrant text hashes match manifest `chunk_hashes` with `OK match`.
- For a tiny edit that stays in one chunk, only that chunk hash changes while the stable chunks keep the same hashes.

Qdrant point ids are deterministic UUIDs derived from logical chunk ids such as
`public/uic_regulations.txt__0`. A point id may stay the same while its vector is
updated; compare chunk hashes and payload text to see whether the chunk content
changed.

### Stage 4 demo: semantic cache invalidation

Seed or observe cache entries through the app, then list them:

```powershell
python scripts\list_cache.py --l1
python scripts\list_cache.py --l2
```

Modify or delete an ingested document and run:

```powershell
python -m cache_agent.ingestion
```

Expected behavior:

- If the report has `Modified > 0` or `Deleted > 0`, the pipeline calls `CacheInvalidator`.
- Cache entries with `kb_namespace == kb` are invalidated.
- `default` is also invalidated for cross-namespace safety.
- The Admin Console cache page should show the old entries removed immediately after ingestion.
- The next chat/query repopulates L1/L2 with fresh entries from the updated KB.

Added-only runs do not currently invalidate the semantic cache. The implementation invalidates
on modified or deleted documents because those are the cases where old cached answers can
become stale.

### Chunking strategy

KB ingestion uses LangChain `RecursiveCharacterTextSplitter`, not semantic
chunking. It is configured in `cache_agent/incremental_indexer.py`:

```python
RecursiveCharacterTextSplitter(
    chunk_size=self._chunk_size,
    chunk_overlap=self._chunk_overlap,
    separators=["\n\n", "\n", " ", ""],
)
```

`KB_CHUNK_SIZE` and `KB_CHUNK_OVERLAP` can be changed in `.env`, but the splitter
strategy itself is fixed in code. Changing chunk size, overlap, or splitter
strategy for an existing KB should be treated as a rebuild event: clear/rebuild
the namespace or use a new namespace so old chunk hashes and new chunk boundaries
do not mix.

## Pipeline flow

1. **Query** → L1 lookup (Qdrant similarity). Hit → return answer.
2. **Miss** → Agent (tools: kb_search, web_search) → write to L1.
3. **Tool call** (inside agent) → L2 lookup (tool name + params). Hit → return result. Miss → execute tool → write L2.

## Invalidation

- **TTL**: Set per layer in `config/settings.py` or via env.

## Repository pattern

Repository interfaces keep vector DBs swappable without code changes.

- `QueryCacheRepository`: `find_similar()`, `save()`, `invalidate()`
- `ToolCacheRepository`: `find_exact()`, `find_similar()`, `save()`, `invalidate()`
- Default implementations: `QdrantQueryCacheRepository`, `QdrantToolCacheRepository`

## Web app (chat UI + admin)

A React + FastAPI web application with login, chat, and admin cache panel.

For exact local commands, see **Local setup and demo runbook** above. In short:
run `python scripts\run_web.py` for the FastAPI backend, run `npm run dev` in
`frontend_static` for the React frontend, then open `http://localhost:3000`.
Admins can inspect and manage cache entries at `/admin/cache`.

### API

| Endpoint | Auth | Description |
|----------|------|-------------|
| `POST /api/auth/login` | — | OAuth2 password grant → JWT |
| `POST /api/auth/register` | — | Self-register (role: user) |
| `GET /api/auth/me` | JWT | Current user |
| `POST /api/chat` | JWT | Send message, get answer (+ meta for admin) |
| `GET /api/admin/cache` | Admin | List cache entries (filter, search) |
| `DELETE /api/admin/cache/{layer}/{id}` | Admin | Invalidate entry |
| `DELETE /api/admin/cache?layer=l1\|l2\|clear_all` | Admin | Clear layer or all |

## Embedding rule

Use the **same** embedding model in `embedding.py` as your RAG retriever. Set `EMBEDDING_MODEL` (e.g. `openai` or `sentence_transformers`) and model-specific env in `.env` (see `.env.example`).
