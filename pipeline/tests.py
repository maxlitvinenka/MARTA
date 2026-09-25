from io import StringIO
import json
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from core.models import Article, Source
from pipeline.stages.stage2_filter_tag import stage2_run
from pipeline.stages.stage4_summarize import stage4_run
from pipeline.management.commands.show_article import _fmt_article
from pipeline.utils.brave import search_news
from pipeline.utils.translate import translate_to_en


class PipelineSelectionTests(TestCase):
    @patch("pipeline.stages.stage2_filter_tag._load_prompt", return_value="test prompt")
    @patch("pipeline.stages.stage2_filter_tag._call_gpt")
    @patch("pipeline.stages.stage4_summarize._call_llm")
    def test_only_highest_scored_survivors_are_summarized(self, summarize, label, _prompt):
        sources = [
            Source.objects.create(url=f"https://example.org/{i}", title=f"Story {i}", topic="transit")
            for i in range(4)
        ]
        label.return_value = [
            {"relevance": rel, "confidence": 0.9, "bias_label": "NEUTRAL", "subtopic": "Transit policy"}
            for rel in (0.65, 0.8, 0.95, 0.7)
        ]
        summarize.return_value = {
            "quick_summary": "A test summary.",
            "facts": [{"label": "A", "text": "A test fact.", "sources": [1]}],
            "arguments": [],
            "opinions": [],
        }

        result = stage2_run("transit", batch_size=10, target_min_subtopics=1,
                            target_max_subtopics=1, max_per_subtopic=2)
        self.assertEqual(result["survivors"], 2)
        selected = set(Source.objects.exclude(subtopic="").values_list("id", flat=True))
        self.assertEqual(selected, {sources[1].id, sources[2].id})

        result = stage4_run("transit", max_per_subtopic=2, refine=False)
        self.assertEqual(result["created"], 1)
        article = Article.objects.get()
        self.assertEqual([s["source_id"] for s in article.structured_content["sources"]],
                         [sources[2].id, sources[1].id])
        self.assertEqual(article.structured_content["sources"][0]["url"], sources[2].url)


class PipelineCommandTests(TestCase):
    @patch("pipeline.management.commands.run_topic.stage1_run", return_value={"ok": True})
    @patch("pipeline.management.commands.run_topic.stage2_run", return_value={"ok": True})
    @patch("pipeline.management.commands.run_topic.stage3_run", return_value={"ok": True})
    @patch("pipeline.management.commands.run_topic.stage4_run", return_value={"ok": True})
    def test_cli_passes_thresholds_and_refinement_flag(self, stage4, _stage3, _stage2, _stage1):
        call_command("run_topic", topic="transit", rel=0.75, conf=0.8,
                     no_refine=True, stdout=StringIO())
        stage4.assert_called_once_with("transit", max_per_subtopic=4,
                                       relevance_min=0.75, confidence_min=0.8, refine=False)

    @patch("pipeline.stages.stage1_discovery.search_news")
    @patch("pipeline.stages.stage2_filter_tag._call_gpt")
    @patch("pipeline.stages.stage3_translate.detect_lang")
    @patch("pipeline.stages.stage3_translate.translate_to_en")
    @patch("pipeline.stages.stage4_summarize._call_llm")
    @patch("pipeline.stages.stage4_summarize.refine_ao")
    def test_complete_command_saves_source_linked_briefs(
        self, refine, summarize, translate, detect, label, search
    ):
        search.return_value = [
            {"url": f"https://example.org/{i}", "title": title, "snippet": snippet}
            for i, (title, snippet) in enumerate([
                ("Avances en transporte", "La ciudad anuncia nuevas rutas de autobús."),
                ("Bus network expands", "A regional agency adds service to the east side."),
                ("Transit funding vote", "The council approves a new funding measure."),
                ("Budget plan released", "Officials publish a five-year capital plan."),
            ])
        ]
        label.return_value = [
            {"relevance": 0.9, "confidence": 0.9, "bias_label": "NEUTRAL", "subtopic": subtopic}
            for subtopic in ("Network expansion", "Network expansion", "Funding", "Funding")
        ]
        detect.side_effect = lambda text: "es" if "avances" in text else "en"
        translate.return_value = ("Transport advances", "The city announces new bus routes.")
        summarize.side_effect = lambda topic, subtopic, items, prompt: {
            "quick_summary": f"A brief on {subtopic}.",
            "facts": [{"label": "A", "text": items[0]["snippet"], "sources": [1]}],
            "arguments": [],
            "opinions": [],
        }
        refine.side_effect = lambda **kwargs: kwargs["data"]

        output = StringIO()
        call_command("run_topic", topic="transport", stdout=output)
        report = json.loads(output.getvalue())

        self.assertEqual(report["stage1"]["persisted"], 4)
        self.assertEqual(report["stage3"]["translated"], 1)
        self.assertEqual(report["stage4"]["created"], 2)
        self.assertEqual(Article.objects.count(), 2)
        self.assertEqual(refine.call_count, 2)
        for article in Article.objects.all():
            self.assertEqual(len(article.structured_content["sources"]), 2)
            self.assertIn("https://example.org/", _fmt_article(article))


class BraveAdapterTests(TestCase):
    @patch("pipeline.utils.brave.BRAVE_KEY", "test-key")
    @patch("pipeline.utils.brave.httpx.Client")
    def test_news_response_is_normalized(self, client_class):
        client = client_class.return_value.__enter__.return_value
        client.get.return_value.status_code = 200
        client.get.return_value.json.return_value = {
            "results": [{"title": "A headline", "url": "https://example.org/story",
                         "description": "A search snippet"}]
        }

        results = search_news("transport", count=5)

        self.assertEqual(results, [{"title": "A headline", "url": "https://example.org/story",
                                    "snippet": "A search snippet"}])
        self.assertEqual(client.get.call_args.kwargs["headers"]["X-Subscription-Token"], "test-key")


class TranslationAdapterTests(TestCase):
    @patch("pipeline.utils.translate.ANTHROPIC_API_KEY", "test-key")
    @patch("pipeline.utils.translate.ANTHROPIC_MODEL", "claude-sonnet-4-6")
    @patch("anthropic.Anthropic")
    def test_anthropic_translation_uses_supported_model(self, client_class):
        client_class.return_value.messages.create.return_value.content[0].text = (
            "English title\n\nEnglish snippet"
        )

        result = translate_to_en("Título", "Resumen")

        self.assertEqual(result, ("English title", "English snippet"))
        self.assertEqual(client_class.return_value.messages.create.call_args.kwargs["model"],
                         "claude-sonnet-4-6")
