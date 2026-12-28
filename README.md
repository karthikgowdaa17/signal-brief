# PulseBrief — Daily AI, Tech, Geopolitics, Business, Science & Cyber Digest

A **\$0, 100% cloud-hosted public news website** updated automatically every morning at **7:30 AM IST** via GitHub Actions and published on GitHub Pages.

- **Live Website:** https://karthikgowdaa17.github.io/signal-brief/

## Sections Covered
- **AI Pulse** — What AI is doing, **Fastest / Advancing**, **Slowest / Bottlenecks**, and **Problems & Risks for Us**
- **Tech & Companies** — Big Tech moves, chips, startups, funding & industry shifts
- **Geopolitics & World** — Global politics, diplomacy, trade tensions & **Conflict & Security Watch**
- **India & Business** — Indian economy, business, startups, policy & national updates
- **Markets & Money** — Global economy, inflation, interest rates, oil & market signals
- **Science & Space** — Space missions, clean energy, climate & major discoveries
- **Cyber & Privacy** — Breaches, online scams, vulnerabilities & digital safety

## Reader Features
- Multi-paragraph story briefs right on each card + distraction-free **Full Brief Reader Modal**
- **Top Briefs** highlight bar + **Trending Stories** sidebar
- **Saved Reading List** (stored privately in the visitor's browser)
- Live search across all stories, Light/Dark mode, and direct links to original publishers

## Behind the Scenes (Owner Documentation)
The public website stays completely clean for readers — no backend jargon is shown on the site. Behind the scenes, a 4-stage Python pipeline (`src/agents/`) polls 28 global RSS/Atom/RDF feeds, deduplicates overlapping stories across outlets, classifies all 7 sections, and fetches real opening context paragraphs via stdlib HTML parsing (optional free-tier LLM polish via `GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY` in GitHub Secrets). Pipeline audit logs are saved only in `briefings/YYYY-MM-DD.md` and the GitHub Actions run summary.
