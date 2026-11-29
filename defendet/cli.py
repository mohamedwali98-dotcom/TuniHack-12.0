"""The `defendet` command. Today it has one subcommand: `defendet connect`."""

from __future__ import annotations

import sys

USAGE = """\
Usage: defendet connect [FOLDER]     find your AI systems and send them through Defendet
       defendet connect --help       all options
"""


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "connect":
        from defendet.connect.cli import main as connect_main

        return connect_main(argv[1:])
    print(USAGE, end="")
    return 0 if argv and argv[0] in ("-h", "--help") else 2


if __name__ == "__main__":
    sys.exit(main())
