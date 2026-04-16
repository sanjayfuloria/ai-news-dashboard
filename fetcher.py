"""
fetcher.py — Fetches articles from all configured RSS feeds and web scrapers.
Saves raw article list to cache/raw_latest.json.
"""

import feedparser
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone
import json
import os
import time
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
RAW_CACHE = os.path.join(CACHE_DIR, "raw_latest.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

# ── RSS Sources ────────────────────────────────────────────────────────────────

RSS_SOURCES = [
    {"name": "HuggingFace Blog",          "url": "https://huggingface.co/blog/feed.xml",                          "category": "Open Source"},
    {"name": "The Decoder",               "url": "https://the-decoder.com/feed/",                                  "category": "Industry"},
    {"name": "VentureBeat AI",            "url": "https://venturebeat.com/category/ai/feed/",                      "category": "Industry"},
    {"name": "arXiv cs.AI",               "url": "http://rss.arxiv.org/rss/cs.AI",                                 "category": "Research"},
    {"name": "arXiv cs.CL",               "url": "http://rss.arxiv.org/rss/cs.CL",                                 "category": "Research"},
    {"name": "arXiv cs.LG",               "url": "http://rss.arxiv.org/rss/cs.LG",                                 "category": "Research"},
    {"name": "Hacker News AI",            "url": "https://hnrss.org/newest?q=LLM+language+model+AI&points=10",    "category": "Community"},
    {"name": "Reddit r/MachineLearning",  "url": "https://www.reddit.com/r/MachineLearning/.rss",                  "category": "Community"},
    {"name": "Reddit r/LocalLLaMA",       "url": "https://www.reddit.com/r/LocalLLaMA/.rss",                       "category": "Open Source"},
    {"name": "Import AI",                 "url": "https://jack-clark.net/feed/",                                   "category": "Research"},
    {"name": "The Batch",                 "url": "https://www.deeplearning.ai/the-batch/rss/",                     "category": "Community"},
    {"name": "Anthropic News",            "url": "https://www.anthropic.com/feed.xml",                             "category": "Industry"},
    {"name": "Google DeepMind Blog",      "url": "https://deepmind.google/blog/rss/",                              "category": "Research"},
]

# ── Scraped Sources (no RSS) ───────────────────────────────────────────────────

def scrape_openai_news():
    """Scrape OpenAI news page."""
    articles = []
    try:
        resp = requests.get("https://openai.com/news/", headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        # OpenAI news items are in anchor tags with a title and date
        for item in soup.select("a[href*='/blog/'], a[href*='/research/']")[:20]:
            title_el = item.find(["h2", "h3", "h4", "p"])
            title = title_el.get_text(strip=True) if title_el else item.get_text(strip=True)
            href = item.get("href", "")
            if not title or len(title) < 10:
                continue
            url = href if href.startswith("http") else f"https://openai.com{href}"
            articles.append({
                "title": title,
                "url": url,
                "source": "OpenAI Blog",
                "category": "Industry",
                "snippet": "",
                "published": datetime.now(timezone.utc).isoformat(),
            })
    except Exception as e:
        log.warning(f"OpenAI scrape failed: {e}")
    return articles


def scrape_anthropic_news():
    """Scrape Anthropic news page as fallback."""
    articles = []
    try:
        resp = requests.get("https://www.anthropic.com/news", headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for item in soup.select("a[href*='/news/']")[:20]:
            title_el = item.find(["h2", "h3", "h4"])
            title = title_el.get_text(strip=True) if title_el else item.get_text(strip=True)
            href = item.get("href", "")
            if not title or len(title) < 10 or "news" not in href:
                continue
            url = href if href.startswith("http") else f"https://www.anthropic.com{href}"
            articles.append({
                "title": title,
                "url": url,
                "source": "Anthropic News",
                "category": "Industry",
                "snippet": "",
                "published": datetime.now(timezone.utc).isoformat(),
            })
    except Exception as e:
        log.warning(f"Anthropic scrape failed: {e}")
    return articles


# ── RSS Fetch ──────────────────────────────────────────────────────────────────

def fetch_rss(source: dict) -> list[dict]:
    articles = []
    try:
        feed = feedparser.parse(source["url"])
        for entry in feed.entries[:15]:
            title = entry.get("title", "").strip()
            url = entry.get("link", "")
            snippet = ""
            if hasattr(entry, "summary"):
                snippet = BeautifulSoup(entry.summary, "html.parser").get_text(separator=" ", strip=True)[:400]
            elif hasattr(entry, "description"):
                snippet = BeautifulSoup(entry.description, "html.parser").get_text(separator=" ", strip=True)[:400]

            published = ""
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                try:
                    published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).isoformat()
                except Exception:
                    published = datetime.now(timezone.utc).isoformat()
            else:
                published = datetime.now(timezone.utc).isoformat()

            if title and url:
                articles.append({
                    "title": title,
                    "url": url,
                    "source": source["name"],
                    "category": source["category"],
                    "snippet": snippet,
                    "published": published,
                })
    except Exception as e:
        log.warning(f"RSS fetch failed for {source['name']}: {e}")
    return articles


# ── Main Fetch ─────────────────────────────────────────────────────────────────

def fetch_all() -> list[dict]:
    all_articles = []

    log.info("Fetching RSS sources...")
    for source in RSS_SOURCES:
        log.info(f"  → {source['name']}")
        articles = fetch_rss(source)
        log.info(f"    {len(articles)} articles")
        all_articles.extend(articles)
        time.sleep(0.3)  # polite delay

    log.info("Fetching scraped sources...")
    all_articles.extend(scrape_openai_news())
    all_articles.extend(scrape_anthropic_news())

    # Deduplicate by URL
    seen = set()
    deduped = []
    for a in all_articles:
        if a["url"] not in seen:
            seen.add(a["url"])
            deduped.append(a)

    log.info(f"Total unique articles fetched: {len(deduped)}")

    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(RAW_CACHE, "w") as f:
        json.dump({
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "articles": deduped,
        }, f, indent=2)

    return deduped


if __name__ == "__main__":
    articles = fetch_all()
    print(f"Fetched {len(articles)} articles → {RAW_CACHE}")
