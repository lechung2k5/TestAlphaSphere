"""Daily sync entrypoint: re-scrape articles, detect delta, upload to Gemini, and exit 0."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from scraper import detect_delta, scrape_to_markdown
from uploader import create_client, get_or_create_store, upload_delta_articles

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ARTICLES_DIR = Path(os.getenv("ARTICLES_DIR", "articles"))
STATE_FILE = Path(os.getenv("STATE_FILE", "state.json"))
MIN_ARTICLES = int(os.getenv("MIN_ARTICLES", "30"))


def load_state(state_path: Path) -> dict[str, Any]:
    """Load persisted Gemini sync state from JSON, returning empty defaults if missing."""
    if not state_path.exists():
        return {"store_name": "", "articles": {}}
    raw = state_path.read_text(encoding="utf-8").strip()
    if not raw:
        return {"store_name": "", "articles": {}}
    data = json.loads(raw)
    store_name = data.get("store_name", "")
    if not store_name.startswith("fileSearchStores/"):
        return {"store_name": "", "articles": {}}
    return {
        "store_name": store_name,
        "articles": data.get("articles", {}),
    }


def save_state(
    state_path: Path,
    store_name: str,
    records: list[dict[str, Any]],
    previous_articles: dict[str, dict[str, Any]],
    new_doc_names: dict[str, str],
) -> None:
    """Persist updated article hashes and Gemini document names."""
    merged_articles: dict[str, dict[str, Any]] = {}
    for record in records:
        slug = record["slug"]
        doc_name = new_doc_names.get(slug) or previous_articles.get(slug, {}).get(
            "document_name", ""
        )
        merged_articles[slug] = {
            "id": record["id"],
            "title": record["title"],
            "html_url": record["html_url"],
            "updated_at": record["updated_at"],
            "content_hash": record["content_hash"],
            "document_name": doc_name,
        }

    state_path.write_text(
        json.dumps({"store_name": store_name, "articles": merged_articles}, indent=2),
        encoding="utf-8",
    )


def main() -> int:
    """Execute one full scrape -> delta-detect -> upload cycle and return exit code 0."""
    load_dotenv()

    state = load_state(STATE_FILE)
    previous_articles = state["articles"]

    logger.info("Scraping at least %d articles from support.optisigns.com...", MIN_ARTICLES)
    records = scrape_to_markdown(ARTICLES_DIR, min_articles=MIN_ARTICLES)

    added, updated, skipped = detect_delta(records, previous_articles)
    logger.info(
        "Delta summary -> added: %d, updated: %d, skipped: %d",
        len(added),
        len(updated),
        len(skipped),
    )

    client = create_client()
    store_name = get_or_create_store(client, store_name=state["store_name"])

    upload_result = {"files_uploaded": 0, "chunks_embedded": 0, "document_names": {}}
    if added or updated:
        upload_result = upload_delta_articles(
            client=client,
            store_name=store_name,
            added=added,
            updated=updated,
            previous_state=previous_articles,
        )
    else:
        logger.info("No new or updated articles detected; skipping upload.")

    save_state(
        state_path=STATE_FILE,
        store_name=store_name,
        records=records,
        previous_articles=previous_articles,
        new_doc_names=upload_result["document_names"],
    )

    logger.info(
        "Run complete | store=%s | added=%d | updated=%d | skipped=%d | files=%d | chunks=%d",
        store_name,
        len(added),
        len(updated),
        len(skipped),
        upload_result["files_uploaded"],
        upload_result["chunks_embedded"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
