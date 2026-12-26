"""Kasauti command line. Only explicitly requested --live commands call providers."""

import argparse
import json
import os
from pathlib import Path
import sys

from .contracts import Voice
from .experiment import archive, capture, read, replay
from .search import design


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("design", help="Expand a seed without making requests")
    plan.add_argument("text")
    saved = commands.add_parser("archive", help="Re-score saved paired Pro takes offline")
    saved.add_argument("--manifest", type=Path, default=Path("fixtures/pair.json"))
    saved.add_argument("--directory", type=Path, default=Path("runs/sweep"))
    saved.add_argument("--seed", help="Use another seed if it overlaps the saved requests")
    saved.add_argument(
        "--reviews", type=Path, help="Blind readbacks keyed by PCM hash and listener ID"
    )
    play = commands.add_parser("replay", help="Re-measure a local capture offline")
    play.add_argument("directory", type=Path)
    live = commands.add_parser(
        "capture", help="Metered Bulbul TTS. Requires an explicit call budget"
    )
    live.add_argument("directory", type=Path)
    live.add_argument("text")
    live.add_argument("--speaker", required=True)
    live.add_argument("--language", default="en-IN")
    live.add_argument("--budget", type=int, required=True)
    live.add_argument("--count", type=int, default=1)
    live.add_argument("--live", action="store_true", required=True)
    scan = commands.add_parser("search", help="Run adaptive offline search, or opt into metered generation")
    scan.add_argument("--live", action="store_true", help="Opt into paid requests in a fresh directory")
    scan.add_argument("--budget", type=int, help="Maximum TTS attempts. Required for live search.")
    scan.add_argument("--directory", type=Path, help="New private run path under runs/ for live search")
    scan.add_argument("--text", help="Synthetic spoken script for live testing")
    scan.add_argument("--speaker", help="Enabled Pro voice")
    scan.add_argument("--language", choices=["en-IN","hi-IN","kn-IN"], default="en-IN")
    scan.add_argument("--preserve-only", action="store_true")
    scan.add_argument("--decisions", type=int, default=0, help="Maximum Prism calls for ambiguous readbacks")
    serve = commands.add_parser("studio", help="Listen on loopback. Provider calls disabled.")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--recordings", type=Path, default=Path("runs/day3"))
    args = parser.parse_args(argv)
    failed = False
    try:
        if args.command == "studio":
            from .studio import serve
            serve(args.port, args.recordings)
            return 0
        if args.command == "search":
            from .runner import live_search, saved_search
            if args.live:
                if not args.directory or not args.text or not args.speaker or not args.budget:
                    parser.error("Use --directory, --text, --speaker and --budget for live search.")
                if not args.directory.resolve().is_relative_to(Path("runs").resolve()):
                    parser.error("Put private experiments under runs/.")
                result = live_search(
                    args.directory, Voice(args.speaker, args.language), args.text,
                    budget=args.budget, prism_cap=args.decisions, preserve_only=args.preserve_only,
                    stopped=lambda: (args.directory / "STOP").exists())
            else:
                if (args.directory or args.text or args.speaker or args.decisions or args.preserve_only
                    or args.language != "en-IN"):
                    parser.error("Offline search uses the paired manifest. Use --budget to limit replay.")
                if args.budget is not None and not 1 <= args.budget <= 20:
                    parser.error("Offline search supports 1–20 takes.")
                result = saved_search(budget=args.budget or 20)
            failed = result["status"] == "failed"
        elif args.command == "design":
            if not args.text.strip() or len(args.text) > 500:
                raise ValueError("Enter a script of 1–500 characters.")
            result = design(args.text)
        elif args.command == "archive":
            result = archive(
                args.manifest,
                args.directory,
                args.seed or read(args.manifest)["seed"],
                read(args.reviews) if args.reviews else None,
            )
        elif args.command == "replay":
            result = replay(args.directory)
            failed = result["attempts"] != result["summary"]["usable"]
        else:
            if not os.getenv("SARVAM_API_KEY"):
                raise ValueError("Set SARVAM_API_KEY in the server environment first.")
            result = capture(
                args.directory,
                Voice(args.speaker, args.language),
                args.text,
                budget=args.budget,
                count=args.count,
            )
            failed = any(t["status"] != "ok" for t in result)
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
