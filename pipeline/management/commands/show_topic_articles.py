from django.core.management.base import BaseCommand
from core.models import Article

class Command(BaseCommand):
    help = "Show all subtopic articles for a topic."

    def add_arguments(self, parser):
        parser.add_argument("--topic", required=True)

    def handle(self, *args, **opts):
        qs = Article.objects.filter(topic=opts["topic"]).order_by("subtopic","id")
        if not qs.exists():
            print("No articles yet. Run the pipeline first.")
            return
        for a in qs:
            print(f"\n=== {a.topic} — {a.subtopic} (Article #{a.id}) ===")
            data = a.structured_content or {}
            if data.get("quick_summary"):
                print("\nQuick Summary:\n" + data["quick_summary"])
            if data.get("facts"):
                print("\nFacts:")
                for i, f in enumerate(data["facts"]):
                    label = chr(ord('A') + i)
                    srcs = f.get("sources") or f.get("source_indexes") or []
                    print(f"  {label}. {f.get('text', f)}  [sources: {srcs}]")
            if data.get("arguments"):
                print("\nArguments:")
                for i, g in enumerate(data["arguments"]):
                    relies = g.get("relies_on") or g.get("facts") or []
                    print(f"  • {g.get('text', g)}  (grounds: {relies})")
            if data.get("opinions"):
                print("\nOpinions:")
                for o in data["opinions"]:
                    print(f"  • {o.get('text', o)}")
            print("\n" + "-"*72)
