# Signal Brief — Personal Signal-Not-Noise Crew

A lightweight, **\$0-cost** multi-agent daily news & learning briefing built to run effortlessly on a **Mac M3 (8 GB RAM / 256 GB SSD)** — and autonomously every morning on **GitHub Actions + GitHub Pages**.

- **Zero external pip dependencies** (pure Python 3.12 standard library)
- **Zero Docker / zero local heavy ML** (~100 KB codebase, < 1 MB SQLite DB)
- **Works immediately with zero API keys** (deterministic heuristic mode), and upgrades automatically when you add a free **Gemini**, **Groq**, or **OpenRouter `:free`** key (or tiny optional **Ollama** model).

---

## The 4 Agents & Their Exact Roles

Each agent is an isolated module passing typed JSON-ready records (`src/models.py`) to the next agent, with full audit logging (`items_in → items_out`, timing, notes, and warnings):

1. **Collector Agent** ([`src/agents/collector.py`](src/agents/collector.py))
   - Polls free RSS/Atom feeds in parallel (6 lightweight threads)
   - Strips HTML, removes tracking params (`utm_*`, `fbclid`), drops old or previously sent links
   - Fails gracefully per feed so one slow site never blocks your briefing

2. **Deduplicator & Fact-Checker Agent** ([`src/agents/deduplicator.py`](src/agents/deduplicator.py))
   - Clusters duplicate coverage of the same event across outlets
   - Detects & trims clickbait phrasing (`BREAKING!!`, `SHOCKING`, excessive caps)
   - Labels source verification: `multi-source`, `primary-source`, `opinion`, or `single-source`

3. **Relevance Filter Agent** ([`src/agents/relevance_filter.py`](src/agents/relevance_filter.py))
   - Scores every cluster against your personal interests & learning goals in [`config/profile.json`](config/profile.json)
   - Hard-blocks muted noise keywords (celebrity gossip, crypto pump, horoscopes, etc.)
   - Splits **Top Signals** vs **Worth Learning Today**, enforces daily reading caps, and keeps a transparent **Filtered Noise** log

4. **Morning Editor Agent** ([`src/agents/editor.py`](src/agents/editor.py))
   - Writes your calm 3-minute briefing: 30-second TL;DR, *"Why it matters"*, and 1-line learning takeaways
   - Outputs three formats:
     - `docs/index.html` — self-contained interactive dashboard (light/dark mode, search, tabs, localStorage read-state, Agent Pipeline trace)
     - `briefings/YYYY-MM-DD.md` — clean Markdown archive
     - `docs/latest.json` — structured data snapshot

---

## Quick Start (Mac M3 8 GB / 256 GB)

No `pip install` or virtual environment is required — just Python 3.10+.

```bash
cd signal-brief

# 1. Instant offline demo (see all 4 agents working on realistic sample data)
python3 -m src.main --demo --serve

# 2. Fetch live RSS feeds & generate today's briefing
python3 -m src.main --serve

# 3. Run unit & integration tests
python3 -m unittest discover -s tests -v
```

Then open `http://localhost:8080` in your browser (or just double-click `docs/index.html`).

---

## Customize for Your Life

- **Your topics, learning goals & muted noise:** edit [`config/profile.json`](config/profile.json)
- **Your news & blog sources:** edit [`config/feeds.json`](config/feeds.json) (enable/disable or add any free RSS/Atom URL)

---

## Upgrade with a Free LLM (Optional, 0 MB RAM on Mac)

Copy `.env.example` to `.env` and add **one** free key:

```bash
cp .env.example .env
```

Supported free providers (`LLM_PROVIDER=auto` picks the first key it finds):
- **Gemini API** (`GEMINI_API_KEY`) — recommended free tier
- **Groq** (`GROQ_API_KEY`) — very fast free tier
- **OpenRouter** (`OPENROUTER_API_KEY`) — free `:free` models
- **Ollama** (`LLM_PROVIDER=ollama`, e.g., `llama3.2:3b`) — optional offline mode (use ONE small 1.5B–3B model on 8 GB RAM)

Each run makes at most **3 compact JSON calls** total (one per thinking agent) to stay well inside free rate limits.

---

## Make It Run Live Every Morning for \$0 (Mac Closed!)

1. Push this folder to a GitHub repository.
2. In **Settings → Pages**, set Source to **Deploy from a branch** → `main` / `/docs`.
3. *(Optional)* Add free secrets under **Settings → Secrets and variables → Actions**:
   - `GEMINI_API_KEY` (or `GROQ_API_KEY` / `OPENROUTER_API_KEY`)
   - `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (for free morning delivery to your phone via `@BotFather`)
4. [`.github/workflows/daily_briefing.yml`](.github/workflows/daily_briefing.yml) runs automatically every morning at **7:30 AM IST (`02:00 UTC`)**, updates your live GitHub Pages dashboard, archives Markdown, and pings Telegram. You can also trigger it manually from the **Actions** tab.
