"""The `shield` command. Today it has one subcommand: `shield connect`."""

from __future__ import annotations

import sys

USAGE = """\
Usage: shield connect [FOLDER]     find your AI systems and send them through the shield
       shield connect --help       all options
"""


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "connect":
        from shield.connect.cli import main as connect_main

        return connect_main(argv[1:])
    print(USAGE, end="")
    return 0 if argv and argv[0] in ("-h", "--help") else 2


if __name__ == "__main__":
    sys.exit(main())
