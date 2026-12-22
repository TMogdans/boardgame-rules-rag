# Spec: Ergänzungsdatei im Mehr-Bücher-Bestand — Errata und Nachträge je Buch

- **Spec-ID:** ergaenzung-mehrbuch
- **Kontext-Kürzel:** ERGMB
- **Tier:** T3 (vorläufig, siehe Abschnitt „Tier“)
- **Status:** Fassung 2 (2026-12-22), nicht abgenommen.
  - Fassung 2 trägt Tobias' Entscheidungen E1 bis E3 ein (Abschnitt „Entscheidungen des
    Menschen“). Bedeutungsänderung nur durch E2: Ein gesetztes Feld `fassung` bindet einen Eintrag
    an die Fassung seines Buchs (REQ-ERGMB-1, -2 Fall 10, -5). O2 (Seitenbezug) ist jetzt Annahme
    A13, keine Entscheidung. Dazu die Hinweise des Spec-Kritikers aus Runde 1: Ausnahmen in
    REQ-ERGMB-7, liegen gebliebene `knowledge.jsonl` im Mehr-Bücher-Bestand (neu REQ-ERGMB-16),
    Indexzeile bei Status „aktuell“ (REQ-ERGMB-5), gleiche Erwartung in Smoke Schritt 1 und
    REQ-ERGMB-4 (a), Wortlaut von A1. Neuer Live-Stand: Stonesaga ist ein deutscher Altbestand mit
    deutscher Ergänzung (A14, Smoke).
  - Fassung 1: Entwurf der Station `specify` mit vier offenen Produktentscheidungen.
- **Grundlage:**
  - Auftrag von Tobias: Ergänzungsdatei auch im Mehr-Bücher-Bestand, „richtig“ und nicht als
    Sonderfall, weil Spiele mit Erweiterungen und eigenen Regelheften immer wieder vorkommen.
  - Spec 3 `ergaenzungsdatei` (in main): REQ-ERG-3 lehnt heute eine Ergänzung im
    Mehr-Bücher-Bestand ab; Annahme A2, Grenzen G3 und G11, Folge-Issue F2 („je Spiel mit
    `buch_id` oder je Buch“); Entscheidungen E1 bis E3.
  - Spec 1 `mehrbuch-bestand` (in main): Bücher, Fassungsregeln, gedruckte Seite, Fundstelle,
    Fingerprint je Buch (REQ-MB-1 bis -34).
  - Code-Stand main `e1c0672`.
  - Erster realer Fall Stonesaga, nur als Verweis (Inhalte privat, nicht im Repo):
    `~/Downloads/stonesaga/` (Grundspiel DE 108 S., seitengleich zum heute live indexierten
    englischen v1.1; „Mythen und Mahlzeiten“ DE 4 PDF-Seiten; „Treue Gefährten“ DE 2 PDF-Seiten,
    die deutsche Ausgabe von „Nature of the Beast“, verweist auf S. 89 der Grundspielanleitung;
    optional „New Campaign Setup v1.1“ EN 3 S.). Privates Daten-Repo
    `boardgame-rules-rag-daten/errata-v1/` (README, `ABGLEICH.md`, `ergaenzung-stonesaga.jsonl`:
    45 Einträge aus dem englischen Errata/FAQ v1.3.1 zum Grundspiel, live als Ergänzung des
    Altbestands seit 2026-12-22; gemessen neue Golden-Fragen 0/4 → 3/4, alte unverändert).
  - Nachtrag des Koordinators (Fakten): Der deutsche Verlag führt eine eigene deutschsprachige
    FAQ/Errata (Stand 27.11.2026). Sie nennt nur, was im deutschen Druck noch falsch ist
    (Grundspielanleitung S. 60, 62, 67, 74, 91, 97; Treue Gefährten Anleitung S. 4; dazu Karten
    und Codex). Ihr Errata-Stand weicht vom englischen v1.1 ab: S. 62 und 91 sind im EN-v1.1
    schon korrigiert, im DE-Druck nicht. **Folge:** Eine Ergänzung gehört zu einer bestimmten
    Ausgabe/Fassung eines bestimmten Buchs mit dessen Seitenzählung, auch bei
    Erweiterungsheften; für denselben Bestand kann es Ergänzungen aus mehreren Quellen geben
    (DE-FAQ, EN-Errata/FAQ).
  - Eigene Messung an den PDFs (nur Seitenzahlen und Struktur, `pdfinfo`/pypdf): keines der vier
    PDFs hat Lesezeichen oder eigene Seitenlabels. Die beiden Erweiterungs-PDFs sind
    **Doppelseiten** (Seitenbreite 1472 pt, doppelt so breit wie hoch): „Mythen und Mahlzeiten“
    trägt auf 4 PDF-Seiten die gedruckten Seiten 1 bis 8 (PDF-Seite 2 = gedruckt 2 und 3).

## User Story

Als Betreiber des lokalen Regel-RAG möchte ich in einem **Mehr-Bücher-Bestand** zu jedem Buch
(Grundspiel, Erweiterungsheft, andere Ausgabe) eine Ergänzungsdatei ablegen, deren Einträge
(Errata, FAQ, Diagrammwissen) sich auf **dieses Buch, seine Fassung und seine gedruckten
Seiten** beziehen, **damit** Grundspiel, Erweiterungen und ihre Korrekturen in **einem**
Bestand liegen, Fragen über Buchgrenzen hinweg beantwortet werden, jede Ergänzung mit Buch,
Fassung und Seite zitiert und als Ergänzung erkennbar ist, und ein heutiger Altbestand mit
Ergänzung (Stonesaga) mit klaren Meldungen in einen Mehr-Bücher-Bestand überführt werden kann,
ohne dass sich an Beständen ohne Buch-Ergänzung etwas ändert.

**Der Anwendungsfall steckt nur in den Daten, nie im Code oder in Tests** (wie REQ-ERG-13,
REQ-MB-17).

## Begriffe

| Begriff | Bedeutung |
|---|---|
| **Buch-Ergänzung** | Die Datei `data/<spiel_id>/buecher/<buch_id>/ergaenzung.jsonl` eines deklarierten Buchs eines Mehr-Bücher-Bestands, JSON Lines, ein Eintrag je Zeile. Wird nur gelesen. |
| **Bestands-Ergänzung** | Die Datei `data/<spiel_id>/ergaenzung.jsonl` aus Spec 3. Gilt weiter nur für Altbestände. |
| **Buchdatei** | `data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl` (Spec 1). |
| **Ergänzungs-Häppchen** | Index-Häppchen aus einem Eintrag einer Ergänzung (nach `zerteile`). |
| **Buch-Häppchen** | Index-Häppchen aus einer Buchdatei. |
| **Anhänge-Gegenstück** | Zum Vergleich gebauter Mehr-Bücher-Bestand, in dem die Einträge der Buch-Ergänzung (mit denselben Feldern) hinten an die Buchdatei desselben Buchs angehängt sind und es keine Buch-Ergänzung gibt. |
| **Altbestand / Mehr-Bücher-Bestand** | Wie in Spec 1. |
| **Herkunft** | Wie in Spec 3: bestimmt durch die Datei, nicht durch ein Feld im Eintrag. |

## Akzeptanzkriterien

### A. Ablage, Prüfung, Übergang

- **REQ-ERGMB-1** — *Contract, Ablage und Dateiformat* (E1, E2, E3, A13)
  Ein Buch eines Mehr-Bücher-Bestands kann neben seiner Buchdatei eine Datei
  `data/<spiel_id>/buecher/<buch_id>/ergaenzung.jsonl` haben. Jeder Eintrag hat die Pflichtfelder
  `id` (ganze Zahl), `spiel_id` (gleich dem Bestandsverzeichnis), `buch_id` (gleich dem
  Buchverzeichnis), `seite` (ganze Zahl ≥ 1, die **gedruckte Seite dieses Buchs**, also dieselbe
  Zählung wie die Fundstellen seiner Buch-Häppchen nach REQ-MB-22) und `text` (Zeichenkette mit
  mindestens einem Nicht-Leerraum-Zeichen). Optional sind `typ` (aus `rag.CHUNK_TYPEN`, ohne
  Wirkung auf die Auswahl, REQ-MB-30), `abschnittspfad` (Liste nicht leerer Zeichenketten) und
  `fassung` (Entscheidung E2): Ist `fassung` gesetzt, muss der Wert exakt der in `spiel.json`
  deklarierten `fassung` des Buchs gleichen (REQ-ERGMB-2 Fall 10); ein Eintrag ohne das Feld
  erbt die Fassung des Buchs. Weitere Felder (z. B. `quelle`, `route`, `spiel`) sind erlaubt und
  ohne Wirkung (Entscheidung E3).
  Fehlt die Datei, ist das kein Fehler und ändert nichts (REQ-ERGMB-7). Jedes Buch hat höchstens
  eine Ergänzungsdatei; Einträge aus mehreren Quellen (etwa Verlags-FAQ und Original-Errata)
  stehen in derselben Datei.
  *Detektor:* synthetischer Bestand `testwelt` mit zwei Büchern `alpha-buch` (Fassung `alpha`)
  und `beta-buch` (Fassung `beta`); nur `beta-buch` hat eine Ergänzung aus zwei gültigen
  Einträgen, einer mit `quelle`, `fassung: "beta"` und `abschnittspfad`, einer ohne `typ`, ohne
  `fassung` und ohne Pfad →
  `rag.py index` meldet „neu“; beide Einträge sind als Häppchen mit `buch_id == "beta-buch"` im
  Index, keines unter `alpha-buch`.

- **REQ-ERGMB-2** — *If/Then, Prüfung ohne stille Übernahme*
  Wenn ein Eintrag einer Buch-Ergänzung gegen REQ-ERGMB-1 verstößt, dann bricht die Indexierung
  des **ganzen Bestands** mit `KonfigFehler` ab. Die Meldung nennt Dateipfad, Zeilennummer und,
  soweit vorhanden, die `id`. Kein Eintrag wird übersprungen, ergänzt oder umgedeutet.
  Fehlerfälle: die sieben Fälle von REQ-ERG-2 (kein JSON-Objekt; `spiel_id` fehlt oder weicht
  ab; `seite` fehlt, keine ganze Zahl oder < 1, Wahrheitswert zählt nicht; `text` fehlt, keine
  Zeichenkette oder nur Leerraum; `id` fehlt, keine ganze Zahl oder doppelt **innerhalb dieser
  Datei**; `typ` gesetzt, aber unbekannt; Datei ohne einen einzigen Eintrag), dazu
  8. `buch_id` fehlt oder weicht vom Buchverzeichnis ab;
  9. `abschnittspfad` ist gesetzt, aber keine Liste nicht leerer Zeichenketten;
  10. `fassung` ist gesetzt und ungleich der deklarierten `fassung` des Buchs (exakter Vergleich;
      ein Wert, der keine Zeichenkette ist, gilt als ungleich). Die Meldung nennt zusätzlich beide
      Fassungen, die des Eintrags und die des Buchs (Entscheidung E2).

  Wie bei einem kaputten Buch (REQ-MB-10) bleibt der alte Index-Stand des Bestands stehen, auch
  der der übrigen Bücher; ein Lauf über `--alle` indexiert die übrigen Bestände weiter und endet
  mit `KonfigFehler` (Exit-Code 2). Eine `id`, die auch in einer anderen Ergänzung oder einer
  Buchdatei vorkommt, ist kein Fehler (wie E3 in Spec 3).
  *Detektor:* je Fehlerfall eine synthetische Buch-Ergänzung → `KonfigFehler` mit Pfad und Zeile
  (Fall 5: beide Zeilen); Zeilen des Bestands in `chunks` (Hash über `text`, `seite`, `pos`,
  `emb`, `buch_id`) und `buch_staende` vor und nach dem Lauf gleich; ein zweiter, gültiger
  Bestand im selben `--alle`-Lauf steht danach auf „neu“. Gegenprobe: dieselbe `id` in den
  Ergänzungen zweier Bücher → kein Fehler.
  Fall 10 mit Wirkung und Gegenfall: Buch `beta-buch` (Fassung `beta`) mit Eintrag
  `fassung: "alpha"` → `KonfigFehler`, Meldung enthält Pfad, Zeile, `id`, „alpha“ und „beta“,
  Index-Zeilen unverändert; derselbe Eintrag mit `fassung: "beta"` und ein Eintrag ohne `fassung`
  → „neu“, beide Häppchen tragen Fassung `beta`. Buchersatz: Deklaration von `beta-buch` auf
  Fassung `delta` umgestellt, Ergänzung mit `fassung: "beta"` unverändert → `KonfigFehler`
  (Fall 10), Einträge ohne `fassung` gehen mit und tragen `delta`.
  *Mutationsprobe:* Prüfung 8, 9 und 10 je einzeln entfernt → ihr Fehlerfall-Test wird rot;
  die sieben übernommenen Prüfungen werden für die Buch-Ergänzung mit derselben Funktion wie in
  Spec 3 geprüft (eine Mutation an der gemeinsamen Prüfung macht Tests beider Specs rot).

- **REQ-ERGMB-3** — *If/Then, Ergänzung ohne deklariertes Buch*
  Wenn unter `data/<spiel_id>/buecher/<verzeichnis>/` eine `ergaenzung.jsonl` liegt und
  `<verzeichnis>` keine in `spiel.json` deklarierte `buch_id` ist, dann bricht die Indexierung
  des Bestands mit `KonfigFehler` ab; die Meldung nennt die Datei und die deklarierten
  `buch_id`s. Anlass: Nach dem Umbenennen einer `buch_id` würde die Ergänzung sonst still
  wegfallen.
  *Detektor:* Bestand mit `alpha-buch`, dazu `buecher/alt-buch/ergaenzung.jsonl` (gültige
  Einträge mit `buch_id: "alt-buch"`) → `KonfigFehler` mit Pfad und „alpha-buch“; Index-Zeilen
  unverändert. Ohne die Datei (das leere Verzeichnis `alt-buch` bleibt liegen) läuft der Bestand
  wie heute.

- **REQ-ERGMB-4** — *If/Then, Übergang vom Altbestand mit Ergänzung*
  Wenn ein Bestand in `spiel.json` Bücher deklariert und in seinem Verzeichnis eine
  Bestands-Ergänzung `data/<spiel_id>/ergaenzung.jsonl` liegt, dann bricht die Indexierung mit
  `KonfigFehler` ab wie heute (REQ-ERG-3 bleibt in Kraft; die Meldung sagt weiter, dass diese
  Datei nur für Altbestände gilt). Die Meldung nennt zusätzlich, was der Betreiber tun muss:
  die Einträge nach `buecher/<buch_id>/ergaenzung.jsonl` des Buchs verschieben, auf das sie sich
  beziehen (mit Liste der deklarierten `buch_id`s), in jedem Eintrag `buch_id` ergänzen und
  `seite` als gedruckte Seite dieses Buchs prüfen. Die Datei wird **nicht** automatisch einem Buch
  zugeordnet, auch nicht bei genau einem deklarierten Buch.
  Die Pipe antwortet für einen solchen Bestand nicht still aus dem vorhandenen Index, sondern mit
  der sichtbaren „veraltet“-Meldung samt `rag.py index <spiel_id>`-Hinweis; das gilt auch, wenn
  die Datei erst nach einem erfolgreichen `index` eines Mehr-Bücher-Bestands abgelegt wird (schließt
  Grenze G11 aus Spec 3).
  *Detektor:* (a) synthetischer Altbestand mit Bestands-Ergänzung, indexiert; danach `spiel.json`
  auf zwei Bücher umgestellt und die Buchdateien angelegt, Bestands-Ergänzung liegen gelassen →
  `index` bricht ab, Meldung enthält den Pfad der Datei, je deklariertem Buch den Zielpfad
  `buecher/<buch_id>/ergaenzung.jsonl` (also beide Zielpfade), das Wort „buch_id“, und erfüllt das
  Muster des bestehenden Tests zu REQ-ERG-3 (`nur … Altbestände`); Index-Zeilen unverändert. (b) Einträge verschoben, aber ohne `buch_id`
  → `KonfigFehler` Fall 8 mit Zeile 1. (c) mit `buch_id` → „neu“, Ergänzungs-Häppchen unter dem
  gewählten Buch. (d) Pipe (Attrappen wie `test_pipe_index.py`): Mehr-Bücher-Bestand indexiert,
  danach Bestands-Ergänzung abgelegt → Antwort enthält „veraltet“ und den Index-Befehl, das LLM
  wurde nicht gerufen; Datei wieder entfernt → normale Antwort.

### B. Indexierung

- **REQ-ERGMB-5** — *When, Aufnahme in den Index* (E1, E2)
  Wenn ein Mehr-Bücher-Bestand mit gültigen Buch-Ergänzungen indexiert wird (`rag.py index` und
  jeder Weg über `aktualisiere_index`: `ask --spiel`, `eval`, `vergleiche`, `messung`), dann gilt
  je Buch mit Ergänzung:
  - Die Ergänzungs-Häppchen stehen **hinter** den Buch-Häppchen desselben Buchs, in der
    Reihenfolge der Datei; die Bücher bleiben in Deklarationsfolge. Geschnitten wird jeder
    Eintrag mit `zerteile` und derselben `CHUNK_SIZE`/`CHUNK_OVERLAP`; der Häppchentext beginnt
    mit dem Titelvorsatz seines `abschnittspfad` (REQ-MB-15; ohne Pfad kein Vorsatz, der Text
    bleibt wie im Eintrag).
  - Jede Zeile trägt `buch_id`, `fassung` und `sprache` **ihres Buchs** aus der Deklaration,
    `seite` = `seite` des Eintrags, `seiten` = `[seite]`, keine physische Seite (`seite_pdf`
    leer), `abschnittspfad` aus dem Eintrag (sonst leer), `inhaltsart` nach `inhaltsart_fuer`
    des Buchs für diesen Pfad (ohne Pfad: Standard-Inhaltsart des Buchs), `typ` aus dem Eintrag
    und die Herkunft `"ergaenzung"` (Spalte `herkunft`, wie Spec 3).
  - `lade_spiel` liefert für ein Ergänzungs-Häppchen eines Mehr-Bücher-Bestands dasselbe Dict
    wie für ein Buch-Häppchen plus das Feld `herkunft` mit Wert `"ergaenzung"`, aus der Zeile des
    Index. Buch-Häppchen haben kein neues Feld.
  - Die Ausgabe von `rag.py index` nennt unter der Zeile eines Buchs mit Ergänzung eine weitere
    Zeile `      ergaenzung: <n> Haeppchen`, bei jedem Status des Buchs („neu“, „aktualisiert“,
    „aktuell“, auch wenn der ganze Bestand „aktuell“ ist; wie Spec 3 G14). `<n>` ist die Zahl der
    Ergänzungs-Häppchen dieses Buchs im Index nach dem Lauf. Die Zahl in der Buchzeile zählt Buch-
    und Ergänzungs-Häppchen zusammen. Ohne Ergänzung ist die Ausgabe unverändert.
  *Detektor:* (a) Bestand mit Buch-Ergänzung gegen sein Anhänge-Gegenstück: `lade_spiel` liefert
  dieselbe Folge von (`buch_id`, `fassung`, `seite`, `seiten`, `abschnittspfad`, `inhaltsart`,
  `text`) und bitgleiche Vektoren (deterministische Embedding-Attrappe); die Ergänzungs-Häppchen
  tragen `herkunft == "ergaenzung"`, alle anderen kein Feld `herkunft`. (b) Nach dem Bau die
  Ergänzungsdatei löschen und `lade_spiel` direkt aufrufen → `herkunft` bleibt. (c) Bei 400/150
  ergibt ein Eintrag mit 250 Zeichen 1 Häppchen, einer mit 251 Zeichen 2, beide mit seiner Seite.
  (d) Präfix-Zuweisung `["Errata"]` → `welt` bei Standard `regel`: Eintrag mit Pfad
  `["Errata", "X"]` trägt `welt`, Eintrag ohne Pfad `regel`. (e) Index-Ausgabe nennt die Zahl
  der Ergänzungs-Häppchen je Buch, im ersten Lauf („neu“) und im zweiten Lauf ohne Änderung
  (Bestand „aktuell“) mit derselben Zahl.

- **REQ-ERGMB-6** — *Contract, Fingerprint und inkrementelles Einbetten*
  Der Stand eines Buchs (`buch_staende.fingerprint`) hängt von Buchdatei **und** Buch-Ergänzung
  ab:
  - **ohne** Buch-Ergänzung ist er bitgleich zum Stand vor dieser Spec (main `e1c0672`), ebenso
    `rag.bestand_fingerprint` des Bestands;
  - **mit** Buch-Ergänzung ändert ihn jede Byte-Änderung an einer der beiden Dateien, das
    Hinzufügen oder Entfernen der Ergänzung und das Verschieben eines Eintrags zwischen
    Buchdatei und Ergänzung; `rag.bestand_fingerprint` ändert sich mit.

  Ändert sich nur die Ergänzung eines Buchs, wird **nur dieses Buch** neu eingebettet (Buch- und
  Ergänzungs-Häppchen dieses Buchs, wie REQ-MB-8), die übrigen Bücher nicht. Ein Lauf ohne
  Änderung meldet „aktuell“ und bettet nichts ein. Nach dem Entfernen der Ergänzung gleicht der
  Index des Buchs dem eines Frischbaus ohne Ergänzung.
  *Detektor:* Embedding-Zähler wie in `test_mehrbuch.py`: zweiter Lauf 0 Texte; Byte-Änderung in
  der Ergänzung von `beta-buch` (hinter dem ersten KiB, gleiche Größe, alte mtime) → genau die
  Häppchenzahl von `beta-buch` eingebettet, kein Text von `alpha-buch`; Datei hinzufügen bzw.
  entfernen → ebenso, danach Zeilen von `beta-buch` gleich einem Frischbau; letzte Zeile der
  Buchdatei an den Anfang der Ergänzung verschieben → anderer Buch-Fingerprint. Ohne Ergänzung:
  `bestand_fingerprint` und alle `buch_staende.fingerprint` gleich den Werten, die der Code von
  `e1c0672` für denselben Bestand berechnet (im Test als festgehaltene Werte oder über eine
  Referenzfunktion, die die alte Rechnung nachbildet).
  *Mutationsprobe:* Ergänzung nicht im Buch-Fingerprint → Test „Byte-Änderung“ rot; Dateien ohne
  Trennung verkettet → Test „Verschieben“ rot; Änderung der Ergänzung bettet alle Bücher neu ein →
  Zähler-Test rot.

- **REQ-ERGMB-7** — *If/Then, Rückwärtskompatibilität*
  Wenn ein Bestand ein Altbestand ist (mit oder ohne Bestands-Ergänzung) oder ein
  Mehr-Bücher-Bestand ohne Buch-Ergänzung, dann sind Index-Inhalt, Fingerprints, Retrieval,
  Quellenköpfe, Pipe-Fußzeile, `ask`-Ausgabe, Entscheidungstexte, Judge und Eval-/Messausgaben
  **gleich zum Stand main `e1c0672`**. Ausgenommen sind genau die Fälle, die diese Spec
  absichtlich ändert: (i) die Meldung von `rag.py index` bei einer Bestands-Ergänzung in einem
  Mehr-Bücher-Bestand (REQ-ERGMB-4, Abbruch bleibt, Text wird länger); (ii) die Pipe-Antwort für
  einen Mehr-Bücher-Bestand mit Bestands-Ergänzung („veraltet“ statt Antwort aus dem Index,
  REQ-ERGMB-4); (iii) die Pipe-Antwort für einen Mehr-Bücher-Bestand mit liegen gebliebener
  `data/<spiel_id>/knowledge.jsonl` (normale Antwort statt dauerhaft „veraltet“, REQ-ERGMB-16).
  `regression_referenz.json`, `pipe_referenz.json`,
  `pipe_verlauf_referenz.json` und alle bestehenden Tests einschließlich `test_mutationen.py`,
  `test_ergaenzung.py`, `test_mehrbuch.py` und `messung/` bleiben ohne Änderung ihrer Sollwerte
  grün. Erlaubt ist nur, Fundstellen nachzuziehen, die diese Spec im Quelltext verschiebt, ohne
  dass sich die Erwartung ändert: der Suchtext `"SCHNITTSTELLE = 9"` in `test_pipe_index.py`
  (REQ-ERGMB-12) und die Suchmuster von Mutationen in `test_mutationen.py`, deren Zielzeilen
  diese Spec ändert (mindestens ERG3 auf die Mehr-Bücher-Ablehnung in `aktualisiere_spiel` sowie
  die Mutationen auf `_lade_spiel`/`_buchdateien` der Pipe und auf `_aktualisiere_buecher`);
  jede nachgezogene Mutation muss danach weiter gefangen werden, und der Commit nennt sie
  einzeln. Ein Index vom Stand `e1c0672` bleibt gültig, wird nicht neu eingebettet und ist
  read-only (Pipe-Mount) lesbar; ein neues Index-Schema ist nicht nötig (die Spalte `herkunft`
  gibt es seit Spec 3).
  *Detektor:* bestehende Suite unverändert grün; Diff der drei Referenzdateien leer.
  Migrationstest: ein mit dem Code von `e1c0672` gebauter Index mit einem Altbestand mit
  Ergänzung und einem Mehr-Bücher-Bestand ohne Buch-Ergänzung (im Test synthetisch erzeugt) →
  `rag.py index --alle` mit dem neuen Code meldet für beide „aktuell“, Embedding-Zähler 0,
  Abfrageergebnisse gleich denen vorher.

- **REQ-ERGMB-8** — *Architektur, nur lesen*
  Kein Skript schreibt in eine Buch-Ergänzung oder legt sie an; auch der Übergang nach
  REQ-ERGMB-4 verschiebt nichts selbst. Ein Symlink wird gelesen, nie beschrieben (wie
  REQ-ERG-7). Tests arbeiten nur in Temp-Verzeichnissen über `testumgebung.py` mit synthetischen
  Inhalten; kein Test liest oder schreibt Dateien aus einem Daten-Repo, aus `~/Downloads` oder aus
  einem Clone mit Verweisen auf Live-Daten.
  *Detektor:* Buch-Ergänzung als Symlink auf eine Datei im Temp-Verzeichnis; nach `index`, `ask`,
  `eval` sind Hash und mtime des Ziels unverändert und neben dem Symlink ist keine neue Datei
  entstanden; im Übergangsfall (REQ-ERGMB-4 a) liegt die Bestands-Ergänzung danach byte-gleich
  am alten Ort, und unter `buecher/` ist keine `ergaenzung.jsonl` entstanden.

### C. Retrieval, Antwort und Fundstelle

- **REQ-ERGMB-9** — *Contract, Gleichbehandlung, Filter und Fassungsregel* (E2)
  Ergänzungs-Häppchen eines Mehr-Bücher-Bestands sind Kandidaten wie Buch-Häppchen, in
  Vektorsuche, BM25 (`HYBRID=1`) und Reranker-Kandidatenfeld (`RERANK=1`), ohne Bonus, Malus oder
  eigenen Filter. Filter nach REQ-MB-4 (`buch_id`, `fassung`, `sprache`, `inhaltsart`) und die
  Fassungsregel nach REQ-MB-5 wirken auf sie über die Werte ihrer Zeile, also über ihr Buch: Die
  Ergänzung eines Buchs mit ausgeschlossener Fassung ist nie Kandidat; die Ergänzung eines Buchs
  mit gekennzeichneter Fassung trägt deren Hinweistext. `DROP_TYPES` wirkt nicht (REQ-MB-30). Der
  Quellenkopf im Prompt ist für Buch- und Ergänzungs-Häppchen derselbe (`fundstelle()`,
  REQ-MB-6); das Modell sieht keine Kennzeichnung (übertragen aus E2 in Spec 3).
  *Detektor:* Bestand mit Ergänzung gegen sein Anhänge-Gegenstück in den Modi Vektor,
  `HYBRID=1`, `HYBRID=1 RERANK=1` (Reranker-Attrappe), je mit einer Frage, deren bester Treffer
  ein Ergänzungs-Häppchen ist, und einer ohne Ergänzungs-Treffer: Top-k gleich in `text`,
  `buch_id`, `seite`, Reihenfolge und Score, `baue_nachrichten` byte-gleich. Fassungsregel
  `regel`: maßgeblich `alpha`, gekennzeichnet `beta`, Buch `gamma-buch` (Fassung `gamma`) mit
  Ergänzung, alle Häppchen mit Score 1,0 → Ergänzung von `gamma-buch` in keinem Kandidatenfeld,
  Ergänzung von `beta-buch` mit Hinweistext in Quellenkopf und Fußzeile. Filter
  `buch_id = alpha-buch` → keine Ergänzung von `beta-buch` unter den Kandidaten. Ergänzungs-Eintrag
  mit `typ: "flavor"` bleibt bei `DROP_TYPES=flavor` Kandidat.

- **REQ-ERGMB-10** — *Contract, Kennzeichnung in Fußzeile und CLI*
  - Die Fußzeile der Pipe nennt ein Ergänzungs-Häppchen eines Mehr-Bücher-Bestands als
    `<Fundstelle> Ergänzung (<score>)`, wobei `<Fundstelle>` die unveränderte Ausgabe von
    `rag.fundstelle()` ist (Buch, Fassung, Seite, ggf. Hinweistext); Buch-Häppchen bleiben
    `<Fundstelle> (<score>)`. Jedes Ergänzungs-Häppchen unter den Treffern wird gekennzeichnet,
    nicht nur das erste.
  - `rag.py ask --spiel` kennzeichnet in der Zeile „Abgerufen:“ jeden Eintrag eines
    Ergänzungs-Häppchens mit „Ergänzung“ in derselben Form; übrige Einträge unverändert.
  - Fußzeile einzeilig, `ohne_fusszeile` entfernt sie wie bisher aus dem Verlauf.
  - Sprachmodus, Seitenangaben des Entscheidungsschritts („Naechste Fundstellen: …“, B-Hinweis)
    und Judge bleiben unverändert (übertragen aus E2).
  *Detektor:* Pipe-Antwort (Attrappen) mit Top-k aus einem Buch-Häppchen und **zwei**
  Ergänzungs-Häppchen derselben Seite desselben Buchs → Fußzeile enthält genau zweimal
  `<Fundstelle> Ergänzung (` und einmal `<Fundstelle> (`; Folgefrage schickt keinen Text der
  Fußzeile ans LLM. `ask`-Ausgabe entsprechend, übrige Einträge byte-gleich zum
  Anhänge-Gegenstück. *Mutationsprobe:* Kennzeichnung entfernt → rot; Kennzeichnung an jedem
  Häppchen → rot; nur der erste Ergänzungs-Treffer gekennzeichnet → rot (schließt F4 aus Spec 3
  für diesen Weg).

- **REQ-ERGMB-11** — *When, Pipe erkennt einen veralteten Stand*
  Wenn neben dem Index der Pipe (`data/` gemountet) eine Buch-Ergänzung seit dem letzten
  `rag.py index` hinzugekommen, geändert oder entfernt worden ist, dann antwortet die Pipe für
  diesen Bestand mit der sichtbaren „veraltet“-Meldung samt `rag.py index <spiel_id>`-Hinweis und
  nicht aus dem alten Stand; andere Spiele bleiben nutzbar. Nach dem `index`-Lauf antwortet sie
  ohne Neustart aus dem neuen Stand (der Cache-Schlüssel berücksichtigt die Buch-Ergänzungen).
  Ein Bestand mit unveränderten Ergänzungen bekommt keine „veraltet“-Meldung.
  *Detektor:* wie `TestAktualitaet` in `test_pipe_index.py`, je einmal für Hinzufügen, Ändern und
  Entfernen der Ergänzung des **zweiten** Buchs → „veraltet“ und Index-Befehl, kein LLM-Aufruf;
  nach `index` erscheint bzw. verschwindet `Ergänzung` in der Fußzeile; unverändert → normale
  Antwort.

- **REQ-ERGMB-12** — *If/Then, Schnittstelle zwischen Pipe und rag.py*
  Wenn die Pipe dieser Fassung ein `rag.py` lädt, das Buch-Ergänzungen nicht unterstützt, dann
  antwortet sie mit dem bestehenden sichtbaren Schnittstellen-Fehler. Dazu steigt
  `rag.SCHNITTSTELLE` (heute 9), und `MIN_SCHNITTSTELLE` der Pipe zieht nach.
  *Detektor:* wie der bestehende Schnittstellen-Test (`clone_mit` mit der alten Nummer) →
  Fehlermeldung mit Versionsangabe, kein LLM-Aufruf.

- **REQ-ERGMB-16** — *If/Then, liegen gebliebene Wissensbasis im Mehr-Bücher-Bestand*
  Wenn ein Bestand in `spiel.json` Bücher deklariert und in seinem Verzeichnis noch die
  `knowledge.jsonl` des früheren Altbestands liegt, dann prüft die Pipe die Aktualität nur über
  `rag.bestand_fingerprint` (Deklaration, Buchdateien, Buch-Ergänzungen) und nicht über den
  Fingerprint des Altbestands; die liegen gebliebene Datei bleibt ohne Wirkung, wie in
  `rag.py index` (der Mehr-Bücher-Weg liest sie nicht). Nach `rag.py index` antwortet die Pipe also
  normal. Anlass: Heute (`openwebui_pipe.py:397`) prüft die Pipe zusätzlich den
  Altbestand-Fingerprint, sobald diese Datei existiert, und meldet nach dem Übergang dauerhaft
  „veraltet“, ohne dass `index` es beheben kann. Die Bestands-Ergänzung bleibt dagegen ein Fehler
  (REQ-ERGMB-4), weil ihr Inhalt sonst still verloren ginge; die alte Wissensbasis ist durch die
  Buchdateien ersetzt.
  *Detektor:* (Attrappen wie `test_pipe_index.py`) Altbestand indexiert, dann auf zwei Bücher
  umgestellt, `knowledge.jsonl` liegen gelassen, `index` gelaufen → Pipe antwortet normal, LLM
  gerufen, Fußzeile mit Buch-Fundstellen; danach eine Buchdatei geändert → „veraltet“. Gegenprobe
  Altbestand: `knowledge.jsonl` nach `index` geändert → „veraltet“ wie heute.
  *Mutationsprobe:* Altbestand-Prüfung im Mehr-Bücher-Zweig wieder eingeschaltet → Test rot.

### D. Messung

- **REQ-ERGMB-13** — *Contract, Herkunft im Messprotokoll*
  `messung/lauf.py` schreibt für eine Frage an einen Mehr-Bücher-Bestand, unter deren Treffern
  mindestens ein Ergänzungs-Häppchen ist, zusätzlich `herkunft`: eine Liste parallel zu
  `abgerufen` mit `"knowledge"` oder `"ergaenzung"` je Treffer (gleiche Werte wie REQ-ERG-12).
  `abgerufen` bleibt `{buch_id, seite}` je Treffer (REQ-MB-6 b). Zeilen ohne Ergänzungs-Treffer
  sind byte-gleich zum Stand `e1c0672`. Die Wertung ist unverändert: Ein Ergänzungs-Häppchen auf
  (`buch_id`, Seite N) zählt für eine erwartete Fundstelle (`buch_id`, N) wie ein Buch-Häppchen,
  für ein anderes Buch mit derselben Seite nicht (REQ-MB-7).
  *Detektor:* Messlauf über einen synthetischen Zwei-Bücher-Bestand mit Ergänzung in `beta-buch`
  (Kopie des Datenverzeichnisses im Temp-Verzeichnis, nicht über `--daten` auf echten Daten, siehe
  Issue #5) und drei Fragen: Ergänzungs-Treffer auf (`beta-buch`, 12) bei Erwartung
  (`beta-buch`, 12) → Treffer und `herkunft` passend; dieselbe Seite bei Erwartung
  (`alpha-buch`, 12) → verfehlt; Frage ohne Ergänzungs-Treffer → Zeile byte-gleich zum Lauf auf
  dem Anhänge-Gegenstück.

### E. Nicht-funktional

- **REQ-ERGMB-14** — *Architektur, Daten statt Code*
  Spielnamen, Buchtitel, Fassungen, Seiten oder Texte des Anwendungsfalls (Stonesaga, Errata,
  FAQ) kommen weder im Code noch in Tests vor; der Mechanismus kennt nur Dateinamen, Felder und
  Prüfregeln. Buch-Ergänzung und Bestands-Ergänzung teilen sich die Prüfung der gemeinsamen
  Felder (eine Funktion, kein zweiter Prüfweg). Inhalte aus dem privaten Daten-Repo oder aus
  `~/Downloads` werden nicht ins öffentliche Repo übernommen, auch nicht als Testdaten.
  *Detektor:* alle Wirkungstests laufen mit `testwelt`, Büchern `alpha-buch`/`beta-buch`/
  `gamma-buch` und Fassungen `alpha`/`beta`/`gamma`; Umbenennen aller Bezeichner in den
  Testdaten ändert kein Ergebnis. Die Herkunft der Testdaten prüft das Review des End-PR.

- **REQ-ERGMB-15** — *Performance*
  Laden und Vektorsuche in einem Mehr-Bücher-Bestand nach dem Messaufbau von REQ-MB-19 (5 Bücher,
  zusammen 3.000 Häppchen, davon 300 Ergänzungs-Häppchen verteilt auf 3 Bücher, 1.024
  Dimensionen, Embedding gefakt, Filter und Fassungsregel aktiv): **typisch ≤ 15 ms, Maximum
  ≤ 45 ms** je Frage über 200 Fragen, wie REQ-MB-19. Ein Mehr-Bücher-Bestand ohne Ergänzung ist
  nicht langsamer als auf `e1c0672` nach der Regel von REQ-MB-19 (typisch +20 %, Maximum als
  Median der Maxima aus 5 abwechselnden Wiederholungen +20 %). Zeittests zählen in Mutationsproben
  nicht als Fang.
  *Detektor:* Messskript wie bei REQ-MB-19, Ergebnis mit typisch und allen 5 Maxima je Seite.

## Entscheidungen des Menschen

Tobias, 2026-12-22, im Chat. Die Frage des Koordinators lautete: „Nimmst du 1A, 2B und 3A?“ (1 =
O1 Ablage, 2 = O3 Fassung, 3 = O4 Quellen aus Fassung 1). Die Antwort war „ja, mach das so und die
drei Vorschläge“.

- **E1 Ablage (O1):** **A**, je Buch `data/<spiel_id>/buecher/<buch_id>/ergaenzung.jsonl`. Buch,
  Fassung und Seitenzählung ergeben sich aus dem Ort; ändert sich die Ergänzung, wird nur dieses
  Buch neu eingebettet. Eine Quelle, die mehrere Bücher betrifft, wird auf mehrere Dateien verteilt
  (G4). REQ-ERG-3 bleibt (REQ-ERGMB-1, -3, -4, -6, -11).
- **E2 Fassung (O3):** **B**, optionales Feld `fassung` je Eintrag. Weicht es von der
  deklarierten Fassung des Buchs ab, bricht `index` mit `KonfigFehler` ab (Datei, Zeile, `id`,
  beide Fassungen). Einträge ohne das Feld erben die Fassung des Buchs (REQ-ERGMB-1, -2 Fall 10,
  -5; Grenze G1 gilt nur noch für Einträge ohne `fassung`).
- **E3 Quellen (O4):** **A**, eine Datei je Buch; die Quelle steht nur im Text oder im
  wirkungslosen Feld `quelle`. Die Anzeige der Quelle in Fußzeile und `ask` ist Folge-Issue F3
  (REQ-ERGMB-1, -10).

O2 (Seitenbezug) wurde nicht vorgelegt: Der Spec-Kritiker hat ihn aus der Grundlage beantwortet
(Annahme A13).

## Annahmen

- **A1 Pflichtfeld `buch_id`:** Nach dem Muster von `spiel_id` in Spec 3 (Annahme A7 der
  Station; der Kritiker hatte sie dort als Hinweis `nicht_verlangt` genannt, eine Entscheidung des
  Menschen dazu gibt es nicht) und wie jede Buchdatei (`_aktualisiere_buecher` verlangt `buch_id`
  je Eintrag). Grund: DE- und EN-Grundspiel
  sind seitengleich, eine in das falsche Buchverzeichnis kopierte Datei wäre sonst nicht zu
  erkennen. Folge für den Übergang: Jeder verschobene Eintrag braucht `buch_id`.
- **A2 Keine automatische Zuordnung beim Übergang (REQ-ERGMB-4):** Auch bei genau einem
  deklarierten Buch wird die Bestands-Ergänzung nicht übernommen. Grund: Ob ihre Seiten zur
  gedruckten Zählung des Buchs passen und für welchen Druck sie gelten, weiß nur der Betreiber.
- **A3 Kennzeichnung nur außerhalb des Prompts:** E2 aus Spec 3 gilt unverändert; der Quellenkopf
  eines Ergänzungs-Häppchens ist `fundstelle()` wie bei Buch-Häppchen.
- **A4 Keine Seitenprüfung gegen das Buch:** Wie Spec 3 A5. Eine `seite`, die das Buch nicht hat,
  wird nicht erkannt (G3). Eine Prüfung gegen die gedruckten Seiten der Buch-Häppchen wäre
  möglich, verwirft aber Ergänzungen für Seiten ohne Text (Diagrammseiten).
- **A5 Ganzer Bestand bricht ab (REQ-ERGMB-2):** Wie heute bei einer kaputten Buchdatei
  (REQ-MB-10); ein Teil-Update einzelner Bücher bei Fehler in einem anderen ist nicht verlangt.
- **A6 Herkunftswert `"knowledge"` im Messprotokoll** auch für Buch-Häppchen, damit Auswertungen
  über Alt- und Mehr-Bücher-Bestände dieselben Werte sehen.
- **A7 `typ` ohne Wirkung:** Im Mehr-Bücher-Bestand filtert `DROP_TYPES` nicht (REQ-MB-30); `typ`
  wird nur geprüft (Tippfehler laut), damit eine Datei zwischen Alt- und Mehr-Bücher-Bestand
  dieselben Regeln hat.
- **A8 Übernahme einer Altbestand-Wissensbasis als Buch ist nicht Teil dieser Spec.** Der
  Übergang von Stonesaga braucht zusätzlich Buchdateien: entweder neu eingelesen mit
  `einlesen.py` oder die heutige `knowledge.jsonl` mit `buch_id` je Eintrag als Buchdatei. Dafür
  gibt es kein Werkzeug (Folge-Issue F2); der Smoke baut das auf einer Datenkopie von Hand nach.
- **A9 Konfliktrisiko mit Spec 2:** Der ungemergte Branch `devloop/einlese-qualitaet` (Basis
  `78f259b`, also auch vor Spec 3) ändert `buch_stuecke` und die Meldezeilen von
  `_aktualisiere_buecher`, genau die Stellen, an denen diese Spec Ergänzungs-Häppchen anhängt und
  die Zeile `ergaenzung: <n> Haeppchen` ausgibt. Basis dieser Spec bleibt main `e1c0672`; wer
  später mergt, löst den Konflikt bewusst, und die Tests beider Specs müssen danach grün sein.
  Ein Tabellenkopf-Vorsatz (REQ-EQ-21) entsteht für Ergänzungs-Einträge nicht, weil sie kein Feld
  `tabellen` haben.
- **A10 Ein Weg:** Nur der Index-Weg kennt Buch-Ergänzungen; Einzeldatei-Weg und alter Pipe-Weg
  bleiben unberührt (wie Spec 3 A11).
- **A11 Deploy-Reihenfolge:** Wegen REQ-ERGMB-12 erst den Live-Clone, dann die Pipe
  aktualisieren (wie Spec 3 A12).
- **A12 Doppelseiten:** Diese Spec ändert das Einlesen nicht. Dass die Erweiterungs-PDFs
  Doppelseiten sind, betrifft die Buchdateien, nicht die Ergänzung (G2, Folge-Issue F1).
- **A13 Seitenbezug (O2 aus Fassung 1):** `seite` ist die gedruckte Seite des Buchs. Das folgt
  aus der Grundlage: Spec 3 legt `seite` auf die Zählung der Wissensbasis des Bestands fest
  (REQ-ERG-1, A5), und im Mehr-Bücher-Bestand ist das nach REQ-MB-22 die gedruckte Seite, die auch
  Fundstelle und Golden-Set-Erwartung ist (REQ-MB-7).
- **A14 Live-Stand als Ausgangspunkt:** Stonesaga ist seit 2026-12-22 ein **deutscher**
  Altbestand (DE-Heft, `auto_ingest.py --sprache de`, 306 Chunks) mit deutscher
  Bestands-Ergänzung aus 40 Einträgen (6 Einträge der DE-Verlags-FAQ, 32 EN-FAQ, 2 übertragene
  EN-Errata) und einem Golden Set in Begriffen der DE-Ausgabe (privates Daten-Repo
  `errata-v1/de/README.md`). Ein Übergang in den Mehr-Bücher-Bestand startet von diesem Stand.
  Die Häppchenzahl der Ergänzung nennt die Spec nicht als feste Zahl; maßgeblich ist die Zeile
  `ergaenzung: <n> Haeppchen`, die der Altbestand vor dem Übergang ausgibt.

## Abgrenzung (nicht in dieser Spec)

- Einlesen der Stonesaga-Bücher (Docling, Inhaltsverzeichnis-Liste mangels Lesezeichen,
  Doppelseiten) und Übernahme der heutigen Wissensbasis als Buch (A8, F1, F2).
- Inhalt und Pflege der Ergänzungen (Errata-Abgleich DE-Druck gegen EN-v1.1, Auswahl der
  Einträge, Spoiler-Regeln für Karten und Codex). Daten, nicht Code.
- Fassungsregeln für zwei Sprachausgaben desselben Buchs (etwa DE maßgeblich, EN gekennzeichnet).
  Das ist Datenkonfiguration nach REQ-MB-5; diese Spec legt nur fest, dass die Ergänzung ihr folgt.
- Retrieval-Verbesserungen (F1 aus Spec 3; Stonesaga-Frage 202 zeigt dasselbe Muster).
- Ausrollen auf Drachenhort.
- Issue #5 (`messung/lauf.py --daten` schreibt in den Live-Index).

## Bekannte Grenzen

- **G1** Ein Eintrag **ohne** Feld `fassung` bleibt nach dem Ersetzen seines Buchs durch eine
  andere Fassung still am Buch und gilt für den neuen Druck (E2: nur gesetzte Fassungen werden
  geprüft). Wer Errata einem Druck zuordnen will, setzt `fassung`.
- **G2** Doppelseiten-PDFs: Bei den Erweiterungsheften trägt eine PDF-Seite zwei gedruckte Seiten.
  `seitenzahlen: labels` liefert ohne eigene Labels die physische Nummer (pypdf), ein Versatz
  bildet zwei Seiten je Blatt nicht ab. Die Buch-Häppchen solcher Hefte tragen dann falsche
  gedruckte Seiten, die Ergänzung (A13) die richtige. Golden-Erwartungen und Fundstellen
  passen dort nicht zusammen, bis F1 gelöst ist.
- **G3** Eine Seitenzahl, die es im Buch nicht gibt, wird nicht erkannt (A4).
- **G4** (E1) Ein Eintrag, der mehrere Bücher betrifft (etwa eine FAQ zu Grundspiel und
  Erweiterung), steht in genau einem Buch und erbt dessen Fassungsregel und Filter. Wird dieses
  Buch per Filter oder Fassungsregel ausgeschlossen, fehlt der Eintrag auch für das andere Buch.
- **G5** Übergang Stonesaga: Im Mehr-Bücher-Bestand wirkt `DROP_TYPES` nicht (REQ-MB-30).
  Häppchen, die der Altbestand heute als `flavor`/`meta` ausfiltert, werden Kandidaten, wenn die
  heutige Wissensbasis als Buch übernommen wird. Die Fundstellen ändern ihre Form von `S. n` zu
  `Titel (Fassung), S. n`, und das bestehende Golden Set (Seiten ohne Buch) bricht nach REQ-MB-7
  mit `KonfigFehler` ab, bis seine Erwartungen `buch_id` tragen (seit A14 das deutsche Golden Set). Alte und neue Messungen sind
  deshalb nicht 1:1 vergleichbar.
- **G6** `rag.py vergleiche` (alter Einzeldatei-Weg gegen Index) kennt keine Bücher und keine
  Ergänzung; bei Fragen mit Ergänzungs-Treffer meldet es „ABWEICHEND“ (wie Spec 3 G8).
- **G7** Wie Spec 3 G10: Ein Symlink, dessen Ziel außerhalb des Pipe-Mounts liegt, ist im
  Container kaputt; die Pipe meldet dann dauerhaft „veraltet“.
- **G8** Wie Spec 3 G16: Der Pipe-Cache erkennt Änderungen über mtime, Größe und inode.

## Folge-Issues

- **F1** Doppelseiten-PDFs beim Einlesen: gedruckte Seiten je Halbseite (Erweiterungshefte).
- **F2** Werkzeug zum Übergang eines Altbestands in einen Mehr-Bücher-Bestand (Wissensbasis als
  Buch übernehmen, ohne die Datei umzuschreiben; Golden Set auf `buch_id` umstellen).
- **F3** Quelle einer Ergänzung in Fußzeile und `ask` sichtbar machen (Option C zu O4; E3 hat
  A gewählt).
- **F4** Plausibilitätsprüfung `seite` gegen den Seitenbereich des Buchs, falls G3 in der Praxis
  auftritt.

## Berührte Pfade

- `rag.py`: Lesen und Prüfen der Buch-Ergänzung (gemeinsame Prüfung mit `lies_ergaenzung`),
  `aktualisiere_spiel` (Meldung beim Übergang, REQ-ERGMB-4), `_aktualisiere_buecher`
  (Ergänzungs-Häppchen, Buch-Fingerprint, Meldezeile, Prüfung undeklarierter Verzeichnisse),
  `buch_stuecke` oder eine Nachbarfunktion für Ergänzungs-Einträge, `bestand_fingerprint`,
  `wissens_dateien`, `_lade_buecher` (Feld `herkunft`), `cmd_ask` (Kennzeichnung),
  `SCHNITTSTELLE`
- `openwebui_pipe.py`: `fundstellen_spiel` (Kennzeichnung im Mehr-Bücher-Zweig), `_lade_spiel`
  (Veraltet-Prüfung, Cache-Schlüssel, Bestands-Ergänzung und liegen gebliebene `knowledge.jsonl`
  im Mehr-Bücher-Bestand),
  `_buchdateien`, `_suche_spiel`, `MIN_SCHNITTSTELLE`, `_RAG_INDEX_WEG`
- `messung/lauf.py`: `herkunft` für Mehr-Bücher-Treffer (voraussichtlich nur über das Feld aus
  `_lade_buecher`)
- `test_ergaenzung_mehrbuch.py`: neue Wirkungstests (Temp-Verzeichnisse, Attrappen)
- `test_pipe_index.py`: Pipe-Fälle (Fußzeile, Veraltet, Schnittstelle), nur Ergänzungen und
  nachgezogene Fundstellen
- `test_mutationen.py`: neue Mutationen zu REQ-ERGMB-2, -4, -6, -10, -11, -16; nachgezogene
  Suchmuster (REQ-ERGMB-7)
- `test_ergaenzung.py`: nur nachgezogene Fundstellen, falls nötig, keine geänderten Sollwerte
- `README.md`: Buch-Ergänzung, Übergang vom Altbestand, Deploy-Reihenfolge
- `.specify/specs/ergaenzung-mehrbuch/spec.md`: diese Spec

Kein Pfad trifft die Sicherheits-Globs (`**/auth/**`, `**/security/**`, `**/payment/**`).

## Smoke

**Wer ruft den geänderten Pfad auf** (nachgesehen in main `e1c0672`):
- Betreiber mit `python rag.py index [<spiel>|--alle]`: `cmd_index` (`rag.py:2364`) →
  `aktualisiere_index` (`rag.py:1516`) → `aktualisiere_spiel` (`rag.py:1285`); dort heute die
  Ablehnung der Bestands-Ergänzung im Mehr-Bücher-Bestand (`rag.py:1296–1301`), danach
  `_aktualisiere_buecher` (`rag.py:1389`) mit `buch_stuecke` (`rag.py:1350`) und
  `bestand_fingerprint` (`rag.py:671`).
- Betreiber mit `python rag.py ask --spiel <spiel> <frage>`: `cmd_ask` (`rag.py:2391`) indexiert
  zuerst (`rag.py:2398`); Mehr-Bücher-Fundstellen in „Abgerufen:“ bei `rag.py:2405–2407`.
- Nutzer im Chat von Open WebUI und Home Assistant (`regelfrage`): `Pipe.pipe`
  (`openwebui_pipe.py:456`) → `_antworte_index` (`:541`) → `_suche_spiel` (`:425`, Fundstelle je
  Treffer `:434`) → `_lade_spiel` (`:364`, Veraltet-Prüfung Mehr-Bücher-Zweig `:389–395`,
  Altbestand-Zweig `:397–405`, `_buchdateien` `:416`) → `rag.lade_spiel` (`rag.py:1571`) → `_lade_buecher` (`rag.py:1620`);
  Fußzeile `fundstellen_spiel` (`openwebui_pipe.py:106`, Mehr-Bücher-Zweig `:112–114`, ausgegeben
  bei `:572`).
- Mess- und Eval-Läufe: `messung/lauf.py` `fuehre_aus` (`:106`), Protokollzeile `:149–157`
  (`_abgerufen` `:139`) über `rag.cmd_eval_spiel` (`rag.py:2552`, `aktualisiere_index` `:2555`,
  `lade_spiel` `:2558`); `rag.py vergleiche` (`rag.py:2336–2339`).

**Abnahme lokal** (Test-Clone mit **kopierten** Daten, `DATA_DIR` und `INDEX_PATH` auf die Kopie;
nie im Live-Clone, nie mit Symlinks auf Live-Daten, `messung/lauf.py` nicht mit `--daten` auf
echte Daten, Issue #5). Konfiguration wie live: `CHUNK_SIZE=400 CHUNK_OVERLAP=150
DROP_TYPES=flavor,meta LLM_MODEL=gemma3:12b-it-qat`. Die Kopie von `stonesaga` wird von Hand (ein
Skript im Scratchpad, nicht im Repo) zu einem Mehr-Bücher-Bestand mit einem Buch
`grundspiel-de` (Fassung `de-1`, Sprache `de`; beide Werte frei gewählt) umgebaut: die heutige
deutsche `knowledge.jsonl` (A14) mit `buch_id` je Eintrag als Buchdatei (A8); die alte
`data/stonesaga/knowledge.jsonl` bleibt liegen (REQ-ERGMB-16). **Vorher** auf der Kopie
`rag.py index stonesaga` als Altbestand laufen lassen und die Zahl aus
`ergaenzung: <n> Haeppchen` notieren (Erwartung für Schritt 3).

1. **Übergang, Datei liegen gelassen:** `spiel.json` deklariert das Buch, die
   Bestands-Ergänzung (40 Einträge) bleibt unter `data/stonesaga/`. `rag.py index stonesaga` →
   `KonfigFehler`, Exit 2; die Meldung nennt die Datei, „nur … Altbestände“, den Zielpfad
   `buecher/grundspiel-de/ergaenzung.jsonl` (je deklariertem Buch einen; hier gibt es eines) und
   das Wort „buch_id“, wie der Detektor von REQ-ERGMB-4 (a). `rag.py ask --spiel stonesaga …` bricht
   mit derselben Meldung ab und antwortet **nicht** aus dem alten Stand.
2. **Verschoben ohne `buch_id`:** Datei nach `buecher/grundspiel-de/ergaenzung.jsonl` →
   `KonfigFehler` mit Zeile 1 und deren `id` (Fall 8). Index unverändert.
3. **Mit `buch_id`:** derselbe Aufruf meldet „neu“, die Buchzeile `grundspiel-de` und darunter
   `ergaenzung: <n> Haeppchen` mit derselben Zahl wie vor dem Übergang (die Einträge haben keinen
   `abschnittspfad`, also keinen Vorsatz, und werden gleich geschnitten). Ein zweiter Aufruf
   meldet „aktuell“, bettet nichts ein und zeigt dieselbe Zeile `ergaenzung: <n> Haeppchen`.
4. `rag.py ask --spiel stonesaga` mit Frage 201 aus dem deutschen Golden Set
   (`golden_set_16_de.json`): In „Abgerufen:“ steht mindestens ein Eintrag
   `… (de-1), S. <seite> Ergänzung (…)`, und die Antwort folgt der Korrektur (im Altbestand
   gemessen 2 von 2 richtig).
5a. **Fassungsbindung (E2):** einen Eintrag mit `"fassung": "v1.1"` versehen → `KonfigFehler` mit
   Datei, Zeile, `id`, „v1.1“ und „de-1“, Index unverändert; mit `"fassung": "de-1"` → „neu“.
5. **Zweites Buch:** ein synthetisches zweites Buch (beliebiger Text, kein Regelheft-Inhalt) mit
   eigener Ergänzung hinzufügen → nur dieses Buch wird eingebettet; Ändern seiner Ergänzung bettet
   wieder nur dieses Buch ein.
6. **Gegenfälle, die geschlossen bleiben müssen:** Ergänzung mit fremder `buch_id`; Ergänzung in
   einem nicht deklarierten Buchverzeichnis; doppelte `id` in einer Datei; leere Datei: jeweils
   `KonfigFehler` mit Datei (und Zeile), Exit 2 bei `index` und `ask`, Index unverändert. Offen
   bleiben muss: dieselbe `id` in den Ergänzungen zweier Bücher, und die liegen gebliebene alte
   `knowledge.jsonl` (kein Fehler, keine Wirkung).
7. **Unverändert:** alle anderen Bestände der Kopie melden bei `index --alle` „aktuell“ und
   betten nichts ein; ein Mehr-Bücher-Bestand ohne Ergänzung (falls in der Kopie vorhanden)
   ebenso.

**Nach dem Deploy** (nur auf Drachenhort nachweisbar; Ausrollen nicht Teil dieser Spec):
- Erst Live-Clone, dann Pipe (A11). Pipe zuerst → Schnittstellen-Fehler im Chat, erwarteter
  Gegenfall.
- Solange Stonesaga Altbestand bleibt, ändert sich für Nutzer nichts (REQ-ERGMB-7): Chat-Frage zu
  Stonesaga mit Fußzeile `S. <n> Ergänzung (` wie seit 2026-12-22.
- Wird Stonesaga live umgestellt (eigener Schritt nach F2 und dem Einlesen der Bücher): `spiel.json`
  umstellen, ohne die Ergänzung zu verschieben → der Chat zeigt für Stonesaga „veraltet“, andere
  Spiele antworten normal. Nach dem Verschieben und `rag.py index stonesaga` nennt die Fußzeile
  `<Titel> (<Fassung>), S. <n> Ergänzung (`, auch wenn die alte `knowledge.jsonl` noch im
  Verzeichnis liegt (REQ-ERGMB-16). Das Golden Set braucht vorher `buch_id` je Erwartung
  (G5); ein Golden-Lauf (16 Fragen, Live-Konfiguration, gemma3:12b-it-qat, 2 Läufe, Haiku-Urteil)
  ist mit den Altbestand-Läufen nur eingeschränkt vergleichbar, weil `DROP_TYPES` entfällt und die
  Fundstellenform wechselt. Erwartung nach `errata-v1/de/README.md` (DE-Heft + DE-Ergänzung,
  deutsches Golden Set): 201 bis 204 weiter richtig; weicht das ab, ist es ein Befund für das
  Review.

## Tier

**T3**, ohne Tier-Map wie Spec 1 bis 3 (Entscheidung O-9 b in `mehrbuch-bestand`).
`derive-tier.js` mit den berührten Pfaden findet keine Map und endet mit Exit 2:

```
derive-tier: no tier-map found under /Users/tmogdans/Code/boardgame-rules-rag/.claude/worktrees/spec-erg-mb (.devloop/ , tools/ , or root)
```

Damit greift „unbekannter Pfad → höchste Stufe“. Inhaltlich passend: betroffen sind
Fingerprint und Einbettung aller Mehr-Bücher-Bestände, die Schnittstelle Pipe/`rag.py`, der
Fundstellen-Contract und der Übergang eines live genutzten Bestands. Ohne CI-Anker keine
server-seitige Neuberechnung; maßgeblich ist Tobias' Abnahme des End-PR.
