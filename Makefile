# Derselbe Befehl läuft lokal und in der Pipeline: make pruefen

# Die Prüfungen, die Datenbank und Speicher brauchen, laufen gegen die lokale Entwicklung
# (make entwicklung). Gegen die Umgebung in Containern (make umgebung), wie in der Pipeline:
#   make UMGEBUNG=docker datenbanktests umgebungstests sicherung
CONTAINER_DB = postgresql+psycopg://pruefdaten:nur-lokal@localhost:5433/pruefdaten
ifeq ($(UMGEBUNG),docker)
export PRUEFDATEN_DB = $(CONTAINER_DB)
export DATENBANK_CONTAINER = datenbank
endif

# Die Tests laufen auf allen Kernen gleichzeitig. Nacheinander: make PROZESSE=0 umgebungstests
PROZESSE ?= auto
PARALLEL = -n $(PROZESSE) --dist loadgroup

.PHONY: einrichten pruefen umfang-nachfuehren abhaengigkeiten format entwicklung entwicklung-aus umgebung umgebung-aus speicherpruefung migrieren datenbanktests umgebungstests oberflaeche typen sicherung wiederherstellung-probe

einrichten:
	uv sync --all-packages

pruefen: einrichten
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run vulture fachlogik/src plattform/src steuerung/src schnittstelle/src agent/src datenbank/src simulation/src --min-confidence 80
	uv run lint-imports
	uv run python -m infra.umfang
	uv run pytest $(PARALLEL) --cov --cov-report=term-missing:skip-covered --junitxml=junit.xml

# Ist eine grosse Datei kleiner geworden, gilt ab jetzt der kleinere Stand (infra/umfang.json)
umfang-nachfuehren: einrichten
	uv run python -m infra.umfang --nachfuehren

abhaengigkeiten:
	uv run --with pip-audit pip-audit --skip-editable

format:
	uv run ruff format .
	uv run ruff check --fix .

# Oberfläche: Linting, Typen, Tests und Bau. Braucht Node. npm ci ersetzt node_modules: Eine
# laufende Entwicklung danach neu starten.
oberflaeche:
	cd oberflaeche && npm ci && npm run lint && npm run typecheck && npm test && npm run build

# Nach einer Änderung an der Schnittstelle: Beschreibung und Typen der Oberfläche neu erzeugen
typen: einrichten
	uv run schnittstelle --beschreibung > oberflaeche/src/api/openapi.json
	cd oberflaeche && npm run typen

# Lokale Entwicklung ohne Container: Objektspeicher, Schnittstelle, Steuerung, Oberfläche und
# der Empfänger der Tests als Prozesse, die Datenbank im lokalen PostgreSQL 17. Oberfläche und
# Schnittstelle laden bei jeder Änderung neu. Ctrl+C hält alles an.
entwicklung: einrichten
	uv run --env-file infra/lokal.env python -m infra.entwicklung

entwicklung-aus:
	uv run python -m infra.entwicklung --aus

# Umgebung in Containern, so wie sie ausgeliefert wird: Datenbank, Objektspeicher,
# Schnittstelle, Steuerung, Oberfläche und der Empfänger der Tests. Das Schema kommt auf den
# neuesten Stand, der Bucket wird eingerichtet. Die Pipeline prüft damit.
umgebung: export PRUEFDATEN_DB = $(CONTAINER_DB)
umgebung: einrichten
	docker compose -f infra/compose.yaml up -d --wait --build
	uv run datenbank-migrieren
	uv run python infra/einrichten.py

umgebung-aus:
	docker compose -f infra/compose.yaml down

# Prüft, ob der Objektspeicher kann, was der Weg einer Messdatei braucht.
# Gegen einen anderen Speicher: dieselben vier Variablen beim Aufruf setzen.
speicherpruefung: export SPEICHER_ENDPUNKT ?= http://localhost:9000
speicherpruefung: export SPEICHER_ZUGANG ?= pruefdaten
speicherpruefung: export SPEICHER_GEHEIMNIS ?= nur-lokal-nur-lokal
speicherpruefung: export EREIGNIS_EMPFAENGER ?= http://localhost:9010
speicherpruefung: einrichten
	uv run pytest infra/speicherpruefung -v --junitxml=junit-speicher.xml

# Schema der lokalen Datenbank auf den neuesten Stand bringen
migrieren: einrichten
	uv run datenbank-migrieren

# Datenbank sichern, und die jüngste Sicherung zur Probe in eine leere Datenbank einspielen
sicherung: einrichten
	uv run python -m infra.sicherung sichern

wiederherstellung-probe: einrichten
	uv run python -m infra.sicherung proben

# Migrationen hin und zurück, Bedingungen der Buchführung, Sichten. Braucht die laufende
# Entwicklung oder Umgebung.
datenbanktests: einrichten
	uv run pytest datenbank/tests $(PARALLEL) -v --junitxml=junit-datenbank.xml

# Übergabedienst und Plattform gegen Speicher und Datenbank, beschickt vom simulierten
# Prüfstand: der ganze Weg einer Messdatei. Braucht die laufende Entwicklung oder Umgebung.
umgebungstests: einrichten
	uv run pytest umgebungstests $(PARALLEL) -v --junitxml=junit-umgebung.xml \
		--cov=pruefdaten_plattform --cov=pruefdaten_agent --cov-report=term-missing:skip-covered
