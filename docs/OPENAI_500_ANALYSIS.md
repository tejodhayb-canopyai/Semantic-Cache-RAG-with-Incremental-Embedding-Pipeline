# OpenAI 500 Error Analysis

## What We Observed

- **Error**: `openai.InternalServerError: Error code: 500 - The server had an error while processing your request`
- **Where it occurred**: `generate_query_or_respond`, `rewrite_question`, `_classify_intent`, `generate_answer`, `grade_documents`
- **Pattern**: Errors occurred during the HR agent's rewrite loop when Bob asked "What is the payroll overpayment procedure?"

## Root Cause Analysis

### 1. OpenAI 500 = Server-Side Error

Per [OpenAI's error documentation](https://platform.openai.com/docs/guides/error-codes):
- 500 indicates **an issue on OpenAI's servers**, not your API key, request format, or auth
- Recommended: retry after a brief wait; check [status.openai.com](https://status.openai.com)
- Community reports: OpenAI has had "spikes of 500s" from breaking changes, reverted within hours

### 2. Known Triggers (from OpenAI Community)

| Trigger | Source | Our Usage |
|---------|--------|-----------|
| **Structured output + tool calls in message history** | [Community #896227](https://community.openai.com/t/calling-chat-completion-parse-with-structured-output-and-previous-tool-calls-in-the-message-history-throws-a-500/896227) | `grade_documents` and `_classify_intent` use `with_structured_output` but pass **fresh prompts only** (no tool_calls in history). Likely **not** our cause. |
| **stream_usage parameter** | Some reports of compatibility issues | We use `stream_usage=True` in all ChatOpenAI calls. **Worth disabling** to test. |
| **Transient server spikes** | Multiple Oct 2024–2025 reports | Possible; retries sometimes succeed. |
| **Long context / token limits** | General | kb_search returns ~4k chars; total prompt can be large. Unlikely to cause 500 (usually 429 or truncation). |

### 3. Our Flow When Errors Occurred

1. Bob asks "payroll overpayment procedure"
2. `generate_query_or_respond` → LLM calls kb_search ✓
3. `retrieve` → kb_search returns level-2 content (not the confidential procedure) ✓
4. `grade_documents` → grader says "no" (context not relevant)
5. `rewrite_question` → LLM rewrites question
6. Back to `generate_query_or_respond` with **longer message history**: `[HumanMessage, AIMessage(tool_calls), ToolMessage, HumanMessage]`
7. **Here**: We invoke with `bind_tools` and pass messages that include `AIMessage` with `tool_calls` and `ToolMessage`
8. Loop repeats; eventually OpenAI returns 500 (often after retries)

### 4. Most Likely Causes

1. **stream_usage=True** – Can interact badly with some request patterns; disable to test
2. **Transient OpenAI load** – 500s are often temporary; retries may succeed
3. **Message history size** – After 2+ rewrites, history grows; could stress the API (less likely for 500)

## Recommended Fixes (in order)

1. **Remove `stream_usage=True`** – Not required for correctness; may reduce 500s
2. **Rewrite limit (already added)** – Stops long loops that increase failure surface
3. **Retry with backoff** – OpenAI client already retries; consider increasing `max_retries` if needed
4. **Monitor** – If 500s persist, check status.openai.com and consider contacting support with request IDs
