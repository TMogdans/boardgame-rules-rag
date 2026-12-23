# Spec: Spiel im Chat auch aus dem Freitext, nur für markierte Spiele

- **Spec-ID:** spiel-freitext
- **Kontext-Kürzel:** SPF
- **Tier:** T3 (vorläufig, siehe Abschnitt „Tier“)
- **Status:** Fassung 5a (2026-12-23), nicht abgenommen. Alle Produktentscheidungen getroffen
  (Abschnitt „Entscheidungen des Menschen“, E1 bis E8); keine offene Entscheidung.
  - Fassung 5a arbeitet Runde 4 des Spec-Kritikers ein (zu Fassung 5: 0 Blocker, eine offene
    Entscheidung, drei Befunde; keine weitere Kritikrunde) und trägt E8 ein (Tobias: „ok, b“):
    Das Chat-Verhalten bleibt wie in Fassung 5 (A29), dazu warnt `rag.py index`, wenn eine
    Schreibweise eines markierten Spiels in einer längeren Schreibweise eines anderen Spiels
    steckt (**REQ-SPF-19**, neu; A31 neu). Klargestellt: REQ-SPF-6-Detektor (der
    Gegenfall nutzt den exakten Text), verwaiste Verweise (REQ-SPF-18-Kopf, Tabelle D,
    Docstring `vorabmessung.py`), REQ-SPF-4-Mutationsprobe (der Domiinon-Fall trägt sie nur
    knapp). A29, G12, Smoke und Berührte Pfade verweisen auf REQ-SPF-19.
  - Fassung 5 ist eine Rückkante aus der Code-Kritik (Runde 3) und trägt E7 ein (Tobias: „A“):
    **Im Freitext zählt ein Spiel nur exakt** (Wortfolge gleich einer Schreibweise nach
    `chat_norm`), ohne Tippfehler-Toleranz; ein falsch geschriebener Name ist keine Nennung und
    läuft nach D'. Ausdrückliche Wahl und Antworten auf Rückfragen bleiben wie in D'. REQ-Delta
    gegen Fassung 4a: Abschnitt D2 (REQ-SPF-5 gestrichen; -4, -6, -7, -9, -10, -15, -16, -18
    geändert; A4, A5, A26, A27 gestrichen; A29, A30 neu; G4 aufgelöst, G3, G12 neu gefasst;
    F3 entfällt, F4 neu). Abbruchbudget für die Code-Kritik: A30. `vorabmessung.py` auf exakt
    umgestellt und nachgemessen.
  - Fassung 4a trägt E6 ein (Tobias: „B“, auf den Befund aus Runde 3 des Spec-Kritikers): Teilen
    ein markiertes und ein nicht markiertes Spiel eine Schreibweise („Brass“ bei Brass:
    Birmingham und Brass: Lancashire), ist die Nennung mehrdeutig und ergibt die Rückfrage mit
    beiden, wie „Spiel: Brass“ im selben Index. Fassung 4 wählte dort Birmingham, Markieren war
    also schlechter als D'. Geändert: REQ-SPF-4, -7, -10, -16 (Nachweis an der Umsetzung),
    -18 Detektor (1), Begriff „Eindeutige Nennung“, A6, A24, G12; neu A27 (unscharfe Treffer auf
    eine gemeinsame Schreibweise) und A28 (Verdrängung je Besitzer: „Brass Birmingham“ bleibt
    eindeutig, gefunden beim Nachziehen von `vorabmessung.py`, 12/12 Fälle). Laufzeit
    nachgemessen.
  - Fassung 4 ist eine Rückkante aus der Code-Kritik (Runde 2, gemessen über die echte Pipe):
    Ein **nicht markiertes** Spiel, dessen Titel die exakte Schreibweise eines markierten
    enthält, wurde dem markierten zugeordnet („Wie viel Geld gibt es bei Brass: Lancashire?“ →
    Antwort aus Brass: Birmingham; im Lancashire-Chat sogar Wechsel mit Ansage). Ohne
    Markierung käme die Rückfrage, das Markieren verschlechterte also. Fassung 3 erlaubte das
    (REQ-SPF-5 „Exakte Nennungen bleiben unberührt“, A6). Neu: E5 „längster Titel gewinnt“
    (Tobias: „mach A“) als **REQ-SPF-18**, Annahmen A23 bis A26. REQ-SPF-5, -10, -16 und A6
    angepasst, G8 aufgelöst, F2 entfällt (erledigt durch E5), G12 neu; `vorabmessung.py` um die
    Sperre und acht E5-Fälle erweitert und nachgemessen.
  - Fassung 3 trägt Tobias' Entscheidungen „O1 D, O2 A, O3 A“ ein (E2 bis E4). REQ-SPF-9 neu
    gefasst: Ein anderes markiertes Spiel im laufenden Chat wechselt **mit sichtbarer Ansage**
    statt einer Rückfrage (E2, Option D, in Fassung 2 nicht beschrieben); dazu Annahmen A19 bis
    A21 (Wortlaut, Entfernen aus dem Verlauf, Rekonstruktion). REQ-SPF-10/-11 tragen E4/E3.
    Hinweise aus Runde 2 des Spec-Kritikers: REQ-SPF-4 bekommt einen Detektor, der die
    Längenregel wirklich prüft („Kingdom“, „Stones“; der Fuji-Fall lag schon ohne Längenregel
    unter der Schwelle) und erfundene statt Live-Titel; Grenze G8 und Folge-Issue F2
    (Grundspiel und Erweiterung beide markiert); die Vorabmessung liegt jetzt als Skript neben
    der Spec (`vorabmessung.py`, A22), die Ersatzregel in REQ-SPF-16 ist gestrichen;
    REQ-SPF-15 Punkt 2 und REQ-SPF-13 folgen E2.
  - Fassung 2 arbeitet Runde 1 des Spec-Kritikers ein (`spec-kritik.json`): Der Detektor von
    REQ-SPF-14 prüft jetzt die Wirkung gegen eine eingefrorene D'-Referenz statt eines
    `git diff` (Blocker: er widersprach den verlangten Docstring-Änderungen); DW1 bekommt eine
    neue Pflicht-Fassung „jedes Spiel gilt als markiert“. REQ-SPF-15 Punkt 3 nennt die Listen
    wörtlich; Tippfehler und Beugungen sind ein Messwert, kein Pflichttreffer. REQ-SPF-16 ist mit
    einem optimierten Prototyp belegt. REQ-SPF-12 (6) neu: Sprachmodus ohne `spiel` ohne
    Freitext-Erkennung (A16). REQ-SPF-5 korrigiert: Die Vorabprobe traf „in Dominion“, nicht
    „Dominion“; die Regel gilt jetzt für jede Wortfolge, die mit einer exakten Schreibweise
    eines anderen Spiels überlappt. Was nur Annahme ist, steht in den REQ-Titeln als „(Annahme
    A…)“. O1 zeigt den klaren Wechsel als Beispiel in jeder Option.
  - Fassung 1: Entwurf der Station `specify`.
- **Grundlage:**
  - Issue #10 „Spiel im Chat aus dem Freitext erkennen“ (Anlass, Ziel, Vorschlag, vier offene
    Punkte; „Ändert die Entscheidung D'; Umsetzung über devloop“).
  - Chat mit Tobias, 2026-12-23: Allgemeine Fragen gehören zum zuletzt erfragten Spiel, sonst
    Rückfrage; Gedächtnis nur im Chat, ein neuer Chat beginnt mit der Rückfrage (angenommen mit
    „ja“, siehe E1). Am selben Tag: „O1 D, O2 A, O3 A“ (E2 bis E4).
  - Entscheidung D' (keine eigene `.specify`-Spec): ihre Regeln stehen im Kommentarblock
    `rag.py:858–880`, in `spiel_im_chat` (`rag.py:990`), im Docstring von `_spiel_aus_verlauf`
    (`openwebui_pipe.py:522`), in `test_chat.py` (Kopf-Docstring, Katalog 52 Titel, 100 Fragen),
    `test_pipe_index.py` (`TestChatVerlauf`) und in den Mutationen DW1 bis DW9, KR25 in
    `test_mutationen.py:434ff`.
  - Code-Stand main `1e3a5c0`. Die Markierung muss in den Index: Die Pipe liest Name und Aliase
    nur aus der Tabelle `spiele` (`spiele_im_index`, `rag.py:1811`), `spiel.json` liegt ihr nicht
    sicher vor (`test_nur_index_ohne_knowledge_dateien`). Neue Spalten kommen über
    `_NEUE_SPALTEN` (`rag.py:1224`) und `_migriere_schema` (`rag.py:1246`); Metadaten aus
    `spiel.json` übernimmt `rag.py index` bei jedem Lauf ohne Neu-Einbetten
    (`aktualisiere_spiel`, `rag.py:1364`, Einfügen `:1396`; `_aktualisiere_buecher` `:1486`,
    Einfügen `:1518`).
  - Vorabmessung der Station: `.specify/specs/spiel-freitext/vorabmessung.py` (A22; Prototyp
    der Erkennung, ohne echte Daten, ohne Netz; aufrufen aus dem Repo-Wurzelverzeichnis). Seit
    Fassung 5 (E7) erkennt der Prototyp nur exakte Wortfolgen; die unscharfe Variante von
    Fassung 4a bleibt mit `unscharf=True` nur als Vergleich. Gegen den Katalog aus
    `test_chat.py` mit zehn markierten Titeln (Markierung M aus REQ-SPF-15): Von den 100 Fragen
    nennen genau zwei ein markiertes Spiel („Wie in Carcassonne, oder?“, „Hat das was mit
    Codenames zu tun?“); „Kann ich wie in Dominion Karten kaufen?“ nennt nichts (bis Fassung 4a
    traf die unscharfe Suche dort über die Wortfolge „in Dominion“ Kingdomino und brauchte die
    Sperre REQ-SPF-5). Liste A 18/18, Liste B 0/9 mit Nennung (unscharf zum Vergleich 9/9),
    Gegenfälle 0/6, Tippfehler- und Fremdtitel-Fälle aus REQ-SPF-4 0/4 mit Nennung (unscharf
    4/4), E5/E6-Fälle 14/14.
  - Laufzeit (Skriptausgabe, Mac des Betreibers, Python 3, typisch = Median / Maximum über
    5 Läufe; zwei Skriptläufe, der langsamere zählt):
    | Fall (REQ-SPF-16) | exakt (E7, Fassung 5) | unscharf, optimiert (nur Vergleich, Fassung 4a) |
    |---|---|---|
    | 2: 250 Spiele, 10 markiert, 50 Nutzer-Nachrichten | 4,2 / 4,4 ms | 80 / 81 ms |
    | 3: 250 Spiele, 20 markiert, 250 Nutzer-Nachrichten | 21,0 / 21,2 ms | 774 / 780 ms |
    Gemessen wird nur die Erkennung je Nachricht, samt Verdrängung (REQ-SPF-18) und E6, nicht
    der ganze `spiel_im_chat`-Aufruf. Zum Vergleich die Umsetzung von Fassung 4a (`9c2275f`,
    noch unscharf) mit dem ganzen `spiel_im_chat` in ihren REQ-SPF-16-Tests, gleicher Mac:
    Fall 2 typisch 18 / max 18 ms, Fall 3 typisch 160 / max 160 ms.
  - Live-Stand (Drachenhort, nur als Verweis): Pipe `brettspiel_rag`, `INDEX_PATH`
    `/rag/code/data/index.sqlite`, `STANDARD_SPIEL` leer, sechs Spiele im Index (Aeon's End,
    Cozy Stickerville, Food Chain Magnate, Schrecken der Meere, Star Trek Ascendancy, Stonesaga).
    Inhalte von `spiel.json` und Regeltexte sind privat und stehen nicht im Repo.

## User Story

Als Spieler, der im Open-WebUI-Chat eine Regelfrage stellt, möchte ich das Spiel einfach in der
Frage nennen können („Wie funktioniert Angeln in Stonesaga?“, so geschrieben, wie das Spiel
im Index heißt; Tippfehler im Freitext erkennt die Pipe nicht, E7), **damit** die
Antwort ohne `Spiel: X` aus dem richtigen Regelheft kommt, meine allgemeinen Folgefragen in diesem
Spiel bleiben und die Pipe nie still ein Spiel rät: Ist nichts gewählt und nichts eindeutig
genannt, fragt sie nach.

Als Betreiber möchte ich **je Spiel** festlegen, ob sein Name im Freitext zählt, **damit** Spiele
mit Allerweltsnamen („Das Spiel“, „Go“, „Root“) nie aus einer gewöhnlichen Frage gewählt werden
und ohne Markierung alles bleibt, wie es heute ist (D').

## Begriffe

| Begriff | Bedeutung |
|---|---|
| **Markiertes Spiel** | Spiel, dessen `spiel.json` `"im_freitext": true` trägt und dessen Markierung `rag.py index` in den Index übernommen hat (REQ-SPF-1, -2). |
| **Schreibweise** | Name, jeder Alias und die `spiel_id` eines Spiels, wie heute in `katalog_aus_index` (`rag.py:1065`), verglichen nach `chat_norm` (`rag.py:891`). |
| **Wort** | Zusammenhängende Folge von Buchstaben und Ziffern in einer Nachricht. Leerzeichen, Bindestrich, Apostroph und Satzzeichen trennen („Stonesaga-Regeln“ → „Stonesaga“, „Regeln“; „Aeon's End“ → „Aeon“, „s“, „End“). |
| **Wortfolge** | Ein oder mehrere aufeinanderfolgende Wörter, nach `chat_norm` ohne Trenner aneinandergehängt. |
| **Nennung** | Eine Wortfolge, die eine Schreibweise eines markierten Spiels **exakt** trifft (gleich nach `chat_norm`, REQ-SPF-4), soweit sie nicht nach REQ-SPF-18 verdrängt ist. Tippfehler, Beugungen und ähnliche Titel sind keine Nennung (E7). |
| **Eindeutige Nennung** | Alle Nennungen einer Nachricht betreffen genau ein markiertes Spiel, und keine getroffene Schreibweise gehört zugleich einem nicht markierten Spiel (E6, REQ-SPF-7). |
| **Namensnachricht** | Eine Nachricht, die nach Abzug von „bitte“/„danke“ am Ende aus genau einer Nennung besteht (wie `namens_nachricht`, `rag.py:944`; nur exakt, E7). |
| **Rückfrage** | Eine Assistant-Nachricht, die mit `RUECKFRAGE` („Zu welchem Spiel ist die Frage?“) oder `KEIN_REGELHEFT` („Kein Regelheft zu „“) beginnt (D', unverändert). |
| **Ausdrückliche Wahl** | `Spiel: X` oder `Wechsel zu X`, optional `:<Frage>` (D', unverändert), und die Antwortformen (a) direkt nach einer Rückfrage. |
| **Frage-Nachricht** | Eine Nutzer-Nachricht, die nach D' eine gewöhnliche Frage ist: keine ausdrückliche Wahl und nach einer Rückfrage weder Form (a) noch ein Vorschlag (b), also Fall (c) oder ohne Rückfrage davor. |
| **Gewähltes Spiel** | Das Spiel, das der Verlauf bis zur betrachteten Nachricht festlegt (D' plus diese Spec); ohne Wahl keines. |

## Akzeptanzkriterien

Alle Detektoren prüfen die Wirkung am Rückgabewert von `rag.spiel_im_chat` (bzw. der Funktion,
die es ersetzt), an der Antwort der Pipe (`Pipe.pipe`, Text, Fußzeile, Embedding- und
LLM-Aufrufe der Attrappen) oder am Index (`spiele_im_index`, Embedding-Aufrufe). Kein Detektor
liest Quelltext.

### A. Markierung und Index

- **REQ-SPF-1** — *Where, Markierung je Spiel in `spiel.json`* (Typprüfung: Annahme A1)
  Wo `spiel.json` eines Spiels das Feld `im_freitext` trägt, gilt: `true` markiert das Spiel,
  `false` oder ein fehlendes Feld markiert es nicht. Jeder andere Wert (Zeichenkette, Zahl,
  `null`, Liste) ist ein `KonfigFehler` in `rag.py index` für dieses Spiel; die Meldung nennt den
  Pfad der `spiel.json`, das Feld und den Wert. Wie bei jedem `KonfigFehler` eines Spiels in
  `aktualisiere_index` (`rag.py:1662`) bleibt dessen bisheriger Indexeintrag unverändert, die
  übrigen Spiele laufen weiter. Ein späteres `lege_spiel_an` (Ingest, `migriere`) lässt das Feld
  stehen.
  *Detektor:* synthetisches Spiel in `data/` eines Temp-Verzeichnisses; je Wert `"ja"`, `1`,
  `null`, `[]`: `aktualisiere_index` meldet `KonfigFehler` mit Pfad, `im_freitext` und Wert,
  `spiele_im_index` liefert für das Spiel denselben Eintrag wie vor dem Lauf, ein zweites Spiel
  im selben Lauf ist danach im Index. `lege_spiel_an(<name>, aliase=[…])` auf eine `spiel.json`
  mit `"im_freitext": true` → das Feld steht danach unverändert in der Datei.
  *Mutationsprobe:* Typprüfung entfernt (jeder wahre Wert markiert) → `"ja"`-Fall rot.

- **REQ-SPF-2** — *When, Übernahme in den Index ohne Neu-Einbetten* (Ausgabezeile: Annahme A3)
  Wenn `rag.py index` ein Spiel bearbeitet, dann übernimmt es die Markierung in den Index, für
  Altbestände wie für Mehr-Bücher-Bestände, auch wenn der Stand „aktuell“ ist. Eine geänderte
  Markierung bettet nichts neu ein, ändert keinen gespeicherten Fingerprint und lässt die Pipe
  das Spiel nicht als „veraltet“ melden. Für jedes markierte Spiel gibt `rag.py index` eine Zeile
  aus, die `im Freitext` und alle seine Schreibweisen nennt (der Betreiber sieht, welche Wörter
  im Chat wirken).
  *Detektor:* Index mit zwei Spielen (ein Altbestand, ein Mehr-Bücher-Bestand) bauen, dann
  `im_freitext: true` in beide `spiel.json` schreiben und erneut `aktualisiere_index`: Status
  beider „aktuell“, Embedding-Attrappe 0 Aufrufe, `spiele_im_index` meldet beide markiert, die
  Ausgabe enthält je Spiel `im Freitext` und jede Schreibweise. Die Pipe beantwortet danach eine
  Frage zu beiden Spielen (`regelfrage.spiel`) ohne „veraltet“-Fehler; dasselbe direkt nach
  dem Ändern der `spiel.json`, **vor** dem zweiten Indexlauf (die Pipe arbeitet dann mit der
  alten Markierung, G1). Zurück auf `false` → `spiele_im_index` meldet unmarkiert.
  *Mutationsprobe:* Markierung nur bei Neu-Einbetten übernommen → Detektor rot (Status
  „aktuell“, Markierung fehlt); Markierung im Fingerprint → Embedding-Zähler oder
  „veraltet“-Prüfung rot.

- **REQ-SPF-3** — *Contract, Index ohne Markierungsspalte*
  Wenn die Pipe einen Index liest, den eine Fassung von `rag.py` ohne diese Spec gebaut hat (die
  Tabelle `spiele` hat keine Spalte für die Markierung; die Pipe öffnet read-only und migriert
  nicht), dann gilt jedes Spiel als nicht markiert; die Pipe antwortet wie nach D', ohne Fehler.
  `spiele_im_index` liefert die Markierung als Wahrheitswert (`False` für fehlende Spalte und
  für `NULL`).
  *Detektor:* Index mit dem Schema von `1e3a5c0` (Tabelle `spiele` ohne neue Spalte, per SQL im
  Test angelegt), read-only (`chmod 444`): `spiele_im_index` liefert für jedes Spiel `False`;
  die Pipe antwortet auf „Wie verdiene ich Geld in Food Chain Magnate?“ mit der Rückfrage wie
  `test_spielname_im_freitext_legt_nichts_fest` und auf `Spiel: FCM: Wie verdiene ich Geld?`
  mit Fundstellen.
  *Mutationsprobe:* Spalte ohne Fallback gelesen → `sqlite3.OperationalError`, Detektor rot.

### B. Erkennung im Freitext

- **REQ-SPF-4** — *Contract, was als Nennung zählt: nur exakt* (E7)
  Eine Wortfolge nennt ein markiertes Spiel genau dann, wenn sie eine seiner Schreibweisen
  exakt trifft (gleich nach `chat_norm`: Groß-/Kleinschreibung, Umlautschreibung, Akzente;
  Wörter einer Wortfolge ohne Trenner aneinandergehängt). Es gibt im Freitext **keine
  unscharfe Nennung**: Ein Tippfehler, eine Beugung oder ein ähnlicher fremder Titel ergibt
  keine Nennung, unabhängig von Ähnlichkeit, Länge und Zahl der markierten Spiele. Die
  Nachricht läuft dann nach D': im neuen Chat ohne Wahl die Rückfrage (bzw. `STANDARD_SPIEL`
  oder das einzige Spiel), im laufenden Chat das bisherige Spiel ohne Ansage. Schreibweisen,
  die **nur** nicht markierten Spielen gehören, erzeugen nie eine Nennung; gehört eine
  getroffene Schreibweise zugleich einem nicht markierten Spiel, zählt dieses für die
  Mehrdeutigkeit mit (E6, REQ-SPF-7). Vorschläge gibt es im Freitext nicht. Ausdrückliche Wahl
  (`Spiel: X`, `Wechsel zu X`) und die Antworten auf eine Rückfrage ordnen weiter über
  `ordne_spiel` mit Vorschlägen zu (D', unverändert, nicht Teil von E7).
  *Detektor:* (1) `spiel_im_chat`, Katalog mit markiertem, erfundenem „Felsensaga“ und nicht
  markiertem „Das Spiel“, je als erste Nachricht: „Wie funktioniert Angeln in Felsensaga?“,
  „Felsensaga-Regeln zum Angeln?“, „Wie geht Angeln bei felsen saga?“, „Wie geht Angeln bei
  FELSENSAGA?“ → `("frage", "Felsensaga", 0, None)`; „Wie funktioniert Angeln in Felsensage?“,
  „Felsensagas Angelregel?“, „Wie endet das Spiel?“, „Was ist ein Felsen?“ → `("frage", None,
  0, None)`. (2) Tippfehler und fremde Titel, je als erste Nachricht, Ergebnis `("frage",
  None, 0, None)`: Katalog aus `test_chat.py` mit Markierung M: „Kann ich wie in Domiinon
  Karten kaufen?“ (Fassung 4a: Kingdomino); Katalog mit nur dem erfundenen „Stonesago“
  markiert, „Stone Age“ nicht im Index: „Wie geht Angeln bei Stone Age?“ und „Wie geht Angeln
  in Stonesage?“ (Fassung 4a: je Stonesago); „Wie groß ist mein Kingdom?“ (nur Kingdomino
  markiert), „Wie viele Stones?“ (nur Stonesago markiert). Werte nachgerechnet mit
  `vorabmessung.nennt` (exakt keine Nennung, `unscharf=True` für die ersten vier Fälle je
  eine). (3) Pipe-Test (`TestChatVerlauf`-Aufbau, Food Chain Magnate und Brass: Birmingham
  markiert): neuer Chat „Wie viel Geld gibt es bei Bras Birmingam?“ → Rückfrage (beginnt mit
  „Zu welchem Spiel ist die Frage?“), 0 Embedding-, 0 LLM-Aufrufe; „Spiel: Food Chain Magnate“,
  Bestätigung, „Wie viel Geld gibt es bei Bras Birmingam?“ → Antwort mit „S. 11 “ und Fußzeile
  „*Quelle: Food Chain Magnate,“, ohne „Gewechselt zu“; neuer Chat „Wie verdiene ich Geld in
  Fod Chian Magnet?“ → Rückfrage. (4) Zwei markierte Spiele „Brass: Birmingham“ und „Brass:
  Lancashire“ mit gemeinsamem Alias „Brass“: „Wie viel Geld bei Brass?“ → beide genannt
  (REQ-SPF-7).
  *Mutationsprobe:* unscharfe Erkennung wieder an (Verhalten von Fassung 4a: Ratio ≥ 0,8 und
  Längenverhältnis ≥ 0,8 gegen die Schreibweisen markierter Spiele) → in (1) „Felsensage“, in
  (2) „Domiinon“, „Stone Age“, „Stonesage“ und in (3) beide „Bras Birmingam“-Fälle rot (Antwort
  aus Birmingham, im FCM-Chat mit Ansage); nur Einzelwörter statt Wortfolgen → „felsen saga“
  rot; nicht markierte Spiele mit erkannt → DW1m (REQ-SPF-14) rot. Hinweis aus Runde 4: Der
  Domiinon-Fall tötet diese Mutation nur über die Wortfolge „in Domiinon“ und genau an der
  Schwelle 0,80; getragen wird die Probe von den übrigen Fällen („Felsensage“, „Stone Age“,
  „Stonesage“, „Bras Birmingam“), nicht von Domiinon allein.

- **REQ-SPF-5** — *gestrichen in Fassung 5 (E7)*
  Die Sperre „exakte Schreibweise eines anderen Spiels geht vor unscharfen Nennungen“ hat ohne
  unscharfe Nennungen keinen Gegenstand. Der Fall, für den sie entstand („Kann ich wie in
  Dominion Karten kaufen?“, früher unscharf Kingdomino), bleibt Gegenfall in REQ-SPF-15 und
  folgt jetzt aus REQ-SPF-4. Die ID wird nicht wiederverwendet; ein Test, der nur die Sperre
  prüfte, entfällt oder prüft dieselbe Nachricht gegen REQ-SPF-4.

- **REQ-SPF-6** — *When, eindeutige Nennung ohne gewähltes Spiel*
  Wenn kein Spiel gewählt ist und die letzte Nutzer-Nachricht eine Frage-Nachricht mit
  eindeutiger Nennung ist, dann wählt sie dieses Spiel, und die Pipe beantwortet **diese
  Nachricht** aus dessen Regelheft. Gesucht wird mit dem unveränderten Text der Nachricht. Die
  Fußzeile nennt das Spiel wie heute („Quelle: <Spiel>, Seite …“). Die Wahl gilt für den Rest
  des Chats wie eine ausdrückliche Wahl (D', ohne Fenster).
  *Detektor:* Pipe-Test (`TestChatVerlauf`-Aufbau, beide Spiele markiert): „Wie verdiene ich
  Geld in Food Chain Magnate?“ → Antwort mit „S. 11 “ und „*Quelle: Food Chain Magnate, Seite“,
  Embedding-Eingabe genau `[["Wie verdiene ich Geld in Food Chain Magnate?"]]`; „… in Food
  Chain Magnet?“ ebenso (exakte Nennung über den Alias „Food Chain“, nicht unscharf); „Wie
  verdiene ich Geld in Fod Chian Magnet?“ → Rückfrage, 0 LLM-Aufrufe (E7). Gegenfall Opt-in:
  der exakte Text „Wie verdiene ich Geld in Food Chain Magnate?“ mit Brass markiert und FCM
  **nicht** markiert → Rückfrage, 0 LLM-Aufrufe.
  *Mutationsprobe:* Nennung erkannt, aber Spiel nicht gesetzt → Fußzeilen-Assertion rot.

- **REQ-SPF-7** — *If/Then, mehrere Spiele genannt* (gemeinsame Schreibweise mit nicht
  markiertem Spiel: E6)
  Wenn eine Frage-Nachricht zwei oder mehr markierte Spiele nennt (auch durch einen gemeinsamen
  Alias), **oder** wenn eine ihrer Nennungen eine
  Schreibweise trifft, die zugleich einem nicht markierten Spiel gehört,
  dann zählen alle Spiele dieser Schreibweise als genannt. Bei zwei oder mehr genannten Spielen
  sucht die Pipe nicht, ruft kein LLM
  und antwortet mit einer Rückfrage, die mit `RUECKFRAGE` beginnt, bis zu drei der genannten
  Spiele vorschlägt und `Spiel: <erstes>` als Beispiel nennt. Das gewählte Spiel ändert sich
  nicht. Antwortet der Nutzer mit einer Form (a) oder einer ausdrücklichen Wahl, wird nach
  D' (d) **diese Nachricht** im gewählten Spiel beantwortet.
  *Detektor:* Pipe-Test, beide Spiele markiert: „Ist Food Chain Magnate wie Brass?“ → Text
  beginnt mit „Zu welchem Spiel ist die Frage?“, enthält beide Namen, 0 Embedding- und
  0 LLM-Aufrufe; danach Antwort „Brass“ → „S. 41 “, Embedding-Eingabe ist die Frage mit beiden
  Namen. `spiel_im_chat`: im Verlauf („Spiel: Azul“, …, Nachricht mit zwei Nennungen,
  Rückfrage, „Und dann?“) bleibt „Azul“ gewählt. **E6:** Index wie in `test_mehrdeutig_fragt_nach`
  (Brass: Lancashire mit Alias „Brass“, nicht markiert), nur Brass: Birmingham markiert: neuer
  Chat „Wie viel Geld gibt es bei Brass?“ → Rückfrage mit „Meintest du Brass: Birmingham oder
  Brass: Lancashire?“, 0 LLM-Aufrufe; Antwort „Brass: Lancashire“ → nach D' (d) „Wie viel Geld
  gibt es bei Brass?“ aus Lancashire („S. 7 “). Im laufenden Chat („Spiel: Food Chain Magnate“,
  Bestätigung, „Wie viel Geld gibt es bei Brass?“) → dieselbe Rückfrage, kein Wechsel, keine
  Ansage; „Und die Kette?“ danach ohne Antwort auf die Rückfrage → FCM. Mit Tippfehler „Wie viel Geld
  gibt es bei Bras?“ → keine Nennung (E7): im neuen Chat die Rückfrage wie bei einer Frage ohne
  Nennung (ohne „Meintest du“), im FCM-Chat Antwort aus FCM ohne Ansage. Gegenprobe ohne gemeinsamen Alias (Lancashire
  ohne Alias „Brass“, neu bauen): „Wie viel Geld gibt es bei Brass?“ → Brass: Birmingham.
  Mit gemeinsamem Alias: „Wie viel Geld gibt es bei Brass Birmingham?“ → Brass: Birmingham ohne
  Rückfrage (A28). Ohne Markierung: D'-Referenz unverändert (REQ-SPF-14). Fälle als Sollwerte
  in `vorabmessung.e5()` (14/14).
  *Mutationsprobe:* bei zwei Nennungen das erste Spiel wählen → Rückfrage-Assertion rot;
  gemeinsame Schreibweise mit nicht markiertem Spiel ignoriert → E6-Assertionen rot (Antwort
  aus Birmingham); unscharfe Erkennung an → „Bras“-Fall rot (Rückfrage mit
  beiden statt D'); Verdrängung nur für markierte
  Besitzer (A28) → „Brass Birmingham“-Fall rot (Rückfrage statt Birmingham).

- **REQ-SPF-8** — *While, gewähltes Spiel bleibt bei allgemeinen Folgefragen*
  Solange ein Spiel gewählt ist (ausdrücklich oder aus dem Freitext), bleiben Frage-Nachrichten
  ohne Nennung und Frage-Nachrichten, die nur das gewählte Spiel nennen, in diesem Spiel; es
  gibt keine Rückfrage.
  *Detektor:* Pipe-Test: „Wie verdiene ich Geld in Food Chain Magnate?“, Antwort, „Und wie
  endet das Spiel?“ → „*Quelle: Food Chain Magnate,“; danach „Wie baue ich die Kette in Food
  Chain Magnate?“ → ebenfalls FCM, keine Rückfrage. `spiel_im_chat` mit 250 Folgefragen ohne
  Nennung nach einer Freitext-Wahl → weiterhin dieses Spiel (wie `test_wahl_gilt_ohne_fenster`).
  *Mutationsprobe:* Freitext-Wahl nur für die eine Nachricht (nicht im Verlauf gezählt) →
  Folgefragen-Test rot (Rückfrage statt FCM).

- **REQ-SPF-9** — *When, anderes markiertes Spiel im laufenden Chat: Wechsel mit Ansage* (E2;
  Wortlaut, Entfernen und Rekonstruktion: Annahmen A19 bis A21)
  Wenn ein Spiel X gewählt ist (ausdrücklich oder aus dem Freitext, markiert oder nicht) und
  eine Frage-Nachricht eindeutig ein anderes markiertes Spiel Y nennt (nur exakt, E7),
  dann wechselt die Wahl auf Y, und die Pipe beantwortet diese Nachricht aus Y. Die Antwort
  beginnt mit genau einer Ansage-Zeile, gefolgt von einer Leerzeile:
  `*Gewechselt zu <Y>, vorher <X>. Falls <X> gemeint war: „Spiel: <X>: <deine Frage>“.*`
  Danach folgen die Antwort und die Fußzeile wie gewohnt („Quelle: <Y>, …“). Y gilt für den
  restlichen Chat wie eine ausdrückliche Wahl. Die Ansage beginnt weder mit `RUECKFRAGE` noch mit
  `KEIN_REGELHEFT` und zählt für D' (a)/(d) nicht als Rückfrage. Sie geht in späteren Aufrufen
  nicht an das LLM (wie Fußzeile und Hinweis). Beim späteren Lesen des Verlaufs ergibt sich der
  Wechsel allein aus der Nutzer-Nachricht mit der Nennung, nicht aus der Ansage. Ohne
  gewähltes Spiel gibt es keine Ansage (REQ-SPF-6; die Fußzeile zeigt das Spiel). Im
  Sprachmodus ohne `spiel` wird nicht gewechselt (REQ-SPF-12 (6)).
  *Detektor:* Pipe-Test, beide Spiele markiert: „Spiel: Food Chain Magnate“, Bestätigung, „Wie
  viel Geld gibt es bei Brass Birmingham?“ → Text beginnt mit `*Gewechselt zu Brass:
  Birmingham, vorher Food Chain Magnate. Falls Food Chain Magnate gemeint war: „Spiel: Food Chain
  Magnate: <deine Frage>“.*` und Leerzeile, enthält „S. 41 “, endet mit der Fußzeile „*Quelle:
  Brass: Birmingham,“; Embedding-Eingabe ist die Frage. Mit Tippfehler „… bei
  Bras Birmingam?“ → kein Wechsel, Antwort aus FCM ohne Ansage (E7, REQ-SPF-4 (3)). Folgefrage „Und die Kette?“ mit der
  vorigen Antwort (samt Ansage) im Verlauf → Fußzeile Brass, keine Ansage; die an das LLM
  geschickte Assistant-Nachricht des Verlaufs enthält weder „Gewechselt zu“ noch „Quelle:“
  (genau „Antwort“). Nach der Ansage die Nachricht „Food Chain Magnate“ → genau „Ok, ab jetzt
  Food Chain Magnate.“ ohne Suche (Namensnachricht, E4); würde die Ansage als Rückfrage gelesen,
  käme nach D' (a) eine Suche mit der Frage davor. „Spiel: Food Chain Magnate: Wie viel Geld?“
  nach der Ansage → „S. 11 “. Mit Brass **nicht** markiert: dieselbe Frage → FCM ohne Ansage
  (wie `test_wahl_gilt_bis_zur_naechsten`). Ist X ausdrücklich gewählt und nicht markiert
  („Spiel: Azul“ im Katalog-Test), wird ebenso gewechselt. `spiel_im_chat` ergibt für den
  Verlauf mit Ansage dasselbe Spiel wie für denselben Verlauf, in dem die Ansage-Zeile
  entfernt ist.
  *Mutationsprobe:* Wechsel ohne Ansage → Ansage-Assertion rot; still in X bleiben →
  „S. 41 “-Assertion rot; Ansage im Verlauf an das LLM → Verlauf-Assertion rot; Ansage beginnt
  mit `RUECKFRAGE` → Namensnachricht-Fall rot (Suche statt „Ok, ab jetzt …“); Wechsel auch bei
  unscharfer Nennung → Tippfehler-Fall rot (Ansage und „S. 41 “ statt FCM).

- **REQ-SPF-10** — *When, Namensnachricht eines markierten Spiels* (E4)
  Wenn die letzte Nutzer-Nachricht ohne Rückfrage davor eine Namensnachricht eines markierten
  Spiels ist (nach Verdrängung, REQ-SPF-18: „Brass: Lancashire“ mit unmarkiertem Lancashire ist
  keine Namensnachricht von Brass: Birmingham), dann gilt sie als Wahl ohne Frage wie `Spiel: X`: Antwort „Ok, ab jetzt X.“, keine
  Suche, kein LLM; das Spiel gilt danach, auch wenn vorher ein anderes gewählt war (keine
  Ansage nach REQ-SPF-9, die Bestätigung nennt das Spiel). Im Verlauf ist sie wie
  heute keine Frage, die nach D' (d) beantwortet würde. Direkt nach einer Rückfrage gilt
  weiterhin D' (a) bzw. (b) (REQ-SPF-11). Gehört der Name zugleich einem nicht markierten Spiel
  (E6), ist die Namensnachricht mehrdeutig: Rückfrage wie bei `Spiel: <Name>` (D'), danach D'.
  *Detektor:* Pipe-Test: „Brass“ (markiert) als erste Nachricht → genau „Ok, ab jetzt Brass:
  Birmingham.“, 0 Embedding-, 0 LLM-Aufrufe; „Spiel: Food Chain Magnate“, Bestätigung,
  „Brass bitte“, Bestätigung, „Wie viel Geld?“ → „S. 41 “. Unmarkiert: „Brass“ → Rückfrage wie
  `test_nur_ein_name_ohne_rueckfrage`. `spiel_im_chat`: („Wer beginnt?“, Rückfrage, „Brass“) →
  beantwortet „Wer beginnt?“ (D' (a), unverändert). E6 (Index mit Lancashire, Alias „Brass“,
  nur Birmingham markiert): „Brass“ → dieselbe Antwort wie auf „Spiel: Brass“ in diesem Index
  (Rückfrage „Meintest du Brass: Birmingham oder Brass: Lancashire?“, 0 LLM-Aufrufe), danach
  „Brass: Lancashire“ → „Ok, ab jetzt Brass: Lancashire.“ (D': die Namensnachricht war keine
  Frage). Tippfehler (E7): „Bras“ allein als erste Nachricht (nur Birmingham markiert, ohne
  Lancashire) ist keine Namensnachricht, sondern wie nach D' eine Frage ohne Wahl → Rückfrage,
  0 LLM-Aufrufe, kein „Ok, ab jetzt“.
  *Mutationsprobe:* Namensnachricht als Frage durchgereicht → Embedding-Zähler rot; unscharfe
  Namensnachricht → „Bras“-Fall rot („Ok, ab jetzt Brass: Birmingham.“).

- **REQ-SPF-11** — *If/Then, Verhältnis zur Rückfragen-Kette* (E3)
  Wenn die Nachricht direkt einer Rückfrage folgt, dann gelten D' (a) bis (d) unverändert und
  zuerst: (a) wählt und beantwortet die Frage vor der ersten Rückfrage der Kette; (b) ergibt
  einen Vorschlag, auch wenn das vorgeschlagene Spiel markiert ist („Stonesaga natürlich“ →
  „Kein Regelheft zu „…“ … Meintest du …?“). Nur wenn D' die Nachricht als neue Frage (c)
  einordnet, wirkt die Erkennung im Freitext (REQ-SPF-6, -7, -9) auf **diese** neue Frage: Mit
  eindeutiger Nennung wird sie im genannten Spiel beantwortet, die alte Frage nicht; war schon
  ein anderes Spiel gewählt, mit Ansage nach REQ-SPF-9.
  *Detektor:* `spiel_im_chat`, Brass markiert: („Wer beginnt?“, R, „Wer beginnt bei Brass?“) →
  Brass gewählt, beantwortet wird Nachricht 2 (nicht 0); („Wer beginnt?“, R, „Brass
  natürlich“) → `("unbekannt", "Brass natürlich", None, ["Brass: Birmingham"])` wie heute;
  („Wer beginnt?“, R, „Brass“) → Nachricht 0 in Brass; („Wer beginnt?“, R, „Fod Chain“,
  Vorschlagsmeldung, „FCM“) → Nachricht 0 in FCM (beide markiert, D' (b)+(d) unverändert);
  („Wann verdient man Geld?“, R, „Fod Chain“, Vorschlagsmeldung, „Wie baue ich die Kette in
  Brass?“) → Nachricht 4 in Brass. Dazu deckt der Eigenschaftstest aus REQ-SPF-13 die Ketten
  über mehrere Runden ab.
  *Mutationsprobe:* Freitext vor (b) ausgewertet → „Brass natürlich“-Fall rot; Freitext auf
  Antworten nach Rückfrage ganz abgeschaltet → „Wer beginnt bei Brass?“-Fall rot.

- **REQ-SPF-12** — *If/Then, Vorrang der übrigen Wege*
  (1) Wenn der Aufruf `regelfrage.spiel` trägt (Home Assistant), dann wird der Freitext nicht
  ausgewertet; die Zuordnung läuft wie heute über `ordne_spiel` (`openwebui_pipe.py:562`).
  (2) Wenn eine Nachricht eine ausdrückliche Wahl ist, gilt diese; Nennungen in ihr (auch in
  `<Frage>` hinter `Spiel: X:`) wirken nicht. (3) `STANDARD_SPIEL` greift nur, wenn weder eine
  Wahl im Verlauf noch eine Nennung vorliegt. (4) Mit genau einem Spiel im Index bleibt es beim
  heutigen Verhalten (dieses Spiel, keine Rückfrage). (5) Der alte Weg ohne `INDEX_PATH` ist
  unberührt. (6) Wenn der Aufruf `regelfrage.sprache` wahr setzt, aber kein `spiel` nennt
  (Sprachmodus ohne Fußzeile), dann wird der Freitext nicht ausgewertet; es gilt D' (Annahme
  A16: ohne Fußzeile wäre die Wahl unsichtbar); damit gibt es dort auch keinen Wechsel nach
  REQ-SPF-9 ohne sichtbare Ansage.
  *Detektor:* (1) Pipe-Test mit `regelfrage.spiel="Brass"` und Nachricht „Wie verdiene ich
  Geld in Food Chain Magnate?“ (beide markiert) → „S. 41 “; `test_regelfrage_feld_hat_vorrang`
  unverändert grün. (2) „Spiel: Brass: Ist das wie Food Chain Magnate?“ → Brass, keine
  Rückfrage. (3) `STANDARD_SPIEL = brass-birmingham`, Nachricht nennt FCM (markiert) → FCM;
  ohne Nennung → Brass (`test_standard_spiel_steht_in_der_fusszeile` unverändert).
  (5) `test_pipe_alt.py` unverändert grün, `pipe_referenz.json` und
  `pipe_verlauf_referenz.json` unverändert. (6) Pipe-Test mit `regelfrage={"sprache": True}`
  ohne `spiel`, beide Spiele markiert: „Wie verdiene ich Geld in Food Chain Magnate?“ →
  Rückfrage wie heute, 0 LLM-Aufrufe.
  *Mutationsprobe:* Freitext auch bei `regelfrage.spiel` → (1) rot; Freitext vor
  `STANDARD_SPIEL`-Prüfung vergessen → (3) rot; Freitext auch im Sprachmodus → (6) rot.

- **REQ-SPF-13** — *Architektur, Gedächtnis nur im Verlauf*
  Das gewählte Spiel ergibt sich allein aus den Nachrichten des Aufrufs und dem Katalog des
  Index. Die Pipe hält keinen Zustand über Aufrufe hinweg, der die Wahl beeinflusst: Ein neuer
  Chat ohne Wahl und ohne Nennung bekommt die Rückfrage, auch direkt nach einem Chat mit
  gewähltem Spiel. Jede Antwort der Pipe bleibt beim späteren Weiterschreiben des Chats gültig:
  Das Spiel, das die Pipe für eine Nachricht verwendet hat, ist auch das, das die Auswertung des
  Verlaufs für diese Stelle später ergibt (gleicher Katalog vorausgesetzt).
  *Detektor:* (a) Dieselbe Pipe-Instanz: Chat 1 „Wie verdiene ich Geld in Food Chain Magnate?“
  → FCM; danach Chat 2 nur „Und wie endet das Spiel?“ → Rückfrage, 0 LLM-Aufrufe. (b)
  Eigenschaftstest mit festem Seed über 500 Chats à bis zu 12 Nutzer-Nachrichten aus einem
  Vorrat (Fragen ohne Nennung, mit einer/zwei Nennungen markierter und nicht markierter Spiele,
  Namensnachrichten, ausdrückliche Wahlen, Formen (a), Vorschlags- und (c)-Antworten): Jede
  Assistant-Nachricht erzeugt der Test aus dem Ergebnis von `spiel_im_chat` für den Verlauf bis
  dahin (Antwort mit Marker `[Spiel=<Name>]`, bei einem Wechsel nach REQ-SPF-9 mit der
  Ansage-Zeile davor, bzw. die Rückfrage-/Meldungstexte der Pipe). Nach
  jeder Antwort mit Marker G hängt der Test „Und wie endet es?“ an: Ergebnis ist G. Kein
  Gegenbeispiel; die Zahl der geprüften Paare steht in der Testausgabe.
  *Mutationsprobe:* Spiel in einem Pipe-Attribut zwischengespeichert und bevorzugt → (a) rot;
  Freitext-Wahl im Verlauf nur für die letzte Nachricht ausgewertet → (b) rot.

### C. Messung und Laufzeit

- **REQ-SPF-14** — *If/Then, ohne Markierung bleibt D'*
  Wenn kein Spiel markiert ist, dann ist jedes Ergebnis von `spiel_im_chat` und jede Antwort der
  Pipe gleich zum Stand `1e3a5c0`. Die bestehenden Tests in `test_chat.py` und
  `test_pipe_index.py` laufen mit unmarkierten Katalogen weiter grün, insbesondere
  `TestKeineErkennungImFreitext`, `TestExpliziteWahl`, `TestRueckfrage`, `TestLaufzeit`,
  `test_spielname_im_freitext_legt_nichts_fest`, `test_nur_ein_name_ohne_rueckfrage`,
  `test_wahl_gilt_bis_zur_naechsten`. Docstrings und Kommentare, die „nie im Freitext“ sagen,
  werden angepasst (Abschnitt D); die Suchmuster von `test_zu_alte_schnittstelle` und
  `test_fehlende_funktion` dürfen nachgezogen werden (REQ-SPF-17). Die Mutationen DW1 bis DW9
  und KR25 werden weiter gefangen; verschiebt die Umsetzung eine Zielzeile, wird nur das
  Suchmuster nachgezogen und im Commit einzeln genannt. **Neu und verbindlich:** eine Mutation
  **DW1m „jedes Spiel gilt als markiert“** (die Markierung wird beim Lesen ignoriert, alle
  Spiele zählen im Freitext); sie muss gefangen werden.
  *Detektor:* (a) **D'-Referenz:** eine Referenzdatei `chat_referenz.json` hält die Ergebnisse
  von `spiel_im_chat` am Stand `1e3a5c0` fest, erzeugt einmal mit dem Code dieses Stands (der
  Commit nennt das, Erzeuger-Skript wie `pipe_referenz.py --erzeuge`; die Datei enthält
  Eingaben und Ergebnisse, der Test erzeugt keine Eingaben neu): Katalog aus
  `test_chat.py` unmarkiert; jede der 100 Fragen als erste Nachricht und im laufenden Chat nach
  den drei Starts aus `test_laufender_chat_wechselt_nie_ueber_freitext`; dazu die 500 Chats
  des Eigenschaftstests aus REQ-SPF-13 (fester Seed), jeweils jedes Präfix, das auf eine
  Nutzer-Nachricht endet. Der neue Code ergibt mit unmarkiertem Katalog für jeden Eintrag
  denselben Wert; die Testausgabe nennt die Zahl der verglichenen Einträge. (b) Die bestehende
  Suite ist grün. (c) `test_mutationen.py` meldet DW1m, DW1 bis DW9 und KR25 als gefangen,
  keine als `PATCH-VERALTET`. Dass bestehende Assertions nicht geändert wurden, prüft das
  Review des End-PR.
  *Mutationsprobe:* DW1m → (a) und `TestKeineErkennungImFreitext` rot.

- **REQ-SPF-15** — *Performance/Messung, Testkatalog mit Opt-in*
  Mit dem Katalog aus `test_chat.py` (52 Titel) und der Markierung **M** = {Food Chain Magnate,
  Spirit Island, Terraforming Mars, Carcassonne, Codenames, Flügelschlag, Arche Nova,
  Die Quacksalber von Quedlinburg, Kingdomino, Concordia} (je mit den Aliasen des Katalogs)
  gilt für die 100 Fragen aus `FRAGEN`:
  1. Als erste Nachricht: 0 Fragen wählen ein nicht markiertes Spiel, 0 Fragen wählen ein
     markiertes Spiel, das sie nicht nennen. Genau „Wie in Carcassonne, oder?“ → Carcassonne und
     „Hat das was mit Codenames zu tun?“ → Codenames; „Kann ich wie in Dominion Karten kaufen?“
     → kein Spiel (REQ-SPF-4, exakt); die übrigen 97 ergeben dasselbe wie in
     `test_erste_frage_legt_nie_ein_spiel_fest`.
  2. Im laufenden Chat (Start „Spiel: Food Chain Magnate“, „Spiel: Azul“, „Wechsel zu
     Everdell“): die beiden Carcassonne-/Codenames-Fragen wechseln nach REQ-SPF-9 auf
     Carcassonne bzw. Codenames, alle übrigen ergeben dasselbe wie in
     `test_laufender_chat_wechselt_nie_ueber_freitext`.
  3. Trefferquote markierter Spiele, je als erste Nachricht, mit den hier festgeschriebenen
     Listen (vor der Implementierung festgelegt; Änderungen sind eine Spec-Änderung):
     - **Liste A, Pflicht: Treffer** (exakt, Alias, Umlaut, Bindestrich, Wortfolge; folgt aus
       REQ-SPF-4 und -6, jede muss treffen): „Wie punktet man in Food Chain Magnate?“, „Wer beginnt bei FCM?“, „Wie
       geht der Marketingteil in Food Chain?“ → Food Chain Magnate; „Spirit-Island-Regeln zur
       Angst?“ → Spirit Island; „Wie viele Karten in Terraforming Mars?“, „Was kostet ein Projekt
       bei Terraforming?“ → Terraforming Mars; „Wie wertet man Wiesen in Carcassonne?“ →
       Carcassonne; „Wer gibt in Codenames die Hinweise?“ → Codenames; „Wie viele Eier legt man
       in Flügelschlag?“, „Wie viele Eier bei Fluegelschlag?“, „Was ist Wingspan im Deutschen?“
       → Flügelschlag; „Wie baut man Gehege in Arche Nova?“, „Wie funktioniert Ark Nova solo?“
       → Arche Nova; „Was macht die Kreuzspinne bei Quacksalber?“ → Die Quacksalber von
       Quedlinburg; „Kingdomino: wer beginnt?“ → Kingdomino; „Wie endet Concordia?“ → Concordia;
       „Was kostet Werbung bei Food-Chain-Magnate?“ und „Wie funktioniert Angeln in Food Chain
       Magnat?“ (der Alias „Food Chain“ steht exakt darin) → Food Chain Magnate (18 Fragen; die
       beiden letzten standen bis Fassung 4a in Liste B).
     - **Liste B, Pflicht: keine Nennung** (Tippfehler, Beugung; E7): „Wie in Carcasonne?“,
       „Wie viele Karten in Terraformin Mars?“, „Was ist Spirit Iland?“, „Gehege in Arche
       Nowa?“, „Wie geht Kingdomio?“, „Concordias Ende?“, „Wer gewinnt in Codename?“,
       „Fluegelschlags Eier?“, „Wann explodiert der Kessel bei den Quacksalbern von
       Quedlinburg?“ (9 Fragen). Jede ergibt als erste Nachricht `("frage", None, 0, None)`
       wie nach D'. Die Testausgabe nennt „ohne Nennung x/9“; Vorabwert 9/9 (unscharf zum
       Vergleich 9/9 mit Nennung).
     - **Gegenfälle, Pflicht** (kein Spiel): „Carcassonneregeln?“ (G3), „Kann ich wie in Dominion
       Karten kaufen?“ (früher REQ-SPF-5), „Wie viel Mars-Geld?“, „Ist das Konkordanz?“, „Welche Nova?“,
       „Code?“.
     Für alle drei Listen gilt hart: keine Frage wählt ein **anderes** als das genannte Spiel
     (Fehlzuordnung = roter Test).
  *Detektor:* neue Testklasse in `test_chat.py` mit den Soll-Listen 1 bis 3.
  *Mutationsprobe:* unscharfe Erkennung an (Fassung 4a) → Liste B rot (Vorabwert 9/9 mit
  Nennung); dieselbe mit Schwelle 0,7 → zusätzlich Gegenfälle oder Punkt 1 rot; nur
  Einzelwörter statt Wortfolgen → Liste A rot („Food Chain“, „Terraforming Mars“ u. a.).

- **REQ-SPF-16** — *Performance, Laufzeit der Auswertung* (Budgets: Annahme A14; in Fassung 5
  gesenkt)
  Gemessen wird `spiel_im_chat` (bzw. die Funktion, die es ersetzt) ohne Netz, Maximum über
  5 Läufe:
  1. ohne Markierung: `TestLaufzeit.test_250_spiele_500_nachrichten` unverändert, < 50 ms;
  2. 250 Spiele, davon 10 markiert (je 2 Schreibweisen), Chat mit 100 Nachrichten
     (50 Nutzer-Nachrichten, je der 25-Wort-Satz aus `TestLaufzeit`, die erste eine
     ausdrückliche Wahl): ≤ 50 ms (bis Fassung 4a 100 ms);
  3. 250 Spiele, davon 20 markiert, 500 Nachrichten wie in `TestLaufzeit`: ≤ 100 ms (bis Fassung 4a
     1000 ms).
  Die README nennt für 2 und 3 „typisch“ und „max“.
  *Detektor:* Laufzeittests in `test_chat.py` mit `assertLess(max(zeiten), …)` und Ausgabe von
  typisch/max.
  Beleg der Budgets (Fassung 5): `vorabmessung.py` (A22) misst die exakte Erkennung (E7) samt
  Verdrängung (REQ-SPF-18) und E6 im Maximum mit 4,4 ms (Fall 2) und 21,2 ms (Fall 3, typisch
  21,0 ms) auf dem Mac des Betreibers. Die Budgets 100/1000 ms von Fassung 4a waren allein durch
  die unscharfe Suche begründet (optimierter Prototyp 81/780 ms); mit E7 kostet eine Nachricht
  nur das Nachschlagen ihrer Wortfolgen. Behielte die Spec die alten Budgets, bliebe eine
  Verlangsamung um mehr als das Zehnfache unbemerkt. Die neuen Budgets lassen dem Prototyp etwa
  den Faktor 10 (Fall 2) bzw. 4,7 (Fall 3) für den übrigen Aufwand von `spiel_im_chat` und für
  einen langsameren Rechner; Fall 2 entspricht damit dem Budget von Fall 1. Die Umsetzung von
  Fassung 4a (`9c2275f`, unscharf) maß mit dem ganzen `spiel_im_chat` 18 ms und 160 ms; Fall 3
  läge damit über dem neuen Budget. Das ist eine Nebenwirkung, kein Detektor für E7 (den
  liefern REQ-SPF-4 und -15). **Die Umsetzung weist die Budgets an `rag.chat_nennungen` und
  `spiel_im_chat` selbst nach**: Der Bericht der Implementierung nennt für Fall 2 und 3 typisch
  und max der Laufzeittests auf demselben Rechner, auf dem `vorabmessung.py` lief, neben den
  Prototyp-Zahlen. Wer die Budgets auf einem anderen Rechner prüft, misst dort den Prototyp mit
  demselben Skript; ein verfehltes Budget ist ein roter Test, keine Lockerung.
  *Mutationsprobe:* keine (Laufzeit).

- **REQ-SPF-17** — *Architektur, Schnittstelle und Testdaten*
  Die Pipe verlangt ein `rag.py`, das die Markierung kennt: `rag.SCHNITTSTELLE` und
  `MIN_SCHNITTSTELLE` steigen auf 11, jede neue von der Pipe benutzte Funktion steht in
  `_RAG_INDEX_WEG`; ein älteres `rag.py` im Mount ergibt die bestehende klare Meldung statt
  eines `AttributeError`. Tests brauchen weder Ollama noch Open WebUI noch Netz und lesen keine
  echten Daten (`testumgebung.py` zuerst); die Namen der live markierten Spiele, Inhalte ihrer
  `spiel.json` und Regeltexte erscheinen in keinem Testdatum. Testkataloge bestehen aus den
  öffentlichen Titeln des `test_chat.py`-Katalogs, den Spielen der bestehenden Pipe-Fixtures
  (Food Chain Magnate, Brass) oder erfundenen Titeln.
  *Detektor:* `test_zu_alte_schnittstelle`, `test_fehlende_funktion` (bestehend, nur
  Suchmuster nachgezogen: `"SCHNITTSTELLE = 10"` wird `"SCHNITTSTELLE = 11"`, die Signatur von
  `spiel_im_chat` nur falls sie sich ändert; Assertions unverändert) grün; neuer Test: Kopie von `rag.py` mit
  `SCHNITTSTELLE = 10` → Meldung „passt nicht zu dieser Pipe“ mit „Schnittstelle 10“, kein
  `AttributeError`. Suite grün mit `OLLAMA_URL=http://127.0.0.1:9`. Herkunft der Testdaten prüft das Review.
  *Mutationsprobe:* `MIN_SCHNITTSTELLE` bleibt 10 → Test mit `SCHNITTSTELLE = 10` rot.

### D. Änderung gegenüber D' (REQ-Delta)

D' ist keine `.specify`-Spec und hat keine REQ-IDs; geändert wird, was ihre Kommentare, Tests
und Mutationen festhalten:

| D'-Regel (Ort) | Künftig | Für |
|---|---|---|
| „keine Erkennung von Spielnamen im Freitext, auch nicht in der ersten Nachricht“ (`rag.py:859–861`, `test_chat.py` Docstring, README :750) | gilt weiter für nicht markierte Spiele; markierte nach REQ-SPF-4 und -6 bis -11 (REQ-SPF-5 gestrichen) | nur markierte |
| „Eine reine Namensnachricht ohne Rückfrage ist eine gewöhnliche Frage im aktuellen Spiel“ (`rag.py:880`) | Namensnachricht eines markierten Spiels ist eine Wahl ohne Frage (REQ-SPF-10) | nur markierte |
| „Ein Name in einer Frage (‚Und bei Azul?‘) … wechselt nicht“ (README :777) | Nennung eines anderen markierten Spiels → Wechsel mit Ansage (REQ-SPF-9, E2) | nur markierte |
| Rückfragen-Kette (a)–(d) (`rag.py:867–877`) | unverändert; Freitext wirkt nur auf (c) (REQ-SPF-11) | alle |
| Ohne Wahl: `STANDARD_SPIEL`, einziges Spiel, sonst Rückfrage (README :780) | davor die eindeutige Nennung (REQ-SPF-6, -12) | nur markierte |
| `SCHNITTSTELLE = 10` (`rag.py:881`, `openwebui_pipe.py:49`) | 11 (REQ-SPF-17) | — |

Unverändert und weiter verbindlich: alle bestehenden Tests in `test_chat.py` und
`test_pipe_index.py` mit ihren Sollwerten (REQ-SPF-14, Wirkung über die D'-Referenz
`chat_referenz.json`), DW1 bis DW9 und KR25; neu DW1m „jedes Spiel gilt als markiert“. Zu ändern sind Kommentarblock `rag.py:858–880`, Docstring
`_spiel_aus_verlauf` (`openwebui_pipe.py:522–527`), Docstring von `test_chat.py` und von
`TestChatVerlauf` und der README-Abschnitt (`README.md:750–785`): Sie sagen heute „nie im
Freitext“ und müssen die Markierung nennen.

### D2. REQ-Delta Fassung 5 gegen Fassung 4a (E7, für den PR-Body)

| REQ / Abschnitt | Änderung |
|---|---|
| REQ-SPF-4 | **geändert:** nur exakte Nennung; Längenregel und Schwellen entfallen; neue Detektoren für Tippfehler und fremde Titel (Felsensage, Domiinon, Stone Age, Stonesage, Bras Birmingam) → keine Nennung, D'-Verhalten; Mutation „unscharf wieder an“ |
| REQ-SPF-5 | **gestrichen** (Sperre für unscharfe Nennungen, ohne Gegenstand); Dominion-Fall bleibt Gegenfall in REQ-SPF-15 |
| REQ-SPF-6 | Detektor: „Food Chain Magnet“ trifft exakt über den Alias, „Fod Chian Magnet“ → Rückfrage |
| REQ-SPF-7 | **geändert:** keine unscharfen Treffer fast gleichauf; „Bras“ → keine Nennung statt Rückfrage mit beiden (A27 gestrichen); e5-Fälle 14/14 |
| REQ-SPF-9 | **geändert:** Wechsel nur bei exakter Nennung; „Bras Birmingam“ im FCM-Chat → FCM ohne Ansage (vorher Wechsel) |
| REQ-SPF-10 | Namensnachricht nur exakt; Detektor „Bras“ allein → Rückfrage |
| REQ-SPF-15 | **geändert:** Liste A 18 Pflichttreffer (zwei aus Liste B übernommen, exakt über Bindestrich bzw. Alias), Liste B Pflicht „keine Nennung“ 9/9 statt Messwert 11/11 |
| REQ-SPF-16 | **geändert:** Budgets Fall 2 100 → 50 ms, Fall 3 1000 → 100 ms |
| REQ-SPF-18 | Verweis auf REQ-SPF-5 entfernt, Mutation zu A26 entfällt, Detektor (7) Tippfehler im längeren Titel |
| Annahmen | A4, A5, A26, A27 gestrichen; A12, A14, A18, A23, A24 angepasst; A29, A30 neu |
| Grenzen, Folge-Issues | G4 aufgelöst, G3 und G12 neu gefasst; F3 entfällt, F4 neu |
| REQ-SPF-19 (Fassung 5a, E8) | **neu:** Warnung in `rag.py index`, wenn eine Schreibweise eines markierten Spiels als kürzere Wortfolge in einer Schreibweise eines anderen Spiels steckt; Ausgabezeile, kein Fehler, kein Neu-Einbetten |
| Fassung 5a, sonst | REQ-SPF-4 Mutationsprobe (Hinweis Domiinon), REQ-SPF-6 Detektor klargestellt, REQ-SPF-18 Kopf; A29 entschieden (E8), A31 neu |

Unverändert: REQ-SPF-1 bis -3, -8, -11 bis -14, -17, die D'-Referenz ohne Markierung, die
Ansage (E2) und die ausdrückliche Wahl samt Vorschlägen.

### E. Längster Titel gewinnt (E5)

- **REQ-SPF-18** — *If/Then, längerer Titel im Index verdrängt enthaltene kürzere Nennungen* (E5;
  Abgrenzung: Annahmen A23 bis A25, A28, A29; Warnung im Indexlauf: REQ-SPF-19)
  Wenn Wörter einer Nachricht exakt eine Schreibweise (Name, Alias oder `spiel_id`) eines Spiels
  B im Index bilden, markiert oder nicht, dann zählt keine Nennung eines anderen Spiels A, deren
  Wortfolge **ganz** in dieser Wortfolge liegt und kürzer ist. Das gilt für exakte Nennungen
  (andere Nennungen gibt es seit E7 nicht). Ist B nicht markiert, wählt
  seine Nennung selbst nichts (Opt-in); die Nachricht verhält sich dann, als nennte sie A nicht.
  Unverändert bleiben: gleiche Wortfolge für zwei Spiele (gemeinsame Schreibweise, mehrdeutig
  nach REQ-SPF-7 einschließlich nicht markierter, E6),
  nur teilweise überlappende Wortfolgen (beide exakten Nennungen zählen) und alle Wege ohne
  Markierung (REQ-SPF-14).
  *Detektor:* (1) Pipe-Test (`TestChatVerlauf`-Aufbau mit dem dritten Spiel „Brass: Lancashire“
  wie in `test_mehrdeutig_fragt_nach`), nur Brass: Birmingham (Alias „Brass“) markiert: neuer
  Chat „Wie viel Geld gibt es bei Brass: Lancashire?“ → Rückfrage, 0 LLM-Aufrufe; „Spiel: Brass:
  Lancashire“, Bestätigung, dieselbe Frage → Antwort ohne Ansage, Fußzeile „*Quelle: Brass:
  Lancashire,“; „Spiel: Brass: Lancashire“, Bestätigung, „Brass: Lancashire“ → wie D' eine
  gewöhnliche Frage in Lancashire (Fußzeile Lancashire, keine Ansage, kein „Ok, ab jetzt“);
  „Wie viel Geld gibt es bei Brass?“ → Rückfrage mit Brass: Birmingham und Brass: Lancashire
  (E6, gemeinsamer Alias; REQ-SPF-7), mit Lancashire **ohne** den Alias „Brass“ → Brass:
  Birmingham. **Gegenprobe:** Lancashire aus dem
  Index entfernt (neu bauen) → „Wie viel Geld gibt es bei Brass: Lancashire?“ → Antwort aus
  Birmingham (zeigt, dass der Test den Fall erreicht). (2) `spiel_im_chat`, Katalog „Food Chain
  Magnate“ (Aliase „FCM“, „Food Chain“, markiert) und „Food Chain Island“ (nicht markiert):
  „Wie endet Food Chain Island?“ → `("frage", None, 0, None)`; im Chat nach „Spiel: Food Chain
  Island“ → Food Chain Island ohne Wechsel. Gegenprobe ohne „Food Chain Island“ im Katalog →
  Food Chain Magnate. (3) Beide markiert, „Everdell“ und „Everdell: Pearlbrook“ (Alias
  „Pearlbrook“): „Wie geht Everdell: Pearlbrook?“ → Everdell: Pearlbrook, keine Rückfrage.
  (4) „7 Wonders“ markiert, „7 Wonders: Duel“ nicht: „Wer beginnt bei 7 Wonders Duel?“ → keine
  Nennung. (5) Teilweise Überlappung: „Food Chain Magnate“ markiert, erfundenes „Magnate
  Island“ nicht: „Ist Food Chain Magnate Island ein Spiel?“ → Food Chain Magnate. (6) Ohne
  Markierung: D'-Referenz (REQ-SPF-14) unverändert. Fälle 2 bis 5 stehen mit Sollwerten in
  `vorabmessung.e5()` (14 Fälle, 14/14). (7) Tippfehler im längeren Titel verdrängt
  nicht (A29, G12): nur Brass: Birmingham (Alias „Brass“) markiert, Lancashire ohne den Alias:
  „Wie viel Geld gibt es bei Brass Lancashir?“ → Brass: Birmingham (exakte Nennung „Brass“);
  mit gemeinsamem Alias „Brass“ → beide genannt, Rückfrage (E6).
  *Mutationsprobe:* Verdrängung nur durch markierte Spiele → (1) und (2) rot, (3) bleibt grün;
  Verdrängung ganz weg → (1) bis (4) rot; Verdrängung auch bei teilweiser Überlappung → (5)
  rot.

### F. Warnung im Indexlauf (E8)

- **REQ-SPF-19** — *When, Warnung bei enthaltener Schreibweise eines markierten Spiels* (E8;
  Abgrenzung und Festlegungen: Annahme A31)
  Wenn `rag.py index` läuft, dann prüft es nach der Übernahme der Markierungen **alle** Spiele
  im Index (nicht nur die im Lauf bearbeiteten): Liegt eine Schreibweise (Name, Alias,
  `spiel_id`) eines markierten Spiels M als echte, kürzere Wortfolge in einer Schreibweise eines
  anderen Spiels B im Index (B markiert oder nicht), und trägt B diese Schreibweise nicht selbst,
  dann gibt der Lauf je Paar (M, B) genau eine Zeile aus. Wortfolge heißt wie im Chat (Begriffe
  „Wort“ und „Wortfolge“, verglichen nach `chat_norm`): „Brass“ liegt in „Brass: Lancashire“,
  „Go“ nicht in „Gorilla Kings“. Die Zeile beginnt mit `Warnung:`, nennt M und B mit Namen,
  jede betroffene Schreibweise in `chat_norm`-Form (etwa `brass`), dass ein Tippfehler im
  längeren Titel M wählt, und die Abhilfe: die Schreibweise bei M entfernen (oder M nicht
  markieren) oder sie bei B ebenfalls eintragen, dann ergibt die Nennung die Rückfrage (E6).
  Die Warnung ist nur eine Ausgabezeile: Exit-Code, Status der Spiele, Embeddings,
  Fingerprints und das Verhalten der Pipe sind dieselben wie ohne sie; sie ist kein
  `KonfigFehler`. Ohne markiertes Spiel gibt es keine Warnung. Ein Spiel, dessen Lauf mit
  `KonfigFehler` endet, zählt mit seinem bisherigen Indexeintrag.
  *Detektor:* Index in einem Temp-Verzeichnis bauen (Embedding-Attrappe), dann
  `im_freitext` setzen und `aktualisiere_index` bzw. `cmd_index` erneut laufen lassen; geprüft
  werden die Ausgabe (Zeilen mit `Warnung:`), der Rückgabewert und die Embedding-Aufrufe des
  zweiten Laufs.
  (1) Brass: Birmingham (Alias „Brass“, markiert) und Brass: Lancashire (ohne Alias, nicht
  markiert) → genau eine Warnzeile, sie enthält „Brass: Birmingham“, „Brass: Lancashire“ und
  `brass`; Rückgabe/Exit-Code 0, 0 Embedding-Aufrufe, beide Spiele „aktuell“.
  (2) Gegenprobe Lancashire nicht im Index → keine Zeile mit `Warnung:`.
  (3) Gegenprobe Birmingham nicht markiert → keine Warnung.
  (4) Gemeinsamer Alias „Brass“ bei beiden, nur Birmingham markiert → **keine** Warnung
  (festgelegt, A31: dort fragt der Chat schon nach, E6).
  (5) Beide markiert, Lancashire ohne Alias → eine Warnung für das Paar (Birmingham,
  Lancashire); keine für (Lancashire, Birmingham).
  (6) „Go“ markiert, „Gorilla Kings“ im Index → keine Warnung (kein ganzes Wort).
  (7) „Everdell“ markiert, „Everdell: Pearlbrook“ im Index → Warnung mit `everdell`.
  Sollwerte (1) bis (7) als Prototyp in `vorabmessung.warnfaelle()` (7/7).
  *Mutationsprobe:* Warnung entfernt → (1), (5), (7) rot; Warnung nur bei nicht markiertem B →
  (5) rot; Ausnahme für die gemeinsame Schreibweise entfernt → (4) rot; Teilzeichenkette statt
  Wortfolge → (6) rot; Warnung als `KonfigFehler` oder Exit-Code ≠ 0 → Rückgabe-Assertion in
  (1) rot.
  *Laufzeit:* nur im Indexlauf, nicht in der Pipe; kein Budget (A31). Prototyp: 250 Spiele,
  20 markiert, typisch 34 ms, max 34 ms (Mac des Betreibers).

## Offene Entscheidungen

Keine. O1 bis O3 aus Fassung 1 und 2 sind entschieden (E2 bis E4), die übrigen Vorlagen durch
E5 bis E8; die in Fassung 5 für den Spec-Kritiker vermerkte Stelle A29 hat Tobias mit E8
entschieden.

## Entscheidungen des Menschen

- **E1 Gedächtnis nur im Chat** (Tobias, 2026-12-23, im Chat, Antwort „ja“ auf den Vorschlag):
  Bei allgemeinen Fragen gilt das zuletzt gewählte Spiel des Chats, getragen vom Verlauf wie
  heute; kein Gedächtnis über Chats hinweg (unsichtbarer Zustand); ein neuer Chat beginnt ohne
  Wahl, also mit der Rückfrage (REQ-SPF-8, -13). Die Vergleichsfrage blieb ausdrücklich offen
  (O1).
- Tobias, 2026-12-23, im Chat, Antwort „O1 D, O2 A, O3 A“ auf die Vorlage nach Runde 2 des
  Spec-Kritikers (O1 mit A Rückfrage, B Wechsel, C kein Wechsel; D ist die in der Vorlage
  ergänzte Variante „Wechsel mit sichtbarer Ansage“, in Fassung 2 nicht beschrieben). Die Nummerierung E2 bis E4 folgt auf E1.
- **E2 Anderes markiertes Spiel im laufenden Chat (O1 → D):** Nennt eine Nachricht im laufenden
  Chat eindeutig ein anderes markiertes Spiel, wird gewechselt und der Wechsel sichtbar
  angesagt (erste Zeile der Antwort, Rückweg „Spiel: <X>“), danach Antwort aus dem neuen Spiel
  mit Fußzeile; die neue Wahl gilt für den Rest des Chats. Gilt für Vergleichsfragen und klare
  Wechsel gleichermaßen (REQ-SPF-9; A19 bis A21). Der Zusatz „auch bei unscharfer Nennung“
  von Fassung 3 ist durch E7 überholt: gewechselt wird nur bei exakter Nennung.
- **E3 Name im Freitext nach einer Rückfrage (O2 → A):** D' (a) bis (d) gelten zuerst; der
  Freitext wirkt nur auf eine neue Frage (c), und dann wird diese beantwortet (REQ-SPF-11).
- **E4 Nur der Name als Nachricht (O3 → A):** Eine Namensnachricht eines markierten Spiels ist
  eine Wahl ohne Frage („Ok, ab jetzt X.“), auch im laufenden Chat (REQ-SPF-10).
- **E5 Längster Titel gewinnt** (Tobias, 2026-12-23, im Chat, „mach A“, auf die Vorlage zum
  Befund der Code-Kritik Runde 2): Steht eine Schreibweise eines Spiels im Index (markiert oder
  nicht) in der Nachricht, verdrängt sie alle Nennungen, deren Wortfolge ganz in ihr liegt. Eine
  Nennung eines nicht markierten Spiels wählt dabei selbst nichts (Opt-in bleibt), sperrt aber
  die enthaltene kürzere. Damit wählt „Everdell: Pearlbrook“ bei beiden markiert Pearlbrook
  (früher G8/F2) (REQ-SPF-18).
- **E6 Gemeinsame Schreibweise mit einem nicht markierten Spiel** (Tobias, 2026-12-23, im Chat,
  „B“, auf den Befund aus Runde 3 des Spec-Kritikers): Eine Schreibweise, die ein markiertes und
  ein nicht markiertes Spiel teilen, ist mehrdeutig: Rückfrage mit beiden Spielen als
  Vorschlag, wie bei „Spiel: Brass“ im selben Index; im laufenden Chat ebenso Rückfrage, kein
  stiller Verbleib, kein Wechsel. Markieren darf nie schlechter sein als D'. Betreiberhinweis:
  Wer nur das markierte Spiel meint, entfernt den gemeinsamen Alias beim anderen (REQ-SPF-7,
  -10, -18; A27 ist mit E7 gestrichen).
- **E7 Im Freitext nur exakt** (Tobias, 2026-12-23, im Chat, „A“, auf die Vorlage nach Runde 3
  der Code-Kritik): Im Freitext zählt ein Spiel nur, wenn eine Wortfolge exakt einer
  Schreibweise entspricht (nach der bestehenden Normalisierung `chat_norm`). Keine
  Tippfehler-Toleranz im Freitext; ein falsch geschriebener Name ist keine Nennung, die
  Nachricht läuft nach D' (neuer Chat: Rückfrage; laufender Chat: bisheriges Spiel). Die
  ausdrückliche Wahl (`Spiel: X`, Antworten auf Rückfragen) bleibt wie in D' (`ordne_spiel` mit
  Vorschlägen) und ist nicht Teil der Änderung. Anlass: Drei Code-Kritiken verwarfen die
  Umsetzung, zwei an der unscharfen Erkennung (Runde 1: „Stone Age“ → Stonesaga; Runde 3: die
  Sperre REQ-SPF-5 ließ einen falsch geschriebenen markierten Erweiterungstitel nie unscharf
  treffen, „Brass Lancashir“ → Birmingham, in einem Katalog mit 32 Erweiterungen 76 von 96
  Fällen beim Grundspiel; G12 nachweislich falsch; „Domiinon“ → Kingdomino in 392 von 392
  Fällen, weil unscharfe Kandidaten nur aus markierten Spielen kamen). Exakte Nennungen, die
  D'-Identität ohne Markierung und die Ansage bestätigten alle Kritiker. Tippfehler-Toleranz im
  Freitext wird eine eigene Spec (F4). Den Fall „Brass Lancashir“ löst E7 nicht: dort ist
  „Brass“ eine exakte Nennung von Birmingham (A29, G12). (REQ-SPF-4, -5 gestrichen, -6, -7, -9,
  -10, -15, -16, -18; Abschnitt D2.)
- **E8 Tippfehler im längeren Titel: Chat bleibt, Indexlauf warnt** (Tobias, 2026-12-23, im
  Chat, „ok, b“, auf die offene Entscheidung zu A29 aus Runde 4 des Spec-Kritikers: „Brass
  Lancashir“ → Birmingham widerspricht E6 „Markieren darf nie schlechter sein als D'“): Das
  Chat-Verhalten bleibt wie in Fassung 5 (A29). Dazu meldet `rag.py index` jede Schreibweise
  eines markierten Spiels, die exakt als Wortfolge in einer längeren Schreibweise eines
  anderen Spiels im Index liegt, je Paar mit beiden Spielen, der Schreibweise und der Abhilfe
  (Alias entfernen oder beim anderen Spiel ebenfalls eintragen → Rückfrage nach E6). Die
  Warnung ist eine Ausgabezeile, kein Fehler, Exit-Code unverändert, kein Neu-Einbetten
  (REQ-SPF-19, A31).

## Annahmen

- **A1 Feld `im_freitext`, nur `true` markiert:** Name aus dem Vorschlag des Issues. Andere
  Werte sind ein Fehler statt still „wahr“ oder „falsch“, weil ein `"ja"` sonst je nach Lesart
  ein Spiel markieren oder nicht markieren würde. Geprüft in `rag.py index`
  (`aktualisiere_spiel`/`_aktualisiere_buecher`), nicht in `lies_spiel`: Ingest und `einlesen.py`
  lesen `spiel.json` auch und sollen an einem Feld, das sie nicht brauchen, nicht abbrechen.
- **A2 Markierung im Index, nicht zur Laufzeit aus `spiel.json`:** Die Pipe liest Name und Aliase
  heute nur aus dem Index (`spiele_im_index`), und ein Betrieb mit nur der Indexdatei ist
  getestet. Die Markierung folgt demselben Weg (neue Spalte über `_NEUE_SPALTEN`). Folge: wirksam
  erst nach `rag.py index` (G1), wie ein neuer Alias heute.
- **A3 Markierung je Spiel, nicht je Schreibweise; Ausgabezeile in `rag.py index`:** Das Issue
  spricht von „Name/Aliase“ eines markierten Spiels. Ein Spiel mit einem Allerweltsalias wird
  entweder nicht markiert oder der Alias wird entfernt. Die Ausgabezeile „im Freitext“ mit allen
  wirksamen Schreibweisen (REQ-SPF-2) verlangt das Issue nicht; sie ist die Stelle, an der der
  Betreiber einen gefährlichen Alias sieht, bevor er im Chat wirkt, und kostet eine Zeile je
  markiertem Spiel. Der Smoke prüft sie.
- **A4** *gestrichen in Fassung 5 (E7):* Längenregel im Freitext; ohne unscharfe Nennung
  gegenstandslos.
- **A5** *gestrichen in Fassung 5 (E7):* Vorrang exakt vor unscharf (REQ-SPF-5); ohne unscharfe
  Nennung gegenstandslos.
- **A6 Nicht markierte Nennungen zählen nicht, auch neben einer markierten:** „Wie endet das
  Spiel in Stonesaga?“ nennt das nicht markierte „Das Spiel“ und das markierte Stonesaga; zählte
  das nicht markierte mit, käme eine Rückfrage, und das Opt-in schützte nicht mehr vor den
  Allerweltsnamen. Folge: „Ist Stonesaga wie Azul?“ (Azul nicht markiert) wählt Stonesaga.
  Eine Ausnahme regelt E5 (REQ-SPF-18): Ein nicht markierter Titel wählt nichts, verdrängt aber
  eine markierte Nennung, die ganz in ihm liegt. Eine zweite regelt E6 (REQ-SPF-7): Teilt ein
  nicht markiertes Spiel eine getroffene Schreibweise, zählt es für die Mehrdeutigkeit mit.
- **A7 Ausdrückliche Wahl geht vor:** `Spiel: X: <Frage>` ist die stärkste Aussage des Nutzers;
  eine Nennung in `<Frage>` ist dort Inhalt (REQ-SPF-12 (2)).
- **A8 `STANDARD_SPIEL` nachrangig:** Das Valve ist ein Rückfall für „keine Angabe“; eine
  Nennung ist eine Angabe. Live ist es leer, die Regel wirkt nur, wenn es wieder gesetzt wird.
- **A9 Text der Rückfragen:** Alle neuen Rückfragen beginnen mit `RUECKFRAGE` und folgen der
  bestehenden Form für Mehrdeutiges (`openwebui_pipe.py:549`: „Meintest du X oder Y? Schreib zum
  Beispiel „Spiel: X“.“), damit D' (a)/(d) sie als Rückfrage erkennt und die Antwort die
  richtige Frage beantwortet.
  Die Rückfrage ohne Wahl (`openwebui_pipe.py:364`) bleibt wörtlich, wie sie ist.
- **A10 Wortgrenzen:** Bindestrich und Apostroph trennen Wörter, damit „Stonesaga-Regeln“ und
  „Aeon's End“ treffen; ein zusammengeschriebenes Kompositum („Stonesagaregeln“) trifft nicht
  (G3). Groß-/Kleinschreibung, Umlautschreibung und Akzente wie `chat_norm`.
- **A11 Gesucht wird mit dem unveränderten Text:** Der Spielname bleibt in der Suchanfrage; ein
  Herausschneiden wäre eine Änderung des Retrievals und nicht verlangt.
- **A12 Testmarkierung M:** zehn öffentliche, im Katalog unverwechselbare Titel; zwei davon
  (Carcassonne, Codenames) kommen in den 100 Fragen vor, einer (Kingdomino) liegt nahe einem
  nicht markierten (Dominion; bis Fassung 4a der Vorrangfall von REQ-SPF-5, jetzt Gegenfall).
  So prüft der Katalog Treffer und Gegenfälle.
- **A13 Eigenschaftstest statt Einzelfälle für die Konsistenz (REQ-SPF-13):** Die Regeln aus D'
  und dieser Spec greifen über Rückfragen ineinander; Einzelfälle hätten die Ketten nicht
  abgedeckt, für die D' mindestens sieben Kritikrunden gebraucht hat (`rag.py:859`: „präzisiert in Runde 6 und 7“). Fester Seed, damit rot
  reproduzierbar ist.
- **A14 Budgets REQ-SPF-16:** Fall 2 entspricht einem langen echten Chat mit mehr markierten
  Spielen als live (6 im Index); Fall 3 ist die Grenzlast aus `TestLaufzeit`. Die Zahlen sind
  am Prototyp belegt (Grundlage), nicht aus einer Umsetzung abgeleitet. Fassung 5 senkt sie auf
  50 ms und 100 ms: Die 1000 ms von Fassung 4a waren nur durch die unscharfe Suche nötig, und
  ein großzügiges Budget verdeckt Verlangsamungen. Die Pipe wartet danach Sekunden auf das LLM;
  auch die alten Budgets wären kein Ausfall gewesen.
- **A15 Keine Kommandozeilen-Option zum Markieren:** Markiert wird von Hand in `spiel.json` (wie
  `buecher`, `fassungsregeln`); eine Option für `rag.py migriere` ist nicht verlangt.
- **A16 Sprachmodus ohne `spiel` ohne Freitext:** `regelfrage.sprache` lässt die Fußzeile weg
  (`README.md:703`); eine Wahl aus dem Freitext wäre dort unsichtbar, das Issue verlangt aber
  „Sichtbar: Die Fußzeile zeigt …“. Der Sprachweg bleibt deshalb bei D'. Der dokumentierte
  Aufruf von außen (`README.md:697`) nennt `spiel` immer; dann gilt ohnehin REQ-SPF-12 (1).
- **A17 D'-Referenz als Datei:** Tests laufen ohne git (`test_pipe_alt.py`), der Stand
  `1e3a5c0` ist zur Testzeit also nicht ausführbar. Wie `pipe_referenz.json` wird er einmal
  erzeugt und eingecheckt; der Vergleich prüft die Wirkung, nicht den Quelltext der Tests.
- **A19 Wortlaut der Ansage (E2):** `*Gewechselt zu <Y>, vorher <X>. Falls <X> gemeint war:
  „Spiel: <X>: <deine Frage>“.*`, eine Zeile, kursiv wie die Fußzeile, dann eine Leerzeile.
  Sie nennt beide Spiele und den Rückweg mit Frage, weil `Spiel: <X>` allein nur bestätigt und
  die Frage nicht neu beantwortet. Sie beginnt mit `*Gewechselt zu `, also weder mit
  `RUECKFRAGE` noch mit `KEIN_REGELHEFT`: Die nächste Nutzer-Nachricht ist damit kein
  Wahl-Versuch nach D' (a)/(b), und eine Antwort „X“ ist eine Namensnachricht (E4), die
  wechselt, statt nach (d) die Frage vor der Ansage zu beantworten.
- **A20 Ansage nicht an das LLM:** `ohne_fusszeile` (`openwebui_pipe.py:70`) entfernt auf dem
  Index-Weg zusätzlich eine Ansage-Zeile, die **am Anfang** einer Assistant-Nachricht steht
  (verankertes Muster, wie `_FUSSZEILE_INDEX` am Ende). Grund wie bei der Fußzeile: Das Modell
  soll im Verlauf nur seine eigene Antwort sehen; eine Zeile „vorher <X>“ lädt es ein, über X
  zu reden. Nutzertext und Ansagen mitten in einer Antwort bleiben unangetastet.
- **A21 Rekonstruktion aus der Nutzer-Nachricht, nicht aus der Ansage:** `spiel_im_chat` liest
  den Verlauf wie heute aus den Nutzer-Nachrichten und den Rückfragen: Eine Frage-Nachricht mit
  eindeutiger Nennung eines anderen markierten Spiels setzt beim Nachlesen dasselbe Spiel, das
  die Pipe damals verwendet hat (REQ-SPF-13). Die Ansage ist reine Anzeige und wird nicht
  ausgewertet; sonst gäbe es zwei Quellen für dieselbe Wahl, und eine in Open WebUI bearbeitete
  oder neu erzeugte Antwort könnte die Wahl verschieben. Kein Zustand außerhalb des Chats.
- **A22 Vorabmessung als Skript neben der Spec:** `.specify/specs/spiel-freitext/vorabmessung.py`
  statt `messung/`: Es ist ein Beleg dieser Spec (wie `vorabmessung.json` der Specs
  `mehrbuch-bestand` und `einlese-qualitaet`), kein Messwerkzeug des Betriebs. Es macht die
  Budgets aus REQ-SPF-16 und die Listenwerte aus REQ-SPF-15 nachprüfbar, auch für die
  Umsetzungsstation. Deshalb ist die Ersatzregel „der PR nennt die Zahlen“ gestrichen. Das
  Skript liest nur `rag.py` und `test_chat.py`, schreibt nichts und braucht kein Netz.
- **A23 Welche Schreibweisen verdrängen (E5):** alle Schreibweisen jedes Spiels im Index (Name,
  Aliase, `spiel_id`), markiert oder nicht, also dieselbe Menge, die bis Fassung 4a REQ-SPF-5
  sperren ließ. Grund: (1) Aliase tragen echte Titel („Pearlbrook“, „Ark Nova“), sie auszunehmen ließe
  „Brass: Lancashire“ mit einem Alias „Lancashire Brass“ wieder durchrutschen. (2) Die
  Verdrängung kann nur eine markierte Nennung **entfernen**, nie eine erzeugen. Ein
  Allerwelts-Alias eines nicht markierten Spiels wirkt nur, wenn er als längere Wortfolge eine
  markierte Schreibweise ganz enthält, und dann fällt die Nachricht auf D' zurück (Rückfrage
  oder bisheriges Spiel), also auf die sichere Seite. (3) Ohne Markierung gibt es keine
  Nennung, die D'-Referenz und der Eigenschaftstest ändern sich nicht (REQ-SPF-14).
- **A24 Nur echte Enthaltung:** verdrängt wird nur eine Nennung, deren Wortfolge ganz in der
  längeren liegt und kürzer ist. Gleiche Wortfolge zweier Spiele ist eine gemeinsame
  Schreibweise und bleibt mehrdeutig (REQ-SPF-7), seit E6 auch, wenn eines der Spiele nicht
  markiert ist. Teilweise Überlappung („Food Chain Magnate
  Island“ mit einem Spiel „Magnate Island“) verdrängt nicht: Keiner der Titel steckt im anderen,
  beide sind genannt wie bisher. Gehört die längere
  Schreibweise demselben Spiel (Name enthält Alias), ändert sich nichts.
- **A25 Zusammenspiel mit E2, E4 und D':** Die Verdrängung wirkt vor allen Folgeregeln. Eine
  Nachricht, deren einzige Nennung verdrängt ist, ist für E2 (Wechsel), E4 (Namensnachricht) und
  REQ-SPF-6 eine Nachricht ohne Nennung und läuft nach D': „Brass: Lancashire“ allein im
  Lancashire-Chat ist eine gewöhnliche Frage in Lancashire, kein „Ok, ab jetzt“ und kein Wechsel.
  Ausdrückliche Wahl und die Formen (a) bis (d) sind ohnehin exakt und von der Verdrängung nicht
  berührt.
- **A26** *gestrichen in Fassung 5 (E7):* unscharfe enthaltene Nennungen; es gibt keine.
- **A27** *gestrichen in Fassung 5 (E7):* E6 für unscharfe Treffer; es gibt keine. „Bras“ ist
  keine Nennung, die Nachricht läuft nach D'.
- **A28 Verdrängung je Besitzer:** E5 verdrängt eine kürzere Wortfolge für jedes Spiel, dem
  die längere umfassende Schreibweise **nicht** gehört, auch für einen nicht markierten
  Mitbesitzer. „Wie viel Geld gibt es bei Brass Birmingham?“ mit „Brass“ bei Birmingham und
  Lancashire: „Brass“ liegt ganz in „Brass Birmingham“ (Birmingham), Lancashires Anspruch über
  „Brass“ fällt weg, Birmingham bleibt eindeutig. Ohne diese Lesart ergäbe der volle Titel des
  markierten Spiels eine Rückfrage, schlechter als `Spiel: Brass Birmingham` nach D'. Gefunden
  beim Nachziehen des Prototyps (`vorabmessung.e5()`, Fall „Brass Birmingham“).
- **A29 Tippfehler im längeren Titel verdrängt nicht (engste Lesart von E7; in Fassung 5 als
  mögliche offene Entscheidung vermerkt, von Tobias mit E8 bestätigt, dazu die Warnung
  REQ-SPF-19):** E7 sagt „nur exakt“. Die
  Verdrängung (E5, REQ-SPF-18) braucht deshalb die exakte längere Schreibweise. Eine Nachricht
  „Wie viel Geld gibt es bei Brass Lancashir?“ enthält „Brass“ exakt, Birmingham ist markiert
  und trägt den Alias: das ist eine exakte Nennung, und sie wählt Birmingham (im laufenden Chat
  mit Ansage, sichtbar, Rückweg „Spiel: <X>: …“). Allgemein: Ein falsch geschriebener Titel,
  der den Namen eines markierten Grundspiels exakt enthält, landet beim Grundspiel; das ist
  die Klasse aus Runde 3 der Code-Kritik (76 von 96 Fällen beim Grundspiel), und E7 ändert an
  ihr nichts. Die Alternative (unscharfer Abgleich nur zum **Verdrängen** gegen alle Titel im
  Index) wäre wieder eine Ähnlichkeitsschwelle im Freitext, gegen den Wortlaut von E7, und
  gehört zu F4. Nicht gewählt, weil die Entscheidung für Nutzer verschieden ausgeht und nicht
  zu raten ist. Live betrifft die Klasse nach den Namen kein Paar: Keiner der sechs Live-Titel
  (Grundlage) enthält einen anderen (die Aliase sind privat und hier nicht geprüft). Betreiberhinweis: einen kurzen Alias, der im Titel
  eines anderen Spiels steckt, nicht vergeben, oder ihn beim anderen Spiel ebenfalls vergeben
  (dann Rückfrage, E6). Seit E8 sagt ihm das `rag.py index` (REQ-SPF-19).
- **A31 Festlegungen zur Warnung (REQ-SPF-19):** (a) Eigenes REQ statt Teil von REQ-SPF-2:
  REQ-SPF-2 regelt die Übernahme der Markierung ohne Neu-Einbetten und hat eigene Detektoren
  und Mutationen; die Warnung ist eine andere Wirkung (Prüfung über Paare von Spielen) mit
  eigenen Gegenproben. Eine neue ID hält die Zuordnung von REQ-SPF-2 zu Tests und Trace stabil
  und hebt die Neuerung im PR-Body hervor. (b) Keine Warnung bei gemeinsamer Schreibweise
  (B trägt die Schreibweise von M selbst): Dann wählt der Chat nicht still M, sondern fragt
  nach (E6); genau das ist die empfohlene Abhilfe, eine Warnung dort hätte keinen Ausweg. (c)
  B darf markiert sein: Auch dann nennt „Brass Lancashir“ nur M (G12). (d) Geprüft wird über
  alle Spiele im Index, nicht nur die im Lauf bearbeiteten, weil das Paar auch entsteht, wenn
  nur B neu hinzukommt. (e) Wortgrenzen wie im Chat: Die Prüfung braucht die Schreibweisen mit
  ihren Wörtern; der Katalog aus `katalog_aus_index` hat die Wortgrenzen schon verloren
  (`brasslancashire`), die Prüfung arbeitet deshalb auf Name, Aliasen und `spiel_id` aus der
  Tabelle `spiele`. (f) Auch Name und `spiel_id` von M zählen („Everdell“ in „Everdell:
  Pearlbrook“); die Abhilfe ist dann, M nicht zu markieren oder B den Namen von M als Alias zu
  geben. (g) Kein Laufzeitbudget: Die Prüfung läuft einmal je Indexlauf, der ohnehin Dateien
  liest und Sekunden dauert; gemessen am Prototyp 34 ms bei 250 Spielen und 20 markierten.
  (h) Der Katalog aus `test_chat.py` mit Markierung M ergibt keine Warnung; mit allen 52 Spielen
  markiert fünf (7 Wonders/7 Wonders: Duel, Brass, Burgund/Die Burgen von Burgund,
  Everdell/Pearlbrook, Mars/Terraforming Mars), nachgerechnet mit `vorabmessung.warnungen`.
- **A30 Abbruchbudget der Kette nach Fassung 5 (Vorgabe des Koordinators, vor dem Start
  festgelegt):** Nach Fassung 5 folgt höchstens **eine** Runde Code-Kritik. Blockieren darf
  dort nur ein Fehler bei **exakten** Nennungen auf einem realen Nutzungspfad (Open-WebUI-Chat
  mit dem Live-Katalog oder einem Katalog derselben Art, Home Assistant, `rag.py index`) oder
  eine Abweichung von der D'-Referenz ohne Markierung. Alles andere, insbesondere konstruierte
  Kataloge, Tippfehler-Klassen (A29) und Laufzeit jenseits der Budgets aus REQ-SPF-16 in
  erfundenen Grenzlasten, wird als Bekannte Grenze oder Folge-Issue dokumentiert und löst keine
  neue Runde aus.
- **A18 Listen in der Spec:** Die Listen aus REQ-SPF-15 Punkt 3 stehen wörtlich hier, damit die
  Umsetzung sie nicht passend wählen kann. Pflicht sind die exakten Nennungen (Liste A), seit E7
  auch das Ausbleiben einer Nennung bei Tippfehlern und Beugungen (Liste B), und die
  Gegenfälle. Die vom Issue verlangte Trefferquote bei markierten ist damit eine feste Zahl:
  18/18 exakt, 0/9 bei Tippfehlern und Beugungen.

## Abgrenzung (nicht in dieser Spec)

- Welche Live-Spiele markiert werden: Entscheidung des Betreibers in den privaten Daten (Smoke,
  „Nach dem Deploy“).
- Home-Assistant-Weg (`regelfrage.spiel`) und alter Ein-Spiel-Weg: unverändert (REQ-SPF-12).
- Gedächtnis über Chats hinweg (E1).
- Erkennung per LLM oder Klassifikator; Tippfehler-Toleranz und Vorschläge im Freitext (E7, F4).
- Antworten aus zwei Regelheften für Vergleichsfragen (G5).
- Änderungen an den ausdrücklichen Formen von D' (`Spiel: X`, `Wechsel zu X`, (a)–(d)).
- Retrieval, Prompt, Fußzeilenformat.

## Bekannte Grenzen

- **G1** Eine geänderte Markierung wirkt erst nach `rag.py index`; bis dahin arbeitet die Pipe
  mit der Markierung im Index (keine „veraltet“-Meldung, weil sich am Stand nichts ändert).
- **G2** Der Verlauf wird bei jeder Nachricht neu ausgewertet. Ändert sich der Katalog
  (Markierung, neuer Alias, neues Spiel), kann ein alter Chat beim Weiterschreiben ein anderes
  Spiel ergeben als zuvor oder eine Rückfrage bekommen; sichtbar an Fußzeile bzw. Rückfrage.
  Das gilt für Aliase schon heute.
- **G3** Zusammengeschriebene Komposita („Stonesagaregeln“), gebeugte Formen („Stonesagas“,
  „Concordias“) und Tippfehler („Stonesage“) werden im Freitext nicht erkannt (E7); die
  Nachricht läuft nach D' (Rückfrage bzw. bisheriges Spiel). Der Nutzer korrigiert mit der
  richtigen Schreibweise oder `Spiel: X`.
- **G4** *aufgelöst durch E7:* Unscharfe Treffer auf ähnliche Wörter oder fremde Titel („Stone
  Age“ ~ Stonesaga, „in Dominion“ ~ Kingdomino) gibt es nicht mehr. Die Nummer bleibt belegt.
  Verbleibend, exakt: Ein Titel außerhalb des Index, der eine markierte Schreibweise **exakt**
  als Wortfolge enthält (etwa eine nicht indexierte Erweiterung „<Spiel> Legends“), nennt das
  markierte Spiel; verdrängen können nur Titel im Index (REQ-SPF-18). Sichtbar an Fußzeile bzw.
  Ansage.
- **G5** Eine Vergleichsfrage, die zwei markierte Spiele nennt, bekommt eine Rückfrage
  (REQ-SPF-7); eine, die nur das andere Spiel nennt („Ist das wie bei Food Chain Magnate?“ im
  Stonesaga-Chat), wechselt mit Ansage (E2) und wird aus dem anderen Heft beantwortet. Aus zwei
  Heften zugleich antwortet die Pipe nie.
- **G6** Ein neuer Chat kennt das Spiel des vorigen nicht (E1); die erste allgemeine Frage
  bekommt die Rückfrage.
- **G8** *aufgelöst durch E5 (REQ-SPF-18):* Grundspiel und Erweiterung beide markiert →
  „Everdell: Pearlbrook“ wählt die Erweiterung. Die Nummer bleibt belegt.
- **G12** Die Verdrängung braucht die **exakte** längere Schreibweise (A29). Ein Tippfehler im
  längeren, nicht markierten Titel („Wie viel Geld gibt es bei Brass Lancashir?“, Lancashire
  ohne Alias „Brass“) verdrängt nicht; dann wählt das exakte „Brass“ das markierte Brass:
  Birmingham (im laufenden Chat mit Ansage). Ist Lancashire markiert, gilt dasselbe (der
  Tippfehler nennt Lancashire nicht). Teilt Lancashire den Alias „Brass“, ergibt dieselbe
  Nachricht die Rückfrage (E6). Die Fassung 4a beschrieb hier unscharfe Nennungen des längeren
  Titels; die gab es wegen REQ-SPF-5 nie (Code-Kritik Runde 3), seit E7 gibt es sie gar nicht.
  Seit E8 meldet `rag.py index` jedes solche Paar mit Abhilfe (REQ-SPF-19).
- **G7** Die Erkennung prüft Wörter aus Buchstaben und Ziffern; Titel aus Sonderzeichen allein
  oder in nicht-lateinischer Schrift sind nicht getestet.
- **G9** Mit gesetztem `STANDARD_SPIEL` und ohne Wahl im Verlauf wechselt eine Freitext-Nennung
  eines markierten Spiels ohne Ansage: Die Antworten davor kamen aus `STANDARD_SPIEL`, das keine
  Wahl im Verlauf ist; die Pipe zeigt das neue Spiel nur in der Fußzeile (spec-konform nach
  REQ-SPF-6/-9 und A8; live ist `STANDARD_SPIEL` leer).
- **G10** Bei einem Wechsel nach REQ-SPF-9 wertet `chat_wechsel` den Verlauf ein zweites Mal aus
  (ohne die letzte Nachricht), um das vorher gewählte Spiel für die Ansage zu bestimmen. Das
  kostet nur, wenn die letzte Nachricht das Spiel nennt, verdoppelt dann aber die Auswertung:
  vom Kritiker an der Umsetzung nach E7 (`1ce99b7`) gemessen Fall 3 aus REQ-SPF-16 mit Wechsel
  max ~22 ms (der Laufzeittest misst nur `spiel_im_chat`); konstruiert (20 markierte Spiele ×
  11 Schreibweisen, Nachrichten mit 300 Wörtern) ~0,3 s. Die früheren Werte (~324 ms, bis 12 s)
  galten für die unscharfe Erkennung von Fassung 4a. Kein realer Nutzungspfad bekannt; nicht
  durch einen Laufzeittest belegt.
- **G11** Eine Nachricht, die nur aus den Namen zweier **verschiedener** markierter Spiele besteht
  („Food Chain Magnate Brass Birmingham“), ist keine Namensnachricht (keine einzelne Nennung),
  sondern eine Frage mit zwei Nennungen: Rückfrage nach REQ-SPF-7, und nach der Antwort
  („Brass: Birmingham“) wird nach D' (d) mit dem ganzen Namenstext gesucht. Eine Namensnachricht
  mit gemeinsamem Alias („Brass“, zwei markierte Spiele) bestätigt dagegen nach der Rückfrage
  nur („Ok, ab jetzt …“), wie `Spiel: Brass`.
- **G13** Grundspiel markiert, Erweiterung als eigenes, **nicht** markiertes Spiel im Index:
  Eine Nachricht, die beide exakt nennt, wählt das Grundspiel ohne Rückfrage (A6: die nicht
  markierte Nennung zählt nicht); D' hätte im neuen Chat zurückgefragt. Im Chat der
  Erweiterung wechselt dieselbe Frage mit Ansage zum Grundspiel (REQ-SPF-9). Sichtbar an
  Fußzeile bzw. Ansage. Vom Kritiker an `1ce99b7` gemessen: 54 von 63 Fällen dieser Art.
  (a) Enthält keine Schreibweise der Erweiterung den Grundnamen, warnt `rag.py index` nicht
  (REQ-SPF-19 sucht Schreibweisen von M in denen von B). Beispiel (erfunden): „Felsensaga“
  markiert, „Tiefe Höhlen“ (Alias „Höhlen“) nicht: „Wie funktionieren Höhlen in Felsensaga?“
  → Felsensaga, im Chat nach „Spiel: Tiefe Höhlen“ Wechsel zu Felsensaga; keine Warnung.
  (b) Enthält eine Schreibweise der Erweiterung den Grundnamen („Aeon's End: Legacy“, Alias
  „Legacy“), wählt dieselbe Art Frage („Wie funktioniert Legacy in Aeon's End?“) ebenso das
  Grundspiel, aber der Indexlauf meldet das Paar (`aeonsend`); folgt man seiner Abhilfe (Alias
  „Aeon's End“ bei der Erweiterung), ergibt die Frage die Rückfrage (E6), dann allerdings auch
  jede andere Nennung von „Aeon's End“.
  Betreiberhinweis: Erweiterungen, die als eigenes Spiel im Index stehen, mitmarkieren -- dann
  ergibt die Nennung beider eine Rückfrage (REQ-SPF-7), im Chat der Erweiterung ebenso; die
  alleinige Nennung des Grundspiels wählt weiter das Grundspiel.
- **G14** Der Warntext von REQ-SPF-19 sagt, ein Tippfehler im längeren Titel wähle M „still“.
  Das stimmt nur ohne gewähltes Spiel (die Fußzeile zeigt M); im laufenden Chat kommt eine
  Ansage (REQ-SPF-9). Ist die betroffene Schreibweise der Name von M (etwa `everdell` in
  „Everdell: Pearlbrook“), lässt sich die erste Abhilfe („bei M entfernen“) nicht umsetzen;
  umsetzbar sind nur „M nicht markieren“ oder „bei B als Alias eintragen“. Der Text nennt beide,
  ist für diesen Fall aber nicht zugeschnitten (F5).

## Folge-Issues

- **F2** *entfällt* (erledigt durch E5, REQ-SPF-18; ID nicht wiederverwenden).
- **F1** Antwort aus zwei Heften für Vergleichsfragen (G5).
- **F3** *entfällt mit E7* (Ausschlussliste gegen unscharf getroffene Fremdtitel; ID nicht
  wiederverwenden).
- **F4** Tippfehler-Toleranz im Freitext als eigene Spec (E7): beste Ähnlichkeit über **alle**
  Titel im Index (markiert oder nicht), Nennung nur, wenn der Gewinner markiert ist; dieselbe
  Ähnlichkeit für die Verdrängung (A29, G12). Nur mit eigenem Messkorpus (echte Tippfehler aus
  Chat-Verläufen, Fremdtitel, Kataloge mit Erweiterungen) und vorab festgelegter Schwelle.
- **F5** Warntext von REQ-SPF-19 präzisieren (G14): „still“ nur ohne gewähltes Spiel, im
  laufenden Chat mit Ansage; ist die Schreibweise der Name von M, nur „M nicht markieren“ oder
  „bei B als Alias eintragen“ anbieten.

## Berührte Pfade

- `rag.py`: `spiel.json`-Feld `im_freitext` (Prüfung in `aktualisiere_spiel` und
  `_aktualisiere_buecher`), Spalte in `spiele` (`_NEUE_SPALTEN`, `_SPIELE_EINFUEGEN`),
  `spiele_im_index` (Markierung mit Fallback), `katalog_aus_index`/`chat_woerterbuch` (Markierung
  in den Katalog), `chat_nennungen` (Erkennung nur exakt, E7: der unscharfe Durchgang, die Sperre REQ-SPF-5 und
  `FREITEXT_SCHWELLE` entfallen; Verdrängung REQ-SPF-18),
  `spiel_im_chat` (Rückfragen nach REQ-SPF-7/-9, Namensnachricht),
  Ausgabe von `aktualisiere_index` (Zeile „im Freitext“, Warnung REQ-SPF-19), Kommentarblock „Spiel im Chat“, `SCHNITTSTELLE`
- `openwebui_pipe.py`: `MIN_SCHNITTSTELLE`, `_RAG_INDEX_WEG`, `_spiel_aus_verlauf` (Wechsel mit
  Ansage, Rückfrage bei mehreren Nennungen, Docstring), `_antworte_index` (Ansage-Zeile vor der
  Antwort), `ohne_fusszeile` (Ansage aus dem Verlauf entfernen, A20); `_waehle_spiel` nur falls
  nötig
- `test_chat.py`: neue Testklassen (Erkennung, Katalog mit Markierung M, Trefferliste,
  Eigenschaftstest, Laufzeit); bestehende Tests unverändert
- `test_pipe_index.py`: neue Tests (Freitext-Wahl, Rückfragen, Vorrang, alter Index ohne
  Spalte, Schnittstelle 11); bestehende Tests unverändert außer dem Sollwert der Schnittstelle
- `test_index.py` oder `test_mehrbuch.py`: Übernahme der Markierung ohne Neu-Einbetten,
  Typprüfung, Warnung im Indexlauf (REQ-SPF-1, -2, -19)
- `test_mutationen.py`: neue Mutationen zu REQ-SPF-1 bis -19 (ohne das gestrichene -5) und DW1m, eingereiht beim Block
  „Chat, Spec D'“ (`test_mutationen.py:434`), nachgezogene Suchmuster (DW1 u. a.);
  `chat_referenz.json` in `KOPIEREN` (`test_mutationen.py:30`)
- `chat_referenz.json`, `chat_referenz.py` (neu): D'-Referenz und ihr Erzeuger (REQ-SPF-14, A17)
- `README.md`: Abschnitt „Viele Spiele (Index-Weg)“, Chat-Teil (`README.md:750–785` am Stand
  `1e3a5c0`), `spiel.json`-Felder, Laufzeitzahlen. Am Stand `9b7fc99` (Fassung 4a umgesetzt)
  gelten im Markierungsteil (`README.md:793–853`) nicht mehr: unscharfe Nennung mit
  „Felsensage“, „Bras Birmingam“ und der Dominion-Sperre (:793–801), die Grenze „Titel
  außerhalb des Index“ mit dem Stone-Age-Beispiel und F3 (:802–813), „(auch „Bras“)“ (:824),
  „auch mit Tippfehler“ (:841) und „Liste B Treffer 11/11“ (:849–850). Neu zu sagen: nur exakt,
  Tippfehler laufen nach D', Liste B 0/9, G12/A29 (Tippfehler im längeren Titel) und die neuen
  Laufzeitzahlen. Die Umsetzung passt die README an.
- `.specify/specs/spiel-freitext/spec.md`, `spec-kritik.json`, `vorabmessung.py`: diese Spec,
  Kritikprotokoll, Vorabmessung (A22)

Kein Pfad trifft die Sicherheits-Globs (`**/auth/**`, `**/security/**`, `**/payment/**`).

**Konfliktrisiko mit dem ungemergten Branch `devloop/einlese-qualitaet` (Spec 2), geprüft:**
Seine eigenen Änderungen (`git diff main...devloop/einlese-qualitaet`, Basis `78f259b`) liegen
in `rag.py` nur in `buch_stuecke`, `_aktualisiere_buecher` (Ausgabezeilen der Bücher) und zwei
neuen Hilfsfunktionen; `openwebui_pipe.py`, `test_chat.py` und `test_pipe_index.py` berührt er
nicht, die Chat-Funktionen (`ordne_spiel`, `chat_woerterbuch`, `spiel_im_chat`) ebenfalls nicht.
Textnah ist `_aktualisiere_buecher`: Diese Spec ändert dort das Einfügen in `spiele`
(`rag.py:1518`), Spec 2 die Meldezeilen wenige Zeilen danach; ein Konflikt dort ist klein und
von Hand lösbar. `test_mutationen.py` ändert Spec 2 am Tupel `TESTS` (`:72ff`) und am **Ende** von
`MUTATIONEN`; neue Mutationen dieser Spec deshalb beim D'-Block einreihen und neue Tests in die
bestehenden Testdateien legen (kein neuer Eintrag in `TESTS`). Der neue Eintrag
`chat_referenz.json` in `KOPIEREN` (`:30`) liegt im selben Hunk wie eine Änderung von Spec 2
(`@@ -29,7 +29,8`); dort ist ein kleiner Konflikt zu erwarten. Der Zwei-Punkt-Diff gegen main
zeigt mehr (auch `openwebui_pipe.py`), weil der Branch 32 Commits hinter main liegt; das sind
Änderungen von main, nicht von Spec 2.

## Smoke

**Wer ruft den geänderten Pfad auf** (nachgesehen in main `1e3a5c0`):
- Open WebUI (Chat mit dem Modell der Pipe `brettspiel_rag`) → `Pipe.pipe`
  (`openwebui_pipe.py:474`) → `_antworte` (`:484`) → `_antworte_index` (`:559`) → ohne
  `regelfrage.spiel` `_spiel_aus_verlauf` (`:522`) → `rag.spiel_im_chat` (`rag.py:990`); der
  Katalog kommt aus `_lade_katalog` (`openwebui_pipe.py:335`) → `rag.spiele_im_index`
  (`rag.py:1811`), `katalog_aus_index` (`:1065`), `chat_woerterbuch` (`:900`); Rückfrage ohne
  Wahl `_waehle_spiel(None)` (`openwebui_pipe.py:364`).
- Aufrufer mit `regelfrage`-Feld (Home Assistant, Format `README.md:697`) → `_antworte_index`
  → `_waehle_spiel(rf["spiel"])` (`openwebui_pipe.py:562`) → `rag.ordne_spiel` (`rag.py:818`):
  unverändert, der Freitext wird dort nicht ausgewertet.
- Open-WebUI-Aufgaben (Titel, Tags, `__task__`) gehen ohne Spielwahl durch (`:488–494`).
- Betreiber auf dem Host: `rag.py index` → `cmd_index` (`rag.py:2515`) → `aktualisiere_index`
  (`:1662`) → `aktualisiere_spiel` (`:1364`) bzw. `_aktualisiere_buecher` (`:1486`).
- Im Repo ruft sonst niemand `spiel_im_chat`, `chat_woerterbuch` oder `spiele_im_index` (grep
  über alle Dateien außer Tests: nur `openwebui_pipe.py` und `rag.py`). Kein MCP.

**Mess-Fallen (verbindlich):** Kein Test und kein Smoke im Live-Clone oder in einem Clone mit
Symlinks auf Live-Daten. Die lokale Abnahme läuft auf einer **Kopie** von `data/` samt Index, nur
über `DATA_DIR` und `INDEX_PATH` der Kopie (nie `messung/lauf.py --daten`, Issue #5). Dateien
nicht per `mv` aus `/tmp` nach `data/` (SELinux-Kontext auf Drachenhort), sondern kopieren.

**Abnahme in einer Datenkopie** (Drachenhort oder lokal, Konfiguration wie live:
`CHUNK_SIZE=400 CHUNK_OVERLAP=150 DROP_TYPES=flavor,meta LLM_MODEL=gemma3:12b-it-qat`,
`STANDARD_SPIEL` leer). In der Kopie `"im_freitext": true` für Stonesaga und Food Chain Magnate
setzen, die übrigen vier unmarkiert lassen (für die Abnahme; die Live-Auswahl trifft der
Betreiber). Die Pipe wird in Python gegen die Kopie betrieben (`op.Pipe()` mit
`INDEX_PATH=<kopie>/data/index.sqlite`, echtes Ollama), Nachrichten wie im Chat.

1. **Index:** `DATA_DIR=<kopie>/data INDEX_PATH=<kopie>/data/index.sqlite python rag.py index
   --alle` → alle sechs „aktuell“, keine Embedding-Anfrage im Ollama-Log, zwei Zeilen „im
   Freitext“ mit den Schreibweisen. **Prüfen:** Ist darunter ein Alias, der ein gewöhnliches
   Wort ist? → Befund fürs Review. `"im_freitext": "ja"` in einer dritten `spiel.json` →
   `KonfigFehler` mit Pfad und Wert, die anderen Spiele laufen durch. **Warnungen lesen**
   (REQ-SPF-19, E8): Der Betreiber führt `index` nach jedem Markieren aus und liest die Zeilen
   mit `Warnung:`. Erwartet bei Stonesaga und FCM markiert: keine (kein Live-Titel enthält einen
   anderen; die privaten Aliase prüft genau diese Ausgabe). Jede Warnung ist ein Befund fürs
   Review. Gegenprobe in der Kopie: ein Testspiel „Food Chain Magnate Ketchup“ (wie Schritt 8)
   → eine Warnung für Food Chain Magnate mit `foodchainmagnate`, Exit-Code 0.
2. **Freitext-Wahl:** neuer Chat „Wie funktioniert Angeln in Stonesaga?“ → Antwort, Fußzeile
   „Quelle: Stonesaga …“; darauf „Und wie endet das Spiel?“ → Fußzeile Stonesaga, keine
   Rückfrage. Neuer Chat „Wie funktioniert Angeln in stonesaga?“ (klein) → ebenso.
3. **Gegenfälle (müssen geschlossen bleiben):** neuer Chat „Wie endet das Spiel?“ → Rückfrage
   „Zu welchem Spiel ist die Frage? …“, kein LLM-Aufruf. Neuer Chat mit einem nicht markierten
   Live-Spiel im Text (etwa „Wie funktioniert der Nemesis-Zug in Aeon's End?“) → Rückfrage.
   Neuer Chat „Ist Stonesaga wie Food Chain Magnate?“ → Rückfrage mit beiden Namen; Antwort
   „Stonesaga“ → diese Frage, Fußzeile Stonesaga. **Tippfehler (E7):** neuer Chat „Wie
   funktioniert Angeln in Stonesage?“ → Rückfrage, kein LLM-Aufruf; neuer Chat „Wie geht Angeln
   bei Stone Age?“ → Rückfrage.
4. **Wechsel im laufenden Chat (E2):** im Stonesaga-Chat „Ist das wie bei Food Chain
   Magnate?“ → erste Zeile „*Gewechselt zu Food Chain Magnate, vorher Stonesaga. Falls
   Stonesaga gemeint war: „Spiel: Stonesaga: <deine Frage>“.*“, dann Antwort aus FCM mit
   Fußzeile FCM; „Und wie endet das Spiel?“ → FCM ohne Ansage. Im FCM-Chat „Wie funktioniert
   Angeln in Stonesaga?“ → Ansage „Gewechselt zu Stonesaga, vorher Food Chain Magnate …“,
   Antwort aus Stonesaga. Gegenfall (E7): im FCM-Chat „Wie funktioniert Angeln in
   Stonesage?“ → kein Wechsel, keine Ansage, Fußzeile FCM. Prüfen, dass die Antwort des Modells die Ansage nicht aufgreift (sie
   geht nicht in den Verlauf).
5. **Namensnachricht und Kette:** neuer Chat „Food Chain Magnate“ → „Ok, ab jetzt Food Chain
   Magnate.“ (E4). Neuer Chat „Wer beginnt?“ → Rückfrage → „Stonesaga natürlich“ → Vorschlag
   „Meintest du Stonesaga?“ (E3) → „Stonesaga“ → beantwortet „Wer beginnt?“.
6. **Unverändert:** Aufruf mit `regelfrage: {"spiel": "Food Chain Magnate"}` und der Nachricht
   „Wie funktioniert Angeln in Stonesaga?“ → Fundstellen aus Food Chain Magnate. Zweiter neuer
   Chat nach Schritt 2 mit „Und wie endet das Spiel?“ → Rückfrage (E1).
7. **Fehlzuordnungen live gemessen:** die 100 Fragen aus `test_chat.FRAGEN` je als erste
   Nachricht gegen den Katalog der Kopie (Funktion direkt, ohne LLM) → Zahl der Fragen, die ein
   Spiel wählen, und welche; erwartet 0 (keine nennt ein Live-Spiel). Jede Wahl ist ein Befund
   fürs Review.
8. **Längster Titel (E5):** In der Kopie ein zweites, nicht markiertes Spiel anlegen, dessen
   Name eine markierte Schreibweise enthält (etwa „Food Chain Magnate Ketchup“ als
   eigenständiger Bestand mit einem Eintrag), `rag.py index`, dann neuer Chat „Wie endet Food
   Chain Magnate Ketchup?“ → Rückfrage, nicht Food Chain Magnate. Den Testbestand danach
   wieder entfernen.

**Abbruchbudget** (A30): nach Fassung 5 höchstens eine Runde Code-Kritik; blockieren darf nur
ein Fehler bei exakten Nennungen auf einem realen Pfad oder eine Abweichung von der
D'-Referenz. Alles andere wird Bekannte Grenze oder Folge-Issue.

**Nach dem Deploy** (nur auf Drachenhort nachweisbar; Ausrollen nicht Teil dieser Spec):
- Reihenfolge: Clone auf dem Host aktualisieren (`git pull`), dann die Pipe neu installieren
  (`MIN_SCHNITTSTELLE` 11); vorher würde die alte Pipe das neue `rag.py` weiter nutzen (sie
  verlangt nur 10) und den Freitext nicht kennen, umgekehrt meldet die neue Pipe ein altes
  `rag.py` sichtbar.
- Ohne Markierung verhält sich der Live-Chat wie heute; erst `"im_freitext": true` in den
  gewählten Live-`spiel.json` und `rag.py index --alle` auf dem Host schalten die Erkennung ein
  (G1). Der Live-Index bekommt dabei die neue Spalte (`_migriere_schema`); bis dahin liest die
  neue Pipe den alten Index ohne Fehler (REQ-SPF-3).
- In Open WebUI: Schritte 2, 3, 4 und 6 im echten Chat wiederholen; die Ansage steht als
  erste Zeile über der Antwort; die Fußzeile nennt das Spiel.
  Home Assistant: eine Sprachfrage mit `regelfrage.spiel` antwortet wie vorher.

## Tier

**T3**, ohne Tier-Map wie die fünf Specs davor. `derive-tier.js` mit den berührten Pfaden (`rag.py`,
`openwebui_pipe.py`, `README.md`, `test_chat.py`, `test_pipe_index.py`, `test_mutationen.py`,
`.specify/specs/spiel-freitext/spec.md`) findet keine Map und endet mit Exit 2:

```
derive-tier: no tier-map found under . (.devloop/ , tools/ , or root)
```

Damit greift „unbekannter Pfad → höchste Stufe“. Inhaltlich passend: Die Änderung entscheidet,
aus welchem Regelheft jede Chat-Antwort kommt, ändert eine über mehrere Kritikrunden abgenommene
Regel (D'), das Index-Schema und die Schnittstelle zwischen Pipe und `rag.py`. Ohne CI-Anker
keine server-seitige Neuberechnung; maßgeblich ist Tobias' Abnahme des End-PR.
