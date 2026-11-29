"""switch and undo: change one address value per confirmed item, with a one-time backup first."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from defendet.connect import lines as ln
from defendet.connect.model import (
    BACKUP_SUFFIX,
    CAN_SWITCH,
    DEFAULT_UPSTREAMS,
    Item,
    redact,
    same_address,
)
from defendet.connect.scan import scan_folder, walk_files

_UPSTREAM_KEYS = "|".join(DEFAULT_UPSTREAMS)
_UPSTREAM = re.compile(rf"^(?:\xef\xbb\xbf)?\s*(?:export\s+)?(?P<key>{_UPSTREAM_KEYS})\s*=\s*")

Out = Callable[[str], None]
# Backup content meaning "this file did not exist before Defendet created it": undo removes the file.
NEW_FILE_MARK = b"# defendet-connect: this file did not exist before\n"


def _backup_path(path: Path) -> Path:
    return path.with_name(path.name + BACKUP_SUFFIX)


def backup_once(path: Path) -> None:
    """Copy the file's current bytes to <file>.defendet-backup unless a backup already exists."""
    try:
        with open(_backup_path(path), "xb") as f:
            f.write(path.read_bytes())
    except FileExistsError:
        pass


def _match_upstream(row: str) -> tuple[str, int, int] | None:
    body = row[:-1] if row.endswith("\r") else row
    m = _UPSTREAM.match(body)
    if not m:
        return None
    start, end = ln.span(body, m.end())
    return m.group("key"), start, end


def read_upstreams(defendet_env: Path) -> dict[str, str]:
    """Defendet's upstream settings that hold a real choice (not empty, not a default)."""
    if not defendet_env.is_file() or defendet_env.is_symlink():
        return {}
    found: dict[str, str] = {}
    for row in ln.split_lines(ln.decode(defendet_env.read_bytes())):
        hit = _match_upstream(row)
        if hit:
            key, s, e = hit
            value = row[s:e]
            if value and value not in DEFAULT_UPSTREAMS[key]:
                found[key] = value
    return found


def set_upstream(defendet_env: Path, key: str, value: str) -> str | None:
    """Record value as Defendet's upstream. Returns a message when it could not be written."""
    if defendet_env.is_symlink():
        return f"{defendet_env.name} is a symlink; not written"
    shown = f'"{value}"' if re.search(r"[\s#]", value) else value
    if not defendet_env.exists():
        try:
            with open(_backup_path(defendet_env), "xb") as f:
                f.write(NEW_FILE_MARK)
        except FileExistsError:
            pass
        defendet_env.write_bytes(ln.encode(f"{key}={shown}\n"))
        return None
    text = ln.decode(defendet_env.read_bytes())
    rows = ln.split_lines(text)
    for i, row in enumerate(rows):
        hit = _match_upstream(row)
        if hit and hit[0] == key:
            rows[i] = ln.replace_value(row, hit[1], hit[2], value)
            break
    else:
        cr = "\r" if "\r\n" in text else ""
        if rows and rows[-1] == "":
            rows[-1:] = [f"{key}={shown}{cr}", ""]
        else:
            rows.append(f"{key}={shown}{cr}")
    new = "\n".join(rows)
    if new != text:
        backup_once(defendet_env)
        defendet_env.write_bytes(ln.encode(new))
    return None


def apply_edit(item: Item, new_value: str) -> str | None:
    """Replace only this item's value on its line. Returns a message when it could not be done."""
    path = item.path
    if path is None or path.is_symlink() or not path.is_file():
        return "file is gone or is a symlink"
    text = ln.decode(path.read_bytes())
    rows = ln.split_lines(text)
    mode = "env" if item.kind == "env" else "compose"
    if item.line >= len(rows) or (item.kind == "compose" and item.line not in ln.env_block_lines(rows)):
        return "file changed since the scan"
    hit = ln.match_line(rows[item.line], mode)
    if hit is None or hit[0] != item.key or rows[item.line][hit[1] : hit[2]] != item.value:
        return "file changed since the scan"
    rows[item.line] = ln.replace_value(rows[item.line], hit[1], hit[2], new_value)
    backup_once(path)
    path.write_bytes(ln.encode("\n".join(rows)))
    return None


def conflict_ref(item: Item, recorded: dict[str, str]) -> str | None:
    """The address Defendet already forwards this item's plug to, when it differs from the item's own."""
    assert item.plug is not None
    ref = recorded.get(item.plug.upstream_key)
    return ref if ref is not None and not same_address(ref, item.value) else None


def connect_one(item: Item, defendet_env: Path, recorded: dict[str, str], conflict: bool) -> str | None:
    """Point one item at Defendet. Returns a message when it could not be done.

    A confirmed conflict never rewrites Defendet's upstream: it keeps serving the first address.
    """
    assert item.plug is not None
    ukey = item.plug.upstream_key
    problem = None if conflict else set_upstream(defendet_env, ukey, item.value)
    problem = problem or apply_edit(item, item.target)
    if not problem and not conflict:
        recorded[ukey] = item.value
    return problem


def _yes(answer: str) -> bool:
    return answer.strip().lower() in ("y", "yes")


def _ask(prompt: str) -> bool:
    try:
        return _yes(input(prompt))
    except EOFError:
        return False


def run_switch(root: Path, host: str, defendet_env: Path, assume_yes: bool, dry_run: bool, out: Out = print) -> int:
    items = scan_folder(root, host)
    todo = [i for i in items if i.status == CAN_SWITCH and i.kind in ("env", "compose") and not i.example]
    if not todo:
        out("Nothing to switch: no address in a settings file here is ready to point at Defendet.")
        return 0
    recorded = read_upstreams(defendet_env)  # plug upstream key -> address Defendet will forward to
    changed = skipped = 0
    agents_touched = chat_touched = False
    out(f"defendet connect: switch in {root}" + ("  (dry run, nothing is written)" if dry_run else ""))
    for item in todo:
        plug = item.plug
        assert plug is not None
        ukey = plug.upstream_key
        ref = recorded.get(ukey)
        conflict = ref is not None and not same_address(ref, item.value)
        out("")
        out(f"{item.source}  {item.key}  {item.shown}  ->  {item.target}")
        if conflict:
            out(f"  Conflict: Defendet forwards this plug ({ukey}) to {redact(ref or '')}, "
                f"but this system uses {item.shown}. Defendet sends one plug to one address.")
        if dry_run:
            out("  would skip (conflict, needs your confirmation)" if conflict else
                f"  would change this value and record {item.shown} as {ukey} in {defendet_env}")
            skipped += conflict
            changed += not conflict
            if not conflict:
                recorded[ukey] = item.value
            continue
        if conflict:
            if assume_yes:
                out("  skipped: --yes does not settle a conflict; run again without --yes to decide")
                skipped += 1
                continue
            ok = _ask(f"Point {item.source} {item.key} at Defendet anyway? [y/N] ")
        else:
            ok = assume_yes or _ask(f"Point {item.source} {item.key} at Defendet? [y/N] ")
        if not ok:
            out("  skipped")
            skipped += 1
            continue
        # a confirmed conflict never rewrites Defendet's upstream: it keeps serving the first address
        problem = None if conflict else set_upstream(defendet_env, ukey, item.value)
        problem = problem or apply_edit(item, item.target)
        if problem:
            out(f"  skipped: {problem}")
            skipped += 1
            continue
        if conflict:
            out(f"  changed; Defendet still forwards {ukey} to {redact(ref or '')}; "
                f"edit {ukey} in {defendet_env} if this system needs another address")
        else:
            recorded[ukey] = item.value
            out(f"  changed; backup {item.source}{BACKUP_SUFFIX}; defendet {ukey} recorded in {defendet_env}")
        changed += 1
        agents_touched |= plug.system == "agents"
        chat_touched |= plug.system == "chat"
    out("")
    out(f"{'Would change' if dry_run else 'Changed'} {changed}, skipped {skipped}.")
    if changed and not dry_run:
        out("Restart the affected systems so they use the new address. To go back: python -m defendet.connect undo")
    if agents_touched:
        out("Note: each agent must send the header X-Defendet-User: <customer id>; this tool cannot add it.")
    if chat_touched:
        out("Note: the provider key for the upstream is DEFENDET_UPSTREAM_API_KEY in Defendet's own .env; "
            "this tool never copies keys.")
    return 0


def run_undo(root: Path, defendet_env: Path, out: Out = print) -> int:
    backups = [p for p in walk_files(root) if p.name.endswith(BACKUP_SUFFIX)]
    env_backup = _backup_path(defendet_env)
    if env_backup.is_file() and not env_backup.is_symlink() and env_backup not in backups:
        backups.append(env_backup)
    restored = 0
    for backup in backups:
        original = backup.with_name(backup.name[: -len(BACKUP_SUFFIX)])
        if original.is_symlink():
            out(f"skipped {original.name}: it is a symlink")
            continue
        shown = original.relative_to(root).as_posix() if original.is_relative_to(root) else str(original)
        saved = backup.read_bytes()
        if saved == NEW_FILE_MARK:
            original.unlink(missing_ok=True)
            out(f"removed {shown} (Defendet created it)")
        else:
            original.write_bytes(saved)
            out(f"restored {shown}")
        backup.unlink()
        restored += 1
    if not restored:
        out("Nothing to undo: no defendet backups found.")
    return 0
