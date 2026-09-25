from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from core.models import Article, Source
from pipeline.stages.stage2_filter_tag import stage2_run
from pipeline.stages.stage4_summarize import stage4_run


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
