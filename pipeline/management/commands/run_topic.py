from django.core.management.base import BaseCommand
import json
from pipeline.stages.stage1_discovery import stage1_run
from pipeline.stages.stage2_filter_tag import stage2_run
from pipeline.stages.stage3_translate import stage3_run
from pipeline.stages.stage4_summarize import stage4_run

class Command(BaseCommand):
    help = "Run the MARTA news-analysis pipeline (Stages 1–4.5)."

    def add_arguments(self, parser):
        parser.add_argument("--topic", required=True)
        # Stage 2 knobs
        parser.add_argument("--rel", type=float, default=0.60, help="min relevance (0..1)")
        parser.add_argument("--conf", type=float, default=0.70, help="min confidence (0..1)")
        parser.add_argument("--min-subtopics", type=int, default=4, help="target minimum subtopics")
        parser.add_argument("--max-subtopics", type=int, default=7, help="target maximum subtopics")
        parser.add_argument("--max-per-subtopic", type=int, default=4, help="cap per subtopic")
        parser.add_argument("--batch", type=int, default=6, help="LLM batch size for labeling")
        parser.add_argument("--no-refine", action="store_true", help="skip Stage 4.5 refinement")

    def handle(self, *args, **opts):
        topic = opts["topic"]

        s1 = stage1_run(topic)
        if not s1["ok"]:
            self.stdout.write(json.dumps({"stage1": s1}, indent=2))
            return
        s2 = stage2_run(
            topic=topic,
            batch_size=opts["batch"],
            relevance_min=opts["rel"],
            confidence_min=opts["conf"],
            target_min_subtopics=opts["min_subtopics"],
            target_max_subtopics=opts["max_subtopics"],
            max_per_subtopic=opts["max_per_subtopic"],
        )
        if not s2["ok"]:
            self.stdout.write(json.dumps({"stage1": s1, "stage2": s2}, indent=2))
            return
        s3 = stage3_run(topic)
        if not s3["ok"]:
            self.stdout.write(json.dumps({"stage1": s1, "stage2": s2, "stage3": s3}, indent=2))
            return
        s4 = stage4_run(
            topic,
            max_per_subtopic=opts["max_per_subtopic"],
            relevance_min=opts["rel"],
            confidence_min=opts["conf"],
            refine=not opts["no_refine"],
        )

        self.stdout.write(json.dumps(
            {"stage1": s1, "stage2": s2, "stage3": s3, "stage4": s4},
            indent=2
        ))
