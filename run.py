"""NiyamAI entry point.

    python run.py            # desktop application
    python run.py --cli ...  # command-line interface (seed, demo, check, ingest...)
"""

from __future__ import annotations

import sys


def main() -> int:
    argv = sys.argv[1:]
    if "--cli" in argv:
        argv.remove("--cli")
        from app.cli import main as cli_main

        return cli_main(argv)
    if argv and argv[0] in {"cli", "check", "seed", "demo", "ingest", "list", "report",
                            "stats", "nl", "plan", "sample-plan", "init", "evaluate"}:
        from app.cli import main as cli_main

        return cli_main(argv)
    from app.ui.main import run_gui

    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
