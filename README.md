# Boardgame RAG Lab

Ein minimaler, lokaler RAG-Pruefstand fuer Brettspiel-Regelfragen -- Begleitcode zur
Mayflower-Blogserie ueber lokales Retrieval-Augmented-Generation auf eigener Hardware.

Kein Framework, keine Cloud: PDF einlesen, in Haeppchen schneiden, per Embedding
durchsuchbar machen, optional mit einem Reranker nachscharfstellen und von einem
lokalen LLM (via Ollama) beantworten lassen. Gedacht zum **Verstehen und Messen**,
nicht als Produktivsystem.

> **Urheberrecht:** In diesem Repo sind **keine Regelhefte** enthalten. Lege dein
> eigenes PDF nach `pdfs/` (per `.gitignore` ausgeschlossen).

## Schnellstart

```bash
git clone git@github.com:TMogdans/boardgame-rag-lab.git
cd boardgame-rag-lab

# 1. Ollama + Modelle bereitstellen (Details unter "Voraussetzungen")
# 2. Serving-venv einrichten
python3 -m venv .venv && . .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch   # CPU reicht; KEIN torchvision
pip install -r requirements-serve.txt

# 3. eigenes Regel-PDF ablegen und die erste Frage stellen
cp ~/mein-spiel.pdf pdfs/
python rag.py ask "Wie verdiene ich Geld?"
```

Das ist der schnellste Weg zur ersten Antwort (rohe PDF-Extraktion, ein Modell,
eine venv). Bessere Ingestion fuer Tabellen und Grafiken sowie die zweite venv
sind weiter unten beschrieben.

## Was drin ist

| Datei | Zweck |
|---|---|
| `rag.py` | Retrieval + optionaler Reranker + Golden-Set-Eval. Alle Stellschrauben per Umgebungsvariable. |
| `ingest.py` | Bessere Ingestion fuer Text/Tabellen: Docling (Layout) + faktentreue LLM-Verbalisierung -> `knowledge.jsonl`. |
| `render.py` | Rendert PDF-Seiten als PNG (Vorstufe fuer Vision). |
| `vision_test.py` | Schickt ein Bild + Frage an ein lokales Vision-Modell (schneller Check). |
| `vision_ingest.py` | Verbalisiert eine Grafik-/Infografik-Seite per Vision und haengt jede Karte als Chunk an `knowledge.jsonl`. |
| `auto_ingest.py` | **Auto-Router:** entscheidet pro Seite selbst zwischen Text/Tabelle/Vision (Docling-Layout + Fragment-Heuristik) -> `knowledge.jsonl`. |
| `classify.py` | Taggt jeden Chunk als `regel`/`flavor`/`meta`, damit sich Ballast beim Retrieval ausfiltern laesst. Lange Seiten, die nicht `regel` sind, werden in Stuecken nachgefragt: ein Regelstueck behaelt die Seite. |
| `inspect_layout.py` | Zeigt die Docling-Region-Labels pro Seite (zum Debuggen und Verstehen des Routings). |
| `openwebui_pipe.py` | Open-WebUI-Pipe: dieselbe Retrieval-Logik als Modell in der Chat-Oberflaeche (siehe "Open WebUI"). |
| `install_openwebui_pipe.py` | Laedt die Pipe per API in Open WebUI (anlegen oder aktualisieren). |
| `messung/` | Messwerkzeug: Lauf mit Antwortprotokoll -> Bewerten -> Vergleichen, Retrieval-Trefferquote, Modellvergleich. Nur Code; die Daten liegen in einem eigenen Datenverzeichnis ausserhalb des Repos. Siehe `messung/README.md`. |
| `golden_set.example.json` | Beispiel-Testset (Food Chain Magnate). Kopiere es nach `golden_set.json` und passe es an dein Spiel an. |

## Voraussetzungen

- [Ollama](https://ollama.com/) laeuft lokal, mit den Modellen:
  ```
  ollama pull qwen3:14b     # Antwortmodell
  ollama pull bge-m3        # Embeddings (multilingual/deutsch)
  ollama pull qwen2.5vl:7b  # Vision (fuer Grafik-/Infografik-Seiten)
  ```
  Ollama selbst startet je nach Plattform unterschiedlich. Auf einer AMD-GPU unter
  Linux laeuft es z.B. als ROCm-Container:
  ```bash
  podman run -d --device /dev/kfd --device /dev/dri \
    -v ollama:/root/.ollama -p 127.0.0.1:11434:11434 \
    --name ollama docker.io/ollama/ollama:rocm
  ```
- Python 3.11+.

## Einrichtung -- zwei getrennte venvs

Das ist kein Zufall: Docling und sentence-transformers stellen widerspruechliche
Ansprueche an `transformers`. In einer gemeinsamen venv bricht eines von beiden.
Also trennen (was fuer eine spaetere Microservice-Architektur ohnehin passt).

```bash
# venv 1: Serving / Retrieval / Vision
python3 -m venv .venv
. .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch   # CPU reicht; KEIN torchvision
pip install -r requirements-serve.txt
deactivate

# venv 2: Ingestion (Docling)
python3 -m venv .venv-ingest
. .venv-ingest/bin/activate
pip install -r requirements-ingest.txt
deactivate
```

## Nutzung

```bash
# PDF in den Ordner legen
cp ~/mein-spiel.pdf pdfs/

# Eine Frage (einfache Ingestion: rohe PDF-Extraktion)
. .venv/bin/activate
python rag.py ask "Wie verdiene ich Geld?"

# Testset durchlaufen
cp golden_set.example.json golden_set.json   # dann an dein Spiel anpassen
python rag.py eval

# Mehrere Spiele: Golden Set je Spiel unter data/<spiel_id>/golden_set.json
# (Format wie golden_set.example.json, Feld "spiel_id" = Verzeichnisname)
DROP_TYPES=flavor,meta CHUNK_SIZE=400 python rag.py eval food-chain-magnate   # SOURCE entfaellt: Quelle ist der Index
python rag.py eval --alle    # alle Spiele mit Golden Set, plus Gesamtblock; nennt die ohne
```

`rag.py eval <spiel_id>` bringt den Index fuer dieses Spiel vorher auf Stand und wertet
mit derselben Logik wie der Einzeldatei-Weg (Dreiteilung, Keyword-Wortgrenzen,
Verweigerungsfragen). Gesucht wird wie im Chat mit der Suchanfrage ohne den Namen des Spiels
(markierte Spiele, siehe "Suchanfrage ohne Spielnamen" unter Open WebUI). Mit `--alle` kommt ein Gesamtblock dazu; Spiele ohne Golden Set
werden ausdruecklich genannt statt still ausgelassen.

### Stellschrauben (alles per env)

```bash
CHUNK_SIZE=400 python rag.py eval         # Haeppchengroesse (Zeichen), Default 800
CHUNK_OVERLAP=150 python rag.py eval      # Ueberlappung, Default 150 -- siehe Warnung unten
TOP_K=8 python rag.py eval                # wie viele Haeppchen in den Kontext, Default 4
RERANK=1 python rag.py eval               # Reranker an (over-retrieve -> Cross-Encoder)
CANDIDATES=40 RERANK=1 python rag.py eval # Kandidatenfeld vor dem Reranking, Default 20
SOURCE=knowledge python rag.py eval       # knowledge.jsonl statt roher PDF-Extraktion
DROP_TYPES=flavor,meta python rag.py eval # Ballast aus dem Index werfen (nur mit SOURCE=knowledge)
THINK=1 python rag.py eval                # Reasoning des LLM anschalten
HYBRID=1 python rag.py eval food-chain-magnate  # Vektor + BM25 (FTS5) per Reciprocal Rank Fusion, nur mit Index
OHNE_DOPPEL=1 python rag.py eval          # wortgleiche Haeppchen nur einmal unter den Treffern (Default 0)
RRF_K=60                                  # Daempfung der Rangfusion, Default 60
PROMPT_VERSION=v2 python rag.py eval food-chain-magnate  # Systemprompt v2 statt v1 (Default v1)
ENTSCHEIDUNG=1 python rag.py eval food-chain-magnate     # Entscheidungsschritt vor der Antwort (Default 0 = aus)
```

**Prompt-Version.** `PROMPT_VERSION` waehlt den Systemprompt aus `rag.SYSTEM_PROMPTS`. `v1` ist der
bisherige Text (Default; ohne die Variable aendert sich nichts). `v2` ist v1 mit ersetzter Regel 6
(steht die Antwort nicht eindeutig in den Quellen: "In den gefundenen Stellen steht das nicht
eindeutig." plus die naechstliegenden Seiten; beruehren die Quellen das Thema gar nicht: "In den
gefundenen Stellen steht dazu nichts.") und neuer Regel 9 (Ausnahme oder Widerspruch: beide Stellen
mit Seite nennen). Eine unbekannte Version bricht mit `ABBRUCH (Konfiguration)` ab. Die Konfig-Zeile
der Eval nennt `prompt=v2` nur, wenn die Version nicht v1 ist -- die Ausgabe mit v1 bleibt
unveraendert. Bei Verweigerungsfragen zaehlen die beiden v2-Saetze als Signalwort (weiter ein Indiz,
kein Urteil); `judge.py` wertet sie im kern-Prompt nicht als falsche Aussage.

**Entscheidungsschritt.** Mit `ENTSCHEIDUNG=1` fragt `rag.py` vor der Antwort dasselbe Modell mit
denselben Quellen (gleiche Quellenkoepfe wie der Antwort-Prompt): "Enthalten die Quellen die Antwort
auf die Frage? A) ja, vollstaendig B) nur teilweise C) nein" -- ein Token, `temperature 0`, `think`
aus, Wahrscheinlichkeiten ueber `logprobs`. Es zaehlt allein die gewaehlte Option (argmax), es gibt
keine Schwelle: gemessen (66 Golden-Set-Fragen, 6 Spiele, qwen3:14b) lagen 54/66 Konfidenzen ueber
0,99, die Option selbst trennte dagegen gut (C bei 14/19 Stellen ohne Antwort, 3/47 Treffer
faelschlich C).

- **C**: kein Antwort-Aufruf. Fester Text `In den gefundenen Stellen steht dazu nichts. Naechste
  Fundstellen: S. 14, S. 12.` (abgerufene Seiten in Rangfolge, ohne Duplikate). Der Satz zaehlt bei
  Verweigerungsfragen als Signalwort und faellt unter die judge-Regel fuer Verweigerungssaetze.
- **B**: normale Antwort plus `Hinweis: nur teilweise belegt -- pruef S. 14, S. 12.`
- **A**: normale Antwort, unveraendert. Steht keine der drei Optionen unter den `top_logprobs`,
  gilt A (in `rag.beantworte` erkennbar an `probs=None`).
- Liefert Ollama kein `logprobs`, bricht es ab (`ABBRUCH (Konfiguration)`) -- nie still A. Ein
  anderer Wert als `0`/`1` bricht ebenso ab.
- Die Eval zeigt je Frage `Entscheid: C (A=0.000 B=0.004 C=0.996)`; die Konfig-Zeile nennt
  `entscheidung=1` nur, wenn an. Ohne die Variable ist alles byte-gleich zum bisherigen Stand.

`FRAGMENT_THRESHOLD=50` (in `auto_ingest.py`) entscheidet, ab wie vielen Text-Fragmenten
eine Seite als Grafik gilt und zur Vision-Route geht. Vision liest dort nur Karten und Tabellen ab;
zusammenhaengende Saetze (ab 40 Zeichen, mit ihrer Ueberschrift) uebernimmt `auto_ingest.py` zusaetzlich
als `text-roh`. Verzeichniszeilen und kurze Beschriftungen bleiben weg.

> **`CHUNK_OVERLAP` skaliert nicht mit `CHUNK_SIZE`.** Die Ueberlappung ist absolut, nicht
> relativ. Wer `CHUNK_SIZE` von 800 auf 400 halbiert, aendert damit **vier** Dinge auf
> einmal: Haeppchengroesse, relative Ueberlappung (18,8 % -> 37,5 %), Anzahl der Chunks
> im Index und -- bei festem `TOP_K` -- die Menge Kontext, die beim Modell ankommt
> (4 x 800 -> 4 x 400 Zeichen). Ein Ergebnisunterschied laesst sich deshalb **nicht**
> allein der Haeppchengroesse zuschreiben. Wer die Groesse isoliert messen will, muss
> `CHUNK_OVERLAP` mitskalieren und `TOP_K` gegenrechnen.

> **Ergebniszahlen aus frueheren Laeufen sind nicht mehr vergleichbar.** Die Wertung in
> `rag.py eval` wurde repariert (siehe "Was die Eval misst"): fruehere Quoten hatten einen
> Nenner, den die Lauf-Konfiguration mitverschieben konnte. Alle Vergleiche muessen mit
> diesem Stand neu erhoben werden.

Gemessen mit dem reparierten Stand, deutsches FCM-Regelheft (15 Seiten), Golden Set mit
10 Fragen, `auto_ingest.py` + `classify.py`, `CHUNK_SIZE=400`, `top_k=4`, qwen3:14b:

| Konfiguration | Index | getroffen | Precision@4 | MRR |
|---|---|---|---|---|
| ohne Reranker, ohne `DROP_TYPES` | 286 Chunks | 7/8 | **0,562** | **0,792** |
| ohne Reranker, `DROP_TYPES=flavor,meta` | 256 Chunks | 7/8 | 0,562 | 0,792 |
| mit Reranker, ohne `DROP_TYPES` | 286 Chunks | 7/8 | 0,531 | 0,729 |
| mit Reranker, `DROP_TYPES=flavor,meta` | 256 Chunks | 7/8 | 0,531 | 0,729 |

Zwei Dinge, die dabei herauskommen und die vorherige Aussage "beste Kombination
`CHUNK_SIZE=400 RERANK=1`" nicht stuetzen:

1. **Der Typ-Filter aendert nichts.** Er entfernt 30 Chunks aus dem Index -- und keine
   einzige Wertung, auch nicht Precision oder MRR. Die 30 Chunks kamen nie in die top_4.
   Frueher sah das nach einer Verbesserung aus, weil der Filter den *Nenner* senkte.
2. **Der Reranker verschlechtert hier leicht** (Precision@4 0,562 -> 0,531, MRR 0,792 ->
   0,729). Er veraendert die Reihenfolge sichtbar, aber nicht zum Besseren. Bei zehn Fragen
   ist das kein Urteil ueber Cross-Encoder, sondern ueber diesen Aufbau.

Und ein Hinweis auf die Grenze der Messlatte selbst: "erwartete Seite unter top_k" ist
binaer und hat in allen vier Konfigurationen 7/8 gemeldet. Erst Precision@4 und MRR zeigen
ueberhaupt einen Unterschied. Wer nur die Quote ansieht, sieht keine Stellschraube wirken.

### Mehrere Spiele: persistenter Index

Fuer die Spiele unter `data/` gibt es einen Index in einer SQLite-Datei
(`data/index.sqlite`, per `INDEX_PATH` verlegbar). Vektoren liegen dort als float32-BLOB,
Volltext (BM25) in einer FTS5-Tabelle. Eingebettet wird nur, was sich geaendert hat:
Der Fingerprint je Spiel ist SHA-256 der `knowledge.jsonl` (mit Ergaenzungsdatei: beider
Dateien, siehe unten) plus `EMBED_MODEL`,
`CHUNK_SIZE`, `CHUNK_OVERLAP` und eine Schema-Version. Jede Konfiguration ist ein eigener
Stand -- ein Lauf mit `CHUNK_SIZE=800` ersetzt nicht den 400er-Stand der Pipe.
`DROP_TYPES` wirkt beim Laden und braucht kein neues Embedding.

```bash
CHUNK_SIZE=400 python rag.py index --alle            # alle Spiele unter data/, entfernt verschwundene
CHUNK_SIZE=400 python rag.py index brass-birmingham  # nur dieses Spiel
```

**Umstieg von der Einzeldatei** (einmalig, die alte Datei bleibt liegen und der alte Weg
funktioniert weiter):

```bash
python rag.py migriere --spiel "Food Chain Magnate" --aliase "Food Chain,FCM" --sprache de \
    --pdf FCM_Rules_DE_v3.pdf            # knowledge.jsonl + golden_set.json -> data/food-chain-magnate/
CHUNK_SIZE=400 python rag.py index food-chain-magnate
SOURCE=knowledge DROP_TYPES=flavor,meta CHUNK_SIZE=400 python rag.py vergleiche food-chain-magnate
```

`migriere` uebernimmt jeden Eintrag unveraendert und in derselben Reihenfolge, ergaenzt nur
`spiel`/`spiel_id` und ueberschreibt nie eine abweichende Datei im Spielverzeichnis.
`vergleiche` rechnet fuer jede Frage des Golden Sets die Top-k ueber den alten In-Memory-Weg
und ueber den Index -- mit echten Embeddings, ohne LLM -- und endet mit Exit-Code 1 bei
jeder Abweichung. Das ist der Test, den `test_regression.py` modellfrei nicht leisten kann:
ob Ollama batch-unabhaengig einbettet (der Index bettet in Stuecken von `EMBED_BATCH`,
Default 64, und inklusive `flavor`/`meta` ein, der alte Weg alles in einem Aufruf).
Eine leere oder nach `DROP_TYPES` leere Quelle, ein kaputter Symlink oder zu wenige
Embeddings von Ollama brechen mit Klartext ab (Pfad samt aufgeloestem Symlink und Zaehlern).

**Gleichstand:** Beide Wege ranken in `rag.rangfolge` stabil -- bei exakt gleichem Score
kommt die niedrigere Chunk-Position zuerst, auch fuer Reranker-Kandidaten und die
Hybrid-Vektorliste. ed36f99 sortierte mit `np.argsort` (quicksort, nicht stabil); dort
hing die Reihenfolge gleichauf liegender Chunks und an der top_k-Grenze die Auswahl von
der Plattform ab (Linux/x86_64 und macOS/arm64 lieferten in 487 von 1008 Testfaellen
andere, gleich bewertete Chunks). "Zahlengleich zu ed36f99" heisst deshalb: gleich bis auf
die Reihenfolge innerhalb exakter Gleichstaende, die dort nicht definiert war.

**Wortgleiche Haeppchen:** Beim Einlesen von Karten entstehen Schnipsel wie `Effekt: ...` vielfach. Liegen sie
vorn, belegen sie mehrere der `TOP_K` Plaetze (im echten Chat bei 5 von 25 Fragen, einmal alle vier).
`OHNE_DOPPEL=1` bzw. das Valve `OHNE_DOPPEL` laesst je Buch und Fassung nur das bestplatzierte stehen, die
naechsten Treffer ruecken nach; auch fuer `HYBRID` und `RERANK`. Gemessen an 321 Fragen: 7 mit anderen
Treffern, keine verliert ihre Soll-Seite, keine gewinnt eine. Default aus, damit die Zahlen gleich
zu ed36f99 bleiben.

**Gliederung:** Beim Einlesen erkennt `gliederung.py`, welche Ueberschrift unter welcher steht (Lesezeichen,
Nummern, Schriftgroesse, Kapitelname am Seitenrand), gibt das Inhaltsverzeichnis zum Gegenlesen aus und schreibt es
als Feld `abschnitte` an die Eintraege; der Text bleibt unveraendert. Der Indexbau schneidet solche Eintraege an
Ueberschriften, Zeilen- und Satzenden (um 400 Zeichen, unabhaengig von `CHUNK_SIZE`) und stellt jedem Stueck seinen
ganzen Pfad voran. Gesucht wird in den kleinen Stuecken, das Modell bekommt den groessten Oberabschnitt darum herum, der
in 4.000 Zeichen passt (weitere Treffer 2.500, zusammen 7.000): "Charakter erstellen" kommt mit allen Schritten.
Ist der Abschnitt des besten Treffers laenger, wird er hinterher aufgefuellt, solange er unter 8.000 und alles zusammen
unter 11.000 Zeichen bleibt; kein anderer Treffer wird dafuer verdraengt. An den 25 betroffenen von 311 Fragen gemessen (je
3 Laeufe): richtig +5 Punkte (nicht gesichert), falsch -1, gesprochene Erklaerungen am staerksten.
Gemessen mit `TOP_K=6` an 202 beantwortbaren Fragen gegen den Schnitt nach Zeichen (`TOP_K=4`); wie viel es bringt, haengt
stark vom Antwortmodell ab:

| Antwortmodell | richtig | falsch | Antwortzeit typisch / max. |
|---|---|---|---|
| `gemma3:12b-it-qat` | 49 -> 54 % (nicht gesichert) | 11 -> 12 % | 1,3 / 6,5 -> 1,6 / 14 s |
| `gemma4:12b-it-qat` | 57 -> 72 % (+15, 95 %: +9 bis +22) | 17 -> 10 % | 1,7 / 22 -> 2,7 / 34 s |

Bei 17 Fragen ohne Antwort im Heft wurde mit Gliederung nichts erfunden.
Nennt die Frage eine nummerierte Ueberschrift ("Was passiert in Phase 5?", auch "Phase fuenf"), die es im Heft genau
einmal gibt, kommt deren Abschnitt zusaetzlich als erster Treffer; die Suche nach Bedeutung unterscheidet Nummern kaum.
Hefte ohne Textschicht oder Ueberschriften werden weiter nach Zeichen geschnitten. Schon eingelesene Hefte nachtragen
(ohne Bildbeschreibung und Sprachmodell), danach `rag.py index`:

```bash
python gliederung.py <spiel_id> [<buch_id>] --pdf <heft.pdf>
```

Wer den Text eines gegliederten Eintrags von Hand aendert, laesst den Befehl noch einmal laufen; passt die Gliederung
nicht mehr zum Text, bricht der Indexbau mit einem Hinweis ab.
Zurueck auf einen Stand ohne Gliederung: Code zuruecksetzen, `rag.py index --alle` (gegliederte Hefte haben einen eigenen
Stand und werden dabei neu eingebettet; das Feld `abschnitte` stoert den alten Code nicht), `TOP_K` wieder auf 4.

**Suche pro Spiel:** `retrieve(frage, spiel_id=...)` laedt nur die Zeilen dieses Spiels
und rankt dann -- der Filter wirkt vor dem Ranking, ein fremdes Spiel kann keine Treffer
verdraengen. `python rag.py ask --spiel food-chain-magnate "Wie verdiene ich Geld?"`
(`--spiel` und die Spielangaben von `eval`/`index`/`vergleiche` nehmen spiel_id, Name,
Alias oder Hoerfehler -- dieselbe Zuordnung wie die Pipe)
bringt den Index vorher auf Stand. `HYBRID=1` fusioniert die Vektor-Rangfolge mit BM25
(beide auf `CANDIDATES` begrenzt, mit `RERANK=1` danach Cross-Encoder); Default ist aus,
damit der Standardweg unveraendert bleibt. Der Spielfilter steht im MATCH-Ausdruck (ein
Token je Spiel und Stand), nicht als `rowid IN (...)` -- das wuchs gemessen mit
(Treffer gesamt) x (Chunks des Spiels) in den Sekundenbereich. Die IDF-Gewichte von FTS5
sind tabellenweit (alle Spiele und Staende) -- sie gewichten Woerter, waehlen aber keine
fremden Chunks aus.

Gemessen mit dem Indexcode bei 250 Spielen (ein Spiel mit 2000 Chunks, 1024 Dimensionen,
Embedding gefakt): Indexbau ohne Embedding 1,9 s, Lauf ohne Aenderung 0,16 s; ein Spiel
laden typisch 0,8 ms (181 Chunks) bzw. 9,1 ms (2000 Chunks, max 13,5); Vektorsuche in
2000 Chunks typisch 0,33 ms (max 0,64), hybrid 7,1 ms (max 7,6); BM25 allein bei 47.691
Zeilen typisch 3,4 ms (max 7,1). Platz: 4,6 KB je Zeile (4 KB Vektor + Text), bei 47k
Zeilen also rund 220 MB plus FTS.

**Warum kein sqlite-vec**, obwohl es auf der Zielmaschine laedt (Wheel 0.1.9 fuer
Python 3.14/manylinux, `enable_load_extension` vorhanden): Gesucht wird immer innerhalb
eines Spiels, also ueber hunderte bis wenige tausend Vektoren. Gemessen bei 47k x 1024
Vektoren in 250 Spielen (k=4, 200 Fragen): pro Spiel numpy typisch 0,07 ms (max 0,12),
sqlite-vec 0,29 ms (max 0,37). Entscheidend ist aber die Reihenfolge bei Gleichstand:
Bei identischen Vektoren liefert `vec0` die umgekehrte rowid-Folge wie `np.argsort`
(`[6,4,3,1]` statt `[1,3,4,6]`). An der top_k-Grenze aendert das, *welche* Chunks
zurueckkommen, und der bisherige Weg waere fuer FCM nicht mehr zahlengleich. Dazu kaeme
eine Abhaengigkeit mehr im Open-WebUI-Container. Das BLOB-Format ist das `vec_f32` von
sqlite-vec; ein spaeterer Wechsel kostet eine Abfrage, kein Neu-Embedden.

### Ergaenzungsdatei: Diagrammwissen nachtragen

Was im Regelheft nur in Diagrammen oder Pfeilen steckt, geht beim Einlesen verloren. Ein
Altbestand kann es in `data/<spiel_id>/ergaenzung.jsonl` nachtragen (Spec
`.specify/specs/ergaenzungsdatei/spec.md`). Die Datei wird von Hand (oder per Agent) gepflegt;
kein Skript schreibt sie, `rag.py index` liest sie nur (auch durch einen Symlink, dessen Ziel
dann aber im Pipe-Mount liegen muss -- sonst meldet die Pipe das Spiel dauerhaft "veraltet").

JSON Lines, ein Eintrag je Zeile:

```json
{"id": 1001, "spiel_id": "mein-spiel", "seite": 7, "text": "Vom Feld A fuehrt ein Pfeil zu Feld B."}
```

- Pflicht: `id` (ganze Zahl, innerhalb der Datei eindeutig; dieselbe id in der `knowledge.jsonl`
  ist erlaubt), `spiel_id` (= Verzeichnisname), `seite` (ganze Zahl >= 1, Seitenzaehlung der
  Wissensbasis), `text` (nicht leer).
- Optional: `typ` aus `regel`, `flavor`, `meta` (`DROP_TYPES` wirkt darauf wie auf die
  Wissensbasis). Weitere Felder (`spiel`, `route` ...) sind erlaubt und ohne Wirkung.
- Jeder Verstoss -- keine JSON-Zeile, `spiel_id` fehlt oder fremd, `seite` fehlt/keine ganze
  Zahl/< 1, `text` fehlt oder leer, `id` fehlt/keine ganze Zahl/doppelt, unbekannter `typ`, Datei
  ohne Eintrag -- bricht die Indexierung dieses Bestands mit Datei, Zeile und id ab (Exit-Code 2,
  auch bei `ask --spiel`). Der alte Index-Stand bleibt; `index --alle` indexiert die uebrigen
  Bestaende weiter. Es wird nichts uebersprungen oder umgedeutet.
- Nur Altbestaende: Liegt die Datei in einem Bestand mit `buecher` in `spiel.json`, bricht die
  Indexierung mit "Ergaenzungen gelten nur fuer Altbestaende" ab; die Meldung nennt den Weg zur
  Buch-Ergaenzung (Abschnitt "Ergaenzung je Buch" unten).

Die Ergaenzungs-Haeppchen stehen im Index hinter denen der Wissensbasis, geschnitten wie sie
(`CHUNK_SIZE`/`CHUNK_OVERLAP`; geteilt wird ab der Schrittweite `CHUNK_SIZE - CHUNK_OVERLAP`),
und tragen ihre Herkunft in der Index-Spalte `herkunft`. `rag.py index` meldet unter der
Statuszeile `    ergaenzung: <n> Haeppchen`. Der Fingerprint haengt von beiden Dateien ab
(ohne Ergaenzung ist er derselbe wie vorher); Hinzufuegen, Aendern oder Entfernen der Ergaenzung
bettet den ganzen Bestand neu ein. Retrieval und Prompt behandeln die Haeppchen wie die
Wissensbasis (Quellenkopf `[knowledge, Seite N]`, kein Bonus, kein Filter); erkennbar sind sie
nur ausserhalb des Prompts: Pipe-Fusszeile `S. 7 Ergänzung (0.812)`, `ask`-Ausgabe
`('knowledge', 'S.7 Ergänzung', 0.812)` und `herkunft` in `messung/lauf.py`s
`antworten.jsonl`. Sprachmodus und Entscheidungsschritt nennen nur die Seite. Der Mechanismus
prueft Form, nicht Wahrheit: eine falsche Ergaenzung wird mit Seite zitiert wie das Heft.

**Offene Messgroesse:** Teilen sich Ergaenzungs- und Wissensbasis-Haeppchen einen
Einbettungs-Batch (`EMBED_BATCH`), sind die Vektoren der Wissensbasis nur dann bitgleich zu
einem Bau ohne Ergaenzung, wenn Ollama batch-unabhaengig einbettet. Massstab ist deshalb ein
Bestand, dessen `knowledge.jsonl` die Ergaenzungs-Eintraege angehaengt hat (gleiche
Einbettungsfolge). `rag.py vergleiche` meldet bei einem Bestand mit Ergaenzung erwartet
"ABWEICHEND" fuer Fragen mit Ergaenzungstreffer (der alte Einzeldatei-Weg kennt keine).

**Ausrollen:** `rag.SCHNITTSTELLE` ist dafuer auf 9 gestiegen. Erst den `rag.py`-Clone
aktualisieren, dann die Pipe -- eine neue Pipe mit altem Clone zeigt fuer alle Spiele den
Schnittstellen-Fehler. Eine abgelegte, noch nicht indexierte Ergaenzung meldet die Pipe als
"veraltet" mit dem passenden `rag.py index`-Befehl.

### Mehrere Buecher in einem Bestand

Ein Bestand (`data/<spiel_id>/`) kann mehrere Buecher verschiedener Titel, Fassungen und
Sprachen halten (Spec `.specify/specs/mehrbuch-bestand/spec.md`). Ohne `buecher` in
`spiel.json` bleibt alles wie oben (Altbestand, eine `knowledge.jsonl`, nichts wird
umgeschrieben). Mit `buecher` liegt jedes Buch in
`data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl` mit eigenem Fingerprint: ein ersetztes
oder neues Buch wird allein eingebettet, die anderen nicht.

```json
{"spiel_id": "testwelt", "name": "Testwelt", "aliase": [], "sprache": "de", "quelle_pdf": null,
 "buecher": [
   {"buch_id": "grundregeln", "titel": "Grundregeln", "fassung": "v3", "sprache": "de",
    "quelle": "grundregeln.pdf", "inhaltsart": "regel",
    "inhaltsarten": [{"praefix": ["Die Welt"], "inhaltsart": "welt"}],
    "ueberschriften": {"quelle": "lesezeichen"},
    "seitenzahlen": {"quelle": "versatz", "versatz": 1, "kontrollpunkte": {"20": 19}},
    "layout": {"klasse": "section_header", "veto": [],
               "stufen": [{"groesse": [6.5, 7.5], "fett": true, "kapitaelchen": true, "kursiv": false},
                          {"groesse": [6.5, 7.5], "fett": true, "kapitaelchen": true, "kursiv": true}]},
    "rand": {"kopf": 36, "fuss": 25}, "vorspann": "Vorspann", "reparatur": true}],
 "fassungsregeln": {"regel": {"massgeblich": ["v3"],
                              "gekennzeichnet": {"v1": "Fassung v1 -- fuer v3 umrechnen"}}}}
```

- `buch_id` ist ein Slug wie die `spiel_id`; `sprache` aus `rag.SPRACHEN`; `inhaltsart` ist der
  Standard, `inhaltsarten` weist je Abschnittspfad-Praefix eine andere zu (laengstes gewinnt).
  Das Vokabular ist frei und unabhaengig von `typ`/`DROP_TYPES`.
- `fassungsregeln` je Inhaltsart: `massgeblich` normal, `gekennzeichnet` gleich gerankt, aber mit
  Hinweistext in Quellenkopf und Fundstelle, jede andere Fassung nie Kandidat.
- `ueberschriften`: `{"quelle": "lesezeichen"}` (aus der PDF) oder `{"quelle": "inhaltsverzeichnis",
  "eintraege": [{"titel", "ebene", "seite" (gedruckt)}]}` -- die Liste gilt als Wahrheit,
  Zeilen werden unscharf (nur Auslassungen) auf ihrer Zielseite gesucht; nicht gefundene stehen
  im Einlese-Protokoll.
- `seitenzahlen`: `labels` (PDF-Seitenlabels) oder `versatz` (gedruckt = physisch - versatz);
  `kontrollpunkte` {physisch: gedruckt} werden geprueft. Fundstelle ist die gedruckte Seite,
  ohne arabische Zahl "PDF-S. n".
- `layout`: Ueberschriften unterhalb der Liste. Eine Zeile trifft die KLEINSTE Stufe, deren Angaben
  sie alle erfuellt -- deshalb muss eine Stufe, die tiefer liegende ausschliessen soll, das
  unterscheidende Merkmal ausdruecklich nennen (im Beispiel `"kursiv": false` in Stufe 1; ohne es
  faengt Stufe 1 auch die kursiven Zwischenueberschriften und Stufe 2 wird nie erreicht). Eine Zeile mit Schrift einer `stufen`-Angabe
  (Groesse von-bis, optional `fett`/`kursiv`/`kapitaelchen`, `laufweite`) ist hinreichend;
  ohne zugeordnete Schrift entscheidet die Klasse `klasse` (Rueckfall). Nie Ueberschrift: Zeilen
  im Rand und Klassen der Veto-Menge (immer `table`, `caption`, `page_header`, `page_footer`,
  `veto` ergaenzt). Optional `hoechstlaenge`.
- `rand`: Kopf-/Fussrand in PDF-Punkten; Zeilen darin (Kolumnentitel, Seitenzahlen) werden
  verworfen und gezaehlt. `vorspann`: Name des Abschnitts vor dem ersten Listeneintrag.
- `reparatur`: Trennungen an Zeilenenden (`true` oder `{"konjunktionen": [...]}`).
- `layout` und `rand` werden gegen ihr Schema geprueft (unbekannte Schluessel, falsche Typen,
  leere Stufen, Bereiche mit von > bis -> Abbruch vor dem Schreiben). Listentitel, Praefixe und
  alle Pfadelemente werden normalisiert (NFC, Leerraum -> ein Leerzeichen). Auf dem Docling-Weg bleibt der Elementtext an Zeilenenden und
  Strichen unveraendert (nur U+00AD im Wort faellt); das Protokoll zaehlt Verdachtsfaelle
  (Binnen-Grossbuchstabe, Strichrest) mit Seiten. `DROP_TYPES` gilt nur fuer Altbestaende.

Einlesen (Ingest-venv, Docling-Layout ohne LLM, mit Schriftstufen oder Rand zusaetzlich
pdfplumber; Docling- und pdfplumber-Version muessen denen der Vorab-Messung in
`vorabmessung.json` gleichen, sonst Abbruch):

```bash
.venv-ingest/bin/python einlesen.py testwelt grundregeln --pdf pdfs/grundregeln.pdf [--ueberschreiben]
CHUNK_SIZE=400 python rag.py index testwelt      # zeigt die Haeppchenzahl je Buch
```

Jeder Abschnitt wird wie bisher mit `CHUNK_SIZE`/`CHUNK_OVERLAP` zerteilt, nie ueber eine
Abschnittsgrenze; jeder Haeppchentext beginnt mit seinem Abschnittspfad (`K1 › U1`).
`retrieve(..., filter={"buch_id"|"fassung"|"sprache"|"inhaltsart": wert})` filtert vor dem
Ranking. Golden Sets eines solchen Bestands nennen `"seiten": [{"buch_id": ..., "seite": n}]`.

**Zweiter Buch-Weg: `auto_ingest.py` mit `--buch-id`** (Spec `.specify/specs/ingest-buch/spec.md`).
Fuer Hefte, die die LLM-/Vision-Strecke brauchen (Tabellen verbalisieren, Infografiken ueber
Vision), auch als Doppelseiten (Druckboegen). Bestand und Buchdeklaration stehen vorher von Hand
in `spiel.json`; `auto_ingest.py` prueft nur und schreibt `spiel.json` nie (`--spiel`,
`--sprache`, `--aliase` sind auf diesem Weg verboten, die Sprache kommt aus dem Buch).

```bash
.venv-ingest/bin/python auto_ingest.py [pdfs/heft.pdf] --spiel-id testwelt --buch-id heft [--ueberschreiben]
.venv/bin/python classify.py testwelt heft      # taggt nur diese Buchdatei
CHUNK_SIZE=400 python rag.py index testwelt
```

Ohne PDF gilt `pdfs/<quelle>` des Buchs. Jeder Eintrag traegt `seite` (Heftseite), `seite_pdf`
(Seite der Quell-PDF), `route`, `text`, `spiel`, `spiel_id`, `buch_id`, auf Doppelseiten dazu
`haelfte` (`links`/`rechts`). `seitenzahlen` ist Pflicht:

- `labels` / `versatz` (+ `kontrollpunkte`): dieselbe Rechnung wie `einlesen.py`, jede PDF-Seite
  ist eine Heftseite. Liegt dabei eine PDF-Seite im Querformat (Breite >= 1,2 x Hoehe), bricht
  der Lauf vor Docling ab -- dann `faltung` oder `seitenfolge` deklarieren.
- `{"quelle": "faltung", "faltung": "umschlag-vorn" | "fortlaufend" | "einzelseiten"}`: die
  Seitenfolge wird errechnet. `umschlag-vorn` (erste PDF-Seite = Rueckseite + Titel): Seite 1 ->
  [2N, 1], Seite k -> [2k-2, 2k-1]; `fortlaufend`: Seite k -> [2k-1, 2k]; `einzelseiten`: Seite
  k -> [k], auch im Querformat. Die ersten beiden verlangen Querformat auf jeder Seite.
- `{"quelle": "seitenfolge", "seitenfolge": [[8, 1], [2, 3], [4, 5], [6, 7]]}`: je PDF-Seite ein
  Eintrag mit einer Heftseite oder zwei (linke, rechte Haelfte); `null` liest eine Haelfte nicht
  ein (die Ausgabe zaehlt die verworfenen Elemente). Falsche Laenge, doppelte Heftseiten, zwei
  Werte auf einer Hochformat-Seite, `kontrollpunkte` -> Abbruch vor Docling; Luecken nennt nur
  die Ausgabe.

Auf einer Doppelseite gehoert jedes Element nach dem waagerechten Mittelpunkt seiner Lage zu
genau einer Haelfte; jede Haelfte waehlt ihre Route selbst (`FRAGMENT_THRESHOLD` je Haelfte),
Vision bekommt nur das Bild dieser Haelfte. Die Buchdatei steht in Heftreihenfolge.
Kopf-/Fusszeilen-Elemente, die nur aus Ziffern bestehen, gelten als gedruckte Seitenzahl: passt
keine zur Zuordnung, bricht der Lauf nach Docling und vor jedem Modellaufruf ab (abschaltbar je
Buch mit `"gedruckte_pruefen": false`). Ist auf einem Doppelseiten-Buch keine Heftseite so
bestaetigt, verlangt der Lauf `"zuordnung_beleg": "<woher die Zuordnung belegt ist>"` in
`seitenzahlen`; der Beleg steht in der Ausgabe, nicht in der Buchdatei. Die Ausgabe nennt die
Zuordnung (bei `faltung` die errechnete Liste), je Einheit PDF-Seite, Haelfte, Heftseite,
`bestätigt`/`ungeprüft` und Route, am Ende Einheiten, Luecken, Eintraege und den Pfad.

`auto_ingest.py` ohne `--buch-id` und `classify.py` ohne `<buch_id>` brechen auf einem
Mehr-Buecher-Bestand ab und nennen die `buch_id`s (die `data/<spiel_id>/knowledge.jsonl` daneben
liest der Index nicht); fuer Altbestaende und den Einzeldatei-Weg bleibt alles wie bisher.

**`typ_filter` je Buch:** `"typ_filter": ["flavor", "meta"]` in der Buchdeklaration laesst
Eintraege dieser Typen beim `rag.py index` fuer dieses Buch aus (keine Kandidaten fuer Vektorsuche,
BM25, Reranker, Pipe, Eval); die Buchdatei bleibt vollstaendig, `typ_antwort` macht die Einstufung
nachvollziehbar. Werte aus `regel`/`flavor`/`meta`, nicht leer, ohne Doppelte; ohne ein einziges
`typ`-Feld in der Buchdatei bricht `index` ab (erst `classify.py <spiel_id> <buch_id>`). Die
sortierte Liste geht in den Buch-Fingerprint ein: Setzen, Aendern oder Entfernen bettet nur dieses
Buch neu ein. Ohne `typ_filter` bleibt alles wie zuvor -- `DROP_TYPES` wirkt auf Buecher nicht.

#### Ergaenzung je Buch (Errata, FAQ, Diagrammwissen)

Im Mehr-Buecher-Bestand hat jedes Buch hoechstens eine eigene Ergaenzung neben seiner Buchdatei:
`data/<spiel_id>/buecher/<buch_id>/ergaenzung.jsonl` (Spec
`.specify/specs/ergaenzung-mehrbuch/spec.md`). Ihre Eintraege beziehen sich auf dieses Buch, seine
Fassung und seine **gedruckten** Seiten (dieselbe Zaehlung wie die Fundstellen des Buchs). Eintraege
aus mehreren Quellen (Verlags-FAQ, Original-Errata) stehen in derselben Datei; eine Quelle, die
mehrere Buecher betrifft, wird auf deren Dateien verteilt.

```json
{"id": 1001, "spiel_id": "testwelt", "buch_id": "grundregeln", "seite": 62, "text": "Korrektur: ...", "fassung": "v3", "quelle": "Verlags-FAQ"}
```

- Pflicht wie bei der Ergaenzungsdatei oben, dazu `buch_id` (= Buchverzeichnis). Optional `typ`
  (geprueft, aber ohne Wirkung: `DROP_TYPES` gilt nur fuer Altbestaende), `abschnittspfad` (Liste
  nicht leerer Zeichenketten; ergibt Titelvorsatz und Inhaltsart wie bei Buch-Haeppchen) und
  `fassung`: gesetzt muss sie exakt der deklarierten Fassung des Buchs gleichen, sonst Abbruch mit
  beiden Fassungen -- so bleibt ein Erratum nach dem Ersetzen des Buchs durch einen neuen Druck
  nicht still haengen. Ohne `fassung` erbt der Eintrag die Fassung des Buchs. Weitere Felder
  (`quelle` ...) sind ohne Wirkung.
- Jeder Verstoss bricht die Indexierung des ganzen Bestands ab (Datei, Zeile, id; Exit-Code 2), der
  alte Stand aller seiner Buecher bleibt. Eine `ergaenzung.jsonl` in einem Verzeichnis unter
  `buecher/`, das kein deklariertes Buch ist (etwa nach dem Umbenennen einer `buch_id`), ist ebenfalls
  ein Fehler.
- Die Ergaenzungs-Haeppchen stehen hinter den Buch-Haeppchen desselben Buchs und tragen Buch,
  Fassung, Sprache und Fassungsregel ihres Buchs (Filter und Fassungsregel wirken ueber das Buch).
  Prompt und Quellenkopf behandeln sie wie Buch-Haeppchen; sichtbar sind sie nur in Pipe-Fusszeile
  und `ask` als `Titel (Fassung), S. 62 Ergänzung (0.812)` und in `herkunft` im Messprotokoll.
- `rag.py index` nennt unter der Zeile des Buchs `      ergaenzung: <n> Haeppchen`. Der Stand eines
  Buchs haengt von Buchdatei und Ergaenzung ab (ohne Ergaenzung unveraendert); aendert sich nur die
  Ergaenzung eines Buchs, wird nur dieses Buch neu eingebettet.

**Uebergang vom Altbestand mit Ergaenzung:** `spiel.json` auf `buecher` umstellen und die
Buchdateien anlegen. Solange `data/<spiel_id>/ergaenzung.jsonl` liegt, bricht `rag.py index` ab und
nennt je Buch den Zielpfad; nichts wird automatisch zugeordnet oder verschoben. Die Eintraege von
Hand in die Ergaenzung des passenden Buchs verschieben, je Eintrag `buch_id` ergaenzen und `seite`
als gedruckte Seite dieses Buchs pruefen, dann `rag.py index <spiel_id>`. Bis dahin meldet die Pipe
den Bestand als "veraltet". Eine liegen gebliebene alte `data/<spiel_id>/knowledge.jsonl` wirkt im
Mehr-Buecher-Bestand nicht (weder im Index noch in der Veraltet-Pruefung der Pipe).

**Ausrollen:** `rag.SCHNITTSTELLE` ist dafuer auf 10 gestiegen -- erst den `rag.py`-Clone
aktualisieren, dann die Pipe. Neue, geaenderte oder entfernte Buch-Ergaenzungen meldet die Pipe bis
zum naechsten `rag.py index` als "veraltet".

**Bewerten und Eichen brauchen die Deklaration.** Der Judge erkennt den festen Verweigerungssatz
eines Mehr-Buecher-Bestands ("... Naechste Fundstellen: Titel (Fassung), S. n") nur mit dessen
`spiel.json`. `messung/bewerte.py` nimmt sie aus `--golden` (Datenverzeichnis-Layout); bei einer
flachen Golden-Kopie (`<golden>/<spiel_id>.json`) zusaetzlich `--daten <Datenverzeichnis>` angeben.
`judge.py eichen` braucht fuer solche Bestaende `--daten <Datenverzeichnis>` (oder `DATA_DIR`).
Fehlt die Deklaration und sieht eine Antwort wie so ein Satz aus, warnt der Lauf einmal auf
stderr; die Urteile von Altbestaenden aendern sich dadurch nicht.
Gemessen (REQ-MB-19, 3.000 Haeppchen in 5 Buechern, 1.024 Dimensionen, Filter und
Fassungsregel aktiv, 200 Fragen): Laden + Vektorsuche typisch 10,8 ms, max 16,8 ms; ein
Altbestand mit 2.000 Haeppchen ist gleich schnell wie vor der Spec (typisch 3,96 / 3,94 ms).

### Was die Eval misst -- und was nicht

`python rag.py eval` erhebt **zwei** Dinge, und beide sind Regressionswarner, kein
Korrektheitsmass:

1. **Retrieval-Dreiteilung** `getroffen / verfehlt`, plus `Verweigerungsfragen` als eigene
   Kategorie. Ob eine Frage in die Retrieval-Wertung eingeht, haengt allein an der Frage
   selbst (Feld `erwartet_verweigerung` im Golden Set), **nie** an der Konfiguration des
   Laufs. Der Nenner ist damit ueber alle `DROP_TYPES`-Varianten konstant -- eine
   Verbesserung kann nicht mehr dadurch entstehen, dass Fragen aus der Wertung fallen.
2. **Keyword-Treffer** in der Antwort, auf Wortgrenzen. Das ist ein grober
   Aenderungsdetektor: das Skript kennt **keine** Kategorie "falsch" und kann
   "keine einzige falsche Antwort" nicht ermitteln. Wer eine Korrektheitsaussage braucht,
   liest die Antworten selbst gegen das Heft.

Das Golden Set kennzeichnet Verweigerungsfragen ausdruecklich:

```json
{ "frage": "Gibt es die Spielregel 'Gleicher Mist, doppelter Preis'?",
  "typ": "flavor", "erwartet_verweigerung": true, "seiten": [2] }
```

`typ` ist eine inhaltliche Kategorie und **keine** Wertungsanweisung -- eine Frage ohne
`seiten` und ohne `erwartet_verweigerung` ist ein Konfigurationsfehler und bricht ab.

**Die Eval bricht ab statt stillschweigend etwas anderes zu messen**, wenn:

- `DROP_TYPES` einen Wert nennt, den `classify.py` nicht vergibt (`regel`/`flavor`/`meta`) --
  insbesondere bei Verwechslung mit den Frage-Typen des Golden Sets (`fakt`, `falle`,
  `leerstelle`, `tabelle`);
- `DROP_TYPES` ohne `SOURCE=knowledge` gesetzt ist (der Filter koennte dort nicht wirken);
- `DROP_TYPES` gesetzt ist, aber kein Chunk ein `typ`-Feld hat (`classify.py` fehlt);
- ein `knowledge.jsonl`-Eintrag kein Feld `seite` hat (fruehere Faelle lieferten die
  Chunk-ID als Seitenzahl aus -- eine erfundene Fundstelle ist schlimmer als ein Abbruch);
- `CHUNK_SIZE <= CHUNK_OVERLAP` (waere eine Endlosschleife).

> **Alte `knowledge.jsonl` neu erzeugen.** Dateien, die vor diesem Stand geschrieben wurden,
> haben kein `seite`-Feld und fuehren zum Abbruch. Die Ingestion muss einmal neu laufen --
> es genuegt nicht, nur `rag.py` zu aktualisieren.

### Tests

Die Auswertungslogik ist ohne Ollama, ohne Modelle und ohne PDF pruefbar:

```bash
python test_wertung.py       # Dreiteilung, DROP_TYPES-Entkopplung, Keywords, Guards
python test_classify.py      # Klassifikator-Auswertung, 17 Antwortvarianten
python test_ingest_seite.py  # 'seite'-Feld in ingest.py und vision_ingest.py
python test_spiele.py        # Mehr-Spiele-Layout: Ingestion schreibt nur ins eigene Spielverzeichnis
python test_index.py         # persistenter Index: Fingerprint, Neu-Embedding nur bei Aenderung
python test_suche.py         # Suche pro Spiel (Filter vor dem Ranking) und HYBRID
python test_eval_spiele.py   # Eval pro Spiel und --alle
python test_pipe_index.py    # Pipe auf dem Index-Weg: Zuordnung gegen alle Spiele, Veraltet-Pruefung
python test_zuordnung.py     # strenge Spielzuordnung, --spiel mit Name oder id
python test_chat.py          # Spiel im Chat: nur explizite Wahl (Spiel: X)
python test_pipe_alt.py      # alter Pipe-Weg wie ed36f99 (pipe_referenz.json, pipe_verlauf_referenz.json)
python test_judge.py         # Bewertungsmodell (judge.py)
python test_prompt.py        # Prompt-Version v1/v2: v1 byte-gleich, Default v1, Valve/Umgebung, Signalwort, judge-Regel
python test_entscheidung.py  # Entscheidungsschritt: Default aus, argmax, C ohne LLM, B-Hinweis, Sprache, Valve/Umgebung
python test_messung_vergleiche.py  # messung/: Kennzahlen, stabil/gleichgerichtet, Median statt Mittel
python test_messung_bewerte.py     # messung/: judge.bewerte-Fake, urteile.jsonl, Abbruch bei unbekannter Frage
python test_messung_lauf.py        # messung/: Antwortprotokoll und meta.json
python test_messung_retrieval.py   # messung/: Trefferquote, Verzeichnis-Anteil
python test_suchanfrage.py         # Suchanfrage ohne Spielnamen: Entfernen, Raender, Gleichlauf, Laufzeit
python test_kontextfenster.py      # Pipe: num_ctx, Verlauf kuerzen, Hinweis bei abgeschnittener Antwort
python test_mitschrift.py          # Mitschrift der Pipe: Eintrag, Abbruch, Fehler, Loeschfrist, Antwort unveraendert
python test_mehrbuch.py      # Mehr-Buecher-Bestand: Datenmodell, Filter, Fassungsregel, Fundstelle, Laufzeit
python test_ergaenzung.py    # Ergaenzungsdatei: Pruefung, Index, Fingerprint, Herkunft in Fusszeile/ask/Messprotokoll
python test_ergaenzung_mehrbuch.py  # Ergaenzung je Buch: Pruefung, Uebergang, Fingerprint je Buch, Fusszeile/ask, Pipe
python test_einlesen_reparatur.py  # einlesen.py: Trennungen, Ueberschriften-Liste, Layout, Rand, Seiten, Versionen
python test_zerschneiden.py  # Abschnittsgrenzen, Titelvorsatz, Seiten ueber Seitengrenzen
python test_pdf_schrift.py   # pdfplumber-Zeichen -> Zeilen (synthetisches PDF per reportlab)
python test_schutz.py        # kein Test-/Mutationslauf schreibt in echte Daten (auch nicht per Symlink)
python test_regression.py    # alter UND neuer Weg == Ausgabe von ed36f99 (regression_referenz.json),
                             # gleichstandsbewusst verglichen -> auf jeder Plattform gueltig
# Referenz neu erzeugen (braucht git), oder eine plattformeigene gegenpruefen:
# python regression_referenz.py --erzeuge [--ziel /tmp/ref.json] [--gleichstand-umgekehrt]
# REGRESSION_REFERENZ=/tmp/ref.json python test_regression.py
python test_mutationen.py    # Mutationsprobe: verfaelscht die Fixes und prueft, dass Tests rot werden
NUR=F,S python test_mutationen.py  # nur die Mutationen mit diesen Praefixen
python test_openwebui_pipe.py  # Pipe: gleiche Chunks, gleicher Prompt wie die CLI (braucht pydantic + httpx)
# test_mutationen.py faehrt auch die Pipe-Mutationen (P1-P26)
```

### Ingestion nach Inhaltstyp

Es gibt keine eine beste Methode -- es haengt davon ab, was auf der Seite steht.

**Mehrere Spiele:** Jedes Spiel bekommt ein eigenes Verzeichnis `data/<spiel_id>/`
(gitignored) mit `knowledge.jsonl`, `spiel.json` (Name, Aliase, Sprache, Quell-PDF;
von Hand optional `"im_freitext": true`, siehe "Viele Spiele (Index-Weg)" -- die Ingestion laesst
das Feld stehen) und optional `golden_set.json`. Alle Ingestion-Skripte nehmen dafuer dieselben Optionen und
schreiben nur in das Verzeichnis dieses einen Spiels; jeder Chunk traegt `spiel` und
`spiel_id`. Die `spiel_id` ist ein Slug aus dem Namen ("Brass: Birmingham" ->
`brass-birmingham`), `--sprache` (de/en) ist die Sprache des Hefts und steuert die
Verbalisierung; der Vision-Prompt nennt das Spiel beim Namen.

```bash
python auto_ingest.py pdfs/brass.pdf --spiel "Brass: Birmingham" --sprache en --aliase "Brass"
python vision_ingest.py seite_6.png --spiel-id brass-birmingham   # Spiel existiert schon
python classify.py brass-birmingham
```

Fuer ein Buch eines Mehr-Buecher-Bestands: `python classify.py <spiel_id> <buch_id>` (taggt
`data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl`, alle anderen Felder bleiben); einlesen mit
`auto_ingest.py --spiel-id <spiel_id> --buch-id <buch_id>` (siehe "Mehrere Buecher in einem Bestand").

Ohne `--spiel` bleibt es beim alten Ein-Spiel-Weg (`knowledge.jsonl` neben den Skripten).
`auto_ingest.py` und `ingest.py` verweigern dort aber das Ueberschreiben einer vorhandenen
Datei -- frueher hat genau das ein Heft durch das naechste ersetzt. `vision_ingest.py`
ersetzt nur noch die Chunks desselben Bildes (vorher fiel jede fruehere Grafikseite weg).
Auch mit `--spiel` ersetzen `auto_ingest.py`/`ingest.py` eine vorhandene
`data/<spiel_id>/knowledge.jsonl` nur mit `--ueberschreiben` (dort stecken ggf. Vision-Chunks
und Typ-Tags). Die `spiel_id` transliteriert ("Café Łódź" -> `cafe-lodz`); ergeben zwei
verschiedene Namen dieselbe id, bricht das Anlegen ab -- dann `--spiel-id` selbst waehlen.

Beispiele unten zeigen den Ein-Spiel-Weg; mit `--spiel`/`--spiel-id` gilt dasselbe pro Spiel.

**Alles automatisch** (Auto-Router -- der bequemste Weg): entscheidet pro Seite selbst,
welcher der folgenden Wege genommen wird.

```bash
. .venv-ingest/bin/activate
python auto_ingest.py pdfs/mein-spiel.pdf   # routet jede Seite selbst -> knowledge.jsonl
deactivate

. .venv/bin/activate
python classify.py                          # optional: Ballast als flavor/meta taggen
                                            # schreibt die rohe Modellantwort als 'typ_antwort' mit,
                                            # damit eine Fehl-Einordnung nachvollziehbar bleibt
SOURCE=knowledge CHUNK_SIZE=400 RERANK=1 DROP_TYPES=flavor,meta python rag.py eval
```

Wer die einzelnen Wege lieber von Hand steuert:

**Text & echte Tabellen** (Docling + Verbalisierung):

```bash
. .venv-ingest/bin/activate
python ingest.py pdfs/mein-spiel.pdf     # erzeugt knowledge.jsonl
deactivate

. .venv/bin/activate
SOURCE=knowledge CHUNK_SIZE=400 RERANK=1 python rag.py eval
```

**Grafiken & Infografiken** (Vision) -- das, woran reine Textextraktion scheitert:

```bash
. .venv/bin/activate
python render.py pdfs/mein-spiel.pdf 6                    # Grafikseite -> seite_6.png
python vision_test.py seite_6.png "Was steht auf Karte X?" # schneller Check
python vision_ingest.py seite_6.png                       # jede Karte als Chunk -> knowledge.jsonl
                                                          # Seite kommt aus dem Dateinamen (seite_N.png);
                                                          # bei anderem Namen: SEITE=6 davorsetzen
SOURCE=knowledge CHUNK_SIZE=400 RERANK=1 python rag.py eval
```

## Open WebUI

`openwebui_pipe.py` macht die Pipeline in Open WebUI als eigenes Modell waehlbar
("Brettspiel-Regeln (RAG)"). Die Pipe enthaelt keine eigene Retrieval-Logik: sie
laedt `rag.py` zur Laufzeit aus einem gemounteten Clone und baut den Prompt ueber
`rag.baue_nachrichten` -- dieselbe Funktion, die `rag.py ask`/`eval` benutzen.
Mit denselben Werten fuer `CHUNK_SIZE`, `CHUNK_OVERLAP`, `DROP_TYPES` und `TOP_K` misst
`rag.py eval` also das, was im Chat antwortet. Ein `git pull` im Clone wirkt ohne
Neustart (die Pipe laedt `rag.py` neu, wenn sich die Datei aendert).

Unterschiede zur CLI, bewusst:

- nur `SOURCE=knowledge` (die Pipe liest `knowledge.jsonl`, keinen PDF-Ordner)
- kein Reranker (der braucht torch, das im Open-WebUI-Image fehlt)
- Rueckfragen im Chat: Retrieval laeuft auf der letzten Frage, der Verlauf geht ohne alte Quellen mit
- Open-WebUI-Hilfsaufgaben (Titel, Tags) gehen ohne Retrieval direkt ans Modell
- ein Systemprompt aus Modell- oder Nutzereinstellungen wird verworfen; es gilt allein der aus `rag.py`
- Fehler (z.B. `KonfigFehler`) erscheinen als Text im Chat, statt im Log zu verschwinden
- Chunking kommt aus den Valves, nie aus der Container-Umgebung -- Open WebUI benutzt
  `CHUNK_SIZE`/`CHUNK_OVERLAP` fuer seine eigene Dokumentsuche

**Einrichtung** (Podman-Quadlet, Pfade anpassen; `z` wegen SELinux):

```ini
# ~/.config/containers/systemd/open-webui.container, Abschnitt [Container]
Volume=/var/home/USER/boardgame-rag-lab:/rag/code:ro,z
Volume=/var/home/USER/rag-lab/knowledge.jsonl:/rag/data/knowledge.jsonl:ro,z
```

```bash
systemctl --user daemon-reload && systemctl --user restart open-webui.service
OPENWEBUI_URL=http://localhost:8080 OPENWEBUI_KEY=sk-... python install_openwebui_pipe.py
```

**Aufruf von aussen (z.B. Home Assistant):** ueber Open WebUIs OpenAI-kompatible API
(`POST /api/chat/completions`, `model: brettspiel_rag`) mit einem optionalen Feld:

```json
{"model": "brettspiel_rag", "stream": false,
 "messages": [{"role": "user", "content": "Welche Reichweite hat der Truck Driver?"}],
 "regelfrage": {"spiel": "Food Chain Magnate", "sprache": true}}
```

- `spiel` wird unscharf gegen die Valves `SPIEL`/`SPIEL_ALIASE` zugeordnet (Gross/Klein,
  Satzzeichen, Hoerfehler wie "Food Chain Magnet"). Ohne Treffer antwortet die Pipe
  "Zu „…“ habe ich kein Regelheft", ggf. mit Vorschlag -- ohne Suche und ohne LLM-Aufruf.
- `sprache: true` ist fuer Antworten, die vorgelesen werden: keine Fundstellen-Fusszeile und auf dem Index-Weg ein
  eigener Systemprompt (`rag.SPRACH_PROMPT`): zwei bis drei Saetze (auf ausdruecklichen Wunsch bis sechs), reiner
  Fliesstext, die Seite einmal am Schluss. Suche und Quellen sind dieselben. Gemessen mit `gemma4:12b-it-qat` an 202
  beantwortbaren Fragen gegen den normalen Prompt: richtig 72 -> 69 %, falsch 10 -> 10 %, laengste Antwortzeit
  34 -> 6 s, bei ausfuehrlichen Erklaerungen typisch 10,5 -> 3,7 s. `rag.py eval` misst weiter den normalen Prompt.
- Im Sprachmodus werden ausserdem Hoerfehler abgefangen (`rag.hoerfehler`, nur deutsche Hefte): Ein Hauptwort, das in
  keinem Heft im Index vorkommt, aber genau wie ein Wort aus den Ueberschriften klingt (Koelner Phonetik), wird dadurch
  ersetzt, und die Antwort beginnt mit "Ich nehme an, du meinst Fischen." Bei mehreren Kandidaten passiert nichts.
  Gemessen an 534 Fragen: eine Ersetzung ("Fision"), keine falsche.
- Ohne das Feld (Chat in Open WebUI) aendert sich nichts.

Die Stellschrauben (`CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`, `DROP_TYPES`, `LLM_MODEL`,
`EMBED_MODEL`, `THINK`, Pfade, `OLLAMA_URL` aus Sicht des Containers) stehen als *Valves*
unter Admin → Funktionen. Die Defaults sind die oben gemessene Konfiguration:
`CHUNK_SIZE=400`, `CHUNK_OVERLAP=150`, `TOP_K=4`, `DROP_TYPES=flavor,meta`. Der passende
Vergleichslauf gegen dieselbe Datei, die der Container gemountet bekommt -- per Pfad,
**nicht per Symlink** neben `rag.py`:

```bash
KNOWLEDGE_JSONL=~/rag-lab/knowledge.jsonl GOLDEN_SET=~/rag-lab/golden_set.json \
  SOURCE=knowledge CHUNK_SIZE=400 DROP_TYPES=flavor,meta python rag.py eval
```

> **Keine Symlinks auf Live-Daten neben den Code legen.** Frueher stand hier
> `ln -s ~/rag-lab/knowledge.jsonl .`. Ein Testlauf (Mutationstreiber) hat darueber die
> Live-Wissensbasis der Pipe ueberschrieben: 79 Eintraege `flavor`, 8 Minuten keine
> Chunks. Seitdem schreibt kein Skript mehr durch einen Symlink (Abbruch mit Hinweis),
> alle Tests biegen ihre Pfade ueber `testumgebung.py` in ein Temp-Verzeichnis, und
> `test_mutationen.py` mutiert nur in einer Temp-Kopie. `test_schutz.py` prueft das.
> Beide setzen ausserdem `HOME` und `XDG_CONFIG_HOME` auf ein Temp-Verzeichnis: kein
> Test kann den echten Anthropic-Key (`~/.config/anthropic/api_key`) lesen, auch nicht
> unter einer Mutation, die den Pfad schon beim Import festhaelt.

**Viele Spiele (Index-Weg):** Valve `INDEX_PATH` setzen (z.B. `/rag/data/index.sqlite`)
und statt der Einzeldatei das ganze `data/` read-only mounten:

```ini
Volume=/var/home/USER/rag-lab/data:/rag/data:ro,z
```

Mit gegliederten Heften (Feld `abschnitte`, siehe "Gliederung") das Valve `TOP_K` auf 6 stellen, so ist es gemessen.

Den Index baut der Host (`rag.py index --alle`) mit **denselben** `CHUNK_SIZE`,
`CHUNK_OVERLAP` und `EMBED_MODEL` wie in den Valves; die Pipe liest nur und bettet nur
noch die Frage ein. Dann gilt:

- `regelfrage.spiel` wird gegen Name, Aliase (aus `spiel.json`) und `spiel_id` **aller**
  Spiele im Index zugeordnet; `SPIEL`/`SPIEL_ALIASE` gelten nicht mehr. Unbekannt ->
  "kein Regelheft" wie bisher, ohne Suche und ohne LLM. Mehrdeutig (gemeinsamer Alias,
  zwei unscharfe Treffer fast gleichauf) -> ebenfalls kein Treffer, mit Vorschlaegen.
  Bei mehr als einem Spiel trifft unscharf nur, was ungefaehr gleich lang ist
  (Laengenverhaeltnis >= 0,8): sonst wird ein kurzer Name zum Auffangbecken ("Fujian" traf
  "Fuji" genau auf der Schwelle). Vorgeschlagen wird dann nur ab Ratio 0,6 und Laenge 0,7
  (Fujian/Fuji: 0,67 -> kein Vorschlag; Foodsharing Magnet -> Food Chain Magnate bleibt).
  Mit genau einem Spiel gilt das Verhalten von ed36f99 ("Food Chain Magnate Regeln" trifft).
  Dieselbe Zuordnung (`rag.ordne_spiel`) gilt fuer `--spiel` auf der Kommandozeile.
- Ohne `regelfrage.spiel` (Chat) wird das Spiel **explizit** gewaehlt
  (`rag.spiel_im_chat`); Namen nicht markierter Spiele im Freitext werden nie erkannt, auch
  nicht in der ersten Nachricht ("Wie endet das Spiel?" ist keine Wahl des Spiels "Das
  Spiel"). Markierte Spiele (`"im_freitext": true`) zaehlen auch im Freitext, siehe unten:
  - `Spiel: X` (auch `Spiel:X`, `spiel: x`) oder `Wechsel zu X` -- optional `:<Frage>`
    dahinter (`Spiel: Azul: Wer beginnt?`, `Spiel: Azul:wer beginnt?`). `Spiel X` ohne
    Doppelpunkt ist keine Wahl ("Spiel solo", "Spiel nochmal"). X ist ein Name oder Alias,
    exakt bis auf Gross/Klein, ae/ä, ss/ß, Satzzeichen. Ohne Frage: "Ok, ab jetzt X.".
    "bitte"/"danke" hinter dem Namen stoeren nicht, auch vor dem Doppelpunkt
    (`Spiel: FCM bitte: Wer beginnt?`).
  - Gibt es X nicht ("Spiel: Azull"), antwortet die Pipe "Kein Regelheft zu „X“ im
    Index." mit Vorschlaegen und dem Hinweis auf `Spiel: …` -- nie still im alten Spiel;
    das bisherige Spiel bleibt gewaehlt, die Frage bleibt unbeantwortet.
  - Die Nachricht direkt nach unserer Rueckfrage ("Zu welchem Spiel ist die Frage?" oder
    "Kein Regelheft zu „…") ist ein Wahl-Versuch:
    (a) dort gelten zusaetzlich `X`, `fuer X`, `bei X`, `Spiel X`, `Das Spiel heisst X`,
    jeweils ggf. mit "bitte"/"danke", X exakt; (b) ein ungenauer Name mit Vorschlag
    ("Fod Chain", "Azull", "Wechsle zu Azul", "Food Chain") ergibt "Kein Regelheft zu „…“
    im Index. Meintest du X? …" -- gewaehlt wird dabei nie, die Frage bleibt gemerkt;
    (c) ohne Vorschlag ist die Nachricht eine neue Frage (auch eine Frage mit "?" oder
    mehr als 3 Woertern neben einem Namen: "Wer beginnt bei Azul?").
    (d) Beantwortet wird immer die letzte Nutzer-Nachricht vor der ersten Rueckfrage der
    Kette, ueber beliebig viele Runden -- nie eine Antwort auf eine Rueckfrage
    ("Wann verdient man Geld?" -> Rueckfrage -> "Fod Chain" -> Vorschlag -> "FCM":
    gesucht wird mit "Wann verdient man Geld?"). Nach (c) beginnt eine neue Kette; eine
    Wahl mit eigener Frage (`Spiel: X: <Frage>`) beantwortet ihre Frage.
    Als Rueckfrage zaehlt nur eine Assistant-Nachricht, die mit einem der beiden Texte
    beginnt.
  - Die Wahl gilt fuer den ganzen Chat bis zur naechsten, ohne Fenster -- gemerkt wird
    nur im Verlauf des Chats, ein neuer Chat beginnt ohne Wahl. Ein Name eines nicht
    markierten Spiels in einer Frage ("Und bei Azul?") oder seine Namensnachricht ohne
    Rueckfrage wechselt nicht -- die Fusszeile zeigt, welches Heft geantwortet hat.
  - **Spiel im Freitext, nur fuer markierte Spiele** (Spec `spiel-freitext`): Je Spiel
    `"im_freitext": true` in `spiel.json` (nur `true`/`false`, jeder andere Wert ist ein
    Fehler in `rag.py index` fuer dieses Spiel; fehlt das Feld, ist das Spiel nicht
    markiert). Wirksam nach `rag.py index` -- ohne Neu-Einbetten, der Stand bleibt
    "aktuell"; der Lauf gibt je markiertem Spiel eine Zeile `im Freitext: <Name>, <Aliase>,
    <spiel_id>` aus: alle Woerter, die im Chat wirken. Ein Alias, der ein gewoehnliches
    Wort ist ("Root", "Go"), waehlt sonst das Spiel aus jeder Frage, die ihn enthaelt.
    Eine Pipe mit einem Index ohne die Spalte (Stand davor) behandelt jedes Spiel als
    nicht markiert. In einer Frage (keine ausdrueckliche Wahl; nach einer Rueckfrage
    gelten (a) bis (d) zuerst, der Freitext wirkt nur im Fall (c)):
    - **Nur exakt** (Spec E7): Eine Wortfolge nennt ein markiertes Spiel, wenn sie Name,
      Alias oder `spiel_id` exakt trifft (wie oben: Gross/Klein, Umlaute, Akzente;
      Bindestrich und Apostroph trennen Woerter -- "Spirit-Island-Regeln",
      "Food-Chain-Magnate", "felsen saga" fuer "Felsensaga"). Im Freitext gibt es **keine
      Tippfehler-Toleranz**: Tippfehler ("Felsensage", "Bras Birmingam", "Stonesage"),
      gebeugte Formen ("Concordias", "Quacksalbern") und Zusammengeschriebenes
      ("Carcassonneregeln") nennen nichts, ebenso ein aehnlicher fremder Titel ("Stone Age"
      ist nicht "Stonesaga"). Die Nachricht laeuft dann wie ohne Markierung: im neuen Chat
      die Rueckfrage, im laufenden Chat das bisherige Spiel ohne Ansage. Der Nutzer
      korrigiert mit der richtigen Schreibweise oder `Spiel: X` -- dort (ausdrueckliche Wahl
      und Antworten auf Rueckfragen) bleibt die unscharfe Zuordnung mit Vorschlaegen wie
      oben (Spec G3).
    - **Laengster Titel gewinnt** (Spec E5): Liegt eine exakte Nennung ganz in einer
      laengeren exakten Schreibweise eines anderen Spiels im Index (markiert oder nicht),
      faellt sie weg. Brass: Birmingham markiert (Alias "Brass"), Brass: Lancashire nicht:
      "Wie viel Geld gibt es bei Brass: Lancashire?" nennt Birmingham nicht (neuer Chat:
      Rueckfrage; im Lancashire-Chat Antwort aus Lancashire). Ebenso waehlt "Wie geht
      Everdell: Pearlbrook?" die Erweiterung, wenn Grundspiel und Erweiterung markiert sind.
      Nur ganz enthaltene Titel werden verdraengt, teilweise Ueberlappung nicht.
    - **Grenze: Tippfehler im laengeren Titel** (Spec G12, A29): Verdraengen kann nur der
      exakt geschriebene laengere Titel. "Wie viel Geld gibt es bei Brass Lancashir?"
      enthaelt "Brass" exakt und waehlt das markierte Brass: Birmingham (im laufenden Chat
      mit Ansage, sichtbar an Ansage und Fusszeile). Ebenso nennt ein Titel ausserhalb des
      Index, der eine markierte Schreibweise exakt als Wortfolge enthaelt, das markierte
      Spiel (Spec G4). Deshalb **warnt `rag.py index`** (Spec E8): Steckt eine Schreibweise
      eines markierten Spiels als kuerzere Wortfolge in einer Schreibweise eines anderen
      Spiels im Index, und traegt dieses sie nicht selbst, kommt je Paar eine Zeile, z. B.

          Warnung: Brass: Birmingham (im Freitext) -- Schreibweise brass steckt in Name/Alias
          von Brass: Lancashire. Ein Tippfehler in Brass: Lancashire waehlt im Chat still Brass:
          Birmingham. Abhilfe: brass bei Brass: Birmingham entfernen (oder Brass: Birmingham
          nicht markieren) oder bei Brass: Lancashire als Alias eintragen -- dann fragt der
          Chat nach.

      (eine Zeile, hier umbrochen). Geprueft werden alle Spiele im Index, nicht nur die im
      Lauf bearbeiteten; Woerter wie im Chat ("Go" steckt nicht in "Gorilla Kings"). Die
      Warnung ist nur eine Ausgabe: kein Fehler, Exit-Code und Status unveraendert, nichts
      wird eingebettet. Abhilfe: den Alias beim markierten Spiel entfernen (bzw. das Spiel
      nicht markieren, wenn sein Name betroffen ist, etwa "Everdell" in "Everdell:
      Pearlbrook") oder die Schreibweise beim anderen Spiel als Alias eintragen -- dann
      ergibt die Nennung die Rueckfrage (gemeinsame Schreibweise, unten). Nach jedem
      Markieren `rag.py index` laufen lassen und die `Warnung:`-Zeilen lesen. Mit dem
      Katalog aus `test_chat.py` und allen 52 Spielen markiert kommen fuenf Warnungen
      (7 Wonders/7 Wonders: Duel, Brass/Brass: Lancashire, Burgund/Die Burgen von Burgund,
      Everdell/Everdell: Pearlbrook, Mars/Terraforming Mars), mit den zehn markierten der
      Spec keine.
      Zum Warntext (Spec G14): "still" stimmt nur ohne gewaehltes Spiel (dann zeigt nur die
      Fusszeile M); im laufenden Chat kommt eine Ansage. Ist die betroffene Schreibweise der
      Name von M (`everdell`), laesst sie sich bei M nicht entfernen -- dann bleibt nur, M
      nicht zu markieren oder sie bei B als Alias einzutragen.
    - **Grenze: nicht markierte Erweiterung als eigenes Spiel** (Spec G13): Ist das
      Grundspiel markiert und die Erweiterung ein eigenes, nicht markiertes Spiel im Index,
      zaehlt deren Nennung nicht. Eine Frage, die beide exakt nennt, waehlt das Grundspiel
      ohne Rueckfrage -- ohne Markierung kaeme im neuen Chat die Rueckfrage. Im Chat der
      Erweiterung wechselt dieselbe Frage mit Ansage zum Grundspiel.
      - Enthaelt keine Schreibweise der Erweiterung den Grundnamen, warnt der Indexlauf
        **nicht**. Beispiel (erfunden): "Felsensaga" markiert, "Tiefe Hoehlen" (Alias
        "Hoehlen") nicht: "Wie funktionieren Hoehlen in Felsensaga?" antwortet aus
        Felsensaga, im Chat nach "Spiel: Tiefe Hoehlen" mit Ansage ebenso.
      - Enthaelt eine Schreibweise der Erweiterung den Grundnamen ("Aeon's End: Legacy",
        Alias "Legacy"), waehlt "Wie funktioniert Legacy in Aeon's End?" ebenso das
        Grundspiel, aber der Indexlauf meldet das Paar (`aeonsend`, Warnung oben). Folgt man
        ihrer Abhilfe (Alias "Aeon's End" bei der Erweiterung), ergibt die Frage die
        Rueckfrage -- dann allerdings auch "Wie geht Aeon's End?".
      **Abhilfe in beiden Faellen:** Erweiterungen, die als eigenes Spiel im Index stehen,
      mitmarkieren -- dann ergibt die Nennung beider eine Rueckfrage, auch im Chat der
      Erweiterung, und "Wie geht Felsensaga?" waehlt weiter das Grundspiel.
    - **Gemeinsame Schreibweise** (Spec E6): Teilt ein nicht markiertes Spiel die getroffene
      Schreibweise (beide haben den Alias "Brass"), zaehlt es mit: "Wie viel Geld gibt es bei
      Brass?" ergibt die Rueckfrage "Meintest du Brass: Birmingham oder Brass:
      Lancashire?", auch im laufenden Chat (kein Wechsel, das gewaehlte Spiel bleibt). "Brass
      Birmingham" bleibt eindeutig; "Bras" ist keine Nennung (nur exakt). Soll "Brass" allein
      das markierte Spiel waehlen: den **gemeinsamen Alias beim nicht markierten Spiel
      entfernen** und neu indexieren -- dann warnt der Indexlauf (siehe oben), weil "Brass"
      in "Brass: Lancashire" steckt.
    - Genau ein markiertes Spiel genannt und noch keines gewaehlt: es wird gewaehlt, diese
      Frage wird beantwortet (das Antwortmodell bekommt ihren unveraenderten Text, gesucht
      wird ohne den Namen, siehe "Suchanfrage ohne Spielnamen"), die Fusszeile nennt das Spiel.
      Folgefragen ohne Nennung bleiben in diesem Spiel.
    - Ein **anderes** markiertes Spiel im laufenden Chat (exakt genannt): Wechsel mit
      Ansage. Die Antwort beginnt mit der Zeile
      `*Gewechselt zu <Y>, vorher <X>. Falls <X> gemeint war: „Spiel: <X>: <deine Frage>“.*`,
      dann Leerzeile, Antwort aus Y und Fusszeile Y; Y gilt fuer den restlichen Chat. Die
      Ansage ist keine Rueckfrage und geht wie die Fusszeile nicht an das LLM; der Wechsel
      ergibt sich beim Weiterschreiben aus der Nutzer-Nachricht, nicht aus der Ansage.
    - Zwei oder mehr markierte Spiele genannt ("Ist Food Chain Magnate wie Brass?"):
      Rueckfrage "Zu welchem Spiel ist die Frage? Meintest du X oder Y? …", keine Suche,
      kein LLM; das gewaehlte Spiel bleibt. Die Antwort "Brass" beantwortet nach (d) genau
      diese Frage.
    - Nur der Name eines markierten Spiels, exakt ("Brass", "Brass bitte"), ohne Rueckfrage
      davor: Wahl ohne Frage wie `Spiel: X` ("Ok, ab jetzt X."), auch im laufenden Chat.
      "Bras" allein ist keine Namensnachricht, sondern eine Frage ohne Nennung. Direkt nach
      einer Rueckfrage gelten (a)/(b) unveraendert ("Brass natuerlich" -> Vorschlag).
      Gehoert der Name auch einem nicht markierten Spiel (E6), wirkt die Nachricht wie
      `Spiel: Brass` in diesem Index: Rueckfrage mit beiden, danach "Brass: Lancashire" ->
      "Ok, ab jetzt Brass: Lancashire.".
    - Nicht im Freitext: mit `regelfrage.spiel` (das Feld gilt) und im Sprachmodus
      (`regelfrage.sprache` ohne `spiel`: ohne Fusszeile waere die Wahl unsichtbar).
    - Gemessen mit dem Katalog aus `test_chat.py` (52 Titel, zehn markiert): die exakten
      Nennungen der Spec (Liste A) treffen 18/18, Tippfehler und Beugungen (Liste B) nennen
      0/9 ein Spiel; von den 100 Fragen ohne Spielangabe waehlen nur die zwei, die ein
      markiertes Spiel exakt nennen ("Wie in Carcassonne, oder?", "Hat das was mit Codenames
      zu tun?"), ein Spiel. Das gilt fuer diesen Katalog und diese Fragen, nicht fuer jede
      Live-Markierung (siehe die Warnung oben).
    - Mit gesetztem `STANDARD_SPIEL` und ohne Wahl im Chat wechselt eine Nennung ohne
      Ansage; das neue Spiel steht nur in der Fusszeile (Spec G9).
  - Ohne Wahl: eine eindeutige Nennung eines markierten Spiels (siehe oben), sonst Valve
    `STANDARD_SPIEL`, sonst das einzige Spiel im Index, sonst die Rueckfrage "Zu welchem
    Spiel ist die Frage? Schreib zum Beispiel „Spiel: …“".
  - Laufzeit: gemessen bei 250 Spielen x 500 Nutzer-Nachrichten typisch 0,1 ms
    (max 0,1), wenn jede Nachricht eine Wahl mit Frage ist typisch 3,5 ms (max 3,6),
    wenn jede Nachricht eine Antwort auf eine Rueckfrage ist (Vorschlagssuche) typisch
    133 ms (max 137). Mit markierten Spielen (Erkennung im Freitext je Nachricht, 25-Wort-
    Saetze, gleich lange synthetische Titel, `TestLaufzeitMitMarkierung`): 250 Spiele,
    10 markiert, 50 Nutzer-Nachrichten typisch 1,9 ms (max 2,0 ms); 250 Spiele,
    20 markiert, 251 Nutzer-Nachrichten typisch 9,9 ms (max 10,3 ms) -- Budget der Spec
    50 bzw. 100 ms. Auf demselben Rechner misst `.specify/specs/spiel-freitext/vorabmessung.py`
    den exakten Prototyp der Spec (nur die Erkennung, ohne den Rest von `spiel_im_chat`)
    mit 4,2 bzw. 20,8 ms (max; er probiert jede Wortfolge, die Umsetzung bricht nach der
    Laenge der laengsten Schreibweise ab). Gemessen ist nur `spiel_im_chat`: Bei einem
    Wechsel mit Ansage wertet die Pipe den Verlauf ein zweites Mal aus (`chat_wechsel`),
    das verdoppelt dann die Zeit (Spec G10). Die Warnpruefung im Indexlauf laeuft einmal je
    `rag.py index` (250 Spiele, 20 markiert: typisch 4,7 ms, max 5,1 ms).
- **Suchanfrage ohne Spielnamen** (Spec `suchanfrage-ohne-name`): Gesucht wird nicht mit dem
  Namen des Spiels, dessen Regelheft ohnehin durchsucht wird -- er zieht sonst Seiten nach
  oben, auf denen vor allem der Name steht. `rag.suchanfrage(frage, verlauf, spiel, wb)` nimmt
  aus der Frage jede Nennung des **gewaehlten, markierten** Spiels (dieselbe Regel wie die
  Spielwahl, `chat_nennungen`: exakt, laengster Titel, gemeinsame Schreibweise), samt einer
  Praeposition direkt davor (`in`, `im`, `bei`, `beim`, `fuer`, `zu`, `zum`, `von`, `vom`,
  `aus`), einem Bindestrich an der Naht, einem Apostroph-s danach und haengenden Trennern:
  „Wie verdiene ich Geld in Food Chain Magnate?“ sucht mit „Wie verdiene ich Geld?“.
  Sonst bleibt der Satz, wie er ist (kein Stoppwort faellt weg). Das Antwortmodell, der
  Entscheidungsschritt und die Fusszeile bekommen die Frage unveraendert.
  - Nicht entfernt wird: der Name eines anderen Spiels, ein Tippfehler oder eine Beugung
    („Concordias“), ein nicht markiertes Spiel. Bleibt nach dem Entfernen kein Wort uebrig
    („Spiel: Concordia: Concordia“), wird mit dem unveraenderten Text gesucht. Ohne
    Markierung (`"im_freitext"`) ist die Suchanfrage byte-gleich zur Frage.
  - Leitet der Teilsatz um den Namen nur ein (`Es geht um Azul. Wie wird aufgebaut?`), faellt er ganz weg:
    gesucht wird `Wie wird aufgebaut?`. Mit dem Rest `Es geht um.` verlor die Suche messbar Treffer.
  - Bekannte Grenze (G7): Bei konstruierten Resten bleiben Klammern oder Anfuehrungszeichen
    leer stehen ("Wie endet es (Concordia)?" -> "Wie endet es ( )?"), und bei Komposita faellt
    die Praeposition davor mit weg ("Was zaehlt im Concordia-Endspiel?" -> "Was zaehlt
    Endspiel?"). Bereinigt wird nur an der Stelle der Nennung, jedes andere Zeichen bleibt.
  - Gilt im Chat fuer jedes gewaehlte Spiel (Freitext, Verlauf, `Spiel: X`, `STANDARD_SPIEL`,
    einziges Spiel), im Eval (`rag.py eval`, `messung/lauf.py`: das Spiel des Golden Sets,
    Woerterbuch samt Markierung aus dem Index -- nach dem Markieren `rag.py index` laufen
    lassen) und in `messung/retrieval.py`. Ebenso fuer `regelfrage.spiel` (Home Assistant) und im
    Sprachmodus. `cmd_eval` ohne Index ist unveraendert.
  - Schnittstelle: `rag.SCHNITTSTELLE` und `MIN_SCHNITTSTELLE` der Pipe sind 14. Beim
    Ausrollen zuerst den Clone mit `rag.py` aktualisieren, dann die Pipe neu installieren.
  - Laufzeit (`test_suchanfrage.py`, 250 Spiele, 20 markiert, 25-Wort-Satz mit Nennung,
    5 Laeufe, drei Durchlaeufe, der langsamste zaehlt): ein Aufruf typisch 0,06 ms (max
    0,08 ms, Budget 1 ms), 500 Aufrufe typisch 28,2 ms (max 28,9 ms, Budget 150 ms).
- Die Fusszeile nennt auf dem Index-Weg das Spiel:
  `Quelle: Food Chain Magnate, Seite 11 -- Abgerufen: S. 11 (0.912)`. Nicht im Sprachmodus;
  der alte Weg (ohne `INDEX_PATH`) behaelt seine Fusszeile und ist fuer `regelfrage.spiel`
  gleich zu ed36f99 bis auf die Reihenfolge innerhalb exakter Gleichstaende
  (`test_pipe_alt.py`: 806 Werte von `regelfrage.spiel` und 600 Verlaeufe mit Fusszeilen,
  Fehlerzeilen, Listen, System-Nachrichten, task, sprache -- Soll aus ed36f99 mit stabiler
  Sortierung, `pipe_referenz.py --erzeuge`). Bricht die Antwort mitten im Stream ab, nennt
  die Fusszeile trotzdem das Spiel: `Quelle: Azul -- Antwort unvollstaendig: <Fehler>`;
  faellt schon die Suche aus (Embedding-Server), steht unter der Fehlermeldung
  `Quelle: Azul -- keine Antwort`.
- Passt das `rag.py` im Mount nicht zur Pipe (zu alte `SCHNITTSTELLE`, fehlende Funktion)
  oder fehlt `RAG_DIR`, erscheint eine klare Meldung statt eines AttributeError; der alte
  Weg sagt "kein Regelheft" auch ohne `rag.py`. Liegt neben dem read-only Index ein
  unvollstaendiges `-journal` (abgebrochener `rag.py index`), nennt die Meldung den
  Handlungsschritt (`python rag.py index --alle` auf dem Host) statt
  "attempt to write a readonly database".
- Passen die Valves nicht zu einem Stand im Index oder hat sich eine `knowledge.jsonl`, eine
  Buchdatei oder eine `ergaenzung.jsonl` (auch neu abgelegt oder entfernt, auch die eines Buchs)
  seit dem letzten `rag.py index` geaendert, erscheint das als Fehlertext mit dem
  passenden `rag.py index`-Befehl -- keine stille Antwort aus altem Material.
- `HYBRID` gibt es als Valve (Default aus), nie aus der Container-Umgebung.
- **Kontextfenster** (Valve `NUM_CTX`, Default 0 = Vorgabe von Ollama): Ollama nimmt ohne Angabe oft 4096 Token.
  Ein Chat mit gut 20 Fragen fuellt das; der Antwort bleiben dann nur wenige Woerter, sie bricht mitten im Satz ab
  (gemessen 2026-12-26: 4038 Token Eingabe, 57 fuer die Antwort). Mit `NUM_CTX` (z. B. 16384) geht das Fenster an
  Ollama, und die Pipe laesst bei sehr langen Chats die aeltesten Wortwechsel weg, sodass etwa 2000 Token fuer die
  Antwort bleiben. Bricht Ollama trotzdem ab, steht ein Hinweis unter der Antwort, auch ohne `NUM_CTX`.
- **Mitschrift** (Valve `MITSCHRIFT`, Default aus, nur Index-Weg): Die Pipe haengt je Antwort eine
  JSON-Zeile an `MITSCHRIFT_DIR/JJJJ-MM-TT.jsonl` an (Tag in UTC): Eingabe, Vorfragen, Spiel, Suchanfrage,
  Treffer mit Score und Text, Antwort, Zeiten, Konfiguration, dazu Rueckfragen, Fehler und Abbrueche.
  Daraus lassen sich echte Fragen fuer die Messung gewinnen.
  - **Datenschutz:** Nutzername, Chat-ID und Anhaenge stehen nicht darin; was jemand in die Frage schreibt,
    schon. Wer das System mitbenutzt, sollte davon wissen. Ordner und Dateien sind nur fuer den Besitzer
    lesbar. Einen Chat in Open WebUI zu loeschen, loescht seine Zeilen in der Mitschrift nicht. Die Treffer
    enthalten Regeltext: die Dateien gehoeren nicht in ein oeffentliches Repo.
  - **Frist:** Tagesdateien, die aelter als `MITSCHRIFT_TAGE` (90) sind, loescht die Pipe bei der ersten
    Frage eines Tages, auch wenn die Mitschrift wieder aus ist. Ohne Fragen wird nicht geloescht.
  - Ein Schreibfehler stoert die Antwort nicht; im Container-Log steht dann nur die Fehlerart.
  - Der Default-Ordner `/app/backend/data/rag-mitschrift` liegt im Datenvolume von Open WebUI.
- `PROMPT_VERSION` gibt es als Valve (Default `v1`); es gilt auf dem alten wie auf dem Index-Weg und
  schlaegt eine `PROMPT_VERSION` aus der Container-Umgebung. Der Sprachmodus aendert daran nichts.
- `ENTSCHEIDUNG` gibt es als Valve (Default aus); es gilt auf beiden Wegen und schlaegt eine
  `ENTSCHEIDUNG` aus der Container-Umgebung. Optionswahl mit `LLM_MODEL`/`OLLAMA_URL` der Valves,
  ohne den Chat-Verlauf (so wurde gemessen). Bei C streamt kein LLM, die Pipe gibt den festen Text
  aus; bei B folgt der Hinweis der Antwort. Die Fusszeile bleibt im Chat wie bisher dahinter. Im
  Sprachmodus ohne Markdown und ohne "S.": `In den gefundenen Stellen steht dazu nichts. Naechste
  Fundstellen: Seite 14 und Seite 12.` bzw. `Hinweis: nur teilweise belegt, pruef Seite 14 und
  Seite 12.` Der B-Hinweis faellt wie die Fusszeile aus dem Verlauf. Scheitert die Optionswahl
  (z.B. kein `logprobs`), erscheint das als Fehlertext ohne LLM-Antwort.

`knowledge.jsonl` ist als einzelne Datei gemountet. Ein Bind-Mount haengt an der Inode:
wird die Datei auf dem Host per Rename ersetzt (`mv`, rsync ohne `--inplace`), sieht der
Container weiter die alte. Die Ingest-Skripte schreiben an Ort und Stelle und sind nicht
betroffen; nach einem Rename-Ersatz `systemctl --user restart open-webui.service`.

## Was man dabei lernt

- Die groessten Fehler sind nicht die falschen Antworten, sondern die *ueberzeugend*
  falschen. Ein sauberer Grounding-Prompt und kleine Haeppchen bringen das Modell
  dazu, lieber "keine Angabe" zu sagen als zu raten.
- "Mehr" (mehr Haeppchen, groesseres Kandidatenfeld) macht es oft schlechter.
- Der Beobachtungspunkt darf nicht an derselben Konfiguration haengen, die er bewachen soll.
  Genau das war hier eine Zeit lang der Fall: `DROP_TYPES` verkleinerte den Nenner der
  Retrieval-Quote, ohne dass ein Retrieval besser wurde.
- Der groesste Hebel sitzt ganz vorne, beim Einlesen -- und die richtige Methode
  haengt vom Inhaltstyp ab: **Fliesstext -> rohe Extraktion reicht, echte Tabellen
  -> Docling + Verbalisierung, Grafiken -> Vision.**
- Miss die richtige Sache: ohne ein Golden Set, das alle Inhaltstypen abdeckt,
  zieht man leicht den falschen Schluss.
