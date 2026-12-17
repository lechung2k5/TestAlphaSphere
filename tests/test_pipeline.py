"""Unit tests for HTML-to-Markdown normalization and delta detection."""

from scraper import (
    build_markdown_document,
    compute_content_hash,
    detect_delta,
    html_to_clean_markdown,
    slugify_article,
)
from uploader import estimate_chunk_count


def test_html_to_clean_markdown_preserves_structure_and_strips_noise() -> None:
    raw_html = """
    <nav><a href="/home">Home</a></nav>
    <div class="ad-banner">Buy now!</div>
    <aside class="sidebar">Related links</aside>
    <h1>How to Add a YouTube Video</h1>
    <p>Follow the steps below or see <a href="/hc/en-us/articles/123">this guide</a>.</p>
    <h2>Configuration</h2>
    <pre><code>optisigns.addVideo("abc123")</code></pre>
    <footer>Copyright OptiSigns</footer>
    <script>console.log("tracking")</script>
    """
    result = html_to_clean_markdown(raw_html)

    assert "# How to Add a YouTube Video" in result
    assert "## Configuration" in result
    assert "[this guide](/hc/en-us/articles/123)" in result
    assert 'optisigns.addVideo("abc123")' in result
    assert "Home" not in result
    assert "Buy now!" not in result
    assert "Related links" not in result
    assert "Copyright OptiSigns" not in result
    assert "tracking" not in result


def test_build_markdown_document_includes_citation_metadata() -> None:
    article = {
        "id": 999,
        "title": "How do I add a YouTube video?",
        "html_url": "https://support.optisigns.com/hc/en-us/articles/999-youtube",
        "updated_at": "2026-01-10T12:00:00Z",
        "body": "<p>Paste the YouTube URL in the app.</p>",
    }
    doc = build_markdown_document(article)

    assert "# How do I add a YouTube video?" in doc
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/999-youtube" in doc
    assert "Updated At: 2026-01-10T12:00:00Z" in doc
    assert "Paste the YouTube URL in the app." in doc
    assert slugify_article(article) == "999-youtube"


def test_detect_delta_classifies_added_updated_and_skipped() -> None:
    hash_a = compute_content_hash("content A")
    hash_b_old = compute_content_hash("content B v1")
    hash_b_new = compute_content_hash("content B v2")
    hash_c = compute_content_hash("content C")

    previous_state = {
        "article-a": {"content_hash": hash_a},
        "article-b": {"content_hash": hash_b_old},
    }
    current_records = [
        {"slug": "article-a", "content_hash": hash_a},
        {"slug": "article-b", "content_hash": hash_b_new},
        {"slug": "article-c", "content_hash": hash_c},
    ]

    added, updated, skipped = detect_delta(current_records, previous_state)

    assert [r["slug"] for r in added] == ["article-c"]
    assert [r["slug"] for r in updated] == ["article-b"]
    assert [r["slug"] for r in skipped] == ["article-a"]


def test_estimate_chunk_count() -> None:
    assert estimate_chunk_count("") == 0
    assert estimate_chunk_count("short text") == 1
    long_text = "word " * 1600  # ~8000 chars -> ~2000 tokens
    assert estimate_chunk_count(long_text, max_tokens=500, overlap_tokens=100) > 1
