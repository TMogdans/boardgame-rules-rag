#!/usr/bin/env python3
"""
Open-WebUI-Pipe auf dem Index-Weg (Valve INDEX_PATH) -- ohne Ollama, ohne Open WebUI.

    python test_pipe_index.py

Der Index wird mit der CLI-Seite (rag.aktualisiere_index) gebaut, die Pipe liest
ihn read-only -- wie im Betrieb: Host baut, Container liest. Netz-Attrappen
kommen aus test_openwebui_pipe.py.

Kern: test_pipe_gleich_cli_index_weg (gleiche Chunks, gleicher Prompt wie
`rag.py` mit spiel_id) und die Spielzuordnung gegen ALLE Spiele im Index.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import httpx

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis
import rag  # noqa: E402
import openwebui_pipe as op  # noqa: E402
from test_openwebui_pipe import fake_post, sammle, ollama_ndjson  # noqa: E402


def c(sid, name, i, seite, text, typ="regel"):
    return {"id": i, "seite": seite, "typ": typ, "text": text, "spiel": name, "spiel_id": sid}


A, AN = "food-chain-magnate", "Food Chain Magnate"
B, BN = "brass-birmingham", "Brass: Birmingham"
FCM = [c(A, AN, 1, 2, "Werbung Werbung Geld! Das beste Spiel.", "flavor"),
       c(A, AN, 2, 11, "Geld verdient man in Phase 5. Geld Geld."),
       c(A, AN, 3, 6, "Die Kette wird am Anfang gebaut."),
       c(A, AN, 4, 14, "Geld aus der Bank, Kette zahlt.")]
BRASS = [c(B, BN, 1, 41, "Geld Geld Geld Geld Geld."),
         c(B, BN, 2, 42, "Die Kette der Kanaele wird zuerst gebaut.")]


class PipeIndexBasis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = os.path.join(self.tmp.name, "data")
        self.index = os.path.join(self.data, "index.sqlite")
        self.post = mock.patch("requests.post", side_effect=fake_post)
        self.post_mock = self.post.start()
        self.spiele = {AN: (FCM, ["FCM", "Food Chain"]), BN: (BRASS, ["Brass"])}
        for name, (chunks, aliase) in self.spiele.items():
            self.lege_an(name, chunks, aliase)
        self.baue()
        self.pipe = op.Pipe()
        self.pipe.valves = op.Pipe.Valves(RAG_DIR=BASE, INDEX_PATH=self.index, OLLAMA_URL="http://stub",
                                          TOP_K=2, DROP_TYPES="flavor", CHUNK_SIZE=400, CHUNK_OVERLAP=150)
        self.llm_bekam = []
        self.llm_antwort = lambda req: httpx.Response(200, text=ollama_ndjson("Ant", "wort"))

        def handler(req):
            self.llm_bekam.append({"url": str(req.url), **json.loads(req.content)})
            return self.llm_antwort(req)
        echter_client = httpx.AsyncClient
        self.client = mock.patch.object(op.httpx, "AsyncClient",
                                        lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw))
        self.client.start()
        self.post_mock.reset_mock()

    def tearDown(self):
        self.client.stop()
        self.post.stop()
        self.tmp.cleanup()

    def lege_an(self, name, chunks, aliase=None):
        with mock.patch.object(rag, "DATA_DIR", self.data):
            meta = rag.lege_spiel_an(name, aliase=aliase)
            rag.schreibe_jsonl(rag.knowledge_pfad(meta["spiel_id"]), chunks)
        return meta

    def baue(self, **stellschrauben):
        """CLI-Seite: Index bauen (Host)."""
        werte = dict(OLLAMA="http://stub", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_MODEL="bge-m3")
        werte.update(stellschrauben)
        with mock.patch.multiple(rag, DATA_DIR=self.data, INDEX_PATH=self.index, **werte):
            rag.aktualisiere_index(ausgabe=lambda *_: None)

    def frage(self, text, verlauf=(), **rf):
        body = {"messages": list(verlauf) + [{"role": "user", "content": text}]}
        if rf:
            body["regelfrage"] = rf
        return "".join(sammle(self.pipe.pipe(body)))

    def embed_aufrufe(self):
        return [x for x in self.post_mock.call_args_list if x.args[0].endswith("/api/embed")]

    def quellen(self, i=-1):
        """Texte, die im Prompt der i-ten LLM-Anfrage als Quellen standen."""
        return self.llm_bekam[i]["messages"][-1]["content"]


class TestZuordnungGegenIndex(PipeIndexBasis):
    def test_spiel_aus_dem_index_nur_dessen_quellen(self):
        text = self.frage("Geld", spiel="Brass")
        self.assertIn("S. 41 ", text)
        self.assertNotIn("S. 11 ", text)
        self.assertIn("Geld Geld Geld Geld Geld.", self.quellen())
        self.assertNotIn("Phase 5", self.quellen())
        text = self.frage("Geld", spiel="Food Chain Magnate")
        self.assertNotIn("S. 41 ", text)
        self.assertNotIn("Geld Geld Geld Geld Geld.", self.quellen())

    def test_aliase_aus_spiel_json_und_hoerfehler(self):
        for anfrage in ("FCM", "food chain", "Food Chain Magnet", "food-chain-magnate"):
            with self.subTest(anfrage=anfrage):
                self.assertIn("S. 11 ", self.frage("Geld", spiel=anfrage))
        self.assertIn("S. 41 ", self.frage("Geld", spiel="brass birmingham"))

    def test_valves_spiel_gilt_auf_dem_index_weg_nicht(self):
        self.pipe.valves.SPIEL, self.pipe.valves.SPIEL_ALIASE = "Terraforming Mars", "TM"
        self.assertIn("kein Regelheft", self.frage("Geld", spiel="TM"))
        self.assertIn("S. 11 ", self.frage("Geld", spiel="FCM"))

    def test_unbekannt_ohne_suche_und_ohne_llm(self):
        text = self.frage("Geld", spiel="Terraforming Mars")
        self.assertIn("Zu „Terraforming Mars“ habe ich kein Regelheft", text)
        self.assertIn("Verfuegbar: Brass: Birmingham, Food Chain Magnate", text)
        self.assertEqual(self.embed_aufrufe(), [])
        self.assertEqual(self.llm_bekam, [])

    def test_vorschlag_bei_aehnlichkeit(self):
        text = self.frage("Geld", spiel="Fudschein Magnat")
        self.assertIn("Meintest du Food Chain Magnate?", text)
        self.assertEqual(self.llm_bekam, [])

    def test_gemeinsamer_alias_ist_mehrdeutig(self):
        self.lege_an("Brass: Lancashire", [c("brass-lancashire", "Brass: Lancashire", 1, 7, "Geld.")], ["Brass"])
        self.baue()
        text = self.frage("Geld", spiel="Brass")
        self.assertIn("kein Regelheft", text)
        self.assertIn("Meintest du Brass: Birmingham oder Brass: Lancashire?", text)
        self.assertEqual(self.llm_bekam, [])
        self.assertIn("S. 7 ", self.frage("Geld", spiel="Brass Lancashire"))

    def test_neues_spiel_im_index_ohne_neustart(self):
        self.assertIn("kein Regelheft", self.frage("Geld", spiel="Terraforming Mars"))
        self.lege_an("Terraforming Mars", [c("terraforming-mars", "Terraforming Mars", 1, 9, "Geld ist Megacredits.")])
        self.baue()
        self.assertIn("S. 9 ", self.frage("Geld", spiel="Terraforming Mars"))


class TestOhneSpielangabe(PipeIndexBasis):
    def test_mehrere_spiele_ohne_standard_fragt_nach(self):
        text = self.frage("Geld")
        self.assertIn("Zu welchem Spiel ist die Frage?", text)
        self.assertEqual(self.embed_aufrufe(), [])
        self.assertEqual(self.llm_bekam, [])

    def test_standard_spiel(self):
        self.pipe.valves.STANDARD_SPIEL = B
        self.assertIn("S. 41 ", self.frage("Geld"))
        self.pipe.valves.STANDARD_SPIEL = "gibts-nicht"
        self.assertEqual(self.frage("Geld"), "STANDARD_SPIEL 'gibts-nicht' ist nicht im Index.")   # K9

    def test_einziges_spiel_braucht_keine_angabe(self):
        shutil.rmtree(os.path.join(self.data, B))
        self.baue()
        self.assertIn("S. 11 ", self.frage("Geld"))


class TestGleichheitUndStellschrauben(PipeIndexBasis):
    def test_pipe_gleich_cli_index_weg(self):
        frage = "Wie verdiene ich Geld?"
        self.frage(frage, spiel="FCM")
        with mock.patch.multiple(rag, OLLAMA="http://stub", CHUNK_SIZE=400, CHUNK_OVERLAP=150,
                                 EMBED_MODEL="bge-m3", HYBRID=False), \
             mock.patch.dict(os.environ, {"DROP_TYPES": "flavor"}):
            con = rag.oeffne_index(self.index)
            self.addCleanup(con.close)
            hits = rag.retrieve(frage, k=2, spiel_id=A, index=con)
        self.assertEqual(self.llm_bekam[0]["messages"], rag.baue_nachrichten(frage, hits))

    def test_pipe_bettet_nur_die_frage_ein(self):
        self.frage("Geld", spiel="FCM")
        self.frage("Kette", spiel="Brass")
        self.assertEqual([len(x.kwargs["json"]["input"]) for x in self.embed_aufrufe()], [1, 1])

    def test_container_umgebung_schlaegt_nicht_durch(self):
        # Open WebUI setzt CHUNK_SIZE/CHUNK_OVERLAP selbst; HYBRID koennte dort auch stehen.
        with mock.patch.dict(os.environ, {"CHUNK_SIZE": "1000", "CHUNK_OVERLAP": "100", "HYBRID": "1",
                                          "RERANK": "1"}):
            text = self.frage("Geld", spiel="FCM")
        self.assertNotIn("Fehler", text)
        self.assertFalse(self.pipe._rag.HYBRID)
        self.assertIn("S. 11 ", text)

    def test_geaenderte_valves_nach_cache_treffer(self):
        # Erst mit passendem Stand (Cache gefuellt), dann Valves ohne Stand im Index:
        # das muss auffallen, statt still den alten Cache-Eintrag weiterzuliefern.
        self.assertIn("S. 11 ", self.frage("Geld", spiel="FCM"))
        for feld, wert in (("CHUNK_SIZE", 800), ("CHUNK_OVERLAP", 100), ("EMBED_MODEL", "anderes")):
            with self.subTest(feld=feld):
                alt = getattr(self.pipe.valves, feld)
                setattr(self.pipe.valves, feld, wert)
                text = self.frage("Geld", spiel="FCM")
                self.assertIn("rag.py index food-chain-magnate", text)
                setattr(self.pipe.valves, feld, alt)

    def test_wal_index_wird_laut_abgelehnt(self):
        import sqlite3
        con = sqlite3.connect(self.index)
        self.assertEqual(con.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        con.close()
        text = self.frage("Geld", spiel="FCM")
        self.assertIn("WAL-Modus", text)
        self.assertIn("journal_mode=DELETE", text)
        self.assertEqual(self.llm_bekam, [])

    def test_valves_passen_nicht_zum_index(self):
        self.pipe.valves.CHUNK_SIZE = 800
        text = self.frage("Geld", spiel="FCM")
        self.assertIn("Fehler in der RAG-Pipe", text)
        self.assertIn("rag.py index food-chain-magnate", text)
        # richtige Diagnose: kein Stand fuer diese Konfiguration -- NICHT "veraltet"
        # (die knowledge.jsonl hat sich ja nicht geaendert)
        self.assertIn("nicht im Index", text)
        self.assertNotIn("veraltet", text)
        self.assertEqual(self.llm_bekam, [])

    def test_hybrid_valve(self):
        # "Phase" kennt die Vektor-Attrappe nicht, BM25 schon (nur Seite 11):
        # reine Vektorsuche liefert [6, 14], hybrid [11, 6] -- die MENGE aendert sich.
        ohne = self.frage("Phase", spiel="FCM")
        self.assertNotIn("S. 11 ", ohne)
        self.pipe.valves.HYBRID = True
        mit = self.frage("Phase", spiel="FCM")
        self.assertNotIn("Fehler", mit)
        with mock.patch.multiple(rag, OLLAMA="http://stub", CHUNK_SIZE=400, CHUNK_OVERLAP=150,
                                 EMBED_MODEL="bge-m3", HYBRID=True), \
             mock.patch.dict(os.environ, {"DROP_TYPES": "flavor"}):
            con = rag.oeffne_index(self.index)
            self.addCleanup(con.close)
            hits = rag.retrieve("Phase", k=2, spiel_id=A, index=con)
        self.assertEqual([h["seite"] for h, _ in hits], [11, 6])
        self.assertEqual(self.llm_bekam[-1]["messages"], rag.baue_nachrichten("Phase", hits))
        self.assertIn("S. 11 ", mit)

    def test_drop_types_valve(self):
        self.pipe.valves.TOP_K = 10
        self.assertNotIn("S. 2 ", self.frage("Werbung", spiel="FCM"))
        self.pipe.valves.DROP_TYPES = ""
        self.assertIn("S. 2 ", self.frage("Werbung", spiel="FCM"))

    def test_sprache_ohne_fusszeile(self):
        self.assertEqual(self.frage("Geld", spiel="FCM", sprache=True), "Antwort")


class TestAktualitaet(PipeIndexBasis):
    def test_veralteter_index_ist_sichtbarer_fehler(self):
        self.frage("Geld", spiel="FCM")
        self.lege_an(AN, FCM + [c(A, AN, 5, 15, "Neue Regel zu Geld.")])
        text = self.frage("Geld", spiel="FCM")
        self.assertIn("veraltet", text)
        self.assertIn("python rag.py index food-chain-magnate", text)
        self.assertEqual(len(self.llm_bekam), 1)          # zweite Frage ging nicht ans LLM
        self.baue()
        self.assertIn("S. 15 ", self.frage("Geld", spiel="FCM"))

    def test_andere_spiele_bleiben_nutzbar_wenn_eines_veraltet(self):
        self.lege_an(AN, FCM + [c(A, AN, 5, 15, "Neue Regel.")])
        self.assertIn("S. 41 ", self.frage("Geld", spiel="Brass"))

    def test_nur_index_ohne_knowledge_dateien(self):
        # Wer nur die Indexdatei mountet, bekommt keine Veraltet-Pruefung, aber Antworten.
        nur = os.path.join(self.tmp.name, "nur-index")
        os.mkdir(nur)
        shutil.copy(self.index, nur)
        self.pipe.valves.INDEX_PATH = os.path.join(nur, "index.sqlite")
        self.assertIn("S. 11 ", self.frage("Geld", spiel="FCM"))
        # ohne knowledge-Dateien unterscheidet allein die spiel_id die Cache-Eintraege
        self.assertIn("S. 41 ", self.frage("Geld", spiel="Brass"))

    def test_read_only_indexdatei(self):
        os.chmod(self.index, 0o444)   # wie ein :ro-Mount; Loeschen im tearDown geht trotzdem
        self.assertIn("S. 11 ", self.frage("Geld", spiel="FCM"))

    def test_cache_je_spiel(self):
        self.pipe.valves.CACHE_SPIELE = 1
        self.assertIn("S. 11 ", self.frage("Geld", spiel="FCM"))
        self.assertIn("S. 41 ", self.frage("Geld", spiel="Brass"))
        self.assertIn("S. 11 ", self.frage("Geld", spiel="FCM"))
        self.assertEqual(len(self.pipe._spiel_cache), 1)

    def test_fehlender_index_sichtbar(self):
        self.pipe.valves.INDEX_PATH = os.path.join(self.tmp.name, "fehlt.sqlite")
        text = self.frage("Geld", spiel="FCM")
        self.assertIn("Fehler in der RAG-Pipe", text)


class TestChatVerlauf(PipeIndexBasis):
    """Chat ohne regelfrage.spiel, Spec D': Spiel nur explizit ("Spiel: X" oder Name als
    Antwort auf die Rueckfrage); die Fusszeile nennt das Spiel. Einzelregeln: test_chat.py.
    Gilt fuer nicht markierte Spiele; markierte ("im_freitext": true, Spec spiel-freitext) werden
    auch aus dem Freitext gewaehlt -- siehe TestFreitextPipe. Diese Fixtures sind unmarkiert."""

    def chat(self, *wechsel, **rf):
        """wechsel: abwechselnd Nutzer-/Assistent-Texte, der letzte ist die neue Nutzernachricht."""
        rollen = ("user", "assistant")
        msgs = [{"role": rollen[i % 2], "content": t} for i, t in enumerate(wechsel)]
        body = {"messages": msgs}
        if rf:
            body["regelfrage"] = rf
        return "".join(sammle(self.pipe.pipe(body)))

    def frage_embeds(self):
        return [x.kwargs["json"]["input"] for x in self.embed_aufrufe()]

    def test_frage_rueckfrage_name_antwort_auf_die_frage(self):
        rueckfrage = self.chat("Wie verdiene ich Geld?")
        self.assertTrue(rueckfrage.startswith("Zu welchem Spiel ist die Frage?"), rueckfrage)
        self.assertIn("„Spiel: ", rueckfrage)                     # nennt die Form als Beispiel
        self.assertEqual(self.llm_bekam, [])
        text = self.chat("Wie verdiene ich Geld?", rueckfrage, "Brass")
        self.assertIn("S. 41 ", text)
        self.assertIn("*Quelle: Brass: Birmingham, Seite", text)
        # gesucht wurde mit der eigentlichen Frage, nicht mit dem Namen
        self.assertEqual(self.frage_embeds(), [["Wie verdiene ich Geld?"]])
        n = self.llm_bekam[-1]["messages"]
        self.assertTrue(n[-1]["content"].endswith("Frage: Wie verdiene ich Geld?"))
        self.assertEqual(len(n), 2)                     # Rueckfrage-Runde geht nicht in den Verlauf
        self.assertIn("S. 11 ", self.chat("Wie verdiene ich Geld?", rueckfrage, "Food Chain Magnate bitte"))
        # keine Unschaerfe bei der Wahl: ein Hoerfehler ergibt einen Vorschlag (Runde 7, (b)),
        # eine Nachricht ohne Vorschlag ist eine neue Frage (c) -- ohne Spiel wieder die Rueckfrage
        self.llm_bekam.clear()
        self.assertTrue(self.chat("Wie verdiene ich Geld?", rueckfrage, "Fudschein Magnat").startswith(
            "Kein Regelheft zu „Fudschein Magnat“ im Index. Meintest du Food Chain Magnate?"))
        self.assertTrue(self.chat("Wie verdiene ich Geld?", rueckfrage, "Und wie baue ich die Kette?").startswith(
            "Zu welchem Spiel ist die Frage?"))
        self.assertEqual(self.llm_bekam, [])

    def test_vorschlag_nach_rueckfrage_behaelt_die_frage(self):
        # Runde 7 (b)+(d), E2E des fuenften Kritikers: "Fod Chain" -> Vorschlag, die
        # urspruengliche Frage bleibt gemerkt und wird nach der Wahl beantwortet.
        q = "Wann verdient man Geld?"
        rueckfrage = self.chat(q)
        vorschlag = self.chat(q, rueckfrage, "Fod Chain")
        self.assertTrue(vorschlag.startswith("Kein Regelheft zu „Fod Chain“ im Index. Meintest du "
                                             "Food Chain Magnate?"), vorschlag)
        self.assertIn("„Spiel: Food Chain Magnate“", vorschlag)
        self.assertEqual(self.llm_bekam, [])
        for wahl in ("FCM", "Spiel: Food Chain Magnate", "für FCM", "Spiel FCM"):
            with self.subTest(wahl=wahl):
                self.post_mock.reset_mock()
                text = self.chat(q, rueckfrage, "Fod Chain", vorschlag, wahl)
                self.assertIn("S. 11 ", text)
                self.assertIn("*Quelle: Food Chain Magnate, Seite", text)
                self.assertEqual(self.frage_embeds(), [[q]])
                self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith(f"Frage: {q}"))
        # zwei Vorschlagsrunden, dann die Wahl: immer noch die Frage vor der ERSTEN Rueckfrage
        self.post_mock.reset_mock()
        v2 = self.chat(q, rueckfrage, "Fod Chain", vorschlag, "Food Chan")
        self.assertTrue(v2.startswith("Kein Regelheft zu „Food Chan“"), v2)
        self.assertIn("S. 11 ", self.chat(q, rueckfrage, "Fod Chain", vorschlag, "Food Chan", v2, "FCM"))
        self.assertEqual(self.frage_embeds(), [[q]])

    def test_spielname_im_freitext_legt_nichts_fest(self):
        text = self.chat("Wie verdiene ich Geld in Food Chain Magnate?")
        self.assertTrue(text.startswith("Zu welchem Spiel ist die Frage?"), text)
        self.assertEqual(self.llm_bekam, [])

    def test_spiel_x_frage(self):
        text = self.chat("Spiel: Brass: Wie viel Geld?")
        self.assertIn("S. 41 ", text)
        self.assertEqual(self.frage_embeds(), [["Wie viel Geld?"]])
        self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith("Frage: Wie viel Geld?"))

    def test_wahl_gilt_bis_zur_naechsten(self):
        a1 = "Geld gibt es in Phase 5."
        self.assertEqual(self.chat("Spiel: Food Chain Magnate"), "Ok, ab jetzt Food Chain Magnate.")
        start = ("Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.")
        text = self.chat(*start, "Wie verdiene ich Geld?")
        self.assertIn("S. 11 ", text)
        self.assertIn("*Quelle: Food Chain Magnate, Seite", text)
        # Name in der Folgefrage oder reine Namensnachricht wechselt NICHT -- die Fusszeile zeigt FCM
        for f in ("Und bei Brass?", "Brass", "Wie viel Geld gibt es bei Brass Birmingham?"):
            with self.subTest(f=f):
                weiter = self.chat(*start, "Wie verdiene ich Geld?", a1, f)
                self.assertIn("*Quelle: Food Chain Magnate,", weiter)
                self.assertNotIn("S. 41 ", weiter)
        # explizit: nur Bestaetigung, keine Suche
        n_llm = len(self.llm_bekam)
        self.assertEqual(self.chat(*start, "Wie verdiene ich Geld?", a1, "Wechsel zu Brass"),
                         "Ok, ab jetzt Brass: Birmingham.")
        self.assertEqual(len(self.llm_bekam), n_llm)
        # "Spiel X" ohne Doppelpunkt ist keine Wahl
        self.assertIn("*Quelle: Food Chain Magnate,", self.chat(*start, "Wie verdiene ich Geld?", a1, "Spiel Brass"))
        text = self.chat(*start, "Wie verdiene ich Geld?", a1, "Spiel: Brass", "Ok, ab jetzt Brass: Birmingham.",
                         "Und wieviel Geld?")
        self.assertIn("S. 41 ", text)
        self.assertIn("*Quelle: Brass: Birmingham,", text)

    def test_fusszeile_geht_nicht_in_den_verlauf(self):
        erste = self.chat("Spiel: Food Chain Magnate: Wie verdiene ich Geld?")
        self.assertIn("*Quelle: Food Chain Magnate,", erste)
        self.chat("Spiel: Food Chain Magnate: Wie verdiene ich Geld?", erste, "Und die Kette?")
        n = self.llm_bekam[-1]["messages"]
        self.assertEqual(n[2], {"role": "assistant", "content": "Antwort"})

    def test_fusszeile_nicht_im_sprachmodus(self):
        self.assertEqual(self.frage("Geld", spiel="FCM", sprache=True), "Antwort")
        self.assertIn("*Quelle: Food Chain Magnate,", self.frage("Geld", spiel="FCM"))

    def test_standard_spiel_steht_in_der_fusszeile(self):
        self.pipe.valves.STANDARD_SPIEL = B
        self.assertIn("*Quelle: Brass: Birmingham, Seite", self.chat("Geld"))

    def test_mehrdeutig_fragt_nach(self):
        self.lege_an("Brass: Lancashire", [c("brass-lancashire", "Brass: Lancashire", 1, 7, "Geld.")], ["Brass"])
        self.baue()
        text = self.chat("Spiel: Brass: Wie viel Geld?")
        self.assertIn("Meintest du Brass: Birmingham oder Brass: Lancashire?", text)
        self.assertEqual(self.llm_bekam, [])
        self.assertIn("S. 7 ", self.chat("Spiel: Brass Lancashire: Wie viel Geld?"))
        # Antwort auf die Rueckfrage: die urspruengliche Frage wird im gewaehlten Spiel beantwortet
        text = self.chat("Spiel: Brass: Wie viel Geld?", text, "Brass: Lancashire")
        self.assertIn("S. 7 ", text)
        self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith("Frage: Wie viel Geld?"))

    def test_unbekannte_wahl_antwortet_nie_im_alten_spiel(self):
        start = ("Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.")
        self.pipe.valves.STANDARD_SPIEL = B
        for wahl, genannt in (("Spiel: Azull", "Azull"), ("Spiel: Nichtda: Wie viel Geld?", "Nichtda"),
                              ("Wechsel zu Muhle", "Muhle")):
            with self.subTest(wahl=wahl):
                n_llm = len(self.llm_bekam)
                text = self.chat(*start, wahl)
                self.assertTrue(text.startswith(f"Kein Regelheft zu „{genannt}“ im Index."), text)
                self.assertIn("„Spiel: ", text)
                self.assertEqual(len(self.llm_bekam), n_llm)                 # nichts beantwortet
        self.assertIn("Meintest du Food Chain Magnate?", self.chat("Spiel: Food Chain Magnat"))
        # danach gilt weiter das alte Spiel
        self.assertIn("*Quelle: Food Chain Magnate,", self.chat(*start, "Spiel: Azull", "Kein Regelheft ...", "Geld?"))

    def test_rueckfrage_mit_spiel_x_beantwortet_die_frage(self):
        r = self.chat("Wie verdiene ich Geld?")
        for antwort in ("Spiel: Brass", "Wechsel zu Brass", "Spiel: Brass bitte"):
            with self.subTest(antwort=antwort):
                text = self.chat("Wie verdiene ich Geld?", r, antwort)
                self.assertIn("S. 41 ", text)
                self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith("Frage: Wie verdiene ich Geld?"))

    def test_listen_inhalt(self):
        # K13: Open WebUI schickt Nachrichten mit Anhang als Liste von Teilen
        teile = lambda t: [{"type": "text", "text": t}, {"type": "image_url", "image_url": {"url": "x"}}]
        r = self.chat("Wie verdiene ich Geld?")
        body = {"messages": [{"role": "user", "content": teile("Wie verdiene ich Geld?")},
                             {"role": "assistant", "content": [{"type": "text", "text": r}]},
                             {"role": "user", "content": teile("Brass")}]}
        self.assertIn("S. 41 ", "".join(sammle(self.pipe.pipe(body))))
        body = {"messages": [{"role": "user", "content": teile("Spiel: Brass: Wie viel Geld?")}]}
        self.assertIn("S. 41 ", "".join(sammle(self.pipe.pipe(body))))

    def test_stream_abbruch_nennt_das_spiel(self):
        self.llm_antwort = lambda req: httpx.Response(
            200, text=json.dumps({"message": {"content": "Teil 1 "}}) + "\n" + json.dumps({"error": "runner terminated"}) + "\n")
        text = self.chat("Spiel: Brass: Wie viel Geld?")
        self.assertTrue(text.startswith("Teil 1 "), text)
        self.assertIn("*Quelle: Brass: Birmingham -- Antwort unvollstaendig: RuntimeError: Ollama: runner terminated*", text)
        self.assertNotIn("Fehler in der RAG-Pipe", text)
        # und die Fehler-Fusszeile geht nicht in den Verlauf
        self.llm_antwort = lambda req: httpx.Response(200, text=ollama_ndjson("Ant", "wort"))
        self.chat("Spiel: Brass: Wie viel Geld?", text, "Und dann?")
        self.assertEqual(self.llm_bekam[-1]["messages"][2], {"role": "assistant", "content": "Teil 1 "})

    def test_embedding_ausfall_nennt_das_spiel(self):
        # Runde 7 SOLLTE-4: faellt schon die Suche aus (Embedding-Server weg), nennt die
        # Fehlermeldung das Spiel wie die Fusszeile -- und kein LLM-Aufruf
        def post(url, *a, **kw):
            if url.endswith("/api/embed"):
                raise ConnectionError("embed-server weg")
            return fake_post(url, *a, **kw)
        self.post_mock.side_effect = post
        text = self.chat("Spiel: Brass: Wie viel Geld?")
        self.assertIn("**Fehler in der RAG-Pipe:** ", text)
        self.assertIn("embed-server weg", text)
        self.assertTrue(text.endswith("*Quelle: Brass: Birmingham -- keine Antwort*"), text)
        self.assertEqual(self.llm_bekam, [])
        # und die Meldung geht nicht in den Verlauf
        self.post_mock.side_effect = fake_post
        self.chat("Spiel: Brass: Wie viel Geld?", text, "Und dann?")
        self.assertEqual([m["content"] for m in self.llm_bekam[-1]["messages"][1:3]], ["Spiel: Brass: Wie viel Geld?", ""])

    def test_nur_ein_name_ohne_rueckfrage(self):
        # keine Wahl, keine Erkennung -> ohne Spiel die Rueckfrage
        self.assertTrue(self.chat("Brass").startswith("Zu welchem Spiel ist die Frage?"))
        self.assertEqual(self.llm_bekam, [])

    def test_regelfrage_feld_hat_vorrang(self):
        self.assertIn("S. 41 ", self.chat("Spiel: Food Chain Magnate: Wie verdiene ich Geld?", spiel="Brass"))

    def test_kurzer_name_kein_auffangbecken(self):
        self.lege_an("Fuji", [c("fuji", "Fuji", 1, 3, "Geld am Vulkan.")])
        self.baue()
        self.assertTrue(self.chat("Spiel: Fujian").startswith("Kein Regelheft zu „Fujian“ im Index."))
        self.assertIn("S. 3 ", self.chat("Spiel: Fuji: Wie spielt man?"))


class TestDeployment(PipeIndexBasis):
    """Passt das rag.py im Mount nicht zur Pipe, kommt eine klare Meldung statt AttributeError."""

    def clone_mit(self, alt, neu):
        verz = os.path.join(self.tmp.name, "clone")
        os.makedirs(verz, exist_ok=True)
        with open(os.path.join(BASE, "rag.py"), encoding="utf-8") as f:
            quelle = f.read()
        self.assertEqual(quelle.count(alt), 1)
        with open(os.path.join(verz, "rag.py"), "w", encoding="utf-8") as f:
            f.write(quelle.replace(alt, neu))
        self.pipe.valves.RAG_DIR = verz

    def test_zu_alte_schnittstelle(self):
        self.clone_mit(f"SCHNITTSTELLE = {rag.SCHNITTSTELLE}", "SCHNITTSTELLE = 7")   # Suchmuster: REQ-SPF-17
        text = self.frage("Geld", spiel="FCM")
        self.assertIn("passt nicht zu dieser Pipe", text)
        self.assertIn("Schnittstelle 7", text)
        self.assertNotIn("AttributeError", text)

    def test_fehlende_funktion(self):
        self.clone_mit("def spiel_im_chat(nachrichten, wb):", "def _weg(nachrichten, wb):")
        text = self.frage("Geld")
        self.assertIn("fehlt: spiel_im_chat", text)
        self.assertNotIn("AttributeError", text)

    def test_fehlendes_rag_dir(self):
        self.pipe.valves.RAG_DIR = os.path.join(self.tmp.name, "gibt-es-nicht")
        text = self.frage("Geld", spiel="FCM")
        self.assertIn("rag.py nicht gefunden", text)
        self.assertNotIn("FileNotFoundError", text)


class TestKatalog(unittest.TestCase):
    def test_gleicher_name_zweimal_ist_fehler(self):
        with self.assertRaises(ValueError):
            rag.katalog_aus_index([{"spiel_id": "a", "name": "X", "aliase": []},
                                  {"spiel_id": "b", "name": "X", "aliase": []}])

    def test_unscharf_fast_gleichauf_ist_mehrdeutig(self):
        k, _ = rag.katalog_aus_index([{"spiel_id": "brass-birmingham", "name": "Brass Birmingham", "aliase": []},
                                     {"spiel_id": "brass-birminghan", "name": "Brass Birminghan", "aliase": []}])
        # "brassbirminghal" teilt mit beiden 14 Zeichen -> je 0,875
        status, vorschlaege = rag.ordne_spiel("Brass Birminghal", k)
        self.assertEqual(status, "unbekannt")
        self.assertEqual(sorted(vorschlaege), ["Brass Birmingham", "Brass Birminghan"])

    def test_unscharf_eindeutig_trifft(self):
        k, _ = rag.katalog_aus_index([{"spiel_id": "food-chain-magnate", "name": "Food Chain Magnate", "aliase": []},
                                     {"spiel_id": "brass-birmingham", "name": "Brass: Birmingham", "aliase": []}])
        self.assertEqual(rag.ordne_spiel("Food Chain Magnet", k), ("treffer", "Food Chain Magnate"))


# ===================================================================================
# Spec spiel-freitext (REQ-SPF-3, -6 bis -13, -17): Spiel aus dem Freitext, nur fuer markierte Spiele
# ===================================================================================
# Jeder Test einzeln mit @unittest.skip("devloop: REQ-SPF-<n> ..."); implement entfernt NUR das skip.
# Markiert wird wie im Betrieb: "im_freitext": true in spiel.json, dann `rag.py index` (baue).
SPIELE_SPALTEN_1E3A5C0 = ("spiel_id", "name", "aliase", "sprache", "quelle_pdf", "buecher", "fassungsregeln")
RUECKFRAGE_TEXT = "Zu welchem Spiel ist die Frage?"


def ansage(neu, alt):
    """Ansage-Zeile aus REQ-SPF-9 / A19 (<deine Frage> steht woertlich da)."""
    return f"*Gewechselt zu {neu}, vorher {alt}. Falls {alt} gemeint war: „Spiel: {alt}: <deine Frage>“.*"


class FreitextBasis(PipeIndexBasis):
    """Aufbau wie TestChatVerlauf, aber FCM und Brass sind markiert (setUp)."""
    chat = TestChatVerlauf.chat
    frage_embeds = TestChatVerlauf.frage_embeds
    MARKIERT = (A, B)

    def setUp(self):
        super().setUp()
        self.markiere(*self.MARKIERT)

    def spiel_json(self, sid):
        return os.path.join(self.data, sid, "spiel.json")

    def markiere(self, *sids, wert=True, baue=True):
        for sid in sids:
            with open(self.spiel_json(sid), encoding="utf-8") as f:
                meta = json.load(f)
            meta["im_freitext"] = wert
            with open(self.spiel_json(sid), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        if baue:
            self.baue()
        self.post_mock.reset_mock()

    def markierung_im_index(self):
        con = rag.oeffne_index(self.index)
        try:
            return {s["spiel_id"]: s.get("im_freitext", False) for s in rag.spiele_im_index(con)}
        finally:
            con.close()

    def neue_llm_aufrufe(self, vorher):
        return len(self.llm_bekam) - vorher


class TestFreitextPipe(FreitextBasis):
    FRAGE_FCM = "Wie verdiene ich Geld in Food Chain Magnate?"
    START = ("Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.")

    def test_req_spf_6_eindeutige_nennung_ohne_wahl(self):
        """[REQ-SPF-6] Ohne Wahl waehlt eine eindeutige Nennung (nur exakt, E7) das markierte Spiel und beantwortet
        die Nachricht; das Antwortmodell bekommt ihren unveraenderten Text, gesucht wird mit der Suchanfrage ohne
        die Nennung (Spec suchanfrage-ohne-name REQ-SON-9); ein Tippfehler ("Fod Chian Magnet") nennt nichts -> Rueckfrage;
        ist das genannte Spiel nicht markiert: Rueckfrage."""
        self.assertEqual(self.markierung_im_index(), {A: True, B: True})
        n = len(self.llm_bekam)
        text = self.chat("Wie verdiene ich Geld in Fod Chian Magnet?")
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertEqual(self.neue_llm_aufrufe(n), 0)
        self.assertEqual(self.frage_embeds(), [])
        # "Food Chain Magnet" enthaelt den Alias "Food Chain" (exakt)
        for q, suche in ((self.FRAGE_FCM, "Wie verdiene ich Geld?"),                         # REQ-SON-9: war [[q]]
                         ("Wie verdiene ich Geld in Food Chain Magnet?", "Wie verdiene ich Geld Magnet?")):  # G3
            with self.subTest(q=q):
                self.post_mock.reset_mock()
                text = self.chat(q)
                self.assertIn("S. 11 ", text)
                self.assertIn("*Quelle: Food Chain Magnate, Seite", text)
                self.assertNotIn("Gewechselt zu", text)                    # ohne Wahl keine Ansage
                self.assertEqual(self.frage_embeds(), [[suche]])
                self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith(f"Frage: {q}"))
        self.markiere(A, wert=False)
        self.assertEqual(self.markierung_im_index(), {A: False, B: True})
        n = len(self.llm_bekam)
        text = self.chat(self.FRAGE_FCM)
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertEqual(self.neue_llm_aufrufe(n), 0)
        self.assertEqual(self.frage_embeds(), [])

    def test_req_spf_4_tippfehler_pipe(self):
        """[REQ-SPF-4] (3) Beide markiert: neuer Chat "Bras Birmingam" -> Rueckfrage, 0 Embedding-, 0 LLM-Aufrufe;
        im FCM-Chat dieselbe Frage -> Antwort aus FCM ("S. 11 ") ohne Ansage; neuer Chat "Fod Chian Magnet" ->
        Rueckfrage."""
        q = "Wie viel Geld gibt es bei Bras Birmingam?"
        text = self.chat(q)
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertEqual(self.frage_embeds(), [])
        self.assertEqual(self.llm_bekam, [])
        text = self.chat(*self.START, q)
        self.assertIn("S. 11 ", text)
        self.assertIn("*Quelle: Food Chain Magnate,", text)
        self.assertNotIn("Gewechselt zu", text)
        self.assertEqual(self.frage_embeds(), [[q]])
        n = len(self.llm_bekam)
        text = self.chat("Wie verdiene ich Geld in Fod Chian Magnet?")
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertEqual(self.neue_llm_aufrufe(n), 0)

    def test_req_spf_10_tippfehler_pipe(self):
        """[REQ-SPF-10] Nur Brass: Birmingham markiert, ohne Lancashire: "Bras" allein als erste Nachricht ist
        keine Namensnachricht (E7), sondern wie nach D' eine Frage ohne Wahl -> Rueckfrage, 0 LLM-Aufrufe, kein
        "Ok, ab jetzt". Gegenprobe: "Brass" -> "Ok, ab jetzt Brass: Birmingham."."""
        self.markiere(A, wert=False)
        self.assertEqual(self.markierung_im_index(), {A: False, B: True})
        text = self.chat("Bras")
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertNotIn("Ok, ab jetzt", text)
        self.assertEqual(self.llm_bekam, [])
        self.assertEqual(self.frage_embeds(), [])
        self.assertEqual(self.chat("Brass"), "Ok, ab jetzt Brass: Birmingham.")

    def test_req_spf_7_zwei_nennungen_rueckfrage(self):
        """[REQ-SPF-7] Zwei markierte Spiele in einer Frage: Rueckfrage mit beiden Namen und "Spiel: <erstes>",
        keine Suche, kein LLM; die Antwort "Brass" beantwortet dann genau diese Frage in Brass."""
        q = "Ist Food Chain Magnate wie Brass?"
        r = self.chat(q)
        self.assertTrue(r.startswith(RUECKFRAGE_TEXT), r)
        self.assertIn(AN, r)
        self.assertIn(BN, r)
        erstes = AN if r.index(AN) < r.index(BN) else BN
        self.assertIn(f"„Spiel: {erstes}“", r)
        self.assertEqual(self.frage_embeds(), [])
        self.assertEqual(self.llm_bekam, [])
        text = self.chat(q, r, "Brass")
        self.assertIn("S. 41 ", text)
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        self.assertEqual(self.frage_embeds(), [["Ist Food Chain Magnate wie?"]])   # REQ-SON-9: war [[q]], O2: nur Brass faellt
        # im laufenden Chat: das gewaehlte Spiel aendert sich nicht
        r2 = self.chat(*self.START, q)
        self.assertTrue(r2.startswith(RUECKFRAGE_TEXT), r2)
        self.assertIn("*Quelle: Food Chain Magnate,", self.chat(*self.START, q, r2, "Und wie endet das Spiel?"))

    def test_req_spf_8_folgefragen_bleiben(self):
        """[REQ-SPF-8] Nach der Freitext-Wahl bleiben Folgefragen ohne Nennung und mit Nennung nur des
        gewaehlten Spiels in diesem Spiel, ohne Rueckfrage und ohne Ansage."""
        a1 = self.chat(self.FRAGE_FCM)
        self.assertIn("*Quelle: Food Chain Magnate,", a1)
        for f in ("Und wie endet das Spiel?", "Wie baue ich die Kette in Food Chain Magnate?"):
            with self.subTest(f=f):
                text = self.chat(self.FRAGE_FCM, a1, f)
                self.assertIn("*Quelle: Food Chain Magnate,", text)
                self.assertFalse(text.startswith(RUECKFRAGE_TEXT), text)
                self.assertNotIn("Gewechselt zu", text)
        a2 = self.chat(self.FRAGE_FCM, a1, "Und wie endet das Spiel?")
        self.assertIn("*Quelle: Food Chain Magnate,", self.chat(self.FRAGE_FCM, a1, "Und wie endet das Spiel?", a2,
                                                                "Wie baue ich die Kette in Food Chain Magnate?"))

    def test_req_spf_9_wechsel_mit_ansage(self):
        """[REQ-SPF-9] Im FCM-Chat nennt eine Frage Brass exakt: Antwort aus Brass, erste Zeile die Ansage, dann
        Leerzeile, Fusszeile Brass; gesucht wird ohne die Nennung von Brass: Birmingham, das Antwortmodell bekommt
        die Frage unveraendert (Spec suchanfrage-ohne-name REQ-SON-9). Mit Tippfehler ("Bras Birmingam") kein
        Wechsel: Antwort aus FCM ohne Ansage (E7)."""
        self.post_mock.reset_mock()
        text = self.chat(*self.START, "Wie viel Geld gibt es bei Bras Birmingam?")
        self.assertIn("S. 11 ", text)
        self.assertIn("*Quelle: Food Chain Magnate,", text)
        self.assertNotIn("S. 41 ", text)
        self.assertNotIn("Gewechselt zu", text)
        for q in ("Wie viel Geld gibt es bei Brass Birmingham?",):
            with self.subTest(q=q):
                self.post_mock.reset_mock()
                text = self.chat(*self.START, q)
                self.assertTrue(text.startswith(ansage(BN, AN) + "\n\n"), text)
                self.assertEqual(text.count("Gewechselt zu"), 1)
                self.assertIn("S. 41 ", text)
                self.assertNotIn("S. 11 ", text)
                self.assertIn("\n---\n*Quelle: Brass: Birmingham, ", text)
                self.assertTrue(text.rstrip().endswith("*"), text)
                self.assertEqual(self.frage_embeds(), [["Wie viel Geld gibt es?"]])   # REQ-SON-9: war [[q]]
                self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith(f"Frage: {q}"))

    def test_req_spf_9_ansage_im_verlauf(self):
        """[REQ-SPF-9] Nach der Ansage: Folgefrage bleibt in Brass ohne neue Ansage, das LLM sieht nur
        "Antwort"; "Food Chain Magnate" ist eine Namensnachricht (Ok, ab jetzt ...), keine Antwort auf eine
        Rueckfrage; "Spiel: Food Chain Magnate: Wie viel Geld?" beantwortet in FCM."""
        q = "Wie viel Geld gibt es bei Brass Birmingham?"
        mit = self.chat(*self.START, q)
        self.assertTrue(mit.startswith("*Gewechselt zu "), mit)
        text = self.chat(*self.START, q, mit, "Und die Kette?")
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        self.assertNotIn("Gewechselt zu", text)
        assistent = [m["content"] for m in self.llm_bekam[-1]["messages"] if m["role"] == "assistant"]
        self.assertEqual(assistent[-1], "Antwort")
        self.assertFalse([a for a in assistent if "Gewechselt zu" in a or "Quelle:" in a], assistent)
        n_llm = len(self.llm_bekam)
        self.post_mock.reset_mock()
        self.assertEqual(self.chat(*self.START, q, mit, "Food Chain Magnate"), "Ok, ab jetzt Food Chain Magnate.")
        self.assertEqual(self.neue_llm_aufrufe(n_llm), 0)
        self.assertEqual(self.frage_embeds(), [])
        text = self.chat(*self.START, q, mit, "Spiel: Food Chain Magnate: Wie viel Geld?")
        self.assertIn("S. 11 ", text)
        self.assertIn("*Quelle: Food Chain Magnate,", text)
        self.assertNotIn("Gewechselt zu", text)

    def test_req_spf_9_kein_wechsel_auf_nicht_markiertes(self):
        """[REQ-SPF-9] Ist Brass nicht markiert, bleibt die Frage im FCM-Chat in FCM, ohne Ansage
        (wie test_wahl_gilt_bis_zur_naechsten)."""
        self.markiere(B, wert=False)
        self.assertEqual(self.markierung_im_index(), {A: True, B: False})
        text = self.chat(*self.START, "Wie viel Geld gibt es bei Brass Birmingham?")
        self.assertIn("*Quelle: Food Chain Magnate,", text)
        self.assertNotIn("S. 41 ", text)
        self.assertNotIn("Gewechselt zu", text)

    def test_req_spf_10_namensnachricht(self):
        """[REQ-SPF-10] "Brass" (markiert) als erste Nachricht: nur Bestaetigung, keine Suche, kein LLM; im
        laufenden Chat ebenso (ohne Ansage), danach gilt Brass. Unmarkiert: Rueckfrage wie
        test_nur_ein_name_ohne_rueckfrage."""
        self.assertEqual(self.chat("Brass"), "Ok, ab jetzt Brass: Birmingham.")
        self.assertEqual(self.frage_embeds(), [])
        self.assertEqual(self.llm_bekam, [])
        self.assertEqual(self.chat(*self.START, "Brass bitte"), "Ok, ab jetzt Brass: Birmingham.")
        self.assertEqual(self.llm_bekam, [])
        text = self.chat(*self.START, "Brass bitte", "Ok, ab jetzt Brass: Birmingham.", "Wie viel Geld?")
        self.assertIn("S. 41 ", text)
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        self.markiere(B, wert=False)
        self.assertTrue(self.chat("Brass").startswith(RUECKFRAGE_TEXT))

    def test_req_spf_11_neue_frage_nach_rueckfrage(self):
        """[REQ-SPF-11] Nach der Rueckfrage: "Wer beginnt bei Brass?" ist eine neue Frage (c) und wird in Brass
        beantwortet (nicht die alte); "Brass" beantwortet die alte Frage (D' (a))."""
        r = self.chat("Wie verdiene ich Geld?")
        self.assertTrue(r.startswith(RUECKFRAGE_TEXT), r)
        self.post_mock.reset_mock()
        text = self.chat("Wie verdiene ich Geld?", r, "Wie baue ich die Kette bei Brass?")
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        self.assertNotIn("Gewechselt zu", text)
        self.assertEqual(self.frage_embeds(), [["Wie baue ich die Kette?"]])   # REQ-SON-9: war [["Wie baue ich die Kette bei Brass?"]]
        self.post_mock.reset_mock()
        text = self.chat("Wie verdiene ich Geld?", r, "Brass")
        self.assertIn("S. 41 ", text)
        self.assertEqual(self.frage_embeds(), [["Wie verdiene ich Geld?"]])

    def test_req_spf_12_vorrang_der_uebrigen_wege(self):
        """[REQ-SPF-12] (1) regelfrage.spiel geht vor; (2) "Spiel: X: <Frage>" geht vor Nennungen in <Frage>;
        (3) STANDARD_SPIEL nur ohne Nennung; (6) Sprachmodus ohne spiel: kein Freitext (Rueckfrage)."""
        self.assertIn("S. 41 ", self.chat(self.FRAGE_FCM, spiel="Brass"))                                   # (1)
        self.post_mock.reset_mock()
        text = self.chat("Spiel: Brass: Ist das wie Food Chain Magnate?")                                  # (2)
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        self.assertFalse(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertNotIn("Gewechselt zu", text)
        self.assertEqual(self.frage_embeds(), [["Ist das wie Food Chain Magnate?"]])
        text = self.chat(*self.START, "Spiel: Brass: Ist das wie Food Chain Magnate?")
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        self.assertNotIn("Gewechselt zu", text)
        self.pipe.valves.STANDARD_SPIEL = B                                                                # (3)
        text = self.chat(self.FRAGE_FCM)
        self.assertIn("*Quelle: Food Chain Magnate,", text)
        self.assertIn("S. 11 ", text)
        self.assertIn("*Quelle: Brass: Birmingham, Seite", self.chat("Geld"))
        self.pipe.valves.STANDARD_SPIEL = ""
        n = len(self.llm_bekam)
        text = self.chat(self.FRAGE_FCM, sprache=True)                                                     # (6)
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertEqual(self.neue_llm_aufrufe(n), 0)
        self.assertEqual(self.chat("Brass", sprache=True)[:len(RUECKFRAGE_TEXT)], RUECKFRAGE_TEXT)

    def test_req_spf_12_ein_spiel_im_index(self):
        """[REQ-SPF-12] (4) Mit genau einem (markierten) Spiel im Index: dieses Spiel, keine Rueckfrage -- mit
        und ohne Nennung."""
        shutil.rmtree(os.path.join(self.data, B))
        self.baue()
        self.assertEqual(self.markierung_im_index(), {A: True})
        for q in ("Wie verdiene ich Geld?", self.FRAGE_FCM, "Wie viel Geld bei Brass?", "Food Chain Magnate"):
            with self.subTest(q=q):
                text = self.chat(q)
                self.assertFalse(text.startswith(RUECKFRAGE_TEXT), text)
                self.assertNotIn("Gewechselt zu", text)
                if q != "Food Chain Magnate":
                    self.assertIn("S. 11 ", text)

    def test_req_spf_12_alter_weg_referenzen_unveraendert(self):
        """[REQ-SPF-12] (5) pipe_referenz.json und pipe_verlauf_referenz.json sind byte-gleich zum Stand vor der
        Spec (test_pipe_alt.py prueft die Pipe dagegen)."""
        import hashlib
        soll = {"pipe_referenz.json": "a48b195df912523df5d0ff3e64aded4a525ece8fe240251d9c2d008692b2d82b",
                "pipe_verlauf_referenz.json": "3453de7f2373a37740e8c6ec30c65f6e5d6716d02d36d6cced8ab1bfe23eaf1e"}
        for datei, summe in soll.items():
            with open(os.path.join(BASE, datei), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), summe, datei)

    def test_req_spf_13_neuer_chat_ohne_gedaechtnis(self):
        """[REQ-SPF-13] (a) Dieselbe Pipe-Instanz: nach einem Chat mit Freitext-Wahl bekommt ein neuer Chat ohne
        Wahl und ohne Nennung die Rueckfrage, ohne LLM-Aufruf."""
        self.assertIn("*Quelle: Food Chain Magnate,", self.chat(self.FRAGE_FCM))
        self.assertIn("*Quelle: Brass: Birmingham,", self.chat("Spiel: Brass: Wie viel Geld?"))
        n = len(self.llm_bekam)
        text = self.chat("Und wie endet das Spiel?")
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertEqual(self.neue_llm_aufrufe(n), 0)


class TestFreitextAlterIndex(FreitextBasis):
    def test_req_spf_3_index_ohne_markierungsspalte(self):
        """[REQ-SPF-3] Beide Spiele sind in spiel.json markiert; im Index steht die Markierung als NULL bzw. fehlt
        die Spalte (Schema von 1e3a5c0, read-only): spiele_im_index meldet False, die Pipe antwortet wie D'."""
        import sqlite3
        self.assertEqual(self.markierung_im_index(), {A: True, B: True})
        con = sqlite3.connect(self.index)
        spalten = [r[1] for r in con.execute("PRAGMA table_info(spiele)")]
        neu = [s for s in spalten if s not in SPIELE_SPALTEN_1E3A5C0]
        self.assertEqual(len(neu), 1, spalten)
        con.execute(f"UPDATE spiele SET {neu[0]} = NULL")
        con.commit()
        con.close()
        for fall in ("NULL", "ohne Spalte"):
            with self.subTest(fall=fall):
                if fall == "ohne Spalte":
                    con = sqlite3.connect(self.index)
                    con.executescript(
                        "CREATE TABLE spiele_alt (spiel_id TEXT PRIMARY KEY, name TEXT NOT NULL, aliase TEXT NOT NULL, "
                        "sprache TEXT, quelle_pdf TEXT, buecher TEXT, fassungsregeln TEXT);"
                        f"INSERT INTO spiele_alt SELECT {', '.join(SPIELE_SPALTEN_1E3A5C0)} FROM spiele;"
                        "DROP TABLE spiele; ALTER TABLE spiele_alt RENAME TO spiele;")
                    con.close()
                    self.assertEqual([r[1] for r in sqlite3.connect(self.index).execute("PRAGMA table_info(spiele)")],
                                     list(SPIELE_SPALTEN_1E3A5C0))
                    os.chmod(self.index, 0o444)
                con = rag.oeffne_index(self.index)
                try:
                    werte = [s.get("im_freitext", False) for s in rag.spiele_im_index(con)]
                finally:
                    con.close()
                self.assertEqual(werte, [False, False])
                self.assertTrue(all(type(w) is bool for w in werte), werte)
                n = len(self.llm_bekam)
                text = self.chat("Wie verdiene ich Geld in Food Chain Magnate?")
                self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
                self.assertEqual(self.neue_llm_aufrufe(n), 0)
                self.assertTrue(self.chat("Brass").startswith(RUECKFRAGE_TEXT))
                self.assertIn("S. 11 ", self.chat("Spiel: FCM: Wie verdiene ich Geld?"))


class TestDeploymentFreitext(PipeIndexBasis):
    clone_mit = TestDeployment.clone_mit

    def test_req_spf_17_rag_mit_schnittstelle_10_ist_zu_alt(self):
        """[REQ-SPF-17] Ein rag.py mit SCHNITTSTELLE = 10 (Stand vor der Spec) ergibt die klare Meldung statt
        eines AttributeError; das heutige rag.py hat mindestens Schnittstelle 11 (seit REQ-SON-14: 12)."""
        self.assertGreaterEqual(rag.SCHNITTSTELLE, 11)
        self.clone_mit(f"SCHNITTSTELLE = {rag.SCHNITTSTELLE}", "SCHNITTSTELLE = 10")
        for text in (self.frage("Geld", spiel="FCM"), self.frage("Wie verdiene ich Geld in Food Chain Magnate?")):
            self.assertIn("passt nicht zu dieser Pipe", text)
            self.assertIn("Schnittstelle 10", text)
            self.assertNotIn("AttributeError", text)


# ---------- Fassung 4a: laengster Titel gewinnt (E5, REQ-SPF-18), gemeinsame Schreibweise (E6) ----------
L, LN = "brass-lancashire", "Brass: Lancashire"
MEINTEST_BRASS = "Meintest du Brass: Birmingham oder Brass: Lancashire?"


class TestFassung4aPipe(FreitextBasis):
    """Index wie test_mehrdeutig_fragt_nach (Brass: Lancashire mit Alias "Brass", nicht markiert), nur Brass:
    Birmingham (Alias "Brass") markiert."""
    MARKIERT = (B,)
    START = ("Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.")

    def setUp(self):
        PipeIndexBasis.setUp(self)
        self.lege_an(LN, [c(L, LN, 1, 7, "Geld.")], ["Brass"])
        self.markiere(*self.MARKIERT)

    def lancashire(self, aliase):
        """Aliase von Brass: Lancashire in spiel.json setzen (danach baue())."""
        with open(self.spiel_json(L), encoding="utf-8") as f:
            meta = json.load(f)
        meta["aliase"] = aliase
        with open(self.spiel_json(L), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

    def test_req_spf_18_laengster_titel_pipe(self):
        """[REQ-SPF-18] (1) "Brass: Lancashire" nennt Birmingham nicht: neuer Chat -> Rueckfrage, im Lancashire-Chat
        Antwort aus Lancashire ohne Ansage, "Brass: Lancashire" allein ist dort eine gewoehnliche Frage; "Brass"
        allein -> Rueckfrage mit beiden (E6), ohne gemeinsamen Alias -> Birmingham. Gegenprobe: ohne Lancashire
        im Index antwortet Birmingham."""
        self.assertEqual(self.markierung_im_index(), {A: False, B: True, L: False})
        q = "Wie viel Geld gibt es bei Brass: Lancashire?"
        text = self.chat(q)
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertEqual(self.llm_bekam, [])
        self.assertEqual(self.frage_embeds(), [])
        start = ("Spiel: Brass: Lancashire", "Ok, ab jetzt Brass: Lancashire.")
        self.assertEqual(self.chat(start[0]), start[1])
        text = self.chat(*start, q)
        self.assertIn("S. 7 ", text)
        self.assertIn("*Quelle: Brass: Lancashire,", text)
        self.assertNotIn("Gewechselt zu", text)
        text = self.chat(*start, "Brass: Lancashire")
        self.assertIn("*Quelle: Brass: Lancashire,", text)
        self.assertNotIn("Gewechselt zu", text)
        self.assertFalse(text.startswith("Ok, ab jetzt"), text)
        text = self.chat("Wie viel Geld gibt es bei Brass?")
        self.assertTrue(text.startswith(RUECKFRAGE_TEXT), text)
        self.assertIn(MEINTEST_BRASS, text)
        self.lancashire([])                                   # ohne gemeinsamen Alias
        self.baue()
        self.post_mock.reset_mock()
        text = self.chat("Wie viel Geld gibt es bei Brass?")
        self.assertIn("S. 41 ", text)
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        self.assertTrue(self.chat(q).startswith(RUECKFRAGE_TEXT))
        shutil.rmtree(os.path.join(self.data, L))             # Gegenprobe: Lancashire nicht im Index
        self.baue()
        self.assertEqual(self.markierung_im_index(), {A: False, B: True})
        text = self.chat(q)
        self.assertIn("*Quelle: Brass: Birmingham,", text)

    def test_req_spf_7_e6_pipe(self):
        """[REQ-SPF-7] E6: "Brass" -> Rueckfrage mit beiden, keine Suche, kein LLM; "Brass: Lancashire" darauf
        beantwortet die Frage aus Lancashire; im FCM-Chat dieselbe Rueckfrage ohne Ansage, danach "Und die
        Kette?" in FCM; "Brass Birmingham" eindeutig (A28). Der Tippfehler "Bras" ist keine Nennung (E7): neuer
        Chat -> die Rueckfrage wie ohne Nennung (ohne "Meintest du"), im FCM-Chat Antwort aus FCM ohne Ansage."""
        q = "Wie viel Geld gibt es bei Brass?"
        r = self.chat(q)
        self.assertTrue(r.startswith(RUECKFRAGE_TEXT), r)
        self.assertIn(MEINTEST_BRASS, r)
        self.assertEqual(self.llm_bekam, [])
        self.assertEqual(self.frage_embeds(), [])
        text = self.chat(q, r, LN)
        self.assertIn("S. 7 ", text)
        self.assertIn("*Quelle: Brass: Lancashire,", text)
        self.assertEqual(self.frage_embeds(), [["Wie viel Geld gibt es?"]])   # REQ-SON-9: war [[q]] (E6: Lancashire Mitbesitzer)
        n = len(self.llm_bekam)
        r2 = self.chat(*self.START, q)
        self.assertTrue(r2.startswith(RUECKFRAGE_TEXT), r2)
        self.assertIn(MEINTEST_BRASS, r2)
        self.assertNotIn("Gewechselt zu", r2)
        self.assertEqual(self.neue_llm_aufrufe(n), 0)
        self.assertIn("*Quelle: Food Chain Magnate,", self.chat(*self.START, q, r2, "Und die Kette?"))
        bras = "Wie viel Geld gibt es bei Bras?"
        r3 = self.chat(bras)
        self.assertTrue(r3.startswith(RUECKFRAGE_TEXT), r3)
        self.assertNotIn("Meintest du", r3)
        self.assertEqual(r3, self.chat("Wie viel Geld gibt es?"))                 # wie eine Frage ohne Nennung (D')
        self.post_mock.reset_mock()
        text = self.chat(*self.START, bras)
        self.assertIn("*Quelle: Food Chain Magnate,", text)
        self.assertNotIn("Gewechselt zu", text)
        self.assertEqual(self.frage_embeds(), [[bras]])
        text = self.chat("Wie viel Geld gibt es bei Brass Birmingham?")
        self.assertIn("S. 41 ", text)
        self.assertIn("*Quelle: Brass: Birmingham,", text)
        text = self.chat(*self.START, "Wie viel Geld gibt es bei Brass Birmingham?")
        self.assertTrue(text.startswith(ansage(BN, AN) + "\n\n"), text)

    def test_req_spf_10_e6_pipe(self):
        """[REQ-SPF-10] E6: "Brass" ergibt dieselbe Antwort wie "Spiel: Brass" in diesem Index (Rueckfrage mit
        beiden, 0 LLM-Aufrufe); darauf "Brass: Lancashire" -> "Ok, ab jetzt Brass: Lancashire." (D')."""
        r = self.chat("Brass")
        self.assertEqual(r, self.chat("Spiel: Brass"))
        self.assertIn(MEINTEST_BRASS, r)
        self.assertEqual(self.llm_bekam, [])
        self.assertEqual(self.frage_embeds(), [])
        self.assertEqual(self.chat("Brass", r, LN), "Ok, ab jetzt Brass: Lancashire.")
        self.assertEqual(self.llm_bekam, [])


# ---------- Spec suchanfrage-ohne-name (REQ-SON-5, -7, -8, -10, -14): die Pipe sucht mit der Suchanfrage ----------
# Jeder Test einzeln mit @unittest.skip("devloop: REQ-SON-<n> ..."); implement entfernt NUR das skip.
# Die Sollwerte der geaenderten Spec-6-Tests (REQ-SON-9) stehen oben in den jeweiligen Tests.
ACHSEN_MAGNATE = ("geld", "kette", "magnate")
HAEPPCHEN_MAGNATE = "Food Chain Magnate Übersicht Magnate Magnate"
FRAGE_ENTSCHEID_ANTWORT = {"message": {"content": "A"}, "logprobs": [{
    "token": "A", "logprob": -0.005,
    "top_logprobs": [{"token": "A", "logprob": -0.005}, {"token": "B", "logprob": -5.5}, {"token": "C", "logprob": -6.9}]}]}


def vektor_magnate(text):
    """Embedding-Attrappe mit einer Achse fuer den Spielnamen ("magnate", doppelt gewichtet): ein Text mit dem
    Namen liegt naeher an einem Haeppchen voller Namen als an der Regelseite."""
    t = text.lower()
    v = [float(t.count("geld")), float(t.count("kette")), 2.0 * t.count("magnate")]
    return v + [0.1 if any(v) else 1.0]


class SuchanfrageBasis(FreitextBasis):
    """FCM und Brass markiert; Embeddings mit der Namensachse; ein Haeppchen "Food Chain Magnate Uebersicht
    Magnate Magnate" auf S. 3. TOP_K 1: genau ein Treffer entscheidet, ob die Seite 3 oder die Regelseite 11 gewinnt."""

    def setUp(self):
        super().setUp()
        self.entscheid_payloads = []

        def post(url, json=None, timeout=None):
            if url.endswith("/api/embed"):
                return top_fake_antwort({"embeddings": [vektor_magnate(t) for t in json["input"]]})
            if url.endswith("/api/chat") and json.get("logprobs"):
                self.entscheid_payloads.append(json)
                return top_fake_antwort(FRAGE_ENTSCHEID_ANTWORT)
            return fake_post(url, json=json, timeout=timeout)
        self.post_mock.side_effect = post
        with mock.patch.object(rag, "DATA_DIR", self.data):
            rag.schreibe_jsonl(rag.knowledge_pfad(A), FCM + [c(A, AN, 5, 3, HAEPPCHEN_MAGNATE)])
        for datei in (self.index, self.index + "-wal", self.index + "-shm"):
            if os.path.exists(datei):
                os.remove(datei)
        self.baue()
        self.post_mock.reset_mock()
        self.pipe.valves.TOP_K = 1


def top_fake_antwort(payload):
    from test_openwebui_pipe import FakeAntwort
    return FakeAntwort(payload)


class TestSuchanfragePipe(SuchanfrageBasis):
    FRAGE = "Wie verdiene ich Geld in Food Chain Magnate?"
    START = ("Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.")

    def test_req_son_7_neuer_chat_sucht_ohne_namen_antwortet_mit_dem_originaltext(self):
        """[REQ-SON-7] (1) Neuer Chat: die Embedding-Eingabe ist die Suchanfrage ohne Nennung; das Antwortmodell
        bekommt "Frage: <Originaltext>", die Fusszeile nennt das Spiel."""
        text = self.chat(self.FRAGE)
        self.assertEqual(self.frage_embeds(), [["Wie verdiene ich Geld?"]])
        self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith(f"Frage: {self.FRAGE}"))
        self.assertIn("*Quelle: Food Chain Magnate,", text)

    def test_req_son_7_spiel_x_bestaetigung_dann_frage_mit_namen(self):
        """[REQ-SON-7] (2) "Spiel: Brass", Bestaetigung, "Wie baue ich die Kette bei Brass?" -> Embedding-Eingabe
        [["Wie baue ich die Kette?"]], das Modell bekommt die Frage mit dem Namen."""
        q = "Wie baue ich die Kette bei Brass?"
        text = self.chat("Spiel: Brass", "Ok, ab jetzt Brass: Birmingham.", q)
        self.assertEqual(self.frage_embeds(), [["Wie baue ich die Kette?"]])
        self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith(f"Frage: {q}"))
        self.assertIn("*Quelle: Brass: Birmingham,", text)

    def test_req_son_7_wirkung_auf_die_rangfolge_mit_gegenprobe(self):
        """[REQ-SON-7] (3) Embedding-Attrappe mit Namensachse und dem Haeppchen "Food Chain Magnate Uebersicht
        Magnate Magnate" auf S. 3: ohne Entfernen gewinnt S. 3, mit Entfernen die Soll-Seite S. 11. Gegenprobe:
        mit unmarkiertem FCM und "Spiel: Food Chain Magnate" davor gewinnt S. 3 (die Attrappe erreicht den Fall)."""
        text = self.chat(self.FRAGE)
        self.assertIn("S. 11 ", text)
        self.assertNotIn("S. 3 ", text)
        # Gegenprobe: unmarkiert -> unveraenderter Text -> die Namensachse zieht S. 3 nach vorn
        self.markiere(A, wert=False)
        self.assertEqual(self.markierung_im_index(), {A: False, B: True})
        gegen = self.chat(*self.START, self.FRAGE)
        self.assertEqual(self.frage_embeds(), [[self.FRAGE]])
        self.assertIn("S. 3 ", gegen)
        self.assertNotIn("S. 11 ", gegen)

    def test_req_son_7_entscheidungsschritt_bekommt_den_originaltext(self):
        """[REQ-SON-7] (4) Mit ENTSCHEIDUNG an bekommt der Entscheidungsschritt den unveraenderten Text, gesucht
        wird ohne den Namen."""
        self.pipe.valves.ENTSCHEIDUNG = True
        self.chat(self.FRAGE)
        self.assertEqual(self.frage_embeds(), [["Wie verdiene ich Geld?"]])
        self.assertEqual(len(self.entscheid_payloads), 1)
        inhalt = self.entscheid_payloads[0]["messages"][-1]["content"]
        self.assertIn(f"Frage: {self.FRAGE}", inhalt)
        self.assertNotIn("Frage: Wie verdiene ich Geld?\n", inhalt)

    def test_req_son_7_verlauf_und_fusszeile_mit_dem_originaltext(self):
        """[REQ-SON-7] Der Verlauf an das LLM traegt die fruehere Nutzerfrage mit Namen, die zweite Frage wird ohne
        Nennung gesucht und mit Namen beantwortet; die Fusszeile nennt das Spiel."""
        a1 = self.chat(self.FRAGE)
        q2 = "Und die Kette bei Food Chain Magnate?"
        self.post_mock.reset_mock()
        text = self.chat(self.FRAGE, a1, q2)
        self.assertEqual(self.frage_embeds(), [["Und die Kette?"]])
        msgs = self.llm_bekam[-1]["messages"]
        self.assertIn(self.FRAGE, [m["content"] for m in msgs if m["role"] == "user"])
        self.assertTrue(msgs[-1]["content"].endswith(f"Frage: {q2}"))
        self.assertIn("*Quelle: Food Chain Magnate,", text)

    def test_req_son_7_ein_embedding_aufruf_und_kein_zusaetzlicher_katalogzugriff(self):
        """[REQ-SON-7] (5) Je Antwort genau ein Embedding-Aufruf (die Frage); der Katalog kommt aus dem
        Zwischenspeicher (_lade_katalog), kein weiterer Zugriff auf spiele_im_index."""
        self.chat(self.FRAGE)                                     # waermt den Katalog an
        rag_pipe = self.pipe._rag
        echt = rag_pipe.spiele_im_index
        with mock.patch.object(rag_pipe, "spiele_im_index", side_effect=echt) as katalog:
            self.post_mock.reset_mock()
            self.chat(self.FRAGE)
            self.assertEqual(len(self.embed_aufrufe()), 1)
            self.assertEqual(katalog.call_count, 0)

    def test_req_son_7_wechsel_im_chat_sucht_mit_dem_gewaehlten_spiel_dieser_antwort(self):
        """[REQ-SON-7] Im FCM-Chat nennt die Frage Brass Birmingham: gesucht wird ohne die Nennung von Brass
        (das gewaehlte Spiel dieser Antwort, nicht das Spiel des Verlaufs davor -- Mutation "Spiel des
        Verlaufs"); der Name des anderen Spiels bleibt stehen (O2)."""
        q = "Wie viel Geld gibt es bei Brass Birmingham?"
        text = self.chat(*self.START, q)
        self.assertTrue(text.startswith(ansage(BN, AN) + "\n\n"), text)
        self.assertEqual(self.frage_embeds(), [["Wie viel Geld gibt es?"]])
        self.post_mock.reset_mock()
        self.chat("Spiel: Brass: Ist Brass wie Food Chain Magnate?")
        self.assertEqual(self.frage_embeds(), [["Ist wie Food Chain Magnate?"]])       # O2: anderes Spiel bleibt

    def test_req_son_7_mehrzeilige_nachricht_bleibt_ausserhalb_der_naht_gleich(self):
        """[REQ-SON-7] Runde 1 der Code-Kritik: Im FCM-Chat ist die Nachricht mehrzeilig ("Hallo!\\n\\nWie verdiene ich
        Geld in Food Chain Magnate?"); die Embedding-Eingabe ist "Hallo!\\n\\nWie verdiene ich Geld?" (REQ-SON-3:
        sonst bleibt jedes Zeichen), das Antwortmodell bekommt den Originaltext."""
        q = "Hallo!\n\nWie verdiene ich Geld in Food Chain Magnate?"
        self.chat(*self.START, q)
        self.assertEqual(self.frage_embeds(), [["Hallo!\n\nWie verdiene ich Geld?"]])
        self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith(f"Frage: {q}"))

    def test_req_son_16_sprachmodus_ohne_spiel_sucht_ohne_namen(self):
        """[REQ-SON-16] Sprachmodus ohne regelfrage.spiel: im Freitext waehlt er weiter kein Spiel (REQ-SPF-12 (6));
        steht es ueber STANDARD_SPIEL fest, faellt sein Name aus der Suchanfrage."""
        self.pipe.valves.STANDARD_SPIEL = A
        text = self.chat(self.FRAGE, sprache=True)
        self.assertEqual(self.frage_embeds(), [["Wie verdiene ich Geld?"]])
        self.assertNotIn("Quelle:", text)                          # Sprache: keine Fusszeile

    def test_req_son_5_nichts_uebrig_pipe(self):
        """[REQ-SON-5] Pipe-Test "Spiel: Food Chain Magnate: Food Chain Magnate" (beide markiert): bleibt nach dem
        Entfernen kein Wort, geht der unveraenderte Suchtext an die Suche (nie eine leere Eingabe)."""
        text = self.chat("Spiel: Food Chain Magnate: Food Chain Magnate")
        self.assertEqual(self.frage_embeds(), [["Food Chain Magnate"]])
        self.assertIn("*Quelle: Food Chain Magnate,", text)
        self.assertEqual(len(self.llm_bekam), 1)

    def test_req_son_16_home_assistant_sucht_ohne_namen_antwortet_mit_dem_originaltext(self):
        """[REQ-SON-16] Aufruf mit regelfrage.spiel (Home Assistant), mit und ohne Sprachmodus: gesucht wird ohne den
        Namen, auch wenn die Spracherkennung ihn getrennt oder zusammen schreibt; das Antwortmodell bekommt den
        Text. Der Name eines anderen Spiels bleibt stehen."""
        for frage, spiel, sprache, soll in (
                ("Wie viel Geld bei Brass?", "Brass", False, "Wie viel Geld?"),
                (self.FRAGE, "Food Chain Magnate", True, "Wie verdiene ich Geld?"),
                ("Wie verdiene ich Geld bei Foodchain Magnate?", "Foodchain Magnate", True, "Wie verdiene ich Geld?"),
                ("Wie verdiene ich Geld bei Brass?", "Food Chain Magnate", True, "Wie verdiene ich Geld bei Brass?"),
                ("Wie verdiene ich Geld?", "Food Chain Magnate", True, "Wie verdiene ich Geld?")):
            with self.subTest(frage=frage, spiel=spiel):
                self.post_mock.reset_mock()
                self.chat(frage, spiel=spiel, sprache=sprache)
                self.assertEqual(self.frage_embeds(), [[soll]])
                self.assertTrue(self.llm_bekam[-1]["messages"][-1]["content"].endswith(f"Frage: {frage}"))

    def test_sprachmodus_antwortet_kurz_getippter_chat_wie_bisher(self):
        """Nur mit regelfrage.sprache gilt der Sprachprompt; Quellen und Frage sind auf beiden Wegen dieselben."""
        self.chat(self.FRAGE, spiel="Food Chain Magnate", sprache=True)
        gesprochen = self.llm_bekam[-1]["messages"]
        self.chat(self.FRAGE, spiel="Food Chain Magnate")
        ohne_sprache = self.llm_bekam[-1]["messages"]
        self.chat(self.FRAGE)
        getippt = self.llm_bekam[-1]["messages"]
        self.assertEqual(gesprochen[0], {"role": "system", "content": rag.SPRACH_PROMPT})
        self.assertEqual(ohne_sprache[0], {"role": "system", "content": rag.SYSTEM_PROMPT})
        self.assertEqual(getippt[0], {"role": "system", "content": rag.SYSTEM_PROMPT})
        self.assertEqual(gesprochen[1:], getippt[1:])

    def test_req_son_8_rueckfrage_und_bestaetigung_suchen_nicht(self):
        """[REQ-SON-8] (4) Rueckfragen, Ansage, Bestaetigungen suchen nicht: kein Embedding, kein LLM."""
        self.assertTrue(self.chat("Wie verdiene ich Geld?").startswith(RUECKFRAGE_TEXT))
        self.assertEqual(self.chat("Brass"), "Ok, ab jetzt Brass: Birmingham.")
        self.assertEqual(self.chat("Spiel: Food Chain Magnate"), "Ok, ab jetzt Food Chain Magnate.")
        self.assertEqual(self.embed_aufrufe(), [])
        self.assertEqual(self.llm_bekam, [])

    def test_req_son_10_gleichlauf_pipe_und_eval_gleiche_embedding_eingabe(self):
        """[REQ-SON-10] Pipe und Eval bilden fuer dieselbe Frage und dasselbe Spiel dieselbe Embedding-Eingabe
        (beide ohne den Namen), mit demselben Index und derselben Markierung."""
        self.chat(self.FRAGE)
        pipe_eingabe = self.frage_embeds()
        self.assertEqual(pipe_eingabe, [["Wie verdiene ich Geld?"]])
        gs = {"spiel_id": A, "fragen": [{"id": 1, "frage": self.FRAGE, "typ": "fakt", "erwartet": "Phase 5",
                                         "keywords": ["Phase 5"], "seiten": [11]}]}
        with open(os.path.join(self.data, A, "golden_set.json"), "w", encoding="utf-8") as f:
            json.dump(gs, f)
        self.post_mock.reset_mock()
        import contextlib
        import io
        with mock.patch.multiple(rag, DATA_DIR=self.data, INDEX_PATH=self.index, OLLAMA="http://stub",
                                 CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_MODEL="bge-m3", HYBRID=False, RERANK=False), \
                mock.patch.dict(os.environ, {"DROP_TYPES": "flavor"}), \
                contextlib.redirect_stdout(io.StringIO()):
            rag.cmd_eval_spiele([A])
        self.assertEqual(self.frage_embeds(), pipe_eingabe)


class TestOhneDoppelPipe(PipeIndexBasis):
    def setUp(self):
        super().setUp()
        self.lege_an(AN, FCM + [c(A, AN, 9, 30, "Geld verdient man in Phase 5. Geld Geld.")])
        self.baue()

    def test_valve_wirkt_pro_anfrage_und_schlaegt_die_umgebung(self):
        with mock.patch.dict(os.environ, {"OHNE_DOPPEL": "1"}):
            aus = self.frage("Geld?", spiel="FCM")
            self.pipe.valves.OHNE_DOPPEL = True
            an = self.frage("Geld?", spiel="FCM")
            self.pipe.valves.OHNE_DOPPEL = False
            self.assertEqual(self.frage("Geld?", spiel="FCM"), aus)
        self.assertEqual(self.quellen(0).count("Phase 5."), 2)
        self.assertEqual(self.quellen(1).count("Phase 5."), 1)
        self.assertNotEqual(an, aus)

    def test_altes_rag_py_meldet_sich(self):
        self.frage("Geld?", spiel="FCM")
        self.pipe.valves.OHNE_DOPPEL = True
        with mock.patch.object(self.pipe._rag, "ohne_doppel", create=True):
            del self.pipe._rag.ohne_doppel
            self.assertIn("kennt OHNE_DOPPEL nicht", self.frage("Geld?", spiel="FCM"))


class TestSchnittstelle12(PipeIndexBasis):
    clone_mit = TestDeployment.clone_mit

    def test_req_son_14_schnittstelle_und_suchanfrage_in_der_pruefliste(self):
        """[REQ-SON-14] rag.SCHNITTSTELLE und MIN_SCHNITTSTELLE sind gleich (13: Sprachprompt), suchanfrage steht in
        _RAG_INDEX_WEG."""
        self.assertEqual((rag.SCHNITTSTELLE, op.MIN_SCHNITTSTELLE), (13, 13))
        self.assertIn("suchanfrage", op._RAG_INDEX_WEG)

    def test_req_son_14_rag_mit_schnittstelle_11_ergibt_meldung_statt_typeerror(self):
        """[REQ-SON-14] Gegenstueck zu REQ-SPF-17: ein rag.py mit SCHNITTSTELLE = 11 (Stand vor dieser Spec, hat
        suchanfrage nur mit zwei Argumenten) ergibt die Meldung "passt nicht zu dieser Pipe ... Schnittstelle 11",
        keinen TypeError aus dem Aufruf mit vier Argumenten."""
        self.clone_mit(f"SCHNITTSTELLE = {rag.SCHNITTSTELLE}", "SCHNITTSTELLE = 11")
        for text in (self.frage("Geld", spiel="FCM"), self.frage("Wie verdiene ich Geld in Food Chain Magnate?")):
            self.assertIn("passt nicht zu dieser Pipe", text)
            self.assertIn("Schnittstelle 11", text)
            self.assertNotIn("TypeError", text)
            self.assertNotIn("AttributeError", text)

    def test_rag_ohne_sprachprompt_ergibt_meldung_statt_typeerror(self):
        """Neue Pipe, alter Clone (Schnittstelle 12, baue_nachrichten ohne sprache): klare Meldung."""
        self.clone_mit(f"SCHNITTSTELLE = {rag.SCHNITTSTELLE}", "SCHNITTSTELLE = 12")
        text = self.frage("Geld", spiel="FCM", sprache=True)
        self.assertIn("Schnittstelle 12", text)
        self.assertNotIn("TypeError", text)

    def test_req_son_14_fehlende_suchanfrage_wird_gemeldet(self):
        """[REQ-SON-14] Fehlt suchanfrage im rag.py, meldet die Pipe "fehlt: suchanfrage"."""
        self.clone_mit("def suchanfrage(", "def _weg(")
        text = self.frage("Geld", spiel="FCM")
        self.assertIn("fehlt: suchanfrage", text)
        self.assertNotIn("AttributeError", text)


if __name__ == "__main__":
    unittest.main()
