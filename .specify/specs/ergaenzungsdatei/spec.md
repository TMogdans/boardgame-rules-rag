# Spec: Ergänzungsdatei je Spiel — Diagrammwissen als zitierbare Häppchen

- **Spec-ID:** ergaenzungsdatei
- **Kontext-Kürzel:** ERG
- **Tier:** T3 (vorläufig, siehe Abschnitt „Tier“)
- **Status:** Fassung 3 (2026-12-20), nicht abgenommen.
  - Fassung 3 trägt Tobias' Entscheidungen E1 bis E3 vom 2026-12-20 ein (Abschnitt „Entscheidungen
    des Menschen“). Bedeutungsänderung gibt es nur in REQ-ERG-2 Fall 5: Die `id` muss nur noch
    innerhalb der Ergänzung eindeutig sein. Dazu kommen Präzisierungen aus Runde 2 des Kritikers
    (K18 in REQ-ERG-6, Lesart der Vektorgleichheit in REQ-ERG-4, `LLM_MODEL` im Smoke, Grenze G10).
  - Fassung 2 arbeitet die zwei Blocker des Spec-Kritikers aus Runde 1 ein: die Häppchenzahl im
    Smoke ist an die Konfiguration gebunden (400/150 ergibt 48, nicht 32), und `ask` bricht bei
    kaputter Ergänzung ab, statt aus dem alten Stand zu antworten. Dazu kommen Präzisierungen aus
    den Hinweisen (Detektoren REQ-ERG-4 a/c, Nachziehen von Test-Fundstellen in REQ-ERG-6,
    Schwelle der alten Fragen, Grenzen G5 bis G9). Kein REQ ist neu oder gestrichen.
  - Fassung 1: Entwurf der Station `specify`.
- **Grundlage:** Issue TMogdans/boardgame-rules-rag#1 („Golden Set: Diagramm-Falle Karrierebaum“)
  mit den Kommentaren „Probelauf 2026-12-19“ und „Lösungsprobe: Kanten aus den Vektorpfeilen“;
  privates Daten-Repo `boardgame-rules-rag-daten/diagramm-v1/` (README, Golden-Fragen 201–203,
  `laeufe-kanten/`, `prototyp/`); Code-Stand main `78f259b`. Der Mensch hat „Weg C“ gewählt: eine
  von Hand (oder per Agent) gepflegte Ergänzungsdatei je Spiel. Inhalte des Daten-Repos
  (Regeltexte, Chunk-Texte) stehen hier bewusst nicht, nur Verweise.

## User Story

Als Betreiber des lokalen Regel-RAG möchte ich zu einem Spiel eine Datei
`data/<spiel_id>/ergaenzung.jsonl` ablegen, deren Einträge (Text mit Seitenangabe) Wissen
nachtragen, das im Regelheft nur in Diagrammen oder Pfeilen steckt und beim Einlesen verloren
geht, **damit** Fragen dazu aus dem Index beantwortet und mit Seite belegt werden können, die
Herkunft „Ergänzung“ in der Fundstellenzeile sichtbar bleibt und sich an allen Spielen ohne
eine solche Datei nichts ändert.

Erster Anwendungsfall: Food Chain Magnate, Karrierebaum auf PDF-Seite 6. Die Pfeile dort tragen
die Aufstiegswege; die Vision-Verbalisierung hat sie nicht erfasst (Probelauf: 12 von 12
Antworten „keine Angaben“). Die Lösungsprobe mit 32 aus den Vektorpfeilen erzeugten Einträgen
beantwortete die Golden-Fragen 201 und 203 richtig (je 2 von 2 Läufen), 202 nicht. **Der
Anwendungsfall steckt nur in den Daten, nie im Code oder in Tests.**

## Begriffe

| Begriff | Bedeutung |
|---|---|
| **Ergänzung** | Die Datei `data/<spiel_id>/ergaenzung.jsonl` eines Bestands, JSON Lines, ein Eintrag je Zeile. Wird nur gelesen, nie von einem Skript geschrieben. |
| **Ergänzungs-Häppchen** | Ein Index-Häppchen, das aus einem Eintrag der Ergänzung entsteht (nach `zerteile`). |
| **Wissensbasis** | Die `data/<spiel_id>/knowledge.jsonl` eines Altbestands (heutiger Stand). |
| **Herkunft** | Ob ein Häppchen aus der Wissensbasis oder aus der Ergänzung stammt. Bestimmt durch die Datei, aus der es kommt, nicht durch ein Feld im Eintrag (etwa `route`). |
| **Altbestand / Mehr-Bücher-Bestand** | Wie in Spec `mehrbuch-bestand`: Altbestand = `spiel.json` ohne Bücherliste, eine `knowledge.jsonl`. |
| **Anhänge-Gegenstück** | Zum Vergleich gebauter Bestand, dessen `knowledge.jsonl` aus der Wissensbasis und dahinter den Ergänzungs-Einträgen besteht (so lief die Lösungsprobe). |

## Akzeptanzkriterien

### A. Datei und Prüfung

- **REQ-ERG-1** — *Contract, Dateiformat*
  Ein Altbestand kann neben seiner `knowledge.jsonl` eine Datei `data/<spiel_id>/ergaenzung.jsonl`
  haben. Jeder Eintrag hat die Pflichtfelder `id` (ganze Zahl), `spiel_id` (gleich dem
  Verzeichnisnamen), `seite` (ganze Zahl ≥ 1, in derselben Seitenzählung wie die Wissensbasis
  des Bestands) und `text` (Zeichenkette mit mindestens einem Nicht-Leerraum-Zeichen). Optional
  ist `typ`; ist er gesetzt, muss er aus `rag.CHUNK_TYPEN` stammen. Weitere Felder (z. B.
  `spiel`, `route`) sind erlaubt und ohne Wirkung. Fehlt die Datei, ist das kein Fehler und
  ändert nichts (REQ-ERG-6).
  *Detektor:* synthetischer Altbestand (Test-`spiel_id` und Seitenzahlen frei gewählt, nicht FCM)
  mit einer Ergänzung aus zwei gültigen Einträgen, einer davon mit `route` und `spiel`, einer
  ohne `typ` → `rag.py index` meldet „neu“, beide Einträge sind als Häppchen im Index.

- **REQ-ERG-2** — *If/Then, keine stille Übernahme*
  Wenn ein Eintrag der Ergänzung gegen REQ-ERG-1 verstößt, dann bricht die Indexierung dieses
  Bestands mit `KonfigFehler` ab. Die Meldung nennt den Dateipfad, die Zeilennummer und, soweit
  vorhanden, die `id`. Kein Eintrag wird übersprungen, ergänzt oder umgedeutet. Fehlerfälle:
  1. Zeile ist kein JSON-Objekt;
  2. `spiel_id` fehlt oder weicht vom Verzeichnis ab;
  3. `seite` fehlt, ist keine ganze Zahl oder ist < 1 (ein Wahrheitswert zählt nicht als Zahl);
  4. `text` fehlt, ist keine Zeichenkette oder besteht nur aus Leerraum;
  5. `id` fehlt, ist keine ganze Zahl oder kommt in der Ergänzung doppelt vor. Eine `id`, die
     auch in der Wissensbasis vorkommt, ist kein Fehler (Entscheidung E3);
  6. `typ` ist gesetzt, aber nicht aus `rag.CHUNK_TYPEN`;
  7. die Datei enthält keinen einzigen Eintrag (leer oder nur Leerzeilen).

  Wie heute bei einem kaputten Spiel bleibt der alte Index-Stand des Bestands stehen; ein Lauf
  über `--alle` indexiert die übrigen Bestände weiter und endet mit `KonfigFehler` (Exit-Code 2).
  *Detektor:* je Fehlerfall eine synthetische Ergänzung → `KonfigFehler`, Meldung enthält Pfad
  und Zeilennummer (bei Fall 5 beide Zeilen mit der doppelten `id`); die Zeilen des Bestands in der
  Index-Tabelle `chunks` sind vor und nach dem Lauf gleich (Hash über `text`, `seite`, `pos`,
  `emb`); ein zweiter, gültiger Bestand im selben `--alle`-Lauf steht danach auf „neu“.
  Gegenprobe zu Fall 5: Eine Ergänzung, deren `id` auch in der Wissensbasis vorkommt, wird ohne
  Fehler indexiert.
  *Mutationsprobe:* jede der sieben Prüfungen einzeln entfernen → mindestens ihr Fehlerfall-Test
  wird rot.

- **REQ-ERG-3** — *If/Then, Mehr-Bücher-Bestand*
  Wenn ein Bestand in `spiel.json` eine Bücherliste deklariert und in seinem Verzeichnis
  `data/<spiel_id>/ergaenzung.jsonl` liegt, dann bricht die Indexierung dieses Bestands mit
  `KonfigFehler` ab; die Meldung nennt die Datei und sagt, dass Ergänzungen nur für Altbestände
  gelten. Die Datei wird nicht still übergangen. Alter Stand und übrige Bestände wie REQ-ERG-2.
  *Detektor:* synthetischer Zwei-Bücher-Bestand mit gültiger Ergänzungsdatei → `KonfigFehler`
  mit Dateipfad; Index-Zeilen des Bestands unverändert; ohne die Datei läuft derselbe Bestand
  wie heute.

### B. Indexierung

- **REQ-ERG-4** — *When, Aufnahme in den Index*
  Wenn ein Altbestand mit gültiger Ergänzung indexiert wird (`rag.py index`, und damit jeder
  Weg über `aktualisiere_index`: `ask --spiel`, `eval`, `vergleiche`, `messung`), dann gilt:
  - Die Ergänzungs-Häppchen stehen im Index **hinter** allen Häppchen der Wissensbasis, in der
    Reihenfolge der Datei, geschnitten mit `zerteile` und derselben `CHUNK_SIZE`/`CHUNK_OVERLAP`
    wie die Wissensbasis. Positionen, Texte und Seiten der Wissensbasis-Häppchen bleiben, wie
    sie ohne Ergänzung wären. Für die Vektoren gilt als Maßstab das Anhänge-Gegenstück (gleiche
    Einbettungsfolge, so wie in der Lösungsprobe), nicht ein Bau ohne Ergänzung: Teilen sich
    Ergänzungs- und Wissensbasis-Häppchen einen Batch (`EMBED_BATCH`), sind die Vektoren nur dann
    bitgleich zu einem Bau ohne Ergänzung, wenn Ollama batch-unabhängig einbettet. Diese Frage
    ist im README als offene Messgröße geführt.
  - Jede Index-Zeile trägt ihre Herkunft. `lade_spiel` liefert für ein Ergänzungs-Häppchen
    zusätzlich das Feld `herkunft` mit dem Wert `"ergaenzung"`; der Wert stammt aus der Zeile
    des Index, nicht aus der Datei zur Abfragezeit. Wissensbasis-Häppchen haben kein neues
    Feld (gleiches Dict wie heute). `doc` bleibt bei beiden `"knowledge"`.
  - Die Ausgabe von `rag.py index` enthält für einen Bestand mit Ergänzung unter seiner
    Statuszeile eine weitere Zeile `    ergaenzung: <n> Haeppchen`; ohne Ergänzung ist die
    Ausgabe unverändert.
  *Detektor:* (a) Bestand mit Wissensbasis K und Ergänzung E gegen sein Anhänge-Gegenstück aus
  K+E: `lade_spiel` liefert dieselbe Folge von (`seite`, `text`) und bitgleiche Vektoren
  (deterministische Embedding-Attrappe), die Index-Spalte `typ` ist zeilenweise gleich; die ersten |K| Häppchen haben kein Feld `herkunft`,
  alle weiteren `herkunft == "ergaenzung"`. (b) Herkunft aus der Zeile: nach dem Indexbau die
  Ergänzungsdatei löschen und `lade_spiel` direkt aufrufen → die Häppchen tragen weiter
  `herkunft`. (c) Geteilt wird wie bei der Wissensbasis, sobald ein Text länger ist als die
  Schrittweite `CHUNK_SIZE − CHUNK_OVERLAP`, nicht erst ab `CHUNK_SIZE`: Bei 400/150 ergibt ein
  Eintrag mit 250 Zeichen 1 Häppchen, einer mit 251 Zeichen 2, alle mit seiner Seite; die Zahl
  ist je Eintrag gleich der Länge von `zerteile(text)`. (d) Index-Ausgabe nennt die Zahl der
  Ergänzungs-Häppchen.

- **REQ-ERG-5** — *Contract, Fingerprint*
  Der Stand eines Altbestands im Index (`staende.fingerprint`, `rag.bestand_fingerprint`) hängt
  von Wissensbasis **und** Ergänzung ab:
  - **ohne** Ergänzung ist er bitgleich zu `fingerprint(knowledge.jsonl, konfig)` wie vor dieser
    Spec;
  - **mit** Ergänzung ändert ihn jede Byte-Änderung an einer der beiden Dateien, ebenso das
    Hinzufügen oder Entfernen der Ergänzung und das Verschieben eines Eintrags von einer Datei
    in die andere (die Dateigrenze geht in den Fingerprint ein).

  Ein `index`-Lauf ohne Änderung meldet „aktuell“ und bettet nichts ein. Nach dem Entfernen der
  Ergänzung meldet der nächste Lauf „neu“; der Index des Bestands gleicht dann dem eines frisch
  gebauten Bestands ohne Ergänzung.
  *Detektor:* Embedding-Zähler wie in `test_index.py`: zweiter Lauf 0 Texte; Änderung eines
  Bytes in der Ergänzung (auch hinter dem ersten KiB, gleiche Größe, alte mtime) → „neu“;
  Datei hinzufügen → „neu“; Datei entfernen → „neu“ und anschließend Zeilen gleich einem
  Frischbau ohne Ergänzung; letzte Zeile der Wissensbasis an den Anfang der Ergänzung
  verschieben → anderer Fingerprint. Ohne Ergänzung: `bestand_fingerprint ==
  fingerprint(knowledge_pfad, konfig)`.
  *Mutationsprobe:* Ergänzung nicht in den Fingerprint → Test „Byte-Änderung“ rot; Dateien
  ohne Trennung verketten → Test „Verschieben“ rot.

- **REQ-ERG-6** — *If/Then, Rückwärtskompatibilität*
  Wenn ein Bestand keine Ergänzung hat, dann sind Index-Inhalt, Fingerprint, Retrieval,
  Quellenköpfe im Prompt, Pipe-Fußzeile, `ask`-Ausgabe, Entscheidungstexte und Eval-/Messausgaben
  **gleich zum Stand vor dieser Spec** (main `78f259b`). `regression_referenz.json`,
  `pipe_referenz.json`, `pipe_verlauf_referenz.json` und alle bestehenden Tests einschließlich
  `test_mutationen.py` und `messung/` bleiben ohne Änderung ihrer Sollwerte grün. Erlaubt ist
  nur, Fundstellen nachzuziehen, die diese Spec im Quelltext verschiebt, ohne dass sich die
  Erwartung ändert: der Suchtext `"SCHNITTSTELLE = 8"` in `test_pipe_index.py`
  (`test_zu_alte_schnittstelle`, `clone_mit`) wird zur neuen Nummer (REQ-ERG-11), und die
  Mutationen P31 („veralteter Index wird still benutzt“), K18 („fehlender Stand wird als
  ‚veraltet‘ diagnostiziert“, sucht dieselbe Zeile wie P31) und P34 („Spiel-Cache ohne spiel_id
  im Schlüssel“) in `test_mutationen.py` zielen auf die Zeilen, die REQ-ERG-10 in
  `openwebui_pipe.py` ändert. Jede dieser Mutationen muss danach weiter gefangen werden. Braucht der
  Index für die Herkunft eine Erweiterung des Schemas, dann per neuer Spalte nach dem Muster von
  REQ-MB-3: Ein vorhandener Index-Stand bleibt gültig, wird nicht neu eingebettet und ist auch
  read-only (Pipe-Mount) mit dem neuen Code lesbar. Für Mehr-Bücher-Bestände ohne
  Ergänzungsdatei gilt dasselbe.
  *Detektor:* bestehende Suite unverändert grün; Diff der drei Referenzdateien leer.
  Migrationstest: ein mit dem Code von `78f259b` gebauter Index (im Test synthetisch erzeugt,
  ohne die neue Spalte) → `rag.py index --alle` mit dem neuen Code meldet „aktuell“,
  Embedding-Zähler 0, Abfrageergebnisse gleich denen vorher; derselbe Index read-only geöffnet
  liefert über `lade_spiel` dieselben Häppchen ohne Feld `herkunft`.

- **REQ-ERG-7** — *Architektur, nur lesen*
  Kein Skript schreibt in eine Ergänzungsdatei oder legt sie an; `rag.py index` liest sie nur.
  Liegt sie als Symlink vor, wird durch ihn gelesen (wie bei der Wissensbasis erlaubt), nie
  geschrieben. Tests arbeiten ausschließlich in Temp-Verzeichnissen über `testumgebung.py` mit
  synthetischen Inhalten; kein Test liest oder schreibt Dateien aus einem Daten-Repo oder einem
  Clone mit Verweisen auf Live-Daten.
  *Detektor:* Ergänzung als Symlink auf eine Datei im Temp-Verzeichnis; nach `index`, `ask`,
  `eval` sind Inhalt (Hash) und mtime des Ziels unverändert, und neben dem Symlink ist keine
  neue Datei entstanden.

### C. Retrieval, Antwort und Fundstelle

- **REQ-ERG-8** — *Contract, Gleichbehandlung im Retrieval und im Prompt*
  Ergänzungs-Häppchen sind Kandidaten wie Wissensbasis-Häppchen, und zwar in der Vektorsuche, in
  BM25 (`HYBRID=1`) und im Reranker-Kandidatenfeld (`RERANK=1`). Es gibt keinen Bonus, keinen
  Malus und keinen eigenen Filter. `DROP_TYPES` wirkt auf sie wie auf Wissensbasis-Häppchen
  (über `typ`). Der Quellenkopf im Prompt ist für beide Herkünfte derselbe
  (`[knowledge, Seite N]`); das Modell sieht keine Kennzeichnung.
  *Detektor:* Bestand mit Ergänzung gegen sein Anhänge-Gegenstück, je Fragen-Satz mit einer
  Frage, deren bester Treffer ein Ergänzungs-Häppchen ist, und einer, bei der keines unter die
  Top-k kommt, in den drei Modi Vektor, `HYBRID=1`, `HYBRID=1 RERANK=1` (Reranker-Attrappe):
  Top-k gleich in `text`, `seite`, Reihenfolge und Score; die Nachrichten aus
  `baue_nachrichten` sind byte-gleich. Ein Ergänzungs-Eintrag mit `typ: "flavor"` fehlt bei
  `DROP_TYPES=flavor` in den Kandidaten, einer mit `typ: "regel"` nicht.

- **REQ-ERG-9** — *Contract, Kennzeichnung in Fußzeile und CLI*
  Ein Ergänzungs-Häppchen ist wie jede Fundstelle mit seiner Seite zitierbar und dabei als
  Ergänzung erkennbar:
  - Die Fußzeile der Pipe (Index-Weg, `fundstellen_spiel`) nennt es im Abgerufen-Teil als
    `S. <seite> Ergänzung (<score>)`, Wissensbasis-Häppchen unverändert als
    `S. <seite> (<score>)`. Die Seitenliste im Teil „Quelle: <Spiel>, Seite(n) …“ ist
    unverändert (jede Seite einmal, gleich welcher Herkunft).
  - Die Fußzeile bleibt einzeilig und wird von `ohne_fusszeile` wie bisher aus dem Verlauf
    entfernt.
  - `rag.py ask --spiel` kennzeichnet den Eintrag eines Ergänzungs-Häppchens in der Zeile
    „Abgerufen:“ mit „Ergänzung“; die übrigen Einträge sind unverändert.
  - Sprachmodus (keine Fußzeile) und die Seitenangaben des Entscheidungsschritts
    („Naechste Fundstellen: …“, B-Hinweis) bleiben unverändert; der Judge bewertet wie bisher.
  *Detektor:* Pipe-Antwort (Attrappen wie `test_pipe_index.py`) für eine Frage, deren Top-k ein
  Wissensbasis- und ein Ergänzungs-Häppchen derselben Seite enthält → Fußzeile enthält genau
  einmal `S. <seite> Ergänzung (` und einmal `S. <seite> (`, „Seite <seite>“ einmal; eine
  Folgefrage mit diesem Verlauf schickt dem LLM keinen Text der Fußzeile. `ask`-Ausgabe: der
  Ergänzungs-Eintrag enthält „Ergänzung“, die anderen sind byte-gleich zur Ausgabe des
  Anhänge-Gegenstücks. *Mutationsprobe:* Kennzeichnung aus der Fußzeile entfernt → Test rot;
  Kennzeichnung an jedes Häppchen → Test rot.

- **REQ-ERG-10** — *When, Pipe erkennt einen veralteten Stand*
  Wenn neben dem Index der Pipe (`data/` gemountet, wie heute für die Wissensbasis) eine
  Ergänzung seit dem letzten `rag.py index` hinzugekommen, geändert oder entfernt worden ist,
  dann antwortet die Pipe für diesen Bestand mit der sichtbaren „veraltet“-Meldung samt
  `rag.py index <spiel_id>`-Hinweis und nicht aus dem alten Stand; andere Spiele bleiben
  nutzbar. Nach dem `index`-Lauf antwortet sie ohne Neustart aus dem neuen Stand (der Cache der
  Pipe berücksichtigt die Ergänzung). Ein Bestand mit unveränderter Ergänzung bekommt keine
  „veraltet“-Meldung. (Hinweis aus dem Code: Heute vergleicht die Pipe einen Altbestand mit dem
  Fingerprint der Wissensbasis allein, `openwebui_pipe.py:391`. Mit REQ-ERG-5 ergäbe das bei
  vorhandener Ergänzung eine dauerhaft falsche „veraltet“-Meldung.)
  *Detektor:* wie `TestAktualitaet` in `test_pipe_index.py`, je einmal für Hinzufügen, Ändern
  und Entfernen der Ergänzung → Meldung enthält „veraltet“ und den Index-Befehl, das LLM wurde
  nicht gerufen; nach `index` erscheint bzw. verschwindet `Ergänzung` in der Fußzeile; Bestand
  mit unveränderter Ergänzung → normale Antwort.

- **REQ-ERG-11** — *If/Then, Schnittstelle zwischen Pipe und rag.py*
  Wenn die Pipe dieser Fassung ein `rag.py` lädt, das Ergänzungen nicht unterstützt, dann
  antwortet sie mit dem bestehenden sichtbaren Schnittstellen-Fehler und nicht mit einer
  Antwort, die eine vorhandene Ergänzung still übergeht. Dazu steigt `rag.SCHNITTSTELLE`, und
  `MIN_SCHNITTSTELLE` der Pipe zieht nach.
  *Detektor:* wie der bestehende Schnittstellen-Test (`clone_mit` mit der alten
  `SCHNITTSTELLE`) → Fehlermeldung mit Versionsangabe, kein LLM-Aufruf.

### D. Messung

- **REQ-ERG-12** — *Contract, Herkunft im Messprotokoll*
  `messung/lauf.py` schreibt in `antworten.jsonl` für eine Frage, unter deren Treffern mindestens
  ein Ergänzungs-Häppchen ist, zusätzlich den Schlüssel `herkunft`: eine Liste parallel zu
  `abgerufen` mit `"knowledge"` oder `"ergaenzung"` je Treffer. Zeilen ohne Ergänzungs-Treffer
  sind byte-gleich zum Stand vor dieser Spec. Die Wertung ist unverändert: Ein
  Ergänzungs-Häppchen auf Seite N zählt für eine erwartete Seite N wie ein
  Wissensbasis-Häppchen.
  *Detektor:* Messlauf über einen synthetischen Bestand mit Ergänzung und zwei Fragen (eine mit,
  eine ohne Ergänzungs-Treffer) → erste Zeile hat `herkunft` passend zu den Treffern, zweite
  Zeile byte-gleich zur Zeile des Laufs auf dem Anhänge-Gegenstück; die Zusammenfassung von
  `bewerte`/`eval` zählt den Retrieval-Treffer der ersten Frage.

### E. Nicht-funktional

- **REQ-ERG-13** — *Architektur, Daten statt Code*
  Spielnamen, Karten, Seiten oder Texte des Anwendungsfalls kommen weder im Code noch in
  Tests vor; der Mechanismus kennt nur Dateiname, Felder und Prüfregeln. Inhalte aus dem
  privaten Daten-Repo werden nicht ins öffentliche Repo übernommen, auch nicht als Testdaten.
  *Detektor:* Die Wirkungstests von REQ-ERG-1 bis -12 laufen auf synthetischen Beständen mit
  frei gewählter `spiel_id` (nicht `food-chain-magnate`) und anderer Seitenzahl als 6; ein
  Bestand mit Ergänzung unter einer beliebigen zweiten `spiel_id` verhält sich gleich (kein
  Sonderfall im Code). Die Herkunft der Testdaten prüft das Review des End-PR.

## Annahmen

Markierung **[Produktentscheidung]**: Hier habe ich die engste Lesart genommen; für Nutzer
käme bei einer anderen Lesart etwas anderes heraus. A1 und A3 hat Tobias inzwischen entschieden
(E1, E2), A2 hat der Kritiker in Runde 2 nicht vorgelegt.

- **A1 Frage 202 und Retrieval (entschieden, E1):** Dieser Schritt liefert nur den
  Mechanismus. Retrieval, Ranking, `TOP_K` und Prompt bleiben unverändert (REQ-ERG-8). Frage 202
  (sinngemäß: ob der Trainer weiter geschult werden kann) bleibt daher voraussichtlich verfehlt, weil das
  Trainer-Häppchen nicht unter die Top 4 kommt. Grund: Jede Abhilfe (anderer Text der Einträge,
  Boost, größeres `TOP_K`, Hybrid) wäre an drei Fragen gemessen und läuft Gefahr, auf sie
  überangepasst zu sein. Folge-Issue F1.
- **A2 [Produktentscheidung] Mehr-Bücher-Bestand:** Ergänzungen gelten nur für Altbestände. Im
  Mehr-Bücher-Bestand wird eine Ergänzungsdatei mit `KonfigFehler` abgelehnt (REQ-ERG-3), nicht
  still ignoriert. Grund: Dort braucht jedes Häppchen `buch_id`, `fassung`, `abschnittspfad`,
  `inhaltsart` und gedruckte Seite, und die Fassungsregeln wirken über die Buchzuordnung. Ob die
  Ergänzung je Spiel (mit `buch_id` je Eintrag) oder je Buch (`buecher/<buch_id>/ergaenzung.jsonl`)
  liegt, ist eine eigene Entscheidung. Heute gibt es dafür keinen Anwendungsfall. Folge-Issue F2.
- **A3 Kennzeichnung nur außerhalb des Prompts (entschieden, E2):** Das Modell sieht
  Ergänzungs-Häppchen mit demselben Quellenkopf wie Heft-Häppchen (`[knowledge, Seite 6]`),
  so wie in der Lösungsprobe gemessen. Erkennbar ist die Ergänzung in Pipe-Fußzeile,
  `ask`-Ausgabe und Messprotokoll. Ein eigener Kopf (etwa `[Ergänzung, Seite 6]`) könnte die
  Antworten ändern (das Modell zitiert oder gewichtet anders) und wäre nicht gemessen.
- **A4 Wortlaut der Kennzeichnung:** `S. 6 Ergänzung (0.812)` in der Fußzeile, „Ergänzung“ in der
  `ask`-Ausgabe, `"ergaenzung"` als Feldwert. Eine Kleinigkeit, die sich ohne Logikänderung
  anpassen lässt.
- **A5 Seitenzählung:** `seite` folgt der Zählung der Wissensbasis des Bestands (bei FCM die
  physische PDF-Seite, wie im Golden Set). Es gibt keinen Abgleich gegen die Seitenzahl des PDF
  oder gegen die Seiten der Wissensbasis, weil eine Diagrammseite auch ohne Wissensbasis-Häppchen
  vorkommen kann. Siehe Bekannte Grenze G2.
- **A6 IDs:** `id` ist Pflicht, eine ganze Zahl und **innerhalb der Ergänzung** eindeutig
  (Entscheidung E3). Über die Wissensbasis hinweg wird nicht geprüft; auf den Index wirkt die
  `id` nicht. Sie dient nur dazu, einen Eintrag in Fehlermeldungen und bei der Pflege eindeutig
  zu benennen. Die IDs der Wissensbasis selbst prüft diese Spec nicht (heutiger Stand).
- **A7 Felder `spiel` und `route`:** Pflicht ist nur `spiel_id`. Der Auftrag nennt „falsches
  Spiel“ ausdrücklich als Fehler, der nicht still durchrutschen darf, und erkennen lässt er sich
  nur an einer Angabe im Eintrag. Eine optionale `spiel_id` würde eine Datei, die ohne sie in das
  falsche Spielverzeichnis kopiert wird, ungeprüft durchlassen. Der Indexer verlangt dasselbe
  heute von der Wissensbasis (`lies_spiel_chunks`). `spiel` und `route` sind optional und ohne Wirkung. Die Herkunft
  kommt aus der Datei, nicht aus `route`. Die Einträge der Lösungsprobe haben weder `spiel` noch
  `spiel_id` und werden deshalb abgelehnt, bis `spiel_id` ergänzt ist (Gegenfall im Smoke).
- **A8 `typ`:** optional. Ist er gesetzt, muss er aus `CHUNK_TYPEN` stammen, denn ein Tippfehler
  in einer von Hand gepflegten Datei soll nicht still als „kein Typ“ durchgehen. `DROP_TYPES`
  wirkt wie bei der Wissensbasis, ein `flavor`-Eintrag fällt beim Pipe-Standard
  `flavor,meta` also weg.
- **A9 Leere Datei:** Eine leere Datei ist ein Fehler. Sie würde sonst den Fingerprint ändern und
  neu einbetten, ohne etwas zu ergänzen.
- **A10 Einbetten bei Änderung:** Ändert sich die Ergänzung, wird der ganze Altbestand neu
  eingebettet, wie heute bei einer Änderung der Wissensbasis. Inkrementelles Einbetten nur der
  Ergänzung ist nicht verlangt; ein Altbestand hat wenige hundert Häppchen.
- **A11 Ein Weg:** Nur der Index-Weg (`data/<spiel_id>/`) kennt Ergänzungen. Der Einzeldatei-Weg
  (`knowledge.jsonl` neben `rag.py`) und der alte Pipe-Weg ohne `INDEX_PATH` bleiben unberührt.
- **A12 Deploy-Reihenfolge:** Weil `MIN_SCHNITTSTELLE` steigt (REQ-ERG-11), scheitert eine neue
  Pipe mit einem alten `rag.py`-Clone sichtbar für **alle** Spiele (bestehendes Muster). Auf
  Drachenhort heißt das: erst den Clone aktualisieren, dann die Pipe.
- **A13 Veraltet-Prüfung:** Die Pipe prüft die Ergänzung nur, wenn `data/` neben dem Index
  sichtbar ist, so wie heute die Wissensbasis.
- **A14 Messprotokoll (REQ-ERG-12):** Aufgenommen, weil die Messgrundlage (201–203) und die
  Diagnose zu 202 („Häppchen nicht unter den Top 4“) erkennen müssen, ob ein Ergänzungs-Häppchen
  im Kontext lag. Da die Seite gleich ist, sagt `abgerufen` das allein nicht. Zwischenschritte
  von Ketten bekommen kein `herkunft` (Grenze G4).
- **A15 Basisstand:** main `78f259b`. Der ungemergte Branch `devloop/einlese-qualitaet` (Spec 2a)
  ändert `rag.py` im Mehr-Bücher-Pfad (`buch_stuecke`, `_aktualisiere_buecher`). Diese Spec
  berührt den Altbestand-Pfad und `bestand_fingerprint`, ein Merge-Konflikt in der Nähe ist
  möglich.
- **A16 Daten bleiben privat:** Die Ergänzungsdatei für FCM und die Golden-Fragen 201–203
  bleiben im privaten Daten-Repo. Sie in `data/` auf Drachenhort abzulegen ist ein Schritt beim
  Ausrollen, nicht Teil dieser Spec.

## Entscheidungen des Menschen

Tobias, 2026-12-20, im Chat. Die Frage des Koordinators lautete: „Nimmst du bei 1 und 2 jeweils
A, und soll ich die id-Prüfung auf die Ergänzungsdatei beschränken lassen?“ Die Antwort war
„ja“.

- **E1 Frage 202 (Spec-Kritiker Runde 2, offene Entscheidung zu A1):** Wird Frage 202
  (Retrieval) in diesem Schritt angegangen? → **Option A:** Nur der Mechanismus. Retrieval,
  `TOP_K` und Prompt bleiben unverändert, 202 geht als Folge-Issue F1 weiter (A1, REQ-ERG-8).
- **E2 Kennzeichnung (Spec-Kritiker Runde 2, offene Entscheidung zu A3):** Wo wird eine Ergänzung
  als solche erkennbar? → **Option A:** Nur außerhalb des Prompts, also in Pipe-Fußzeile,
  `ask`-Ausgabe und Messprotokoll. Prompt und Sprachausgabe bleiben unverändert; die Grenze
  steht in G5 (A3, REQ-ERG-8, REQ-ERG-9, REQ-ERG-12).
- **E3 id-Eindeutigkeit (Spec-Kritiker Runde 2, Hinweis `nicht_verlangt` zu REQ-ERG-2 Fall 5):**
  Gilt die Eindeutigkeit über Wissensbasis und Ergänzung hinweg? → **Nein**, nur innerhalb der
  Ergänzungsdatei. Die Prüfung gegen die Wissensbasis entfällt (REQ-ERG-2 Fall 5, A6, G6). Die
  REQ-ID bleibt stabil.

## Abgrenzung (nicht in dieser Spec)

- Erzeugen der Ergänzung, also die Kanten-Erkennung aus Vektorpfeilen
  (`diagramm-v1/prototyp/kanten.py`, `kanten_chunks.py`). Sie bleibt Prototyp im Daten-Repo.
- Verallgemeinerung über FCM hinaus: Die Bestandsaufnahme fand in 6 Heften (235 Seiten) nur diese
  eine Seite, auf der die Pfeile Regelwissen tragen.
- Änderungen am Retrieval für Frage 202 (A1).
- Ergänzungen im Mehr-Bücher-Bestand (A2).
- Ausrollen auf Drachenhort: Live-Clone aktualisieren, Datei ablegen, Golden Set erweitern.
- Haiku-Urteil zu Frage 2 (CFO, fehlender `beleg` im alten FCM-Golden-Eintrag): eigene Baustelle
  laut Daten-README.

## Bekannte Grenzen

- **G1** Der Mechanismus prüft Form, nicht Wahrheit. Eine falsche oder unvollständige Ergänzung
  (z. B. eine Karte fälschlich ohne Aufstieg) wird mit Seitenangabe zitiert und wirkt wie ein
  Heftbeleg. Die Richtigkeit verantwortet, wer die Datei pflegt (Lösungsprobe: 24 von 24 Kanten
  gegen das gerenderte Seitenbild abgeglichen). Siehe Folge-Issue F3.
- **G2** Eine Seitenzahl, die es im Heft nicht gibt (Tippfehler 66 statt 6), wird nicht erkannt
  (A5).
- **G3** Eine Datei an einer anderen Stelle, etwa `buecher/<buch_id>/ergaenzung.jsonl` oder mit
  anderem Namen, ist keine Ergänzung und wird nicht gemeldet.
- **G4** Zwischenschritte von Ketten in `antworten.jsonl` führen kein `herkunft`.
- **G5** Das Modell kann Ergänzung und Heft nicht unterscheiden (A3). Das ist gewollt, solange es
  nicht gemessen ist. Auch im Sprachmodus (keine Fußzeile, z. B. Home Assistant) und in den
  Seitenangaben des Entscheidungsschritts ist eine Ergänzung nicht als solche erkennbar; dort
  hört oder liest der Nutzer nur „Seite 6“.
- **G6** Strenge der Pflichtfelder (A6, A7): Eine Ergänzung ohne `spiel_id` oder `id` wird
  abgelehnt, auch wenn ihr Inhalt richtig ist; das gilt auch für die unveränderte Datei der
  Lösungsprobe. Wird die Wissensbasis neu eingelesen, merkt der Mechanismus das nicht
  (Entscheidung E3). Verschiebt sich dabei etwa die Seitenzählung, zitiert die Ergänzung
  weiter ihre alte Seite. Nach einem Neueinlesen ist die Ergänzung von Hand zu prüfen.
- **G7** `DROP_TYPES`-Wächter (`pruefe_typ_feld`): Er prüft, ob irgendein Häppchen ein `typ` hat.
  Hat die Wissensbasis keine Typen, die Ergänzung aber schon, greift der Abbruch nicht mehr, und
  `DROP_TYPES` filtert nur Ergänzungs-Häppchen. Konstruierter Fall; alle echten Bestände sind
  klassifiziert.
- **G8** `rag.py vergleiche` misst den Gleichstand zwischen altem Einzeldatei-Weg und Index. Bei
  einem Bestand mit Ergänzung meldet es bei Fragen mit Ergänzungstreffer „ABWEICHEND“ (Exit 1).
  Das ist erwartet, denn der alte Weg kennt keine Ergänzung.
- **G9** `messung/retrieval.py` ordnet Seiten nach der `route` der Wissensbasis zu
  (`vision_seiten`); ein Ergänzungs-Treffer auf einer Vision-Seite (FCM S. 6) zählt dort als
  Vision-Treffer.
- **G10** Ergänzung als Symlink (REQ-ERG-7): Das Ziel muss im Pipe-Mount (`data/`) liegen. Zeigt der
  Symlink nach außen, etwa ins private Daten-Repo, liest `rag.py index` auf dem Host die Datei,
  im Container der Pipe ist der Symlink aber kaputt. Die Pipe meldet dann für das Spiel dauerhaft
  „veraltet“ (REQ-ERG-10). Beim Ausrollen wird deshalb eine echte Datei abgelegt.
- **G11** Mehr-Bücher-Bestand mit abgelegter `ergaenzung.jsonl`: `rag.py index` bricht laut mit
  KonfigFehler ab (REQ-ERG-3). Die Pipe zeigt dagegen keine „veraltet“-Meldung und antwortet aus dem
  vorhandenen Index ohne die Datei, weil der Mehrbuch-Zweig nur `bestand_fingerprint` vergleicht
  (`openwebui_pipe.py:389`). Konstruierter Fall, kein Anwendungsfall.
- **G12** Die „veraltet“-Meldung der Pipe nennt bei jedem Altbestand auch den Pfad der
  Ergänzungsdatei („… oder die Ergaenzung … (auch neu hinzugekommen oder entfernt)“), auch wenn
  keine existiert (`openwebui_pipe.py:401`). Der Text ist gegenüber dem Stand vor dieser Spec
  geändert; er fällt nicht unter die Gleichheitsliste von REQ-ERG-6.
- **G13** Lesart zu REQ-ERG-1/-2: `"typ": null` gilt als gesetzt und wird als unbekannter `typ`
  abgelehnt (`rag.py:497`, Exit 2); ein BOM am Dateianfang ergibt „Zeile 1 ist kein JSON-Objekt“.
  Beides ist laut, nicht still; kein Test deckt `null` ab. Ebenso: Ein Symlink `ergaenzung.jsonl`
  ins Leere lässt `rag.py index` mit KonfigFehler abbrechen, die Pipe behandelt ihn als fehlende
  Datei (siehe G10).
- **G14** Die Zeile `ergaenzung: n Haeppchen` erscheint bei jedem `index`-Lauf eines Bestands mit
  Ergänzung, auch bei Status „aktuell“.
- **G15** Übergangsfenster beim Ausrollen: Eine alte Pipe (MIN_SCHNITTSTELLE 8) mit neuem Clone
  meldet für einen Bestand mit Ergänzung dauerhaft „veraltet“ mit dem Hinweis auf die
  `knowledge.jsonl`; `rag.py index` behebt das dort nicht (gemessen: 0 LLM-Aufrufe). Abgedeckt
  durch die Reihenfolge „erst Clone, dann Pipe“ (Annahme A12, Abschnitt „Nach dem Deploy“).
- **G16** Der Pipe-Cache erkennt Änderungen an der Ergänzung wie bei `knowledge.jsonl` über mtime,
  Größe und inode. Eine Änderung bei gleicher Größe und zurückgesetzter mtime bleibt im Cache
  unbemerkt, bis sich der Index ändert (der Fingerprint in `rag.py` erkennt sie).

## Folge-Issues

- **F1** Frage 202: Retrieval-Verbesserung für Diagramm-Ergänzungen, gemessen an mehr als den
  drei Fragen (z. B. weitere Golden-Fragen zu Endkarten), ohne Überanpassung.
- **F2** Ergänzungen im Mehr-Bücher-Bestand: je Spiel mit `buch_id` oder je Buch.
- **F3** Schutz gegen falsche „kein Aufstieg“-Aussagen bei unvollständig gelesenen Diagrammen
  (offen laut Issue #1).
- **F4** Test zu REQ-ERG-9 mit zwei Ergänzungs-Treffern in den Top-k ergänzen: Mutationen, die nur
  den ersten Ergänzungs-Treffer kennzeichnen (in `ask` um `rag.py:2409`, in der Pipe-Fußzeile um
  `openwebui_pipe.py:118`), bleiben heute grün (`test_ergaenzung.py:1017` und `:1087`). Der Code
  ist korrekt (gemessen: alle Treffer gekennzeichnet).

## Berührte Pfade

- `rag.py`: Lesen und Prüfen der Ergänzung, `aktualisiere_spiel` (Altbestand),
  `bestand_fingerprint`, Index-Schema (Herkunft, neue Spalte), `lade_spiel`,
  `aktualisiere_index` (Ausgabezeile), `cmd_ask` (Kennzeichnung), `SCHNITTSTELLE`,
  Mehr-Bücher-Ablehnung in `_aktualisiere_buecher`
- `openwebui_pipe.py`: `fundstellen_spiel` (Kennzeichnung), `_lade_spiel` (Veraltet-Prüfung und
  Cache-Schlüssel), `MIN_SCHNITTSTELLE`, `_RAG_INDEX_WEG`
- `messung/lauf.py`: `herkunft` in `antworten.jsonl`
- `test_ergaenzung.py`: neue Wirkungstests (Temp-Verzeichnisse, Attrappen)
- `test_pipe_index.py`: Pipe-Fälle (Fußzeile, Veraltet, Schnittstelle), nur Ergänzungen, keine
  geänderten Sollwerte
- `test_mutationen.py`: Mutationen zu REQ-ERG-2, -5, -9
- `README.md`: Format und Prüfregeln der Ergänzung, nur Altbestände, Deploy-Reihenfolge
- `.specify/specs/ergaenzungsdatei/spec.md`: diese Spec

Kein Pfad trifft die Sicherheits-Globs (`**/auth/**`, `**/security/**`, `**/payment/**`).

## Smoke

**Wer ruft den geänderten Pfad auf** (nachgesehen in main `78f259b`):
- Der Betreiber auf dem Host mit `python rag.py index [<spiel>|--alle]`: `cmd_index`
  (`rag.py:2243`) ruft `aktualisiere_index` (`rag.py:1402`), das `aktualisiere_spiel`
  (`rag.py:1187`) aufruft, und zwar je Spiel, Altbestand oder Mehr-Bücher-Bestand
  (`_aktualisiere_buecher`, `rag.py:1275`).
- Der Betreiber mit `python rag.py ask --spiel <spiel> <frage>`: `cmd_ask` (`rag.py:2270`)
  indexiert zuerst (`rag.py:2277`) und gibt die Fundstellen aus (`rag.py:2287`).
- Ein Nutzer im Chat von Open WebUI, ebenso Home Assistant mit dem Feld `regelfrage`: `Pipe.pipe`
  (`openwebui_pipe.py:447`) → `_antworte_index` (`:532`) → `_suche_spiel` (`:416`) →
  `_lade_spiel` (`:360`) mit Veraltet-Prüfung (`:381–397`) und `rag.lade_spiel` (`:398`); die
  Fußzeile kommt aus `fundstellen_spiel` (`:105`, ausgegeben bei `:563`).
- Mess- und Eval-Läufe: `messung/lauf.py` (`fuehre_aus`, `:106`; Protokollzeile `:149–153`) über
  `rag.cmd_eval_spiel` (`rag.py:2429`, `lade_spiel` bei `:2435`); dazu `rag.py vergleiche`
  (`rag.py:2215–2218`) und `messung/retrieval.py` (`:48`, `:59`, `:105`).

**Abnahme lokal** (in einem Test-Clone mit **kopierten** Daten, nie im Live-Clone und nie in
einem Clone mit Symlinks auf Live-Daten):
Alle Aufrufe mit der Live-Konfiguration `CHUNK_SIZE=400 CHUNK_OVERLAP=150
DROP_TYPES=flavor,meta LLM_MODEL=gemma3:12b-it-qat`, mit der auch die Lösungsprobe lief (Code-Default
ist 800/150 und `qwen3:14b`; die Antwort in Schritt 3 ist nur mit gemma3 gemessen).

1. Der Betreiber legt die Kanten-Einträge der Lösungsprobe (`laeufe-kanten/kanten-chunks.jsonl`,
   32 Einträge, IDs ab 1001) unverändert als `data/food-chain-magnate/ergaenzung.jsonl` ab und
   ruft `rag.py index food-chain-magnate` auf. **Gegenfall:** Der Lauf bricht mit `KonfigFehler`
   und Exit-Code 2 ab; die Meldung nennt die Datei, Zeile 1 und id 1001 (fehlende `spiel_id`;
   die Datei beginnt mit id 1001). Die Index-Zeilen von FCM bleiben unverändert. Auch
   `rag.py ask --spiel food-chain-magnate …` bricht mit derselben Meldung ab, weil es zuerst
   dieses Spiel indexiert; es antwortet **nicht** still aus dem alten Stand. Die Pipe antwortet für
   FCM nicht aus dem alten Stand, sondern mit der sichtbaren „veraltet“-Meldung (REQ-ERG-10).
2. Nachdem er in jedem Eintrag `"spiel_id": "food-chain-magnate"` ergänzt hat, meldet derselbe
   Aufruf „neu“ und `ergaenzung: 48 Haeppchen`: 16 der 32 Texte sind länger als die
   Schrittweite 250 und werden in 2 Häppchen geteilt, wie in der Lösungsprobe. (Mit dem
   Code-Default 800/150 wären es 32; das ist nicht die gemessene Konfiguration.) Ein zweiter
   Aufruf meldet „aktuell“ und bettet nichts ein.
3. `rag.py ask --spiel food-chain-magnate` mit der Frage 201 aus dem Golden Set: In der Zeile
   „Abgerufen:“ steht mindestens ein Eintrag zu Seite 6 mit „Ergänzung“, und die Antwort nennt die
   Herkunftskarte aus dem Golden-Eintrag mit Seite 6.
4. **Gegenfälle, die geschlossen bleiben müssen:** zwei Einträge mit derselben `id` in der Ergänzung, ein Eintrag mit leerem `text`, einer ohne `seite`, eine leere Datei: jeweils
   `KonfigFehler` mit Datei und Zeile, Exit-Code 2 bei `index` und `ask`, Index-Zeilen
   unverändert. Dieselbe Datei in einem
   Mehr-Bücher-Bestand ergibt `KonfigFehler` mit dem Hinweis „nur Altbestände“, und
   `index --alle` indexiert die übrigen Bestände trotzdem. Offen bleiben muss dagegen eine
   Ergänzungs-`id`, die auch in der Wissensbasis vorkommt: Sie wird angenommen (E3).
5. Alle anderen Bestände ohne Ergänzung: `rag.py index --alle` meldet für sie „aktuell“ und bettet
   nichts ein.
6. Die Ergänzung wird wieder entfernt, `index` meldet „neu“, und `ask` zeigt kein „Ergänzung“ mehr.

**Nach dem Deploy** (nur auf Drachenhort nachweisbar; das Ausrollen ist nicht Teil dieser Spec):
- Erst den Live-Clone auf den neuen Stand bringen, dann die Pipe (A12). Spielt man die Pipe zuerst
  ein, zeigt der Chat den Schnittstellen-Fehler statt einer Antwort. Das ist der erwartete
  Gegenfall, kein Defekt.
- Die Ergänzung (mit `spiel_id`) nach `data/food-chain-magnate/` legen, aber noch nicht
  indexieren: Eine Chat-Frage zu FCM zeigt die „veraltet“-Meldung, eine Frage zu einem anderen
  Spiel antwortet normal. Nach `rag.py index food-chain-magnate` antwortet der Chat.
- Chat in Open WebUI: eine Frage zu FCM, woraus ein Guru entsteht. Die Fußzeile enthält `S. 6 Ergänzung (`.
  Eine Folgefrage im selben Chat schickt die Fußzeile nicht mit (sichtbar daran, dass die Antwort
  keine Scores wiederholt).
- Golden-Lauf mit den 13 Fragen (`laeufe-kanten/golden_set_13.json`: 10 alte und 201–203),
  Live-Konfiguration (chunk 400/150, top_k 4, Vektor, `DROP_TYPES=flavor,meta`, Prompt v1),
  gemma3:12b-it-qat, 2 Läufe, mit Haiku-Urteil. **Erwartung aus der Lösungsprobe:** 201 und 203
  je 2 von 2 richtig; 202 weiter „keine Angaben“ (A1, F1); bei den 10 alten Fragen kein
  Ergänzungs-Häppchen unter den Top 4, also keine Zeile mit `herkunft` in `antworten.jsonl`;
  Haiku-Urteile der 10 alten Fragen in der Spanne der Lösungsprobe: 7 bis 8 von 10 richtig je
  Lauf (basis-a/b je 8, kanten-a 7, kanten-b 8; Frage 2 dort durchgehend falsch, aus einem
  anderen Grund). Gezählt wird getrennt nach alten Fragen und 201–203, nicht als Summe über 13. Weicht die Zahl der richtigen
  Antworten zu 201/203 ab oder taucht `herkunft` bei einer alten Frage auf, ist das ein Befund für
  das Review und nicht als Laufrauschen abzutun.

## Tier

**T3**, ohne Tier-Map wie bei Spec 1 und Spec 2 (Entscheidung O-9 b in `mehrbuch-bestand`).
`derive-tier.js` findet im Repo keine Map und endet mit Exit 2:

```
derive-tier: no tier-map found under /Users/tmogdans/Code/boardgame-rules-rag/.claude/worktrees/spec-ergaenzung (.devloop/ , tools/ , or root)
```

Damit greift die Regel „unbekannter Pfad → höchste Stufe“. Das passt auch inhaltlich, denn
betroffen sind Index-Schema und Fingerprint aller Bestände, die Schnittstelle zwischen Pipe und
`rag.py` und der Fundstellen-Contract. Ohne CI-Anker wird nicht server-seitig nachgerechnet;
maßgeblich ist Tobias' Abnahme des End-PR.
