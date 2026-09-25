from django.core.management.base import BaseCommand
from core.models import Article
import json

def _fmt_article(a: Article) -> str:
    data = a.structured_content or {}
    out = []
    out.append(f"=== {a.topic} — {a.subtopic} (Article #{a.id}) ===")
    if "quick_summary" in data:
        out.append("\nQuick Summary:\n" + data["quick_summary"])
    facts = data.get("facts", [])
    if facts:
        out.append("\nFacts:")
        for f in facts:
            out.append(f"  {f.get('label', '?')}. {f.get('text', '')}  [sources: {f.get('sources', [])}]")
    args = data.get("arguments", [])
    if args:
        out.append("\nArguments:")
        for g in args:
            out.append(f"  {g.get('label', '?')}. {g.get('claim', '')}  (supports: {g.get('supports', [])}; sources: {g.get('sources', [])})")
    ops = data.get("opinions", [])
    if ops:
        out.append("\nOpinions:")
        for o in ops:
            out.append(f"  • {o.get('statement', '')}  (grounded on: {o.get('grounded_on', [])})")
    sources = data.get("sources", [])
    if sources:
        out.append("\nSource index:")
        for source in sources:
            out.append(f"  [{source.get('index', '?')}] {source.get('title', '')} — {source.get('url', '')}")
    return "\n".join(out)

class Command(BaseCommand):
    help = "Show one Article (structured) in human-readable text."

    def add_arguments(self, parser):
        parser.add_argument("--id", type=int, required=True)

    def handle(self, *args, **opts):
        a = Article.objects.get(id=opts["id"])
        print(_fmt_article(a))
