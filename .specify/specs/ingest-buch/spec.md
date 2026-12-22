# Spec: Heft direkt als Buch einlesen, auch als Doppelseiten (auto_ingest + classify)

- **Spec-ID:** ingest-buch
- **Kontext-Kürzel:** INGB
- **Tier:** T3 (vorläufig, siehe Abschnitt „Tier“)
- **Status:** Fassung 2 (2026-12-22), nicht abgenommen. Fünf offene Produktentscheidungen O1, O2,
  O3, O5, O6 (Abschnitt „Offene Entscheidungen“); die Anforderungen sind in der **engsten Lesart**
  geschrieben, jede betroffene Stelle trägt den Verweis „(hängt an On)“.
  - Fassung 3 arbeitet Runde 2 ein: Die Abnahme misst zusätzlich alle drei Bücher über den
    Buch-Weg (Smoke 4 und 6, A18); `classify.py <spiel_id>` im Mehr-Bücher-Bestand ist als
    Ausnahme von REQ-INGB-13 benannt, auch mit liegen gebliebener `knowledge.jsonl` (A19);
    Abhängigkeit von A6/F3 von O2 sichtbar gemacht.
  - Fassung 2 arbeitet Runde 1 des Spec-Kritikers ein (`spec-kritik.json`): REQ-INGB-12 schreibt
    jetzt die Wirkung fest, die alle drei Varianten des Issues gemeinsam haben (flavor/meta des
    Buchs sind wie live keine Kandidaten); der Mechanismus ist O3 mit genau den drei Varianten des
    Issues. O1 um „neuen Bestand anlegen“ erweitert, O2 um den Schalter `faltung`, neue O6
    (Seitenzuordnung ohne gedruckte Seitenzahlen), O5 mit Folge für die Abnahme. Das frühere O4
    (Abbruch bei abweichender Seitenzahl) ist jetzt Annahme A16, weil das Issue „laut statt still“
    verlangt. REQ-INGB-6 präzisiert „ohne Lage“ (A17). Abnahme: Grundspiel-Buchdatei aus der
    Live-Kopie, Toleranz entscheidet das Review (A18).
  - Fassung 1: Entwurf der Station `specify`.
- **Grundlage:**
  - Issue #8 „auto_ingest: Heft direkt als Buch einlesen, auch als Doppelseiten“ (Anlass, Ziel,
    fünf offene Punkte, Abnahme).
  - Spec 1 `mehrbuch-bestand` (in main): Buchdeklaration (REQ-MB-1), Buchdatei, Ersetzen nur eines
    Buchs (REQ-MB-8), gedruckte Seite und `seite_pdf` (REQ-MB-22), `DROP_TYPES` nur für
    Altbestände (REQ-MB-30).
  - Spec 4 `ergaenzung-mehrbuch` (in main): Annahme A8 und Folge-Issue F1/F2 (Doppelseiten,
    Übernahme eines Altbestands als Buch), Grenze G2.
  - Code-Stand main `bdc308f`: `auto_ingest.py` schreibt nur `data/<spiel_id>/knowledge.jsonl`
    und `spiel.json` (Altbestand, `ziel()` `auto_ingest.py:75`, `bereite_spiel_vor` `:98`);
    `classify.py` taggt nur diese Datei (`ziel()` `classify.py:130`); `einlesen.py` ist der
    Buch-Weg ohne LLM und rechnet Seitenzahlen aus der Buchdeklaration (`_seitenzahlen`,
    `einlesen.py:423`); `rag.py` verlangt in jeder Buchdatei `spiel_id` und `buch_id` je Eintrag
    (`rag.py:1466–1473`) und nimmt `seite`/`seite_pdf` je Eintrag (`buch_stuecke`, `rag.py:1438`).
  - Realer Anlass, nur als Verweis (Inhalte privat, nie im Repo): Stonesaga, seit 2026-12-22 live
    ein Mehr-Bücher-Bestand aus Grundspiel und zwei Erweiterungsheften, je mit Ergänzung. Privates
    Daten-Repo `boardgame-rules-rag-daten/errata-v1/buecher/README.md`. Das Grundspiel hat
    108 quadratische Seiten; die Erweiterungshefte liegen als Druckbögen vor (1473 × 735 pt, eine
    PDF-Seite trägt zwei Heftseiten, die erste PDF-Seite ist Rückseite + Titel, also Heftseiten
    [letzte, 1], [2, 3], …). Keines der PDFs hat gedruckte Seitenzahlen, Lesezeichen oder
    Seitenlabels. Heute per Wegwerfskript gelöst: Bögen halbiert und umsortiert, `buch_id`
    ergänzt, `spiel_id` umgeschrieben, `spiel` entfernt, die als flavor/meta klassifizierten
    Einträge (21 von 365) beim Umbau verworfen.

## User Story

Als Betreiber des lokalen Regel-RAG möchte ich ein Regelheft mit der LLM-/Vision-Strecke
(`auto_ingest.py`, danach `classify.py`) **direkt als Buch eines Mehr-Bücher-Bestands** einlesen,
auch wenn das PDF als **Doppelseiten** (Druckbögen) vorliegt, **damit** ich beim nächsten Spiel mit
Erweiterungsheften keine Wegwerfskripte mehr brauche, jede Fundstelle die gedruckte Heftseite
nennt, eine falsche oder fehlende Seitenzuordnung **laut abbricht statt still durchzurutschen**,
und der bisherige Weg für Altbestände unverändert bleibt.

**Der Anwendungsfall steckt nur in den Daten, nie im Code oder in Tests** (wie REQ-MB-17,
REQ-ERGMB-14).

## Begriffe

| Begriff | Bedeutung |
|---|---|
| **Buch-Weg** | Aufruf von `auto_ingest.py` mit `--buch-id`; Ziel ist die Buchdatei. |
| **Altbestand-Weg** | Aufruf von `auto_ingest.py` mit `--spiel`/`--spiel-id`, ohne `--buch-id` (heute). |
| **Einzeldatei-Weg** | Aufruf ohne `--spiel`/`--spiel-id` (`knowledge.jsonl` neben dem Skript, heute). |
| **Buchdatei** | `data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl` (Spec 1). |
| **Buchdeklaration** | Der Eintrag des Buchs in `spiel.json` unter `buecher` (REQ-MB-1). |
| **PDF-Seite** | Physische Seite der Quell-PDF, 1-basiert (Docling `page_no`). Wird als `seite_pdf` gespeichert. |
| **Heftseite / gedruckte Seite** | Seite in der Zählung des gedruckten Hefts (REQ-MB-22). Wird als `seite` gespeichert und ist die Fundstelle. |
| **Doppelseite** | PDF-Seite, die zwei Heftseiten nebeneinander trägt (linke und rechte **Hälfte**). |
| **Seitenfolge** | Ausdrückliche Liste in der Buchdeklaration, die je PDF-Seite die Heftseite(n) nennt (REQ-INGB-5). |
| **Querformat** | PDF-Seite mit Breite ≥ 1,2 × Höhe (A12). |
| **Einheit** | Was die Strecke als eine Seite behandelt: eine ganze PDF-Seite oder eine Hälfte einer Doppelseite. |

## Akzeptanzkriterien

### A. Aufruf, Ziel, Schutz

- **REQ-INGB-1** — *When, Einlesen als Buch*
  Wenn der Betreiber `auto_ingest.py [<pdf>] --spiel-id <spiel_id> --buch-id <buch_id>
  [--ueberschreiben]` aufruft und der Bestand das Buch deklariert, dann schreibt die Strecke die
  Buchdatei `data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl` (Verzeichnis wird bei Bedarf
  angelegt). Jeder Eintrag trägt `id` (1 … n in Dateifolge), `seite` (Heftseite nach REQ-INGB-4
  bzw. -5, `null` ohne arabische Seitenzahl), `seite_pdf` (PDF-Seite der Quell-PDF), `route`,
  `text`, `spiel` (Name des Bestands), `spiel_id` und `buch_id`; Einträge aus einer Hälfte einer
  Doppelseite zusätzlich `haelfte` (`"links"` oder `"rechts"`, ohne Wirkung im Index).
  Verbalisierungs- und Vision-Prompt nutzen die `sprache` **des Buchs** aus der Buchdeklaration.
  Ohne `<pdf>` gilt `pdfs/<quelle>` des Buchs (wie `einlesen.py`). Die Routen je Einheit
  (Tabelle → Verbalisierung, Fließtext roh, Fragmentseite → Vision plus Tabellen) sind dieselben
  wie auf dem Altbestand-Weg.
  *Detektor:* synthetischer Bestand `testwelt` mit Büchern `alpha-buch` (Sprache `de`) und
  `beta-buch` (Sprache `en`), Docling-, Verbalisierungs- und Vision-Attrappe (wie
  `TestAutoIngest` in `test_spiele.py`), synthetisches PDF aus leeren Seiten (pypdf) im
  Temp-Verzeichnis. Einlesen von `beta-buch` → Buchdatei existiert, jeder Eintrag hat die
  genannten Felder mit `spiel_id == "testwelt"` und `buch_id == "beta-buch"`; die
  Verbalisierungs-Attrappe bekam `sprache == "en"`, der Vision-Prompt enthält „Antworte auf
  Englisch“. Danach meldet `rag.py index testwelt` (Embedding-Attrappe) `beta-buch: neu (<n>
  Haeppchen)` mit n ≥ Zahl der Einträge, ohne `KonfigFehler`, und `lade_spiel` liefert Häppchen mit
  `buch_id == "beta-buch"` und den Seiten aus der Buchdatei.
  *Mutationsprobe:* `buch_id` nicht geschrieben → Index-Test rot (`KonfigFehler` aus
  `rag.py:1471`); Sprache des Bestands statt des Buchs → Sprach-Test rot.

- **REQ-INGB-2** — *If/Then, Vorbedingungen vor jeder teuren Arbeit* (hängt an O1)
  Wenn auf dem Buch-Weg eine der folgenden Bedingungen gilt, dann bricht `auto_ingest.py` mit
  `KonfigFehler` (Ausgabe `ABBRUCH: …`, Exit ≠ 0) ab, **bevor** Docling, Verbalisierung oder
  Vision aufgerufen werden, schreibt nichts und lässt `spiel.json` byte-gleich:
  1. der Bestand existiert nicht (kein `spiel.json`);
  2. der Bestand ist ein Altbestand (`spiel.json` ohne `buecher`); die Meldung sagt, dass der
     Buch-Weg einen Mehr-Bücher-Bestand braucht und die Umstellung von Hand geschieht (O5);
  3. `--buch-id` ist kein Slug oder ist in `spiel.json` nicht deklariert (Meldung nennt die
     deklarierten `buch_id`s);
  4. die Buchdeklaration verletzt `rag.pruefe_buecher` (REQ-MB-10);
  5. `seitenzahlen` fehlt in der Buchdeklaration oder hat eine unbekannte `quelle` (erlaubt:
     `labels`, `versatz`, `seitenfolge`);
  6. zusammen mit `--buch-id` werden `--spiel`, `--sprache` oder `--aliase` angegeben (sie würden
     `spiel.json` ändern; auf dem Buch-Weg kommt alles aus der Deklaration);
  7. die Quell-PDF fehlt;
  8. `--buch-id` ohne `--spiel-id`.
  *Detektor:* je Fall ein synthetischer Aufbau; Docling-Attrappe zählt Aufrufe → 0; keine
  Buchdatei entstanden; Hash von `spiel.json` vorher = nachher; Meldung enthält das jeweils
  genannte Stichwort (Fall 3: die deklarierten `buch_id`s).
  *Mutationsprobe:* Prüfung „Altbestand“ entfernt → Fall-2-Test rot; Prüfung Fall 6 entfernt →
  `spiel.json`-Hash-Test rot.

- **REQ-INGB-3** — *If/Then, vorhandenes Buch und Nachbarn*
  Wenn die Buchdatei schon existiert und `--ueberschreiben` fehlt, dann bricht der Lauf vor
  Docling mit `KonfigFehler` ab (Meldung nennt `--ueberschreiben`), die Datei bleibt byte-gleich.
  Mit `--ueberschreiben` wird **nur** diese Buchdatei ersetzt. In jedem Fall bleiben byte-gleich:
  die Buchdateien der anderen Bücher, die Buch-Ergänzung `buecher/<buch_id>/ergaenzung.jsonl`
  dieses Buchs, `spiel.json` und eine liegen gebliebene `data/<spiel_id>/knowledge.jsonl`. Bricht
  ein Lauf nach dem Start ab (Docling, Ollama, eine Prüfung nach REQ-INGB-7 oder -9), bleibt eine
  vorhandene Buchdatei byte-gleich und es entsteht keine halbe.
  *Detektor:* Bestand mit `alpha-buch` und `beta-buch` (beide eingelesen, `beta-buch` mit
  Ergänzung), Hashes aller Dateien unter `data/testwelt/`; Lauf auf `beta-buch` ohne
  `--ueberschreiben` → Abbruch, alle Hashes gleich; mit `--ueberschreiben` → nur der Hash der
  Buchdatei von `beta-buch` ändert sich; danach bettet `rag.py index` (Embedding-Zähler wie
  `test_mehrbuch.py`) nur Häppchen von `beta-buch` ein (REQ-MB-8). Vision-Attrappe wirft auf der
  zweiten Einheit → Buchdatei byte-gleich zum Stand davor.

### B. Seitenzuordnung

- **REQ-INGB-4** — *Contract, Einzelseiten: dieselbe Seitenrechnung wie `einlesen.py`*
  Wenn die Buchdeklaration `seitenzahlen` mit `quelle` `labels` oder `versatz` nennt, dann gilt
  jede PDF-Seite als eine Einheit; `seite` ist die gedruckte Seite nach REQ-MB-22 und
  `seite_pdf` die PDF-Seite. Gerechnet wird mit **derselben Funktion** wie in `einlesen.py`
  (`_seitenzahlen`, einschließlich `kontrollpunkte`), es gibt keine zweite Rechnung. Widerspricht
  ein Kontrollpunkt, bricht der Lauf vor Docling ab. Eine PDF-Seite ohne arabische Seitenzahl
  (z. B. römisches Label) ergibt `seite: null`; ihre Fundstelle lautet „PDF-S. n“ (`rag.fundstelle`).
  *Detektor:* synthetisches PDF mit 4 Seiten, `versatz: 2` → Einträge der PDF-Seite 3 tragen
  `seite == 1`, `seite_pdf == 3`; PDF-Seiten 1 und 2 tragen `seite: null`, nach `index` nennt
  `fundstelle` „PDF-S. 1“. Dasselbe PDF mit Seitenlabels `i, ii, 1, 2` (pypdf) und `quelle:
  labels` → gleiches Ergebnis. `versatz: 0` mit Kontrollpunkt `{"3": 2}` → `KonfigFehler`,
  Docling-Zähler 0.
  *Mutationsprobe:* `seite` = PDF-Seite statt gedruckter Seite → Versatz-Test rot; Kontrollpunkte
  übergangen → Kontrollpunkt-Test rot.

- **REQ-INGB-5** — *Contract, Doppelseiten nach ausdrücklicher Seitenfolge* (hängt an O2)
  Die Buchdeklaration kann `"seitenzahlen": {"quelle": "seitenfolge", "seitenfolge": [...]}`
  nennen. Die Liste hat **je PDF-Seite einen Eintrag**, in PDF-Reihenfolge; jeder Eintrag ist eine
  Liste mit **einem** Wert (die PDF-Seite ist eine Einheit) oder **zwei** Werten (Doppelseite:
  linke, rechte Hälfte). Ein Wert ist eine Heftseite (ganze Zahl ≥ 1) oder `null` (Einheit wird
  nicht eingelesen, etwa eine leere Hälfte). Beispiel für ein achtseitiges Heft, dessen erste
  PDF-Seite Rückseite und Titel trägt: `[[8, 1], [2, 3], [4, 5], [6, 7]]`.
  Wirkung: Jede Hälfte ist eine eigene Einheit mit eigener Routenwahl (`FRAGMENT_THRESHOLD` zählt
  je Hälfte). Ihre Einträge tragen `seite` = der deklarierte Wert, `seite_pdf` = die PDF-Seite des
  Bogens und `haelfte`. Die Buchdatei steht in **Heftreihenfolge**: Einheiten aufsteigend nach
  `seite`, innerhalb einer Einheit in Extraktionsfolge; `id` wird danach fortlaufend vergeben.
  `kontrollpunkte` sind bei `seitenfolge` nicht erlaubt (die Liste ist selbst die Zuordnung;
  Abbruch nach REQ-INGB-7).
  *Detektor:* synthetisches PDF mit 2 Querformat-Seiten (je 1000 × 500 pt) und `seitenfolge
  [[4, 1], [2, 3]]`; Docling-Attrappe liefert auf PDF-Seite 1 je ein Text-Element links
  („Marke-L1“) und rechts („Marke-R1“), auf Seite 2 ebenso → Buchdatei in der Folge Heftseite 1
  (Marke-R1), 2 (Marke-L2), 3 (Marke-R2), 4 (Marke-L1), mit `seite_pdf` 1, 2, 2, 1, `haelfte`
  rechts, links, rechts, links und `id` 1 … 4. Eintrag `null` für die linke Hälfte von Seite 1 →
  kein Eintrag mit Marke-L1. Eine Hälfte mit mehr als `FRAGMENT_THRESHOLD` Elementen geht über
  Vision, die andere Hälfte derselben PDF-Seite nicht.
  *Mutationsprobe:* Hälften vertauscht → Folge-Test rot; Ausgabe in PDF-Reihenfolge statt
  Heftreihenfolge → Folge-Test rot; Schwelle über die ganze PDF-Seite gezählt → Vision-Test rot.

- **REQ-INGB-6** — *Contract, Inhalt gehört zu genau einer Hälfte*
  Auf einer Doppelseite gehört jedes Element der Extraktion (Text, Tabelle) zu **genau einer**
  Hälfte, bestimmt durch den waagerechten Mittelpunkt seiner Lage auf der PDF-Seite (links der
  Seitenmitte → links, sonst rechts); kein Text erscheint in Einträgen beider Hälften und keiner
  geht verloren. Ein Element, das einer Doppelseite zugeordnet ist (`prov` mit `page_no`), aber
  keine Lage (`bbox`) hat, bricht den Lauf mit `KonfigFehler` ab (PDF-Seite und Elementtext-Anfang
  genannt). Elemente ganz ohne `prov` werden wie heute übersprungen (A17). Vision bekommt für eine Hälfte nur den Bildausschnitt dieser Hälfte
  (linke bzw. rechte Hälfte der Seite, volle Höhe), nie die ganze Doppelseite.
  *Detektor:* Docling-Attrappe mit Lagen (`docling_attrappe.py`): Element mit Mittelpunkt bei
  x = 0,49 × Breite → links, bei x = 0,51 × Breite → rechts, ein Element, das über die Mitte
  reicht (x 0,4–0,7) → rechts; Menge aller Texte in der Buchdatei = Menge der Elementtexte,
  keiner doppelt. Element mit `prov` auf einer Doppelseite, aber ohne `bbox` → `KonfigFehler`;
  Element ganz ohne `prov` → übersprungen, kein Abbruch (wie heute). Vision-Attrappe protokolliert
  Seite und Ausschnitt: für die rechte Hälfte (500, 0, 1000, 500) bei einer Seite 1000 × 500 pt.
  Liegt `pymupdf` in der Testumgebung vor, prüft ein zusätzlicher Test das gerenderte Bild: Breite
  = halbe Seitenbreite bei gleicher DPI.
  *Mutationsprobe:* Zuordnung nach linker Kante statt Mittelpunkt → Mitte-Test rot; Vision mit
  ganzer Seite → Ausschnitt-Test rot.

- **REQ-INGB-7** — *If/Then, Seitenfolge passt nicht zum PDF*
  Wenn bei `quelle: seitenfolge` eine der folgenden Bedingungen gilt, dann bricht der Lauf
  **vor** Docling mit `KonfigFehler` ab, die Meldung nennt die betroffene PDF-Seite (bzw. die
  doppelte Heftseite und beide Fundorte), nichts wird geschrieben:
  1. die Liste hat nicht genau so viele Einträge wie das PDF Seiten (Meldung nennt beide Zahlen);
  2. ein Eintrag ist keine Liste oder hat weniger als 1 oder mehr als 2 Werte;
  3. ein Wert ist weder `null` noch eine ganze Zahl ≥ 1 (Wahrheitswerte zählen nicht als Zahl);
  4. eine Heftseite kommt mehrfach vor;
  5. ein Eintrag mit zwei Werten gehört zu einer PDF-Seite, die nicht im Querformat ist;
  6. alle Werte sind `null`;
  7. `kontrollpunkte` ist gesetzt.

  Lücken in den Heftseiten (z. B. 1–4 und 6–8 deklariert) sind **kein** Abbruch; die Ausgabe
  nennt sie (REQ-INGB-10).
  *Detektor:* je Fall eine synthetische Deklaration auf dem PDF aus REQ-INGB-5 bzw. einem PDF mit
  einer Hochformat-Seite (500 × 1000 pt) für Fall 5 → `KonfigFehler` mit PDF-Seite bzw. beiden
  Zahlen, Docling-Zähler 0, keine Buchdatei. Gegenprobe `[[5, 1], [2, 3]]` → kein Abbruch,
  die Ausgabe nennt die fehlende Heftseite 4 als Lücke.
  *Mutationsprobe:* Längenprüfung entfernt → Fall-1-Test rot; Duplikatprüfung entfernt →
  Fall-4-Test rot.

- **REQ-INGB-8** — *If/Then, Querformat ohne Seitenfolge fällt auf* (hängt an O2; mit O2 B
  zusätzlich `faltung: einzelseiten` als Ausweg für echte Querformat-Einzelseiten)
  Wenn `seitenzahlen.quelle` `labels` oder `versatz` ist und mindestens eine PDF-Seite im
  Querformat liegt, dann bricht der Lauf vor Docling mit `KonfigFehler` ab. Die Meldung nennt die
  erste solche PDF-Seite mit Breite und Höhe in pt, die Zahl der Querformat-Seiten und den Hinweis,
  bei Doppelseiten eine `seitenfolge` zu deklarieren bzw. bei echten Querformat-Einzelseiten eine
  `seitenfolge` mit je einem Wert. Eine automatische Annahme der Heftreihenfolge gibt es nicht.
  *Detektor:* PDF mit Seiten 500 × 500 und 1000 × 500 pt, `versatz: 0` → `KonfigFehler` mit „2“,
  „1000“ und „seitenfolge“, Docling-Zähler 0. Gegenprobe: quadratisches PDF (500 × 500 und
  590 × 500 pt, Verhältnis < 1,2) mit `versatz: 0` → läuft durch.
  *Mutationsprobe:* Prüfung entfernt → Test rot; Schwelle auf Breite > Höhe → Gegenprobe rot.

- **REQ-INGB-9** — *If/Then, Prüfung gegen gedruckte Seitenzahlen, wo es welche gibt*
  Wenn auf einer Einheit ein Element mit der Layout-Klasse `page_header` oder `page_footer`
  steht, dessen Text (ohne Rand-Leerraum) nur aus arabischen Ziffern besteht, dann gilt die Zahl
  als gedruckte Seitenzahl dieser Einheit. Hat eine Einheit solche Zahlen und ist **keine**
  davon gleich ihrer zugeordneten Heftseite, dann bricht der Lauf mit `KonfigFehler` ab, bevor
  etwas geschrieben wird; die Meldung nennt PDF-Seite, Hälfte (falls Doppelseite), zugeordnete und
  gefundene Seitenzahl. Das gilt für alle drei Quellen (`labels`, `versatz`, `seitenfolge`).
  Einheiten ohne solche Zahl gelten als „ungeprüft“ (kein Fehler). Abschaltbar je Buch mit
  `"seitenzahlen": {…, "gedruckte_pruefen": false}` (A10). Abbruch statt Warnung folgt aus dem
  Ziel des Issues (A16). Der Text der Einträge ändert sich
  durch die Prüfung nicht.
  *Detektor:* Doppelseiten-Aufbau aus REQ-INGB-5 mit `page_footer`-Element „3“ auf der rechten
  Hälfte von PDF-Seite 2 → läuft durch, Ausgabe „bestätigt“; dasselbe Element mit Text „5“ →
  `KonfigFehler` mit „PDF-Seite 2“, „rechts“, „3“ und „5“, keine Buchdatei; mit
  `gedruckte_pruefen: false` → läuft durch, Ausgabe „ungeprüft“, der Fußzeilentext „5“ steht
  unverändert im Eintrag der Heftseite 3. Ein `text`-Element (nicht Kopf/Fuß) „5“ → kein Abbruch. Einzelseiten mit
  `versatz: 2`: `page_footer` „1“ auf PDF-Seite 3 → bestätigt, „7“ → Abbruch.
  *Mutationsprobe:* Vergleich entfernt → Abbruch-Test rot; Prüfung auf alle Elementklassen
  ausgeweitet → `text`-Gegenprobe rot.

- **REQ-INGB-10** — *Contract, sichtbare Zuordnung in der Ausgabe* (hängt an O6)
  Die Konsolenausgabe des Buch-Wegs nennt je Einheit in Heftreihenfolge eine Zeile mit
  PDF-Seite, Hälfte (falls Doppelseite), Heftseite (oder „ohne Seitenzahl“), Prüfstatus nach
  REQ-INGB-9 (`bestätigt` oder `ungeprüft`) und Route; am Ende eine Zusammenfassung mit Zahl der
  Einheiten, bestätigt/ungeprüft, Lücken der Heftseiten und Zahl der Einträge, und den Pfad der
  Buchdatei. So sieht der Betreiber eine falsche Reihenfolge, die keine gedruckte Seitenzahl
  verrät. In der engsten Lesart (O6 A) ist das die einzige Wirkung: Ein Lauf, in dem keine
  Einheit bestätigt ist, endet mit Exit 0. O6 B oder C würden hier einen Abbruch bzw. Exit ≠ 0
  ergänzen.
  *Detektor:* Lauf aus REQ-INGB-5 mit `redirect_stdout`: vier Einheitenzeilen in der Folge der
  Heftseiten 1, 2, 3, 4, jede mit ihrer PDF-Seite und Hälfte; Zusammenfassung „4 Einheiten,
  0 bestätigt, 4 ungeprüft“ (bzw. mit Fußzeilen-Element 1 bestätigt); Lückenfall aus REQ-INGB-7
  nennt „4“.

### C. Klassifikation und Typen im Buch

- **REQ-INGB-11** — *When, `classify.py` für ein Buch* (Zahl der Einträge hängt an O3)
  Wenn der Betreiber `classify.py <spiel_id> <buch_id>` aufruft, dann taggt die Strecke die
  Buchdatei dieses Buchs genau wie heute die Wissensbasis eines Altbestands (`typ`,
  `typ_antwort`, gleiche Auswertung); alle übrigen Felder jedes Eintrags bleiben unverändert,
  die Reihenfolge auch. Die Zahl der Einträge bleibt gleich, außer bei O3 A: dann entfallen genau
  die als `flavor`/`meta` eingestuften (REQ-INGB-12). Andere Buchdateien, Buch-Ergänzungen, `spiel.json` und
  eine liegen gebliebene `data/<spiel_id>/knowledge.jsonl` bleiben byte-gleich. Ist die Buchdatei
  ein Symlink, wird nicht geschrieben (`rag.pruefe_schreibziel`, wie heute). Ist das Buch nicht
  deklariert, der Bestand ein Altbestand oder die Buchdatei nicht vorhanden, bricht der Aufruf ab,
  **bevor** das Modell gerufen wird, mit einer Meldung, die den Grund nennt. `classify.py
  <spiel_id>` für einen Altbestand und `classify.py` ohne Argument verhalten sich wie heute
  (REQ-INGB-13). Für einen **Mehr-Bücher-Bestand** ohne `<buch_id>` bricht der Aufruf vor jedem
  Modellaufruf ab und nennt die deklarierten `buch_id`s, und zwar **auch dann, wenn** eine liegen
  gebliebene `data/<spiel_id>/knowledge.jsonl` existiert (heute würde sie getaggt; A19). Ohne
  diese Datei ersetzt die neue Meldung die heutige „knowledge.jsonl fehlt“.
  *Detektor:* Klassifikations-Attrappe (`classify.classify` ersetzt, liefert für jeden Text
  `regel`); Buchdatei von `beta-buch` mit Feldern aus REQ-INGB-1 → danach je Eintrag `typ` und
  `typ_antwort` gesetzt, alle anderen Felder gleich (Vergleich je Eintrag ohne diese zwei
  Schlüssel); Hashes aller anderen Dateien unter `data/testwelt/` gleich. Fehlerfälle: Attrappe
  zählt 0 Aufrufe. Symlink-Fall: Ziel byte-gleich, Abbruch. Mehr-Bücher-Bestand mit liegen
  gebliebener `knowledge.jsonl`, Aufruf `classify.py testwelt` → Abbruch mit „alpha-buch“ und
  „beta-buch“, Attrappe 0 Aufrufe, `knowledge.jsonl` byte-gleich.
  *Mutationsprobe:* Pfad auf `knowledge_pfad(spiel_id)` statt Buchdatei → Test rot; Felder beim
  Zurückschreiben verworfen → Feldvergleich rot.

- **REQ-INGB-12** — *If/Then, flavor/meta im Buch wie im heutigen Live-Stand* (Mechanismus hängt an O3)
  Wenn `classify.py` Einträge einer mit `auto_ingest.py` eingelesenen Buchdatei als `flavor` oder
  `meta` einstuft, dann sind diese Einträge unter der Live-Konfiguration (`DROP_TYPES=flavor,meta`)
  nach `rag.py index` **keine Kandidaten** der Suche (weder Vektorsuche noch BM25 noch
  Reranker-Feld), wie heute im Altbestand und wie nach dem Wegwerfskript live. Einträge mit `typ`
  `regel` bleiben Kandidaten. Ihre Entscheidung bleibt nachvollziehbar: `typ_antwort` des Modells
  ist für jeden ausgeschlossenen Eintrag in der Konsolenausgabe von `classify.py` sichtbar (heute
  schon so). Bücher ohne `typ` (aus `einlesen.py`) verhalten sich wie heute nach REQ-MB-30: kein
  Abbruch wegen fehlender Typen, kein Häppchen fällt weg. Wie der Ausschluss geschieht (Einträge
  beim Klassifizieren aus der Buchdatei entfernen, `DROP_TYPES` im Mehr-Bücher-Bestand wirken
  lassen oder Filter je Buchdeklaration), entscheidet O3.
  *Detektor:* Buchdatei von `beta-buch` mit drei Einträgen, Klassifikations-Attrappe stuft einen als
  `flavor`, einen als `meta`, einen als `regel` ein; danach (mit `DROP_TYPES=flavor,meta` und, bei
  O3 C, der Filterangabe in der Deklaration von `beta-buch`) `rag.py index` → `lade_spiel`
  liefert für `beta-buch` nur Häppchen des `regel`-Eintrags; eine BM25-Suche (`HYBRID=1`) nach
  einem Wort, das nur im flavor-Text vorkommt, findet kein Häppchen von `beta-buch`. Gegenprobe:
  Buch `alpha-buch` ohne `typ`-Felder im selben Bestand → Häppchenzahl gleich der mit
  `DROP_TYPES=""`, kein `KonfigFehler`.
  *Mutationsprobe:* Ausschluss abgeschaltet → `lade_spiel`-Test rot; Ausschluss auch für Bücher
  ohne `typ` als Fehler → Gegenprobe rot.

### D. Rückwärtskompatibilität und Architektur

- **REQ-INGB-13** — *If/Then, Altbestand- und Einzeldatei-Weg unverändert*
  Wenn `auto_ingest.py` ohne `--buch-id` oder `classify.py` ohne `<buch_id>` läuft, dann sind
  geschriebene Dateien (`knowledge.jsonl`, `spiel.json`), Konsolenausgabe, Abbrüche und
  Modellaufrufe **gleich zum Stand main `bdc308f`**, auch bei PDF-Seiten im Querformat (kein
  Abbruch nach REQ-INGB-8, keine Prüfung nach REQ-INGB-9 auf diesen Wegen). **Einzige
  Ausnahme:** `classify.py <spiel_id>`, wenn `spiel.json` dieses Bestands `buecher` deklariert;
  dafür gilt REQ-INGB-11 (Abbruch mit den `buch_id`s, A19). Für Altbestände und den
  Einzeldatei-Weg gilt die Gleichheit ohne Ausnahme. Alle bestehenden
  Tests (insbesondere `TestAutoIngest` in `test_spiele.py`, `test_classify.py`,
  `test_ingest_seite.py`) und `test_mutationen.py` bleiben ohne Änderung ihrer Sollwerte grün;
  die Mutationen S1, S2, S13 (auto_ingest) und M12 (classify) werden weiter gefangen. Erlaubt ist
  nur, Suchmuster von Mutationen nachzuziehen, deren Zielzeile diese Spec verschiebt, ohne die
  Erwartung zu ändern; der Commit nennt jede einzeln. `regression_referenz.json`,
  `pipe_referenz.json` und `pipe_verlauf_referenz.json` bleiben unverändert.
  *Detektor:* bestehende Suite unverändert grün; Diff der drei Referenzdateien leer. Neuer
  Bytevergleich: ein fester Attrappen-Lauf (drei PDF-Seiten, davon eine im Querformat mit einer
  Tabelle und eine Fragmentseite) auf dem Altbestand-Weg und auf dem Einzeldatei-Weg erzeugt
  `knowledge.jsonl`, `spiel.json` und Konsolenausgabe, die byte-gleich zu im Test festgehaltenen
  Werten sind; diese Werte werden einmal mit dem Code von `bdc308f` erzeugt (Commit nennt das).
  *Mutationsprobe:* Querformat-Prüfung auch auf dem Altbestand-Weg → Bytevergleich rot.

- **REQ-INGB-14** — *Architektur, Daten statt Code, Tests ohne Dienste*
  Heftgröße, Seitenfolge, Spiel- und Buchnamen des Anwendungsfalls kommen weder im Code noch in
  Tests vor; alles Buchspezifische steht in der Buchdeklaration. Tests brauchen weder Docling noch
  Ollama noch Netz (Attrappen wie in `test_spiele.py` und `docling_attrappe.py`), PDFs werden
  synthetisch mit pypdf im Temp-Verzeichnis erzeugt (leere Seiten in vorgegebener Größe,
  Seitenlabels); kein Test liest oder schreibt echte Daten, Dateien aus einem Daten-Repo oder aus
  `~/Downloads`, oder einen Clone mit Verweisen auf Live-Daten (`testumgebung.py` zuerst). Begriffe
  des Anwendungsfalls (Spielname, Heft- und Kartennamen, Errata-Inhalte) erscheinen in keinem
  Testdatum.
  *Detektor:* alle Wirkungstests laufen mit `testwelt`, `alpha-buch`/`beta-buch` und
  Fassungen `alpha`/`beta`; Umbenennen aller Bezeichner in den Testdaten ändert kein Ergebnis.
  Die Suite läuft in einer Umgebung ohne `docling` und ohne erreichbares Ollama
  (`OLLAMA_URL=http://127.0.0.1:9` gesetzt) grün. Herkunft der Testdaten prüft das Review des
  End-PR.

## Offene Entscheidungen

Fünf Produktentscheidungen; die Anforderungen folgen jeweils der **engsten Lesart** (Option A).
Der Spec-Kritiker legt sie dem Menschen vor. (O4 aus Fassung 1 ist keine Entscheidung mehr,
siehe A16; die Nummern der übrigen bleiben stabil.)

- **O1 Buchdeklaration und Bestand: wer legt sie an?** (REQ-INGB-2, -3)
  - **A (engste Lesart, Empfehlung):** Bestand und Buchdeklaration stehen vorher von Hand in
    `spiel.json` (wie bei `einlesen.py`); `auto_ingest.py` liest und prüft sie nur und schreibt
    `spiel.json` nie. Folge: je Buch ein JSON-Block (Titel, Fassung, Sprache, Quelle, Inhaltsart,
    Seitenzahlen), bei einem neuen Spiel zusätzlich Name und Aliase. Dafür eine Quelle der
    Wahrheit, die im Review sichtbar ist. Ob ein JSON-Block noch „keine Handarbeit“ im Sinne des
    Issues ist, ist genau die Frage: Die Handarbeit des Anlasses war Datenumbau (Bögen schneiden,
    Felder umschreiben), nicht das Deklarieren.
  - **B:** `auto_ingest.py` ergänzt eine fehlende Buchdeklaration in einem **vorhandenen**
    Mehr-Bücher-Bestand aus Optionen (`--titel`, `--fassung`, `--inhaltsart`, Sprache und
    Seitenzuordnung wie in O2); eine vorhandene wird nur geprüft. Folge: kein JSON für weitere
    Bücher, aber ein zweiter Ort, an dem Deklarationen entstehen.
  - **C:** wie B, und zusätzlich legt `auto_ingest.py` einen **neuen** Mehr-Bücher-Bestand an,
    wenn `spiel.json` fehlt (`--spiel NAME --aliase …`). Folge: ein neues Spiel mit Erweiterung
    ganz ohne JSON; ein Altbestand wird weiterhin nicht umgestellt (O5).
  - Vorhandenes Buch: in allen Optionen nur mit `--ueberschreiben` (A1).
- **O2 Doppelseiten: wie wird die Seitenzuordnung angegeben?** (REQ-INGB-5, -7, -8)
  - **A (engste Lesart):** nur die ausdrückliche `seitenfolge`-Liste. Querformat ohne Liste bricht
    ab (REQ-INGB-8), auch echte Querformat-Einzelseiten brauchen eine Liste mit je einem Wert.
    Folge: bei 4 Bögen eine kurze Zeile, jede Zuordnung steht wörtlich im Review.
  - **B (Empfehlung):** Schalter in der Deklaration `"faltung": "umschlag-vorn" | "fortlaufend" |
    "einzelseiten"` (umschlag-vorn: erster Bogen [letzte, 1], dann [2, 3] …; fortlaufend: [1, 2],
    [3, 4] …; einzelseiten: jede PDF-Seite eine Heftseite, auch im Querformat); die Liste bleibt
    als Ausweg für alles andere. Querformat ohne Schalter und ohne Liste bricht weiter ab. Folge:
    der Regelfall ist ein Wort, die Ausgabe (REQ-INGB-10) zeigt die errechnete Zuordnung; eine
    falsch gewählte Faltung ist so sichtbar wie eine falsche Liste.
  - **C:** automatische Erkennung über das Seitenverhältnis mit angenommener Standardfaltung
    (umschlag-vorn), Liste oder Schalter überschreiben. Folge: kein Handgriff, aber bei Heften ohne
    gedruckte Seitenzahlen (der Anlass) rutscht eine andere Faltung still durch.
- **O3 flavor/meta im Buch: wie wird ausgeschlossen?** (REQ-INGB-12; die drei Varianten des
  Issues, alle halten die Suche wie heute live)
  - **A (engste Lesart: keine Änderung an `rag.py`):** Beim Klassifizieren eines **Buchs**
    entfernt `classify.py` flavor/meta-Einträge aus der Buchdatei (wie das Wegwerfskript); die
    entfernten Einträge stehen mit `typ_antwort` in der Konsolenausgabe. Folge: Daten passen zur
    Suche, aber eine Fehl-Einstufung ist nur durch Neu-Einlesen (LLM-Lauf) rückgängig zu machen,
    und `classify.py` verhält sich für Bücher anders als für Altbestände.
  - **B:** `DROP_TYPES` wirkt auch im Mehr-Bücher-Bestand (in `retrieve`/`lade_spiel`, REQ-MB-30
    ändert sich). Folge: eine Stellschraube für alle Bestände; Bücher aus `einlesen.py` haben kein
    `typ`, die Prüfung „`DROP_TYPES` ohne classify-Lauf“ braucht dort eine Ausnahme je Buch, sonst
    bricht die Pipe mit dem Live-Default ab.
  - **C (Empfehlung):** je Buch in der Deklaration, z. B. `"typ_filter": ["flavor", "meta"]`;
    `rag.py index` lässt diese Typen für dieses Buch aus, der Buch-Fingerprint hängt daran. Folge:
    Daten bleiben vollständig, Fehl-Einstufungen sind per Deklaration rückholbar, `einlesen.py`-
    Bücher unberührt; kostet eine Änderung in `rag.py` (Konfliktrisiko mit Spec 2, A9).
- **O5 Übernahme eines Altbestands als Buch** (REQ-INGB-2 Fall 2)
  - **A (engste Lesart, Empfehlung):** draußen (Folge-Issue F1); Neu-Einlesen als Buch ist der Weg,
    `spiel.json` stellt der Betreiber von Hand um. Folge für Nutzer: ein LLM-Lauf je Grundheft
    (beim Anlass 108 Seiten); die neue Buchdatei ist nicht byte-gleich zur gemessenen
    Wissensbasis (G6), die Antworten können sich also nach dem Umstieg ändern. Folge für die
    Abnahme: Damit sie nicht zwei Änderungsquellen mischt, misst sie mit der Grundspiel-Buchdatei
    aus der Live-Kopie (A18, Smoke 6).
  - **B:** eigenes Kommando (z. B. `rag.py als-buch <spiel_id> <buch_id>`), das die vorhandene
    `knowledge.jsonl` mit `buch_id` als Buchdatei übernimmt, ohne Inhalte zu ändern. Folge:
    gemessene Wissensbasen bleiben bitgleich, eine weitere Schreibstelle unter `data/`.
- **O6 Seitenzuordnung ohne gedruckte Seitenzahlen: wie laut?** (REQ-INGB-10, G1)
  - **A (engste Lesart):** nur die Ausgabe nach REQ-INGB-10; ein Lauf ohne eine einzige bestätigte
    Einheit endet mit Exit 0. Folge: Genau beim Anlass ist eine falsche, aber gültige Zuordnung nur
    eine Konsolenzeile.
  - **B (Empfehlung):** Ist auf einem Buch mit Doppelseiten (bzw. mit O2 B: mit Faltung) keine
    Einheit bestätigt, bricht der Lauf ab, es sei denn die Deklaration nennt einen Beleg
    (`"zuordnung_beleg": "<Freitext>"`, z. B. „Verlags-FAQ nennt S. 4“ oder „Aufbau geprüft“). Folge:
    ein Satz je Heft, der im Review steht und die Prüfung bewusst macht.
  - **C:** Buchdatei wird geschrieben, der Lauf endet aber mit Exit ≠ 0 und einer Warnung. Folge:
    Skripte, die auf Exit 0 bauen, halten an; die Daten liegen trotzdem schon da.

## Annahmen

- **A1 Vorhandenes Buch nur mit `--ueberschreiben`:** wie heute auf dem Altbestand-Weg
  (`auto_ingest.py:93`) und in `einlesen.py` (REQ-MB-8); wirkt nur auf das genannte Buch.
  Kein Entscheidungspunkt, weil alle Wege es so halten.
- **A2 `seite`/`seite_pdf` (offener Punkt 4 des Issues):** `seite` = Heftseite (REQ-MB-22),
  `seite_pdf` = PDF-Seite der **Quell-PDF**, auch für beide Hälften eines Bogens (dieselbe
  `seite_pdf`). Grund: `seite_pdf` ist die physische Seite der deklarierten `quelle`; eine
  erfundene „Halbseiten-Nummer“ gäbe es in keiner Datei. Die Fundstelle „PDF-S. n“ (nur ohne
  Heftseite) nennt bei einem Bogen also beide Hälften gemeinsam (G3).
- **A3 Zuordnung über die Lage statt Teilen der PDF:** Docling läuft einmal über die Quell-PDF,
  jedes Element geht nach seinem waagerechten Mittelpunkt in eine Hälfte (REQ-INGB-6); Vision
  bekommt einen Bildausschnitt. Grund: Ein beschnittenes PDF (MediaBox/CropBox) entfernt den
  Text der anderen Hälfte nicht aus dem Inhaltsstrom, Textextraktion kann ihn trotzdem liefern;
  der Bildausschnitt ist dagegen echt geteilt. Keine Zwischendatei unter `data/` oder `pdfs/`.
- **A4 Docling-Lesereihenfolge je Hälfte:** Innerhalb einer Hälfte bleibt die Extraktionsfolge
  von Docling über die ganze Doppelseite erhalten (gefiltert auf die Hälfte). Ob Docling auf
  Bögen die Spalten der beiden Hälften sauber trennt, zeigt erst der Smoke (Schritt 3).
- **A5 Heftreihenfolge in der Buchdatei:** Einträge aufsteigend nach Heftseite (REQ-INGB-5), wie
  das Wegwerfskript. Grund: Reihenfolge der Häppchen im Index folgt der Datei (Gleichstände in
  der Rangfolge entscheidet die Position, `rag.rangfolge`); Heftreihenfolge ist die lesbare.
- **A6 Seitenfolge in der Buchdeklaration unter `seitenzahlen`:** als dritte `quelle` neben
  `labels` und `versatz`, weil sie dieselbe Frage beantwortet (welche gedruckte Seite). Ein
  eigenes Format „Faltung“ als Abkürzung ist Folge-Issue F3. **Hängt an O2:** Mit O2 B wird
  `faltung` Teil dieser Spec (Schlüssel neben `seitenfolge`, mit eigener REQ und den Prüfungen
  aus REQ-INGB-7/-8), und F3 entfällt; mit O2 C kommt die Erkennung hinzu.
- **A7 `einlesen.py` bleibt unverändert:** `auto_ingest.py` ruft `einlesen._seitenzahlen` nur auf.
  `einlesen.py` kennt `seitenfolge` nicht und bricht dort mit seiner heutigen Meldung „quelle …
  unbekannt (labels oder versatz)“ ab (G4). Grund: Konfliktrisiko mit Spec 2 (A9) und keine
  zweite Seitenrechnung für `labels`/`versatz`.
- **A8 `seitenzahlen` Pflicht auch auf dem auto_ingest-Buch-Weg:** wie in `einlesen.py`. Ein
  Heft ohne gedruckte Seitenzahlen, dessen PDF-Seite = Heftseite ist, deklariert `versatz: 0`.
- **A9 Konfliktrisiko mit Spec 2:** Der ungemergte Branch `devloop/einlese-qualitaet` ändert
  `einlesen.py` (u. a. `lies_buch_ein`, `zeilen_aus_docling`, `lies_pdf_ein`, nicht
  `_seitenzahlen`) und in `rag.py` `aktualisiere_spiel`, `buch_stuecke`, `_buch_deklaration` und
  `_aktualisiere_buecher`. Diese Spec ändert in der engsten Lesart weder `einlesen.py` noch
  `rag.py`; Konflikte entstehen erst mit O3 B/C (dann in `rag.py`) oder O5 B. Wer später mergt,
  löst bewusst auf, die Tests beider Specs müssen danach grün sein. Der Branch wird von dieser
  Spec nicht angefasst.
- **A10 Abschaltbare Seitenzahl-Prüfung:** Schlüssel `gedruckte_pruefen` (Standard `true`) in
  `seitenzahlen`; einziger Ausweg bei einem Fehlalarm nach REQ-INGB-9 (A16).
- **A11 Querformat-Schwelle 1,2:** Ein Bogen aus zwei Hochformatseiten hat mindestens das
  Verhältnis 1,29 (US Letter), aus A-Formaten 1,41, aus quadratischen 2,0; eine quadratische
  Einzelseite mit Rundungsabweichung (z. B. 595,3 × 595,2) bleibt darunter.
- **A12 Kopf- und Fußelemente bleiben im Text:** wie heute auf dem Altbestand-Weg; die Prüfung
  nach REQ-INGB-9 liest sie nur. Eine Rand-Bereinigung wie in `einlesen.py` (REQ-MB-28) ist
  nicht verlangt.
- **A13 `spiel` je Eintrag:** wird wie in `einlesen.py` geschrieben (Name des Bestands), ohne
  Wirkung im Index. Das Wegwerfskript hat es entfernt; nötig war das nicht.
- **A14 Vision-Prompt nennt den Bestandsnamen:** `rag.vision_prompt(<name aus spiel.json>,
  <sprache des Buchs>)`, nicht den Buchtitel; der Prompt soll nur das Spiel erkennen lassen.
- **A15 Fehler mitten im Lauf:** Die Buchdatei wird erst nach Abschluss aller Einheiten und
  Prüfungen geschrieben (heute ebenso, `auto_ingest.py:163`); ein Abbruch vorher hinterlässt nichts.
- **A16 Abweichende gedruckte Seitenzahl bricht ab (früher O4):** Das Issue verlangt, dass eine
  falsche Seitenzuordnung „laut auffallen statt still durchrutschen“ soll; eine gefundene
  Seitenzahl, die der Zuordnung widerspricht, ist genau dieser Fall. Eine bloße Warnung wäre
  „still“ im Sinne des Issues. Fehlalarme (Kapitelnummer im Fuß) fängt `gedruckte_pruefen: false`
  je Buch (A10).
- **A17 „Ohne Lage“ (REQ-INGB-6):** heißt `prov` mit `page_no`, aber ohne `bbox`. Elemente ganz
  ohne `prov` überspringt `auto_ingest.py` schon heute (`auto_ingest.py:113–115`), sie gehören zu
  keiner Seite; daran ändert sich nichts. Docling liefert für Seitenelemente immer eine `bbox`,
  der Abbruch ist ein Schutz gegen eine geänderte Docling-Ausgabe, kein Regelfall.
- **A18 Abnahme mit zwei Messreihen:** Die Abnahme des Issues („Stonesaga noch einmal über die
  neue Strecke … Golden 22 … je 2 Läufe“) misst **alle drei Bücher über den Buch-Weg** (Reihe
  „vollständig“, Kopie B aus Smoke 4). Zusätzlich misst eine Reihe „isoliert“ (Kopie A) mit der
  Grundspiel-Buchdatei aus der Live-Kopie und nur den neu eingelesenen Heften, damit Unterschiede
  der Heft-Strecke vom nicht deterministischen Neu-Einlesen des Grundspiels (G6) zu trennen sind.
  Beide Reihen gehen in den PR-Body. Eine Toleranz legt die Spec nicht fest: Der Smoke berichtet
  die Zahlen je Lauf neben dem Live-Stand, die Abnahme entscheidet der Mensch am End-PR.
- **A19 `classify.py <spiel_id>` im Mehr-Bücher-Bestand bricht ab:** Eine liegen gebliebene
  `data/<spiel_id>/knowledge.jsonl` hat im Mehr-Bücher-Bestand keine Wirkung (REQ-ERGMB-16, der
  Index liest sie nicht). Sie zu taggen kostet einen LLM-Lauf über die ganze Datei und erweckt den
  Eindruck, die Suche ändere sich. Der Abbruch mit den `buch_id`s zeigt den richtigen Aufruf. Das
  ist die einzige Verhaltensänderung auf einem Weg ohne `<buch_id>` (REQ-INGB-13); sie betrifft nur
  Bestände, die `buecher` deklarieren, die es vor Spec 1 nicht gab.

## Abgrenzung (nicht in dieser Spec)

- Übernahme eines vorhandenen Altbestands als Buch ohne Neu-Einlesen (O5 A, F1).
- Umstellung von `spiel.json` vom Altbestand auf `buecher` (bleibt Handarbeit, O1 A).
- `einlesen.py` (Docling-Layout ohne LLM) für Doppelseiten (G4, F2).
- Inhalt und Seitenbezug der Buch-Ergänzungen (Spec 4); ändert sich die Heftseitenzählung durch
  Neu-Einlesen, prüft der Betreiber die Ergänzung von Hand.
- Retrieval-Verbesserungen, Golden-Set-Pflege, Ausrollen auf Drachenhort.
- Issue #5 (`messung/lauf.py --daten` schreibt in den Live-Index).
- `ingest.py` und `vision_ingest.py` (bleiben Altbestand-/Einzeldatei-Wege).

## Bekannte Grenzen

- **G1** Ohne gedruckte Seitenzahlen (der Anlass) kann keine Prüfung eine falsche, aber
  strukturell gültige `seitenfolge` erkennen (etwa vertauschte Bögen). Sichtbar ist sie nur in der
  Ausgabe nach REQ-INGB-10 und im Review der Deklaration.
- **G2** Ein Element, das über die Bogenmitte reicht (Überschrift oder Grafik über beide
  Heftseiten), landet ganz in einer Hälfte (Mittelpunkt-Regel); sein Text trägt dann nur deren
  Heftseite.
- **G3** Ohne Heftseite (`seite: null`) nennt die Fundstelle „PDF-S. n“; bei einem Bogen meint
  das beide Hälften.
- **G4** `einlesen.py` lehnt `quelle: seitenfolge` ab; ein Buch mit Doppelseiten lässt sich nur
  über `auto_ingest.py` einlesen.
- **G5** Die Prüfung nach REQ-INGB-9 hängt daran, dass Docling Seitenzahlen als `page_header`/
  `page_footer` klassifiziert; als `text` erkannte Seitenzahlen bleiben ungeprüft.
- **G6** Verbalisierung und Vision sind nicht deterministisch: Ein Neu-Einlesen desselben Hefts
  ergibt nicht byte-gleiche Einträge der Routen `table` und `vision`; nur `text-roh` ist bei
  gleicher Docling-Version stabil.
- **G7** Mit O3 A sind flavor/meta-Einträge nach dem Klassifizieren aus der Buchdatei
  verschwunden; eine Fehl-Einstufung ist nur durch Neu-Einlesen zurückzuholen.

## Folge-Issues

- **F1** Übernahme eines Altbestands als Buch ohne Neu-Einlesen (O5 B), samt Umstellung des
  Golden Sets auf `buch_id` (Spec 4 F2).
- **F2** `seitenfolge` auch in `einlesen.py` (nach dem Merge von Spec 2).
- **F3** Abkürzung für Standardfaltungen in der Deklaration (z. B. `"faltung": "umschlag-vorn"`),
  falls Doppelseiten-Hefte häufig werden. Entfällt bei O2 B (dann Teil dieser Spec, A6).

## Berührte Pfade

- `auto_ingest.py`: Buch-Weg (`--buch-id`), Vorbedingungen, Seitenzuordnung (`labels`/`versatz`
  über `einlesen._seitenzahlen`, `seitenfolge`), Hälften-Zuordnung nach Lage, Vision-Ausschnitt
  (`vision()`), Prüfung gedruckter Seitenzahlen, Ausgabe; Altbestand- und Einzeldatei-Weg
  unverändert
- `classify.py`: `ziel()` für `<spiel_id> <buch_id>`, Meldung für Mehr-Bücher-Bestand ohne
  `<buch_id>`
- `test_ingest_buch.py`: neue Wirkungstests (Attrappen, synthetische PDFs, Temp-Verzeichnisse)
- `test_mutationen.py`: neue Mutationen zu REQ-INGB-1 bis -13; nachgezogene Suchmuster nach
  REQ-INGB-13
- `README.md`: Abschnitt „Mehrere Buecher in einem Bestand“ (auto_ingest als zweiter Buch-Weg,
  `seitenfolge`, `gedruckte_pruefen`) und „Ingestion nach Inhaltstyp“ (`classify.py <spiel_id>
  <buch_id>`)
- `.specify/specs/ingest-buch/spec.md`: diese Spec
- nur bei O3 B oder C zusätzlich `rag.py` (B: `lade_spiel`/`_lade_buecher`, `pruefe_typ_feld`;
  C: `_aktualisiere_buecher`, `_buch_deklaration`, `buch_fingerprint`) und `test_mehrbuch.py`
  (bei B mit geänderten Sollwerten zu REQ-MB-30); nur bei O5 B zusätzlich `rag.py` (neues
  Kommando); bei O1 B/C zusätzlich Schreiben von `spiel.json` über `rag.lege_spiel_an`

Kein Pfad trifft die Sicherheits-Globs (`**/auth/**`, `**/security/**`, `**/payment/**`).

## Smoke

**Wer ruft den geänderten Pfad auf** (nachgesehen in main `bdc308f`):
- Nur der Betreiber über die Kommandozeile in der Ingest-venv: `auto_ingest.py` `__main__`
  (`auto_ingest.py:171`) → `main` (`:102`) → `ziel` (`:75`); Vision `vision()` (`:65–72`),
  Fragmentschwelle `:135`, Schreiben `:163`. `classify.py` `__main__` (`classify.py:173`) →
  `main` (`:144`) → `ziel` (`:130`), Schreibschutz `:156`. Keine Oberfläche, kein MCP, kein
  anderer Dienst ruft diese Skripte; die Pipe liest nur den Index.
- Private Skripte im Daten-Repo rufen den Altbestand-Weg (`errata-v1/de/de-einlesen.sh:8`
  `auto_ingest.py … --spiel … --spiel-id … --sprache de`, `:11` `classify.py stonesaga`); sie
  müssen nach REQ-INGB-13 unverändert laufen.
- Nachgelagert liest `rag.py index` die Buchdatei: `cmd_index` (`rag.py:2479`) →
  `aktualisiere_index` (`:1626`) → `aktualisiere_spiel` (`:1341`) → `_aktualisiere_buecher`
  (`:1451`, Prüfung `spiel_id`/`buch_id` `:1466–1473`) → `buch_stuecke` (`:1412`, `seite`/
  `seite_pdf` `:1438`); Fundstelle `fundstelle` (`:1975`, „PDF-S.“ `:1981`).

**Mess-Fallen (verbindlich):** Messläufe auf Datenkopien **nur über `DATA_DIR` und `INDEX_PATH`**
der Kopie, nie `messung/lauf.py --daten` (Issue #5; das private `errata-v1/lauf.sh` nutzt
`--daten` und ist dafür nicht zu verwenden). Dateien **nie per `mv` aus `/tmp` nach `data/`**
(SELinux-Kontext auf Drachenhort), sondern kopieren (`cp`) bzw. direkt im Zielverzeichnis
erzeugen. Kein Test und kein Smoke im Live-Clone oder in einem Clone mit Symlinks auf Live-Daten.

**Abnahme lokal bzw. auf Drachenhort in einer Datenkopie** (Konfiguration wie live:
`CHUNK_SIZE=400 CHUNK_OVERLAP=150 DROP_TYPES=flavor,meta LLM_MODEL=gemma3:12b-it-qat TOP_K=4`,
Einlese-Modelle wie beim Live-Einlesen am 2026-12-22). Ausgangspunkt: Kopie von
`data/stonesaga/` mit `spiel.json` (drei Bücher) und den drei Buch-Ergänzungen; die Buchdateien
der **beiden Hefte** werden gelöscht und neu erzeugt, die Grundspiel-Buchdatei bleibt die aus der
Live-Kopie (A18). Die flavor/meta-Regel nach der Entscheidung zu O3 einstellen (bei O3 C die
Filterangabe in allen drei Buchdeklarationen). Deklaration: Grundspiel `seitenzahlen:
{"quelle": "versatz", "versatz": 0}`; die beiden Hefte je `seitenfolge` nach
`errata-v1/buecher/README.md` (8 bzw. 4 Heftseiten, erster Bogen Rückseite + Titel).

1. **Vorbedingungen (Gegenfälle):** `auto_ingest.py <heft.pdf> --spiel-id stonesaga --buch-id
   <heft>` mit `versatz: 0` statt `seitenfolge` → Abbruch nach REQ-INGB-8 mit Seitengröße
   1473 × 735; mit einer `seitenfolge` mit einem Eintrag zu wenig → Abbruch mit beiden Zahlen;
   mit `--sprache de` → Abbruch Fall 6; Buch-ID nicht deklariert → Abbruch mit Liste. Jeweils
   kein Modellaufruf (keine Ollama-Anfrage im Log), `spiel.json` unverändert.
2. **Hefte einlesen:** beide Hefte über den Buch-Weg, dann `classify.py stonesaga <heft>`. Die
   Ausgabe zeigt 8 bzw. 4 Einheiten in Heftreihenfolge mit PDF-Seite und Hälfte, alle
   „ungeprüft“ (keine gedruckten Zahlen), keine Lücke.
3. **Seitenzuordnung gegen den Live-Stand:** Für jede Heftseite gleichen die Texte der Route
   `text-roh` denen der Live-Buchdatei derselben Heftseite (G6: `table`/`vision` nur nach
   Augenschein). Kein Text der linken Hälfte eines Bogens steht in Einträgen der rechten (Probe:
   je Bogen ein markanter Satz je Hälfte). Abweichung → Befund für das Review.
4. **Grundspiel über den Buch-Weg (Kopie B):** zweite Kopie wie Kopie A (Schritte 1–3), darin
   zusätzlich die Grundspiel-Buchdatei gelöscht und über den Buch-Weg mit `versatz: 0` neu
   eingelesen, dann `classify.py stonesaga <grundspiel>`. Zahl der Einheiten 108, `seite` =
   `seite_pdf` für jeden Eintrag, Zahl der Einträge und der ausgeschlossenen flavor/meta-Einträge
   neben den Live-Zahlen. (O5 A: Neu-Einlesen ist der Weg; dauert einen LLM-Lauf.)
5. **Index (Kopie A und B):** `DATA_DIR=<kopie>/data INDEX_PATH=<kopie>/data/index.sqlite python rag.py index
   stonesaga` → drei Buchzeilen „neu“ mit je `ergaenzung: <n> Haeppchen` (n wie live: 107, 7, 1).
   Ein zweiter Lauf meldet „aktuell“.
6. **Messung (Abnahme aus dem Issue, A18):** Golden 22 (`GOLDEN_DATEI=golden_set_buecher.json`),
   je 2 Läufe über `messung/lauf.py <ausgabe> stonesaga` mit `DATA_DIR`/`INDEX_PATH` der
   jeweiligen Kopie, Haiku-Urteil wie live, für **beide Reihen**: „vollständig“ (Kopie B, alle drei
   Bücher über den Buch-Weg) und „isoliert“ (Kopie A, Grundspiel aus der Live-Kopie). Bericht je Lauf neben dem Live-Stand (alte Fragen 1–12 7/7, Errata
   201–204 4/4, Erweiterungen 301–306 5/4 von 6), dazu je Heft die Zahl der Einträge und der
   ausgeschlossenen flavor/meta-Einträge neben den Live-Zahlen (36 von 38, 20 von 21). Keine
   feste Toleranz (A18): Beide Zahlenreihen gehen in den PR-Body, die Abnahme entscheidet der
   Mensch.
7. **Unverändert:** Der Altbestand-Weg auf einem anderen Spiel der Kopie (beliebiges kleines
   Heft) mit `--spiel-id <spiel> --ueberschreiben` erzeugt dieselbe Zahl Einträge und dieselben
   Seiten wie die vorhandene `knowledge.jsonl` (Texte der Route `text-roh` gleich); eine
   Querformat-Seite dort führt zu keinem Abbruch.

**Nach dem Deploy** (nur auf Drachenhort nachweisbar; Ausrollen nicht Teil dieser Spec):
- Die Pipe ändert sich nicht. Werden die Live-Buchdateien von Stonesaga durch neu eingelesene
  ersetzt (eigener Schritt), meldet die Pipe Stonesaga bis zum `rag.py index stonesaga` als
  „veraltet“; danach nennt die Fußzeile einer Frage zu einem Erweiterungsheft `<Titel>
  (de-1.0), S. <Heftseite>` mit derselben Heftseite wie heute.
- Die privaten Einlese-Skripte (`de-einlesen.sh`) laufen auf dem Altbestand-Weg unverändert.

## Tier

**T3**, ohne Tier-Map wie Spec 1 bis 4. `derive-tier.js` mit den berührten Pfaden
(`auto_ingest.py`, `classify.py`, `README.md`, `test_ingest_buch.py`, `test_mutationen.py`,
`.specify/specs/ingest-buch/spec.md`; mit O3 B/C zusätzlich `rag.py`) findet keine Map und endet
mit Exit 2:

```
derive-tier: no tier-map found under . (.devloop/ , tools/ , or root)
```

Damit greift „unbekannter Pfad → höchste Stufe“. Inhaltlich passend: Die Strecke schreibt unter
`data/` (Buchdateien eines live genutzten Bestands), bestimmt die Fundstellen-Seiten aller
künftig so eingelesenen Bücher und ändert den Weg, über den der Betreiber Regelhefte einliest.
Ohne CI-Anker keine server-seitige Neuberechnung; maßgeblich ist Tobias' Abnahme des End-PR.
