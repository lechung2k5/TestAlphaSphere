"""Programmatic Google Gemini File Search Store uploader and assistant helper."""

from __future__ import annotations

import logging
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

DEFAULT_STORE_DISPLAY_NAME = "support-kb-store"
CHUNK_MAX_TOKENS = 500
CHUNK_OVERLAP_TOKENS = 100


def get_api_key() -> str:
    """Load Gemini API key from environment variables without hard-coding secrets."""
    api_key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or ""
    ).strip()
    if not api_key:
        raise RuntimeError(
            "Missing API key. Set GEMINI_API_KEY or API_KEY in environment / .env."
        )
    return api_key


def create_client() -> genai.Client:
    """Instantiate a Google GenAI client using environment credentials."""
    return genai.Client(api_key=get_api_key())


def estimate_chunk_count(
    text: str,
    max_tokens: int = CHUNK_MAX_TOKENS,
    overlap_tokens: int = CHUNK_OVERLAP_TOKENS,
) -> int:
    """Estimate number of chunks generated for a document (~4 chars/token)."""
    if not text.strip():
        return 0
    approx_tokens = max(1, len(text) // 4)
    if approx_tokens <= max_tokens:
        return 1
    step = max(1, max_tokens - overlap_tokens)
    return 1 + math.ceil((approx_tokens - max_tokens) / step)


def get_or_create_store(
    client: genai.Client,
    store_name: str | None = None,
    display_name: str = DEFAULT_STORE_DISPLAY_NAME,
) -> str:
    """Reuse an existing File Search Store if valid, or create a new one."""
    candidate = (store_name or os.getenv("GEMINI_FILE_SEARCH_STORE") or "").strip()
    if candidate.startswith("fileSearchStores/"):
        try:
            existing = client.file_search_stores.get(name=candidate)
            logger.info("Reusing File Search Store: %s", existing.name)
            return existing.name
        except Exception as exc:
            logger.warning("Could not reuse store %s (%s); creating a new one.", candidate, exc)

    store = client.file_search_stores.create(config={"display_name": display_name})
    logger.info("Created File Search Store: %s", store.name)
    return store.name


def _delete_document_if_exists(client: genai.Client, document_name: str | None) -> None:
    """Best-effort deletion of an outdated document before re-uploading."""
    if not document_name:
        return
    try:
        client.file_search_stores.documents.delete(
            name=document_name,
            config={"force": True},
        )
        logger.info("Deleted outdated document: %s", document_name)
    except Exception as exc:
        logger.warning("Failed to delete old document %s: %s", document_name, exc)


def _upload_single_article(
    client: genai.Client,
    store_name: str,
    kind: str,
    record: dict[str, Any],
    previous_state: dict[str, dict[str, Any]],
    poll_interval: float,
) -> tuple[str, str, int]:
    """Upload one article to the File Search Store and return (slug, doc_name, chunks)."""
    slug = record["slug"]
    filepath = Path(record["filepath"])

    if kind == "updated":
        old_doc = previous_state.get(slug, {}).get("document_name")
        _delete_document_if_exists(client, old_doc)

    content = filepath.read_text(encoding="utf-8")
    chunks = estimate_chunk_count(content)

    operation = client.file_search_stores.upload_to_file_search_store(
        file=str(filepath),
        file_search_store_name=store_name,
        config={
            "display_name": slug,
            "mime_type": "text/markdown",
            "chunking_config": {
                "white_space_config": {
                    "max_tokens_per_chunk": CHUNK_MAX_TOKENS,
                    "max_overlap_tokens": CHUNK_OVERLAP_TOKENS,
                }
            },
        },
    )

    while not operation.done:
        time.sleep(poll_interval)
        operation = client.operations.get(operation)

    if getattr(operation, "error", None):
        raise RuntimeError(f"Upload failed for {slug}: {operation.error}")

    doc_name = ""
    if getattr(operation, "response", None):
        doc_name = getattr(operation.response, "document_name", "") or ""
    logger.info("Uploaded [%s] %s (%d chunks)", kind, filepath.name, chunks)
    return slug, doc_name, chunks


def upload_delta_articles(
    client: genai.Client,
    store_name: str,
    added: list[dict[str, Any]],
    updated: list[dict[str, Any]],
    previous_state: dict[str, dict[str, Any]],
    poll_interval: float = 2.0,
    max_workers: int = 8,
) -> dict[str, Any]:
    """Upload added and updated Markdown files to the Gemini File Search Store concurrently."""
    to_upload = [("added", item) for item in added] + [("updated", item) for item in updated]
    uploaded_docs: dict[str, str] = {}
    total_chunks = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(
                _upload_single_article,
                client,
                store_name,
                kind,
                record,
                previous_state,
                poll_interval,
            )
            for kind, record in to_upload
        ]
        for future in as_completed(futures):
            slug, doc_name, chunks = future.result()
            uploaded_docs[slug] = doc_name
            total_chunks += chunks

    logger.info(
        "Embedding summary: %d files uploaded, %d chunks embedded into %s",
        len(to_upload),
        total_chunks,
        store_name,
    )
    return {
        "files_uploaded": len(to_upload),
        "chunks_embedded": total_chunks,
        "document_names": uploaded_docs,
    }


def ask_assistant(
    question: str,
    store_name: str,
    model: str = "gemini-2.5-flash",
) -> str:
    """Query Gemini with the File Search Store attached using the verbatim system prompt."""
    client = create_client()
    response = client.models.generate_content(
        model=model,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_name]
                    )
                )
            ],
        ),
    )
    return response.text or ""


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv

    load_dotenv()
    query = " ".join(sys.argv[1:]).strip() or "How do I add a YouTube video?"
    store = os.getenv("GEMINI_FILE_SEARCH_STORE", "fileSearchStores/supportkbstore-78jxt06ehfl1")
    print(f"Question: {query}\n")
    print(ask_assistant(query, store))
