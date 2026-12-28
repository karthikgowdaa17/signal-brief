"""Render BriefingReport into Markdown, Telegram HTML, and a self-contained web dashboard."""

from __future__ import annotations

import html
import json
from pathlib import Path

from .models import BriefingReport


def render_markdown(report: BriefingReport) -> str:
    """Produce a clean Markdown archive entry for briefings/YYYY-MM-DD.md."""
    lines = [
        f"# Signal Brief — {report.briefing_date}",
        "",
        f"> **Mode:** `{report.llm_mode}` · **Read time:** ~{report.estimated_read_minutes} min · "
        f"**Noise cut:** {report.stats['noise_reduction_pct']}% "
        f"({report.stats['raw_collected']} collected → {report.stats['top_signals'] + report.stats['learning_picks']} kept)",
        "",
        "## 30-Second TL;DR",
        "",
    ]
    for bullet in report.tldr_bullets:
        lines.append(f"- {bullet}")

    lines.extend(["", "## Top Signals", ""])
    if not report.top_signals:
        lines.append("_No news items crossed your relevance threshold today._")
    for idx, item in enumerate(report.top_signals, 1):
        c = item.cluster
        badge = f"`{c.verification_status}`"
        sources_md = " · ".join(f"[{u['source']}]({u['url']})" for u in c.all_urls[:3])
        lines.extend(
            [
                f"### {idx}. [{c.headline}]({c.primary_url})",
                f"- **Score:** {item.relevance_score}/10 · **Check:** {badge} · **Sources:** {sources_md}",
                f"- **Summary:** {c.neutral_summary}",
                f"- **Why it matters:** {item.why_it_matters}",
                "",
            ]
        )

    lines.extend(["## Worth Learning Today", ""])
    if not report.learning_picks:
        lines.append("_No learning deep-dives matched today._")
    for idx, item in enumerate(report.learning_picks, 1):
        c = item.cluster
        lines.extend(
            [
                f"### {idx}. [{c.headline}]({c.primary_url})",
                f"- **Score:** {item.relevance_score}/10 · **Source:** {c.sources[0]} · **Est. read:** ~{item.read_minutes} min",
                f"- **Takeaway:** {item.learning_takeaway}",
                f"- **Summary:** {c.neutral_summary}",
                "",
            ]
        )

    lines.extend(["## Noise Filtered Out", ""])
    for item in report.filtered_noise[:15]:
        lines.append(f"- ~~{item.cluster.headline}~~ — _{item.decision_reason}_")

    lines.extend(
        [
            "",
            "## Agent Pipeline Log",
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


def render_telegram_html(report: BriefingReport) -> str:
    """Compact Telegram HTML message (safe under the 4096-character limit)."""
    esc = html.escape
    parts = [
        f"<b>Signal Brief — {esc(report.briefing_date)}</b>",
        f"<i>~{report.estimated_read_minutes} min read · Cut {report.stats['noise_reduction_pct']}% noise ({report.stats['raw_collected']} → {report.stats['top_signals'] + report.stats['learning_picks']})</i>",
        "",
        "<b>TL;DR</b>",
    ]
    for b in report.tldr_bullets[:3]:
        parts.append(f"• {esc(b)}")

    if report.top_signals:
        parts.extend(["", "<b>Top Signals</b>"])
        for idx, item in enumerate(report.top_signals[:5], 1):
            c = item.cluster
            parts.append(
                f"{idx}. <a href=\"{esc(c.primary_url, quote=True)}\">{esc(c.headline)}</a>"
                f"\n   <i>{esc(c.verification_status)} · {item.relevance_score}/10 — {esc(item.why_it_matters)}</i>"
            )

    if report.learning_picks:
        parts.extend(["", "<b>Worth Learning</b>"])
        for item in report.learning_picks[:2]:
            c = item.cluster
            parts.append(
                f"• <a href=\"{esc(c.primary_url, quote=True)}\">{esc(c.headline)}</a>"
                f"\n   <i>{esc(item.learning_takeaway)}</i>"
            )
    return "\n".join(parts)


def render_html_dashboard(
    report: BriefingReport,
    markdown_text: str,
    recent_archive: list[dict] | None = None,
) -> str:
    """Build a calm, self-contained editorial dashboard with zero external CDN calls."""
    data_json = json.dumps(report.to_dict(), ensure_ascii=False).replace("</", "<\\/")
    md_json = json.dumps(markdown_text, ensure_ascii=False).replace("</", "<\\/")
    archive_json = json.dumps(recent_archive or [], ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Signal Brief — {html.escape(report.briefing_date)}</title>
  <style>
    :root {{
      --bg: #f6f4ef;
      --surface: #ffffff;
      --surface-soft: #efebe2;
      --text: #1c1f24;
      --muted: #5d6470;
      --border: #e2ddd2;
      --accent: #0f5f5c;
      --accent-soft: #e3f1f0;
      --sage: #246a49;
      --sage-bg: #e7f4ec;
      --amber: #8a5a12;
      --amber-bg: #fbf1df;
      --slate-bg: #eef0f3;
      --danger: #9a3412;
      --danger-bg: #fdece6;
      --shadow: 0 2px 10px rgba(28, 31, 36, 0.05);
      --radius: 14px;
    }}
    [data-theme="dark"] {{
      --bg: #121519;
      --surface: #1b2027;
      --surface-soft: #232a33;
      --text: #e9edf2;
      --muted: #98a2b3;
      --border: #2c3540;
      --accent: #4ecdc4;
      --accent-soft: #173436;
      --sage: #6fd39e;
      --sage-bg: #183024;
      --amber: #f2be6b;
      --amber-bg: #352915;
      --slate-bg: #252d38;
      --danger: #f59a7a;
      --danger-bg: #3a2018;
      --shadow: 0 4px 16px rgba(0, 0, 0, 0.28);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.58;
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{
      max-width: 960px;
      margin: 0 auto;
      padding: 28px 18px 64px;
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
      padding-bottom: 20px;
      border-bottom: 1px solid var(--border);
    }}
    .eyebrow {{
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--accent);
      font-weight: 700;
    }}
    h1 {{
      margin: 4px 0 6px;
      font-size: 32px;
      letter-spacing: -0.025em;
      font-family: Georgia, "Iowan Old Style", "Times New Roman", serif;
    }}
    .meta {{
      font-size: 14px;
      color: var(--muted);
    }}
    .header-actions {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
    }}
    button.btn {{
      appearance: none;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      padding: 8px 13px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.15s, border-color 0.15s;
    }}
    button.btn:hover {{
      border-color: var(--accent);
      background: var(--surface-soft);
    }}
    button.btn-primary {{
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }}
    [data-theme="dark"] button.btn-primary {{
      color: #0e1718;
    }}
    .funnel {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 12px;
      margin: 22px 0;
    }}
    .stat-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px 16px;
      box-shadow: var(--shadow);
    }}
    .stat-label {{
      font-size: 12px;
      color: var(--muted);
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .stat-value {{
      font-size: 26px;
      font-weight: 750;
      margin-top: 2px;
      color: var(--text);
      letter-spacing: -0.02em;
    }}
    .stat-sub {{
      font-size: 12px;
      color: var(--muted);
    }}
    .tldr {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-left: 4px solid var(--accent);
      border-radius: var(--radius);
      padding: 18px 22px;
      margin-bottom: 24px;
      box-shadow: var(--shadow);
    }}
    .tldr h2 {{
      margin: 0 0 10px;
      font-size: 15px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
    }}
    .tldr ul {{
      margin: 0;
      padding-left: 18px;
    }}
    .tldr li {{
      margin: 6px 0;
      font-size: 15px;
    }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin-bottom: 18px;
    }}
    .tabs {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }}
    .tab {{
      appearance: none;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--muted);
      padding: 7px 14px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }}
    .tab.active {{
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }}
    [data-theme="dark"] .tab.active {{
      color: #0e1718;
    }}
    input[type="search"] {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      padding: 8px 13px;
      border-radius: 10px;
      font-size: 13px;
      min-width: 220px;
    }}
    .section-title {{
      font-family: Georgia, "Iowan Old Style", serif;
      font-size: 22px;
      margin: 26px 0 12px;
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .grid {{
      display: grid;
      gap: 14px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow);
      transition: transform 0.12s ease, opacity 0.2s ease;
    }}
    .card.is-read {{
      opacity: 0.62;
    }}
    .card-top {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
    }}
    .badges {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 8px;
    }}
    .badge {{
      font-size: 11px;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 999px;
      letter-spacing: 0.02em;
    }}
    .b-multi {{ background: var(--sage-bg); color: var(--sage); }}
    .b-primary {{ background: var(--accent-soft); color: var(--accent); }}
    .b-single {{ background: var(--amber-bg); color: var(--amber); }}
    .b-opinion {{ background: var(--slate-bg); color: var(--muted); }}
    .b-score {{ background: var(--surface-soft); color: var(--text); }}
    .b-flag {{ background: var(--danger-bg); color: var(--danger); }}
    .card h3 {{
      margin: 0 0 6px;
      font-size: 18px;
      line-height: 1.35;
    }}
    .card h3 a {{
      color: var(--text);
      text-decoration: none;
    }}
    .card h3 a:hover {{
      color: var(--accent);
      text-decoration: underline;
    }}
    .card p {{
      margin: 6px 0;
      font-size: 14.5px;
      color: var(--muted);
    }}
    .callout {{
      margin-top: 10px;
      padding: 9px 12px;
      background: var(--surface-soft);
      border-radius: 9px;
      font-size: 13.5px;
      color: var(--text);
    }}
    .callout strong {{
      color: var(--accent);
    }}
    .card-foot {{
      margin-top: 12px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      font-size: 12.5px;
      color: var(--muted);
    }}
    .card-foot a {{
      color: var(--accent);
      text-decoration: none;
      font-weight: 600;
    }}
    .card-foot a:hover {{ text-decoration: underline; }}
    .noise-row {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 15px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
      align-items: center;
      font-size: 14px;
    }}
    .noise-title {{
      color: var(--muted);
      text-decoration: line-through;
    }}
    .agent-step {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
      box-shadow: var(--shadow);
    }}
    .agent-head {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }}
    .agent-title {{
      font-weight: 700;
      font-size: 16px;
    }}
    .agent-role {{
      font-size: 13.5px;
      color: var(--muted);
      margin: 4px 0 8px;
    }}
    .agent-notes {{
      margin: 8px 0 0;
      padding-left: 18px;
      font-size: 13.5px;
    }}
    .agent-err {{
      margin-top: 8px;
      font-size: 12.5px;
      color: var(--danger);
      background: var(--danger-bg);
      padding: 6px 10px;
      border-radius: 8px;
    }}
    .empty {{
      padding: 28px;
      text-align: center;
      color: var(--muted);
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: var(--radius);
    }}
    footer {{
      margin-top: 40px;
      padding-top: 16px;
      border-top: 1px solid var(--border);
      font-size: 12.5px;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
    }}
    .read-toggle {{
      border: 1px solid var(--border);
      background: transparent;
      color: var(--muted);
      border-radius: 8px;
      padding: 4px 9px;
      font-size: 12px;
      cursor: pointer;
      white-space: nowrap;
    }}
    .read-toggle.done {{
      background: var(--sage-bg);
      border-color: transparent;
      color: var(--sage);
      font-weight: 600;
    }}
    .hidden {{ display: none !important; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <div class="eyebrow">Personal Signal-Not-Noise Crew</div>
        <h1>Morning Brief — {html.escape(report.briefing_date)}</h1>
        <div class="meta">
          For {html.escape(report.reader_name)} · ~{report.estimated_read_minutes} min read ·
          Engine: <strong>{html.escape(report.llm_mode)}</strong> ·
          Generated in {report.stats["total_duration_ms"]} ms
        </div>
      </div>
      <div class="header-actions">
        <button class="btn" id="copyMdBtn" type="button">Copy Markdown</button>
        <button class="btn" id="themeBtn" type="button">Toggle Theme</button>
      </div>
    </header>

    <section class="funnel" id="funnelStats"></section>

    <section class="tldr">
      <h2>30-Second TL;DR</h2>
      <ul id="tldrList"></ul>
    </section>

    <div class="controls">
      <div class="tabs" id="tabs">
        <button class="tab active" data-tab="all" type="button">All Brief</button>
        <button class="tab" data-tab="signals" type="button">Top Signals</button>
        <button class="tab" data-tab="learning" type="button">Worth Learning</button>
        <button class="tab" data-tab="noise" type="button">Noise Filtered Out</button>
        <button class="tab" data-tab="pipeline" type="button">Agent Pipeline</button>
      </div>
      <input id="searchBox" type="search" placeholder="Search headlines or topics…" />
    </div>

    <main id="content"></main>

    <footer>
      <span>100% Cloud-Synced on GitHub · Runs for $0 on Python stdlib + free RSS feeds + optional free-tier LLM.</span>
      <span id="archiveInfo"></span>
    </footer>
  </div>

  <script>
    const REPORT = {data_json};
    const MARKDOWN = {md_json};
    const ARCHIVE = {archive_json};

    const READ_KEY = "signal_brief_read_ids";
    const THEME_KEY = "signal_brief_theme";

    const readSet = new Set(JSON.parse(localStorage.getItem(READ_KEY) || "[]"));
    let activeTab = "all";
    let query = "";

    if (localStorage.getItem(THEME_KEY) === "dark") {{
      document.documentElement.setAttribute("data-theme", "dark");
    }}

    function esc(str) {{
      return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }}

    function saveRead() {{
      localStorage.setItem(READ_KEY, JSON.stringify([...readSet]));
    }}

    function badgeClass(status) {{
      if (status === "multi-source") return "b-multi";
      if (status === "primary-source") return "b-primary";
      if (status === "opinion") return "b-opinion";
      return "b-single";
    }}

    function badgeText(status, count) {{
      if (status === "multi-source") return `${{count}} sources confirmed`;
      if (status === "primary-source") return "Primary source";
      if (status === "opinion") return "Guide / Perspective";
      return "Single source";
    }}

    function renderFunnel() {{
      const s = REPORT.stats;
      const kept = s.top_signals + s.learning_picks;
      const cards = [
        ["Collected", s.raw_collected, "Agent 1 · RSS items"],
        ["Unique Events", s.unique_clusters, `Agent 2 · ${{s.duplicates_merged}} merged`],
        ["Kept for You", kept, `Agent 3 · ${{s.top_signals}} news, ${{s.learning_picks}} learn`],
        ["Noise Cut", `${{s.noise_reduction_pct}}%`, `${{s.filtered_out}} blocked/capped`],
      ];
      document.getElementById("funnelStats").innerHTML = cards.map(([label, val, sub]) => `
        <div class="stat-card">
          <div class="stat-label">${{esc(label)}}</div>
          <div class="stat-value">${{esc(val)}}</div>
          <div class="stat-sub">${{esc(sub)}}</div>
        </div>
      `).join("");
    }}

    function renderTldr() {{
      document.getElementById("tldrList").innerHTML = REPORT.tldr_bullets
        .map(b => `<li>${{esc(b)}}</li>`)
        .join("");
    }}

    function matchesQuery(text) {{
      if (!query) return true;
      return text.toLowerCase().includes(query);
    }}

    function renderCard(item, isLearning) {{
      const c = item.cluster;
      const hay = `${{c.headline}} ${{c.neutral_summary}} ${{item.why_it_matters}} ${{c.sources.join(" ")}}`;
      if (!matchesQuery(hay)) return "";
      const isRead = readSet.has(c.cluster_id);
      const sourceLinks = c.all_urls.slice(0, 3)
        .map(u => `<a href="${{esc(u.url)}}" target="_blank" rel="noopener">${{esc(u.source)}}</a>`)
        .join(" · ");
      const flags = c.clickbait_flags.length
        ? `<span class="badge b-flag">Clickbait trimmed</span>` : "";
      const callout = isLearning
        ? `<div class="callout"><strong>Takeaway:</strong> ${{esc(item.learning_takeaway || item.why_it_matters)}}</div>`
        : `<div class="callout"><strong>Why it matters:</strong> ${{esc(item.why_it_matters)}}</div>`;

      return `
        <article class="card ${{isRead ? "is-read" : ""}}" data-id="${{esc(c.cluster_id)}}">
          <div class="card-top">
            <div style="flex:1">
              <div class="badges">
                <span class="badge b-score">${{item.relevance_score}}/10</span>
                <span class="badge ${{badgeClass(c.verification_status)}}">${{esc(badgeText(c.verification_status, c.source_count))}}</span>
                ${{item.matched_topics.slice(0, 2).map(t => `<span class="badge b-opinion">${{esc(t)}}</span>`).join("")}}
                ${{flags}}
              </div>
              <h3><a href="${{esc(c.primary_url)}}" target="_blank" rel="noopener">${{esc(c.headline)}}</a></h3>
            </div>
            <button class="read-toggle ${{isRead ? "done" : ""}}" data-read="${{esc(c.cluster_id)}}" type="button">
              ${{isRead ? "✓ Read" : "Mark read"}}
            </button>
          </div>
          <p>${{esc(c.neutral_summary)}}</p>
          ${{callout}}
          <div class="card-foot">
            <span>Sources: ${{sourceLinks}}</span>
            <span>~${{item.read_minutes}} min · ${{esc(c.fact_check_note)}}</span>
          </div>
        </article>
      `;
    }}

    function renderMain() {{
      const root = document.getElementById("content");
      const chunks = [];

      if (activeTab === "all" || activeTab === "signals") {{
        const htmlCards = REPORT.top_signals.map(i => renderCard(i, false)).filter(Boolean);
        chunks.push(`<h2 class="section-title">Top Signals (${{htmlCards.length}})</h2>`);
        chunks.push(htmlCards.length
          ? `<div class="grid">${{htmlCards.join("")}}</div>`
          : `<div class="empty">No signals match your current filter.</div>`);
      }}

      if (activeTab === "all" || activeTab === "learning") {{
        const htmlCards = REPORT.learning_picks.map(i => renderCard(i, true)).filter(Boolean);
        chunks.push(`<h2 class="section-title">Worth Learning Today (${{htmlCards.length}})</h2>`);
        chunks.push(htmlCards.length
          ? `<div class="grid">${{htmlCards.join("")}}</div>`
          : `<div class="empty">No learning picks match your current filter.</div>`);
      }}

      if (activeTab === "noise") {{
        const rows = REPORT.filtered_noise
          .filter(i => matchesQuery(`${{i.cluster.headline}} ${{i.decision_reason}}`))
          .map(i => `
            <div class="noise-row">
              <span class="noise-title">${{esc(i.cluster.headline)}}</span>
              <span class="badge b-opinion">${{esc(i.decision_reason)}}</span>
            </div>
          `);
        chunks.push(`<h2 class="section-title">Noise Filtered Out (${{rows.length}})</h2>`);
        chunks.push(rows.length
          ? `<div class="grid">${{rows.join("")}}</div>`
          : `<div class="empty">Nothing filtered out matches your search.</div>`);
      }}

      if (activeTab === "pipeline") {{
        const steps = REPORT.agent_logs.map((log, idx) => `
          <div class="agent-step">
            <div class="agent-head">
              <span class="agent-title">${{idx + 1}}. ${{esc(log.agent_name)}}</span>
              <div class="badges" style="margin:0">
                <span class="badge b-primary">${{esc(log.mode)}}</span>
                <span class="badge b-score">${{log.items_in}} in → ${{log.items_out}} out</span>
                <span class="badge b-opinion">${{log.duration_ms}} ms</span>
              </div>
            </div>
            <div class="agent-role">${{esc(log.role)}}</div>
            <ul class="agent-notes">${{log.notes.map(n => `<li>${{esc(n)}}</li>`).join("")}}</ul>
            ${{log.errors.length ? `<div class="agent-err"><strong>Warnings:</strong> ${{esc(log.errors.join(" | "))}}</div>` : ""}}
          </div>
        `).join("");
        chunks.push(`<h2 class="section-title">4-Agent Handoff Trace</h2><div class="grid">${{steps}}</div>`);
      }}

      root.innerHTML = chunks.join("");
      root.querySelectorAll("[data-read]").forEach(btn => {{
        btn.addEventListener("click", () => {{
          const id = btn.getAttribute("data-read");
          if (readSet.has(id)) readSet.delete(id);
          else readSet.add(id);
          saveRead();
          renderMain();
        }});
      }});
    }}

    document.querySelectorAll("#tabs .tab").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#tabs .tab").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        activeTab = btn.getAttribute("data-tab");
        renderMain();
      }});
    }});

    document.getElementById("searchBox").addEventListener("input", (e) => {{
      query = e.target.value.trim().toLowerCase();
      renderMain();
    }});

    document.getElementById("themeBtn").addEventListener("click", () => {{
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      if (isDark) {{
        document.documentElement.removeAttribute("data-theme");
        localStorage.setItem(THEME_KEY, "light");
      }} else {{
        document.documentElement.setAttribute("data-theme", "dark");
        localStorage.setItem(THEME_KEY, "dark");
      }}
    }});

    document.getElementById("copyMdBtn").addEventListener("click", async (e) => {{
      try {{
        await navigator.clipboard.writeText(MARKDOWN);
        e.target.textContent = "Copied!";
        setTimeout(() => (e.target.textContent = "Copy Markdown"), 1500);
      }} catch {{
        e.target.textContent = "Copy failed";
      }}
    }});

    if (ARCHIVE.length) {{
      document.getElementById("archiveInfo").textContent =
        `Archived briefings stored locally: ${{ARCHIVE.length}}`;
    }}

    renderFunnel();
    renderTldr();
    renderMain();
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
    """Write Markdown archive, JSON snapshot, and self-contained HTML dashboard."""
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
