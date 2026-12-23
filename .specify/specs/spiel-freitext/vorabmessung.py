#!/usr/bin/env python3
"""Vorabmessung der Station specify zu Spec spiel-freitext (REQ-SPF-4, -7, -15, -16, -18) -- Beleg, kein Produktcode.

Prototyp der Freitext-Erkennung gegen den Katalog aus test_chat.py und gegen den synthetischen
Katalog aus TestLaufzeit. Keine echten Daten, kein Netz. Seit Fassung 5 (E7) NUR EXAKT; die
unscharfe Variante (unscharf=True, naiv/optimiert) bleibt nur als Vergleich fuer die Laufzeit.

    python .specify/specs/spiel-freitext/vorabmessung.py      (aus dem Repo-Wurzelverzeichnis)

Ausgabe: Laufzeit Median/Maximum ueber 5 Laeufe fuer Fall 2 und 3 aus REQ-SPF-16; Treffer der
Listen A, B und der Gegenfaelle aus REQ-SPF-15 Punkt 3 (nur exakt, E7); Faelle zu E5/E6
(REQ-SPF-18, -7); Warnungen des Indexlaufs (REQ-SPF-19, E8) samt Laufzeit.
"""
import os
import re
import statistics
import sys
import time
import difflib
from collections import Counter

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, WURZEL)
import testumgebung  # noqa: F401,E402
import rag  # noqa: E402
import test_chat as T  # noqa: E402


def woerter(text):
    return [t for t in (rag.chat_norm(t) for t in re.findall(r"\w+", text)) if t]


def nennt(text, formen, exakt_alle, optimiert=True, unscharf=False):
    """Markierte Spiele, die text nennt. formen: [(Name, chat_norm-Form)] der markierten Spiele.
    exakt_alle: {chat_norm-Schreibweise: {Namen}} ALLER Spiele im Index (markiert oder nicht).
    Fassung 4 (E5): eine exakte Nennung, deren Wortfolge echt in der exakten Wortfolge eines
    anderen Spiels liegt, faellt weg ("Brass" in "Brass Lancashire")."""
    toks = woerter(text)
    belegt = set()
    spannen = []                     # (i, j, Namen) jeder exakten Schreibweise irgendeines Spiels
    for i in range(len(toks)):
        for j in range(i + 1, len(toks) + 1):
            namen = exakt_alle.get("".join(toks[i:j]))
            if namen:
                belegt |= set(range(i, j))
                spannen.append((i, j, set(namen)))
    markiert = {n for n, _ in formen}
    treffer = set()
    for i, j, namen in spannen:
        # E5 je Besitzer: verdraengt, wenn eine laengere exakte Wortfolge eines ANDEREN Spiels die
        # Spanne ganz enthaelt. E6 (Fassung 4a): bleibt ein markierter Besitzer, zaehlen alle
        # verbliebenen Besitzer der Schreibweise (auch nicht markierte) -> mehrdeutig.
        bleiben = {n for n in namen
                   if not any(a <= i and j <= b and (a, b) != (i, j) and n not in andere
                              for a, b, andere in spannen)}
        if bleiben & markiert:
            treffer |= bleiben
    if not unscharf:                 # E7 (Fassung 5): im Freitext nur exakte Nennungen
        return treffer
    fc = [(n, f, len(f), Counter(f)) for n, f in formen]
    maxl = max(l for _, _, l, _ in fc)
    for i in range(len(toks)):
        w = ""
        for j in range(i, len(toks)):
            w += toks[j]
            L = len(w)
            if optimiert and L * 0.8 > maxl:
                break
            ueberlappt = any(k in belegt for k in range(i, j + 1))
            cw = None
            for n, f, lf, cf in fc:
                if w == f or ueberlappt:     # exakte Nennungen kamen oben (mit E5-Verdraengung)
                    continue
                if optimiert:
                    if L < 0.8 * lf or lf < 0.8 * L:
                        continue
                    if cw is None:
                        cw = Counter(w)
                    if 2 * sum((cw & cf).values()) / (L + lf) < 0.8:
                        continue
                    if difflib.SequenceMatcher(None, w, f).ratio() >= 0.8:
                        treffer |= exakt_alle.get(f, {n})   # E6/A27: auch unscharf alle Besitzer
                elif rag._treffer_wert(w, f, 0.8, True) >= 0.8:
                    treffer |= exakt_alle.get(f, {n})
    return treffer


def exakt_aus(kat):
    ex = {}
    for n, fs in kat.items():
        for f in fs:
            ex.setdefault(rag.chat_norm(f), set()).add(n)
    return ex


def e5():
    """Faelle zu E5 (REQ-SPF-18, laengster Titel verdraengt enthaltene kuerzere) und E6 (REQ-SPF-7,
    gemeinsame Schreibweise mit nicht markiertem Spiel)."""
    def pruefe(spiele, markiert, text):
        kat, _ = rag.katalog_aus_index([{"spiel_id": rag.spiel_slug(n), "name": n, "aliase": a} for n, a in spiele])
        formen = [(n, rag.chat_norm(f)) for n in markiert for f in kat[n]]
        return sorted(nennt(text, formen, exakt_aus(kat)))
    brass = [("Brass: Birmingham", ["Brass"]), ("Brass: Lancashire", [])]
    brass_geteilt = [("Brass: Birmingham", ["Brass"]), ("Brass: Lancashire", ["Brass"])]
    fcm = [("Food Chain Magnate", ["FCM", "Food Chain"]), ("Food Chain Island", [])]
    faelle = [
        (brass, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass: Lancashire?", []),
        (brass[:1], ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass: Lancashire?", ["Brass: Birmingham"]),
        (brass, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass?", ["Brass: Birmingham"]),
        (fcm, ["Food Chain Magnate"], "Wie endet Food Chain Island?", []),
        (fcm[:1], ["Food Chain Magnate"], "Wie endet Food Chain Island?", ["Food Chain Magnate"]),
        ([("Everdell", []), ("Everdell: Pearlbrook", ["Pearlbrook"])], ["Everdell", "Everdell: Pearlbrook"],
         "Wie geht Everdell: Pearlbrook?", ["Everdell: Pearlbrook"]),
        ([("7 Wonders", []), ("7 Wonders: Duel", ["Duel"])], ["7 Wonders"], "Wer beginnt bei 7 Wonders Duel?", []),
        ([("Food Chain Magnate", []), ("Magnate Island", [])], ["Food Chain Magnate"],
         "Ist Food Chain Magnate Island ein Spiel?", ["Food Chain Magnate"]),
        # E6 (Fassung 4a): gemeinsame Schreibweise mit einem nicht markierten Spiel -> beide genannt
        (brass_geteilt, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass?",
         ["Brass: Birmingham", "Brass: Lancashire"]),
        (brass_geteilt, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Bras?", []),   # E7: nur exakt
        (brass_geteilt, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass: Lancashire?", []),
        (brass_geteilt, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass Birmingham?", ["Brass: Birmingham"]),
        # G12 (Fassung 5): Tippfehler im LAENGEREN Titel verdraengt nicht; das exakte "Brass" bleibt
        (brass, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass Lancashir?", ["Brass: Birmingham"]),
        (brass_geteilt, ["Brass: Birmingham"], "Wie viel Geld gibt es bei Brass Lancashir?",
         ["Brass: Birmingham", "Brass: Lancashire"]),
    ]
    ok = 0
    for spiele, markiert, text, soll in faelle:
        ist = pruefe(spiele, markiert, text)
        ok += ist == soll
        print(("OK " if ist == soll else "XX ") + f"{text!r}: {ist} (soll {soll})")
    print(f"E5-Faelle: {ok}/{len(faelle)}")


def laufzeit():
    spiele = [{"spiel_id": f"s{i}", "name": f"Spiel Nummer {i} Deluxe Edition", "aliase": [f"SN{i}"]}
              for i in range(250)]
    kat, _ = rag.katalog_aus_index(spiele)
    exakt = exakt_aus(kat)
    satz = ("Wie viel Geld bekomme ich eigentlich in der dritten Runde wenn ich vorher zwei Karten "
            "gespielt habe und der Marker auf dem Feld neben der Stadt liegt oder nicht")
    for fall, markiert, nutzer in ((2, 10, 50), (3, 20, 250)):
        formen = [(n, rag.chat_norm(f)) for n in list(kat)[:markiert] for f in kat[n]]
        for art, kw in (("exakt (E7)          ", {}), ("unscharf, optimiert ", {"unscharf": True})):
            zeiten = []
            for _ in range(5):
                t = time.perf_counter()
                for _ in range(nutzer):
                    nennt(satz, formen, exakt, **kw)
                zeiten.append((time.perf_counter() - t) * 1000)
            print(f"Fall {fall} ({markiert} markiert, {nutzer} Nutzer-Nachrichten) {art}: "
                  f"typisch {statistics.median(zeiten):.1f} ms, max {max(zeiten):.1f} ms")


M = ["Food Chain Magnate", "Spirit Island", "Terraforming Mars", "Carcassonne", "Codenames", "Flügelschlag",
     "Arche Nova", "Die Quacksalber von Quedlinburg", "Kingdomino", "Concordia"]
LISTE_A = [("Wie punktet man in Food Chain Magnate?", "Food Chain Magnate"), ("Wer beginnt bei FCM?", "Food Chain Magnate"),
           ("Wie geht der Marketingteil in Food Chain?", "Food Chain Magnate"),
           ("Spirit-Island-Regeln zur Angst?", "Spirit Island"),
           ("Wie viele Karten in Terraforming Mars?", "Terraforming Mars"),
           ("Was kostet ein Projekt bei Terraforming?", "Terraforming Mars"),
           ("Wie wertet man Wiesen in Carcassonne?", "Carcassonne"), ("Wer gibt in Codenames die Hinweise?", "Codenames"),
           ("Wie viele Eier legt man in Flügelschlag?", "Flügelschlag"), ("Wie viele Eier bei Fluegelschlag?", "Flügelschlag"),
           ("Was ist Wingspan im Deutschen?", "Flügelschlag"), ("Wie baut man Gehege in Arche Nova?", "Arche Nova"),
           ("Wie funktioniert Ark Nova solo?", "Arche Nova"),
           ("Was macht die Kreuzspinne bei Quacksalber?", "Die Quacksalber von Quedlinburg"),
           ("Kingdomino: wer beginnt?", "Kingdomino"), ("Wie endet Concordia?", "Concordia"),
           ("Was kostet Werbung bei Food-Chain-Magnate?", "Food Chain Magnate"),
           # Tippfehler im Namen, aber der Alias "Food Chain" steht exakt darin -> exakte Nennung
           ("Wie funktioniert Angeln in Food Chain Magnat?", "Food Chain Magnate")]
# Liste B (Fassung 5, E7): Tippfehler und Beugungen -- Soll: KEINE Nennung (Wert = das Spiel, das unscharf gemeint waere)
LISTE_B = [("Wie in Carcasonne?", "Carcassonne"),
           ("Wie viele Karten in Terraformin Mars?", "Terraforming Mars"), ("Was ist Spirit Iland?", "Spirit Island"),
           ("Gehege in Arche Nowa?", "Arche Nova"), ("Wie geht Kingdomio?", "Kingdomino"),
           ("Concordias Ende?", "Concordia"), ("Wer gewinnt in Codename?", "Codenames"),
           ("Fluegelschlags Eier?", "Flügelschlag"),
           ("Wann explodiert der Kessel bei den Quacksalbern von Quedlinburg?", "Die Quacksalber von Quedlinburg")]
GEGEN = ["Carcassonneregeln?", "Kann ich wie in Dominion Karten kaufen?", "Wie viel Mars-Geld?", "Ist das Konkordanz?",
         "Welche Nova?", "Code?"]


def listen():
    formen = [(n, rag.chat_norm(f)) for n in M for f in T.KATALOG[n]]
    exakt = exakt_aus(T.KATALOG)
    ok = sum(nennt(q, formen, exakt) == {s} for q, s in LISTE_A)
    print(f"Liste A (Pflicht, exakt): Treffer {ok}/{len(LISTE_A)}")
    ohne = sum(nennt(q, formen, exakt) == set() for q, _ in LISTE_B)
    print(f"Liste B (Tippfehler/Beugung, Soll keine Nennung): ohne Nennung {ohne}/{len(LISTE_B)}")
    print(f"Liste B unscharf (nur Vergleich, Fassung 4a): Treffer "
          f"{sum(nennt(q, formen, exakt, unscharf=True) == {s} for q, s in LISTE_B)}/{len(LISTE_B)}")
    kat_c = dict(T.KATALOG)
    kat_c.update(rag.katalog_aus_index([{"spiel_id": "felsensaga", "name": "Felsensaga", "aliase": []},
                                         {"spiel_id": "stonesago", "name": "Stonesago", "aliase": []}])[0])
    formen_c = formen + [(n, rag.chat_norm(f)) for n in ("Felsensaga", "Stonesago") for f in kat_c[n]]
    liste_c = ["Wie funktioniert Angeln in Felsensage?", "Wie geht Angeln bei Stone Age?",
               "Kann ich wie in Domiinon Karten kaufen?", "Wie viel Geld gibt es bei Bras Birmingam?"]
    print("Liste C (Tippfehler/Fremdtitel, Soll keine Nennung):",
          [(q, sorted(nennt(q, formen_c, exakt_aus(kat_c)))) for q in liste_c])
    print(f"Gegenfaelle mit Treffer: {sum(bool(nennt(q, formen, exakt)) for q in GEGEN)}/{len(GEGEN)}")
    erste = [(q, sorted(nennt(q, formen, exakt))) for q in T.FRAGEN]
    print("100 Fragen mit Nennung:", [x for x in erste if x[1]])


def warnungen(kat, markiert):
    # kat: {Name: [Schreibweisen im Original: Name, Aliase, spiel_id]} -- NICHT katalog_aus_index (dort sind die
    # Wortgrenzen schon weg); die Wortfolge wird wie im Chat aus den Woertern der Schreibweise gebildet.
    """REQ-SPF-19 (E8): Paare (markiertes M, anderes B, Schreibweise von M), bei denen eine Schreibweise
    von M als echte Wortfolge (kuerzer) in einer Schreibweise von B liegt und B diese Schreibweise nicht
    selbst traegt (sonst E6: Rueckfrage, kein stilles Waehlen)."""
    eigene = {n: {rag.chat_norm(f) for f in fs} for n, fs in kat.items()}
    folgen = {n: [woerter(f) for f in fs] for n, fs in kat.items()}
    out = set()
    for m in markiert:
        for f in eigene[m]:
            for b, ws in folgen.items():
                if b == m or f in eigene[b]:
                    continue
                for w in ws:
                    if any("".join(w[i:j]) == f for i in range(len(w)) for j in range(i + 1, len(w) + 1)
                           if j - i < len(w)):
                        out.add((m, b, f))
    return sorted(out)


def warnfaelle():
    def k(spiele):
        return {n: [n, *a, rag.spiel_slug(n)] for n, a in spiele}
    bb, bl, blg = ("Brass: Birmingham", ["Brass"]), ("Brass: Lancashire", []), ("Brass: Lancashire", ["Brass"])
    faelle = [([bb, bl], ["Brass: Birmingham"], [("Brass: Birmingham", "Brass: Lancashire", "brass")]),
              ([bb], ["Brass: Birmingham"], []),
              ([bb, bl], [], []),
              ([bb, blg], ["Brass: Birmingham"], []),
              ([bb, bl], ["Brass: Birmingham", "Brass: Lancashire"], [("Brass: Birmingham", "Brass: Lancashire", "brass")]),
              ([("Go", []), ("Gorilla Kings", [])], ["Go"], []),
              ([("Everdell", []), ("Everdell: Pearlbrook", ["Pearlbrook"])], ["Everdell"],
               [("Everdell", "Everdell: Pearlbrook", "everdell")])]
    ok = 0
    for spiele, markiert, soll in faelle:
        ist = warnungen(k(spiele), markiert)
        ok += ist == soll
        print(("OK " if ist == soll else "XX ") + f"{[n for n, _ in spiele]} markiert {markiert}: {ist}")
    print(f"Warnfaelle: {ok}/{len(faelle)}")
    print("Warnungen Katalog test_chat.py (SPIELE, roh) mit Markierung M:", warnungen(k(T.SPIELE), M))
    print("... mit allen 52 markiert:", warnungen(k(T.SPIELE), [n for n, _ in T.SPIELE]))
    kat = {f"Spiel Nummer {i} Deluxe Edition": [f"Spiel Nummer {i} Deluxe Edition", f"SN{i}", f"s{i}"] for i in range(250)}
    zeiten = []
    for _ in range(5):
        t = time.perf_counter()
        warnungen(kat, list(kat)[:20])
        zeiten.append((time.perf_counter() - t) * 1000)
    print(f"Warnpruefung 250 Spiele, 20 markiert: typisch {statistics.median(zeiten):.0f} ms, max {max(zeiten):.0f} ms")


if __name__ == "__main__":
    listen()
    e5()
    warnfaelle()
    laufzeit()
