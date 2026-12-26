"""Handgriffe an ganzen Datenbanken auf dem Server der lokalen Umgebung."""

from sqlalchemy import Connection, text


def entferne_datenbank(verbindung: Connection, name: str) -> None:
    """Entfernt die Datenbank, auch wenn noch Verbindungen offen sind.

    Nicht mit DROP DATABASE … WITH (FORCE): Das will auch die automatische Wartung beenden,
    wenn sie dort gerade läuft, und das darf nur ein Superuser. Ohne FORCE hält der Server
    sie selbst an, dafür sind die eigenen Verbindungen vorher zu trennen.
    """
    verbindung.execute(
        text(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = :name AND usename = current_user"
        ),
        {"name": name},
    )
    verbindung.execute(text(f"DROP DATABASE {name}"))
