#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mitschrift der Pipe (Valve MITSCHRIFT): eine JSON-Zeile je Antwort, eine Datei je Tag, Loeschfrist.

    python test_mitschrift.py

Echte Pipe und echter Index wie in test_pipe_index.py, nur das Netz ist ersetzt.
"""
import asyncio
import contextlib
import datetime
import io
import json
import os
import stat
import sys
import unittest
from unittest import mock

import httpx

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testumgebung  # noqa: F401,E402
import openwebui_pipe as op  # noqa: E402
from test_openwebui_pipe import sammle  # noqa: E402
from test_pipe_index import FreitextBasis, A, AN, B, BN  # noqa: E402

HEUTE = datetime.datetime.now(datetime.timezone.utc).date()


class MitschriftBasis(FreitextBasis):
    def setUp(self):
        super().setUp()
        self.ordner = os.path.join(self.tmp.name, "mitschrift")
        self.pipe.valves.MITSCHRIFT = True
        self.pipe.valves.MITSCHRIFT_DIR = self.ordner

    def zeilen(self):
        if not os.path.isdir(self.ordner):
            return []
        alle = []
        for n in sorted(os.listdir(self.ordner)):
            with open(os.path.join(self.ordner, n), encoding="utf-8") as f:
                alle += [json.loads(z) for z in f]
        return alle

    def datei(self, name, inhalt="{}\n"):
        os.makedirs(self.ordner, exist_ok=True)
        with open(os.path.join(self.ordner, name), "w") as f:
            f.write(inhalt)


class TestEintrag(MitschriftBasis):
    def test_frage_mit_namen_haelt_eingabe_suche_treffer_und_antwort_fest(self):
        q = "Wie verdiene ich Geld in Food Chain Magnate?"
        text = self.chat(q)
        z, = self.zeilen()
        self.assertEqual((z["art"], z["weg"], z["ende"], z["spiel_id"]), ("antwort", "chat", "ok", A))
        self.assertEqual((z["eingabe"], z["frage"], z["suchanfrage"]), (q, q, "Wie verdiene ich Geld?"))
        self.assertEqual((z["antwort"], z["vorfragen"], z["gewechselt_von"]), ("Antwort", [], None))
        self.assertEqual(len(z["treffer"]), 2)
        self.assertEqual(set(z["treffer"][0]), {"seite", "score", "text"})
        self.assertIn(z["treffer"][0]["text"], self.quellen())      # genau das, was das Modell bekam
        self.assertIn(f"S. {z['treffer'][0]['seite']} ({z['treffer'][0]['score']:.3f})", text)
        self.assertEqual((z["konfig"]["top_k"], z["konfig"]["llm"]), (2, self.pipe.valves.LLM_MODEL))
        self.assertGreaterEqual(z["sekunden"]["gesamt"], z["sekunden"]["erstes_zeichen"])
        self.assertEqual(datetime.datetime.fromisoformat(z["zeit"]).utcoffset(), datetime.timedelta(0))

    def test_folgefrage_traegt_die_vorfragen_in_reihenfolge(self):
        self.chat("Wie baue ich die Kette bei Brass?", "Erst die Kanaele.", "und danach?", "Dann Zuege.", "geht das immer?")
        z, = self.zeilen()
        self.assertEqual(z["vorfragen"], ["Wie baue ich die Kette bei Brass?", "und danach?"])
        self.assertEqual((z["frage"], z["spiel_id"]), ("geht das immer?", B))

    def test_wechsel_nennt_das_vorige_spiel_und_die_ansage_steht_nicht_in_der_antwort(self):
        text = self.chat("Wie baue ich die Kette bei Brass?", "Erst die Kanaele.", "Wie viel Geld gibt es in Food Chain Magnate?")
        z, = self.zeilen()
        self.assertIn("Gewechselt zu", text)
        self.assertEqual((z["gewechselt_von"], z["spiel_id"], z["antwort"]), (BN, A, "Antwort"))

    def test_rueckfrage_wird_als_meldung_festgehalten(self):
        text = self.chat("Wie viele Karten ziehe ich?")
        z, = self.zeilen()
        self.assertEqual((z["art"], z["ende"], z["eingabe"], z["antwort"]), ("meldung", "ok", "Wie viele Karten ziehe ich?", text))
        self.assertNotIn("treffer", z)

    def test_home_assistant_und_sprache_sind_unterscheidbar(self):
        self.frage("Wie verdiene ich Geld?", spiel=AN)
        self.frage("Wie verdiene ich Geld?", spiel=AN, sprache=True)
        self.pipe.valves.STANDARD_SPIEL = A
        self.frage("Wie verdiene ich Geld?", sprache=True)
        self.assertEqual([z["weg"] for z in self.zeilen()], ["ha", "ha", "sprache"])

    def test_drei_fragen_drei_zeilen(self):
        for _ in range(3):
            self.chat("Wie verdiene ich Geld in Food Chain Magnate?")
        self.assertEqual(len(self.zeilen()), 3)

    def test_titel_und_tags_werden_nicht_mitgeschrieben(self):
        sammle(self.pipe.pipe({"messages": [{"role": "user", "content": "Erzeuge einen Titel"}]}, "title_generation"))
        self.assertEqual(self.zeilen(), [])

    def test_angaben_ueber_nutzer_und_chat_landen_nicht_in_der_datei(self):
        body = {"messages": [{"role": "user", "content": "Wie verdiene ich Geld in Food Chain Magnate?"}],
                "user": {"name": "Erika Muster", "email": "erika@example.org"}, "chat_id": "chat-4711",
                "metadata": {"user_id": "nutzer-0815"}}
        sammle(self.pipe.pipe(body))
        roh = json.dumps(self.zeilen(), ensure_ascii=False)
        self.assertIn("Wie verdiene ich Geld", roh)
        for geheim in ("Erika", "example.org", "chat-4711", "nutzer-0815"):
            self.assertNotIn(geheim, roh)


class TestAntwortBleibtUnberuehrt(MitschriftBasis):
    GESPRAECHE = (("Wie verdiene ich Geld in Food Chain Magnate?",), ("Wie viele Karten ziehe ich?",),
                  ("Spiel: Brass",), ("Wie baue ich die Kette bei Brass?", "Erst.", "Wie viel Geld gibt es in Food Chain Magnate?"))

    def test_ausgabe_und_modelleingabe_mit_und_ohne_mitschrift_gleich(self):
        for g in self.GESPRAECHE:
            with self.subTest(g):
                self.pipe.valves.MITSCHRIFT = False
                self.llm_bekam.clear()
                ohne, llm = self.chat(*g), list(self.llm_bekam)
                self.pipe.valves.MITSCHRIFT = True
                self.llm_bekam.clear()
                self.assertEqual((self.chat(*g), self.llm_bekam), (ohne, llm))

    def test_ab_werk_aus_und_dann_entsteht_kein_ordner(self):
        self.assertFalse(op.Pipe.Valves().MITSCHRIFT)
        self.pipe.valves.MITSCHRIFT = False
        self.chat("Wie verdiene ich Geld in Food Chain Magnate?")
        self.assertFalse(os.path.exists(self.ordner))

    def test_nicht_schreibbar_die_antwort_kommt_trotzdem(self):
        with open(self.ordner, "w"):        # eine Datei, wo der Ordner sein muesste
            pass
        with contextlib.redirect_stderr(io.StringIO()) as log:
            text = self.chat("Wie verdiene ich Geld in Food Chain Magnate?")
        self.assertIn("Antwort\n\n---\n*Quelle: Food Chain Magnate", text)
        self.assertNotIn("Fehler", text)
        self.assertIn("Mitschrift nicht moeglich", log.getvalue())

    def test_fehlertext_mit_der_frage_darin_kommt_nicht_ins_container_log(self):
        def kaputt(ordner, eintrag, jetzt):
            raise ValueError(f"nicht kodierbar: {eintrag['eingabe']}")
        with mock.patch.object(op, "schreibe_mitschrift", kaputt), contextlib.redirect_stderr(io.StringIO()) as log:
            text = self.chat("Wie verdiene ich Geld in Food Chain Magnate?")
        self.assertIn("*Quelle: Food Chain Magnate", text)
        self.assertIn("ValueError", log.getvalue())
        self.assertNotIn("Geld", log.getvalue())


class TestFehlerUndAbbruch(MitschriftBasis):
    Q = "Wie verdiene ich Geld in Food Chain Magnate?"

    def test_ausfall_des_modells(self):
        self.llm_antwort = lambda req: httpx.Response(500, json={"error": "kein Speicher"})
        text = self.chat(self.Q)
        z, = self.zeilen()
        self.assertIn("kein Speicher", text)
        self.assertEqual((z["ende"], z["frage"], len(z["treffer"])), ("fehler", self.Q, 2))
        self.assertIn("kein Speicher", z["fehler"])

    def test_fehler_vor_der_suche_erreicht_chat_und_mitschrift(self):
        self.pipe.valves.INDEX_PATH = os.path.join(self.tmp.name, "gibtsnicht.sqlite")
        text = self.chat(self.Q)
        z, = self.zeilen()
        self.assertIn("Fehler in der RAG-Pipe", text)
        self.assertEqual((z["ende"], z["eingabe"]), ("fehler", self.Q))

    def test_abbruch_durch_den_nutzer_schreibt_die_teilantwort(self):
        async def lauf():
            strom = self.pipe.pipe({"messages": [{"role": "user", "content": self.Q}]})
            erstes = await strom.__anext__()
            await strom.aclose()
            return erstes, len(self.zeilen())       # sofort da, nicht erst beim Ende der Ereignisschleife
        self.assertEqual(asyncio.run(lauf()), ("Ant", 1))
        z, = self.zeilen()
        self.assertEqual((z["ende"], z["antwort"], z["frage"]), ("abgebrochen", "Ant", self.Q))

    def test_abgebrochene_aufgabe_schreibt_auch(self):
        """Stopp-Knopf: Open WebUI bricht die asyncio-Aufgabe ab, waehrend das Modell noch rechnet."""
        async def haengt(*_):
            yield "Ant"
            await asyncio.sleep(60)

        async def lauf():
            async def lies():
                async for _ in self.pipe.pipe({"messages": [{"role": "user", "content": self.Q}]}):
                    da.set()
            da = asyncio.Event()
            aufgabe = asyncio.ensure_future(lies())
            await da.wait()
            await asyncio.sleep(0)
            aufgabe.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await aufgabe
        with mock.patch.object(self.pipe, "_stream", haengt):
            asyncio.run(lauf())
        z, = self.zeilen()
        self.assertEqual((z["ende"], z["antwort"]), ("abgebrochen", "Ant"))


class TestAblageUndFrist(MitschriftBasis):
    def tag(self, vor):
        return (HEUTE - datetime.timedelta(days=vor)).isoformat() + ".jsonl"

    def test_nur_der_besitzer_darf_lesen(self):
        self.chat("Wie verdiene ich Geld in Food Chain Magnate?")
        datei = os.path.join(self.ordner, os.listdir(self.ordner)[0])
        self.assertEqual((stat.S_IMODE(os.stat(self.ordner).st_mode), stat.S_IMODE(os.stat(datei).st_mode)), (0o700, 0o600))

    def test_frist_grenze_und_fremde_dateien(self):
        fremd = ["notiz.txt", "2020-01-01.jsonl.bak", "alt-2020-01-01.jsonl", "2020-99-99.jsonl"]
        for n in [self.tag(91), self.tag(400), self.tag(90), self.tag(1)] + fremd:
            self.datei(n)
        self.chat("Wie viele Karten ziehe ich?")
        self.assertEqual(set(os.listdir(self.ordner)), {self.tag(90), self.tag(1), self.tag(0), *fremd})

    def test_frist_gilt_auch_bei_abgeschalteter_mitschrift(self):
        self.pipe.valves.MITSCHRIFT = False
        self.datei(self.tag(91))
        self.datei(self.tag(2))
        self.chat("Wie viele Karten ziehe ich?")
        self.assertEqual(os.listdir(self.ordner), [self.tag(2)])

    def test_kuerzere_frist_wirkt_sofort(self):
        self.datei(self.tag(20))
        self.chat("Wie viele Karten ziehe ich?")
        self.assertIn(self.tag(20), os.listdir(self.ordner))
        self.pipe.valves.MITSCHRIFT_TAGE = 7
        self.chat("Wie viele Karten ziehe ich?")
        self.assertNotIn(self.tag(20), os.listdir(self.ordner))

    def test_am_naechsten_tag_wird_wieder_aufgeraeumt(self):
        self.chat("Wie viele Karten ziehe ich?")
        self.datei(self.tag(90))
        echt = datetime.datetime

        class Morgen(echt):
            @classmethod
            def now(cls, tz=None):
                return echt.now(tz) + datetime.timedelta(days=1)
        with mock.patch.object(op.datetime, "datetime", Morgen):
            self.chat("Wie viele Karten ziehe ich?")
        self.assertEqual(set(os.listdir(self.ordner)), {self.tag(0), self.tag(-1)})


if __name__ == "__main__":
    unittest.main()
