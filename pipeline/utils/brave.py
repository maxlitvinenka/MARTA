import os
import httpx

BRAVE_KEY = os.getenv("BRAVE_API_KEY", "").strip()

class BraveError(RuntimeError): ...

def _headers():
    # Some accounts use Brave-API-Key, older docs used X-Subscription-Token.
    # We’ll send both; server will accept the right one.
    if not BRAVE_KEY:
        raise BraveError("Missing BRAVE_API_KEY")
    return {
        "Brave-API-Key": BRAVE_KEY,
        "X-Subscription-Token": BRAVE_KEY,
        "Accept": "application/json",
        "User-Agent": "marta/0.1",
    }

def search_news(query: str, count: int = 30, timeout=15.0):
    url_candidates = [
        "https://api.search.brave.com/res/v1/news/search",
        "https://api.search.brave.com/res/v1/web/search",  # fallback
    ]
    last_err = None
    for url in url_candidates:
        try:
            params = {"q": query, "count": count}
            with httpx.Client(timeout=timeout) as client:
                r = client.get(url, headers=_headers(), params=params)
                if r.status_code == 401:
                    raise BraveError("Unauthorized (check BRAVE_API_KEY)")
                if r.status_code >= 400:
                    last_err = BraveError(f"{url} -> {r.status_code} {r.text[:200]}")
                    continue
                data = r.json()
                # Normalize possible shapes
                # news: {"results":[{"title","url","description",...},...]}
                # web:  {"web":{"results":[...]}}
                results = []
                if "results" in data and isinstance(data["results"], list):
                    results = data["results"]
                elif "web" in data and "results" in data["web"]:
                    results = data["web"]["results"]
                else:
                    # Some responses use "items"
                    results = data.get("items", [])
                return [
                    {
                        "title": item.get("title") or item.get("name") or "",
                        "url": item.get("url") or item.get("link") or "",
                        "snippet": item.get("description") or item.get("snippet") or "",
                    }
                    for item in results if isinstance(item, dict)
                ]
        except Exception as e:
            last_err = e
            continue
    raise BraveError(str(last_err) if last_err else "No results")
