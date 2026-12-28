"""CLI entry point for PulseBrief — public AI, Tech & World News website generator."""

from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
from pathlib import Path

from .llm import load_dotenv_if_present
from .pipeline import BriefingPipeline
from .renderer import write_outputs


def _print_summary(report) -> None:
    s = report.stats
    total_kept = s["ai_count"] + s["tech_count"] + s["world_count"]
    print(f"\n=== {report.site_title} ({report.briefing_date}) ===")
    print(f"Engine: {report.llm_mode} | Total time: {s['total_duration_ms']} ms")
    print(
        f"Funnel: {s['raw_collected']} collected -> {s['unique_clusters']} unique events -> "
        f"{total_kept} published "
        f"({s['ai_count']} AI, {s['tech_count']} Tech & Companies, {s['world_count']} World/Geopolitics; "
        f"cut {s['noise_reduction_pct']}% noise)"
    )
    print("\nNewsroom Agent Log:")
    for idx, log in enumerate(report.agent_logs, 1):
        print(
            f"  {idx}. {log.agent_name} [{log.mode}] "
            f"{log.items_in} -> {log.items_out} ({log.duration_ms} ms)"
        )
        for err in log.errors:
            print(f"     ! {err}")


def _serve_docs(docs_dir: Path, port: int) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(docs_dir))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"\nPreviewing {docs_dir}/index.html at http://localhost:{port} (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the PulseBrief public AI, Tech & Geopolitics news website."
    )
    parser.add_argument("--demo", action="store_true", help="Run offline using sample fixture data.")
    parser.add_argument("--include-seen", action="store_true", help="Include previously published URLs.")
    parser.add_argument("--provider", choices=["auto", "gemini", "groq", "openrouter", "ollama", "none"], default=None)
    parser.add_argument("--profile", default="config/profile.json", help="Path to newsroom profile JSON.")
    parser.add_argument("--feeds", default="config/feeds.json", help="Path to RSS/Atom/RDF feeds JSON.")
    parser.add_argument("--db", default="state/history.json", help="Path to cloud-tracked JSON state file.")
    parser.add_argument("--docs-dir", default="docs", help="Output directory for public website (index.html).")
    parser.add_argument("--briefings-dir", default="briefings", help="Output directory for Markdown archive.")
    parser.add_argument("--serve", action="store_true", help="Start a tiny local HTTP preview server.")
    parser.add_argument("--port", type=int, default=8080, help="Port for --serve.")
    args = parser.parse_args(argv)

    load_dotenv_if_present()
    demo_fixture = Path("tests/fixtures/sample_feeds.json") if args.demo else None

    pipeline = BriefingPipeline(
        profile_path=args.profile,
        feeds_path=args.feeds,
        db_path=args.db,
        llm_provider=args.provider,
    )
    report = pipeline.run(
        include_seen=args.include_seen,
        demo_fixture_path=demo_fixture,
        persist_history=not args.demo,
    )
    recent_archive = pipeline.store.list_recent_dates(limit=10)
    paths = write_outputs(
        report=report,
        docs_dir=args.docs_dir,
        briefings_dir=args.briefings_dir,
        recent_archive=recent_archive,
    )

    _print_summary(report)
    print(f"\nWrote public website: {paths['html']}")
    print(f"Wrote Markdown brief: {paths['markdown']}")
    print(f"Wrote JSON snapshot:  {paths['json']}")

    if args.serve:
        _serve_docs(Path(args.docs_dir), args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
