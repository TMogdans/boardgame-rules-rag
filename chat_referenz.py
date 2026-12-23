#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Eingefrorene Ergebnisse von rag.spiel_im_chat am Stand 1e3a5c0 (Spec D', vor Spec spiel-freitext),
fuer REQ-SPF-14 (a): ohne Markierung bleibt jedes Ergebnis gleich.

    python chat_referenz.py --erzeuge      # braucht git, schreibt chat_referenz.json

Erzeugt mit rag.py aus REFERENZ_COMMIT (per `git show`, wie pipe_referenz.py), Katalog aus
test_chat.SPIELE ohne Markierung. Die Datei enthaelt Eingaben UND Ergebnisse; der Test
(test_chat.TestDStrichReferenz) erzeugt keine Eingaben neu:
  "spiele":   der Katalog [[Name, [Aliase]], ...]
  "einzeln":  [[Verlauf (Texte, abwechselnd Nutzer/Assistent), Ergebnis], ...] --
              jede der 100 Fragen aus test_chat.FRAGEN als erste Nachricht und im laufenden Chat
              nach den drei Starts aus test_laufender_chat_wechselt_nie_ueber_freitext
  "chats":    die 500 Chats des Eigenschaftstests aus REQ-SPF-13 (test_chat.eigenschafts_chats,
              fester Seed), Assistant-Nachrichten aus den Ergebnissen des alten Stands;
              "ergebnisse" je Nutzer-Nachricht [Index, Ergebnis] fuer das Praefix bis dorthin
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis

REFERENZ_COMMIT = "1e3a5c0"
JSON_PFAD = os.path.join(BASE, "chat_referenz.json")
STARTS = ("Spiel: Food Chain Magnate", "Spiel: Azul", "Wechsel zu Everdell")


def lade_alten_stand(tmp):
    quelle = subprocess.run(["git", "-C", BASE, "show", f"{REFERENZ_COMMIT}:rag.py"],
                            check=True, capture_output=True, text=True).stdout
    pfad = os.path.join(tmp, "rag.py")
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(quelle)
    spec = importlib.util.spec_from_file_location(f"rag_{REFERENZ_COMMIT}", pfad)
    alt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(alt)
    return alt


def erzeuge():
    import test_chat as T
    tmp = tempfile.mkdtemp()
    try:
        alt = lade_alten_stand(tmp)
        katalog, _ = alt.katalog_aus_index([{"spiel_id": alt.spiel_slug(n), "name": n, "aliase": a}
                                            for n, a in T.SPIELE])
        wb = alt.chat_woerterbuch(katalog)
        einzeln = []
        for q in T.FRAGEN:
            einzeln.append([[q], T.json_wert(alt.spiel_im_chat(T.chat(q), wb))])
        for start in STARTS:
            for q in T.FRAGEN:
                v = [start, "Ok.", q]
                einzeln.append([v, T.json_wert(alt.spiel_im_chat(T.chat(*v), wb))])
        chats = T.eigenschafts_chats(alt, wb)
        kopf = {"_erzeugt_mit": f"rag.py aus {REFERENZ_COMMIT} -- python chat_referenz.py --erzeuge",
                "seed": T.EIGENSCHAFT_SEED, "spiele": [[n, list(a)] for n, a in T.SPIELE]}
        with open(JSON_PFAD, "w", encoding="utf-8") as f:
            f.write("{" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in kopf.items()))
            f.write(',\n"einzeln": [\n' + ",\n".join(json.dumps(x, ensure_ascii=False) for x in einzeln))
            f.write('\n],\n"chats": [\n' + ",\n".join(json.dumps(x, ensure_ascii=False) for x in chats) + "\n]}\n")
        n = len(einzeln) + sum(len(c["ergebnisse"]) for c in chats)
        print(f"{len(einzeln)} Einzelfaelle + {len(chats)} Chats = {n} Eintraege -> {JSON_PFAD}")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    if "--erzeuge" not in sys.argv:
        sys.exit(__doc__)
    erzeuge()
