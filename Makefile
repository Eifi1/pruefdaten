# Derselbe Befehl läuft lokal und in der Pipeline: make pruefen

.PHONY: einrichten pruefen abhaengigkeiten format umgebung umgebung-aus speicherpruefung migrieren datenbanktests umgebungstests oberflaeche typen sicherung wiederherstellung-probe

einrichten:
	uv sync --all-packages

pruefen: einrichten
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run vulture fachlogik/src plattform/src steuerung/src schnittstelle/src agent/src datenbank/src simulation/src --min-confidence 80
	uv run lint-imports
	uv run pytest --cov --cov-report=term-missing:skip-covered --junitxml=junit.xml

abhaengigkeiten:
	uv run --with pip-audit pip-audit --skip-editable

format:
	uv run ruff format .
	uv run ruff check --fix .

# Oberfläche: Linting, Typen, Tests und Bau. Braucht Node.
oberflaeche:
	cd oberflaeche && npm ci && npm run lint && npm run typecheck && npm test && npm run build

# Nach einer Änderung an der Schnittstelle: Beschreibung und Typen der Oberfläche neu erzeugen
typen: einrichten
	uv run schnittstelle --beschreibung > oberflaeche/src/api/openapi.json
	cd oberflaeche && npm run typen

# Lokale Umgebung: Datenbank, Objektspeicher, Schnittstelle, Steuerung, Oberfläche und der
# Empfänger der Tests. Das Schema kommt auf den neuesten Stand, der Bucket wird eingerichtet.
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
	uv run python infra/sicherung.py sichern

wiederherstellung-probe: einrichten
	uv run python infra/sicherung.py proben

# Migrationen hin und zurück, Bedingungen der Buchführung, Sichten. Braucht make umgebung.
datenbanktests: einrichten
	uv run pytest datenbank/tests -v --junitxml=junit-datenbank.xml

# Übergabedienst und Plattform gegen Speicher und Datenbank, beschickt vom simulierten
# Prüfstand: der ganze Weg einer Messdatei. Braucht make umgebung.
umgebungstests: einrichten
	uv run pytest umgebungstests -v --junitxml=junit-umgebung.xml \
		--cov=pruefdaten_plattform --cov=pruefdaten_agent --cov-report=term-missing:skip-covered
