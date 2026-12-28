"""Render BriefingReport into a clean public AI, Tech & Geopolitics news website + Markdown archive."""

from __future__ import annotations

import html
import json
from pathlib import Path

from .models import BriefingReport, ScoredCluster

_SUBTAG_LABEL = {
    "fastest": "Fastest / Breakthrough",
    "slowest": "Slowest / Bottleneck",
    "risk": "Risk / Problem for Us",
    "doing": "What AI Is Doing",
    "company": "Company Move",
    "industry": "Tech Industry",
    "conflict": "Conflict / War Watch",
    "politics": "Global Politics",
    "concern": "Global Concern",
}


def _render_md_item(idx: int, item: ScoredCluster) -> list[str]:
    c = item.cluster
    label = _SUBTAG_LABEL.get(item.sub_tag, item.sub_tag.title())
    sources_md = " · ".join(f"[{u['source']}]({u['url']})" for u in c.all_urls[:3])
    return [
        f"### {idx}. [{c.headline}]({c.primary_url})",
        f"- **Tag:** `{label}` · **Check:** `{c.verification_status}` · **Score:** {item.relevance_score}/10 · **Sources:** {sources_md}",
        f"- **Summary:** {c.neutral_summary}",
        f"- **Context:** {item.why_it_matters}",
        "",
    ]


def render_markdown(report: BriefingReport) -> str:
    """Produce a clean Markdown edition archive for briefings/YYYY-MM-DD.md."""
    s = report.stats
    lines = [
        f"# {report.site_title} — {report.briefing_date}",
        "",
        f"> **Mode:** `{report.llm_mode}` · **Feeds:** {s.get('feed_count', 0)} · "
        f"**Noise cut:** {s['noise_reduction_pct']}% ({s['raw_collected']} collected → "
        f"{s['ai_count'] + s['tech_count'] + s['world_count']} published)",
        "",
        "## What's Going On Right Now",
        "",
    ]
    for bullet in report.tldr_bullets:
        lines.append(f"- {bullet}")

    lines.extend(["", "## AI Pulse (Doing · Fastest · Slowest · Risks)", ""])
    if not report.ai_stories:
        lines.append("_No AI stories matched today's threshold._")
    for idx, item in enumerate(report.ai_stories, 1):
        lines.extend(_render_md_item(idx, item))

    lines.extend(["## Tech & Companies", ""])
    if not report.tech_stories:
        lines.append("_No tech industry stories matched today's threshold._")
    for idx, item in enumerate(report.tech_stories, 1):
        lines.extend(_render_md_item(idx, item))

    lines.extend(["## Geopolitics, Global Politics & World Concerns", ""])
    if not report.world_stories:
        lines.append("_No geopolitics/world stories matched today's threshold._")
    for idx, item in enumerate(report.world_stories, 1):
        lines.extend(_render_md_item(idx, item))

    lines.extend(
        [
            "## Newsroom Agent Log",
            "",
            "| Agent | Mode | In | Out | Time (ms) | Notes |",
            "| :--- | :--- | :---: | :---: | :---: | :--- |",
        ]
    )
    for log in report.agent_logs:
        note = "; ".join(log.notes).replace("|", "/")
        lines.append(
            f"| **{log.agent_name}** | `{log.mode}` | {log.items_in} | {log.items_out} | {log.duration_ms} | {note} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_html_dashboard(
    report: BriefingReport,
    markdown_text: str,
    recent_archive: list[dict] | None = None,
) -> str:
    """Build a polished, self-contained public news website (zero external CDN dependencies)."""
    data_json = json.dumps(report.to_dict(), ensure_ascii=False).replace("</", "<\\/")
    md_json = json.dumps(markdown_text, ensure_ascii=False).replace("</", "<\\/")
    archive_json = json.dumps(recent_archive or [], ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(report.site_title)} — AI, Tech &amp; Global Affairs ({html.escape(report.briefing_date)})</title>
  <meta name="description" content="Daily AI, Tech Industry, Geopolitics, and Global Concerns news distilled by 4 automated newsroom agents." />
  <style>
    :root {{
      --bg: #f7f6f2;
      --surface: #ffffff;
      --surface-alt: #f0eee8;
      --ink: #14171c;
      --muted: #57606f;
      --rule: #dfdcd3;
      --accent: #0f4c5c;
      --accent-soft: #e6f0f3;
      --fast: #1b6b4d;
      --fast-bg: #e7f4ee;
      --slow: #92560c;
      --slow-bg: #fcf2df;
      --risk: #9e2a2b;
      --risk-bg: #fbeaea;
      --conflict: #8d1b2d;
      --conflict-bg: #fae6ea;
      --tech: #1d4e89;
      --tech-bg: #e8f0fa;
      --shadow: 0 2px 12px rgba(20, 23, 28, 0.05);
      --radius: 12px;
    }}
    [data-theme="dark"] {{
      --bg: #0f1216;
      --surface: #171c23;
      --surface-alt: #1f2630;
      --ink: #edf0f4;
      --muted: #98a4b3;
      --rule: #2a3340;
      --accent: #5ec2d6;
      --accent-soft: #163038;
      --fast: #6cd6a6;
      --fast-bg: #173026;
      --slow: #f3bd63;
      --slow-bg: #362814;
      --risk: #f28b8c;
      --risk-bg: #3a1d1f;
      --conflict: #f58ba0;
      --conflict-bg: #3a1b24;
      --tech: #7bb4f5;
      --tech-bg: #182a40;
      --shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      line-height: 1.56;
      -webkit-font-smoothing: antialiased;
    }}
    .container {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 0 20px;
    }}
    /* Masthead */
    .masthead {{
      background: var(--surface);
      border-bottom: 1px solid var(--rule);
      padding: 20px 0 14px;
    }}
    .masthead-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      font-size: 12px;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-weight: 600;
      flex-wrap: wrap;
    }}
    .brand-row {{
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      gap: 16px;
      margin-top: 8px;
      flex-wrap: wrap;
    }}
    .brand {{
      margin: 0;
      font-family: Georgia, "Iowan Old Style", "Times New Roman", serif;
      font-size: clamp(32px, 5vw, 46px);
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.05;
    }}
    .brand span {{ color: var(--accent); }}
    .tagline {{
      margin: 4px 0 0;
      color: var(--muted);
      font-size: 14.5px;
    }}
    .top-actions {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
    }}
    .btn {{
      border: 1px solid var(--rule);
      background: var(--surface);
      color: var(--ink);
      padding: 7px 12px;
      border-radius: 8px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    .btn:hover {{
      border-color: var(--accent);
      background: var(--surface-alt);
    }}
    /* Sticky Nav */
    .nav-bar {{
      position: sticky;
      top: 0;
      z-index: 20;
      background: var(--surface);
      border-bottom: 2px solid var(--ink);
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
    }}
    .nav-inner {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 10px 0;
      flex-wrap: wrap;
    }}
    .tabs {{
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }}
    .tab {{
      border: 0;
      background: transparent;
      color: var(--muted);
      font-size: 13.5px;
      font-weight: 700;
      padding: 7px 12px;
      border-radius: 8px;
      cursor: pointer;
      letter-spacing: 0.01em;
    }}
    .tab:hover {{
      color: var(--ink);
      background: var(--surface-alt);
    }}
    .tab.active {{
      color: #ffffff;
      background: var(--accent);
    }}
    [data-theme="dark"] .tab.active {{ color: #0b1417; }}
    .search {{
      border: 1px solid var(--rule);
      background: var(--bg);
      color: var(--ink);
      padding: 7px 12px;
      border-radius: 8px;
      font-size: 13px;
      min-width: 210px;
    }}
    /* Hero / Situation Report */
    main {{ padding: 28px 0 64px; }}
    .hero-grid {{
      display: grid;
      grid-template-columns: 1.5fr 1fr;
      gap: 20px;
      margin-bottom: 30px;
    }}
    .lead-card {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-top: 4px solid var(--accent);
      border-radius: var(--radius);
      padding: 24px 26px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .lead-kicker {{
      font-size: 11.5px;
      font-weight: 800;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 8px;
    }}
    .lead-card h2 {{
      margin: 0 0 12px;
      font-family: Georgia, "Iowan Old Style", serif;
      font-size: clamp(24px, 3vw, 32px);
      line-height: 1.22;
      letter-spacing: -0.02em;
    }}
    .lead-card h2 a {{
      color: var(--ink);
      text-decoration: none;
    }}
    .lead-card h2 a:hover {{
      color: var(--accent);
      text-decoration: underline;
    }}
    .lead-summary {{
      font-size: 15.5px;
      color: var(--muted);
      margin: 0 0 14px;
    }}
    .lead-context {{
      background: var(--surface-alt);
      border-radius: 9px;
      padding: 10px 13px;
      font-size: 13.5px;
      margin-bottom: 14px;
    }}
    .sitrep {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: var(--radius);
      padding: 20px 22px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .sitrep h3 {{
      margin: 0 0 12px;
      font-size: 13px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--accent);
      border-bottom: 1px solid var(--rule);
      padding-bottom: 8px;
    }}
    .sitrep ul {{
      list-style: none;
      margin: 0;
      padding: 0;
      display: grid;
      gap: 12px;
    }}
    .sitrep li {{
      font-size: 14px;
      line-height: 1.48;
      padding-left: 12px;
      border-left: 3px solid var(--accent);
    }}
    .mini-stats {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      margin-top: 18px;
      padding-top: 14px;
      border-top: 1px solid var(--rule);
      text-align: center;
    }}
    .mini-stats strong {{
      display: block;
      font-size: 20px;
      letter-spacing: -0.02em;
    }}
    .mini-stats span {{
      font-size: 11px;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}
    /* Section headers */
    .sec-head {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
      margin: 34px 0 14px;
      padding-bottom: 8px;
      border-bottom: 2px solid var(--ink);
      flex-wrap: wrap;
    }}
    .sec-head h2 {{
      margin: 0;
      font-family: Georgia, "Iowan Old Style", serif;
      font-size: 26px;
      letter-spacing: -0.02em;
    }}
    .sec-sub {{
      font-size: 13px;
      color: var(--muted);
      font-weight: 500;
    }}
    /* AI Reality Check 3-column strip */
    .ai-matrix {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 14px;
      margin-bottom: 20px;
    }}
    .matrix-box {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: var(--radius);
      padding: 16px 18px;
      box-shadow: var(--shadow);
    }}
    .matrix-box.fast {{ border-top: 4px solid var(--fast); }}
    .matrix-box.slow {{ border-top: 4px solid var(--slow); }}
    .matrix-box.risk {{ border-top: 4px solid var(--risk); }}
    .matrix-title {{
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      margin: 0 0 10px;
    }}
    .matrix-box.fast .matrix-title {{ color: var(--fast); }}
    .matrix-box.slow .matrix-title {{ color: var(--slow); }}
    .matrix-box.risk .matrix-title {{ color: var(--risk); }}
    .matrix-list {{
      list-style: none;
      margin: 0;
      padding: 0;
      display: grid;
      gap: 10px;
    }}
    .matrix-list a {{
      color: var(--ink);
      text-decoration: none;
      font-size: 13.5px;
      font-weight: 600;
      line-height: 1.38;
      display: block;
    }}
    .matrix-list a:hover {{
      color: var(--accent);
      text-decoration: underline;
    }}
    .matrix-src {{
      font-size: 11.5px;
      color: var(--muted);
      margin-top: 2px;
    }}
    .matrix-empty {{
      font-size: 13px;
      color: var(--muted);
      font-style: italic;
    }}
    /* Article Grids */
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 14px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
    }}
    .card.conflict-card {{
      border-left: 4px solid var(--conflict);
    }}
    .badges {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 8px;
      align-items: center;
    }}
    .badge {{
      font-size: 11px;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      letter-spacing: 0.02em;
    }}
    .b-fastest {{ background: var(--fast-bg); color: var(--fast); }}
    .b-slowest {{ background: var(--slow-bg); color: var(--slow); }}
    .b-risk {{ background: var(--risk-bg); color: var(--risk); }}
    .b-doing {{ background: var(--accent-soft); color: var(--accent); }}
    .b-company, .b-industry {{ background: var(--tech-bg); color: var(--tech); }}
    .b-conflict {{ background: var(--conflict-bg); color: var(--conflict); }}
    .b-politics {{ background: var(--accent-soft); color: var(--accent); }}
    .b-concern {{ background: var(--slow-bg); color: var(--slow); }}
    .b-verified {{ background: var(--fast-bg); color: var(--fast); }}
    .b-neutral {{ background: var(--surface-alt); color: var(--muted); }}
    .card h3 {{
      margin: 0 0 7px;
      font-size: 17px;
      line-height: 1.35;
      font-family: Georgia, "Iowan Old Style", serif;
    }}
    .card h3 a {{
      color: var(--ink);
      text-decoration: none;
    }}
    .card h3 a:hover {{
      color: var(--accent);
      text-decoration: underline;
    }}
    .card p {{
      margin: 0 0 10px;
      font-size: 13.8px;
      color: var(--muted);
    }}
    .card-note {{
      font-size: 12.8px;
      color: var(--ink);
      background: var(--surface-alt);
      padding: 7px 10px;
      border-radius: 8px;
      margin-top: auto;
    }}
    .card-foot {{
      margin-top: 10px;
      padding-top: 9px;
      border-top: 1px solid var(--rule);
      font-size: 12px;
      color: var(--muted);
      display: flex;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .card-foot a {{
      color: var(--accent);
      font-weight: 600;
      text-decoration: none;
    }}
    .card-foot a:hover {{ text-decoration: underline; }}
    /* Conflict Banner */
    .watch-label {{
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--conflict);
      margin: 14px 0 10px;
    }}
    /* Agent Desk */
    .agent-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 14px;
    }}
    .agent-card {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow);
    }}
    .agent-card h3 {{
      margin: 0 0 4px;
      font-size: 16px;
    }}
    .agent-role {{
      font-size: 13px;
      color: var(--muted);
      margin-bottom: 10px;
    }}
    .agent-card ul {{
      margin: 8px 0 0;
      padding-left: 18px;
      font-size: 13px;
    }}
    .noise-list {{
      display: grid;
      gap: 8px;
      margin-top: 12px;
    }}
    .noise-row {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: 9px;
      padding: 10px 14px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      font-size: 13.5px;
      flex-wrap: wrap;
    }}
    .noise-row .t {{
      color: var(--muted);
      text-decoration: line-through;
    }}
    .empty {{
      background: var(--surface);
      border: 1px dashed var(--rule);
      border-radius: var(--radius);
      padding: 26px;
      text-align: center;
      color: var(--muted);
    }}
    footer {{
      border-top: 1px solid var(--rule);
      background: var(--surface);
      padding: 22px 0;
      font-size: 12.5px;
      color: var(--muted);
    }}
    .foot-inner {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }}
    @media (max-width: 900px) {{
      .hero-grid, .ai-matrix, .grid-2, .agent-grid {{
        grid-template-columns: 1fr;
      }}
      .search {{ width: 100%; min-width: 0; }}
    }}
  </style>
</head>
<body>
  <header class="masthead">
    <div class="container">
      <div class="masthead-top">
        <span id="editionDate">Edition: {html.escape(report.briefing_date)}</span>
        <span id="editionMeta"></span>
      </div>
      <div class="brand-row">
        <div>
          <h1 class="brand">{html.escape(report.site_title)}<span>.</span></h1>
          <p class="tagline">{html.escape(report.site_tagline)}</p>
        </div>
        <div class="top-actions">
          <button class="btn" id="copyMdBtn" type="button">Copy Brief</button>
          <button class="btn" id="themeBtn" type="button">Dark / Light</button>
        </div>
      </div>
    </div>
  </header>

  <nav class="nav-bar">
    <div class="container nav-inner">
      <div class="tabs" id="tabs">
        <button class="tab active" data-tab="front" type="button">Front Page</button>
        <button class="tab" data-tab="ai" type="button">AI Pulse</button>
        <button class="tab" data-tab="tech" type="button">Tech &amp; Companies</button>
        <button class="tab" data-tab="world" type="button">Geopolitics &amp; World</button>
        <button class="tab" data-tab="agents" type="button">Agent Desk</button>
      </div>
      <input class="search" id="searchBox" type="search" placeholder="Filter headlines, companies, countries…" />
    </div>
  </nav>

  <main class="container" id="main"></main>

  <footer>
    <div class="container foot-inner">
      <span>Published automatically every morning by 4 autonomous newsroom agents · $0 cloud infrastructure.</span>
      <span id="archiveMeta"></span>
    </div>
  </footer>

  <script>
    const REPORT = {data_json};
    const MARKDOWN = {md_json};
    const ARCHIVE = {archive_json};
    const THEME_KEY = "pulsebrief_theme";

    const TAG_LABELS = {{
      fastest: "Fastest / Breakthrough",
      slowest: "Slowest / Bottleneck",
      risk: "Risk / Problem for Us",
      doing: "What AI Is Doing",
      company: "Company Move",
      industry: "Tech Industry",
      conflict: "Conflict / War Watch",
      politics: "Global Politics",
      concern: "Global Concern"
    }};

    let activeTab = "front";
    let query = "";

    if (localStorage.getItem(THEME_KEY) === "dark") {{
      document.documentElement.setAttribute("data-theme", "dark");
    }}

    function esc(s) {{
      return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }}

    function timeAgo(iso) {{
      const ms = Date.now() - Date.parse(iso);
      if (isNaN(ms) || ms < 0) return "today";
      const hrs = Math.floor(ms / 3600000);
      if (hrs < 1) return "just now";
      if (hrs < 24) return `${{hrs}}h ago`;
      return `${{Math.floor(hrs / 24)}}d ago`;
    }}

    function matchQ(item) {{
      if (!query) return true;
      const c = item.cluster;
      const hay = `${{c.headline}} ${{c.neutral_summary}} ${{item.why_it_matters}} ${{c.sources.join(" ")}} ${{item.sub_tag}}`.toLowerCase();
      return hay.includes(query);
    }}

    function verifyBadge(c) {{
      if (c.verification_status === "multi-source")
        return `<span class="badge b-verified">${{c.source_count}} sources</span>`;
      if (c.verification_status === "primary-source")
        return `<span class="badge b-verified">Primary source</span>`;
      return `<span class="badge b-neutral">Single source</span>`;
    }}

    function renderCard(item, extraClass = "") {{
      const c = item.cluster;
      const label = TAG_LABELS[item.sub_tag] || item.sub_tag;
      const links = c.all_urls.slice(0, 3)
        .map(u => `<a href="${{esc(u.url)}}" target="_blank" rel="noopener">${{esc(u.source)}}</a>`)
        .join(" · ");
      return `
        <article class="card ${{extraClass}}">
          <div class="badges">
            <span class="badge b-${{esc(item.sub_tag)}}">${{esc(label)}}</span>
            ${{verifyBadge(c)}}
          </div>
          <h3><a href="${{esc(c.primary_url)}}" target="_blank" rel="noopener">${{esc(c.headline)}}</a></h3>
          <p>${{esc(c.neutral_summary)}}</p>
          <div class="card-note">${{esc(item.why_it_matters)}}</div>
          <div class="card-foot">
            <span>${{links}}</span>
            <span>${{timeAgo(c.published_at)}}</span>
          </div>
        </article>
      `;
    }}

    function renderHero() {{
      const candidates = [...REPORT.ai_stories, ...REPORT.world_stories, ...REPORT.tech_stories]
        .filter(matchQ)
        .sort((a, b) => b.relevance_score - a.relevance_score);
      const lead = candidates[0];
      if (!lead) return "";
      const c = lead.cluster;
      const s = REPORT.stats;
      const totalPub = s.ai_count + s.tech_count + s.world_count;
      return `
        <section class="hero-grid">
          <div class="lead-card">
            <div>
              <div class="lead-kicker">Lead Story · ${{esc(TAG_LABELS[lead.sub_tag] || lead.beat)}}</div>
              <h2><a href="${{esc(c.primary_url)}}" target="_blank" rel="noopener">${{esc(c.headline)}}</a></h2>
              <p class="lead-summary">${{esc(c.neutral_summary)}}</p>
            </div>
            <div>
              <div class="lead-context"><strong>Why it matters:</strong> ${{esc(lead.why_it_matters)}}</div>
              <div class="card-foot" style="border-top:0;padding-top:0;margin-top:0">
                <span>${{c.all_urls.slice(0, 3).map(u => `<a href="${{esc(u.url)}}" target="_blank" rel="noopener">${{esc(u.source)}}</a>`).join(" · ")}}</span>
                <span>${{timeAgo(c.published_at)}}</span>
              </div>
            </div>
          </div>
          <aside class="sitrep">
            <div>
              <h3>What's Actually Going On</h3>
              <ul>${{REPORT.tldr_bullets.map(b => `<li>${{esc(b)}}</li>`).join("")}}</ul>
            </div>
            <div class="mini-stats">
              <div><strong>${{s.raw_collected}}</strong><span>Scanned</span></div>
              <div><strong>${{totalPub}}</strong><span>Published</span></div>
              <div><strong>${{s.noise_reduction_pct}}%</strong><span>Noise Cut</span></div>
            </div>
          </aside>
        </section>
      `;
    }}

    function renderAiMatrix(items) {{
      const groups = [
        ["fast", "Fastest / Advancing", items.filter(i => i.sub_tag === "fastest")],
        ["slow", "Slowest / Bottlenecks", items.filter(i => i.sub_tag === "slowest")],
        ["risk", "Problems & Risks for Us", items.filter(i => i.sub_tag === "risk")],
      ];
      return `
        <div class="ai-matrix">
          ${{groups.map(([cls, title, list]) => `
            <div class="matrix-box ${{cls}}">
              <div class="matrix-title">${{esc(title)}} (${{list.length}})</div>
              ${{list.length
                ? `<ul class="matrix-list">${{list.slice(0, 3).map(i => `
                    <li>
                      <a href="${{esc(i.cluster.primary_url)}}" target="_blank" rel="noopener">${{esc(i.cluster.headline)}}</a>
                      <div class="matrix-src">${{esc(i.cluster.sources[0])}} · ${{timeAgo(i.cluster.published_at)}}</div>
                    </li>
                  `).join("")}}</ul>`
                : `<div class="matrix-empty">No strong signals flagged in this lane today.</div>`
              }}
            </div>
          `).join("")}}
        </div>
      `;
    }}

    function renderAiSection() {{
      const items = REPORT.ai_stories.filter(matchQ);
      return `
        <div class="sec-head">
          <h2>AI Pulse</h2>
          <span class="sec-sub">What AI is doing · Fastest breakthroughs · Slowest bottlenecks · Risks for us</span>
        </div>
        ${{renderAiMatrix(items)}}
        ${{items.length
          ? `<div class="grid-2">${{items.map(i => renderCard(i)).join("")}}</div>`
          : `<div class="empty">No AI stories match your filter.</div>`}}
      `;
    }}

    function renderTechSection() {{
      const items = REPORT.tech_stories.filter(matchQ);
      return `
        <div class="sec-head">
          <h2>Tech &amp; Companies</h2>
          <span class="sec-sub">Industry shifts, Big Tech moves, chips, startups &amp; launches</span>
        </div>
        ${{items.length
          ? `<div class="grid-2">${{items.map(i => renderCard(i)).join("")}}</div>`
          : `<div class="empty">No Tech &amp; Companies stories match your filter.</div>`}}
      `;
    }}

    function renderWorldSection() {{
      const items = REPORT.world_stories.filter(matchQ);
      const conflicts = items.filter(i => i.sub_tag === "conflict");
      const others = items.filter(i => i.sub_tag !== "conflict");
      return `
        <div class="sec-head">
          <h2>Geopolitics &amp; World Affairs</h2>
          <span class="sec-sub">Global politics, war &amp; conflict watch, economy &amp; world concerns</span>
        </div>
        ${{conflicts.length ? `
          <div class="watch-label">Active Conflict &amp; Security Watch (${{conflicts.length}})</div>
          <div class="grid-2" style="margin-bottom:18px">
            ${{conflicts.map(i => renderCard(i, "conflict-card")).join("")}}
          </div>
        ` : ""}}
        ${{others.length ? `
          <div class="grid-2">${{others.map(i => renderCard(i)).join("")}}</div>`
          : (!conflicts.length ? `<div class="empty">No World/Geopolitics stories match your filter.</div>` : "")}}
      `;
    }}

    function renderAgentDesk() {{
      const logs = REPORT.agent_logs.map((l, idx) => `
        <div class="agent-card">
          <div class="badges">
            <span class="badge b-doing">${{esc(l.mode)}}</span>
            <span class="badge b-neutral">${{l.items_in}} in → ${{l.items_out}} out</span>
            <span class="badge b-neutral">${{l.duration_ms}} ms</span>
          </div>
          <h3>${{idx + 1}}. ${{esc(l.agent_name)}}</h3>
          <div class="agent-role">${{esc(l.role)}}</div>
          <ul>${{l.notes.map(n => `<li>${{esc(n)}}</li>`).join("")}}</ul>
          ${{l.errors.length ? `<div style="margin-top:8px;font-size:12px;color:var(--risk)"><strong>Feed notes:</strong> ${{esc(l.errors.join(" | "))}}</div>` : ""}}
        </div>
      `).join("");

      const noise = REPORT.filtered_noise.slice(0, 25).map(n => `
        <div class="noise-row">
          <span class="t">${{esc(n.cluster.headline)}}</span>
          <span class="badge b-neutral">${{esc(n.decision_reason)}}</span>
        </div>
      `).join("");

      return `
        <div class="sec-head">
          <h2>Newsroom Agent Desk</h2>
          <span class="sec-sub">Live audit of how the 4 specialized agents built today's edition</span>
        </div>
        <div class="agent-grid">${{logs}}</div>
        <div class="sec-head" style="margin-top:30px">
          <h2>Filtered Out / Noise Log</h2>
          <span class="sec-sub">Showing up to 25 of ${{REPORT.filtered_noise.length}} skipped items</span>
        </div>
        <div class="noise-list">${{noise || `<div class="empty">No items filtered out.</div>`}}</div>
      `;
    }}

    function render() {{
      const main = document.getElementById("main");
      if (activeTab === "front") {{
        main.innerHTML = renderHero() + renderAiSection() + renderTechSection() + renderWorldSection();
      }} else if (activeTab === "ai") {{
        main.innerHTML = renderAiSection();
      }} else if (activeTab === "tech") {{
        main.innerHTML = renderTechSection();
      }} else if (activeTab === "world") {{
        main.innerHTML = renderWorldSection();
      }} else if (activeTab === "agents") {{
        main.innerHTML = renderAgentDesk();
      }}
    }}

    document.getElementById("editionMeta").textContent =
      `${{REPORT.stats.feed_count}} global feeds · Engine: ${{REPORT.llm_mode}} · Updated ${{timeAgo(REPORT.generated_at)}}`;
    if (ARCHIVE.length) {{
      document.getElementById("archiveMeta").textContent = `Cloud editions archived: ${{ARCHIVE.length}}`;
    }}

    document.querySelectorAll("#tabs .tab").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#tabs .tab").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        activeTab = btn.dataset.tab;
        render();
        window.scrollTo({{ top: 0, behavior: "smooth" }});
      }});
    }});

    document.getElementById("searchBox").addEventListener("input", e => {{
      query = e.target.value.trim().toLowerCase();
      render();
    }});

    document.getElementById("themeBtn").addEventListener("click", () => {{
      const dark = document.documentElement.getAttribute("data-theme") === "dark";
      if (dark) {{
        document.documentElement.removeAttribute("data-theme");
        localStorage.setItem(THEME_KEY, "light");
      }} else {{
        document.documentElement.setAttribute("data-theme", "dark");
        localStorage.setItem(THEME_KEY, "dark");
      }}
    }});

    document.getElementById("copyMdBtn").addEventListener("click", async e => {{
      try {{
        await navigator.clipboard.writeText(MARKDOWN);
        e.target.textContent = "Copied!";
        setTimeout(() => (e.target.textContent = "Copy Brief"), 1500);
      }} catch {{
        e.target.textContent = "Unavailable";
      }}
    }});

    render();
  </script>
</body>
</html>
"""


def write_outputs(
    report: BriefingReport,
    docs_dir: str | Path = "docs",
    briefings_dir: str | Path = "briefings",
    recent_archive: list[dict] | None = None,
) -> dict[str, Path]:
    """Write Markdown archive, JSON snapshot, and self-contained public website."""
    docs_path = Path(docs_dir)
    brief_path = Path(briefings_dir)
    docs_path.mkdir(parents=True, exist_ok=True)
    brief_path.mkdir(parents=True, exist_ok=True)

    md_text = render_markdown(report)
    html_text = render_html_dashboard(report, md_text, recent_archive=recent_archive)

    md_file = brief_path / f"{report.briefing_date}.md"
    json_file = docs_path / "latest.json"
    html_file = docs_path / "index.html"

    md_file.write_text(md_text, encoding="utf-8")
    json_file.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    html_file.write_text(html_text, encoding="utf-8")

    return {"markdown": md_file, "json": json_file, "html": html_file}
