"""defendet connect: scan, switch, undo. Synthetic data only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from defendet.connect import dockerscan
from defendet.connect.cli import main
from defendet.connect.scan import scan_folder

ENV_LF = (
    "# bank chatbot\n"
    "OPENAI_API_KEY=sk-test-123\n"
    'OPENAI_BASE_URL="https://llm.bank.test/v1"  # keep this comment\n'
    "export HF_ENDPOINT=https://hf.bank.test\n"
    "DB_PASSWORD=hunter2\n"
)
COMPOSE_MAP = (
    "services:\n"
    "  agent:\n"
    "    image: bank/agent\n"
    "    environment:\n"
    "      TOOLS_BASE_URL: http://tools.bank.test:9000\n"
    "      OPENAI_API_KEY: sk-test-456\n"
)
COMPOSE_LIST = (
    "services:\n"
    "  rag:\n"
    "    environment:\n"
    "      - OPENAI_API_BASE=https://llm.bank.test/v1\n"
    "      - OPENAI_API_KEY=sk-test-789\n"
    "    ports: ['1:1']\n"
    "  other:\n"
    "    labels:\n"
    "      OPENAI_BASE_URL: http://not-in-environment.test\n"
)


def write(path: Path, text: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def rows(root: Path, host: str = "localhost") -> set[tuple[str, str, str]]:
    return {(i.source, i.key, i.status) for i in scan_folder(root, host)}


@pytest.fixture
def app(tmp_path: Path) -> Path:
    root = tmp_path / "app"
    write(root / ".env", ENV_LF)
    write(root / "docker-compose.yml", COMPOSE_MAP)
    write(root / "deploy" / "compose.prod.yaml", COMPOSE_LIST)
    return root


def test_scan_finds_and_classifies_both_compose_syntaxes_and_skips_noise(app: Path) -> None:
    for noise in ("node_modules", ".venv", ".git", "venv", "site-packages"):
        write(app / noise / ".env", "OPENAI_BASE_URL=https://noise.test/v1\n")
    write(app / ".env.example", "OPENAI_BASE_URL=https://example.test/v1\n")
    write(app / "big.env", "x" * 10)  # not a recognised name
    assert rows(app) == {
        (".env", "OPENAI_BASE_URL", "can switch"),
        (".env", "HF_ENDPOINT", "can switch"),
        (".env.example", "OPENAI_BASE_URL", "report only"),
        ("docker-compose.yml", "TOOLS_BASE_URL", "can switch"),
        ("deploy/compose.prod.yaml", "OPENAI_API_BASE", "can switch"),
    }
    values = {i.key: i.value for i in scan_folder(app, "localhost") if i.source == ".env"}
    assert values["OPENAI_BASE_URL"] == "https://llm.bank.test/v1"  # quotes and comment are not part of it


def test_output_never_shows_secrets_and_redacts_url_credentials(app: Path, capsys) -> None:
    write(app / "secrets" / ".env", "OPENAI_API_BASE=https://bob:pw9word@llm.bank.test/v1?api_key=qq77\n"
          "PIP_INDEX_URL=https://u:tok3n@pypi.bank.test/simple\nOPENAI_API_KEY=sk-test-123\n")
    assert main(["scan", "--root", str(app)]) == 0
    out = capsys.readouterr().out
    for secret in ("sk-test-123", "sk-test-456", "sk-test-789", "hunter2", "pw9word", "tok3n", "qq77", "bob"):
        assert secret not in out
    assert "https://***@llm.bank.test/v1" in out
    assert "https://***@pypi.bank.test/simple" in out
    assert "report only" in out and "What this cannot see" in out
    assert "package index: not served in this build yet" in out


def test_switch_changes_only_the_target_line_keeps_other_bytes_and_records_upstream(tmp_path: Path, app: Path) -> None:
    crlf = ENV_LF.replace("\n", "\r\n")
    write(app / "win" / ".env", crlf)
    before = snapshot(app)
    defendet_env = write(tmp_path / "defendet.env", "DEFENDET_FAIL_MODE=closed\nDEFENDET_UPSTREAM_LLM_URL=http://localhost:11434/v1\n")
    assert main(["switch", "--root", str(app), "--defendet-env", str(defendet_env), "--yes"]) == 0
    after = snapshot(app)
    backups = {k for k in after if k.endswith(".defendet-backup")}
    assert backups == {".env.defendet-backup", "win/.env.defendet-backup", "docker-compose.yml.defendet-backup",
                       "deploy/compose.prod.yaml.defendet-backup"}
    for b in backups:
        assert after[b] == before[b.removesuffix(".defendet-backup")]
    assert after[".env"] == (ENV_LF.replace("https://llm.bank.test/v1", "http://localhost:8100/v1")
                             .replace("https://hf.bank.test", "http://localhost:8300")).encode()
    assert after["win/.env"] == (crlf.replace("https://llm.bank.test/v1", "http://localhost:8100/v1")
                                 .replace("https://hf.bank.test", "http://localhost:8300")).encode()
    assert after["docker-compose.yml"] == COMPOSE_MAP.replace("http://tools.bank.test:9000", "http://localhost:8200").encode()
    assert after["deploy/compose.prod.yaml"] == COMPOSE_LIST.replace(
        "https://llm.bank.test/v1", "http://localhost:8100/v1").encode()
    env_text = defendet_env.read_text()
    assert "DEFENDET_TOOLS_UPSTREAM=http://tools.bank.test:9000" in env_text
    assert "HF_UPSTREAM=https://hf.bank.test" in env_text
    assert "DEFENDET_UPSTREAM_LLM_URL=https://llm.bank.test/v1" in env_text
    assert "DEFENDET_FAIL_MODE=closed" in env_text and "sk-test" not in env_text and "hunter2" not in env_text
    assert (tmp_path / "defendet.env.defendet-backup").read_text().startswith("DEFENDET_FAIL_MODE=closed")


def test_already_pointing_at_defendet_and_pip_and_mcp_are_never_switched(tmp_path: Path) -> None:
    root = tmp_path / "app"
    write(root / ".env", "OPENAI_BASE_URL=http://localhost:8100/v1\nPIP_INDEX_URL=https://pypi.bank.test/simple\n"
          "TOOLS_BASE_URL=http://127.0.0.1:8200\n")
    write(root / "pip.conf", "[global]\nindex-url = https://pypi.bank.test/simple\n")
    write(root / ".cursor" / "mcp.json", json.dumps({"mcpServers": {"payments": {"command": "x"}, "crm": {}}}))
    statuses = rows(root)
    assert (".env", "OPENAI_BASE_URL", "already points at defendet") in statuses
    assert (".env", "TOOLS_BASE_URL", "already points at defendet") in statuses
    assert (".env", "PIP_INDEX_URL", "report only") in statuses
    assert ("pip.conf", "index-url", "report only") in statuses
    assert (".cursor/mcp.json", "mcpServers", "report only") in statuses
    before = snapshot(root)
    assert main(["switch", "--root", str(root), "--defendet-env", str(tmp_path / "s.env"), "--yes"]) == 0
    assert snapshot(root) == before and not (tmp_path / "s.env").exists()


def test_conflicting_originals_are_not_switched_without_confirmation(tmp_path: Path, monkeypatch, capsys) -> None:
    root = tmp_path / "app"
    write(root / "a" / ".env", "OPENAI_BASE_URL=https://one.bank.test/v1\n")
    write(root / "b" / ".env", "OPENAI_BASE_URL=https://two.bank.test/v1\n")
    defendet_env = tmp_path / "defendet.env"
    argv = ["switch", "--root", str(root), "--defendet-env", str(defendet_env)]
    # --yes never settles a conflict: the first system is switched, the second is left alone
    assert main([*argv, "--yes"]) == 0
    assert "localhost:8100" in (root / "a" / ".env").read_text()
    assert (root / "b" / ".env").read_text() == "OPENAI_BASE_URL=https://two.bank.test/v1\n"
    assert "Conflict" in capsys.readouterr().out
    assert "DEFENDET_UPSTREAM_LLM_URL=https://one.bank.test/v1" in defendet_env.read_text()
    # answering no keeps it skipped; answering yes switches it but Defendet still forwards to the first address
    monkeypatch.setattr("builtins.input", lambda _prompt="": "n")
    main(argv)
    assert (root / "b" / ".env").read_text().endswith("two.bank.test/v1\n")
    monkeypatch.setattr("builtins.input", lambda _prompt="": "y")
    main(argv)
    assert "localhost:8100" in (root / "b" / ".env").read_text()
    assert "DEFENDET_UPSTREAM_LLM_URL=https://one.bank.test/v1" in defendet_env.read_text()


def test_existing_different_defendet_upstream_is_a_conflict(tmp_path: Path) -> None:
    root = tmp_path / "app"
    write(root / ".env", "TOOLS_BASE_URL=http://tools.bank.test:9000\n")
    defendet_env = write(tmp_path / "defendet.env", "DEFENDET_TOOLS_UPSTREAM=http://other-tools.test:9000\n")
    assert main(["switch", "--root", str(root), "--defendet-env", str(defendet_env), "--yes"]) == 0
    assert (root / ".env").read_text() == "TOOLS_BASE_URL=http://tools.bank.test:9000\n"
    assert defendet_env.read_text() == "DEFENDET_TOOLS_UPSTREAM=http://other-tools.test:9000\n"


def test_undo_restores_exact_bytes_and_removes_backups(tmp_path: Path, app: Path) -> None:
    write(app / "win" / ".env", ENV_LF.replace("\n", "\r\n"))
    defendet_env = write(tmp_path / "defendet.env", b"DEFENDET_FAIL_MODE=closed\r\n")
    before_app, before_env = snapshot(app), defendet_env.read_bytes()
    main(["switch", "--root", str(app), "--defendet-env", str(defendet_env), "--yes"])
    assert snapshot(app) != before_app and defendet_env.read_bytes() != before_env
    assert main(["undo", "--root", str(app), "--defendet-env", str(defendet_env)]) == 0
    assert snapshot(app) == before_app
    assert defendet_env.read_bytes() == before_env
    assert not (tmp_path / "defendet.env.defendet-backup").exists()


def test_undo_removes_a_defendet_env_the_switch_created(tmp_path: Path, app: Path) -> None:
    before = snapshot(tmp_path)
    defendet_env = tmp_path / "defendet.env"
    main(["switch", "--root", str(app), "--defendet-env", str(defendet_env), "--yes"])
    assert defendet_env.exists()
    main(["undo", "--root", str(app), "--defendet-env", str(defendet_env)])
    assert snapshot(tmp_path) == before


def test_dry_run_writes_nothing(tmp_path: Path, app: Path, capsys) -> None:
    before = snapshot(tmp_path)
    assert main(["switch", "--root", str(app), "--defendet-env", str(tmp_path / "defendet.env"), "--dry-run"]) == 0
    assert snapshot(tmp_path) == before
    assert "would change" in capsys.readouterr().out


def test_docker_is_report_only_and_a_missing_docker_is_one_line(app: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(dockerscan.shutil, "which", lambda _name: None)
    assert main(["scan", "--root", str(app), "--docker"]) == 0
    assert "Docker: not found" in capsys.readouterr().out

    monkeypatch.setattr(dockerscan.shutil, "which", lambda _name: "docker")
    inspected = [{"Name": "/bank-chat", "Config": {"Env": ["OPENAI_API_KEY=sk-test-999", "OPENAI_BASE_URL=http://u:p4ss@x.test/v1"]}}]
    monkeypatch.setattr(dockerscan, "_run", lambda args: "bank-chat\n" if args[0] == "ps" else json.dumps(inspected))
    assert main(["scan", "--root", str(app), "--docker"]) == 0
    out = capsys.readouterr().out
    assert "container bank-chat  OPENAI_BASE_URL  http://***@x.test/v1" in out
    assert "sk-test-999" not in out and "p4ss" not in out


def feed(monkeypatch, *answers: str) -> list[str]:
    """Answer the prompts in order; returns the prompts that were shown."""
    queue, shown = list(answers), []

    def fake_input(prompt: str = "") -> str:
        shown.append(prompt)
        if not queue:
            raise EOFError
        return queue.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    return shown


def guided_app(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "bank"
    write(root / "chatbot" / ".env", "OPENAI_API_KEY=sk-test-123\nOPENAI_BASE_URL=https://api.groq.com/openai/v1\n"
          "PIP_INDEX_URL=https://pypi.bank.test/simple\n")
    write(root / "agent" / "docker-compose.yml",
          "services:\n  a:\n    environment:\n      - TOOLS_BASE_URL=http://tools.bank.test:9000\n"
          "      - HF_ENDPOINT=https://huggingface.co\n")
    write(root / ".mcp.json", json.dumps({"mcpServers": {"payments": {}, "crm": {}}}))
    return root, tmp_path / "defendet.env"


def test_guided_flow_connects_only_the_numbers_typed(tmp_path: Path, monkeypatch, capsys) -> None:
    root, defendet_env = guided_app(tmp_path)
    before = snapshot(root)
    shown = feed(monkeypatch, "", "1,3")  # Enter keeps the container address, then pick systems 1 and 3
    assert main([str(root), "--defendet-env", str(defendet_env)]) == 0
    out = capsys.readouterr().out
    assert "Some of these run in containers" in shown[0] and "Connect which ones?" in shown[1]
    assert "1. Chatbot" in out and "2. Agent tools" in out and "3. Model downloads" in out
    assert "now talks to api.groq.com" in out and "now talks to tools.bank.test:9000" in out
    assert "Package index in chatbot/.env (not served in this build yet)" in out
    assert "MCP servers in .mcp.json: payments, crm" in out
    assert "Connected 2 systems." in out and "What this cannot see" not in out
    assert "sk-test-123" not in out and "/openai/v1" not in out  # only host[:port] is shown
    after = snapshot(root)
    assert after["chatbot/.env"] == before["chatbot/.env"].replace(
        b"https://api.groq.com/openai/v1", b"http://localhost:8100/v1")
    assert after["agent/docker-compose.yml"] == before["agent/docker-compose.yml"].replace(
        b"https://huggingface.co", b"http://host.docker.internal:8300")  # compose items use the container address
    assert b"tools.bank.test:9000" in after["agent/docker-compose.yml"]  # 2 was not picked
    assert "HF_UPSTREAM=https://huggingface.co" in defendet_env.read_text()
    assert main([str(root), "--undo", "--defendet-env", str(defendet_env)]) == 0
    assert snapshot(root) == before and not defendet_env.exists()


def test_guided_enter_check_and_dry_run_write_nothing(tmp_path: Path, monkeypatch, capsys) -> None:
    root, defendet_env = guided_app(tmp_path)
    before = snapshot(tmp_path)
    feed(monkeypatch, "", "")  # container address, then Enter at "Connect which ones?"
    assert main([str(root), "--defendet-env", str(defendet_env)]) == 0
    assert "Nothing changed." in capsys.readouterr().out
    assert snapshot(tmp_path) == before
    feed(monkeypatch, "10.0.0.5", "all")
    assert main([str(root), "--defendet-env", str(defendet_env), "--dry-run"]) == 0
    assert "Would connect" in capsys.readouterr().out
    assert snapshot(tmp_path) == before
    shown = feed(monkeypatch)
    assert main([str(root), "--check", "--defendet-env", str(defendet_env)]) == 0
    out = capsys.readouterr().out
    assert shown == [] and "What this cannot see" in out and "These can go through Defendet:" in out
    assert snapshot(tmp_path) == before


def test_guided_all_skips_a_conflicting_item_unless_confirmed(tmp_path: Path, monkeypatch, capsys) -> None:
    root = tmp_path / "bank"
    write(root / "a" / ".env", "OPENAI_BASE_URL=https://one.bank.test/v1\n")
    write(root / "b" / ".env", "OPENAI_BASE_URL=https://two.bank.test/v1\n")
    defendet_env = tmp_path / "defendet.env"
    base = [str(root), "--defendet-env", str(defendet_env)]
    feed(monkeypatch)
    assert main([*base, "--all"]) == 0  # the flag never connects a conflicting item
    assert "Left alone: Chatbot (b/.env)" in capsys.readouterr().out
    assert (root / "b" / ".env").read_text() == "OPENAI_BASE_URL=https://two.bank.test/v1\n"
    assert "localhost:8100" in (root / "a" / ".env").read_text()
    shown = feed(monkeypatch, "all", "n")  # typed "all", then refuse the conflicting one
    main(base)
    assert shown[-1] == "Connect it anyway? [y/N] "
    assert (root / "b" / ".env").read_text() == "OPENAI_BASE_URL=https://two.bank.test/v1\n"
    feed(monkeypatch, "all", "y")
    main(base)
    assert "localhost:8100" in (root / "b" / ".env").read_text()
    assert "DEFENDET_UPSTREAM_LLM_URL=https://one.bank.test/v1" in defendet_env.read_text()


def test_nothing_found_is_one_line_plus_what_this_cannot_see(tmp_path: Path, capsys) -> None:
    (tmp_path / "empty").mkdir()
    assert main([str(tmp_path / "empty")]) == 0
    out = capsys.readouterr().out
    assert "No AI system addresses found in" in out and "chatbots that run only in a vendor cloud" in out
