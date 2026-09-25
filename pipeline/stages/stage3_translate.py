from django.db import transaction
from core.models import Source
from pipeline.utils.lang import detect_lang
from pipeline.utils.translate import translate_to_en

@transaction.atomic
def stage3_run(topic: str) -> dict:
    qs = Source.objects.filter(topic=topic).exclude(subtopic="")
    items = list(qs.values("id","title","snippet","original_language","is_translated","trans_title","trans_snippet"))
    if not items:
        return {"ok": False, "error": f"No sources for topic='{topic}'"}
    scanned = 0; translated = 0
    for row in items:
        sid = row["id"]; title = row["title"] or ""; snippet = row["snippet"] or ""
        if row.get("is_translated"):
            scanned += 1; continue
        lang = detect_lang(f"{title}. {snippet}") or "en"
        if lang != "en":
            en_title, en_snippet = translate_to_en(title, snippet)
            Source.objects.filter(id=sid).update(
                original_language=lang, is_translated=True,
                trans_title=en_title[:2000], trans_snippet=en_snippet[:8000]
            )
            translated += 1
        else:
            Source.objects.filter(id=sid).update(original_language="en")
        scanned += 1
    return {"ok": True, "scanned": scanned, "translated": translated}
