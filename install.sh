#!/usr/bin/env bash
# One-command install of Defendet with Docker. Usage: ./install.sh [--dry-run]
# --dry-run prints what would happen and changes nothing.
set -u

DRY=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    -h|--help) echo "Usage: ./install.sh [--dry-run]"; exit 0 ;;
    *) echo "Unknown option: $a"; exit 2 ;;
  esac
done

cd "$(dirname "$0")" || exit 1

say() { echo "$@"; }
run_or_say() { if [ "$DRY" -eq 1 ]; then say "[dry run] would run: $*"; else "$@"; fi; }

# 1. Docker
if ! command -v docker >/dev/null 2>&1; then
  say "Docker is not installed. Install Docker Desktop or Docker Engine, then run this again."
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  say "The 'docker compose' command is missing. Install the Docker Compose plugin, then run this again."
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  say "Docker is installed but not running. Start Docker, wait until it is ready, then run this again."
  exit 1
fi
say "Docker is ready."

# 2. .env
if [ ! -f .env ]; then
  if [ ! -f .env.example ]; then
    say "Cannot find .env.example in $(pwd). Run this from the Defendet folder."
    exit 1
  fi
  if [ "$DRY" -eq 1 ]; then say "[dry run] would create .env from .env.example"; else cp .env.example .env && say "Created .env from .env.example"; fi
else
  say ".env already exists, leaving it as it is."
fi

# 3. owner key (never printed)
has_key=0
if [ -f .env ] && grep -Eq '^DEFENDET_OWNER_KEY=.+' .env; then has_key=1; fi
if [ "$has_key" -eq 1 ]; then
  say "Owner key already set in .env."
elif [ "$DRY" -eq 1 ]; then
  say "[dry run] would generate an owner key and save it in .env"
else
  if command -v python3 >/dev/null 2>&1 && key=$(python3 -c "import secrets;print(secrets.token_hex(32))" 2>/dev/null) && [ -n "$key" ]; then :
  elif command -v openssl >/dev/null 2>&1; then key=$(openssl rand -hex 32)
  else say "Need python3 or openssl to make an owner key. Install one and run this again."; exit 1; fi
  # drop an empty DEFENDET_OWNER_KEY= line, make sure the file ends with a newline, then append
  if grep -Eq '^DEFENDET_OWNER_KEY=\s*$' .env; then sed -i '/^DEFENDET_OWNER_KEY=[[:space:]]*$/d' .env; fi
  if [ -s .env ] && [ -n "$(tail -c1 .env)" ]; then echo >> .env; fi
  echo "DEFENDET_OWNER_KEY=$key" >> .env
  unset key
  say "Owner key saved in .env (keep it secret)"
fi

# 4. start
if [ "$DRY" -eq 1 ]; then
  say "[dry run] would run: docker compose up -d --build"
  say "[dry run] would wait up to 120 s for http://localhost:8400/healthz"
else
  docker compose up -d --build || { say "docker compose failed. Read the messages above, fix the cause, then run this again."; exit 1; }
  say "Waiting for the dashboard (up to 120 s)..."
  ok=0
  for _ in $(seq 1 60); do
    if command -v curl >/dev/null 2>&1; then
      curl -fsS -o /dev/null http://localhost:8400/healthz 2>/dev/null && { ok=1; break; }
    else
      python3 -c "import urllib.request;urllib.request.urlopen('http://localhost:8400/healthz',timeout=2)" >/dev/null 2>&1 && { ok=1; break; }
    fi
    sleep 2
  done
  if [ "$ok" -ne 1 ]; then
    say "The dashboard did not answer within 120 s. Run 'docker compose logs' to see why."
    exit 1
  fi
fi

say ""
if [ "$DRY" -eq 1 ]; then
  say "[dry run] nothing was started. After a real run, the dashboard is at http://localhost:8400"
else
  say "Defendet is running. Dashboard: http://localhost:8400"
fi
say ""
say "Paste these three addresses into the bank's systems (replace localhost with this server's name if they run elsewhere):"
say "  Chatbots and RAG:  OPENAI_BASE_URL=http://localhost:8100/v1"
say "  Agents:            TOOLS_BASE_URL=http://localhost:8200   (and send header X-Defendet-User: <customer id>)"
say "  ML team:           HF_ENDPOINT=http://localhost:8300"

# 5. Defendet command, so IT can find and switch these addresses: defendet connect
say ""
if command -v uv >/dev/null 2>&1; then
  if [ "$DRY" -eq 1 ]; then
    say "[dry run] would run: uv tool install --editable . --force"
  elif uv tool install --editable . --force >/dev/null 2>&1; then
    say "Or let Defendet find and switch them on this server: defendet connect"
  else
    say "Could not install Defendet command. To try again: uv tool install --editable ."
  fi
else
  say "To let Defendet find and switch them on this server, install uv, run 'uv tool install --editable .' here, then: defendet connect"
fi
exit 0
