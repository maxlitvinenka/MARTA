from typing import List, Dict
import os
import json
from openai import OpenAI
from django.db import transaction
from core.models import Source

# diversity & size targets
TARGET_MIN_SUBTOPICS = 4
TARGET_MAX_SUBTOPICS = 7
MAX_PER_SUBTOPIC     = 4   # spec: Stage 4 uses ≤4 per subtopic
MERGE_SIMILARITY     = 0.84  # was 0.86/0.82; keep slightly conservative
ASSIGN_MIN_SIM       = 0.62  # when reassigning singles to nearest big

def _chunk(lst: List[dict], n: int):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]

def _build_messages(topic: str, batch: list[dict], prompt_text: str, existing: list[str]):
    items = [
        {"id": s["id"], "title": s.get("title", ""), "snippet": s.get("snippet", "")}
        for s in batch
    ]
    existing_line = (
        f"Existing subtopics so far (reuse if possible): {existing}"
        if existing else "No existing subtopics yet."
    )
    system = "You are a careful, literal JSON labeler. Return only valid JSON."
    user = f"TOPIC: {topic}\n\n{existing_line}\n\nINSTRUCTIONS:\n{prompt_text}\n\nITEMS:\n{json.dumps(items, ensure_ascii=False)}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

def _call_gpt(messages):
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY")
    client = OpenAI(api_key=api_key)
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages,
        temperature=0,
        response_format={"type": "json_object"},
    )
    txt = resp.choices[0].message.content
    try:
        data = json.loads(txt)
        # Allow either {"items":[...]} or [...] shapes
        if isinstance(data, dict) and "items" in data:
            return data["items"]
        elif isinstance(data, list):
            return data
        else:
            return []
    except Exception:
        # Last-ditch parse
        return json.loads(txt)

def _load_prompt() -> str:
    here = os.path.dirname(__file__)
    prompt_path = os.path.abspath(os.path.join(here, "..", "prompts", "relevance_bias_subtopic_v2.txt"))
    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read()

@transaction.atomic
def stage2_run(
    topic: str,
    batch_size: int = 6,
    relevance_min: float = 0.60,
    confidence_min: float = 0.70,
    target_min_subtopics: int = TARGET_MIN_SUBTOPICS,
    target_max_subtopics: int = TARGET_MAX_SUBTOPICS,
    max_per_subtopic: int     = MAX_PER_SUBTOPIC,
    merge_similarity: float   = MERGE_SIMILARITY,
    assign_min_sim: float     = ASSIGN_MIN_SIM,
) -> dict:
    qs = Source.objects.filter(topic=topic)
    items = list(qs.values("id", "title", "snippet", "relevance", "confidence"))
    if not items:
        return {"ok": False, "error": f"No sources for topic='{topic}'"}

    prompt_text = _load_prompt()
    kept: list[int] = []
    label_members: dict[str, list[int]] = {}
    existing_labels: list[str] = []
    relevance_by_id: dict[int, float] = {}
    score_by_id: dict[int, float] = {}

    total_batches = (len(items) + batch_size - 1) // batch_size
    for i, batch in enumerate(_chunk(items, batch_size), start=1):
        print(f"[stage2] labeling batch {i} of {total_batches}…")
        msgs = _build_messages(topic, batch, prompt_text, existing_labels)
        labels = _call_gpt(msgs)
        if not isinstance(labels, list) or len(labels) != len(batch) or not all(isinstance(lab, dict) for lab in labels):
            raise ValueError(f"Stage 2 returned invalid labels for batch {i}")

        for src, lab in zip(batch, labels):
            rel = float(lab.get("relevance", 0.0))
            conf = float(lab.get("confidence", 0.0))
            relevance_by_id[src["id"]] = rel
            score_by_id[src["id"]] = rel * conf
            bias = (lab.get("bias_label") or "").strip().upper()
            sub  = (lab.get("subtopic") or "").strip()

            # guard: forbid "Other"
            if sub.lower() == "other":
                sub = ""

            if rel >= relevance_min and conf >= confidence_min and bias != "IRRELEVANT":
                # snap to an existing label if very similar, to build fatter clusters
                if existing_labels:
                    best, score = _closest(sub, existing_labels)
                    if best and score >= merge_similarity:
                        sub = best

                if not sub:
                    # if no decent fit, allow a few new labels, else fall back to closest decent fit
                    if len(existing_labels) < target_max_subtopics:
                        # create a new one
                        sub = lab.get("subtopic", "Cluster").strip() or "Cluster"
                    else:
                        best, score = _closest("misc", existing_labels)  # force reuse
                        sub = best or existing_labels[0]

                label_members.setdefault(sub, []).append(src["id"])
                kept.append(src["id"])
                if sub not in existing_labels:
                    existing_labels.append(sub)

            Source.objects.filter(id=src["id"]).update(
                relevance=rel, confidence=conf, bias_label=bias, subtopic=sub
            )

    # --- merge very-similar labels but preserve diversity targets ---
    labels = list(label_members.keys())
    merged = True
    while merged:
        merged = False
        labels = list(label_members.keys())
        for i, a in enumerate(labels):
            for b in labels[i+1:]:
                _, score = _closest(a, [b])
                if score >= merge_similarity and len(label_members) > target_min_subtopics:
                    # merge smaller into larger
                    big, small = (a, b) if len(label_members[a]) >= len(label_members[b]) else (b, a)
                    if small in label_members:
                        label_members[big].extend(label_members[small])
                        del label_members[small]
                        merged = True
                        break
            if merged:
                break

    # --- ensure min cluster size (2+) and reassign singles intelligently ---
    def avg_rel(ids: list[int]) -> float:
        vals = [relevance_by_id.get(_id, 0.0) for _id in ids]
        return sum(vals)/len(vals) if vals else 0.0

    # identify big labels
    big = {L: ids for L, ids in label_members.items() if len(ids) >= 2}
    singles = {L: ids for L, ids in label_members.items() if len(ids) == 1}

    # try to push singles into nearest big label
    for L, ids in list(singles.items()):
        best, score = _closest(L, list(big.keys()))
        if best and score >= assign_min_sim:
            big[best].extend(ids)
        else:
            # if we still need diversity (below target_min_subtopics), keep as its own only if we can pull 1 more later
            # otherwise drop it for now (will be covered by future runs/caching)
            pass
        del label_members[L]

    label_members = big

    # --- cap per-subtopic at max_per_subtopic, keep top by (relevance * confidence) ---
    # build id->(rel*conf) map
    score_map = score_by_id
    for L, ids in list(label_members.items()):
        if len(ids) > max_per_subtopic:
            ids_sorted = sorted(ids, key=lambda _id: score_map.get(_id, 0.0), reverse=True)
            keep = ids_sorted[:max_per_subtopic]
            label_members[L] = keep

    # --- trim total survivors to (target_max_subtopics * max_per_subtopic) keeping best clusters by avg relevance ---
    clusters_sorted = sorted(label_members.items(), key=lambda kv: avg_rel(kv[1]), reverse=True)
    max_total = target_max_subtopics * max_per_subtopic
    trimmed = {}
    total_kept = 0
    for L, ids in clusters_sorted:
        if total_kept + len(ids) <= max_total or len(trimmed) < target_min_subtopics:
            trimmed[L] = ids
            total_kept += len(ids)
        else:
            break
    label_members = trimmed

    # Only final survivors should be eligible for Stage 4.
    Source.objects.filter(topic=topic).update(subtopic="")
    for L, ids in label_members.items():
        Source.objects.filter(id__in=ids).update(subtopic=L)

    total = len(items)
    survivors = sum(len(v) for v in label_members.values())
    clusters_out = [{"name": k, "count": len(v)} for k, v in sorted(label_members.items(), key=lambda kv: -len(kv[1]))]

    return {
        "ok": True,
        "total": total,
        "survivors": survivors,
        "kept_ratio": round(survivors / max(total, 1), 3),
        "clusters": clusters_out[:8],
        "params": {
            "min_subtopics": target_min_subtopics,
            "max_subtopics": target_max_subtopics,
            "max_per_subtopic": max_per_subtopic
        }
    }

import re
import difflib

def _canon(s: str) -> str:
    s = (s or "").lower().strip()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s)
    # simple synonym smoothing
    s = s.replace("earnings report", "earnings").replace("results", "earnings")
    s = s.replace("market impact", "market impact")
    return s

def _closest(label: str, pool: list[str]) -> tuple[str, float] | tuple[None, float]:
    if not pool:
        return (None, 0.0)
    best = None
    best_score = 0.0
    for p in pool:
        score = difflib.SequenceMatcher(None, _canon(label), _canon(p)).ratio()
        if score > best_score:
            best, best_score = p, score
    return (best, best_score)
