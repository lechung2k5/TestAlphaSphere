# OptiBot Mini-Clone

A lightweight customer-support knowledge pipeline that scrapes help-center articles into clean Markdown, embeds them programmatically into an AI Vector Store, and runs a daily delta-sync job via Docker.

## Setup

1. **Clone & install dependencies**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. **Configure environment variables**
   Copy `.env.sample` to `.env` and set your API key:
   ```bash
   cp .env.sample .env
   # Edit .env with your API_KEY and VECTOR_STORE_ID
   ```

## How to Run Locally

Run the full scrape → delta-detect → upload pipeline once:
```bash
python main.py
```

Or run via Docker (executes once and exits `0`):
```bash
docker build -t support-bot-sync .
docker run --rm -e API_KEY=your_api_key_here support-bot-sync
```

## Chunking Strategy

- Articles are fetched via the Zendesk Help Center API, cleaned of navigation/ads, and saved as `<slug>.md` with `Article URL` metadata at the top for citation.
- Markdown files are uploaded programmatically via the Python SDK (`uploader.py`) into a Google Gemini File Search Store using token-based chunking (`500` tokens per chunk, `100` tokens overlap — within Gemini File Search's 512-token chunk limit) so headings and step-by-step instructions stay intact across chunk boundaries.
- Upload logs report total files processed and chunks embedded, while daily runs log `added`, `updated`, and `skipped` counts.

## Daily Job Logs

- **Schedule**: Once daily at `02:00 UTC` via GitHub Actions Docker cron job ([daily-sync.yml](.github/workflows/daily-sync.yml)).
- **Last Run / Logs**: [GitHub Actions — Daily Knowledge Base Sync](https://github.com/lechung2k5/TestAlphaSphere-/actions/workflows/daily-sync.yml)

## Assistant Sanity Check

Prompt tested: `"How do I add a YouTube video?"`

![OptiBot answering How do I add a YouTube video](screenshots/optibot_youtube_check.png)
