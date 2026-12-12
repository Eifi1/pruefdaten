# Abbild der Plattform: Eingang, Abgleich, Auswertung. Gebaut wird aus der Wurzel des
# Repositorys, installiert werden nur die Plattform und die Pakete, die sie braucht.
#   docker build -f infra/plattform.Dockerfile -t pruefdaten-plattform .
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY . .
# Genau die Versionen aus uv.lock, ohne Prüfwerkzeuge
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package pruefdaten-plattform

ENV PATH="/app/.venv/bin:$PATH"
USER nobody
CMD ["plattform", "eingang", "--adresse", "0.0.0.0", "--port", "9020"]
