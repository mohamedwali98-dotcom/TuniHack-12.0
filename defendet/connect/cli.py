"""Command line: one guided command (`defendet connect [FOLDER]`). scan, switch and undo stay as hidden aliases."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from defendet.connect.dockerscan import docker_items
from defendet.connect.guided import run_guided
from defendet.connect.report import format_scan
from defendet.connect.scan import scan_folder
from defendet.connect.switch import run_switch, run_undo

COMMANDS = ("scan", "switch", "undo")
# Defendet install's own .env, not the current folder's: run from a bank app's folder, ./.env would be
# the app's file and Defendet's upstream settings would land in it.
DEFENDET_ENV = Path(__file__).resolve().parents[2] / ".env"

HELP = """\
Find your AI systems and send them through Defendet. Asks before every change.

  defendet connect [FOLDER] [options]
  Install once: uv tool install --editable .  (from the Defendet folder)

  FOLDER          where to look (default: here)             defendet connect C:\\bank-apps
  --check         only list what is found                   defendet connect --check
  --all           connect every safe item, no questions     defendet connect --all
  --undo          put every changed file back               defendet connect --undo
  --dry-run       show what would change, write nothing     defendet connect --dry-run
  --host HOST     this server's address, as systems see it  defendet connect --host 10.0.0.5
  --docker        also list running containers              defendet connect --docker
  --defendet-env P  Defendet's own .env (advanced)          --defendet-env C:\\defendet\\.env
"""


def _guided_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="defendet connect", add_help=False, usage=argparse.SUPPRESS)
    p.add_argument("-h", "--help", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("folder", nargs="?", default=None, help=argparse.SUPPRESS)
    p.add_argument("--check", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--all", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--undo", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--dry-run", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--host", default=None, help=argparse.SUPPRESS)
    p.add_argument("--docker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--defendet-env", default=str(DEFENDET_ENV), help=argparse.SUPPRESS)
    return p


def _legacy_parser() -> argparse.ArgumentParser:
    """The old scan / switch / undo commands, kept so nothing that uses them breaks."""
    p = argparse.ArgumentParser(prog="python -m defendet.connect")
    sub = p.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=".")
    host = argparse.ArgumentParser(add_help=False)
    host.add_argument("--host", default="localhost")
    env = argparse.ArgumentParser(add_help=False)
    env.add_argument("--defendet-env", default=str(DEFENDET_ENV))
    scan = sub.add_parser("scan", parents=[common, host])
    scan.add_argument("--docker", action="store_true")
    switch = sub.add_parser("switch", parents=[common, host, env])
    switch.add_argument("--yes", action="store_true")
    switch.add_argument("--dry-run", action="store_true")
    sub.add_parser("undo", parents=[common, env])
    return p


def _path(raw: str) -> Path:
    return Path(os.path.abspath(raw))


def _legacy(argv: list[str]) -> int:
    args = _legacy_parser().parse_args(argv)
    root = _path(args.root)
    if not root.is_dir():
        print(f"Not a folder: {args.root}")
        return 2
    if args.command == "switch":
        return run_switch(root, args.host, _path(args.defendet_env), args.yes, args.dry_run)
    if args.command == "undo":
        return run_undo(root, _path(args.defendet_env))
    items = scan_folder(root, args.host)
    notes: list[str] = []
    if args.docker:
        found, message = docker_items(args.host)
        items += found
        if message:
            notes.append(message)
    print(format_scan(items, str(root), args.host, notes))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if argv and argv[0] in COMMANDS:
        return _legacy(argv)
    args = _guided_parser().parse_args(argv)
    if args.help:
        print(HELP, end="")
        return 0
    root = _path(args.folder or ".")
    if not root.is_dir():
        print(f"Not a folder: {args.folder}")
        return 2
    defendet_env = _path(args.defendet_env)
    if args.undo:
        return run_undo(root, defendet_env)
    return run_guided(
        root,
        defendet_env,
        host=args.host,
        check=args.check,
        connect_all=args.all,
        dry_run=args.dry_run,
        docker=args.docker,
        folder_arg=args.folder,
    )
