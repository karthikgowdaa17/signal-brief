"""CLI entry point for Personal Signal-Not-Noise Briefing."""

from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
from pathlib import Path

from .llm import load_dotenv_if_present
from .pipeline import BriefingPipeline
from .renderer import render_telegram_html, write_outputs
from .telegram_sender import send_telegram_html


def _print_summary(report) -> None:
    s = report.stats
    print(f"\n=== Signal Brief ({report.briefing_date}) ===")
    print(f"Engine: {report.llm_mode} | Total time: {s['total_duration_ms']} ms")
    print(
        f"Funnel: {s['raw_collected']} collected -> {s['unique_clusters']} unique events -> "
        f"{s['top_signals']} signals + {s['learning_picks']} learning picks "
        f"(cut {s['noise_reduction_pct']}% noise)"
    )
    print("\nAgent Run Log:")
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
        print(f"\nServing Signal Brief dashboard at http://localhost:{port} (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the 4-agent Personal Signal-Not-Noise Briefing pipeline."
    )
    parser.add_argument("--demo", action="store_true", help="Run offline using realistic sample feed data.")
    parser.add_argument("--include-seen", action="store_true", help="Include URLs already delivered in previous runs.")
    parser.add_argument("--provider", choices=["auto", "gemini", "groq", "openrouter", "ollama", "none"], default=None)
    parser.add_argument("--profile", default="config/profile.json", help="Path to reader profile JSON.")
    parser.add_argument("--feeds", default="config/feeds.json", help="Path to RSS/Atom feeds JSON.")
    parser.add_argument("--db", default="state/history.json", help="Path to cloud-tracked JSON state file.")
    parser.add_argument("--docs-dir", default="docs", help="Output directory for index.html and latest.json.")
    parser.add_argument("--briefings-dir", default="briefings", help="Output directory for Markdown archive.")
    parser.add_argument("--no-telegram", action="store_true", help="Skip sending to Telegram even if configured.")
    parser.add_argument("--serve", action="store_true", help="Start a tiny local HTTP preview server after building.")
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
    print(f"\nWrote HTML dashboard: {paths['html']}")
    print(f"Wrote Markdown brief: {paths['markdown']}")
    print(f"Wrote JSON snapshot:  {paths['json']}")

    if not args.no_telegram and not args.demo:
        ok, msg = send_telegram_html(render_telegram_html(report))
        print(f"Telegram: {msg}" if ok else f"Telegram: {msg}")

    if args.serve:
        _serve_docs(Path(args.docs_dir), args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
