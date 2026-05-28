# Technical Specification: Semantic Cache RAG

---

## 1. Summary

Semantic Cache RAG is a RAG (Retrieval-Augmented Generation) system that adds a semantic caching layer to reduce latency, cost, and redundant computation. The system supports both REST/HTTP and A2A (Agent-to-Agent) protocol for client access. It uses L1 query-level caching and L2 tool-level caching to serve semantically similar queries from cache without invoking the full RAG pipeline or external tools.

**Key capabilities:**
- L1 semantic query cache (avoids full RAG + LLM execution on cache hit)
- L2 semantic tool cache (avoids repeated tool calls for similar parameters)
- Dual access: REST API (for web UI) and A2A protocol (for agent orchestration)
- Vector similarity–based lookup (not string equality)
- Pluggable backend: in-memory or Qdrant

---

## 2. Problem Statement

### Current Behavior (Without Cache)

For every user query, the system performs:

1. Vector retrieval over knowledge base
2. One or more external tool executions (DB, APIs, Web)
3. One or more LLM calls

This happens even when:

- The same question was already answered
- A semantically similar question was recently answered
- The same tool query was already executed

### Resulting Issues

- **High latency** (2–5 seconds per request)
- **High operational cost** (LLM + tools)
- **Redundant computation**
- **Poor scalability under load**

---

## 3. Proposed Solution

Introduce a **Semantic Cache Layer** that operates before RAG and tool execution.

This cache:

- Uses **vector similarity**, not string equality
- Works across **queries** (L1) and **tools** (L2)
- Is **best-effort** and **non-blocking**

### Cache Levels

| Level | Purpose | Cached Output |
|-------|---------|---------------|
| **L1 – Query Cache** | Avoid full RAG + LLM execution | Final LLM response |
| **L2 – Tool Cache** | Avoid repeated tool calls | Tool result (e.g., kb_search, web_search) |

### Stored Data

**L1 – QueryCacheEntry**

```
QueryCacheEntry {
  id
  query_text
  query_embedding
  response_text
  tools_used[]
  created_at
  last_accessed
  ttl_seconds
}
```

**L2 – ToolCacheEntry**

```
ToolCacheEntry {
  id
  tool_name
  parameters
  parameters_embedding
  result
  ttl_seconds
  created_at
  last_accessed
  ...
}
```

### Lookup Logic (L1)

1. Embed incoming query
2. Perform vector similarity search
3. Accept cache hit if:
   - `similarity_score >= L1_SIMILARITY_THRESHOLD`
   - Default threshold: **0.90**

### Lookup Logic (L2)

1. Embed tool name + parameters
2. Perform vector similarity search
3. Accept cache hit if:
   - `similarity_score >= TOOL_CACHE_SIMILARITY_THRESHOLD`
   - Default threshold: **0.90**

---

## 4. System Architecture

<!-- PLACEHOLDER: Add your architecture diagram image here -->
<!-- Example: ![System Architecture](images/architecture.png) -->
<!-- Or paste the Container Diagram from docs/C4_ARCHITECTURE.md -->

---

## 7. Architecture Diagram: Emphasizing the Semantic Cache as the Main Product

### Product Positioning

**The Semantic Cache Layer is the core product.** It is a standalone, importable Python library that any RAG agent can integrate. The FastAPI server, React UI, and Cache Agent (LangGraph) in this repo are a *reference implementation* that demonstrates how to use the Semantic Cache.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│  THE PRODUCT: Semantic Cache Library (importable)                                 │
│                                                                                  │
│    from semantic_cache import SemanticCache                                      │
│    from semantic_cache.config import load_config                                 │
│                                                                                  │
│    config = load_config("config/cache_config.yaml")                              │
│    cache = SemanticCache(config=config)                                          │
│    answer = cache.lookup_query(query)  # or cache.put_query(query, answer)       │
│                                                                                  │
│  Any RAG agent (LangGraph, LangChain, custom) can import and use it.             │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### Suggested Diagram Changes

To clearly highlight the Semantic Cache as the main product in your architecture diagram, apply these changes:

| Change | Before | After |
|--------|--------|-------|
| **Visual hierarchy** | Semantic Cache appears as a sub-box inside "Semantic Cache RAG System" | Draw a **distinct border** (e.g., double line or different color) around the Semantic Cache box; label it **"★ PRODUCT: Semantic Cache Library"** |
| **Positioning** | Cache Agent is central; L1 Cache is below it | Show **Semantic Cache first** (or in a highlighted box), with the RAG Agent as the *consumer* that imports it |
| **Relationship** | kb_search arrow from Agent → L1 Cache | Add an explicit **"imports / uses"** arrow from the RAG Agent to the Semantic Cache box |
| **Modularity** | L1 Cache looks like part of the agent | Add a note: **"Pluggable: swap in any RAG agent"** near the Cache Agent box |
| **Product label** | No explicit product callout | Add a callout or legend: **"Main product: Semantic Cache (L1 + L2). Import into any RAG agent."** |

### Revised ASCII Diagram (Product-First View)

**Flow summary:**
- `ask()` orchestrates: L1 lookup first → on miss, invoke RAG Agent → L1 put.
- **Semantic Cache** is used for L1 (by ask) and L2 (by RAG Agent tools).
- **Semantic Cache** stores L1 and L2 in **Qdrant**.
- **RAG Agent** uses **Qdrant** for kb_search (knowledge base).

```
    ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
    │ A2A Client  │  │    User     │  │    Admin    │
    └──────┬──────┘  └──────┬──────┘  └──────┬──────┘
           │                └───────┬────────┘
           │                        ▼
           │                ┌─────────────┐
           │                │  React SPA  │
           └────────────────┼──────┬──────┘
                            │ REST │ A2A
                            ▼      ▼
    ┌──────────────────────────────────────────────────┐
    │              FastAPI Server                      │
    └─────────────────────────┬────────────────────────┘
                              │ ask()
              ┌───────────────┴───────────────┐
              │ L1 lookup/put                 │ L1 miss
              ▼                               ▼
    ╔══════════════════════════════════════════════════════════════════╗
    ║  ★ PRODUCT: Semantic Cache Library (importable)                 ║
    ║  L1 Query Cache + L2 Tool Cache | lookup/put | vector similarity  ║
    ╚══════════════════════════════════════════════════════════════════╝
              │                                              ▲
              │ stores L1, L2                               │ uses L2
              ▼                                              │
    ┌──────────────────────┐                    ┌───────────┴───────────┐
    │      Qdrant          │                    │  RAG Agent (LangGraph) │
    │ semantic_cache_l1    │  ◄── Semantic     │  generate → retrieve    │
    │ tool_cache_l2       │       Cache        │  (kb_search) → grade   │
    │ knowledge_base_kb   │  ◄── RAG Agent     │  → answer (LLM)         │
    └──────────────────────┘       (kb_search) └───────────┬───────────┘
              ▲                                              │
              └──────────────────────────────────────────────┘
```

**Arrow legend:**
| Arrow | Meaning |
|-------|---------|
| ask() → Semantic Cache | L1 lookup first; after RAG on miss, L1 put |
| ask() → RAG Agent | Invoked on L1 miss |
| Semantic Cache → Qdrant | L1 and L2 storage (semantic_cache_l1, tool_cache_l2) |
| RAG Agent → Semantic Cache | L2 lookup/put for tools (kb_search, web_search) |
| RAG Agent → Qdrant | kb_search uses knowledge_base_kb for retrieval |

### Key Messaging for the Diagram

1. **Semantic Cache = the product** – Use a distinct visual style (e.g., double border, different background) for the Semantic Cache box.
2. **RAG Agent = host / consumer** – The agent *imports* the Semantic Cache; it is not the other way around.
3. **Pluggable** – Any RAG agent (LangGraph, LangChain, custom) can replace the "Cache Agent" and still use the same Semantic Cache.
4. **Clear data flow** – `lookup` (before RAG) and `put` (after RAG) show the cache as a wrapper around the agent, not inside it.

---

## 8. Component Diagram Description

### Components

| Component | Description |
|-----------|-------------|
| **A2A Client** | External application or agent that talks to the system via A2A JSON-RPC. |
| **User** | End-user who uses the chat interface. |
| **Admin** | Administrator who manages users and cache via the admin panel. |
| **React SPA** | Frontend app (Login, Chat, Cache Admin). Communicates with the backend via REST. |
| **FastAPI Server** | Backend API gateway. Handles auth, chat, admin, and A2A routes. Uses SQLite for user data. |
| **SQLite (users)** | Database for user accounts and authentication. |
| **Orchestrator** | Classifies intent (hr vs tech_support) and routes to the appropriate sub-agent. Invoked by `ask()` on L1 cache miss. |
| **HR Agent (LangGraph)** | RAG agent for HR: policies, payroll, benefits. Uses kb_search + web_search. |
| **Tech Support Agent (LangGraph)** | Agent for IT help: password reset, API keys, troubleshooting. Uses web_search. |
| **L1 Query Cache (Semantic Cache)** | **Main product.** Semantic cache library. Performs lookup/put on queries using vector similarity. Uses Qdrant for storage. |
| **Qdrant** | Vector database. Stores `knowledge_base_kb` (RAG retrieval), `semantic_cache_l1` (L1 cache), and `tool_cache_l2` (L2 cache). |

### Flow

1. **Request** – User/Admin uses React SPA; A2A Client sends A2A JSON-RPC. Both hit the FastAPI Server.
2. **Auth** – FastAPI uses SQLite for login and user checks.
3. **Chat** – FastAPI calls `ask()`, which first checks the **L1 Query Cache (Semantic Cache)**.
4. **Cache hit** – If a similar query is cached, L1 returns the answer and the flow stops.
5. **Cache miss** – If not cached, `ask()` invokes the **Orchestrator**, which classifies intent and routes to **HR Agent** or **Tech Support Agent**.
6. **Storage** – After a new answer, L1 Query Cache stores it in Qdrant (`semantic_cache_l1`) for future lookups.
7. **Response** – The answer (from cache or RAG) is returned via FastAPI to the client.

### Summary

The **L1 Query Cache (Semantic Cache)** is the main product: an importable library that uses Qdrant for vector-based lookup and put. It sits in front of the RAG agent so that similar queries are answered from cache instead of running the full RAG pipeline.

---

## 9. Multi-Agent Architecture

### How the Architecture Changes

When moving from a single agent to multiple agents, the following changes apply:

| Aspect | Single Agent | Multi-Agent |
|--------|--------------|-------------|
| **FastAPI Server** | Calls one `ask()` | **Router/Orchestrator** – routes to the right agent based on intent, domain, or explicit parameter |
| **Agents** | One Cache Agent | **HR Agent** (policies, payroll, benefits) + **Tech Support Agent** (IT help, troubleshooting) |
| **Semantic Cache** | One instance, one config | **Centralized layer** at orchestrator – lookup happens **before** routing to any agent |
| **Qdrant** | Shared collections | **Shared** `semantic_cache_l1` – cross-agent cache reuse |
| **Knowledge Base** | Single `knowledge_base_kb` | Per-agent KB (e.g., `kb_financial`, `kb_support`) or shared |

### Key Design Decisions

1. **Centralized cache at orchestrator** – FastAPI (or a dedicated cache service) owns the semantic cache. **Cache lookup happens before** routing to any agent. Agents do not import or use the cache.
2. **Single config, shared collections** – One `cache_config.yaml` for the entire system. Shared Qdrant collections enable cross-agent cache reuse.
3. **Routing logic** – FastAPI decides which agent handles the request (intent detection, `/ask?agent=X`, or sequential/parallel execution).
4. **Flow** – `ask()` → `cache.lookup()` → [HIT: return] | [MISS: route to agent → `cache.put()` → return]

### Multi-Agent ASCII Architecture Diagram

```
    ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
    │ A2A Client  │  │    User     │  │    Admin    │
    └──────┬──────┘  └──────┬──────┘  └──────┬──────┘
           │                └───────┬────────┘
           │                        ▼
           │                ┌─────────────┐
           │                │  React SPA  │
           └────────────────┼──────┬──────┘
                            │ REST │ A2A
                            ▼      ▼
    ┌─────────────────────────────────────────────────────────────────────────────┐
    │                    FastAPI Server (Router/Orchestrator)                       │
    │  1. Receive ask()  2. cache.lookup()  3. If HIT: return  4. If MISS: route    │
    └──────┬─────────────────────────────────────────────────────────────────────┘
           │ auth
           ▼
    ┌─────────────┐
    │   SQLite    │
    │  (users)    │
    └─────────────┘

    ┌─────────────────────────────────────────────────────────────────────────────┐
    │  ★ Semantic Cache (Centralized – at orchestrator, before any agent)          │
    │  Single config: cache_config.yaml   |   Shared lookup/put for all agents      │
    └─────────────────────────────────────────────────────────────────────────────┘
           │
           │ L1 lookup/put
           ▼
    ┌─────────────────────────────────────────────────────────────────────────────┐
    │                              Qdrant                                          │
    │  semantic_cache_l1  |  tool_cache_l2  |  knowledge_base_kb (HR)     │
    └─────────────────────────────────────────────────────────────────────────────┘
           │
           │ On cache MISS only: route to agent
           ▼
    ┌─────────────────┐ ┌─────────────────┐
    │  HR Agent       │ │  Tech Support   │
    │  (LangGraph)    │ │  Agent          │
    │  kb_search +   │ │  (LangGraph)    │
    │  web_search    │ │  web_search     │
    │  (policies,     │ │  (IT help,      │
    │   payroll)     │ │   troubleshooting)│
    └─────────────────┘ └─────────────────┘
              (Agents do NOT import cache – they receive queries only on miss)
```

### Centralized Config Example

One cache config for the entire system:

```yaml
# config/cache_config.yaml (shared by orchestrator)
backend: qdrant
qdrant_collection_l1: semantic_cache_l1
qdrant_collection_l2: tool_cache_l2
l1_similarity_threshold: 0.90
# ...
```

### Summary

In a multi-agent setup, the **Semantic Cache** is a **centralized layer** at the orchestrator. FastAPI performs `cache.lookup()` before routing to any agent. On cache hit, the response is returned immediately. On miss, the request is routed to the appropriate agent, and the result is stored via `cache.put()`. Agents never import or use the cache directly—they only process queries that have already missed the cache.

---

## 5. Technology Stack

| Component | Technology |
|-----------|------------|
| **Programming Language** | Python |
| **Web Framework** | FastAPI |
| **Agent Framework** | LangGraph |
| **Vector Database** | Qdrant |
| **Embedding Model** | OpenAI text-embedding-3-small |
| **LLM** | gpt-4o-mini |
| **Auth Database** | SQLite (aiosqlite) |
| **Frontend** | React, Vite, TypeScript |
| **A2A Protocol** | a2a-sdk |

---

## 6. Entire Application Flow

### Flow 1: REST / HTTP Request

**Example:** User asks "What is the UIC payroll policy?" via the React chat UI.

| Step | Component | Action |
|------|-----------|--------|
| 1 | User | Enters question in React Chat UI |
| 2 | React SPA | Sends `POST /api/chat` with `{ "message": "What is the UIC payroll policy?" }` and Bearer token |
| 3 | FastAPI | Receives request, validates JWT via `get_current_user` |
| 4 | Chat Router | Extracts `body.message`, calls `ask(body.message)` |
| 5 | Chat Service | Starts timer, calls `_cache.lookup_query_with_meta(question)` |
| 6 | L1 Query Cache | Embeds query, searches Qdrant `semantic_cache_l1` collection |
| 7a | **Cache HIT** | If similarity ≥ 0.90: returns `(answer, entry_id, "l1")` → skip to step 12 |
| 7b | **Cache MISS** | If no hit: continues to step 8 |
| 8 | Chat Service | Calls `_orchestrator.invoke({"messages": [HumanMessage(question)]})` |
| 9 | Orchestrator | Classifies intent → routes to HR Agent or Tech Support Agent |
| 10 | Sub-agent (HR or Tech Support) | HR: `kb_search` + `grade_documents` → `generate_answer`. Tech Support: `web_search` → `generate_answer`. |
| 11 | Sub-agent | Returns final answer to orchestrator → to Chat Service |
| 12 | Chat Service | On miss: calls `_cache.put_query(question, answer)` to store in L1 |
| 13 | Chat Service | Returns `(answer, from_cache, layer, entry_id, elapsed)` |
| 14 | Chat Router | Builds `ChatResponse(answer=..., meta=...)`; admins get `meta` with latency and cache status |
| 15 | React SPA | Displays answer to user |

---

### Flow 2: A2A Request

**Example:** A2A client sends "What is the UIC payroll policy?" via A2A protocol.

| Step | Component | Action |
|------|-----------|--------|
| 1 | A2A Client | Optionally fetches agent card from `GET /a2a/.well-known/agent-card.json` |
| 2 | A2A Client | Sends `POST /a2a/` with JSON-RPC payload containing user message |
| 3 | FastAPI | Routes request to A2A handler |
| 4 | DefaultRequestHandler | Parses A2A request, creates `RequestContext`, invokes `RAGAgentExecutor.execute()` |
| 5 | RAGAgentExecutor | Extracts user input via `context.get_user_input()` |
| 6 | RAGAgentExecutor | Validates non-empty input; if empty, enqueues error message and returns |
| 7 | RAGAgentExecutor | Calls `ask(user_input)` (same domain logic as REST) |
| 8 | Chat Service | Same flow as REST: L1 lookup → cache hit or agent invoke → L1 put on miss |
| 9 | RAGAgentExecutor | Receives `answer` from `ask()` |
| 10 | RAGAgentExecutor | Enqueues `new_agent_text_message(answer)` to event queue |
| 11 | DefaultRequestHandler | Serializes A2A response (Task with artifacts) |
| 12 | FastAPI | Returns JSON-RPC response to client |
| 13 | A2A Client | Receives and displays answer |

---

### Summary: Shared Domain Logic

Both REST and A2A flows converge at **`chat_service.ask()`**:

```
REST:  User → React → POST /api/chat → Chat Router → ask()
A2A:   A2A Client → POST /a2a/ → RAGAgentExecutor → ask()
```

The `ask()` function handles L1 lookup, orchestrator invocation (which routes to HR or Tech Support agent), and L1 put. The only difference is the protocol layer (REST vs A2A) and how the response is formatted for the client.
