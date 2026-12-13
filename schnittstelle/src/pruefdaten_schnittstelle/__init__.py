"""Schnittstelle für die Oberfläche.

Die Oberfläche greift nie auf Datenbank oder Speicher zu. Alles, was sie zeigt oder
auslöst, geht durch diese Schnittstelle, und hier werden die Rollen durchgesetzt.

  lesen               alles ansehen, Originaldateien herunterladen
  pruefen             Quarantäne klären, Läufe neu anstossen, über abgebrochene Läufe entscheiden
  fachverantwortung   Rechenvorschriften freigeben
  verwaltung          Abgleich auslösen, technische Meldungen

Lesen darf jede angemeldete Person. Alle sehen alle Projekte.
"""
