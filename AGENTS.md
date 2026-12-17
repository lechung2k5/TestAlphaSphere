---
description: Project rules and engineering guidelines for the OptiBot Mini-Clone workspace.
---

# Project Rules — OptiBot Mini-Clone

## 1. Scope & Engineering Discipline
- **Timebox Mindset**: This project is scoped to a strict **5-hour** build. Prioritize working, clean, verifiable end-to-end functionality over over-engineering.
- **Tech Stack**: Python 3.11+, Docker, `pytest` for unit tests.
- **Code Style**: Keep modules small, single-purpose, and readable (`scraper.py`, `uploader.py`, `main.py`). Add concise docstrings to public functions and classes; comment *why*, not *what*.

## 2. Security & Repository Hygiene
- **No Hard-Coded Secrets**: Never hard-code API keys, tokens, or credentials in source files, tests, or Dockerfiles. Load all secrets from environment variables.
- **Env Files**: Keep `.env` in `.gitignore` and maintain an up-to-date `.env.sample` with placeholder variable names.
- **Repository Naming**: Do **NOT** use `"optisigns"` in the GitHub repository name or package/image names if publishing publicly.

## 3. Scraping & Markdown Normalization
- **Source**: Fetch $\ge 30$ articles from `support.optisigns.com` using the Zendesk Help Center API.
- **Clean Markdown**: Save each article as `<slug>.md`. Preserve headings, code blocks, and links; strip navigation, ads, and boilerplate HTML.
- **Citation Metadata**: Include the source `Article URL` in each Markdown file so the AI Assistant can cite up to 3 `"Article URL:"` lines per reply.

## 4. AI Assistant & Vector Store (Mandatory API Rules)
- **Programmatic Upload Only**: Upload Markdown files and attach them to the Vector Store / Knowledge Base **exclusively via Python API**. Never rely on manual UI drag-and-drop.
- **Observability**: Log the total number of files and chunks embedded during upload, and document the chunking strategy in `README.md`.
- **System Prompt**: Use the exact verbatim system prompt required by the specification when configuring the Assistant.

## 5. Daily Job, Delta Detection & Docker
- **Entrypoint (`main.py`)**: Running `main.py` must execute a single run:
  1. Re-scrape articles.
  2. Detect new/updated/unchanged articles via content hash or `Last-Modified` / `updated_at`.
  3. Upload only the delta (new or updated articles).
  4. Log exact counts: `added`, `updated`, `skipped`, then exit with status `0`.
- **Docker**: The `Dockerfile` must allow `docker run -e API_KEY=... <image>` to run `main.py` once and exit `0`.

## 6. Documentation & Verification
- **README.md ($\le 1$ page)**: Must cover setup, how to run locally, chunking strategy, link to daily job logs/artefact, and a screenshot of the assistant answering `"How do I add a YouTube video?"` with cited URLs.
- **Testing**: Write focused `pytest` unit tests covering HTML-to-Markdown conversion and delta detection logic. Always run tests after edits before reporting completion.
