# C4 Architecture: Semantic Cache RAG

Complete C4 model for the Semantic Cache RAG project: RAG with L1 query cache, L2 tool cache, auth, admin, and A2A protocol support.

---

## ASCII Architecture Diagrams

### System Context

```
                    ┌─────────────────┐     ┌─────────────────┐
                    │      User       │     │      Admin      │
                    └────────┬────────┘     └────────┬────────┘
                             │                      │
                             │  HTTPS/REST          │  HTTPS/REST
                             │                      │
                             ▼                      ▼
    ┌──────────────┐   ┌─────────────────────────────────────────────┐
    │ A2A Client   │   │           Semantic Cache RAG                 │
    │ (external    │──►│  (RAG + L1/L2 cache + auth + A2A)            │
    │  agent)      │   └─────────────────────┬───────────────────────┘
    └──────────────┘   A2A JSON-RPC          │
                                             │
              ┌──────────────────────────────┼──────────────────────────────┐
              │                              │                                │
              ▼                              ▼                                ▼
    ┌─────────────────┐           ┌─────────────────┐              ┌─────────────────┐
    │   OpenAI API    │           │   Tavily API    │              │     Qdrant      │
    │ (embeddings,    │           │  (web search)   │              │ (vector store)  │
    │  LLM)           │           │                 │              │                 │
    └─────────────────┘           └─────────────────┘              └─────────────────┘
```

### Container Diagram

```
    ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
    │ A2A Client  │  │    User     │  │    Admin    │
    └──────┬──────┘  └──────┬──────┘  └──────┬──────┘
           │                │                │
           │ A2A            └───────┬────────┘
           │                        │
           │                        ▼
           │                ┌─────────────┐
           │                │  React SPA  │
           │                │ (Chat,      │
           │                │  Admin)     │
           │                └──────┬──────┘
           │                       │ REST
           │                       │
           └───────────────────────┼───────┘
                                   ▼
    ┌──────────────────────────────────────────────────┐
    │              FastAPI Server                      │
    │         (auth, chat, admin, A2A routes)           │
    └─────────┬───────────────────────┬────────────────┘
              │ ask()                 │ auth
              │                       ▼
              │                 ┌─────────┐
              │                 │ SQLite  │
              │                 │ (users) │
              │                 └─────────┘
              ▼
    ┌──────────────────────────────────────────────────┐
    │           Semantic Cache RAG System              │
    │                                                   │
    │  ┌─────────────────────────────────────────────┐   │
    │  │         Cache Agent (LangGraph)             │   │
    │  │  generate → retrieve (kb_search) → grade   │   │
    │  │  → answer                                  │   │
    │  └──────┬──────────────────────┬──────────────┘   │
    │         │ kb_search            │ LLM → OpenAI     │
    │         │                      │                   │
    │         ▼                      │                   │
    │  ┌─────────────────────────────────────────────┐   │
    │  │    L1 Query Cache (Semantic Cache)           │   │
    │  │    lookup/put queries                        │   │
    │  └──────────────────────┬─────────────────────┘   │
    │                         │                          │
    │                         │ storage                  │
    └─────────────────────────┼──────────────────────────┘
                              │
                              ▼
            ┌──────────────────────┐
            │      Qdrant          │
            │ knowledge_base_kb    │
            │ semantic_cache_l1    │
            │ tool_cache_l2        │
            └──────────────────────┘
```

### 3-Layer Architecture (Protocol / Adapter / Core)

```
    ┌─────────────────────────────────────────────────────────────────┐
    │  Protocol Layer (api/a2a_app.py)                                 │
    │  AgentCard, A2A routes, DefaultRequestHandler, InMemoryTaskStore │
    └─────────────────────────────┬───────────────────────────────────┘
                                  │
    ┌─────────────────────────────▼───────────────────────────────────┐
    │  Adapter Layer (api/adapters/a2a_executor.py)                     │
    │  RAGAgentExecutor: A2A ↔ ask() translation only                   │
    │  NO business logic                                               │
    └─────────────────────────────┬───────────────────────────────────┘
                                  │
    ┌─────────────────────────────▼───────────────────────────────────┐
    │  Agent Core (api/chat_service.py + cache_agent/)                   │
    │  ask(): L1 cache → RAG (LangGraph) → L2 tool cache                 │
    │  NO A2A imports                                                  │
    └─────────────────────────────────────────────────────────────────┘
```

### Request Flow: REST Chat

```
    User ──► React ──► POST /api/chat ──► Chat Router ──► chat_service.ask()
                                                              │
                                    ┌─────────────────────────┼─────────────────────────┐
                                    │                         │                         │
                                    ▼                         ▼                         │
                            L1 lookup_query            L1 miss: agent.invoke()          │
                                    │                         │                         │
                                    │                         ▼                         │
                                    │                 LangGraph: generate → retrieve     │
                                    │                 (kb_search, web_search + L2)       │
                                    │                 → grade → answer                   │
                                    │                         │                         │
                                    │                         ▼                         │
                                    │                 put_query(question, answer)        │
                                    │                         │                         │
                                    └─────────────────────────┴─────────────────────────┘
                                                              │
                                                              ▼
                                              ChatResponse { answer, meta? } ──► React
```

### Request Flow: A2A

```
    A2A Client ──► POST /a2a/ (JSON-RPC) ──► DefaultRequestHandler
                                              │
                                              ▼
                                    RAGAgentExecutor.execute()
                                              │
                                    get_user_input() ──► ask(question) ──► enqueue_event(answer)
                                              │
                                              ▼
                                    A2A response (Task) ──► A2A Client
```

---

## Mermaid C4 Diagrams (optional)

> **Note:** Diagrams below use Mermaid C4 syntax. If your viewer doesn't support C4, the ASCII diagrams above are the primary reference.

---

## Level 1: System Context

Shows the system and its relationships with users and external systems.

```mermaid
C4Context
    title System Context - Semantic Cache RAG

    Person(user, "User", "Authenticated user via web browser")
    Person(admin, "Admin", "Admin user managing cache and users")
    Person(a2a_client, "A2A Client", "External agent/orchestrator using A2A protocol")

    System(system, "Semantic Cache RAG", "RAG-powered Q&A with L1/L2 semantic caching, auth, and A2A")

    System_Ext(openai, "OpenAI API", "Embeddings + LLM (GPT-4o-mini)")
    System_Ext(tavily, "Tavily API", "Web search")
    System_Ext(qdrant, "Qdrant", "Vector store for KB, L1, L2 (optional)")

    Rel(user, system, "Uses", "HTTPS/REST")
    Rel(admin, system, "Manages", "HTTPS/REST")
    Rel(a2a_client, system, "Sends messages", "A2A JSON-RPC")
    Rel(system, openai, "Embeddings, chat", "API")
    Rel(system, tavily, "Web search", "API")
    Rel(system, qdrant, "Store vectors", "gRPC/HTTP")
```

| Actor / System | Description |
|----------------|-------------|
| **User** | Web user; logs in, sends chat messages via REST |
| **Admin** | Admin user; manages cache entries, users |
| **A2A Client** | External agent; discovers agent card, sends messages via A2A |
| **Semantic Cache RAG** | Our system; RAG + L1/L2 cache, auth, A2A |
| **OpenAI API** | Embeddings (text-embedding-3-small), LLM (gpt-4o-mini) |
| **Tavily API** | Web search tool |
| **Qdrant** | Vector DB for knowledge base, L1 cache, L2 cache (or in-memory) |

---

## Level 2: Container Diagram

High-level building blocks of the system.

```mermaid
C4Container
    title Container Diagram - Semantic Cache RAG

    Person(user, "User", "Web user")
    Person(admin, "Admin", "Admin user")
    Person(a2a_client, "A2A Client", "External agent")

    Container_Boundary(system, "Semantic Cache RAG System") {
        Container(frontend, "React SPA", "React, Vite, TypeScript", "Chat UI, Login, Admin panel")
        Container(api, "FastAPI API", "Python, FastAPI", "REST, A2A, Auth, Admin routes")
        Container(cache_agent, "Cache Agent", "Python, LangGraph", "Agentic RAG graph")
        Container(semantic_cache, "Semantic Cache", "Python library", "L1 query + L2 tool cache")
    }

    ContainerDb(sqlite, "SQLite", "SQLite", "Users, auth")
    ContainerDb(qdrant, "Qdrant", "Vector DB", "KB, L1, L2 vectors")
    System_Ext(openai, "OpenAI", "API")
    System_Ext(tavily, "Tavily", "API")

    Rel(user, frontend, "Uses")
    Rel(admin, frontend, "Uses")
    Rel(a2a_client, api, "A2A JSON-RPC")
    Rel(frontend, api, "REST/JSON")
    Rel(api, cache_agent, "ask()")
    Rel(api, semantic_cache, "lookup/put, list, invalidate")
    Rel(cache_agent, semantic_cache, "L1 lookup/put, L2 via tools")
    Rel(api, sqlite, "Read/write")
    Rel(semantic_cache, qdrant, "Vectors (if backend=qdrant)")
    Rel(cache_agent, openai, "Embeddings, LLM")
    Rel(cache_agent, tavily, "Web search")
```

| Container | Technology | Responsibility |
|-----------|------------|-----------------|
| **React SPA** | React, Vite, TypeScript | Chat UI, Login, Register, Admin (cache, users) |
| **FastAPI API** | Python, FastAPI | REST chat, auth, admin, A2A protocol |
| **Cache Agent** | LangGraph | Agentic RAG: generate → retrieve → grade → answer |
| **Semantic Cache** | Python library | L1 query cache, L2 tool cache (in-memory or Qdrant) |
| **SQLite** | SQLite + aiosqlite | User accounts, roles |
| **Qdrant** | Vector DB | Knowledge base, L1/L2 embeddings (optional) |

---

## Level 3: Component Diagram – API

Components inside the FastAPI API container.

```mermaid
C4Component
    title Component Diagram - FastAPI API

    Container_Boundary(api, "FastAPI API") {
        Component(auth_router, "Auth Router", "FastAPI", "/api/auth: login, register, me")
        Component(chat_router, "Chat Router", "FastAPI", "/api/chat: POST message")
        Component(admin_cache_router, "Admin Cache Router", "FastAPI", "/api/admin/cache: list, invalidate")
        Component(admin_users_router, "Admin Users Router", "FastAPI", "/api/admin/users: list, create")
        Component(a2a_app, "A2A App", "a2a-sdk", "AgentCard, routes at /a2a/")
        Component(a2a_executor, "RAGAgentExecutor", "Adapter", "A2A ↔ ask() translation")
        Component(chat_service, "Chat Service", "Python", "ask(): L1 lookup → agent → put")
        Component(database, "Database", "SQLAlchemy", "AsyncSession, get_db")
    }

    Container(frontend, "React SPA")
    Container(cache_agent, "Cache Agent")
    Container(semantic_cache, "Semantic Cache")
    ContainerDb(sqlite, "SQLite")

    Rel(frontend, auth_router, "Login, register")
    Rel(frontend, chat_router, "POST /chat")
    Rel(frontend, admin_cache_router, "List, invalidate cache")
    Rel(frontend, admin_users_router, "List, create users")
    Rel(chat_router, chat_service, "ask(message)")
    Rel(admin_cache_router, semantic_cache, "list_cache_entries, invalidate")
    Rel(a2a_app, a2a_executor, "execute()")
    Rel(a2a_executor, chat_service, "ask(question)")
    Rel(chat_service, semantic_cache, "lookup_query, put_query")
    Rel(chat_service, cache_agent, "invoke()")
    Rel(auth_router, database, "Users")
    Rel(admin_users_router, database, "Users")
    Rel(database, sqlite, "SQL")
```

---

## Level 3: Component Diagram – Cache Agent

Components inside the Cache Agent (LangGraph) container.

```mermaid
C4Component
    title Component Diagram - Cache Agent

    Container_Boundary(cache_agent, "Cache Agent (LangGraph)") {
        Component(graph, "StateGraph", "LangGraph", "Compiled workflow")
        Component(node_gen, "generate_query_or_respond", "Node", "Decide: answer or retrieve")
        Component(node_retrieve, "retrieve (ToolNode)", "Node", "Invoke kb_search / web_search")
        Component(node_grade, "grade_documents", "Node", "Filter irrelevant docs")
        Component(node_rewrite, "rewrite_question", "Node", "Improve query for retrieval")
        Component(node_answer, "generate_answer", "Node", "LLM synthesis")
        Component(tool_kb, "kb_search", "Tool", "Qdrant KB search")
        Component(tool_web, "web_search", "Tool", "Tavily API")
        Component(cached_tools, "create_cached_tool", "Wrapper", "L2 cache around tools")
    }

    Container(semantic_cache, "Semantic Cache")
    System_Ext(openai, "OpenAI")
    System_Ext(tavily, "Tavily")
    System_Ext(qdrant, "Qdrant")

    Rel(graph, node_gen, "START")
    Rel(node_gen, node_retrieve, "If tools needed")
    Rel(node_retrieve, node_grade, "kb_search path")
    Rel(node_retrieve, node_answer, "web_search path")
    Rel(node_grade, node_rewrite, "If low relevance")
    Rel(node_grade, node_answer, "If relevant")
    Rel(node_rewrite, node_gen, "Loop")
    Rel(node_retrieve, tool_kb, "Invoke")
    Rel(node_retrieve, tool_web, "Invoke")
    Rel(cached_tools, semantic_cache, "lookup_tool, put_tool")
    Rel(tool_kb, qdrant, "Search")
    Rel(tool_web, tavily, "Search")
    Rel(node_answer, openai, "LLM")
```

---

## Level 3: Component Diagram – Semantic Cache

Components inside the Semantic Cache library.

```mermaid
C4Component
    title Component Diagram - Semantic Cache Library

    Container_Boundary(semantic_cache, "Semantic Cache") {
        Component(facade, "SemanticCache", "Facade", "lookup_query, put_query, lookup_tool, put_tool")
        Component(l1, "L1SemanticCache", "Layer", "Query-level semantic cache")
        Component(l2, "L2ToolCache", "Layer", "Tool-call semantic cache")
        Component(embedding, "embed", "Embedding", "OpenAI or sentence_transformers")
        Component(q_repo, "QueryCacheRepository", "Repository", "InMemory or Qdrant")
        Component(t_repo, "ToolCacheRepository", "Repository", "InMemory or Qdrant")
    }

    System_Ext(openai, "OpenAI")
    System_Ext(qdrant, "Qdrant")

    Rel(facade, l1, "lookup, put")
    Rel(facade, l2, "lookup, put")
    Rel(l1, q_repo, "Read/write")
    Rel(l2, t_repo, "Read/write")
    Rel(l1, embedding, "Embed query")
    Rel(l2, embedding, "Embed tool params")
    Rel(q_repo, qdrant, "If backend=qdrant")
    Rel(t_repo, qdrant, "If backend=qdrant")
    Rel(embedding, openai, "API")
```

---

## Level 4: Code – Request Flow (Chat)

Simplified code-level flow for a chat request.

```
User → Frontend (Chat.tsx)
     → POST /api/chat { message }
     → Chat Router (chat.py)
     → chat_service.ask(message)
         1. SemanticCache.lookup_query_with_meta(question)
            → L1 hit? return (answer, entry_id, layer)
         2. L1 miss → orchestrator.invoke() → routes to HR or Tech Support agent
            → LangGraph: generate_query_or_respond → retrieve (kb_search/web_search)
            → grade_documents → rewrite_question (loop) or generate_answer
            → Tools use L2 cache via create_cached_tool
         3. SemanticCache.put_query(question, answer)
     → ChatResponse { answer, meta? }
     → Frontend displays answer
```

---

## Level 4: Code – Request Flow (A2A)

Simplified code-level flow for an A2A request.

```
A2A Client → POST /a2a/ (JSON-RPC)
          → DefaultRequestHandler
          → RAGAgentExecutor.execute(context, event_queue)
               1. user_input = context.get_user_input()
               2. answer = ask(user_input)   # same chat_service.ask()
               3. event_queue.enqueue_event(new_agent_text_message(answer))
          → A2A response (Task with artifacts)
          → A2A Client
```

---

## Architecture Summary

| Layer | Location | Responsibility |
|-------|----------|----------------|
| **Protocol** | `api/a2a_app.py` | AgentCard, A2A routes, DefaultRequestHandler |
| **Adapter** | `api/adapters/a2a_executor.py` | A2A ↔ `ask()` translation only |
| **Agent Core** | `api/chat_service.py` + `cache_agent/` | RAG, L1/L2 cache, tools |
| **Cache Library** | `src/semantic_cache/` | L1 query cache, L2 tool cache |
| **REST API** | `api/routers/` | Auth, chat, admin |
| **Frontend** | `frontend_static/` | React SPA (Next.js) |

---

## Key Paths

| Path | Purpose |
|------|---------|
| `api/main.py` | FastAPI app, CORS, routers, A2A setup |
| `api/chat_service.py` | `ask()` – domain entry point |
| `api/a2a_app.py` | A2A protocol setup |
| `api/adapters/a2a_executor.py` | A2A adapter |
| `cache_agent/subagents/hr_agent.py` | HR RAG workflow (kb_search) |
| `cache_agent/subagents/tech_support_agent.py` | Tech Support workflow (web_search) |
| `cache_agent/orchestrator.py` | Intent classification and routing |
| `cache_agent/utils/tools.py` | kb_search, web_search, create_cached_tool |
| `src/semantic_cache/facade.py` | SemanticCache facade |
| `scripts/test_a2a_client.py` | A2A test client |

---

## Fallback Diagrams

If Mermaid C4 syntax is not supported by your viewer, use these standard Mermaid diagrams.

### System Context (flowchart)

```mermaid
flowchart TB
    subgraph Users
        User[User]
        Admin[Admin]
        A2AClient[A2A Client]
    end

    subgraph SemanticCacheRAG["Semantic Cache RAG"]
        direction TB
    end

    subgraph External["External Systems"]
        OpenAI[OpenAI API]
        Tavily[Tavily API]
        Qdrant[Qdrant]
    end

    User -->|HTTPS| SemanticCacheRAG
    Admin -->|HTTPS| SemanticCacheRAG
    A2AClient -->|A2A JSON-RPC| SemanticCacheRAG
    SemanticCacheRAG -->|Embeddings, LLM| OpenAI
    SemanticCacheRAG -->|Web search| Tavily
    SemanticCacheRAG -->|Vectors| Qdrant
```

### Container Diagram (flowchart)

```mermaid
flowchart TB
    subgraph System["Semantic Cache RAG System"]
        Frontend[React SPA]
        API[FastAPI API]
        CacheAgent[Cache Agent]
        SemanticCache[Semantic Cache]
    end

    subgraph Data["Data Stores"]
        SQLite[(SQLite)]
        Qdrant[(Qdrant)]
    end

    User((User)) --> Frontend
    A2AClient((A2A Client)) --> API
    Frontend -->|REST| API
    API -->|ask| CacheAgent
    API -->|lookup/put| SemanticCache
    CacheAgent --> SemanticCache
    API --> SQLite
    SemanticCache --> Qdrant
    CacheAgent --> OpenAI[OpenAI]
    CacheAgent --> Tavily[Tavily]
```

### 3-Layer Architecture (Protocol / Adapter / Core)

```mermaid
flowchart TB
    subgraph Protocol["Protocol Layer - api/a2a_app.py"]
        AgentCard[AgentCard]
        Routes[A2A Routes]
        Handler[DefaultRequestHandler]
    end

    subgraph Adapter["Adapter Layer - api/adapters/a2a_executor.py"]
        Executor[RAGAgentExecutor]
    end

    subgraph Core["Agent Core - api/chat_service.py + cache_agent/"]
        Ask[ask]
        RAG[RAG + L1/L2]
    end

    Protocol --> Adapter
    Adapter -->|ask| Core
```
