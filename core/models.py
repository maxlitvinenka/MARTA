from django.db import models
from pgvector.django import VectorField
from django.contrib.postgres.fields import ArrayField
from django.utils import timezone

class Source(models.Model):
    url = models.URLField(unique=True)
    title = models.CharField(max_length=500, blank=True)
    snippet = models.TextField(blank=True)
    lang_hint = models.CharField(max_length=10, blank=True)
    content_hash = models.CharField(max_length=64, db_index=True)
    fetched_at = models.DateTimeField(auto_now_add=True)
    topic = models.CharField(max_length=200, db_index=True, default="")
    subtopic = models.CharField(max_length=200, blank=True, default="")
    relevance = models.FloatField(default=0.0)
    bias_label = models.CharField(max_length=32, blank=True, default="")
    confidence = models.FloatField(default=0.0)
    original_language = models.CharField(max_length=10, blank=True, default="")
    is_translated = models.BooleanField(default=False)
    trans_title = models.TextField(blank=True, default="")
    trans_snippet = models.TextField(blank=True, default="")

class Article(models.Model):
    topic = models.CharField(max_length=200, db_index=True)
    subtopic = models.CharField(max_length=200, blank=True)
    tone = models.CharField(max_length=50, default="neutral")
    structured_content = models.JSONField(default=dict, blank=True)
    is_translated = models.BooleanField(default=False)
    original_language = models.CharField(max_length=10, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

from django.db import models
from django.utils import timezone

class Embedding(models.Model):
    REF_SOURCE = "source"
    REF_ARTICLE = "article"
    REF_CHOICES = [
        (REF_SOURCE, "source"),
        (REF_ARTICLE, "article"),
    ]

    ref_type = models.CharField(max_length=16, choices=REF_CHOICES)
    ref_id = models.IntegerField(db_index=True)
    content_hash = models.CharField(max_length=64, db_index=True, blank=True, default="")
    # We'll migrate this to pgvector later via RunSQL
    vector = models.BinaryField()

    class Meta:
        indexes = [
            models.Index(fields=["ref_type", "ref_id"]),
            models.Index(fields=["content_hash"]),
        ]  # <-- make sure this bracket AND commas exist

class TruthVector(models.Model):
    topic = models.CharField(max_length=200, db_index=True)
    subtopic = models.CharField(max_length=200, blank=True, default="", db_index=True)
    # Will be altered to vector(768) in a migration
    vector = models.BinaryField()
    n_articles = models.IntegerField(default=0)
    confidence = models.FloatField(default=0.0)
    mu = models.FloatField(default=0.0)
    sigma = models.FloatField(default=0.0)
    tau_threshold = models.FloatField(default=0.0)
    variance_stats = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("topic", "subtopic")]

class JobRun(models.Model):
    user_id = models.CharField(max_length=64, blank=True, default="")
    topic = models.CharField(max_length=200, db_index=True)
    tone = models.CharField(max_length=32, default="neutral")
    status = models.CharField(max_length=32, default="started")
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    costs = models.JSONField(default=dict, blank=True)
    logs = models.JSONField(default=dict, blank=True)
