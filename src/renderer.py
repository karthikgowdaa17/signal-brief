"""Render BriefingReport into a clean, reader-first public news website (no backend agent UI)."""

from __future__ import annotations

import html
import json
from pathlib import Path

from .models import BriefingReport, ScoredCluster

_SUBTAG_LABEL = {
    "fastest": "Fastest / Advancing",
    "slowest": "Slowest / Bottleneck",
    "risk": "Risk / Concern",
    "doing": "AI Update",
    "company": "Company Move",
    "industry": "Tech Industry",
    "conflict": "Conflict & Security",
    "politics": "Global Politics",
    "concern": "Global Concern",
    "startup": "Startup & Tech",
    "policy": "Policy",
    "business": "Business",
    "energy": "Energy",
    "markets": "Markets",
    "economy": "Economy",
    "space": "Space",
    "climate": "Climate & Energy",
    "science": "Science",
    "breach": "Data Breach",
    "scam": "Scam Alert",
    "security": "Security",
    "funding": "Funding Round",
    "exit": "M&A / IPO",
    "ev": "Electric Vehicles",
    "autonomy": "Autonomous Tech",
    "mobility": "Mobility",
    "cleantech": "Clean Energy",
    "weather": "Extreme Weather",
    "medical": "Medical Research",
    "wellness": "Health & Wellness",
    "biotech": "Biotech & Trials",
}


def _render_md_item(idx: int, item: ScoredCluster) -> list[str]:
    c = item.cluster
    label = _SUBTAG_LABEL.get(item.sub_tag, item.sub_tag.title())
    sources_md = " · ".join(f"[{u['source']}]({u['url']})" for u in c.all_urls[:3])
    out = [
        f"### {idx}. [{c.headline}]({c.primary_url})",
        f"- **Tag:** `{label}` · **Check:** `{c.verification_status}` · **Sources:** {sources_md}",
    ]
    for p in item.brief_paragraphs:
        out.append(f"\n{p}")
    out.append(f"\n- **Why it matters:** {item.why_it_matters}\n")
    return out


def render_markdown(report: BriefingReport, include_owner_log: bool = True) -> str:
    """Produce a Markdown edition summary (optionally omitting the owner pipeline table)."""
    s = report.stats
    lines = [
        f"# {report.site_title} — {report.briefing_date}",
        "",
        f"> **Published:** {s.get('total_published', 0)} stories across {len(report.sections)} sections · "
        f"**Feeds:** {s.get('feed_count', 0)}",
        "",
        "## Today at a Glance",
        "",
    ]
    for bullet in report.tldr_bullets:
        lines.append(f"- {bullet}")

    for key, items in report.sections.items():
        title = report.beat_labels.get(key, key.title())
        lines.extend(["", f"## {title}", ""])
        if not items:
            lines.append("_No major updates in this section today._")
        for idx, item in enumerate(items, 1):
            lines.extend(_render_md_item(idx, item))

    if include_owner_log:
        lines.extend(
            [
                "## Owner Pipeline Log (Not Shown on Public Website)",
                "",
                "| Stage | Mode | In | Out | Time (ms) | Notes |",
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
    """Render a polished, reader-focused public news publication.

    Deliberately excludes all internal agent names, debug stats, and noise logs
    so visitors experience a clean, trustworthy, high-retention daily news site.
    """
    public_json = json.dumps(report.public_dict(), ensure_ascii=False).replace("</", "<\\/")
    public_md = render_markdown(report, include_owner_log=False)
    md_json = json.dumps(public_md, ensure_ascii=False).replace("</", "<\\/")
    archive_count = len(recent_archive or [])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(report.site_title)} — Daily AI, Tech, World &amp; Markets Brief</title>
  <meta name="description" content="In-depth daily briefings on AI, Technology, Geopolitics, India & Business, Markets, Science & Space, and Cyber Safety." />
  <style>
    :root {{
      --bg: #f6f4ef;
      --surface: #ffffff;
      --surface-alt: #f0ede6;
      --ink: #16181d;
      --ink-soft: #2e3440;
      --muted: #5c6573;
      --rule: #e1ddd3;
      --accent: #0f4c5c;
      --accent-soft: #e6f0f3;
      --fast: #186a4c;
      --fast-bg: #e6f4ee;
      --slow: #92560c;
      --slow-bg: #fbf1df;
      --risk: #9b2626;
      --risk-bg: #fbeaea;
      --conflict: #8a192c;
      --conflict-bg: #fae6ea;
      --tech: #1b4b8a;
      --tech-bg: #e8f0fa;
      --india: #9a4a0a;
      --india-bg: #fcefe2;
      --science: #4b3b8f;
      --science-bg: #efebfa;
      --shadow: 0 2px 12px rgba(22, 24, 29, 0.05);
      --radius: 14px;
    }}
    [data-theme="dark"] {{
      --bg: #0f1216;
      --surface: #171c23;
      --surface-alt: #202731;
      --ink: #eef1f5;
      --ink-soft: #d5dce5;
      --muted: #98a4b3;
      --rule: #2b3441;
      --accent: #63c5da;
      --accent-soft: #163038;
      --fast: #6ed6a7;
      --fast-bg: #163026;
      --slow: #f3bd63;
      --slow-bg: #362814;
      --risk: #f28b8c;
      --risk-bg: #3a1d1f;
      --conflict: #f58ba0;
      --conflict-bg: #3a1b24;
      --tech: #7db5f5;
      --tech-bg: #182a40;
      --india: #f2ab6d;
      --india-bg: #352414;
      --science: #b2a2f7;
      --science-bg: #252040;
      --shadow: 0 8px 24px rgba(0, 0, 0, 0.36);
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      line-height: 1.62;
      -webkit-font-smoothing: antialiased;
    }}
    .container {{
      max-width: 1240px;
      margin: 0 auto;
      padding: 0 20px;
    }}
    /* Masthead */
    .masthead {{
      background: var(--surface);
      border-bottom: 1px solid var(--rule);
      padding: 18px 0 14px;
    }}
    .masthead-meta {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 11.5px;
      text-transform: uppercase;
      letter-spacing: 0.09em;
      color: var(--muted);
      font-weight: 700;
      gap: 10px;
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
      font-size: clamp(32px, 5vw, 48px);
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.02;
      cursor: pointer;
    }}
    .brand span {{ color: var(--accent); }}
    .tagline {{
      margin: 5px 0 0;
      color: var(--muted);
      font-size: 14px;
      max-width: 660px;
    }}
    .top-actions {{
      display: flex;
      gap: 8px;
      align-items: center;
    }}
    .btn {{
      border: 1px solid var(--rule);
      background: var(--surface);
      color: var(--ink);
      padding: 7px 12px;
      border-radius: 9px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.14s, border-color 0.14s;
    }}
    .btn:hover {{
      border-color: var(--accent);
      background: var(--surface-alt);
    }}
    .btn-accent {{
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }}
    [data-theme="dark"] .btn-accent {{ color: #0b1417; }}

    /* Sticky Navigation */
    .nav-bar {{
      position: sticky;
      top: 0;
      z-index: 30;
      background: var(--surface);
      border-bottom: 2px solid var(--ink);
    }}
    .nav-inner {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 9px 0;
      flex-wrap: wrap;
    }}
    .tabs {{
      display: flex;
      gap: 4px;
      flex-wrap: wrap;
      align-items: center;
    }}
    .tab {{
      border: 0;
      background: transparent;
      color: var(--muted);
      font-size: 13px;
      font-weight: 700;
      padding: 6px 11px;
      border-radius: 8px;
      cursor: pointer;
      white-space: nowrap;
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

    /* Highlight Ticker */
    .ticker-wrap {{
      background: var(--surface-alt);
      border-bottom: 1px solid var(--rule);
      padding: 8px 0;
      overflow: hidden;
    }}
    .ticker-inner {{
      display: flex;
      align-items: center;
      gap: 14px;
      font-size: 13px;
    }}
    .ticker-label {{
      background: var(--risk);
      color: #ffffff;
      font-size: 10.5px;
      font-weight: 800;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      padding: 3px 8px;
      border-radius: 6px;
      flex-shrink: 0;
    }}
    .ticker-links {{
      display: flex;
      gap: 20px;
      overflow-x: auto;
      scrollbar-width: none;
      white-space: nowrap;
    }}
    .ticker-links::-webkit-scrollbar {{ display: none; }}
    .ticker-item {{
      color: var(--ink-soft);
      cursor: pointer;
      font-weight: 600;
    }}
    .ticker-item:hover {{ color: var(--accent); text-decoration: underline; }}

    /* Front Page Layout */
    main {{ padding: 26px 0 72px; }}
    .hero-grid {{
      display: grid;
      grid-template-columns: 1.55fr 1fr;
      gap: 22px;
      margin-bottom: 34px;
    }}
    .lead-card {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-top: 4px solid var(--accent);
      border-radius: var(--radius);
      padding: 26px 28px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .kicker {{
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.09em;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 9px;
    }}
    .lead-card h2 {{
      margin: 0 0 14px;
      font-family: Georgia, "Iowan Old Style", serif;
      font-size: clamp(25px, 3.2vw, 34px);
      line-height: 1.2;
      letter-spacing: -0.02em;
    }}
    .lead-card h2 a {{
      color: var(--ink);
      text-decoration: none;
    }}
    .lead-card h2 a:hover {{ color: var(--accent); }}
    .brief-paras p {{
      margin: 0 0 12px;
      font-size: 15px;
      color: var(--ink-soft);
      line-height: 1.65;
    }}
    .why-box {{
      margin-top: 10px;
      padding: 11px 14px;
      background: var(--surface-alt);
      border-left: 3px solid var(--accent);
      border-radius: 8px;
      font-size: 13.5px;
      color: var(--ink);
    }}
    .why-box strong {{ color: var(--accent); }}

    .sidebar-panel {{
      display: grid;
      gap: 16px;
      align-content: start;
    }}
    .glance-box {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: var(--radius);
      padding: 20px 22px;
      box-shadow: var(--shadow);
    }}
    .glance-box h3 {{
      margin: 0 0 12px;
      font-size: 12px;
      letter-spacing: 0.09em;
      text-transform: uppercase;
      color: var(--accent);
      border-bottom: 1px solid var(--rule);
      padding-bottom: 8px;
    }}
    .glance-list {{
      list-style: none;
      margin: 0;
      padding: 0;
      display: grid;
      gap: 12px;
    }}
    .glance-list li {{
      font-size: 13.8px;
      line-height: 1.45;
      padding-left: 11px;
      border-left: 2.5px solid var(--accent);
    }}
    .trending-list {{
      list-style: none;
      margin: 0;
      padding: 0;
      display: grid;
      gap: 11px;
    }}
    .trending-item {{
      display: grid;
      grid-template-columns: 26px 1fr;
      gap: 10px;
      align-items: start;
      cursor: pointer;
    }}
    .trending-num {{
      font-family: Georgia, serif;
      font-size: 20px;
      font-weight: 700;
      color: var(--accent);
      line-height: 1.1;
    }}
    .trending-title {{
      font-size: 13.6px;
      font-weight: 650;
      line-height: 1.38;
      color: var(--ink);
    }}
    .trending-item:hover .trending-title {{
      color: var(--accent);
      text-decoration: underline;
    }}
    .trending-src {{
      font-size: 11.5px;
      color: var(--muted);
      margin-top: 2px;
    }}

    /* Section Headings */
    .sec-head {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
      margin: 38px 0 16px;
      padding-bottom: 8px;
      border-bottom: 2px solid var(--ink);
      flex-wrap: wrap;
    }}
    .sec-head h2 {{
      margin: 0;
      font-family: Georgia, "Iowan Old Style", serif;
      font-size: 27px;
      letter-spacing: -0.02em;
    }}
    .sec-sub {{
      font-size: 13px;
      color: var(--muted);
    }}

    /* AI Reality Check */
    .ai-matrix {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 14px;
      margin-bottom: 18px;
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
      font-size: 11.5px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      margin-bottom: 10px;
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
    .matrix-link {{
      font-size: 13.5px;
      font-weight: 650;
      line-height: 1.38;
      cursor: pointer;
      color: var(--ink);
    }}
    .matrix-link:hover {{ color: var(--accent); text-decoration: underline; }}
    .matrix-src {{ font-size: 11.5px; color: var(--muted); margin-top: 2px; }}

    /* Story Cards */
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 16px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--rule);
      border-radius: var(--radius);
      padding: 20px 22px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
    }}
    .card.conflict-card {{ border-left: 4px solid var(--conflict); }}
    .badges {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 9px;
      align-items: center;
    }}
    .badge {{
      font-size: 10.8px;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      letter-spacing: 0.02em;
    }}
    .b-fastest {{ background: var(--fast-bg); color: var(--fast); }}
    .b-slowest {{ background: var(--slow-bg); color: var(--slow); }}
    .b-risk, .b-breach, .b-scam {{ background: var(--risk-bg); color: var(--risk); }}
    .b-doing, .b-politics, .b-security {{ background: var(--accent-soft); color: var(--accent); }}
    .b-company, .b-industry, .b-markets, .b-economy {{ background: var(--tech-bg); color: var(--tech); }}
    .b-conflict {{ background: var(--conflict-bg); color: var(--conflict); }}
    .b-concern, .b-energy {{ background: var(--slow-bg); color: var(--slow); }}
    .b-startup, .b-policy, .b-business, .b-funding, .b-exit {{ background: var(--india-bg); color: var(--india); }}
    .b-space, .b-science, .b-climate, .b-cleantech, .b-biotech {{ background: var(--science-bg); color: var(--science); }}
    .b-ev, .b-autonomy, .b-mobility, .b-wellness {{ background: var(--fast-bg); color: var(--fast); }}
    .b-weather, .b-medical {{ background: var(--slow-bg); color: var(--slow); }}
    .b-verified {{ background: var(--fast-bg); color: var(--fast); }}
    .b-neutral {{ background: var(--surface-alt); color: var(--muted); }}
    .sec-more {{
      border: 1px solid var(--rule);
      background: var(--surface);
      color: var(--accent);
      font-size: 12.5px;
      font-weight: 700;
      padding: 5px 11px;
      border-radius: 999px;
      cursor: pointer;
      white-space: nowrap;
    }}
    .sec-more:hover {{
      border-color: var(--accent);
      background: var(--accent-soft);
    }}

    .card h3 {{
      margin: 0 0 10px;
      font-size: 19px;
      line-height: 1.32;
      font-family: Georgia, "Iowan Old Style", serif;
    }}
    .card h3 a {{
      color: var(--ink);
      text-decoration: none;
    }}
    .card h3 a:hover {{ color: var(--accent); }}
    .card .brief-paras p {{
      font-size: 14px;
      color: var(--ink-soft);
      margin: 0 0 9px;
    }}
    .card-actions {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-top: auto;
      padding-top: 12px;
      border-top: 1px solid var(--rule);
      flex-wrap: wrap;
      font-size: 12.2px;
      color: var(--muted);
    }}
    .action-group {{
      display: flex;
      gap: 8px;
      align-items: center;
    }}
    .link-btn {{
      background: transparent;
      border: 0;
      color: var(--accent);
      font-size: 12.5px;
      font-weight: 700;
      cursor: pointer;
      padding: 2px 0;
      text-decoration: none;
    }}
    .link-btn:hover {{ text-decoration: underline; }}
    .save-btn {{
      border: 1px solid var(--rule);
      background: transparent;
      color: var(--muted);
      border-radius: 7px;
      padding: 3px 8px;
      font-size: 11.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    .save-btn.saved {{
      background: var(--accent-soft);
      color: var(--accent);
      border-color: var(--accent);
    }}

    /* Reader Modal */
    .modal-backdrop {{
      position: fixed;
      inset: 0;
      background: rgba(10, 14, 20, 0.62);
      z-index: 60;
      display: none;
      align-items: center;
      justify-content: center;
      padding: 18px;
      backdrop-filter: blur(3px);
    }}
    .modal-backdrop.open {{ display: flex; }}
    .modal {{
      background: var(--surface);
      color: var(--ink);
      border: 1px solid var(--rule);
      border-radius: 16px;
      max-width: 760px;
      width: 100%;
      max-height: 90vh;
      overflow-y: auto;
      padding: 28px 32px;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35);
      position: relative;
    }}
    .modal-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 14px;
    }}
    .modal h2 {{
      margin: 0 0 14px;
      font-family: Georgia, "Iowan Old Style", serif;
      font-size: clamp(23px, 3vw, 30px);
      line-height: 1.24;
    }}
    .modal-body p {{
      font-size: 16px;
      line-height: 1.72;
      color: var(--ink-soft);
      margin: 0 0 14px;
    }}
    .modal-points {{
      background: var(--surface-alt);
      border-radius: 10px;
      padding: 14px 18px;
      margin: 18px 0;
    }}
    .modal-points h4 {{
      margin: 0 0 8px;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--accent);
    }}
    .modal-points ul {{
      margin: 0;
      padding-left: 18px;
      font-size: 14px;
    }}
    .modal-points li {{ margin: 5px 0; }}
    .modal-foot {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-top: 22px;
      padding-top: 16px;
      border-top: 1px solid var(--rule);
      flex-wrap: wrap;
    }}
    .watch-label {{
      font-size: 11.5px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.09em;
      color: var(--conflict);
      margin: 8px 0 10px;
    }}
    .empty {{
      background: var(--surface);
      border: 1px dashed var(--rule);
      border-radius: var(--radius);
      padding: 32px;
      text-align: center;
      color: var(--muted);
    }}
    footer {{
      border-top: 1px solid var(--rule);
      background: var(--surface);
      padding: 24px 0;
      font-size: 12.5px;
      color: var(--muted);
    }}
    .foot-inner {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }}
    @media (max-width: 960px) {{
      .hero-grid, .ai-matrix, .grid-2 {{ grid-template-columns: 1fr; }}
      .search {{ width: 100%; min-width: 0; }}
      .modal {{ padding: 22px 20px; }}
    }}
  </style>
</head>
<body>
  <header class="masthead">
    <div class="container">
      <div class="masthead-meta">
        <span>Edition · {html.escape(report.briefing_date)}</span>
        <span id="editionMeta"></span>
      </div>
      <div class="brand-row">
        <div>
          <h1 class="brand" id="homeBrand">{html.escape(report.site_title)}<span>.</span></h1>
          <p class="tagline">{html.escape(report.site_tagline)}</p>
        </div>
        <div class="top-actions">
          <button class="btn" id="copyMdBtn" type="button">Copy Summary</button>
          <button class="btn" id="themeBtn" type="button">Dark / Light</button>
        </div>
      </div>
    </div>
  </header>

  <nav class="nav-bar">
    <div class="container nav-inner">
      <div class="tabs" id="tabs"></div>
      <input class="search" id="searchBox" type="search" placeholder="Search stories, companies, topics…" />
    </div>
  </nav>

  <div class="ticker-wrap">
    <div class="container ticker-inner">
      <span class="ticker-label">Top Briefs</span>
      <div class="ticker-links" id="ticker"></div>
    </div>
  </div>

  <main class="container" id="main"></main>

  <footer>
    <div class="container foot-inner">
      <span><strong>{html.escape(report.site_title)}</strong> — Short original AI summaries with direct links to publishers for full reporting.</span>
      <span id="footerMeta">Scheduled daily before 7:30 AM IST</span>
    </div>
  </footer>

  <!-- Distraction-free Story Reader Modal -->
  <div class="modal-backdrop" id="modalBackdrop" role="dialog" aria-modal="true">
    <div class="modal" id="modalContent"></div>
  </div>

  <script>
    const DATA = {public_json};
    const MARKDOWN = {md_json};
    const ARCHIVE_COUNT = {archive_count};
    const THEME_KEY = "pulsebrief_theme";
    const SAVED_KEY = "pulsebrief_saved_ids";

    const SECTION_ORDER = [
      "ai", "tech", "world", "india", "markets", "startups",
      "auto", "climate", "science", "health", "cyber"
    ];
    const SECTION_SHORT = {{
      ai: "AI Pulse",
      tech: "Tech",
      world: "World",
      india: "India",
      markets: "Markets",
      startups: "Startups",
      auto: "Auto & EVs",
      climate: "Climate",
      science: "Science",
      health: "Health",
      cyber: "Cyber"
    }};
    const SECTION_SUB = {{
      ai: "What AI is doing, fastest breakthroughs, slowest bottlenecks & real-world risks",
      tech: "Big Tech moves, chips, launches & industry shifts",
      world: "Global politics, diplomacy, trade tensions & active conflicts",
      india: "Indian economy, business, startups, policy & national updates",
      markets: "Global economy, inflation, energy, interest rates & market moves",
      startups: "Venture funding rounds, founders, acquisitions & IPO pipeline",
      auto: "Electric vehicles, Tesla, autonomous driving & future mobility",
      climate: "Clean energy, renewables, power grids & extreme weather",
      science: "Space exploration, physics, quantum & major discoveries",
      health: "Medical breakthroughs, sleep, longevity, nutrition & biotech",
      cyber: "Data breaches, online scams, vulnerabilities & digital safety"
    }};
    const TAG_LABELS = {{
      fastest: "Fastest / Advancing",
      slowest: "Slowest / Bottleneck",
      risk: "Risk / Concern",
      doing: "AI Update",
      company: "Company Move",
      industry: "Tech Industry",
      conflict: "Conflict & Security",
      politics: "Global Politics",
      concern: "Global Concern",
      startup: "Startup & Tech",
      funding: "Funding Round",
      exit: "M&A / IPO",
      policy: "Policy",
      business: "Business",
      energy: "Energy",
      markets: "Markets",
      economy: "Economy",
      ev: "Electric Vehicles",
      autonomy: "Autonomous Tech",
      mobility: "Mobility",
      cleantech: "Clean Energy",
      weather: "Extreme Weather",
      space: "Space",
      climate: "Climate & Energy",
      science: "Science",
      medical: "Medical Research",
      wellness: "Health & Wellness",
      biotech: "Biotech & Trials",
      breach: "Data Breach",
      scam: "Scam Alert",
      security: "Security"
    }};

    const ALL_STORIES = SECTION_ORDER.flatMap(k => DATA.sections[k] || []);
    const STORY_BY_ID = Object.fromEntries(ALL_STORIES.map(s => [s.cluster.cluster_id, s]));
    const savedSet = new Set(JSON.parse(localStorage.getItem(SAVED_KEY) || "[]"));

    let activeTab = "front";
    let query = "";
    let currentModalId = null;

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
      const hay = [
        c.headline,
        ...(item.brief_paragraphs || []),
        item.why_it_matters,
        c.sources.join(" "),
        item.beat,
        item.sub_tag
      ].join(" ").toLowerCase();
      return hay.includes(query);
    }}

    function verifyBadge(c) {{
      if (c.verification_status === "multi-source")
        return `<span class="badge b-verified">${{c.source_count}} sources</span>`;
      if (c.verification_status === "primary-source")
        return `<span class="badge b-verified">Primary source</span>`;
      return "";
    }}

    function saveBtnHtml(id) {{
      const saved = savedSet.has(id);
      return `<button class="save-btn ${{saved ? "saved" : ""}}" data-save="${{esc(id)}}" type="button">${{saved ? "Saved" : "Save"}}</button>`;
    }}

    function renderTabs() {{
      const tabs = [
        ["front", "Top Stories"],
        ...SECTION_ORDER.filter(k => (DATA.sections[k] || []).length > 0).map(k => [k, SECTION_SHORT[k]]),
        ["saved", `Saved (${{savedSet.size}})`]
      ];
      document.getElementById("tabs").innerHTML = tabs.map(([key, label]) =>
        `<button class="tab ${{activeTab === key ? "active" : ""}}" data-tab="${{esc(key)}}" type="button">${{esc(label)}}</button>`
      ).join("");
      document.querySelectorAll("#tabs .tab").forEach(btn => {{
        btn.addEventListener("click", () => {{
          activeTab = btn.dataset.tab;
          renderTabs();
          render();
          window.scrollTo({{ top: 0, behavior: "smooth" }});
        }});
      }});
    }}

    function renderTicker() {{
      const top = [...ALL_STORIES]
        .sort((a, b) => b.relevance_score - a.relevance_score)
        .slice(0, 6);
      document.getElementById("ticker").innerHTML = top
        .map(s => `<span class="ticker-item" data-open="${{esc(s.cluster.cluster_id)}}">${{esc(s.cluster.headline)}}</span>`)
        .join(`<span style="color:var(--muted)">•</span>`);
      bindOpenButtons(document.getElementById("ticker"));
    }}

    function renderCard(item, extraClass = "") {{
      const c = item.cluster;
      const paras = (item.brief_paragraphs || [c.neutral_summary]).slice(0, 2);
      const tagLabel = TAG_LABELS[item.sub_tag] || item.sub_tag;
      return `
        <article class="card ${{extraClass}}">
          <div class="badges">
            <span class="badge b-${{esc(item.sub_tag)}}">${{esc(tagLabel)}}</span>
            ${{verifyBadge(c)}}
            <span class="badge b-neutral">Short summary</span>
          </div>
          <h3><a href="${{esc(c.primary_url)}}" target="_blank" rel="noopener">${{esc(c.headline)}}</a></h3>
          <div class="brief-paras">${{paras.map(p => `<p>${{esc(p)}}</p>`).join("")}}</div>
          <div class="why-box"><strong>Why it matters:</strong> ${{esc(item.why_it_matters)}}</div>
          <div class="card-actions">
            <span>${{esc(c.sources[0])}} · ${{timeAgo(c.published_at)}}</span>
            <div class="action-group">
              ${{saveBtnHtml(c.cluster_id)}}
              <button class="link-btn" data-open="${{esc(c.cluster_id)}}" type="button">Quick brief</button>
              <a class="link-btn" href="${{esc(c.primary_url)}}" target="_blank" rel="noopener">Read article →</a>
            </div>
          </div>
        </article>
      `;
    }}

    function renderHero() {{
      const ranked = [...ALL_STORIES].filter(matchQ).sort((a, b) => b.relevance_score - a.relevance_score);
      const lead = ranked[0];
      if (!lead) return "";
      const c = lead.cluster;
      const trending = ranked.slice(1, 6);
      return `
        <section class="hero-grid">
          <article class="lead-card">
            <div>
              <div class="kicker">Top Story · ${{esc(DATA.beat_labels[lead.beat] || lead.beat)}} · ${{esc(TAG_LABELS[lead.sub_tag] || "")}}</div>
              <h2><a href="${{esc(c.primary_url)}}" target="_blank" rel="noopener">${{esc(c.headline)}}</a></h2>
              <div class="brief-paras">
                ${{(lead.brief_paragraphs || [c.neutral_summary]).map(p => `<p>${{esc(p)}}</p>`).join("")}}
              </div>
              <div class="why-box"><strong>Why it matters:</strong> ${{esc(lead.why_it_matters)}}</div>
            </div>
            <div class="card-actions" style="border-top:0;padding-top:16px;margin-top:8px">
              <span>${{esc(c.sources.slice(0, 2).join(" · "))}} · ${{timeAgo(c.published_at)}}</span>
              <div class="action-group">
                ${{saveBtnHtml(c.cluster_id)}}
                <button class="btn btn-accent" data-open="${{esc(c.cluster_id)}}" type="button">Open Full Brief</button>
                <a class="btn" href="${{esc(c.primary_url)}}" target="_blank" rel="noopener" style="text-decoration:none">Full Article →</a>
              </div>
            </div>
          </article>

          <aside class="sidebar-panel">
            <div class="glance-box">
              <h3>What's Happening Right Now</h3>
              <ul class="glance-list">${{DATA.tldr_bullets.map(b => `<li>${{esc(b)}}</li>`).join("")}}</ul>
            </div>
            <div class="glance-box">
              <h3>Trending Stories</h3>
              <ol class="trending-list">
                ${{trending.map((s, i) => `
                  <li class="trending-item" data-open="${{esc(s.cluster.cluster_id)}}">
                    <span class="trending-num">${{i + 1}}</span>
                    <div>
                      <div class="trending-title">${{esc(s.cluster.headline)}}</div>
                      <div class="trending-src">${{esc(SECTION_SHORT[s.beat] || s.beat)}} · ${{esc(s.cluster.sources[0])}}</div>
                    </div>
                  </li>
                `).join("")}}
              </ol>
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
              <div class="matrix-title">${{esc(title)}}</div>
              ${{list.length
                ? `<ul class="matrix-list">${{list.slice(0, 3).map(i => `
                    <li>
                      <div class="matrix-link" data-open="${{esc(i.cluster.cluster_id)}}">${{esc(i.cluster.headline)}}</div>
                      <div class="matrix-src">${{esc(i.cluster.sources[0])}} · ${{timeAgo(i.cluster.published_at)}}</div>
                    </li>
                  `).join("")}}</ul>`
                : `<div class="matrix-src">No major updates in this lane today.</div>`}}
            </div>
          `).join("")}}
        </div>
      `;
    }}

    function renderSection(key, limit = 99) {{
      const raw = (DATA.sections[key] || []).filter(matchQ);
      if (!raw.length && activeTab === "front") return "";
      const items = raw.slice(0, limit);
      const title = DATA.beat_labels[key] || SECTION_SHORT[key] || key;
      const sub = SECTION_SUB[key] || "";
      let body = "";

      if (key === "ai") body += renderAiMatrix(raw);
      if (key === "world") {{
        const conflicts = items.filter(i => i.sub_tag === "conflict");
        const rest = items.filter(i => i.sub_tag !== "conflict");
        if (conflicts.length) {{
          body += `<div class="watch-label">Conflict &amp; Security Watch</div>`;
          body += `<div class="grid-2" style="margin-bottom:16px">${{conflicts.map(i => renderCard(i, "conflict-card")).join("")}}</div>`;
        }}
        if (rest.length) body += `<div class="grid-2">${{rest.map(i => renderCard(i)).join("")}}</div>`;
      }} else {{
        body += items.length
          ? `<div class="grid-2">${{items.map(i => renderCard(i)).join("")}}</div>`
          : `<div class="empty">No stories match your filter in this section.</div>`;
      }}

      return `
        <section>
          <div class="sec-head">
            <h2>${{esc(title)}}</h2>
            <span class="sec-sub">${{esc(sub)}}</span>
          </div>
          ${{body}}
        </section>
      `;
    }}

    function renderSaved() {{
      const savedItems = ALL_STORIES.filter(s => savedSet.has(s.cluster.cluster_id) && matchQ(s));
      return `
        <section>
          <div class="sec-head">
            <h2>Your Saved Reading List</h2>
            <span class="sec-sub">Saved privately in this browser for later reading</span>
          </div>
          ${{savedItems.length
            ? `<div class="grid-2">${{savedItems.map(i => renderCard(i)).join("")}}</div>`
            : `<div class="empty">No saved stories yet. Click <strong>Save</strong> on any story to keep it here for later.</div>`}}
        </section>
      `;
    }}

    function openModal(id) {{
      const item = STORY_BY_ID[id];
      if (!item) return;
      currentModalId = id;
      const c = item.cluster;
      const idx = ALL_STORIES.findIndex(s => s.cluster.cluster_id === id);
      const prev = idx > 0 ? ALL_STORIES[idx - 1].cluster.cluster_id : null;
      const next = idx < ALL_STORIES.length - 1 ? ALL_STORIES[idx + 1].cluster.cluster_id : null;
      const sources = c.all_urls.slice(0, 3)
        .map(u => `<a class="link-btn" href="${{esc(u.url)}}" target="_blank" rel="noopener">${{esc(u.source)}}</a>`)
        .join(" · ");

      const box = document.getElementById("modalContent");
      box.innerHTML = `
        <div class="modal-top">
          <div class="badges" style="margin:0">
            <span class="badge b-${{esc(item.sub_tag)}}">${{esc(TAG_LABELS[item.sub_tag] || item.sub_tag)}}</span>
            ${{verifyBadge(c)}}
            <span class="badge b-neutral">${{esc(DATA.beat_labels[item.beat] || item.beat)}}</span>
          </div>
          <button class="btn" id="closeModalBtn" type="button">Close ✕</button>
        </div>
        <h2>${{esc(c.headline)}}</h2>
        <div style="font-size:13px;color:var(--muted);margin-bottom:18px">
          ${{sources}} · Published ${{timeAgo(c.published_at)}} · ${{item.read_minutes}} min brief
        </div>
        <div class="modal-body">
          ${{(item.brief_paragraphs || [c.neutral_summary]).map(p => `<p>${{esc(p)}}</p>`).join("")}}
        </div>
        <div class="why-box" style="margin-top:16px"><strong>Why it matters:</strong> ${{esc(item.why_it_matters)}}</div>
        ${{(item.key_points || []).length ? `
          <div class="modal-points">
            <h4>Key Takeaways</h4>
            <ul>${{item.key_points.map(pt => `<li>${{esc(pt)}}</li>`).join("")}}</ul>
          </div>
        ` : ""}}
        <div class="modal-foot">
          <div class="action-group">
            ${{prev ? `<button class="btn" data-open="${{esc(prev)}}" type="button">← Previous</button>` : ""}}
            ${{next ? `<button class="btn" data-open="${{esc(next)}}" type="button">Next →</button>` : ""}}
          </div>
          <div class="action-group">
            ${{saveBtnHtml(c.cluster_id)}}
            <a class="btn btn-accent" href="${{esc(c.primary_url)}}" target="_blank" rel="noopener" style="text-decoration:none">Read Full Article →</a>
          </div>
        </div>
      `;
      document.getElementById("modalBackdrop").classList.add("open");
      document.body.style.overflow = "hidden";
      document.getElementById("closeModalBtn").addEventListener("click", closeModal);
      bindSaveButtons(box);
      bindOpenButtons(box);
    }}

    function closeModal() {{
      currentModalId = null;
      document.getElementById("modalBackdrop").classList.remove("open");
      document.body.style.overflow = "";
    }}

    function bindSaveButtons(scope) {{
      scope.querySelectorAll("[data-save]").forEach(btn => {{
        btn.addEventListener("click", e => {{
          e.stopPropagation();
          const id = btn.dataset.save;
          if (savedSet.has(id)) savedSet.delete(id);
          else savedSet.add(id);
          localStorage.setItem(SAVED_KEY, JSON.stringify([...savedSet]));
          renderTabs();
          if (activeTab === "saved") render();
          else {{
            const saved = savedSet.has(id);
            document.querySelectorAll(`[data-save="${{id}}"]`).forEach(b => {{
              b.classList.toggle("saved", saved);
              b.textContent = saved ? "Saved" : "Save";
            }});
          }}
        }});
      }});
    }}

    function bindOpenButtons(scope) {{
      scope.querySelectorAll("[data-open]").forEach(el => {{
        el.addEventListener("click", () => openModal(el.dataset.open));
      }});
    }}

    function render() {{
      const main = document.getElementById("main");
      if (activeTab === "front") {{
        main.innerHTML = renderHero()
          + SECTION_ORDER.map(key => renderSection(key, 6)).join("");
      }} else if (activeTab === "saved") {{
        main.innerHTML = renderSaved();
      }} else {{
        main.innerHTML = renderSection(activeTab, 99);
      }}
      main.querySelectorAll("[data-goto]").forEach(btn => {{
        btn.addEventListener("click", () => {{
          activeTab = btn.dataset.goto;
          renderTabs();
          render();
          window.scrollTo({{ top: 0, behavior: "smooth" }});
        }});
      }});
      bindSaveButtons(main);
      bindOpenButtons(main);
    }}

    document.getElementById("editionMeta").textContent =
      `${{DATA.stats.total_published}} curated stories · Updated ${{timeAgo(DATA.generated_at)}}`;
    if (ARCHIVE_COUNT > 1) {{
      document.getElementById("footerMeta").textContent =
        `Daily editions archived: ${{ARCHIVE_COUNT}} · Refreshes every morning at 7:30 AM IST`;
    }}

    document.getElementById("homeBrand").addEventListener("click", () => {{
      activeTab = "front";
      query = "";
      document.getElementById("searchBox").value = "";
      renderTabs();
      render();
      window.scrollTo({{ top: 0, behavior: "smooth" }});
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
        setTimeout(() => (e.target.textContent = "Copy Summary"), 1500);
      }} catch {{
        e.target.textContent = "Unavailable";
      }}
    }});

    document.getElementById("modalBackdrop").addEventListener("click", e => {{
      if (e.target.id === "modalBackdrop") closeModal();
    }});

    document.addEventListener("keydown", e => {{
      if (e.key === "Escape" && currentModalId) closeModal();
    }});

    renderTabs();
    renderTicker();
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
    """Write Markdown archive, reader-facing JSON snapshot, and public website HTML."""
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
    # Public website JSON stays clean & reader-only (no internal agent logs)
    json_file.write_text(json.dumps(report.public_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    html_file.write_text(html_text, encoding="utf-8")

    return {"markdown": md_file, "json": json_file, "html": html_file}
