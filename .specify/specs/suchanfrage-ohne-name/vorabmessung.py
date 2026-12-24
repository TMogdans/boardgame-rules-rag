#!/usr/bin/env python3
"""Vorabmessung der Station specify zu Spec suchanfrage-ohne-name (REQ-SON-2 bis -6, -9, -13) -- Beleg, kein Produktcode.

Prototyp der Suchanfrage ohne Spielnamen: entfernt aus dem Suchtext die Nennungen (Spec
spiel-freitext, REQ-SPF-4/-7/-18) des GEWAEHLTEN Spiels samt direkt davorstehender Praeposition
und haengender Trenner. Gegen den Katalog aus test_chat.py (Markierung M aus REQ-SPF-15) und
gegen den synthetischen Katalog aus TestLaufzeit. Keine echten Daten, kein Netz, schreibt nichts.

    python .specify/specs/suchanfrage-ohne-name/vorabmessung.py      (aus dem Repo-Wurzelverzeichnis)

Ausgabe: Faelle mit Sollwert (je ok/FEHLT), Gleichheit fuer die 100 Fragen aus test_chat.FRAGEN,
Gleichlauf der entfernten Spiele mit rag.chat_nennungen, Laufzeit typisch (Median) / max ueber 5 Laeufe.
"""
import os
import re
import statistics
import sys
import time

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, WURZEL)
import testumgebung  # noqa: F401,E402
import rag  # noqa: E402
import test_chat as T  # noqa: E402

PRAEP = {"in", "im", "bei", "beim", "fuer", "zu", "zum", "von", "vom", "aus"}   # nach chat_norm (für -> fuer)
_WORT = re.compile(r"[^\W_]+")


def spannen_des_spiels(text, wb, spiel):
    """Zeichenspannen (anfang, ende) der Nennungen von `spiel` in text -- dieselbe Regel wie
    rag.chat_nennungen (exakt, E5-Verdraengung je Besitzer, E6 alle verbliebenen Besitzer)."""
    if not getattr(wb, "markiert", None) or spiel is None:
        return []
    ws = [(m.start(), m.end(), rag.chat_norm(m.group())) for m in _WORT.finditer(text or "")]
    ws = [w for w in ws if w[2]]
    n = len(ws)
    sp = []
    for i in range(n):
        s = ""
        for j in range(i, n):
            s += ws[j][2]
            if len(s) > wb.maxkey:
                break
            namen = wb.get(s)
            if namen:
                sp.append((i, j, namen))
    raus = []
    for i, j, namen in sp:
        if not namen & wb.markiert:
            continue
        bleiben = {x for x in namen
                   if not any(a <= i and j <= b and (a, b) != (i, j) and x not in andere for a, b, andere in sp)}
        if bleiben & wb.markiert and spiel in bleiben:
            raus.append((ws[i][0], ws[j][1], i))
    # Praeposition direkt davor (nur Leerraum dazwischen) mitnehmen
    erg = []
    for a, b, i in raus:
        if i > 0 and ws[i - 1][2] in PRAEP and text[ws[i - 1][1]:a].strip() == "":
            a = ws[i - 1][0]
        erg.append((a, b))
    return erg


def suchanfrage(frage, verlauf=None, spiel=None, wb=None):
    sp = spannen_des_spiels(frage, wb, spiel)
    if not sp:
        return frage
    sp.sort()
    teile, pos = [], 0
    for a, b in sp:
        if a < pos:              # ueberlappend (gleiche Wortfolge doppelt) -> zusammenfassen
            pos = max(pos, b)
            continue
        teile.append(frage[pos:a])
        pos = b
    teile.append(frage[pos:])
    rest = "\x00".join(teile)
    rest = re.sub(r"[-‐–]?\x00[-‐–]?", " ", rest)               # Bindestrich am Schnitt ("Stonesaga-Regeln")
    rest = re.sub(r"^\s*['’]s\b", "", rest)
    rest = re.sub(r"\s+['’]s\b", " ", rest)                       # "Stonesaga's" -> Apostroph-s weg
    rest = re.sub(r"\s+", " ", rest).strip()
    rest = re.sub(r"\s+([,.;:?!])", r"\1", rest)                 # kein Leerraum vor Satzzeichen
    rest = re.sub(r"^[\s,;:\-–]+", "", rest)                     # haengende Trenner vorn
    rest = re.sub(r"([,;:])(?=[?!.]?$)", "", rest)               # REQ-SON-3 (d): hängendes , ; : am Ende weg
    rest = re.sub(r"([,;:])\1+", r"\1", rest)                    # REQ-SON-3 (d): doppelte Trenner -> einer
    if not _WORT.search(rest):
        return frage                                               # nichts uebrig -> unveraendert (REQ-SON-5)
    return rest


def wb_m():
    return rag.chat_woerterbuch(T.KATALOG, T.M)


FAELLE = [   # (Text, gewaehltes Spiel, Soll)
    ("Wie punktet man in Food Chain Magnate?", "Food Chain Magnate", "Wie punktet man?"),
    ("Wer beginnt bei FCM?", "Food Chain Magnate", "Wer beginnt?"),
    ("Wie geht der Marketingteil in Food Chain?", "Food Chain Magnate", "Wie geht der Marketingteil?"),
    ("Spirit-Island-Regeln zur Angst?", "Spirit Island", "Regeln zur Angst?"),
    ("Was kostet ein Projekt bei Terraforming?", "Terraforming Mars", "Was kostet ein Projekt?"),
    ("Kingdomino: wer beginnt?", "Kingdomino", "wer beginnt?"),
    ("Wie viele Eier bei Fluegelschlag?", "Flügelschlag", "Wie viele Eier?"),
    ("Was kostet Werbung in Food Chain Magnat?", "Food Chain Magnate", "Was kostet Werbung Magnat?"),
    ("Woher weiß ich bei Carcassonne, was eine Wiese zählt?", "Carcassonne", "Woher weiß ich, was eine Wiese zählt?"),
    ("Welche Aktionen kann ich bei Concordia auf dem Meer machen?", "Concordia",
     "Welche Aktionen kann ich auf dem Meer machen?"),
    ("Was macht Carcassonne's Abt?", "Carcassonne", "Was macht Abt?"),
    ("Und in Concordia?", "Concordia", "Und?"),
    ("Concordia", "Concordia", "Concordia"),                       # nichts uebrig -> unveraendert
    ("Concordias Ende?", "Concordia", "Concordias Ende?"),          # Beugung: keine Nennung (E7, G3)
    ("Wie in Carcasonne?", "Carcassonne", "Wie in Carcasonne?"),    # Tippfehler: keine Nennung
    ("Ist Carcassonne wie Codenames?", "Codenames", "Ist Carcassonne wie?"),   # anderes Spiel bleibt (O2 A)
    ("Ist Carcassonne wie Codenames?", "Carcassonne", "Ist wie Codenames?"),
    ("Kann ich wie in Dominion Karten kaufen?", "Kingdomino", "Kann ich wie in Dominion Karten kaufen?"),
    ("Wie endet das Spiel?", "Concordia", "Wie endet das Spiel?"),  # "Das Spiel" nicht markiert
    ("Wie viel Mars-Geld?", "Terraforming Mars", "Wie viel Mars-Geld?"),
    ("Wer beginnt, FCM?", "Food Chain Magnate", "Wer beginnt?"),          # REQ-SON-3 (d): Trenner am Ende
    ("Wer, FCM, beginnt?", "Food Chain Magnate", "Wer, beginnt?"),        # REQ-SON-3 (d): doppelte Trenner
]


def faelle():
    wb = wb_m()
    ok = 0
    for text, spiel, soll in FAELLE:
        ist = suchanfrage(text, [], spiel, wb)
        ok += ist == soll
        print(f"  {'ok   ' if ist == soll else 'FEHLT'} {text!r} [{spiel}] -> {ist!r}" + ("" if ist == soll else f" (soll {soll!r})"))
    print(f"Faelle: {ok}/{len(FAELLE)}")
    return ok, len(FAELLE)


PIPE_FAELLE = [   # Katalog der Pipe-Fixtures (test_pipe_index.py): neue Sollwerte der Spec-6-Detektoren (REQ-SON-9)
    ("Wie verdiene ich Geld in Food Chain Magnate?", "Food Chain Magnate", False, "Wie verdiene ich Geld?"),
    ("Wie verdiene ich Geld in Food Chain Magnet?", "Food Chain Magnate", False, "Wie verdiene ich Geld Magnet?"),
    ("Ist Food Chain Magnate wie Brass?", "Brass: Birmingham", False, "Ist Food Chain Magnate wie?"),
    ("Wie viel Geld gibt es bei Brass Birmingham?", "Brass: Birmingham", False, "Wie viel Geld gibt es?"),
    ("Wie baue ich die Kette bei Brass?", "Brass: Birmingham", False, "Wie baue ich die Kette?"),
    ("Ist das wie Food Chain Magnate?", "Brass: Birmingham", False, "Ist das wie Food Chain Magnate?"),
    ("Wie viel Geld gibt es bei Bras?", "Food Chain Magnate", False, "Wie viel Geld gibt es bei Bras?"),
    # mit Brass: Lancashire (Alias "Brass", nicht markiert) wie test_mehrdeutig_fragt_nach
    ("Wie viel Geld gibt es bei Brass?", "Brass: Lancashire", True, "Wie viel Geld gibt es?"),
    ("Wie viel Geld gibt es bei Brass: Lancashire?", "Brass: Lancashire", True,
     "Wie viel Geld gibt es bei Brass: Lancashire?"),
]


def pipe_faelle():
    an, bn, ln = "Food Chain Magnate", "Brass: Birmingham", "Brass: Lancashire"
    sp = [{"spiel_id": "food-chain-magnate", "name": an, "aliase": ["FCM", "Food Chain"]},
          {"spiel_id": "brass-birmingham", "name": bn, "aliase": ["Brass"]}]
    sp3 = sp + [{"spiel_id": "brass-lancashire", "name": ln, "aliase": ["Brass"]}]
    wbs = {False: rag.chat_woerterbuch(rag.katalog_aus_index(sp)[0], {an, bn}),
           True: rag.chat_woerterbuch(rag.katalog_aus_index(sp3)[0], {an, bn})}
    ok = 0
    for text, spiel, mit_l, soll in PIPE_FAELLE:
        ist = suchanfrage(text, [], spiel, wbs[mit_l])
        ok += ist == soll
        print(f"  {'ok   ' if ist == soll else 'FEHLT'} {text!r} [{spiel}] -> {ist!r}" + ("" if ist == soll else f" (soll {soll!r})"))
    print(f"Pipe-Faelle: {ok}/{len(PIPE_FAELLE)}")
    return ok, len(PIPE_FAELLE)


def nur_nennung_fehlt(frage, rest, spiel, wb):
    """REQ-SON-4 (natuerlicher Satz): Die Woerter des Rests sind genau die Woerter der Frage ohne die Woerter
    der entfernten Spannen (Nennung, ggf. eine Praeposition davor, ein Apostroph-s danach) -- gleiche
    Reihenfolge, gleiche Schreibung; kein Stoppwort und kein anderes Wort faellt weg."""
    if rest == frage:
        return True
    sp = spannen_des_spiels(frage, wb, spiel)
    erwartet = []
    for m in _WORT.finditer(frage):
        if any(a <= m.start() and m.end() <= b for a, b in sp):
            continue
        if m.group().lower() == "s" and frage[m.start() - 1:m.start()] in ("'", "’") and \
                any(b == m.start() - 1 for _, b in sp):
            continue
        erwartet.append(m.group())
    return _WORT.findall(rest) == erwartet


def natuerlich():
    wb = wb_m()
    paare = [(t, s) for t, s, _ in FAELLE] + [(q, sp) for q in T.FRAGEN for sp in T.KATALOG]
    ok = sum(nur_nennung_fehlt(t, suchanfrage(t, [], s, wb), s, wb) for t, s in paare)
    print(f"Natuerlicher Satz (nur die Nennung fehlt): {ok}/{len(paare)}")
    return ok, len(paare)


def gleichheit():
    """Jede der 100 Fragen, je mit jedem Spiel des Katalogs als gewaehltem: wie viele Paare aendern sich?
    Ohne Markierung: keines. Mit M: nur Paare, in denen die Frage das gewaehlte Spiel nennt."""
    wb0 = rag.chat_woerterbuch(T.KATALOG)
    wb = wb_m()
    paare = geaendert0 = geaendert = falsch = 0
    for q in T.FRAGEN:
        genannt = rag.chat_nennungen(q, wb)[0]
        for spiel in T.KATALOG:
            paare += 1
            geaendert0 += suchanfrage(q, [], spiel, wb0) != q
            neu = suchanfrage(q, [], spiel, wb)
            geaendert += neu != q
            falsch += (neu != q) != (spiel in genannt)
    print(f"Gleichheit 100 Fragen x {len(T.KATALOG)} Spiele = {paare} Paare: ohne Markierung geaendert {geaendert0}, "
          f"mit M geaendert {geaendert} (Soll: genau die Paare mit Nennung des gewaehlten Spiels), Abweichung {falsch}")
    return geaendert0, falsch


def laufzeit():
    satz = ("Wie viel Geld bekomme ich eigentlich in der dritten Runde wenn ich vorher zwei Karten "
            "gespielt habe und der Marker auf dem Feld neben der Stadt liegt oder nicht")
    spiele = [{"spiel_id": f"s{i}", "name": f"Spiel Nummer {i} Deluxe Edition", "aliase": [f"SN{i}"]}
              for i in range(250)]
    katalog = rag.katalog_aus_index(spiele)[0]
    wb = rag.chat_woerterbuch(katalog, {f"Spiel Nummer {i} Deluxe Edition" for i in range(20)})
    text = satz + " bei Spiel Nummer 7 Deluxe Edition und SN7?"
    for name, n in (("eine Frage", 1), ("500 Fragen", 500)):
        zeiten = []
        for _ in range(5):
            t = time.perf_counter()
            for _ in range(n):
                erg = suchanfrage(text, [], "Spiel Nummer 7 Deluxe Edition", wb)
            zeiten.append(time.perf_counter() - t)
        print(f"Laufzeit {name} (250 Spiele, 20 markiert, 25+ Woerter): typisch {statistics.median(zeiten)*1000:.3f} ms, "
              f"max {max(zeiten)*1000:.3f} ms")
    print(f"  Ergebnis: {erg!r}")


if __name__ == "__main__":
    faelle()
    pipe_faelle()
    natuerlich()
    gleichheit()
    laufzeit()
