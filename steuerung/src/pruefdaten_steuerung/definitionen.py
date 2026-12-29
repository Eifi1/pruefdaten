"""Was Dagster lädt: Aufträge, Sensor, Zeitplan und der Zugang zur Plattform."""

import functools
import warnings
from collections.abc import Iterable
from itertools import batched

import dagster as dg
from sqlalchemy import Engine

from pruefdaten_datenbank.verbindung import Sitzungen, motor, sitzungen_zu
from pruefdaten_fachlogik import VERSION
from pruefdaten_plattform import einstellung
from pruefdaten_plattform.fe.auftrag import beende_verstummte
from pruefdaten_plattform.fe.auftrag import wartende as wartende_fe
from pruefdaten_plattform.fe.rechnen import rechne
from pruefdaten_plattform.freigabe import ist_freigegeben
from pruefdaten_plattform.nachrechnen import veraltete
from pruefdaten_plattform.pruefbericht.ablage import erstelle
from pruefdaten_plattform.pruefbericht.faellig import faellige
from pruefdaten_plattform.speicher import S3Speicher
from pruefdaten_plattform.verarbeiten import (
    Wartend,
    verarbeite,
    verarbeite_alle,
    wartende,
)
from pruefdaten_plattform.verbuchen import abgleich
from pruefdaten_plattform.zugriff import Zugriff

# Dagster kopiert beim Laden jeden Sensor und reicht dabei selbst `owners=[]` weiter. Dann
# warnt es vor diesem Parameter, weil er noch Vorabfassung ist (noch in 1.13.34). Wir setzen
# ihn nicht, die Warnung sagt uns also nichts.
warnings.filterwarnings(
    "ignore",
    message=r"Parameter `owners` of initializer `SensorDefinition\.__init__`",
    category=dg.BetaWarning,
)

# Technische Fehler: drei Wiederholungen nach 30, 60 und 120 Sekunden
WIEDERHOLUNGEN = 3
PAUSE_S = 30.0
# So viele Läufe fordert der Sensor je Durchgang höchstens an
JE_DURCHGANG = 100


SCHON_ANGEFORDERT = dg.SkipReason("Zu allem, was wartet, gibt es schon einen Lauf")
# So merkt sich Dagster den Schlüssel eines Laufs
SCHLUESSEL_DES_LAUFS = "dagster/run_key"


def neue(
    instanz: dg.DagsterInstance, anforderungen: Iterable[dg.RunRequest]
) -> list[dg.RunRequest]:
    """Die ersten JE_DURCHGANG Anforderungen, zu denen es noch keinen Lauf gibt.

    Dagster startet zu einem Schlüssel nur einen Lauf und übergeht jeden weiteren. Kürzt man
    vorher auf hundert, versperren hundert schon angeforderte allen übrigen den Weg.
    """
    gefunden: list[dg.RunRequest] = []
    for gruppe in batched(anforderungen, JE_DURCHGANG, strict=False):
        schluessel = [a.run_key for a in gruppe if a.run_key is not None]
        laeufe = instanz.get_runs(dg.RunsFilter(tags={SCHLUESSEL_DES_LAUFS: schluessel}))
        schon = {lauf.tags[SCHLUESSEL_DES_LAUFS] for lauf in laeufe}
        gefunden += [a for a in gruppe if a.run_key not in schon]
        if len(gefunden) >= JE_DURCHGANG:
            break
    return gefunden[:JE_DURCHGANG]


@functools.cache
def _motor(adresse: str | None) -> Engine:
    """Ein Motor je Adresse für die Lebensdauer des Prozesses, nicht einer je Aufruf."""
    return motor(adresse)


class Plattform(dg.ConfigurableResource):  # type: ignore[type-arg]
    """Zugang zu Datenbank und Speicher. Was fehlt, kommt aus der Umgebung."""

    datenbank: str | None = None
    endpunkt: str | None = None
    bucket: str | None = None
    zugang: str | None = None
    geheimnis: str | None = None

    def sitzungen(self) -> Sitzungen:
        return sitzungen_zu(_motor(self.datenbank))

    def speicher(self) -> S3Speicher:
        if self.endpunkt is None:
            return einstellung.speicher()
        return S3Speicher(self.endpunkt, self.bucket or "", self.zugang or "", self.geheimnis or "")

    def zugriff(self) -> Zugriff:
        return Zugriff(self.sitzungen(), self.speicher())


# --- Verarbeiten: ein Lauf je Datei ------------------------------------------------------


class Auftrag(dg.Config):
    datei_id: int


@dg.op
def verarbeite_datei(context: dg.OpExecutionContext, config: Auftrag, plattform: Plattform) -> str:
    """Klassifiziert die Datei und wertet sie aus. Quarantäne ist ein Ergebnis, kein Fehler."""
    status = verarbeite(plattform.zugriff(), config.datei_id)
    context.add_output_metadata({"status": status, "rechenvorschrift": VERSION})
    return status


def verarbeiten_auftrag(pause_s: float = PAUSE_S) -> dg.JobDefinition:
    @dg.graph(name="verarbeiten")
    def ablauf() -> None:
        verarbeite_datei()

    return ablauf.to_job(
        name="verarbeiten",
        description="Eine eingegangene Messdatei klassifizieren und auswerten",
        # Ein Lauf hat einen Schritt. Ein eigener Prozess je Schritt brächte nur Wartezeit.
        executor_def=dg.in_process_executor,
        op_retry_policy=dg.RetryPolicy(
            max_retries=WIEDERHOLUNGEN, delay=pause_s, backoff=dg.Backoff.EXPONENTIAL
        ),
    )


verarbeiten = verarbeiten_auftrag()


def anforderung(w: Wartend) -> dg.RunRequest:
    """Der Lauf zu einer wartenden Datei. Derselbe Anstoss ergibt denselben Lauf nur einmal."""
    return dg.RunRequest(
        run_key=f"{w.datei_id}-{w.fassung}-{w.anstoss}",
        run_config={"ops": {"verarbeite_datei": {"config": {"datei_id": w.datei_id}}}},
        tags={"datei": str(w.datei_id), "fassung": str(w.fassung), "schluessel": w.schluessel},
    )


@dg.sensor(
    job=verarbeiten,
    minimum_interval_seconds=10,
    default_status=dg.DefaultSensorStatus.RUNNING,
    description="Startet je eingegangener Datei einen Lauf",
)
def eingegangene_dateien(
    context: dg.SensorEvaluationContext, plattform: Plattform
) -> list[dg.RunRequest] | dg.SkipReason:
    # Eine Datei mit vermerktem Fehler wartet auf einen neuen Anstoss durch einen Menschen
    warten = wartende(plattform.sitzungen(), ohne_fehlgeschlagene=True)
    if not warten:
        return dg.SkipReason("Keine Datei wartet")
    return neue(context.instance, map(anforderung, warten)) or SCHON_ANGEFORDERT


@dg.sensor(
    job=verarbeiten,
    minimum_interval_seconds=30,
    default_status=dg.DefaultSensorStatus.RUNNING,
    description="Rechnet nach der Freigabe der installierten Version die betroffenen Dateien nach",
)
def nachzurechnende_dateien(
    context: dg.SensorEvaluationContext, plattform: Plattform
) -> list[dg.RunRequest] | dg.SkipReason:
    sitzungen = plattform.sitzungen()
    if not ist_freigegeben(sitzungen, VERSION):
        return dg.SkipReason(f"Version {VERSION} ist nicht freigegeben")
    # Je Datei und Version ein Lauf. Scheitert er endgültig, steht der Fehler an der Datei, und
    # sie wartet auf einen neuen Anstoss durch einen Menschen
    dateien = veraltete(sitzungen, ohne_gescheiterte=True)
    if not dateien:
        return dg.SkipReason(f"Keine Datei ist mit Version {VERSION} nachzurechnen")
    anforderungen = (
        dg.RunRequest(
            run_key=f"nachrechnen-{datei_id}-{VERSION}",
            run_config={"ops": {"verarbeite_datei": {"config": {"datei_id": datei_id}}}},
            tags={"datei": str(datei_id), "nachrechnen": VERSION},
        )
        for datei_id in dateien
    )
    return neue(context.instance, anforderungen) or SCHON_ANGEFORDERT


# --- Abgleich ----------------------------------------------------------------------------


@dg.op
def gleiche_ab(context: dg.OpExecutionContext, plattform: Plattform) -> None:
    bericht = abgleich(plattform.zugriff(), wer="steuerung")
    context.add_output_metadata(
        {
            "nachverbucht": len(bericht.nachverbucht),
            "nachquittiert": len(bericht.nachquittiert),
            "fehlt_im_speicher": len(bericht.fehlt_im_speicher),
            "wieder_da": len(bericht.wieder_da),
            "alte_lebenszeichen": bericht.alte_lebenszeichen,
        }
    )
    for schluessel in bericht.fehlt_im_speicher:
        context.log.warning(f"Fehlt im Speicher: {schluessel}")


@dg.job(
    description="Speicher und Buchführung vergleichen und ausgleichen",
    executor_def=dg.in_process_executor,
)
def abgleichen() -> None:
    gleiche_ab()


abgleich_alle_15_minuten = dg.ScheduleDefinition(
    name="abgleich_alle_15_minuten",
    job=abgleichen,
    cron_schedule="*/15 * * * *",
    default_status=dg.DefaultScheduleStatus.RUNNING,
)


# --- Neuberechnung -----------------------------------------------------------------------


@dg.op
def rechne_nach(context: dg.OpExecutionContext, plattform: Plattform) -> None:
    """Rechnet alle geprüften Dateien nach, die die installierte Version betrifft."""
    zugriff = plattform.zugriff()
    lauf = verarbeite_alle(zugriff, veraltete(zugriff.sitzungen))
    context.add_output_metadata(
        {
            "rechenvorschrift": VERSION,
            "nachgerechnet": len(lauf.geprueft),
            "quarantaene": len(lauf.quarantaene),
            "fehler": len(lauf.fehler),
        }
    )
    if lauf.fehler:
        # Was schon nachgerechnet ist, bleibt. Ein neuer Lauf nimmt nur den Rest.
        raise dg.Failure(
            description=f"{len(lauf.fehler)} Dateien liessen sich nicht nachrechnen",
            metadata={str(datei): fehler for datei, fehler in lauf.fehler.items()},
        )


@dg.job(
    description="Alle älteren Dateien in einem Lauf nachrechnen, falls der Sensor nicht genügt",
    executor_def=dg.in_process_executor,
)
def neuberechnung() -> None:
    rechne_nach()


# --- Prüfberichte: ein Lauf je fertigem Dauerlauf ----------------------------------------


class Berichtsauftrag(dg.Config):
    versuch_id: int


@dg.op
def erstelle_pruefbericht(
    context: dg.OpExecutionContext, config: Berichtsauftrag, plattform: Plattform
) -> None:
    """Setzt den Prüfbericht als Entwurf. Freigeben muss ihn ein Mensch."""
    fassung = erstelle(plattform.zugriff(), config.versuch_id, wer="steuerung")
    context.add_output_metadata({"fassung": fassung.nummer, "neu": fassung.neu})


@dg.job(
    description="Den Prüfbericht zu einem Dauerlauf als Entwurf erstellen",
    executor_def=dg.in_process_executor,
    op_retry_policy=dg.RetryPolicy(
        max_retries=WIEDERHOLUNGEN, delay=PAUSE_S, backoff=dg.Backoff.EXPONENTIAL
    ),
)
def pruefberichte() -> None:
    erstelle_pruefbericht()


@dg.sensor(
    job=pruefberichte,
    minimum_interval_seconds=60,
    default_status=dg.DefaultSensorStatus.RUNNING,
    description="Erstellt den Prüfbericht, sobald alle geplanten Lastzyklen ausgewertet sind",
)
def faellige_pruefberichte(
    context: dg.SensorEvaluationContext, plattform: Plattform
) -> list[dg.RunRequest] | dg.SkipReason:
    offen = faellige(plattform.sitzungen())
    if not offen:
        return dg.SkipReason("Jeder fertige Dauerlauf hat seinen Prüfbericht")
    # Je Fassung und Stand der Daten ein Lauf. Scheitert er, bleibt der Knopf am Versuch.
    anforderungen = (
        dg.RunRequest(
            run_key=f"pruefbericht-{f.versuch_id}-{f.nummer}-{f.grundlage[:16]}",
            run_config={"ops": {"erstelle_pruefbericht": {"config": {"versuch_id": f.versuch_id}}}},
            tags={"versuch": str(f.versuch_id), "pruefbericht": str(f.nummer)},
        )
        for f in offen
    )
    return neue(context.instance, anforderungen) or SCHON_ANGEFORDERT


# --- FE-Rechnungen: ein Lauf je Rechnung ---------------------------------------------------

# infra/steuerung/dagster.yaml lässt von diesem Merkmal nur einen Lauf gleichzeitig zu. So
# belegen lange Rechnungen nie alle Plätze der Messdateien.
MERKMAL_FE = "fe_rechnung"


class FeAuftrag(dg.Config):
    rechnung_id: int


@dg.op
def rechne_fe(context: dg.OpExecutionContext, config: FeAuftrag, plattform: Plattform) -> None:
    """Rechnet mit CalculiX. Nicht zu konvergieren ist ein Ergebnis, kein Fehler."""
    status = rechne(plattform.sitzungen(), config.rechnung_id)
    context.add_output_metadata({"status": status or "wartete nicht mehr"})


@dg.job(
    description="Eine FE-Rechnung lösen und ihren Fortschritt verbuchen",
    executor_def=dg.in_process_executor,
)
def fe_rechnen() -> None:
    rechne_fe()


@dg.sensor(
    job=fe_rechnen,
    minimum_interval_seconds=5,
    default_status=dg.DefaultSensorStatus.RUNNING,
    description="Startet je angelegter FE-Rechnung einen Lauf",
)
def angelegte_fe_rechnungen(
    context: dg.SensorEvaluationContext, plattform: Plattform
) -> list[dg.RunRequest] | dg.SkipReason:
    sitzungen = plattform.sitzungen()
    for rechnung_id in beende_verstummte(sitzungen):
        context.log.warning(f"FE-Rechnung {rechnung_id} meldet sich nicht mehr")
    warten = wartende_fe(sitzungen)
    if not warten:
        return dg.SkipReason("Keine FE-Rechnung wartet")
    anforderungen = (
        dg.RunRequest(
            run_key=f"fe-{rechnung_id}",
            run_config={"ops": {"rechne_fe": {"config": {"rechnung_id": rechnung_id}}}},
            tags={MERKMAL_FE: str(rechnung_id)},
        )
        for rechnung_id in warten
    )
    return neue(context.instance, anforderungen) or SCHON_ANGEFORDERT


defs = dg.Definitions(
    jobs=[verarbeiten, abgleichen, neuberechnung, pruefberichte, fe_rechnen],
    sensors=[
        eingegangene_dateien,
        nachzurechnende_dateien,
        faellige_pruefberichte,
        angelegte_fe_rechnungen,
    ],
    schedules=[abgleich_alle_15_minuten],
    resources={"plattform": Plattform()},
)
