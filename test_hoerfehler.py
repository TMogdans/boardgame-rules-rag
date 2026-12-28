"""Hoerfehler der Spracherkennung (rag.lautcode, rag.hoerfehler, Pipe im Sprachmodus). Alle Hefte sind erfunden."""
import asyncio
import json
import os
import unittest

import openwebui_pipe as op
import rag
from test_pipe_index import PipeIndexBasis


def heft(*titel):
    return [{"text": t, "abschnittspfad": ["Regeln", t]} for t in titel]


class TestLautcode(unittest.TestCase):
    def test_gleich_klingend_gleicher_code(self):
        for a, b in (("Fision", "Fischen"), ("Vischen", "Fischen"), ("Schirfen", "Schürfen"), ("Kigant", "Gigant"),
                     ("Wahndern", "Wandern"), ("Marketink", "Marketing")):
            self.assertEqual(rag.lautcode(a), rag.lautcode(b), (a, b))

    def test_bekannte_codes_der_koelner_phonetik(self):
        for wort, code in (("Müller-Lüdenscheidt", "65752682"), ("Wikipedia", "3412"), ("Breschnew", "17863"),
                           ("Fischen", "386"), ("Xaver", "4837"), ("Chor", "47"), ("Cent", "862"), ("Arzt", "0782")):
            self.assertEqual(rag.lautcode(wort), code, wort)

    def test_verschieden_klingend(self):
        self.assertNotEqual(rag.lautcode("Fischen"), rag.lautcode("Wandern"))


class TestHoerfehler(unittest.TestCase):
    CHUNKS = heft("FISCHEN", "Wandern", "Omen", "Einem", "Bau")

    def h(self, frage, schatz=("fischen", "wandern")):
        return rag.hoerfehler(frage, self.CHUNKS, set(schatz))

    def test_unbekanntes_wort_wird_zur_ueberschrift(self):
        self.assertEqual(self.h("Wie funktioniert Fision genau?"), [("Fision", "Fischen")])
        self.assertEqual(self.h("Was ist mit Fision und Wahndern?"), [("Fision", "Fischen"), ("Wahndern", "Wandern")])

    def test_wort_aus_irgendeinem_heft_bleibt(self):
        self.assertEqual(self.h("Wie funktioniert Fision genau?", ("fision",)), [])

    def test_mehrere_gleich_klingende_ueberschriften_bleiben_offen(self):
        self.assertEqual(rag.lautcode("Omen"), rag.lautcode("Einem"))
        self.assertEqual(self.h("Was macht ein Ohmen?"), [])

    def test_kurzer_code_reicht_nicht(self):
        c = heft("Beute")
        self.assertEqual(rag.lautcode("Pute"), rag.lautcode("Beute"))
        self.assertEqual(rag.hoerfehler("Was ist die Pute?", c, set()), [])

    def test_satzanfang_und_kleinschreibung_bleiben(self):
        self.assertEqual(self.h("Fision geht wie?"), [])
        self.assertEqual(self.h("Wie kann ich fision?"), [])

    def test_ohne_ueberschriften_nichts(self):
        self.assertEqual(rag.hoerfehler("Wie geht Fision?", [{"text": "Fischen"}], set()), [])


class TestPipe(PipeIndexBasis):
    """Ein gegliedertes Heft neben den Heften der Basis, ueber Index und Pipe."""
    def setUp(self):
        super().setUp()
        self.heft_an("fluss", "de")

    def heft_an(self, sid, sprache):
        d = os.path.join(self.data, sid)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "spiel.json"), "w", encoding="utf-8") as f:
            json.dump({"spiel_id": sid, "name": sid.capitalize(), "sprache": sprache}, f)
        with open(os.path.join(d, "knowledge.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": 1, "seite": 3, "route": "text-roh", "typ": "regel", "spiel": sid, "spiel_id": sid,
                                "text": "FISCHEN\nWirf vier Würfel.", "abschnitte": [[0, ["FISCHEN"], 1]]}) + "\n")
        self.baue()

    def frage_embeds(self):
        return [x.kwargs["json"]["input"] for x in self.embed_aufrufe()]

    def test_sprachmodus_sucht_und_fragt_mit_dem_gemeinten_wort(self):
        text = self.frage("Wie geht Fision bei Fluss?", spiel="Fluss", sprache=True)
        self.assertTrue(text.startswith("Ich nehme an, du meinst Fischen. "), text)
        self.assertIn("Fischen", self.frage_embeds()[-1][0])
        self.assertNotIn("Fision", self.frage_embeds()[-1][0])
        self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith("Frage: Wie geht Fischen bei Fluss?"))

    def test_richtig_verstanden_ohne_zusatz(self):
        self.assertNotIn("Ich nehme an", self.frage("Wie geht Fischen?", spiel="Fluss", sprache=True))

    def test_getippte_frage_bleibt_wie_sie_ist(self):
        text = self.frage("Wie geht Fision?", spiel="Fluss")
        self.assertNotIn("Ich nehme an", text)
        self.assertEqual(self.frage_embeds()[-1], ["Wie geht Fision?"])

    def test_nur_bei_deutschen_heften(self):
        self.heft_an("river", "en")
        self.frage("Wie geht Fision?", spiel="River", sprache=True)
        self.assertEqual(self.frage_embeds()[-1], ["Wie geht Fision?"])

    def test_wortschatz_folgt_dem_index(self):
        """Steht das Wort nach einem neuen Index in irgendeinem Heft, ist es kein Hoerfehler mehr."""
        self.assertIn("Ich nehme an", self.frage("Wie geht Fision?", spiel="Fluss", sprache=True))
        p = os.path.join(self.data, "fluss", "knowledge.jsonl")
        with open(p, encoding="utf-8") as f:
            e = json.loads(f.read())
        e["text"] += "\nEine Fision ist etwas anderes."
        with open(p, "w", encoding="utf-8") as f:
            f.write(json.dumps(e) + "\n")
        self.baue()
        self.assertNotIn("Ich nehme an", self.frage("Wie geht Fision?", spiel="Fluss", sprache=True))

    def test_mitschrift_haelt_beides_fest(self):
        notiz = {}
        rf = {"spiel": "Fluss", "sprache": True}


        async def lauf():
            return [s async for s in self.pipe._antworte_index([{"role": "user", "content": "Wie geht Fision?"}], rf, notiz)]
        asyncio.run(lauf())
        self.assertEqual(notiz["verhoert"], [["Fision", "Fischen"]])
        self.assertEqual((notiz["frage"], notiz["suchanfrage"]), ("Wie geht Fision?", "Wie geht Fischen?"))


if __name__ == "__main__":
    unittest.main()
