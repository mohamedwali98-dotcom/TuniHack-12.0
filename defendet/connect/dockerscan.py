"""Optional: read the address settings of running containers. Report only; nothing is changed."""

from __future__ import annotations

import json
import shutil
import subprocess

from defendet.connect.model import ADDRESS_KEYS, PLUGS, REPORT_KEYS, Item, classify


def _run(args: list[str]) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=20, check=True)
    return done.stdout


def docker_items(host: str) -> tuple[list[Item], str]:
    """Items from running containers, and a one-line message when docker could not be used."""
    if shutil.which("docker") is None:
        return [], "Docker: not found on this machine, container settings were not checked."
    try:
        names = [n for n in _run(["ps", "--format", "{{.Names}}"]).split() if n]
        if not names:
            return [], ""
        inspected = json.loads(_run(["inspect", *names]))
    except (OSError, subprocess.SubprocessError, ValueError):
        return [], "Docker: could not be read (is it running?), container settings were not checked."
    items: list[Item] = []
    for box in inspected:
        name = str(box.get("Name", "")).lstrip("/")
        for entry in (box.get("Config") or {}).get("Env") or []:
            key, _, value = str(entry).partition("=")
            if key in ADDRESS_KEYS:
                system = PLUGS[key].system if key in PLUGS else REPORT_KEYS[key]
                items.append(classify(Item(system, f"container {name}", "docker", key, value), host))
    return items, ""
