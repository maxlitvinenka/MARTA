from django.core.management.base import BaseCommand
from core.models import Article
from pipeline.management.commands.show_article import _fmt_article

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
            print("\n" + _fmt_article(a))
            print("\n" + "-"*72)
