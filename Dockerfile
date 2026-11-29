# defendet: every plug in one process (python -m defendet.main). Owner: Wali.
#   docker compose up        (see docker-compose.yml)
FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /uvx /bin/
# Docker CLI only (no daemon): the model plug starts the sealed box on the host's Docker through
# the socket compose mounts (see the box_launcher service in docker-compose.yml).
COPY --from=docker:27.5.1-cli /usr/local/bin/docker /usr/local/bin/docker
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app
# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev

RUN useradd --create-home defendet && mkdir -p data/lanes secrets model_cache && chown -R defendet /app
USER defendet

EXPOSE 8100 8200 8300 8400
# --no-sync: run the venv synced above; never re-resolve, rebuild or download at start.
CMD ["uv", "run", "--no-sync", "python", "-m", "defendet.main"]
