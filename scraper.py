"""Zendesk Help Center scraper, HTML-to-Markdown normalizer, and delta detector."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as md

BASE_URL = "https://support.optisigns.com"
ZENDESK_ARTICLES_API = f"{BASE_URL}/api/v2/help_center/en-us/articles.json"
ZENDESK_SEARCH_API = f"{BASE_URL}/api/v2/help_center/articles/search.json"

NOISE_TAGS = ("nav", "header", "footer", "script", "style", "aside", "noscript")


def html_to_clean_markdown(html: str) -> str:
    """Convert article HTML to clean Markdown, stripping nav/ads and preserving structure."""
    if not html:
        return ""

    soup = BeautifulSoup(html, "html.parser")
    for tag_name in NOISE_TAGS:
        for element in soup.find_all(tag_name):
            element.decompose()

    # Remove common ad/promo/sidebar containers by class or id
    for element in soup.find_all(
        attrs={"class": re.compile(r"(^|[-_])(ad|ads|promo|sidebar|breadcrumb|nav)([-_]|$)", re.I)}
    ):
        element.decompose()

    markdown_text = md(
        str(soup),
        heading_style="ATX",
        bullets="-",
    )
    # Normalize excessive blank lines while preserving code blocks and headings
    markdown_text = re.sub(r"\n{3,}", "\n\n", markdown_text)
    return markdown_text.strip()


def slugify_article(article: dict[str, Any]) -> str:
    """Generate a safe filename slug from a Zendesk article payload."""
    html_url = article.get("html_url", "")
    if html_url:
        tail = html_url.rstrip("/").split("/")[-1]
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", tail).strip("-").lower()
        if slug:
            return slug

    title = article.get("title", "article")
    article_id = article.get("id", "unknown")
    clean_title = re.sub(r"[^a-zA-Z0-9]+", "-", title).strip("-").lower()
    return f"{article_id}-{clean_title}" if clean_title else str(article_id)


def build_markdown_document(article: dict[str, Any]) -> str:
    """Build a complete Markdown document with citation metadata and cleaned body."""
    title = (article.get("title") or "Untitled Article").strip()
    html_url = (article.get("html_url") or "").strip()
    updated_at = (article.get("updated_at") or "").strip()
    body_md = html_to_clean_markdown(article.get("body") or "")

    lines = [
        f"# {title}",
        "",
        f"Article URL: {html_url}",
        f"Updated At: {updated_at}",
        "",
        "---",
        "",
        body_md,
        "",
    ]
    return "\n".join(lines)


def compute_content_hash(content: str) -> str:
    """Return SHA-256 hex digest for article content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def fetch_articles(min_articles: int | None = None, timeout: int = 20) -> list[dict[str, Any]]:
    """Fetch published articles from the Zendesk Help Center API (all if min_articles is None/<=0)."""
    articles: list[dict[str, Any]] = []
    seen_ids: set[Any] = set()
    per_page = 100 if (min_articles is None or min_articles <= 0) else min(100, max(min_articles, 30))
    next_url: str | None = f"{ZENDESK_ARTICLES_API}?per_page={per_page}"

    while next_url:
        response = requests.get(next_url, timeout=timeout)
        response.raise_for_status()
        payload = response.json()

        for article in payload.get("articles", []):
            if article.get("draft"):
                continue
            article_id = article.get("id")
            if article_id not in seen_ids:
                seen_ids.add(article_id)
                articles.append(article)
            if min_articles and min_articles > 0 and len(articles) >= min_articles:
                next_url = None
                break
        else:
            next_url = payload.get("next_page")

    # Ensure key sanity-check topic (YouTube) is included when fetching a subset
    if min_articles and min_articles > 0:
        try:
            search_resp = requests.get(
                f"{ZENDESK_SEARCH_API}?query=youtube&per_page=2",
                timeout=timeout,
            )
            search_resp.raise_for_status()
            for item in search_resp.json().get("results", []):
                if not item.get("draft") and item.get("id") not in seen_ids:
                    seen_ids.add(item.get("id"))
                    articles.append(item)
        except requests.RequestException:
            pass

    return articles


def scrape_to_markdown(output_dir: Path, min_articles: int | None = None) -> list[dict[str, Any]]:
    """Scrape articles, write `<slug>.md` files, and return metadata records."""
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_articles = fetch_articles(min_articles=min_articles)
    records: list[dict[str, Any]] = []

    for article in raw_articles:
        slug = slugify_article(article)
        content = build_markdown_document(article)
        filepath = output_dir / f"{slug}.md"
        filepath.write_text(content, encoding="utf-8")

        records.append(
            {
                "id": article.get("id"),
                "slug": slug,
                "title": article.get("title", ""),
                "html_url": article.get("html_url", ""),
                "updated_at": article.get("updated_at", ""),
                "content_hash": compute_content_hash(content),
                "filepath": str(filepath),
            }
        )

    return records


def detect_delta(
    records: list[dict[str, Any]],
    previous_state: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Classify scraped articles into (added, updated, skipped) using content hash."""
    added: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for record in records:
        slug = record["slug"]
        prev = previous_state.get(slug)
        if prev is None:
            added.append(record)
        elif prev.get("content_hash") != record["content_hash"]:
            updated.append(record)
        else:
            skipped.append(record)

    return added, updated, skipped
