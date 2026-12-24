#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
messung/retrieval.py -- Trefferquote je Spiel und Verzeichnis-Anteil, mit Fake-Embedding, ohne Ollama.

    python test_messung_retrieval.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis
import rag  # noqa: E402
import test_eval_spiele as tes  # noqa: E402  -- nur seine Testdaten (Fake-Embedding, Chunks, Golden Sets)
from messung import retrieval as r  # noqa: E402


class RetrievalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "data")
        patches = [mock.patch.object(rag, "DATA_DIR", self.data),
                   mock.patch.object(rag, "INDEX_PATH", os.path.join(self.data, "index.sqlite")),
                   mock.patch.object(rag, "embed", tes.fake_embed),
                   mock.patch.multiple(rag, CHUNK_SIZE=400, CHUNK_OVERLAP=150, HYBRID=False, RERANK=False),
                   mock.patch.dict(os.environ, {"DROP_TYPES": "flavor"})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        inhalt = dict(tes.c(tes.A, tes.AN, 4, 9, "Inhalt\nGeld ..... 3\nKette ..... 5"), route="vision")
        for name, chunks, gs in ((tes.AN, tes.FCM + [inhalt], tes.GS_A), (tes.BN, tes.BRASS, tes.GS_B)):
            meta = rag.lege_spiel_an(name)
            rag.schreibe_jsonl(rag.knowledge_pfad(meta["spiel_id"]), chunks)
            with open(os.path.join(self.data, meta["spiel_id"], "golden_set.json"), "w", encoding="utf-8") as f:
                json.dump(gs, f)

    def test_trefferquote_je_spiel_ohne_verweigerungsfragen(self):
        zeilen = []
        with contextlib.redirect_stdout(io.StringIO()):
            erg = r.trefferquote(ausgabe=zeilen.append)
        # FCM: Geld (11) und Kette (6) getroffen, Kanal (Seite 3) gibt es nur bei Brass; Frage 4 ist eine
        # Verweigerungsfrage und zaehlt nicht. Brass: Kanal (3) getroffen.
        self.assertEqual(erg["je_spiel"], {tes.A: (2, 3), tes.B: (1, 1)})
        self.assertEqual(erg["gesamt"], (3, 4))
        self.assertEqual(erg["verfehlt"], [f"{tes.A}/3"])
        self.assertIn("GESAMT 3/4", zeilen[-1])

    def test_verzeichnis_anteil_und_keine_regelheft_texte_in_der_ausgabe(self):
        aus = os.path.join(self.tmp.name, "vz.jsonl")
        with contextlib.redirect_stdout(io.StringIO()):
            summe = r.verzeichnis_anteil(aus, ausgabe=lambda *_: None)
        # FCM: 4 Fragen x 3 Chunks (flavor ist im Index gedroppt); der Inhalt-Chunk (Vision, 2 von 3 Zeilen
        # enden auf eine Zahl) ist bei jeder Frage dabei.
        self.assertEqual(summe[tes.A], {"treffer": 12, "vision": 4, "verzeichnis": 4})
        self.assertEqual(summe[tes.B]["vision"], 0)
        with open(aus, encoding="utf-8") as f:
            zeilen = [json.loads(z) for z in f]
        self.assertEqual(len(zeilen), 14)
        self.assertNotIn("text", zeilen[0])
        self.assertNotIn("anfang", zeilen[0])
        # hoehere Schwelle: 0.67 < 0.9 -> kein Verzeichnis-Treffer mehr
        with contextlib.redirect_stdout(io.StringIO()):
            summe = r.verzeichnis_anteil(aus, schwelle=0.9, ausgabe=lambda *_: None)
        self.assertEqual(summe[tes.A]["verzeichnis"], 0)


# ---------------------------------------------------------------------------
# Spec suchanfrage-ohne-name (REQ-SON-11): das Retrieval-Werkzeug sucht ueber denselben Haken wie Pipe und Lauf
# ---------------------------------------------------------------------------
# Jeder Test einzeln mit @unittest.skip("devloop: REQ-SON-11 ..."); implement entfernt NUR das skip.
FRAGE_MIT_NAMEN = "Wie verdiene ich Geld in Food Chain Magnate?"


def vektor_magnate(texte):
    """Embedding-Attrappe wie REQ-SON-7 (3): Achsen geld, kette, magnate (doppelt gewichtet), Rest."""
    out = []
    for t in texte:
        t = t.lower()
        v = [float(t.count("geld")), float(t.count("kette")), 2.0 * t.count("magnate")]
        out.append(v + [0.1 if any(v) else 1.0])
    return np.array(out, dtype=np.float32)


class RetrievalSuchanfrageTest(unittest.TestCase):
    """Eigene Basis (kein Erbe von RetrievalTest, sonst liefen dessen Tests mit diesen Daten): wie RetrievalTest,
    aber nur FCM mit dem Golden Set dieser Spec."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "data")
        patches = [mock.patch.object(rag, "DATA_DIR", self.data),
                   mock.patch.object(rag, "INDEX_PATH", os.path.join(self.data, "index.sqlite")),
                   mock.patch.object(rag, "embed", vektor_magnate),
                   mock.patch.multiple(rag, CHUNK_SIZE=400, CHUNK_OVERLAP=150, HYBRID=False, RERANK=False),
                   mock.patch.dict(os.environ, {"DROP_TYPES": "flavor"})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        regelseite = [c for c in tes.FCM if c["seite"] == 11]
        namen = [tes.c(tes.A, tes.AN, 10 + i, 3 + i, f"Food Chain Magnate Übersicht {i} Magnate Magnate")
                 for i in range(rag.TOP_K)]
        meta = rag.lege_spiel_an(tes.AN)
        rag.schreibe_jsonl(rag.knowledge_pfad(meta["spiel_id"]), regelseite + namen)
        gs = {"spiel_id": tes.A, "fragen": [
            {"id": 1, "frage": FRAGE_MIT_NAMEN, "typ": "fakt", "erwartet": "Phase 4", "keywords": ["Phase 4"],
             "seiten": [11]}]}
        with open(os.path.join(self.data, tes.A, "golden_set.json"), "w", encoding="utf-8") as f:
            json.dump(gs, f)

    def markiere(self, wert):
        pfad = os.path.join(self.data, tes.A, "spiel.json")
        with open(pfad, encoding="utf-8") as f:
            meta = json.load(f)
        meta["im_freitext"] = wert
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)


class TestRetrievalSuchanfrage(RetrievalSuchanfrageTest):
    @unittest.skip("devloop: REQ-SON-11 noch nicht implementiert")
    def test_req_son_11_trefferquote_sucht_ohne_namen(self):
        """[REQ-SON-11] trefferquote sucht mit rag.suchanfrage(f["frage"], [], <Name>, wb), Spiel und Woerterbuch
        wie der Eval: die Frage mit Namen zaehlt bei markiertem Spiel als Treffer (mit Namen waere sie verfehlt).
        Gegenprobe unmarkiert: verfehlt (die Attrappe erreicht den Fall)."""
        self.markiere(True)
        with contextlib.redirect_stdout(io.StringIO()):
            erg = r.trefferquote(ausgabe=lambda *_: None)
        self.assertEqual(erg["je_spiel"], {tes.A: (1, 1)})
        self.assertEqual(erg["verfehlt"], [])
        self.markiere(False)
        with contextlib.redirect_stdout(io.StringIO()):
            erg = r.trefferquote(ausgabe=lambda *_: None)
        self.assertEqual(erg["je_spiel"], {tes.A: (0, 1)})
        self.assertEqual(erg["verfehlt"], [f"{tes.A}/1"])

    @unittest.skip("devloop: REQ-SON-11 noch nicht implementiert")
    def test_req_son_11_verzeichnis_anteil_sucht_ebenso(self):
        """[REQ-SON-11] verzeichnis_anteil sucht ebenso: bei markiertem Spiel steht Seite 11 unter den Treffern der
        Frage mit Namen, unmarkiert nicht."""
        aus = os.path.join(self.tmp.name, "vz.jsonl")
        seiten = {}
        for markiert in (True, False):
            self.markiere(markiert)
            with contextlib.redirect_stdout(io.StringIO()):
                r.verzeichnis_anteil(aus, ausgabe=lambda *_: None)
            with open(aus, encoding="utf-8") as f:
                seiten[markiert] = [json.loads(z)["seite"] for z in f]
        self.assertIn(11, seiten[True])
        self.assertNotIn(11, seiten[False])

    @unittest.skip("devloop: REQ-SON-11 noch nicht implementiert")
    def test_req_son_11_gleiche_treffer_wie_der_eval(self):
        """[REQ-SON-11] Retrieval-Werkzeug und Lauf liefern fuer dieselbe Frage dieselben Treffer: der Eval
        (rag.cmd_eval_spiele) und die Trefferquote urteilen je Markierung gleich -- markiert Treffer, unmarkiert
        verfehlt."""
        for markiert, kategorie, quote in ((True, rag.KAT_GETROFFEN, (1, 1)), (False, rag.KAT_VERFEHLT, (0, 1))):
            with self.subTest(markiert=markiert):
                self.markiere(markiert)
                with mock.patch.object(rag, "answer", lambda frage, hits, verlauf=None: "Antwort"), \
                        contextlib.redirect_stdout(io.StringIO()):
                    saetze = rag.cmd_eval_spiele([tes.A])
                    erg = r.trefferquote(ausgabe=lambda *_: None)
                self.assertEqual(saetze[0]["kategorie"], kategorie)
                self.assertEqual(erg["je_spiel"][tes.A], quote)


if __name__ == "__main__":
    unittest.main(verbosity=2)
