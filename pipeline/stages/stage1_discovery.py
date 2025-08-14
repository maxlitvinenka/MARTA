from typing import List, Dict
from django.db import transaction
from pipeline.utils.brave import search_news, BraveError
from pipeline.utils.text import normalize_text
from pipeline.utils.dedup import simhash_value, is_near_duplicate
from core.models import Source

def discover_sources(topic: str, max_hits: int = 40) -> List[Dict]:
    q = f'{topic} site:news'  # keep search space newsy; adjust later
    raw = search_news(q, count=max_hits)
    # Basic clean + prune obvious empties
    cleaned = []
    for r in raw:
        url = (r.get("url") or "").strip()
        title = normalize_text(r.get("title", ""))
        snippet = normalize_text(r.get("snippet", ""))
        if not url or (not title and not snippet):
            continue
        cleaned.append({"url": url, "title": title, "snippet": snippet})
    return cleaned

def simhash_dedup(items: List[Dict]) -> List[Dict]:
    # Layer 0: SimHash on title+snippet
    survivors: List[Dict] = []
    hashes = []
    for it in items:
        text = (it["title"] + " " + it["snippet"]).strip()
        h = simhash_value(text)
        dup = any(is_near_duplicate(h, h_prev, max_hamming=3) for h_prev in hashes)
        if not dup:
            hashes.append(h)
            survivors.append(it)
    return survivors

@transaction.atomic
def persist_sources(topic: str, items: List[Dict]) -> int:
    created = 0
    for it in items:
        url = it["url"]
        try:
            Source.objects.get_or_create(
                url=url,
                defaults={
                    "title": it.get("title", "")[:500],
                    "snippet": it.get("snippet", "")[:2000],
                    "lang_hint": "",
                    "content_hash": "",
                    "topic": topic, 
                },
            )
            created += 1
        except Exception:
            continue
    return created

def stage1_run(topic: str) -> dict:
    try:
        raw = discover_sources(topic, max_hits=50)
        deduped = simhash_dedup(raw)
        n = persist_sources(topic, deduped)
        preview = deduped[:5]
        return {
            "ok": True,
            "found": len(raw),
            "after_dedup": len(deduped),
            "persisted": n,
            "preview": [{"title": p["title"], "url": p["url"]} for p in preview],
        }
    except BraveError as e:
        return {"ok": False, "error": f"Brave: {e}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
