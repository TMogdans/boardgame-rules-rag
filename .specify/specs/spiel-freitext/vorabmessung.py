#!/usr/bin/env python3
"""Vorabmessung der Station specify zu Spec spiel-freitext (REQ-SPF-5, -15, -16) -- Beleg, kein Produktcode.

Zwei Prototypen der Freitext-Erkennung (naiv, optimiert) gegen den Katalog aus test_chat.py
und gegen den synthetischen Katalog aus TestLaufzeit. Keine echten Daten, kein Netz.

    python .specify/specs/spiel-freitext/vorabmessung.py      (aus dem Repo-Wurzelverzeichnis)

Ausgabe: Laufzeit Median/Maximum ueber 5 Laeufe fuer Fall 2 und 3 aus REQ-SPF-16; Treffer der
Listen A, B und der Gegenfaelle aus REQ-SPF-15 Punkt 3 mit der Ueberlappungsregel aus REQ-SPF-5.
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


def nennt(text, formen, exakt_alle, optimiert=True):
    """Markierte Spiele, die text nennt. formen: [(Name, chat_norm-Form)] der markierten Spiele."""
    toks = woerter(text)
    belegt = set()
    for i in range(len(toks)):
        for j in range(i + 1, len(toks) + 1):
            if "".join(toks[i:j]) in exakt_alle:
                belegt |= set(range(i, j))
    fc = [(n, f, len(f), Counter(f)) for n, f in formen]
    maxl = max(l for _, _, l, _ in fc)
    treffer = set()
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
                if w == f:
                    treffer.add(n)
                    continue
                if ueberlappt:
                    continue
                if optimiert:
                    if L < 0.8 * lf or lf < 0.8 * L:
                        continue
                    if cw is None:
                        cw = Counter(w)
                    if 2 * sum((cw & cf).values()) / (L + lf) < 0.8:
                        continue
                    if difflib.SequenceMatcher(None, w, f).ratio() >= 0.8:
                        treffer.add(n)
                elif rag._treffer_wert(w, f, 0.8, True) >= 0.8:
                    treffer.add(n)
    return treffer


def laufzeit():
    spiele = [{"spiel_id": f"s{i}", "name": f"Spiel Nummer {i} Deluxe Edition", "aliase": [f"SN{i}"]}
              for i in range(250)]
    kat, _ = rag.katalog_aus_index(spiele)
    exakt = {rag.chat_norm(f) for n in kat for f in kat[n]}
    satz = ("Wie viel Geld bekomme ich eigentlich in der dritten Runde wenn ich vorher zwei Karten "
            "gespielt habe und der Marker auf dem Feld neben der Stadt liegt oder nicht")
    for fall, markiert, nutzer in ((2, 10, 50), (3, 20, 250)):
        formen = [(n, rag.chat_norm(f)) for n in list(kat)[:markiert] for f in kat[n]]
        for opt in (False, True):
            zeiten = []
            for _ in range(5):
                t = time.perf_counter()
                for _ in range(nutzer):
                    nennt(satz, formen, exakt, opt)
                zeiten.append((time.perf_counter() - t) * 1000)
            print(f"Fall {fall} ({markiert} markiert, {nutzer} Nutzer-Nachrichten) "
                  f"{'optimiert' if opt else 'naiv     '}: typisch {statistics.median(zeiten):.0f} ms, "
                  f"max {max(zeiten):.0f} ms")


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
           ("Kingdomino: wer beginnt?", "Kingdomino"), ("Wie endet Concordia?", "Concordia")]
LISTE_B = [("Wie funktioniert Angeln in Food Chain Magnat?", "Food Chain Magnate"),
           ("Was kostet Werbung bei Food-Chain-Magnate?", "Food Chain Magnate"), ("Wie in Carcasonne?", "Carcassonne"),
           ("Wie viele Karten in Terraformin Mars?", "Terraforming Mars"), ("Was ist Spirit Iland?", "Spirit Island"),
           ("Gehege in Arche Nowa?", "Arche Nova"), ("Wie geht Kingdomio?", "Kingdomino"),
           ("Concordias Ende?", "Concordia"), ("Wer gewinnt in Codename?", "Codenames"),
           ("Fluegelschlags Eier?", "Flügelschlag"),
           ("Wann explodiert der Kessel bei den Quacksalbern von Quedlinburg?", "Die Quacksalber von Quedlinburg")]
GEGEN = ["Carcassonneregeln?", "Kann ich wie in Dominion Karten kaufen?", "Wie viel Mars-Geld?", "Ist das Konkordanz?",
         "Welche Nova?", "Code?"]


def listen():
    formen = [(n, rag.chat_norm(f)) for n in M for f in T.KATALOG[n]]
    exakt = {rag.chat_norm(f) for n in T.KATALOG for f in T.KATALOG[n]}
    for name, liste in (("A", LISTE_A), ("B", LISTE_B)):
        ok = sum(nennt(q, formen, exakt) == {s} for q, s in liste)
        print(f"Liste {name}: Treffer {ok}/{len(liste)}")
    print(f"Gegenfaelle mit Treffer: {sum(bool(nennt(q, formen, exakt)) for q in GEGEN)}/{len(GEGEN)}")
    erste = [(q, sorted(nennt(q, formen, exakt))) for q in T.FRAGEN]
    print("100 Fragen mit Nennung:", [x for x in erste if x[1]])


if __name__ == "__main__":
    listen()
    laufzeit()
