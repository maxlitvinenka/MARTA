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
        # Label A, B, C...
        for i, f in enumerate(facts):
            label = chr(ord('A') + i)
            srcs = f.get("sources") or f.get("source_indexes") or []
            out.append(f"  {label}. {f.get('text', f)}  [sources: {srcs}]")
    args = data.get("arguments", [])
    if args:
        out.append("\nArguments:")
        for i, g in enumerate(args):
            label = chr(ord('A') + i)
            relies = g.get("relies_on") or g.get("facts") or []
            out.append(f"  {label}. {g.get('text', g)}  (grounds: {relies})")
    ops = data.get("opinions", [])
    if ops:
        out.append("\nOpinions:")
        for i, o in enumerate(ops):
            out.append(f"  • {o.get('text', o)}")
    return "\n".join(out)

class Command(BaseCommand):
    help = "Show one Article (structured) in human-readable text."

    def add_arguments(self, parser):
        parser.add_argument("--id", type=int, required=True)

    def handle(self, *args, **opts):
        a = Article.objects.get(id=opts["id"])
        print(_fmt_article(a))
