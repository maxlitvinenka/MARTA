import os, json
from typing import List, Dict
from django.db import transaction
from core.models import Source, Article
from openai import OpenAI as OpenAIClient
from pipeline.stages.stage45_refine import refine_ao

def _load_prompt():
    here = os.path.dirname(__file__)
    path = os.path.abspath(os.path.join(here, "..", "prompts", "summary_v3.txt"))
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def _score(row):  # relevance * confidence
    try:
        return float(row.get("relevance", 0.0)) * float(row.get("confidence", 0.0))
    except Exception:
        return 0.0

def _pack_items(rows: List[Dict]) -> List[Dict]:
    packed = []
    for r in rows:
        title = (r.get("trans_title") or r.get("title") or "").strip()
        snippet = (r.get("trans_snippet") or r.get("snippet") or "").strip()
        packed.append({"title": title, "snippet": snippet})
    return packed

def _call_llm(topic: str, subtopic: str, items: List[Dict], prompt: str) -> Dict:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY")
    client = OpenAIClient(api_key=api_key)
    sys = "You are a precise editor generating structured summaries. Return strictly valid JSON."
    user = (
        f"TOPIC: {topic}\nSUBTOPIC: {subtopic}\nINSTRUCTIONS:\n{prompt}\n\n"
        f"ITEMS (1-based):\n{json.dumps(items, ensure_ascii=False)}"
    )
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": sys},
            {"role": "user", "content": user},
        ],
    )
    return json.loads(resp.choices[0].message.content)

@transaction.atomic
def stage4_run(topic: str, max_per_subtopic: int = 4, refine: bool = True,
               relevance_min: float = 0.6, confidence_min: float = 0.7) -> dict:
    qs = (
        Source.objects.filter(topic=topic, relevance__gte=relevance_min, confidence__gte=confidence_min)
        .exclude(subtopic="")
        .exclude(subtopic__iexact="other")
    )
    rows = list(
        qs.values(
            "id",
            "url",
            "title",
            "snippet",
            "trans_title",
            "trans_snippet",
            "relevance",
            "confidence",
            "subtopic",
        )
    )
    if not rows:
        return {"ok": False, "error": f"No labeled sources for topic='{topic}'"}

    # group by subtopic
    subtopics: Dict[str, List[Dict]] = {}
    for r in rows:
        sub = (r["subtopic"] or "").strip() or "Unlabeled"
        subtopics.setdefault(sub, []).append(r)

    created = 0
    outputs = []
    prompt = _load_prompt()

    for sub, items in subtopics.items():
        topk = sorted(items, key=_score, reverse=True)[:max_per_subtopic]
        packed = _pack_items(topk)
        try:
            # Stage 4: initial structured summary
            data = _call_llm(topic, sub, packed, prompt)

            # Stage 4.5: refine ONLY arguments/opinions (facts untouched)
            if refine:
                data = refine_ao(
                    topic=topic,
                    subtopic=sub,
                    items_json=packed,
                    data=data,
                    model="gpt-4o-mini",
                    temperature=0.0,
                )

        except Exception as e:
            outputs.append({"subtopic": sub, "error": str(e)})
            continue

        data["sources"] = [
            {
                "index": index,
                "source_id": row["id"],
                "title": row.get("title", ""),
                "url": row["url"],
            }
            for index, row in enumerate(topk, start=1)
        ]
        art = Article.objects.create(
            topic=topic,
            subtopic=sub,
            tone="neutral",
            structured_content=data,
            is_translated=any((r.get("trans_title") or r.get("trans_snippet")) for r in topk),
            original_language="",
        )
        created += 1
        outputs.append(
            {"subtopic": sub, "article_id": art.id, "used_sources": [r["id"] for r in topk]}
        )

    return {"ok": True, "created": created, "subtopics": outputs}
