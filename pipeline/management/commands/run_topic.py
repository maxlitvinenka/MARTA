from django.core.management.base import BaseCommand
import json
from pipeline.stages.stage1_discovery import stage1_run
from pipeline.stages.stage2_filter_tag import stage2_run
from pipeline.stages.stage3_translate import stage3_run
from pipeline.stages.stage4_summarize import stage4_run

class Command(BaseCommand):
    help = "Run ALMAX pipeline Stages 1–4 with tunable clustering."

    def add_arguments(self, parser):
        parser.add_argument("--topic", required=True)
        parser.add_argument("--tone", default="neutral")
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
        s2 = stage2_run(
            topic=topic,
            batch_size=opts["batch"],
            relevance_min=opts["rel"],
            confidence_min=opts["conf"],
            target_min_subtopics=opts["min_subtopics"],
            target_max_subtopics=opts["max_subtopics"],
            max_per_subtopic=opts["max_per_subtopic"],
        )
        s3 = stage3_run(topic)
        s4 = stage4_run(topic, max_per_subtopic=opts["max_per_subtopic"])

        self.stdout.write(json.dumps(
            {"stage1": s1, "stage2": s2, "stage3": s3, "stage4": s4},
            indent=2
        ))
