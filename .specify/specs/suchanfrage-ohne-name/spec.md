# Spec: Suchanfrage ohne den Spielnamen

- **Spec-ID:** suchanfrage-ohne-name
- **Kontext-Kürzel:** SON
- **Tier:** T3 (vorläufig, siehe Abschnitt „Tier“)
- **Status:** Fassung 1a (2026-12-24), nicht abgenommen. Alle Produktentscheidungen getroffen
  (E1, E2); keine offene Entscheidung.
  - Fassung 1a arbeitet Runde 1 des Spec-Kritikers ein (0 Blocker, zwei offene Entscheidungen,
    Hinweise) und trägt Tobias' Entscheidungen ein: O1 → A (E1), O3 → A (E2), O2 bleibt A mit
    F5. Neu: Folge-Issue F6 (Sprachweg über denselben Weg wie Text). Geändert:
    - REQ-SON-3 (d): hängende Trenner am Satzende festgelegt;
    - REQ-SON-9: Detektortexte von REQ-SPF-7 und -9 und ein weiterer Docstring;
    - REQ-SON-12: Markierung wie in der Ausgangsmessung (alle sechs Live-Spiele);
    - private Fragetexte aus `verlauf-v1` durch IDs und erfundene Beispiele ersetzt;
    - A14 (PR-Body) neu.
    Keine REQ-ID neu oder gestrichen.
  - Fassung 1: Entwurf der Station `specify`.
- **Grundlage:**
  - Issue #14 „Suchanfrage ohne Spielnamen“: Seit Spec 6 (`spiel-freitext`, PR #11) erkennt die
    Pipe ein markiertes Spiel im Freitext, gesucht wird aber mit dem unveränderten Text (A11 der
    Spec 6). Vorschlag: die Schreibweise, an der das Spiel erkannt wurde, vor der Suche aus der
    Suchanfrage nehmen; das Antwortmodell bekommt die Frage weiter unverändert.
  - Ausgangsmessung 2026-12-24 (privates Daten-Repo, `verlauf-v1/messung-2026-12-24-ausgang`):
    Code main `a6aeda4`, alle sechs Live-Spiele markiert, `gemma3:12b-it-qat`, `EMBED_MODEL`
    `bge-m3`, `TOP_K` 4, `CHUNK_SIZE` 400, `CHUNK_OVERLAP` 150, `DROP_TYPES` `flavor,meta`,
    `HYBRID` und `RERANK` aus, zwei Läufe, Urteil Haiku. Soll-Seite unter den Top 4:
    Namens-Varianten 451–456 **1/6** (nur 452), ihre Originale ohne Namen (401, 404, 406, 407,
    412, 413) 6/6; Verlauf 401–413 10/13. Das Retrieval war in beiden Läufen je ID identisch.
    Der Index-Filter auf das Spiel greift bereits (`retrieve(…, spiel_id=…)`, `rag.py:2130`).
  - Code-Stand main `a6aeda4`:
    - Der gemeinsame Haken `rag.suchanfrage(frage, verlauf)` (`rag.py:2812`) gibt die Frage
      unverändert zurück. Ihn ruft nur `antworte_frage` (`rag.py:2832` Zwischenfragen,
      `:2840` letzte Frage).
    - **Die Pipe ruft `suchanfrage` nicht auf.** `_antworte_index` (`openwebui_pipe.py:579`)
      gibt `frage` an `_suche_spiel` (`:599`); dort geht derselbe Text an `rag.retrieve`
      (`:464`) und an `rag.baue_nachrichten` (`:469`), also an Suche und Antwortmodell zugleich.
      Der Docstring von `suchanfrage` („so sucht die Pipe“) stimmt heute nur, weil beide die
      Frage unverändert nehmen. Das Verdrahten gehört in diese Spec (REQ-SON-7).
    - `messung/retrieval.py` sucht mit `rag.retrieve(f["frage"], …)` direkt (`:64`, `:108`),
      ohne `suchanfrage`.
    - Die Erkennung von Nennungen ist `rag.chat_nennungen(text, wb)` (`rag.py:946`). Sie liefert
      Spiele, keine Textstellen.
  - Vorabmessung der Station: `.specify/specs/suchanfrage-ohne-name/vorabmessung.py`.
    Prototyp der Suchanfrage ohne echte Daten und ohne Netz, aufzurufen aus dem
    Repo-Wurzelverzeichnis (A12). Ergebnisse der Fassung 1a (zwei Läufe, Mac des Betreibers,
    identisch bis auf die Laufzeit):
    - Fälle mit Sollwert, Katalog aus `test_chat.py` mit Markierung M: 22/22 (Fassung 1: 20/20,
      dazu zwei Fälle zu REQ-SON-3 (d)).
    - Pipe-Fixture-Katalog, neue Sollwerte der Spec-6-Detektoren: 9/9.
    - „Natürlicher Satz“ (REQ-SON-4): 5222/5222.
    - Gleichheit 100 Fragen × 52 Spiele = 5200 Paare: ohne Markierung 0 geändert; mit M genau
      2 geändert, nämlich die beiden Paare, deren Frage das gewählte Spiel nennt; 0 Abweichungen
      vom Gleichlauf mit `chat_nennungen`.
    - Laufzeit über drei Skriptläufe, der langsamste zählt: ein Aufruf typisch 0,069 ms,
      max 0,077 ms; 500 Aufrufe typisch 31,1 ms, max 31,4 ms (250 Spiele, 20 markiert).
    - Mutationsproben am Prototyp:
      - Stoppwörter mit entfernen: „natürlicher Satz“ 5213/5222, rot;
      - Präpositionsliste leer: Fälle 13/22, rot;
      - hängendes Trennzeichen am Ende stehen lassen: Fälle 21/22, rot.
  - Prototyp gegen `verlauf-v1` (privat, nur Zahlen und IDs; nicht eingecheckt), Markierung wie
    in der Ausgangsmessung (die sechs Live-Spiele mit ihren Namen; die privaten Aliase nicht
    berücksichtigt): Von 109 Texten (Fragen und Zwischenfragen) ändert sich der Suchtext für
    genau 6, die Varianten 451–456. Für 401–413 bleiben alle Suchtexte gleich, einschließlich
    aller Zwischenfragen der Ketten.
  - Recherche des Koordinators (arXiv 2604.16576, von ihm geprüft): BGE-M3 verliert etwa 16 bis
    20 % Retrieval-Leistung, wenn Stoppwörter aus der Query entfernt werden. Daraus folgen A4 und
    REQ-SON-4.

## User Story

Als Spieler, der im Chat eine Regelfrage stellt und dabei das Spiel nennt („Wie verdiene ich
Geld in Food Chain Magnate?“), möchte ich dieselben Fundstellen bekommen, als hätte ich das Spiel
nicht genannt. **Damit** der Name, den die Pipe zum Auswählen des Regelhefts braucht, die Suche in
diesem Heft nicht auf Seiten zieht, auf denen vor allem der Name steht. Die Antwort bezieht sich weiter auf meine
Frage, wie ich sie geschrieben habe.

Als Betreiber möchte ich, dass Messlauf und Pipe dieselbe Suchanfrage bilden. **Damit** misst
eine Messung, was im Chat passiert, und ohne Markierung bleibt alles wie heute.

## Begriffe

Begriffe aus Spec 6 gelten unverändert: markiertes Spiel, Schreibweise, Wort, Wortfolge,
Nennung, gewähltes Spiel.

| Begriff | Bedeutung |
|---|---|
| **Suchtext** | Der Text, den die Pipe heute an `rag.retrieve` gibt. Das ist die letzte Nachricht, bei `Spiel: X: <Frage>` die `<Frage>`, nach einer Rückfrage nach D' (d) die frühere Frage. Im Messlauf ist es die Golden-Set-Frage bzw. Zwischenfrage. |
| **Suchanfrage** | Rückgabe von `rag.suchanfrage(suchtext, verlauf, spiel, wb)`, der Text, der tatsächlich eingebettet und gesucht wird. |
| **Nennung des gewählten Spiels** | Eine Wortfolge im Suchtext, die `rag.chat_nennungen` mit demselben `wb` als Nennung zählt (exakt, E7; nach Verdrängung, REQ-SPF-18; bei gemeinsamer Schreibweise alle verbliebenen Besitzer, E6), und zu deren Besitzern das gewählte Spiel gehört. |
| **Entfernte Spanne** | Die Zeichen einer Nennung des gewählten Spiels vom ersten bis zum letzten Wort, samt der Ränder aus REQ-SON-3. |

## Akzeptanzkriterien

Kein Detektor liest Quelltext. Die Detektoren prüfen die Wirkung:
- am Rückgabewert von `rag.suchanfrage`;
- an den Embedding-Eingaben der Attrappe (`frage_embeds`, `test_pipe_index.py:317`) und an den
  LLM-Aufrufen;
- an der Rangfolge, die `rag.retrieve` mit einer Attrappe liefert;
- an der Messausgabe (`antworten.jsonl`).

### A. Die Suchanfrage

- **REQ-SON-1** — *Contract, Signatur und Ruhezustand*
  `rag.suchanfrage(frage, verlauf, spiel=None, wb=None)` gibt die Suchanfrage zurück. Bei
  `spiel is None`, `wb is None` oder einem `wb` ohne markiertes Spiel ist die Rückgabe gleich
  `frage` (Stringgleichheit). Der bestehende Aufruf mit zwei Argumenten bleibt gültig;
  `test_suchanfrage_ist_die_stelle_fuer_die_umformulierung` (`test_ketten.py:148`) bleibt in
  seinen Assertions unverändert grün. `verlauf` wird nicht ausgewertet; der Parameter bleibt
  die Stelle für das spätere Umformulieren (F1).
  *Detektor:* `suchanfrage(q, v)` und `suchanfrage(q, v, None, wb_M)` geben `q` zurück, ebenso
  `suchanfrage(q, v, "Concordia", chat_woerterbuch(KATALOG))` (unmarkiert). Das gilt für
  `q = "Wie endet Concordia?"` und für die 100 `FRAGEN`.
  *Mutationsprobe:* Entfernen auch ohne Markierung (`wb.markiert` ignoriert) → unmarkierter
  Fall rot.

- **REQ-SON-2** — *Contract, was wegfällt: die Nennungen des gewählten Spiels* (E1; O2 wie
  Fassung 1; A1, A2)
  Ist `spiel` gesetzt und `wb` markiert, entfernt `suchanfrage` jede Nennung des gewählten
  Spiels aus dem Suchtext, jedes Vorkommen. Es ist gleich, wie das Spiel gewählt wurde: aus dem
  Freitext, im Verlauf, mit `Spiel: X`, mit `STANDARD_SPIEL` oder als einziges Spiel im Index.
  Es bleiben stehen:
  - Nennungen anderer Spiele (O2);
  - Schreibweisen, die nach Spec 6 keine Nennung sind: Schreibweisen nicht markierter Spiele
    ohne markierten Mitbesitzer, verdrängte kürzere Wortfolgen (REQ-SPF-18), Tippfehler,
    Beugungen, Komposita (E7, G3).

  Gleichlauf: Ein Text verliert bei gewähltem Spiel S genau dann etwas, wenn
  `S in chat_nennungen(text, wb)[0]`.
  *Detektor:*
  - (1) Katalog `test_chat.py` mit M:
    - „Wie punktet man in Food Chain Magnate?“ [FCM] → „Wie punktet man?“
    - „Wer beginnt bei FCM?“ [FCM] → „Wer beginnt?“
    - „Wie geht der Marketingteil in Food Chain?“ [FCM] → „Wie geht der Marketingteil?“
    - „Was kostet ein Projekt bei Terraforming?“ [Terraforming Mars] → „Was kostet ein
      Projekt?“
    - „Wie viele Eier bei Fluegelschlag?“ [Flügelschlag] → „Wie viele Eier?“
    - „Ist Carcassonne wie Codenames?“ [Codenames] → „Ist Carcassonne wie?“; dieselbe Frage
      [Carcassonne] → „Ist wie Codenames?“
  - (2) Unverändert bleiben:
    - „Concordias Ende?“ [Concordia] und „Wie in Carcasonne?“ [Carcassonne]: Beugung und
      Tippfehler;
    - „Kann ich wie in Dominion Karten kaufen?“ [Kingdomino];
    - „Wie viel Mars-Geld?“ [Terraforming Mars]: „Mars“ ist keine Schreibweise von
      Terraforming Mars;
    - „Wie endet das Spiel?“ [Concordia]: „Das Spiel“ ist nicht markiert.
  - (3) Pipe-Fixture-Katalog mit „Brass: Lancashire“ (Alias „Brass“, nicht markiert):
    - „Wie viel Geld gibt es bei Brass?“ [Brass: Lancashire] → „Wie viel Geld gibt es?“ (E6:
      Lancashire ist Mitbesitzer der Nennung).
    - „Wie viel Geld gibt es bei Brass: Lancashire?“ [Brass: Lancashire] → unverändert: Die
      längere Schreibweise gehört nur dem nicht markierten Lancashire, „Brass“ ist verdrängt.
  - (4) Gleichlauf über 100 `FRAGEN` × 52 Spiele mit M: ein Paar ist geändert genau dann, wenn
    das Spiel in `chat_nennungen` steht. Die Testausgabe nennt die Zahl der geänderten Paare
    (Vorabwert 2 von 5200). Die Fälle stehen mit Sollwerten in
    `vorabmessung.FAELLE`/`PIPE_FAELLE` (22/22, 9/9).

  *Mutationsprobe:*
  - auch Nennungen anderer Spiele entfernen → (1) Carcassonne/Codenames rot;
  - jede Schreibweise des Spiels ohne Rücksicht auf Markierung und Verdrängung entfernen → (2)
    „Brass: Lancashire“ rot und DW1m-artige Fälle rot;
  - nur das erste Vorkommen entfernen → Fall „Ist Food Chain Magnate wie Food Chain Magnate?“
    [FCM] rot (Soll „Ist wie?“);
  - Abgleich unscharf → „Wie in Carcasonne?“ rot.

- **REQ-SON-3** — *Contract, die Ränder einer entfernten Spanne* (A3, A4)
  Mit einer Nennung fallen weg:
  - (a) eine **direkt davorstehende Präposition** aus der festen Liste `in`, `im`, `bei`,
    `beim`, `für`/`fuer`, `zu`, `zum`, `von`, `vom`, `aus`. Verglichen wird nach `chat_norm`,
    dazwischen steht nur Leerraum.
  - (b) ein Bindestrich, der die Nennung an ein anderes Wort bindet („Spirit-Island-Regeln zur
    Angst?“ → „Regeln zur Angst?“).
  - (c) ein direkt folgendes Apostroph-s („Was macht Carcassonne's Abt?“ → „Was macht Abt?“).
  - (d) Leerraum, der dadurch doppelt würde. Vor `, . ; : ? !` bleibt kein Leerraum stehen.
    Trenner, die am Anfang des Rests hängen bleiben (`:`, `,`, `;`, `-`), fallen weg. Ebenso
    fällt ein `,`, `;` oder `:` weg, das am Ende des Rests hängt, also am Textende oder direkt
    vor einem abschließenden `?`, `!` oder `.` („Wer beginnt, FCM?“ → „Wer beginnt?“). Zwei
    gleiche Trenner, die dadurch aufeinandertreffen, werden zu einem („Wer, FCM, beginnt?“ →
    „Wer, beginnt?“).

  Beispiele:
  - „Woher weiß ich bei Carcassonne, was eine Wiese zählt?“ → „Woher weiß ich, was eine Wiese
    zählt?“
  - „Kingdomino: wer beginnt?“ → „wer beginnt?“
  - „Welche Aktionen kann ich bei Concordia auf dem Meer machen?“ → „Welche Aktionen kann ich
    auf dem Meer machen?“

  Sonst bleibt jedes Zeichen der Frage, wie es war; Groß- und Kleinschreibung werden nicht
  geändert.
  *Detektor:* die Fälle aus `vorabmessung.FAELLE` mit Sollwert, dazu: „Wie in Food Chain
  Magnate punkten?“ [FCM] → „Wie punkten?“ (das „in“ steht direkt davor); „Was steht in der
  Regel zu FCM?“ [FCM] → „Was steht in der Regel?“ (nur „zu“ fällt, das frühere „in“ bleibt).
  *Mutationsprobe:* Präpositionsliste leer → 9 von 22 Fällen rot (gemessen am Prototyp,
  13/22); Bindestrich nicht behandelt → „Spirit-Island-Regeln“ rot; Leerraum vor Satzzeichen
  stehen gelassen → Carcassonne-Komma-Fall rot; hängendes Trennzeichen am Ende stehen gelassen →
  „Wer beginnt, FCM?“ rot.

- **REQ-SON-4** — *Contract, übrig bleibt ein natürlicher Satz* (A4; Vorgabe des Koordinators)
  Die Wörter der Suchanfrage sind genau die Wörter des Suchtexts ohne die Wörter der entfernten
  Spannen: in derselben Reihenfolge und Schreibung. Wörter sind hier Buchstaben- und
  Ziffernfolgen. Zu einer Spanne gehören die Nennung, höchstens eine Präposition davor
  (REQ-SON-3 (a)) und ein Apostroph-s danach (REQ-SON-3 (c)). Kein Stoppwort, kein Artikel, kein
  Fragewort und kein anderes Wort fällt weg; es wird nichts hinzugefügt und nichts
  umformuliert.
  *Detektor:* Prüffunktion wie `vorabmessung.nur_nennung_fehlt`. Sie läuft über:
  - alle Fälle aus REQ-SON-2 (1) bis (3) und REQ-SON-3;
  - Liste A aus REQ-SPF-15 (18 Fragen, je mit ihrem Spiel);
  - die 100 `FRAGEN` × 52 Spiele.

  Kein Paar verletzt die Bedingung (Vorabwert 5222/5222 ohne Liste A).
  *Mutationsprobe:* Stoppwörter (`wie`, `die`, `der`, `das`, `ich`, `es`, `man`, `ein`, `eine`,
  `in`, `bei`) in geänderten Suchanfragen zusätzlich entfernen → rot (Prototyp 5213/5222);
  zweite Präposition davor („aus dem Spiel bei FCM“) mitnehmen → rot.

- **REQ-SON-5** — *If/Then, nichts Sinnvolles übrig* (A5)
  Wenn nach dem Entfernen kein Wort (Buchstabe oder Ziffer) übrig bleibt, dann ist die
  Suchanfrage der unveränderte Suchtext. Beispiele: „Concordia“, „in Concordia?“ und
  `Spiel: Concordia: Concordia`. Bleibt ein Wort, wird mit dem Rest gesucht, auch wenn er kurz
  ist („Und in Concordia?“ → „Und?“, G2).
  *Detektor:*
  - `suchanfrage("Concordia", [], "Concordia", wb_M)` → „Concordia“;
  - `suchanfrage("In Concordia?", …)` → „In Concordia?“;
  - `suchanfrage("Und in Concordia?", …)` → „Und?“;
  - Pipe-Test `Spiel: Food Chain Magnate: Food Chain Magnate` (beide markiert) → Embedding-
    Eingabe `[["Food Chain Magnate"]]`.

  *Mutationsprobe:* leeren Rest zurückgeben → Fall „Concordia“ rot (leere Embedding-Eingabe).

- **REQ-SON-6** — *If/Then, ohne Nennung byte-gleich*
  Wenn der Suchtext keine Nennung des gewählten Spiels enthält, dann ist die Suchanfrage
  byte-gleich zum Suchtext. Das gilt ohne Markierung immer.
  Weiterhin gilt:
  - `pipe_referenz.json` und `pipe_verlauf_referenz.json` bleiben unverändert (alter Weg).
  - Alle bestehenden Tests in `test_pipe_index.py`, die mit unmarkiertem Katalog laufen
    (`TestChatVerlauf` u. a.), bleiben in ihren Embedding-Assertions unverändert grün.
  - In `test_ketten.py` dürfen nur die Attrappen-Signaturen um weitere Parameter erweitert
    werden, die Assertions bleiben (A8).

  *Detektor:* Gleichheits-Detektor über die 100 `FRAGEN` × 52 Spiele: ohne Markierung 0
  geänderte Paare, mit M nur die Paare aus REQ-SON-2 (4). Dazu die bestehende Suite grün und
  die beiden Referenzdateien unverändert (Inhalt verglichen).
  *Mutationsprobe:* Leerraum immer normalisieren (`" ".join(text.split())`) → eine Frage mit
  doppeltem Leerzeichen aus dem Eigenschaftstest bzw. ein eigener Fall „Wie  endet es?“ wird
  geändert → rot.

### B. Pipe

- **REQ-SON-7** — *When, die Pipe sucht mit der Suchanfrage* (Verdrahtung)
  Wenn die Pipe auf dem Index-Weg ohne `regelfrage.spiel` antwortet, dann geht an
  `rag.retrieve` die Suchanfrage `rag.suchanfrage(frage, verlauf, <Name des gewählten Spiels>,
  wb)`. `frage` und `verlauf` stammen aus `zerlege_verlauf` (`openwebui_pipe.py:590`).
  `wb` ist dasselbe Wörterbuch, mit dem `_spiel_aus_verlauf` gewählt hat; im Sprachmodus ohne
  `spiel` ist es das unmarkierte (REQ-SPF-12 (6)), die Suchanfrage ist dort also unverändert.
  Unverändert bekommen den Suchtext:
  - das Antwortmodell (`baue_nachrichten`, „Frage: <Suchtext>“);
  - der Entscheidungsschritt (`_entscheid_fuer`);
  - die Fußzeile;
  - der Verlauf an das LLM.

  Je Antwort gibt es weiterhin genau einen Embedding-Aufruf für die Frage und keinen
  zusätzlichen Indexzugriff für den Katalog (der zwischengespeicherte aus `_lade_katalog`).
  *Detektor:* Pipe-Tests (`FreitextBasis`, FCM und Brass markiert):
  - (1) neuer Chat „Wie verdiene ich Geld in Food Chain Magnate?“ → Embedding-Eingabe
    `[["Wie verdiene ich Geld?"]]`; die letzte LLM-Nachricht endet auf „Frage: Wie verdiene ich
    Geld in Food Chain Magnate?“; Fußzeile „*Quelle: Food Chain Magnate,“.
  - (2) „Spiel: Brass“, Bestätigung, „Wie baue ich die Kette bei Brass?“ → `[["Wie baue ich die
    Kette?"]]`.
  - (3) **Wirkung auf die Rangfolge:** eigene Embedding-Attrappe mit einer Achse für den
    Spielnamen (etwa `magnate`) und einem zusätzlichen Häppchen „Food Chain Magnate Übersicht
    Magnate Magnate“ auf S. 3. Ohne Entfernen gewinnt S. 3 die Suche, mit Entfernen die
    Soll-Seite S. 11. Die Antwort enthält „S. 11 “ und nicht „S. 3 “. **Gegenprobe:** derselbe
    Test mit unmarkiertem FCM und „Spiel: Food Chain Magnate“ davor → S. 3 gewinnt. Das zeigt,
    dass die Attrappe den Fall erreicht.
  - (4) Mit `ENTSCHEIDUNG` an: Die Attrappe von `rag.entscheide` bekommt den unveränderten
    Text.
  - (5) Je Antwort genau ein Embedding-Aufruf.

  *Mutationsprobe:*
  - Suchanfrage auch an `baue_nachrichten` → (1) LLM-Assertion rot;
  - Pipe ruft `suchanfrage` nicht auf (Stand `a6aeda4`) → (1), (2), (3) rot;
  - `wb` unmarkiert übergeben → (1) rot;
  - Spiel des Verlaufs statt des gewählten Spiels dieser Antwort (vor dem Wechsel) → Fall aus
    REQ-SON-9 „Brass Birmingham“ im FCM-Chat rot.

- **REQ-SON-8** — *If/Then, was unverändert bleibt*
  Unverändert bleiben:
  - (1) die Spielwahl: `rag.spiel_im_chat`, `chat_nennungen`, `chat_wechsel`,
    `chat_woerterbuch` in Ergebnis und Signatur; `chat_referenz.json` byte-gleich;
    `test_chat.py` unverändert grün;
  - (2) der Aufruf mit `regelfrage.spiel` (Home Assistant): Suchanfrage = Suchtext (E2;
    später F6);
  - (3) der alte Weg ohne `INDEX_PATH` (`_suche`, `openwebui_pipe.py:293`);
  - (4) Rückfragen, Ansage, Bestätigungen: Sie suchen nicht;
  - (5) die Mutationen DW1 bis DW9, DW1m, KR25 und MK1 bis MK10 werden weiter gefangen.
    Verschiebt die Umsetzung eine Zielzeile (MK3, MK7: `suche(suchanfrage(…))`), wird nur das
    Suchmuster nachgezogen und im Commit einzeln genannt.

  *Detektor:*
  - (1) `chat_referenz.json` unverändert und ihr Test grün; `git diff a6aeda4 -- test_chat.py`
    ist leer (Review).
  - (2) Pipe-Test `regelfrage={"spiel": "Brass"}` mit „Wie viel Geld bei Brass?“ (Brass
    markiert) → Embedding-Eingabe `[["Wie viel Geld bei Brass?"]]`.
  - (3) `test_pipe_alt.py` grün, Referenzdateien unverändert.
  - (5) `test_mutationen.py` meldet alle genannten als gefangen, keine als `PATCH-VERALTET`.

  *Mutationsprobe:* Entfernen auch bei `regelfrage.spiel` → (2) rot.

- **REQ-SON-16** — *When, Sprachweg wie getippter Text* (F6, erster Teil; Tobias, 2026-12-27)
  Wenn das Spiel über `regelfrage.spiel` (Home Assistant) oder im Sprachmodus feststeht, dann
  sucht die Pipe wie im Chat mit der Suchanfrage ohne den Namen dieses Spiels. Das
  Antwortmodell bekommt weiter den Text. Ersetzt REQ-SON-8 (2) und den Satz zum Sprachmodus
  in REQ-SON-7. Unverändert: Im Sprachmodus wählt der Freitext kein Spiel (REQ-SPF-12 (6)).
  *Anlass:* Frage per Sprache mit Namen; die Soll-Seite war nicht unter den Top 4, ohne Namen
  auf Platz 1.
  *Detektor:* Pipe-Tests `test_req_son_16_…`. *Mutationsprobe:* SON6, SON6b.

- **REQ-SON-9** — *Contract, REQ-Delta zu Spec 6* (A6)
  Aufgehoben bzw. ersetzt werden folgende Stellen der Spec 6:
  - A11 („Gesucht wird mit dem unveränderten Text“);
  - in REQ-SPF-6 der Satz „Gesucht wird mit dem unveränderten Text der Nachricht“ und im
    Detektor „Embedding-Eingabe genau `[["Wie verdiene ich Geld in Food Chain Magnate?"]]`“;
  - im Detektor von REQ-SPF-7 „Embedding-Eingabe ist die Frage mit beiden Namen“: neu die Frage
    ohne die Nennung des gewählten Spiels, der andere Name bleibt (O2);
  - im Detektor von REQ-SPF-9 „Embedding-Eingabe ist die Frage“: neu die Frage ohne die Nennung
    von Brass: Birmingham.

  Die folgenden
  Embedding-Assertions in `test_pipe_index.py` bekommen neue Sollwerte. Alle übrigen Assertions
  dieser Tests bleiben unverändert, insbesondere `endswith(f"Frage: {q}")`, Fußzeile, Ansage und
  LLM-Zähler.

  | Test (Zeile am Stand `a6aeda4`) | Frage, gewähltes Spiel | Embedding-Eingabe neu |
  |---|---|---|
  | `test_req_spf_6_eindeutige_nennung_ohne_wahl` (:616) | „Wie verdiene ich Geld in Food Chain Magnate?“, FCM | `[["Wie verdiene ich Geld?"]]` |
  | dto. | „Wie verdiene ich Geld in Food Chain Magnet?“, FCM | `[["Wie verdiene ich Geld Magnet?"]]` (G3) |
  | `test_req_spf_7_zwei_nennungen_rueckfrage` (:676) | „Ist Food Chain Magnate wie Brass?“ nach „Brass“, Brass: Birmingham | `[["Ist Food Chain Magnate wie?"]]` |
  | `test_req_spf_9_wechsel_mit_ansage` (:712) | „Wie viel Geld gibt es bei Brass Birmingham?“, Brass: Birmingham | `[["Wie viel Geld gibt es?"]]` |
  | `test_req_spf_11_neue_frage_nach_rueckfrage` (:783) | „Wie baue ich die Kette bei Brass?“, Brass: Birmingham | `[["Wie baue ich die Kette?"]]` |
  | `test_req_spf_7_e6_pipe` (:974) | „Wie viel Geld gibt es bei Brass?“ nach „Brass: Lancashire“, Lancashire | `[["Wie viel Geld gibt es?"]]` |

  Unverändert bleiben unter anderem:
  - `test_req_spf_12_vorrang_der_uebrigen_wege` (2) `[["Ist das wie Food Chain Magnate?"]]`
    (anderes Spiel, O2);
  - `test_req_spf_4_tippfehler_pipe` `[[q]]` mit „Bras Birmingam“ (keine Nennung);
  - in `test_req_spf_7_e6_pipe` `[[bras]]`.

  Angepasst werden die Docstrings von `test_req_spf_6_eindeutige_nennung_ohne_wahl` („mit ihrem
  unveraenderten Text“, `test_pipe_index.py:617`) und `test_req_spf_9_wechsel_mit_ansage` („die
  Frage wird unveraendert gesucht“, `test_pipe_index.py:714`). Die Spec 6 selbst bleibt als abgenommener Stand unverändert. Diese
  Tabelle ist die Stelle, an der ihre Detektoren nachgezogen werden.
  *Detektor:* die genannten Tests mit den neuen Sollwerten grün. Sollwerte nachgerechnet mit
  `vorabmessung.PIPE_FAELLE` (9/9).
  *Mutationsprobe:* wie REQ-SON-7.

### C. Messlauf

- **REQ-SON-10** — *When, der Eval sucht über denselben Haken* (A7)
  Wenn `rag.py eval` bzw. `messung/lauf.py` ein Spiel aus dem Index wertet (`cmd_eval_spiel`,
  `rag.py:2913`), dann gilt das Spiel des Golden Sets als gewählt. Das Wörterbuch kommt mit
  Markierung aus dem Index, so wie die Pipe es baut (`spiele_im_index` → `katalog_aus_index` →
  `chat_woerterbuch(katalog, markiert)`). Jede Suche in `antworte_frage` läuft über
  `rag.suchanfrage(q, nachrichten, <Name>, wb)`, Zwischenfragen der Kette wie letzte Frage.
  `answer` und der Entscheidungsschritt bekommen die Frage unverändert. `cmd_eval` (Einzeldatei
  ohne Index) bleibt unverändert. `antworten.jsonl` behält ihr Format. `frage` ist dort weiter
  die Golden-Set-Frage.
  *Detektor:*
  - Fixture-Index mit zwei Spielen, eines markiert, Golden-Set-Frage „Wie verdiene ich Geld in
    Food Chain Magnate?“ und eine Kette mit dieser Frage als Zwischenfrage:
    - die `suche`-Attrappe bekommt „Wie verdiene ich Geld?“ (beide Stellen);
    - `answer` bekommt den Originaltext;
    - mit unmarkiertem Spiel bekommt `suche` den Originaltext.
  - `test_eval_und_pipe_schicken_dem_modell_dieselben_nachrichten` (`test_ketten.py:186`)
    bleibt grün.
  - Ein neuer Gleichlauf-Test: Pipe und Eval bilden für dieselbe Frage und dasselbe Spiel
    dieselbe Embedding-Eingabe.

  *Mutationsprobe:*
  - Eval übergibt kein Spiel → Fixture-Fall rot;
  - Wörterbuch ohne Markierung → rot;
  - nur die letzte Frage über den Haken → Kettenfall rot (MK7-artig).

- **REQ-SON-11** — *When, `messung/retrieval.py` sucht ebenso* (A14)
  Wenn `messung/retrieval.py trefferquote` (`trefferquote`, `:52`) oder `verzeichnis`
  (`verzeichnis_anteil`, `:89`) eine Golden-Set-Frage sucht, dann
  mit `rag.suchanfrage(f["frage"], [], <Name>, wb)`, Spiel und Wörterbuch wie REQ-SON-10.
  `verlauf` bleibt leer, weil das Werkzeug nur die letzte Nachricht sucht (G6). Damit liefern
  Retrieval-Werkzeug und Lauf für dieselbe Frage dieselben Treffer.
  *Detektor:* `test_messung_retrieval.py`: Fixture mit markiertem Spiel, eine Frage mit Namen,
  eine Embedding-Attrappe wie REQ-SON-7 (3) → `trefferquote` zählt sie als Treffer (mit Namen
  wäre sie verfehlt). Gegenprobe unmarkiert → verfehlt.
  *Mutationsprobe:* `f["frage"]` direkt an `retrieve` → rot.

- **REQ-SON-12** — *Performance/Messung, Abnahmemessung auf dem echten Retrieval* (A9, A10)
  Auf einer Datenkopie mit der Konfiguration **und der Markierung** der Ausgangsmessung (siehe
  Grundlage: alle sechs Live-Spiele `"im_freitext": true`, danach `rag.py index --alle`) und
  `GOLDEN_DATEI=golden_verlauf.json`: ein Lauf mit `messung/lauf.py` auf dem Code dieser Spec.
  Gemessen wird die Soll-Seite unter den Top 4:
  - **(a) Namens-Varianten 451–456: mindestens 4/6** (Ausgang 1/6). Prognose 5/6: Eine Variante
    verfehlt voraussichtlich wegen der Wortwahl (F2, A9).
  - **(b) Fragen ohne Spielnamen 401–413:** Je ID sind `abgerufen` und, bei Ketten, jedes
    `verlauf[].abgerufen` gleich zum Lauf `lauf-a` der Ausgangsmessung (13/13 gleich, damit
    10/13 wie vorher).
  - (c) Vorbedingung, ohne Netz: Mit dem Katalog der Kopie und derselben Markierung (alle sechs
    markiert) ändert `suchanfrage` den Suchtext für genau 451–456 und für keinen Text aus
    401–413 einschließlich der Zwischenfragen (Prototyp mit den sechs Live-Namen ohne die
    privaten Aliase: 6 von 109 Texten geändert, genau 451–456).
  - (d) Berichtet, nicht abgenommen:
    - die Antworturteile (Haiku, `bewerte.py --modus anthropic`) gegen die Ausgangsmessung
      (F3);
    - für die Live-Golden-Sets (`golden_set.json` aller Spiele) die Zahl der Fragen, deren
      Suchtext sich ändert, und deren Soll-Seite unter den Top 4 vorher/nachher
      (`messung/retrieval.py trefferquote`).

  Ergebnisse und Verzeichnisse liegen im privaten Daten-Repo; der PR-Body nennt nur Zahlen und
  IDs.
  *Detektor:* die Messung selbst. Embeddings lassen sich in Unit-Tests nicht messen (G1). Die
  Unit-Detektoren REQ-SON-7 (3) und -11 zeigen die Wirkungsrichtung an einer Attrappe, nicht die
  Größe.
  *Blockiert:* nur (a) unter 4/6 oder eine Abweichung in (b) (A10).

### D. Laufzeit und Schnittstelle

- **REQ-SON-13** — *Performance, Laufzeit der Suchanfrage*
  `rag.suchanfrage` ohne Netz, 250 Spiele (Namen und Aliase wie `TestLaufzeit`), davon 20
  markiert, der 25-Wort-Satz aus `TestLaufzeit` mit angehängter Nennung („… bei Spiel Nummer 7
  Deluxe Edition und SN7?“), Maximum über 5 Läufe:
  - (1) ein Aufruf ≤ 1 ms;
  - (2) 500 Aufrufe ≤ 150 ms.

  Die Budgets aus REQ-SPF-16 für `spiel_im_chat` bleiben unverändert. Die README nennt typisch
  und max für (1) und (2).
  *Beleg:* Prototyp max 0,077 ms bzw. 31,4 ms (Fassung 1a). Das Budget lässt etwa den Faktor 13 bzw. 4,8
  für die Umsetzung und einen langsameren Rechner, wie REQ-SPF-16 Fall 3. Ein Aufruf je Antwort
  ist gegen Sekunden LLM-Zeit vernachlässigbar. Das Budget fängt nur einen Rückfall in
  quadratische oder unscharfe Suche über alle Schreibweisen.
  *Detektor:* Laufzeittest mit `assertLess(max(zeiten), …)`, Ausgabe typisch/max.
  *Mutationsprobe:* keine (Laufzeit).

- **REQ-SON-14** — *Architektur, Schnittstelle und Testdaten*
  `rag.SCHNITTSTELLE` und `MIN_SCHNITTSTELLE` steigen auf 12, `suchanfrage` steht in
  `_RAG_INDEX_WEG`. Ein `rag.py` mit Schnittstelle 11 im Mount ergibt die bestehende Meldung
  „passt nicht zu dieser Pipe“ statt eines `TypeError` aus dem Aufruf mit vier Argumenten.
  - Tests brauchen weder Ollama noch Open WebUI noch Netz und lesen keine echten Daten
    (`testumgebung.py` zuerst).
  - Testdaten bestehen nur aus dem `test_chat.py`-Katalog, den Pipe-Fixtures oder erfundenen
    Titeln. Fragen aus `verlauf-v1`, Regeltexte und Inhalte von `spiel.json` erscheinen in
    keinem Testdatum und nicht im Repo.

  *Detektor:* `test_zu_alte_schnittstelle`, `test_fehlende_funktion` grün, nur Suchmuster
  nachgezogen (`"SCHNITTSTELLE = 11"` → `12`). Der Test von REQ-SPF-17
  (`test_pipe_index.py:906`) bekommt ein Gegenstück mit `SCHNITTSTELLE = 11` → Meldung mit
  „Schnittstelle 11“, kein `TypeError`. Suite grün mit `OLLAMA_URL=http://127.0.0.1:9`.
  *Mutationsprobe:* `MIN_SCHNITTSTELLE` bleibt 11 → Gegenstück rot.

- **REQ-SON-15** — *Einleitender Teilsatz* (Nachtrag 2026-12-26, E3)
  *When* die Nennung des gewählten markierten Spiels in einem Teilsatz steht, der ohne sie nur aus einer Einleitung
  besteht („Es geht um …“, „Ich habe eine Frage zu …“, „Wir spielen gerade …“, „Frage zu …“, „Thema …“), *shall* der
  ganze Teilsatz samt Satzzeichen wegfallen. Trägt er weiteren Inhalt („Wir spielen zu dritt …“) oder folgt kein
  Satzende, gelten REQ-SON-2 und REQ-SON-3 unverändert. Bleibt nichts übrig, gilt REQ-SON-5.
  - **Detektor:** `test_suchanfrage.TestEinleitung`; Messung über 307 vorhandene Fragen mit vier vorangestellten
    Einleitungen: Suchtext gleich dem ohne Einleitung in 307 von 307 Fällen, Seitentreffer 235 statt 225 bis 235.

## Offene Entscheidungen

Keine. O1 bis O3 aus Fassung 1 sind entschieden (E1, E2; O2 bleibt bei A mit F5). Die Vorlage
steht unten zur Nachvollziehbarkeit.

## Entscheidungen des Menschen

- **E1 Umfang beim gewählten Spiel (O1 → A)** (Tobias, 2026-12-24, im Chat, „O1: A“): Jede
  Nennung des gewählten, markierten Spiels nach den Regeln von Spec 6 fällt aus der Suchanfrage
  weg, egal wie das Spiel gewählt wurde (Freitext, Verlauf, `Spiel: X`, `STANDARD_SPIEL`,
  einziges Spiel im Index). So steht es in REQ-SON-2.
- **E2 Home-Assistant-Weg (O3 → A)** (Tobias, 2026-12-24, im Chat, „bei O3: auch die
  Empfehlung“; der Koordinator hält das als Option A fest): Der Weg über `regelfrage.spiel`
  bleibt in dieser Spec unverändert (REQ-SON-8 (2)). Tobias' Zusatz: „auf Dauer daran denken,
  dass Spracheingabe ja in Text umgewandelt wird und ab da denselben Weg nehmen kann wie der
  eingetippte Text“. Daraus folgt F6.
- **O2** bleibt wie in Fassung 1: Nennungen anderer Spiele stehen in der Suchanfrage; Folge-Issue
  F5.

### Vorlage aus Fassung 1 (entschieden)

**O1: Welche Schreibweisen des gewählten Spiels fallen weg?** (REQ-SON-2, A1)

- **A (in den REQs, empfohlen):** nur Nennungen nach Spec 6 (exakt, markiert, nach Verdrängung,
  E6-Mitbesitzer), egal wie das Spiel gewählt wurde (Freitext, Verlauf, `Spiel: X`,
  `STANDARD_SPIEL`, einziges Spiel).
  - Folgen:
    - Ohne Markierung bleibt alles byte-gleich.
    - Ein Allerweltsname eines nicht markierten Spiels („Root“, „Go“) wird nie aus einer
      Frage geschnitten.
    - Messlauf und Pipe rechnen dasselbe, weil das Ergebnis nur von Text, Spiel und
      Wörterbuch abhängt.
  - Preis:
    - Im Chat eines nicht markierten Spiels („Spiel: Azul“, „Wie punktet man in Azul?“) bleibt
      der Name in der Suche.
    - Der Messlauf wirkt nur, wenn die Datenkopie markiert ist.
- **A0:** nur, wenn das Spiel **in dieser Nachricht** aus der Nennung gewählt wurde (Wortlaut
  des Issues). „Spiel: Food Chain Magnate: Wie verdiene ich Geld in Food Chain Magnate?“ und die
  nach einer Rückfrage
  beantwortete Frage behielten den Namen. Der Messlauf hat keine Wahl im Chat und könnte das
  nicht nachbilden; das widerspricht „Messlauf nutzt denselben Weg“. Deshalb nicht empfohlen.
- **B:** jede exakte Schreibweise des gewählten Spiels, markiert oder nicht. Das wirkt auch
  ohne Markierung und im Eval unabhängig von der Kopie. Dafür trifft es Allerweltsnamen und
  -aliase des gewählten Spiels („Root-Phase“ im Root-Chat → „Phase“) und bricht die
  Byte-Gleichheit ohne Markierung, die Spec 6 als Opt-in gesichert hat.
- **Empfehlung A:** Sie ist die engste Lesart, die mit dem gemeinsamen Haken vereinbar ist, und
  hält das Opt-in-Prinzip aus Spec 6. Live sind alle sechs Spiele markiert; dort wirkt A wie B.

**O2: Nennungen anderer Spiele in der Suchanfrage?** (REQ-SON-2)

- **A (in den REQs, empfohlen):** bleiben stehen. „Spiel: Brass: Ist das wie Food Chain
  Magnate?“ sucht „Ist das wie Food Chain Magnate?“ in Brass.
- **B:** Nennungen anderer markierter Spiele ebenfalls entfernen. Für das Retrieval im
  gewählten Heft ist ein fremder Name ebenso Rauschen. Dafür wird eine Vergleichsfrage zum
  Rumpf („Ist das wie?“), und es gibt eine zweite Regel mit eigenen Randfällen (E6, Verdrängung
  über Spielgrenzen).
- **Empfehlung A:** Der Fall ist selten (nur `Spiel: X: <Frage>` und D' (d) nach einer
  Rückfrage mit zwei Nennungen), `verlauf-v1` enthält ihn nicht, und es gibt keine Messung, die
  B begründet. Als Folge-Issue F5 vormerken, falls ein Verlauf ihn zeigt.

**O3: Home-Assistant-Weg (`regelfrage.spiel`)?** (REQ-SON-8 (2))

- **A (in den REQs, engste Lesart):** unverändert. Die Suchanfrage ist der Suchtext, wie heute.
- **B:** auch dort entfernen, mit dem Wörterbuch des Index (Markierung) und dem Spiel aus
  `regelfrage.spiel`.
  - Für B spricht: Eine Sprachfrage „Wie verdiene ich Geld in Food Chain Magnate?“ mit
    `spiel=Food Chain Magnate` hat dasselbe Rauschen wie im Chat, und eine Fußzeile, an der man
    es sähe, gibt es dort nicht.
  - Preis: Der HA-Weg ändert sich mit. Er hat keine Messung in `verlauf-v1`, und das Wörterbuch
    muss dort zusätzlich geladen werden (heute nur `ordne_spiel`).
- **Empfehlung B:** gleicher Nutzen bei gleicher Regel, Aufwand eine Zeile plus ein Test. Weil
  der Weg ohne eigene Messung geändert würde, steht in den REQs bis zur Entscheidung A.

- **E3 Einleitender Teilsatz (Nachtrag)** (Tobias, 2026-12-26, im Chat, „Ja“ auf „‚Es geht um …‘ fällt künftig ganz weg,
  wenn in dem Satz sonst nichts steht“): REQ-SON-15.

## Annahmen

- **A1 Engste Lesart von O1 (seit E1 entschieden), begründet mit der Vorgabe „derselbe Weg für Pipe und Messlauf“:**
  Der Wortlaut des Issues („die Schreibweise, an der das Spiel erkannt wurde“) wäre A0. Der
  Messlauf kennt aber keine Wahl im Chat, sondern nur das Spiel des Golden Sets. Die engste
  Regel, die beide gleich rechnen, hängt nur von Suchtext, gewähltem Spiel und Wörterbuch ab:
  Option A. Im Chat fällt A fast überall mit A0 zusammen, weil eine exakte Nennung des
  gewählten markierten Spiels nach REQ-SPF-8 ohnehin aus dieser Nachricht wählt. Abweichend
  sind nur `Spiel: X: <Frage mit X>` und D' (d).
- **A2 Gleichlauf über `chat_nennungen`:** Was als Nennung zählt, entscheidet dieselbe Regel wie
  die Spielwahl. Eine zweite, eigene Erkennung könnte auseinanderlaufen; dann fiele etwa ein
  verdrängtes „Brass“ in „Brass: Lancashire“ weg. Die Umsetzung braucht dazu die Textstellen;
  ob `chat_nennungen` sie mitliefert oder eine Hilfsfunktion dieselbe Schleife nutzt, ist
  offen. Ergebnis und Signatur von `chat_nennungen` bleiben (REQ-SON-8 (1)).
- **A3 Präpositionsliste fest und kurz:** `in`, `im`, `bei`, `beim`, `für`/`fuer`, `zu`, `zum`,
  `von`, `vom`, `aus`. Das sind die Präpositionen, mit denen man im Deutschen ein Spiel als
  Rahmen nennt. Nicht dabei sind `mit` und `wie`:
  Sie tragen meist Inhalt („wie in Carcassonne“, „mit Erweiterung“). Ein Rest wie „Ist
  Carcassonne wie?“ ist hingenommen (G2). Genitiv-s („Stonesagas“) ist nach E7 keine Nennung
  und bleibt (G3). Ein Apostroph-s („Carcassonne's“) ist nach der Wortregel von Spec 6 eine
  Nennung mit Rest „s“, deshalb fällt es mit weg (REQ-SON-3 (c)).
- **A4 Kein allgemeines Ausdünnen der Frage (Quelle: arXiv 2604.16576, Hinweis und Prüfung des
  Koordinators):** BGE-M3, das Live-Embedding-Modell, verliert etwa 16 bis 20 %
  Retrieval-Leistung, wenn Stoppwörter aus der Query entfernt werden. Deshalb entfernt die Spec
  nur die Nennung und die unmittelbar zugehörige Präposition und lässt den Rest im natürlichen
  Wortlaut (REQ-SON-4). Ob schon das Entfernen der einen Präposition etwas kostet, ist nicht
  gemessen. Die Abnahmemessung misst die Kombination, nicht beide Varianten (G1).
- **A5 Leerer Rest → unverändert:** Sucht man mit nichts, gibt es keine sinnvolle Rangfolge; der
  heutige Text ist die sichere Seite. Nach E4 der Spec 6 ist eine Nachricht nur aus dem Namen
  eines markierten Spiels eine Wahl und sucht gar nicht. Der Fall bleibt bei `Spiel: X: X` und
  bei Resten aus Satzzeichen.
- **A6 Spec 6 bleibt als abgenommener Stand stehen:** Die geänderten Detektoren stehen in
  REQ-SON-9 als Tabelle. Die betroffenen Tests ändern nur ihre Embedding-Sollwerte und einen
  Docstring. Das Review des End-PR sieht beides im Diff. Ein Amend der Spec 6 wäre eine
  Anforderungsänderung an einer abgenommenen, gemergten Spec, ohne Gewinn für Trace und Tests.
- **A7 Eval wählt das Spiel des Golden Sets:** `cmd_eval_spiel` kennt `spiel_id` und öffnet den
  Index ohnehin. Spiel und Wörterbuch kommen aus `spiele_im_index`, wie in der Pipe, nicht aus
  `spiel.json` allein, damit die Markierung dieselbe ist wie im Chat (nach `rag.py index`).
- **A8 Attrappen-Signaturen in `test_ketten.py`:** Die Attrappen `lambda frage, verlauf: …`
  (`test_ketten.py:150`, `:156`) dürfen weitere Parameter annehmen (`*_`, `**_`). Ihre
  Assertions bleiben. Das ist keine Änderung eines Sollwerts.
- **A9 Zielzahl ≥ 4/6:**
  - Das Issue verlangt „deutlich mehr als 1/6“.
  - Prognose 5/6: Die Originale der Varianten (401, 404, 406, 407, 412, 413) treffen ohne Namen
    6/6. Eine Variante verfehlt voraussichtlich wegen der Wortwahl, unabhängig vom Namen (F2).
  - Eine weitere Abweichung ist zugelassen, weil die Varianten umformuliert sind und nicht nur
    um den Namen ergänzt. Die Abnahme prüft die Namenswirkung, nicht die Wortwahl.
  - 6/6 wäre ein Ziel, das eine andere Spec (F2) erfüllen müsste.
- **A10 Abbruchbudget (Vorgabe des Koordinators, vor dem Start festgelegt):** Höchstens **2**
  Runden Code-Kritik. Blockieren darf nur:
  - eine falsche Zahl auf den Namens-Varianten (REQ-SON-12 (a) unter 4/6, oder ein Suchtext
    für 451–456, der nach REQ-SON-2 bis -5 anders lauten müsste);
  - eine Änderung an Fragen ohne Spielnamen (REQ-SON-6, REQ-SON-12 (b) und (c)).

  Alle anderen Befunde, auch konstruierte Kataloge, Randfälle der Präpositionsregel und
  Laufzeit jenseits von REQ-SON-13 in erfundenen Grenzlasten, werden Bekannte Grenze oder
  Folge-Issue und lösen keine neue Runde aus.
- **A11 Wächter-Ausnahme wie Spec 1 bis 6:** Es gibt keine Tier-Map und keinen CI-Anker, also
  keine server-seitige Neuberechnung des Tiers und keinen Wächter auf dem PR. Maßgeblich ist
  Tobias' Abnahme des End-PR.
- **A12 Vorabmessung als Skript neben der Spec:** wie A22 der Spec 6. Es liest nur `rag.py` und
  `test_chat.py`, schreibt nichts und braucht kein Netz. Die Zahlen zu `verlauf-v1` in der
  Grundlage stammen aus einem nicht eingecheckten Aufruf gegen das private Daten-Repo; im Repo
  steht nichts daraus. Kein Fragetext aus `verlauf-v1` und keine Aussage über den Inhalt eines
  Regelhefts steht in Spec oder Skript; geprüft per Abgleich gegen die Felder `frage` und
  `verlauf` von `golden_set_verlauf.json` (Fassung 1a: 0 wörtliche Treffer).
- **A13 Entscheidungsschritt und Fußzeile mit dem Suchtext:** Das Issue sagt „das Antwortmodell
  bekommt die Frage unverändert“. Der Entscheidungsschritt (A/B/C) urteilt über Frage und
  Treffer für den Nutzer, gehört also zur Antwortseite. Der Text ist dort derselbe wie heute.
- **A14 PR-Body (Hinweis des Spec-Kritikers, Runde 1):** Der PR-Body des End-PR nennt
  ausdrücklich:
  - die Abnahmeschwelle 4/6 für 451–456 (REQ-SON-12 (a), A9);
  - dass REQ-SON-11 auch die Trefferquoten von `messung/retrieval.py` für die Live-Golden-Sets
    mitändert: Jede Golden-Set-Frage, die ihr markiertes Spiel nennt, wird ab dann ohne den
    Namen gesucht. Die Zahlen vorher/nachher aus REQ-SON-12 (d) stehen daneben;
  - die geänderten Sollwerte der Spec-6-Tests (REQ-SON-9).

## Abgrenzung (nicht in dieser Spec)

- Umformulieren von Folgefragen mit dem Verlauf (F1), Synonyme (F2), Fehler im Antwortschritt
  (F3).
- Tippfehler, Beugungen und Komposita im Freitext (Spec 6 E7, F4 dort).
- Die Spielwahl selbst und alle Regeln von D' und Spec 6.
- Hybrid-Suche und Reranker: Sie nutzen dieselbe Suchanfrage, weil sie in `retrieve` aus
  `query` gebildet werden. Live sind sie aus, gemessen wird hier nichts dazu.

## Bekannte Grenzen

- **G1** Embeddings lassen sich in Unit-Tests nicht messen. Die Attrappe in REQ-SON-7 (3) und
  REQ-SON-11 zeigt nur, dass weniger Namen in der Anfrage die Rangfolge ändern können; die
  Größe zeigt allein die Abnahmemessung auf DH (REQ-SON-12) an sechs Fragen eines Spiels. Ob
  die Präposition mitzuentfernen nützt oder schadet, ist nicht getrennt gemessen (A4).
- **G2** Kurze oder rumpfhafte Reste werden gesucht, wie sie sind: „Und in Concordia?“ → „Und?“,
  „Ist Carcassonne wie Codenames?“ [Codenames] → „Ist Carcassonne wie?“. Die heutige Suche mit
  Namen ist dort nicht besser; eine Umformulierung wäre F1.
- **G3** Tippfehler-Reste bleiben: „Wie verdiene ich Geld in Food Chain Magnet?“ → „Wie verdiene
  ich Geld Magnet?“, weil nur der Alias „Food Chain“ exakt trifft. Gebeugte Namen
  („Stonesagas“) bleiben ganz stehen (E7).
- **G4** Im Chat eines nicht markierten Spiels bleibt der Name in der Suche (E1).
- **G5** Der Messlauf wirkt nur auf markierte Spiele der Datenkopie (E1). Eine Kopie ohne
  `rag.py index` nach dem Markieren misst den alten Zustand; der Smoke prüft die Zeile „im
  Freitext“.
- **G6** `messung/retrieval.py` übergibt einen leeren Verlauf. Solange `suchanfrage` den Verlauf
  nicht nutzt, ist das gleich; mit F1 muss das Werkzeug den Verlauf mitgeben.
- **G7** Bei konstruierten Resten bleibt Satzzeichen-Rest stehen: „Wie endet es (Concordia)?“ → „Wie endet es ( )?“, auch leere Anführungszeichen. Bei Komposita nimmt das Entfernen die davorstehende Präposition mit: „Was zählt im Concordia-Endspiel?“ → „Was zählt Endspiel?“. Beides ist nach REQ-SON-3 zulässig und nicht gemessen. Weitere Grenzen derselben Art, nicht gemessen:
  (1) `_naht` fügt zwischen Nicht-Satzzeichen ein Leerzeichen ein, das im Original nicht stand: „Wie endet es (Carcassonne)?“ → „Wie endet es ( )?“, „„Carcassonne“: wer beginnt?“ → „„ “: wer beginnt?“, ebenso beim Schrägstrich.
  (2) Der Geviertstrich `—` zählt nicht als Strich: „Wer beginnt — Carcassonne?“ → „Wer beginnt —?“.
  (3) Steht die Nennung am Anfang, fällt auch ein inhaltlicher Strich weg: „Carcassonne -1 Punkt?“ → „1 Punkt?“.
  (4) Bei einem Abschluss aus mehreren Zeichen bleibt das Komma stehen: „Wer beginnt, FCM?!“ → „Wer beginnt,?!“, ebenso bei „??“ und „...“. Die Spec legt nur einen Abschluss aus einem Zeichen fest.

## Folge-Issues

- **F1** Folgefragen mit dem Verlauf umformulieren („condense question“, Haken `verlauf` in
  `suchanfrage`); in `verlauf-v1` 405 und 408.
- **F2** Synonyme bzw. Wortwahl des Nutzers gegen die Wortwahl des Hefts (aus dem Chat mit
  Tobias); in `verlauf-v1` 409 und voraussichtlich eine der Varianten 451–456.
- **F3** Fehler im Antwortschritt trotz richtiger Seiten; in `verlauf-v1` 401, 410, 412.
- **F4** Präposition: getrennt messen, ob „nur Nennung“ oder „Nennung mit Präposition“ besser
  sucht (A4, G1), sobald ein größerer Korpus mit Namen vorliegt.
- **F5** Nennungen anderer Spiele aus der Suchanfrage (O2 B), nur wenn ein echter Verlauf den
  Fall zeigt.
- **F6** Sprachweg über denselben Weg wie Text (E2, Tobias' Zusatz): Die Spracheingabe ist nach
  der Erkennung Text und kann ab da denselben Weg nehmen wie eingetippter Text. Ziel: Der
  HA-Weg (`regelfrage`) läuft über dieselbe Spielwahl, dieselbe Nennungserkennung und
  `suchanfrage` wie der Chat, statt über `ordne_spiel` mit einem getrennten `spiel`-Feld. Dabei
  mitdenken: Fehler der Spracherkennung treffen die exakte Erkennung (E7 der Spec 6); das hängt
  an Issue #12 (Tippfehler-Toleranz).

## Berührte Pfade

- `rag.py`: `suchanfrage` (Signatur, Entfernen), Textstellen der Nennungen (neben
  `chat_nennungen`, dessen Ergebnis unverändert bleibt), `antworte_frage`, `werte_fragen`,
  `cmd_eval_spiel` (Spiel und Wörterbuch an den Haken), `SCHNITTSTELLE`, Kommentarblock „Spiel
  im Chat“ (A11 der Spec 6 aufgehoben)
- `openwebui_pipe.py`: `_antworte_index`, `_suche_spiel` (Suchanfrage an `retrieve`, Suchtext an
  `baue_nachrichten`), `MIN_SCHNITTSTELLE`, `_RAG_INDEX_WEG`; der Zweig `regelfrage.spiel` bleibt
  unverändert (E2)
- `messung/retrieval.py`: `trefferquote` (`:52`), `verzeichnis_anteil` (`:89`)
- `test_suchanfrage.py` (neu) oder neue Klassen in `test_chat.py`: REQ-SON-1 bis -6, -13;
  `test_chat.py` bestehende Tests unverändert (REQ-SON-8 (1)); neue Tests deshalb bevorzugt in
  der neuen Datei
- `test_pipe_index.py`: neue Tests REQ-SON-5, -7, -8, -14; Sollwerte aus REQ-SON-9
- `test_ketten.py`: neue Tests REQ-SON-10; Attrappen-Signaturen (A8)
- `test_messung_retrieval.py`: REQ-SON-11
- `test_mutationen.py`: neue Mutationen zu REQ-SON-1 bis -14, eingereiht beim Block „Praxisfragen
  und Ketten“ (`test_mutationen.py:976`); Suchmuster MK3/MK7 und `MIN_SCHNITTSTELLE`-Mutationen
  (`:549`, `:1635`, `:1706`) nachgezogen; ggf. neue Testdatei in `TESTS`
- `README.md`: Chat-Abschnitt (`README.md:869` „mit ihrem unveraenderten Text“), Eval/Ketten,
  Laufzeitzahlen
- `.specify/specs/suchanfrage-ohne-name/spec.md`, `vorabmessung.py`: diese Spec und ihr Beleg

Kein Pfad trifft die Sicherheits-Globs (`**/auth/**`, `**/security/**`, `**/payment/**`).

**Konfliktrisiko mit dem ungemergten Branch `devloop/einlese-qualitaet` (Spec 2), geprüft**
(`git diff main...devloop/einlese-qualitaet`, Basis `78f259b`):
- In `rag.py` ändert Spec 2 nur `aktualisiere_spiel`, `buch_stuecke`, `_buch_deklaration` und
  `_aktualisiere_buecher` (Hunks bei `:1233` bis `:1402`). Keine davon berührt diese Spec;
  `suchanfrage`, `antworte_frage`, `cmd_eval_spiel` und die Chat-Funktionen fasst Spec 2 nicht
  an.
- `openwebui_pipe.py`, `messung/`, `test_ketten.py` und `test_pipe_index.py` berührt Spec 2
  nicht.
- Einziger gemeinsamer Ort ist `test_mutationen.py`: Spec 2 ändert das Tupel `TESTS`, das Ende
  von `MUTATIONEN` und den `KOPIEREN`-Hunk. Neue Mutationen dieser Spec deshalb beim MK-Block
  einreihen, nicht am Ende. Eine neue Testdatei in `TESTS` ergibt dort einen kleinen, von Hand
  lösbaren Konflikt; neue Tests in bestehenden Dateien vermeiden ihn.

## Smoke

**Wer ruft den geänderten Pfad auf** (nachgesehen in main `a6aeda4`):
- **Open WebUI**, Chat mit dem Modell der Pipe `brettspiel_rag`:
  - `Pipe.pipe` (`openwebui_pipe.py:488`) → `_antworte` (`:498`) → `_antworte_index` (`:579`);
  - ohne `regelfrage.spiel` wählt `_spiel_aus_verlauf` (`:536`) über `rag.spiel_im_chat`;
  - danach `zerlege_verlauf` (`:590`) → `_suche_spiel` (`:599`) → `rag.retrieve` (`:464`) und
    `rag.baue_nachrichten` (`:469`);
  - neu dazwischen `rag.suchanfrage`.
- **Home Assistant** (`regelfrage`-Feld): `_antworte_index` → `_waehle_spiel(rf["spiel"])`
  (`:583`) → derselbe `_suche_spiel`. Bleibt unverändert (E2).
- **Eval:** `rag.py eval` → `cmd_eval_spiele` (`rag.py:2933`) → `cmd_eval_spiel` (`:2913`) →
  `werte_fragen` (`:2962`) → `antworte_frage` (`:2821`) → `suchanfrage` (`:2812`). Den Lauf
  `messung/lauf.py` (`fuehre_aus`, `messung/lauf.py:106`) hängt sich an `rag.antworte_frage`
  (`:123`, `:169`) und läuft damit denselben Weg.
- **Retrieval-Werkzeug:** `messung/retrieval.py` `trefferquote` (`:52`, Suche `:64`) und
  `verzeichnis_anteil` (`:89`, Suche `:108`).
- Kein anderer Aufrufer im Repo (grep `suchanfrage`: `rag.py`, `test_ketten.py`,
  `test_mutationen.py`). Kein MCP.

**Mess-Fallen (verbindlich):**
- Kein Test und kein Smoke im Live-Clone oder in einem Clone mit Symlinks auf Live-Daten.
- Messläufe nur auf einer **Kopie** von `data/` über `DATA_DIR` und `INDEX_PATH`, nie
  `messung/lauf.py --daten`.
- `golden_verlauf.json` per `cp`/`cat >` ablegen, nicht `mv` aus `/tmp`.
- Drachenhort ist Produktivsystem: vor dem Lauf Leerlauf prüfen (GPU, `/api/ps`,
  Comfy-Queue).

**Abnahme in einer Datenkopie** (Drachenhort, Konfiguration wie die Ausgangsmessung):
1. **Index:** In der Kopie sind wie in der Ausgangsmessung alle sechs Live-Spiele markiert.
   `rag.py index --alle` auf der Kopie: sechs Zeilen „im Freitext“, keine Embedding-Anfrage.
2. **Vorbedingung (ohne Netz, REQ-SON-12 (c)):** `suchanfrage` mit dem Katalog der Kopie über
   alle Texte von `golden_verlauf.json` → geändert genau 451–456. Die geänderten Texte liest der
   Betreiber: Nur Name und Präposition fehlen.
3. **Lauf:** `messung/lauf.py` mit `GOLDEN_DATEI=golden_verlauf.json` in ein neues Verzeichnis
   unter `verlauf-v1/` im Daten-Repo. Auswerten: 451–456 Soll-Seite unter Top 4 (Ziel ≥ 4/6),
   401–413 `abgerufen` je ID gleich `lauf-a`. Urteile mit Haiku nur berichten.
4. **Live-Golden-Sets (berichten):** `messung/retrieval.py trefferquote` vorher (Code
   `a6aeda4`) und nachher auf derselben Kopie, dazu die Zahl der Fragen mit geändertem Suchtext.
5. **Chat in Python gegen die Kopie** (`op.Pipe()` mit `INDEX_PATH` der Kopie, echtes Ollama):
   - Neuer Chat mit dem Text der Variante 455 (aus `golden_verlauf.json`) → Fußzeile Stonesaga,
     unter den Fundstellen eine Soll-Seite von 455.
   - Gegenfall: der Text ihres Originals 412 im Stonesaga-Chat → dieselben Fundstellen wie in
     `lauf-a` der Ausgangsmessung.
   - Gegenfall: „Spiel: Stonesaga: Stonesaga“ → keine leere Suche, Antwort mit Fußzeile.
   - Gegenfall: Aufruf mit `regelfrage: {"spiel": "Stonesaga"}` und dem Text von 455 →
     Fundstellen wie vor der Änderung (E2).

**Abbruchbudget** (A10): höchstens 2 Runden Code-Kritik. Blockieren dürfen nur eine falsche Zahl
auf 451–456 oder eine Änderung an Fragen ohne Spielnamen.

**Nach dem Deploy** (nur auf Drachenhort nachweisbar; Ausrollen nicht Teil dieser Spec):
- Reihenfolge: zuerst den Clone auf dem Host aktualisieren, dann die Pipe neu installieren
  (`MIN_SCHNITTSTELLE` 12). Eine alte Pipe nutzt das neue `rag.py` ohne Entfernen weiter; eine
  neue Pipe meldet ein altes `rag.py` sichtbar.
- In Open WebUI: die Fragen aus Schritt 5 im echten Chat; die Fundstellen-Fußzeile zeigt die
  Seiten der Frage.
- Home Assistant: eine Sprachfrage mit `regelfrage.spiel` antwortet wie vorher (E2).

## Tier

**T3**, ohne Tier-Map wie die sechs Specs davor. `derive-tier.js` mit den berührten Pfaden
(`rag.py`, `openwebui_pipe.py`, `messung/retrieval.py`, `README.md`, `test_suchanfrage.py`,
`test_pipe_index.py`, `test_ketten.py`, `test_mutationen.py`,
`.specify/specs/suchanfrage-ohne-name/spec.md`) findet keine Map und endet mit Exit 2:

```
derive-tier: no tier-map found under . (.devloop/ , tools/ , or root)
```

Damit greift „unbekannter Pfad → höchste Stufe“. Inhaltlich passend: Die Änderung bestimmt, mit
welchem Text jede Chat-Antwort sucht, ändert Detektoren einer gerade abgenommenen Spec und die
Schnittstelle zwischen Pipe und `rag.py`, und sie ändert, was der Messlauf misst. Ohne CI-Anker
gibt es keine server-seitige Neuberechnung (A11).
