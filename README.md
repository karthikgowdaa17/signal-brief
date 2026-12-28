# PulseBrief — AI, Tech Industry & Global Affairs

A **\$0, 100% cloud-hosted public news website** powered by **4 autonomous newsroom agents** running daily on **GitHub Actions** and published via **GitHub Pages** — zero Telegram setup, zero local installs, zero servers.

## What It Covers
- **AI Pulse** — What AI is doing, **Fastest / Advancing** breakthroughs, **Slowest / Bottlenecks**, and **Problems & Risks for Us** (safety, jobs, privacy, deepfakes, security)
- **Tech & Companies** — Big Tech moves, chipmakers, startups, funding, product launches, and industry shifts
- **Geopolitics & World Affairs** — Global politics, diplomacy, tariffs/trade wars, **Active Conflict & War Watch**, and major global concerns

## The 4 Newsroom Agents
1. **Wire Collector Agent** (`src/agents/collector.py`) — Polls 18 free global RSS/Atom/RDF feeds (TechCrunch AI, Hugging Face, MIT Tech Review, The Verge, Ars Technica, Wired, CNBC Tech, BBC Tech & World, Al Jazeera, The Guardian, NPR World, DW World, France 24, Inc42, The Hindu, Hacker News).
2. **Fact & Dedupe Desk Agent** (`src/agents/deduplicator.py`) — Clusters duplicate stories across outlets, strips clickbait phrasing, and tags source corroboration (`multi-source`, `primary-source`, `single-source`).
3. **Beat Classifier & Risk Analyst Agent** (`src/agents/relevance_filter.py`) — Assigns beats (`ai`, `tech`, `world`) and sub-tags (`fastest`, `slowest`, `risk`, `doing`, `company`, `industry`, `conflict`, `politics`, `concern`), blocks noise/quizzes/gossip, and caps articles per outlet for source diversity.
4. **Chief News Editor Agent** (`src/agents/editor.py`) — Builds the front-page **Situation Report** and renders `docs/index.html`, `briefings/YYYY-MM-DD.md`, and `docs/latest.json`.

## Public Website URL
Once the repository is set to **Public** and **Settings → Pages → `main` / `/docs`** is enabled, anyone can open the live website from any phone or laptop with zero login:

`https://karthikgowdaa17.github.io/signal-brief/`

## Optional Free AI Upgrade
By default the agents run cleanly in zero-key `heuristic` mode. Add any **one** free key under **Settings → Secrets and variables → Actions** to upgrade headlines, beat classification, and summaries with an LLM (max 3 compact calls/day):
- `GEMINI_API_KEY`
- `GROQ_API_KEY`
- `OPENROUTER_API_KEY`

## Customize Sources & Beats
Edit directly in your browser on GitHub:
- Beats, AI/world keywords & muted noise: [`config/profile.json`](config/profile.json)
- Global RSS/Atom/RDF feeds: [`config/feeds.json`](config/feeds.json)
