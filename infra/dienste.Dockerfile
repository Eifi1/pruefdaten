# Abbild der Dienste auf dem Server: Schnittstelle mit Eingang und Steuerung. Gebaut wird aus
# der Wurzel des Repositorys. Welcher Dienst läuft, bestimmt der Befehl beim Start.
#   docker build -f infra/dienste.Dockerfile -t pruefdaten-dienste .
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY . .
# Genau die Versionen aus uv.lock, ohne Prüfwerkzeuge, Übergabedienst und Simulation
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable \
        --package pruefdaten-plattform --package pruefdaten-steuerung \
        --package pruefdaten-schnittstelle

# Arbeitsordner der Steuerung. Die Läufe selbst stehen in der Datenbank.
ENV DAGSTER_HOME=/steuerung
RUN mkdir -p /steuerung \
    && cp infra/steuerung/dagster.yaml infra/steuerung/workspace.yaml /steuerung/ \
    && chown -R nobody /steuerung

ENV PATH="/app/.venv/bin:$PATH"
USER nobody
CMD ["schnittstelle", "--adresse", "0.0.0.0", "--port", "9020"]
