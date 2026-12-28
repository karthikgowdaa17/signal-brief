# Signal Brief — 100% Cloud Multi-Agent Daily Briefing

A **zero-cost, zero-local-storage** 4-agent daily news & learning briefing that runs **entirely inside GitHub Cloud**.

- **Nothing stored on your Mac or phone** — switch devices anytime!
- **Zero external pip dependencies** (pure Python 3.12 standard library)
- **Cloud-synced state** (`state/history.json`) remembers already-delivered stories and recent runs across every GitHub Actions execution
- **Works immediately with zero API keys** (heuristic mode), and upgrades automatically when you add a free **Gemini**, **Groq**, or **OpenRouter `:free`** key in GitHub Secrets

---

## How to Read & Control It from Any Device

1. **Read today's briefing (works even while private!):**
   - **On GitHub (any browser or mobile app):** open **`briefings/`** (latest `YYYY-MM-DD.md`) OR open **Actions → Daily Signal Brief → latest run** to read the full formatted summary right on the page.
   - **On Telegram (optional, free):** add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in **Settings → Secrets and variables → Actions** to receive every morning's brief directly on your phone.
   - **On a live web dashboard (when you make the repo public later):** enable **Settings → Pages → `main` / `/docs`**, then bookmark your live GitHub Pages URL on any device.

2. **Edit your topics, learning goals, muted noise, or feeds directly in your browser:**
   - Topics & muted keywords: [`config/profile.json`](config/profile.json) (click the pencil icon on GitHub!)
   - RSS/Atom sources: [`config/feeds.json`](config/feeds.json)

3. **Run manually anytime:**
   - Open **Actions → Daily Signal Brief → Run workflow** (runs automatically every morning at **7:30 AM IST / `02:00 UTC`**).

---

## The 4 Agents & Their Exact Roles

Each agent passes typed records ([`src/models.py`](src/models.py)) to the next and logs exact input/output counts, timing, and warnings:

1. **Collector Agent** ([`src/agents/collector.py`](src/agents/collector.py)) — Polls free RSS/Atom feeds in parallel, cleans HTML, removes tracking params (`utm_*`, `fbclid`), drops old or previously sent links.
2. **Deduplicator & Fact-Checker Agent** ([`src/agents/deduplicator.py`](src/agents/deduplicator.py)) — Clusters duplicate coverage across outlets, tones down clickbait headlines, and tags verification level (`multi-source`, `primary-source`, `opinion`, `single-source`).
3. **Relevance Filter Agent** ([`src/agents/relevance_filter.py`](src/agents/relevance_filter.py)) — Scores stories against [`config/profile.json`](config/profile.json), hard-blocks muted noise keywords, splits **Top Signals** vs **Worth Learning Today**, and logs every filtered item.
4. **Morning Editor Agent** ([`src/agents/editor.py`](src/agents/editor.py)) — Synthesizes the 30-second TL;DR, *"Why it matters"*, and learning takeaways into:
   - `briefings/YYYY-MM-DD.md` — readable anywhere on GitHub
   - `docs/index.html` — interactive self-contained dashboard (for GitHub Pages)
   - `docs/latest.json` — structured snapshot
   - `state/history.json` — bounded cloud memory of seen URLs & past 30 runs

---

## Upgrade with a Free LLM (Optional, Zero Cost)

Add **one** free key under **GitHub → Settings → Secrets and variables → Actions**:
- `GEMINI_API_KEY` *(recommended free tier)*
- `GROQ_API_KEY` *(fast free tier)*
- `OPENROUTER_API_KEY` *(free `:free` models)*

Each daily run makes at most **3 compact JSON calls** total so you stay well within free-tier rate limits.
