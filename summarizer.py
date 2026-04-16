"""
summarizer.py — Uses Claude to rank and summarize the top 15 articles.
Reads from cache/raw_latest.json, writes to cache/digest_latest.json.
"""

import anthropic
import json
import os
import logging
from datetime import datetime, timezone

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
RAW_CACHE = os.path.join(CACHE_DIR, "raw_latest.json")
DIGEST_CACHE = os.path.join(CACHE_DIR, "digest_latest.json")

MODEL = "claude-opus-4-6"
TOP_N = 15


def build_prompt(articles: list[dict]) -> str:
    lines = []
    for i, a in enumerate(articles):
        lines.append(
            f"[{i}] SOURCE: {a['source']} | TITLE: {a['title']} | "
            f"SNIPPET: {a.get('snippet', '')[:300]}"
        )
    article_list = "\n".join(lines)

    return f"""You are an AI research analyst. Below is a list of articles fetched from various AI news sources.

Your task:
1. Select the TOP {TOP_N} most relevant and significant articles about: AI, large language models (LLMs), open-source models, current research breakthroughs, and AI usage trends.
2. For each selected article, write a concise 2-3 sentence summary.
3. Assign each article to one of these categories: Research, Industry, Open Source, Community.
4. Assign a relevance score from 1-10.

Return ONLY a valid JSON array with exactly {TOP_N} items. Each item must have these fields:
- "index": the original article index number from the list
- "title": the article title
- "url": leave empty string (will be filled from original data)
- "source": the source name
- "category": one of Research / Industry / Open Source / Community
- "summary": your 2-3 sentence summary
- "score": relevance score 1-10
- "published": leave empty string (will be filled from original data)

ARTICLES:
{article_list}

Return only the JSON array, no other text."""


def summarize(articles: list[dict]) -> list[dict]:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set. Add it to your .env file.")

    client = anthropic.Anthropic(api_key=api_key)

    log.info(f"Sending {len(articles)} articles to Claude for ranking and summarization...")
    prompt = build_prompt(articles)

    message = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    digest = json.loads(raw)

    # Back-fill url and published from original articles
    index_map = {i: a for i, a in enumerate(articles)}
    for item in digest:
        orig = index_map.get(item.get("index", -1), {})
        item["url"] = orig.get("url", "")
        item["published"] = orig.get("published", "")

    # Sort by score descending
    digest.sort(key=lambda x: x.get("score", 0), reverse=True)

    return digest


def run():
    if not os.path.exists(RAW_CACHE):
        raise FileNotFoundError(f"Raw cache not found: {RAW_CACHE}. Run fetcher.py first.")

    with open(RAW_CACHE) as f:
        data = json.load(f)

    articles = data["articles"]
    log.info(f"Loaded {len(articles)} articles from cache.")

    digest = summarize(articles)

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "article_count": len(digest),
        "digest": digest,
    }

    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(DIGEST_CACHE, "w") as f:
        json.dump(result, f, indent=2)

    log.info(f"Digest saved → {DIGEST_CACHE}")
    return result


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
    run()
