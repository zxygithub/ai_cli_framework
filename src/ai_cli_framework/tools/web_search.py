"""Web search tool using DuckDuckGo (no API key required)."""

import json
import urllib.request
import urllib.parse
import urllib.error


def web_search(arguments: dict) -> str:
    """Perform a web search and return results."""
    query = arguments.get("query", "")
    max_results = arguments.get("max_results", 5)

    if not query:
        return "Error: No search query provided"

    try:
        encoded_query = urllib.parse.quote(query)
        url = f"https://api.duckduckgo.com/?q={encoded_query}&format=json&no_html=1&skip_disambig=1"

        req = urllib.request.Request(url, headers={"User-Agent": "ai-cli-framework/1.0"})
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))

        results = []
        # Abstract
        if data.get("AbstractText"):
            results.append(f"Summary: {data['AbstractText']}")

        # Related topics
        for topic in data.get("RelatedTopics", [])[:max_results]:
            if isinstance(topic, dict) and topic.get("Text"):
                result_text = topic["Text"]
                if topic.get("FirstURL"):
                    result_text += f"\n  URL: {topic['FirstURL']}"
                results.append(result_text)

        if not results:
            return f"No results found for '{query}'"

        return "\n\n".join(results)
    except urllib.error.URLError as e:
        return f"Error searching web: {e}"
    except Exception as e:
        return f"Error: {e}"


WEB_SEARCH_SCHEMA = {
    "name": "web_search",
    "function": web_search,
    "description": "Search the web for information using DuckDuckGo",
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query string",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results (default: 5)",
            },
        },
        "required": ["query"],
    },
}
