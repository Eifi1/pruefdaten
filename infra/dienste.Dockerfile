# Abbild der Dienste auf dem Server: Schnittstelle mit Eingang und Steuerung. Gebaut wird aus
# der Wurzel des Repositorys. Welcher Dienst läuft, bestimmt der Befehl beim Start.
#   docker build -f infra/dienste.Dockerfile -t pruefdaten-dienste .
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# CalculiX für die FE-Rechnungen, LuaLaTeX für die Prüfberichte. Schriften sucht LuaLaTeX beim
# ersten Lauf zusammen, das dauert lange und braucht einen beschreibbaren Ordner: Darum hier
# einmal für alle Läufe.
ENV TEXMFVAR=/var/cache/texmf-pruefdaten
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        calculix-ccx fonts-texgyre texlive-lang-german texlive-latex-recommended texlive-luatex \
        texlive-pictures \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p "$TEXMFVAR" \
    && luaotfload-tool --update \
    && chown -R nobody "$TEXMFVAR"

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
