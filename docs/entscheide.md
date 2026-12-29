# Entscheide

Was festgelegt wurde und warum. Wo es eine echte Wahl gab, steht die Alternative dabei.

## Ablage

| Nr. | Entscheid | Grund | Alternative |
|---|---|---|---|
| 1 | Messdateien gehen vom Messrechner direkt in einen Objektspeicher | Ein Objekt ist erst nach vollständigem Hochladen sichtbar, der Speicher prüft die Prüfsumme und führt Fassungen. Auf einem Netzlaufwerk kann eine halb geschriebene Datei gelesen werden | Netzlaufwerk, wenn die Messrechner nicht anpassbar sind |
| 2 | Metadaten stehen in der Messdatei, keine Begleitdatei | Eine Datei und ihre Beschreibung können sich nicht trennen | Begleitdatei je Messung |
| 3 | Kennwerte in einer Datenbank, Zeitreihen bleiben Dateien | Kennwerte werden gefiltert und verglichen, Zeitreihen selten und als Ganzes gelesen | Zeitreihen in spaltenorientierte Dateien umwandeln: ein späterer Schritt |
| 4 | Im Schlüssel stehen nur Prüfstand und Datum | Auftrag und Projekt ändern sich und lassen sich in der Datenbank korrigieren, ohne Dateien zu verschieben | Auftrag und Projekt im Pfad |
| 5 | Eine Datei je Lastzyklus | Ein Abbruch kostet höchstens einen Lastzyklus, und die Datei ist die Einheit der Auswertung | eine Datei je Dauerlauf |
| 6 | Der Objektspeicher wird an Anforderungen gemessen, nicht an Angaben | `infra/speicherpruefung` prüft sieben Anforderungen gegen jeden Speicher mit S3-Schnittstelle | Auswahl nach Dokumentation |

## Übergabe

| Nr. | Entscheid | Grund |
|---|---|---|
| 7 | «Fertig» heisst umbenannt: Geschrieben wird unter `.tmp` | Das Umbenennen ist ein einziger Schritt des Dateisystems. Ausweichweg für nicht anpassbare Messprogramme: eine Wartefrist ohne Änderung |
| 8 | Die Bestätigung erreicht den Messrechner als Quittung im Speicher | Der Messrechner braucht so nur eine Verbindung, die zum Speicher |
| 9 | Gelöscht wird erst nach Quittung und Frist, bei Platzmangel die ältesten quittierten zuerst | Ohne Quittung nie, auch nicht bei voller Platte: Lieber steht ein Prüfstand, als dass eine Messung fehlt |
| 10 | Gleicher Name mit anderem Inhalt ist eine neue Fassung, gleicher Inhalt wird übergangen | Nichts wird überschrieben, und doppelte Lieferung kostet nichts |
| 11 | Über einen abgebrochenen Lauf entscheidet ein Mensch | Ob ein halber Lastzyklus etwas wert ist, weiss nur das Labor |

## Verarbeitung

| Nr. | Entscheid | Grund |
|---|---|---|
| 12 | Die Meldung des Speichers ist nur der Anstoss, verbucht wird der Stand des Speichers | Doppelte, vertauschte und erfundene Meldungen richten nichts an. Der Eingang braucht deshalb keine Anmeldung |
| 13 | Ein Abgleich läuft regelmässig, auch wenn die Meldungen funktionieren | Er fängt verlorene Meldungen auf und bemerkt gelöschte Dateien |
| 14 | Regeln der Klassifizierung sind Daten, erkannt wird an der Struktur der Datei | Ein neues Messprogramm ist ein neuer Eintrag. Auf einen Namen im Dateikopf ist kein Verlass |
| 15 | Klassifizieren und Auswerten sind ein Schritt mit einer Transaktion | Eine Datei ist ganz ausgewertet oder gar nicht, einen Stand dazwischen gibt es nicht |
| 16 | Quarantäne und technischer Fehler sind getrennt | Das eine klärt das Labor, das andere die Betreuung. Ein Ausfall des Speichers darf keine Datei in die Quarantäne bringen |
| 17 | Je Messgrösse gilt eine Einheit, eine unbekannte Einheit wird nicht geraten | Kennwerte verschiedener Prüfstände sollen vergleichbar sein, ohne nachzudenken |
| 18 | Ein abgebrochener Lauf bekommt eine Vorschau, aber keine Kennwerte | Ein halber Lastzyklus würde den Verlauf eines Dauerlaufs verfälschen |
| 19 | Die Buchführung ist die Wahrheit über den Status, die Steuerung stösst nur an | Fällt die Steuerung aus oder wird sie ersetzt, geht kein Stand verloren |

## Rechnen

| Nr. | Entscheid | Grund |
|---|---|---|
| 20 | Die Rechenvorschriften sind ein eigenes Paket mit eigener Version, das nur von numpy abhängt | Es lässt sich ohne die Plattform prüfen, und jede Zahl trägt die Version, mit der sie entstand |
| 21 | Prüfdateien mit bestätigten Kennwerten, an die Version gebunden | Ein geändertes Ergebnis fällt auf und braucht eine neue Version mit Bestätigung |
| 22 | Eine Version wird sichtbar erst mit der Freigabe, alte Werte bleiben | Das Labor entscheidet, ab wann eine neue Rechnung gilt, und kann vorher vergleichen |
| 50 | Nach einer Freigabe wird nur nachgerechnet, was eine geänderte Rechnung betrifft | Mit wachsendem Bestand wäre alles nachzurechnen teuer, und jeder fertige Lauf bekäme einen neuen Bericht zum Freigeben. Der Preis: In einem Dauerlauf können zwei Versionen stehen, die hier dasselbe rechnen | Alles nachrechnen, oder nur einzelne Kennwerte: spart kaum, weil die Datei ohnehin gelesen wird |
| 23 | Schwingspiele: Rainflow nach dem Vier-Punkt-Verfahren, Residuum verdoppelt | Der Lastzyklus gilt als Block, der sich wiederholt. So schliesst auch das grösste Schwingspiel, und Kollektive lassen sich addieren |
| 24 | Das Kollektiv ist eine Matrix von und nach | Lage und Richtung bleiben erhalten, Schwingbreite und Mittelwert folgen daraus. Die Richtung ist nur bei verschachtelten Schleifen bestimmt, sonst entscheidet das Rauschen: Dafür gibt es die gefaltete Ansicht |
| 25 | Fehlt ein Kanal, fehlt der Kennwert | Es wird nichts ersatzweise aus anderen Signalen abgeleitet |

## Daten und Code

| Nr. | Entscheid | Grund |
|---|---|---|
| 26 | Buchführung normalisiert, Kennwerte als Sternschema | Das eine wird laufend geändert, das andere ausgewertet |
| 27 | Breite Tabellen für das, was jeder Kanal hat, eine schmale für Neues | Typen und einfache Abfragen dort, wo das Schema feststeht. Kein Umbau für einen neuen Kennwert |
| 28 | Dimensionen ohne Historisierung, Fakten auf künstliche Schlüssel | Einfach beginnen, ohne den späteren Weg zu verbauen |
| 29 | Schemaänderungen nur über Migrationen, angewendete werden nie geändert | Jede Datenbank lässt sich auf jeden Stand bringen |
| 30 | Ein Repository mit getrennten Paketen, deren Grenzen die Pipeline prüft | Zusammen ändern, getrennt ausrollen |
| 31 | Die Oberfläche greift nie auf die Datenbank zu, ihre Typen entstehen aus der Beschreibung der Schnittstelle | Rechte an einer Stelle, und eine Änderung der Schnittstelle bricht den Bau der Oberfläche statt ihrer Anzeige |

## Prüfbericht

| Nr. | Entscheid | Grund | Alternative |
|---|---|---|---|
| 32 | LuaLaTeX mit Vorlagen in Jinja2 | Guter Satz, Diagramme aus denselben Daten im selben Dokument, und das Aussehen ändert sich ohne Code. Der Preis: TeX verdoppelt etwa die Grösse des Abbilds | Typst (ein Python-Paket statt TeX), ReportLab (Layout im Code) |
| 33 | Ein Bericht je Dauerlauf, nicht je Lastzyklus | Der Dauerlauf ist, was beurteilt wird. Den einzelnen Lastzyklus zeigt die Oberfläche | |
| 34 | Von selbst entsteht nur ein Entwurf, gültig wird er durch die Fachverantwortung | Ob ein Lauf in Ordnung war, entscheidet ein Mensch mit Namen | |
| 35 | Geänderte Daten ergeben eine neue Fassung, ein überholter Entwurf lässt sich nicht freigeben | Ein freigegebener Bericht ändert sich nie, und niemand gibt etwas frei, das nicht mehr stimmt | |
| 36 | Auch eine neue Rechenvorschrift ergibt neue Fassungen, die wieder freizugeben sind | Eine Freigabe gilt für die Rechenvorschrift, mit der gerechnet wurde. Der Preis: ein Entwurf je betroffenem fertigem Dauerlauf (Nr. 50), auch bei gleichen Werten. Damit das niemand blind durchklickt, nennt jeder Entwurf, was sich seit der letzten Freigabe geändert hat | Neue Fassung nur von Hand, wo schon eine freigegeben ist |
| 37 | PDF/A-3 mit den Kennwerten als CSV im Anhang | Der Bericht bleibt auch ohne die Plattform lesbar und nachrechenbar. Ob er das Format einhält, prüft die Pipeline mit veraPDF | Normales PDF, CSV als eigene Datei daneben |
| 38 | Der Vergleich auf Abruf wird nicht freigegeben und nicht abgelegt | Er ist ein Arbeitsmittel, gültig ist der Prüfbericht je Lauf. Damit das niemand verwechselt, steht es auf jeder Seite. Zulässig ist jeder Lauf mit freigegebenen Kennwerten, das Deckblatt nennt, zu welchem es einen freigegebenen Prüfbericht gibt | Jeden Vergleich ablegen |
| 39 | Verläufe werden beim letzten gemeinsamen Lastzyklus verglichen, höchstens sechs Läufe auf einmal | Der jeweils letzte Wert verschieden langer Läufe vergliche einen alten mit einem neuen Prüfling. Mehr als sechs Linien lassen sich nicht mehr unterscheiden | |
| 40 | Geht ein Vergleich an Kunden, wird er als Bericht abgelegt, mit Kennung, Fassungen und Freigabe | Nach aussen muss feststehen, was jemand bekommen hat und wer es freigegeben hat. Prüfbericht und Vergleichsbericht teilen sich Tabelle und Freigabe, damit die Regeln nur einmal bestehen | Eigene Tabelle je Art |
| 41 | Ablegen lässt sich ein Vergleich erst, wenn zu jedem Lauf der heutige Prüfbericht freigegeben ist | Sonst stünden darin Zahlen, die einzeln niemand freigegeben hat | Erst bei der Freigabe prüfen: ergäbe Entwürfe, die sich nie freigeben lassen |
| 42 | Eine neue Fassung eines Vergleichs entsteht nur von Hand, gemeldet wird sie, wenn ein Kunde die alte hat | Sonst entstünde nach jeder Änderung an einem Lauf ein Entwurf zu jedem je abgelegten Vergleich | Von selbst wie beim Prüfbericht |
| 43 | Die Plattform hält fest, wer welche Fassung bekommen hat, verschickt aber nichts | Nach einer neuen Fassung ist die wichtige Frage, wer noch mit der alten arbeitet. Einträge kommen nur dazu, auch «nicht nötig» ist einer, mit Begründung | Versand per E-Mail aus der Plattform |

## Anmeldung

| Nr. | Entscheid | Grund | Alternative |
|---|---|---|---|
| 44 | Anmeldung über OpenID Connect, der Anmeldedienst steht nur in der Einstellung | Alle üblichen Dienste können es, und die Plattform sieht nie ein Passwort. Ein anderer Dienst ist eine andere Einstellung, kein anderer Code | Kerberos direkt: nur in der Domäne, eigener Code |
| 45 | Gruppen werden in der Schnittstelle zu Rollen, an einer Stelle | Die Oberfläche lässt sich umgehen, eine eigene Liste je Person liefe vom Verzeichnis auseinander. Wer das Haus verlässt, verliert den Zugang ohne Zutun der Plattform | Rollen in der Datenbank pflegen |
| 46 | Auch «lesen» kommt aus einer Gruppe | Sonst sähe jedes Konto des Hauses alle Messungen | Lesen für alle Angemeldeten |
| 47 | Neben jedem Namen steht die unveränderliche Kennung, bei Freigaben auch die Rolle | Namen sind nicht eindeutig und ändern sich. Der Name bleibt, wie er damals war. Einträge von früher bleiben ohne Kennung, erraten wird nichts | Tabelle der Personen: hielte nur den heutigen Namen |
| 48 | Ein entzogenes Recht wirkt, sobald der Zugang abläuft, hier nach fünf Minuten | Das Token wird ohne Rückfrage beim Dienst geprüft, sonst stünde die Plattform bei jedem Ausfall des Dienstes still. Auch der Live-Strom endet mit dem Zugang | Bei jeder Anfrage nachfragen |
| 49 | Die erfundenen Personen der lokalen Entwicklung sind dreifach gesperrt: eigener Schalter, Datenbank auf diesem Rechner, Anfrage von diesem Rechner | Ihre Zugänge gehen ohne Anmeldung an die Oberfläche. Die Einstellung der Zugänge allein darf das nicht auslösen: Früher standen dort Kennwörter | Nur die Adresse der Datenbank prüfen: Sie liegt auch im Betrieb oft auf demselben Rechner oder hinter einem Tunnel |

## Nach der Durchsicht des ganzen Repos

| Nr. | Entscheid | Grund | Alternative |
|---|---|---|---|
| 51 | Alle Sichten zeigen je Messdatei genau eine Version | Vorher suchte jeder Kennwert seine Version selbst. Hatte die neue Version einen nicht mehr, stand der alte neben den neuen, ohne dass man es sah | Je Kennwert die jüngste: mischt Rechenvorschriften |
| 52 | Wann quittiert wurde, steht auch in der Buchführung | Die Statusseite listete sonst bei jedem Aufruf alle Quittungen im Speicher auf. Massgebend für das Löschen bleibt die Quittung im Speicher | |
| 53 | Ein Entscheid über eine liegen gebliebene Messung gilt für einen Stand der Datei | Ein Prüfstand kann denselben Namen noch einmal vergeben. Ein alter Entscheid «verwerfen» hätte die neue Messung gelöscht | Nur der Name |
| 54 | Ein unlesbarer Bericht gilt als verbucht, mit dem Fehler daneben | Er bleibt im Speicher und lässt sich nachsehen. Ohne diese Regel hielte eine einzige kaputte Datei den Abgleich auf | Bei jedem Abgleich noch einmal versuchen |
| 55 | Datenbank und Speicher gehen als ein Wert durch die Plattform (`Zugriff`) | Beide gehören zusammen und standen vorher in fast jeder Parameterliste. Wer handelt und wann, bleibt einzeln, weil es nicht zu jedem Aufruf gehört | Globale Verbindung |
| 56 | Die Steuerung sucht fällige Prüfberichte in zwei Stufen | Sie fragt jede Minute. Zuerst nennt die Datenbank, wo etwas geschah, nur dort wird jede Messdatei verglichen. Der Preis: Stellt ein Prüfstand nur sein Messprogramm um, bekommen seine alten Läufe von selbst keinen neuen Bericht | Bei jeder Frage alles vergleichen |
| 57 | Alte Lebenszeichen bleiben eine Stunde | RustFS schreibt bei jedem Lebenszeichen die Liste aller alten Fassungen neu. Nach einem Tag kostete eines 5,6 s Rechenzeit statt 7 ms. Der Preis: Weiter als eine Stunde zurück lassen sie sich nicht nachsehen | Ein Tag, wie zuerst; ein eigener Bucket ohne Fassungen: sauberer bei vielen Prüfständen, aber ein grösserer Umbau |
| 58 | Den Fortschritt einer FE-Rechnung liest die Plattform aus `.sta` und `.cvg` und verbucht ihn sofort | CalculiX schreibt beide nach jedem Inkrement und jeder Iteration fort. Über die Meldungen der Datenbank (0008) kommt jede Zeile von selbst in die Oberfläche, ein zweiter Weg für Live-Daten entfällt. Verworfen: ein eigener Strom je Rechnung, er bräuchte eine Verbindung von der Steuerung zur Schnittstelle |
| 59 | FE-Meldungen lesen nur die FE-Rechnungen neu | Kleine Modelle melden mehrere Iterationen je Sekunde. Sonst läse jede offene Seite so oft alles neu |
| 60 | Es rechnet höchstens eine FE-Rechnung gleichzeitig, mit zwei Kernen | So bleiben immer Plätze für Messdateien. Auf einem Cluster gilt die Grenze auch, bis jemand sie in `infra/steuerung/dagster.yaml` anhebt |
| 61 | An den Cluster geht eine Rechnung über `sbatch` und einen gemeinsamen Ordner | Die meisten Cluster haben beides schon, und der Fortschritt kommt ohne eigenen Dienst auf den Knoten. Der Auftrag bekommt nur den Suchpfad mit, nicht die Zugänge zu Datenbank und Speicher. Verworfen: die Knoten selbst in die Datenbank schreiben lassen |
| 62 | Ergebnisse kommen als wenige Zahlen in die Datenbank, nicht als Datei in den Speicher | Die Ergebnisdatei hat schon beim Prüfkörper mehrere MB. Gezeigt werden Kraft, Weg, Höchstwerte und eine Seitenfläche. Braucht jemand das ganze Feld, gehört die Datei in den Objektspeicher |

## Nur für dieses Übungsprojekt

| Entscheid | Im Betrieb wäre es |
|---|---|
| PostgreSQL | die Datenbank, die das Haus betreibt |
| RustFS als Objektspeicher | der Speicher der IT, gemessen mit derselben Speicherprüfung |
| Keycloak mit erfundenen Konten | der Anmeldedienst des Hauses, etwa Entra ID oder AD FS. Erprobt ist hier nur Keycloak |
| Lokale Entwicklung ohne Anmeldung, mit Personenwechsel | gibt es nicht: Ohne den Schalter von `make entwicklung` oder mit einer Datenbank auf einem anderen Rechner startet die Schnittstelle so nicht |
| Zeiten ohne Zeitzone gelten als UTC | die Zeitzone des Labors als Einstellung |
| Steuerung in einem Container | Oberfläche und Hintergrunddienst getrennt |
| Meldungen nur in der Oberfläche | zusätzlich per E-Mail an die zuständige Rolle |
