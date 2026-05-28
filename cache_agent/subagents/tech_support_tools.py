"""Tech Support Agent tools: web search for technical documentation."""

import os

import httpx
from langchain.tools import tool


@tool("web_search")
def web_search(query: str, max_results: int = 5) -> str:
    """Search the web using Tavily for technical documentation and troubleshooting."""
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        return "TAVILY_API_KEY not set."
    payload = {
        "api_key": api_key,
        "query": query,
        "max_results": max_results,
    }
    with httpx.Client(timeout=20) as client:
        resp = client.post("https://api.tavily.com/search", json=payload)
        resp.raise_for_status()
        data = resp.json()
    results = data.get("results", [])
    if not results:
        return "No results found."
    lines = []
    for item in results:
        title = item.get("title", "")
        url = item.get("url", "")
        content = item.get("content", "")
        lines.append(f"- {title} ({url}) {content}")
    return "\n".join(lines)
