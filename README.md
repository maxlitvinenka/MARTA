# M.A.R.T.A. — Modular Algorithm for Real-Time Thought Alignment

**Information technology system · Independent project · Summer 2025**

I built M.A.R.T.A. to turn fragmented news-search results into a consistent, reviewable information product. Given a topic, the system collects coverage, removes near-duplicates, assesses relevance, groups related reports, translates non-English material, and generates a brief for each subtopic. Each brief separates **reported facts**, **reasoned arguments**, and **explicit opinions**, with an index back to the source URLs.

The engineering problem is data integration as much as summarization: turn inconsistent external inputs into structured records while preserving enough provenance for a person to inspect the result. “Real-Time” refers to on-demand retrieval of current search results; M.A.R.T.A. is a command-line prototype, not a continuously running service.

## System at a glance

| Layer | Implementation |
| --- | --- |
| Input | Topic query and live Brave News Search results |
| Processing | Text normalization, SimHash deduplication, relevance and subtopic labeling, language detection, translation, summarization |
| Data model | PostgreSQL records for retrieved sources and structured subtopic briefs |
| Review surface | Django commands that show a brief's facts, arguments, opinions, and source URLs |

This project works from search-result **titles and snippets**, not full article text. Relevance, confidence, and bias labels are model judgments rather than verified ground truth.

## How it works

```text
Topic
  → Brave Search: discover titles, URLs, and snippets
  → normalize and near-deduplicate with SimHash
  → OpenAI: score relevance and confidence; label bias and subtopics
  → Lingua: detect language; Anthropic or OpenAI: translate when needed
  → OpenAI: produce JSON summaries by subtopic
  → OpenAI: refine arguments and opinions while preserving facts
  → PostgreSQL: store sources and structured articles
```

The output for each subtopic has a short summary plus separate `facts`, `arguments`, and `opinions` arrays. Facts cite the 1-based positions of the snippets supplied to the summarizer; each saved article includes an index that maps those positions back to source URLs. Arguments reference fact labels. The refinement pass validates the JSON shape and restores the original facts before saving its result.

## Engineering choices

- **Modular stages:** discovery, labeling, translation, summarization, and refinement can be inspected separately. Thresholds and subtopic limits are configurable from the command line.
- **Traceable output:** source IDs and URLs are stored with each brief so the numbered citations can be followed back to retrieved material.
- **Separated claim types:** the output schema keeps evidence, interpretation, and opinion distinct. The refinement step is constrained to arguments and opinions and preserves the original facts.
- **Persistent workflow:** PostgreSQL stores inputs and generated briefs; command output reports the counts and article IDs produced at each stage.

## Quick start

You need Python 3.10+, PostgreSQL with the `pgvector` extension available, a [Brave Search API](https://api.search.brave.com/) key, and an [OpenAI API](https://platform.openai.com/) key. Live searches and model calls can incur charges. Redis is only needed if you run the optional Channels layer; the management command does not use it.

```bash
git clone https://github.com/maxlitvinenka/Almax_marta.git
cd Almax_marta
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your API keys and a fresh `DJANGO_SECRET_KEY`. You can generate a key after installing the dependencies:

```bash
python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())'
```

Create a local database, enable `pgvector`, and run migrations:

```bash
createdb marta_dev
psql marta_dev -c 'CREATE EXTENSION IF NOT EXISTS vector;'
python manage.py migrate
```

If your database user, host, or database name differs, adjust `DATABASE_URL` in `.env`.

Run a topic and inspect the saved results:

```bash
python manage.py run_topic --topic "urban transportation"
python manage.py show_topic_articles --topic "urban transportation"
python manage.py show_article --id 1
```

`run_topic` prints a JSON report for each stage, including source counts and saved article IDs. Use `--help` to see the controls for relevance, confidence, subtopic counts, batch size, and `--no-refine`.

To run the local tests without making external API calls:

```bash
python manage.py test pipeline
```

## Repository map

| Path | Purpose |
| --- | --- |
| `pipeline/stages/` | Discovery, labeling, translation, summarization, and refinement |
| `pipeline/prompts/` | Versioned prompts for labeling and summaries |
| `pipeline/management/commands/` | Run and inspect the pipeline from the command line |
| `pipeline/utils/` | Brave Search client, language detection, translation, and deduplication |
| `core/models.py` | Stored sources, articles, and schema for planned embedding and job features |
| `mysite/` and `api/` | Django configuration and early API/Channels scaffolding |

## Current scope and limitations

- This is an exploratory prototype, not a production news service. It has no public API or user interface; the `api/` package and WebSocket route are scaffolding.
- Summaries use search snippets. Read the original articles before relying on a claim, especially when a snippet lacks context.
- Bias, relevance, and confidence scores are heuristic model outputs. They have not been benchmarked against a labeled evaluation set.
- The `Embedding`, `TruthVector`, and `JobRun` models reserve a schema for future work; the current command does not calculate embeddings or a truth score.
- Results depend on live search coverage and external models. Re-running a topic can yield different results and create additional `Article` rows.
- Sources are keyed by URL and currently belong to one topic. A URL discovered again under another topic stays associated with its first topic.

## Configuration and data

Configuration comes from `.env`, which is ignored by Git. Required variables are `DJANGO_SECRET_KEY`, `DATABASE_URL`, `BRAVE_API_KEY`, and `OPENAI_API_KEY`. Set `ANTHROPIC_API_KEY` only if you want to try Anthropic first for translation; OpenAI is the fallback. See `.env.example` for the full list.

Search-result metadata and generated summaries are stored in the configured PostgreSQL database. The repository includes no article corpus or API credentials.
