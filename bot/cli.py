"""CLI entrypoint for running crawls (e.g., via cron) or launching the web server."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from bot.db import init_db
from bot.runner import run_full_crawl


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    parser = argparse.ArgumentParser(
        prog="ca-ig-jobs-bot",
        description="California Records & Information Governance Job Crawler Bot",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    crawl_p = sub.add_parser("crawl", help="Run a crawl across GovernmentJobs.com and LinkedIn")
    crawl_p.add_argument("--govjobs-pages", type=int, default=2, help="Pages per GovernmentJobs query")
    crawl_p.add_argument("--linkedin-pages", type=int, default=1, help="Pages per LinkedIn query")
    crawl_p.add_argument("--trigger", default="cli", help="Trigger label (cli|weekly|manual)")

    serve_p = sub.add_parser("serve", help="Run the web dashboard and weekly refresh scheduler")
    serve_p.add_argument("--host", default="0.0.0.0")
    serve_p.add_argument("--port", type=int, default=8080)

    args = parser.parse_args(argv)
    init_db()

    if args.command == "crawl":
        result = run_full_crawl(
            trigger_type=args.trigger,
            govjobs_pages=args.govjobs_pages,
            linkedin_pages=args.linkedin_pages,
        )
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") in ("success", "partial") else 1

    if args.command == "serve":
        import uvicorn

        uvicorn.run("bot.app:app", host=args.host, port=args.port, reload=False)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
