"""Kasauti command line. Only capture --live can contact a provider."""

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
    args = parser.parse_args(argv)
    failed = False
    try:
        if args.command == "design":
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
