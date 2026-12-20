#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ergaenzungsdatei je Spiel (Spec .specify/specs/ergaenzungsdatei/spec.md): REQ-ERG-1 bis REQ-ERG-13.

    python test_ergaenzung.py

Spec-Stand: jeder Test einzeln @unittest.skip("devloop: REQ-ERG-<n> ..."), [REQ-ERG-<n>] im Docstring.
implement entfernt NUR das skip.

Testdaten ausschliesslich synthetisch (REQ-ERG-13): Altbestaende "probespiel-alpha", "testbestand-beta",
"zweiter-bestand-7", Mehr-Buecher-Bestand "mehrteil-gamma". Ergaenzungs-Seiten 3, 9, 18, 19, 21-23 --
nie food-chain-magnate, nie Seite 6, keine Inhalte aus dem Daten-Repo.

Embeddings: Themenachsen geld/kette/werbung (test_openwebui_pipe.fake_vektor) ueber eine
requests.post-Attrappe -- dieselbe fuer rag.py und fuer das rag.py, das die Pipe selbst laedt.
Gezaehlt wird, was wirklich an /api/embed geht. LLM: rag.answer-Attrappe bzw. httpx.MockTransport.
Kein Ollama, kein Netz (die CLI-Kindprozesse zeigen auf 127.0.0.1:9 und duerfen es nie erreichen).

Vergleichsmassstab "Anhaenge-Gegenstueck" (Begriffe der Spec): derselbe Bestand (gleiche spiel_id) in
eigenem data/ und eigenem Index, dessen knowledge.jsonl aus Wissensbasis + Ergaenzungs-Eintraegen besteht.
Vergleichsmassstab "vor dieser Spec" (REQ-ERG-6): rag.py / openwebui_pipe.py aus BASIS_COMMIT per git show,
im selben Lauf -- der echte alte Code, keine Nachbildung.

Vom Test erwartete Schnittstellen (alle Namen und Texte aus der Spec):
  data/<spiel_id>/ergaenzung.jsonl                                            (REQ-ERG-1)
  rag.aktualisiere_index -> KonfigFehler; Meldung mit Dateipfad, Zeilennummer, id   (REQ-ERG-2/-3)
      Lesart Zeilennummer: "Zeile <n>" / "Zeilen <a> und <b>" oder "<pfad>:<n>" (nennt_zeile)
      Lesart id: "id <n>" / "id=<n>" / "id: <n>" (nennt_id)
      Mehr-Buecher-Bestand: Meldung sagt "nur ... Altbestaende" (ae oder ä)
  Ausgabe von aktualisiere_index: Zeile "    ergaenzung: <n> Haeppchen" direkt unter der Statuszeile (REQ-ERG-4)
  rag.lade_spiel: Ergaenzungs-Haeppchen = heutiges Dict + "herkunft": "ergaenzung"; Wissensbasis-Haeppchen
      unveraendert, "doc" bei beiden "knowledge"                                (REQ-ERG-4)
  rag.bestand_fingerprint / staende.fingerprint                                (REQ-ERG-5)
  Pipe-Fusszeile: "S. <seite> Ergänzung (<score>)"                              (REQ-ERG-9)
  `rag.py ask`: "Abgerufen:"-Zeile bleibt eine Python-Liste mit einem Tupel je Treffer; das Tupel eines
      Ergaenzungs-Haeppchens enthaelt "Ergänzung", alle anderen sind gleich wie heute    (REQ-ERG-9)
  rag.SCHNITTSTELLE > Stand BASIS_COMMIT, die Pipe lehnt das alte rag.py ab       (REQ-ERG-11)
  messung/lauf.py: "herkunft" in antworten.jsonl parallel zu "abgerufen"        (REQ-ERG-12)
"""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import httpx
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis
import rag  # noqa: E402
import openwebui_pipe as op  # noqa: E402
from messung import lauf as messlauf  # noqa: E402
from test_openwebui_pipe import fake_vektor, sammle, ollama_ndjson  # noqa: E402

# Letzter Stand vor dieser Spec (Spec: "main 78f259b"). Bewusst ein fester Commit: HEAD von main waere
# nach dem Merge schon der neue Code.
BASIS_COMMIT = "78f259bd683a6cea73583be44e8a06b960fffcdc"

SID_A, NAME_A = "probespiel-alpha", "Probespiel Alpha"
SID_B, NAME_B = "testbestand-beta", "Testbestand Beta"
SID_C, NAME_C = "zweiter-bestand-7", "Zweiter Bestand 7"
SID_M, NAME_M = "mehrteil-gamma", "Mehrteil Gamma"
# Seiten, die nur die Ergaenzung kennt (Seite 3 teilen sich Wissensbasis und Ergaenzung)
ERG_SEITEN = {9, 18, 19}
WB_SCHLUESSEL = {"doc", "seite", "text", "spiel_id", "chunk_id"}   # lade_spiel-Dict eines Altbestands heute
FEHLT = object()   # Marker: Feld weglassen


# ---------- Daten ----------
def k(sid, name, i, seite, text, typ="regel"):
    """Eintrag der Wissensbasis (knowledge.jsonl), Format wie heute."""
    return {"id": i, "seite": seite, "typ": typ, "text": text, "spiel": name, "spiel_id": sid}


def e(sid, i, seite, text, **extra):
    """Eintrag der Ergaenzung: Pflichtfelder id, spiel_id, seite, text (REQ-ERG-1)."""
    d = {"id": i, "spiel_id": sid, "seite": seite, "text": text}
    d.update(extra)
    return d


def wissen(sid=SID_A, name=NAME_A):
    """Wissensbasis K. Vektoren (geld, kette, werbung, rest) stehen am Ende jeder Zeile."""
    return [k(sid, name, 1, 3, "Geld gibt es am Markt. Geld."),                 # (2,0,0)
            k(sid, name, 2, 12, "Die Kette wird zuerst gebaut."),               # (0,1,0)
            k(sid, name, 3, 13, "Kette und Geld am Ende."),                     # (1,1,0)
            k(sid, name, 4, 14, "Kette Kette Werbung am Rand."),                # (0,2,1)
            k(sid, name, 5, 15, "Werbung im Laden. Kette und Geld."),           # (1,1,1)
            k(sid, name, 6, 16, "Die Kette endet im Hafen."),                   # (0,1,0)
            k(sid, name, 7, 2, "Werbung Werbung auf dem Deckblatt.", "flavor")]  # (0,0,2)


def ergaenzung(sid=SID_A, name=NAME_A):
    """Ergaenzung E: mit/ohne typ, mit Zusatzfeldern, eine Seite (3) teilt sie mit der Wissensbasis."""
    return [e(sid, 901, 9, "Der Werbung folgt der Turm.", spiel=name, route="vektor"),  # (0,0,1): bester fuer "Werbung"
            e(sid, 902, 9, "Vom Turm fuehrt ein Pfeil zum Hafen."),                    # Restachse
            e(sid, 903, 18, "Werbung Werbung Werbung als Bild.", typ="flavor"),        # (0,0,3)
            e(sid, 904, 19, "Ein Pfeil zeigt vom Hafen zum Markt.", typ="regel"),      # Restachse
            e(sid, 905, 3, "Geld Geld am Pfeil.")]                                     # (2,0,0) wie K Seite 3


def als_jsonl(eintraege):
    return "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in eintraege)


def texte(chunks):
    return [c["text"] for c in chunks]


# ---------- Index direkt lesen (Beobachtung von aussen, nicht ueber den Code unter Test) ----------
def zeilen(index, sid, spalten="pos, seite, typ, text, emb"):
    con = sqlite3.connect(index)
    try:
        return con.execute(f"SELECT {spalten} FROM chunks WHERE spiel_id=? ORDER BY pos", (sid,)).fetchall()
    finally:
        con.close()


def zeilen_hash(index, sid):
    """Hash ueber text, seite, pos, emb der Zeilen eines Bestands (Detektor REQ-ERG-2)."""
    h = hashlib.sha256()
    n = 0
    for text, seite, pos, emb in zeilen(index, sid, "text, seite, pos, emb"):
        h.update(json.dumps([text, seite, pos]).encode())
        h.update(bytes(emb))
        n += 1
    return n, h.hexdigest()


def alle_spalten(index, sid):
    """Alle Spalten ausser der rowid, in pos-Folge -- auch eine kuenftige Herkunfts-Spalte."""
    con = sqlite3.connect(index)
    try:
        namen = [r[1] for r in con.execute("PRAGMA table_info(chunks)") if r[1] != "id"]
        return namen, con.execute(f"SELECT {', '.join(namen)} FROM chunks WHERE spiel_id=? ORDER BY pos",
                                  (sid,)).fetchall()
    finally:
        con.close()


def stand(index, sid):
    con = sqlite3.connect(index)
    try:
        return sorted(con.execute("SELECT konfig, fingerprint, chunks, dim FROM staende WHERE spiel_id=?",
                                  (sid,)).fetchall())
    finally:
        con.close()


def datei_hash(pfad):
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# ---------- Meldungen ----------
def _pfade(pfad):
    return {pfad, os.path.realpath(pfad)}


def nennt_pfad(msg, pfad):
    return any(p in msg for p in _pfade(pfad))


def nennt_zeile(msg, pfad, n):
    """Zeilennummer n: "Zeile 3", "Zeilen 2 und 4", "Zeile: 3" oder "<pfad>:3"."""
    if re.search(rf"\bZeilen?\b[^\n/]{{0,25}}?(?<!\d){n}(?!\d)", msg):
        return True
    return any(f"{p}:{n}" in msg and not re.search(rf"{re.escape(p)}:{n}\d", msg) for p in _pfade(pfad))


def nennt_id(msg, eid):
    return re.search(rf"\bid\b[^\d\n]{{0,4}}{eid}(?!\d)", msg) is not None


# ---------- Netz-Attrappe ----------
class _Antwort:
    def __init__(self, daten):
        self._daten = daten

    def raise_for_status(self):
        pass

    def json(self):
        return self._daten


class Netz:
    """requests.post-Attrappe: Themenachsen-Vektoren, zaehlt jeden eingebetteten Text."""

    def __init__(self):
        self.eingebettet = []

    def __call__(self, url, json=None, timeout=None):
        if url.endswith("/api/embed"):
            self.eingebettet.extend(json["input"])
            return _Antwort({"embeddings": [fake_vektor(t) for t in json["input"]]})
        raise AssertionError(f"unerwarteter Aufruf {url} -- das LLM laeuft hier nur ueber Attrappen")


class Reranker:
    """Reranker-Attrappe: Score = Anzahl der Fragewoerter im Text; merkt sich das Kandidatenfeld."""

    def __init__(self):
        self.paare = []

    def predict(self, paare):
        self.paare.extend(paare)
        out = []
        for frage, text in paare:
            woerter = re.findall(r"\w+", text.lower())
            out.append(float(sum(woerter.count(w) for w in re.findall(r"\w+", frage.lower()))))
        return np.array(out)


def lade_basis_quelle(datei):
    """Datei aus BASIS_COMMIT (git show) als Text."""
    p = subprocess.run(["git", "-C", BASE, "show", f"{BASIS_COMMIT}:{datei}"], capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(f"Basis {BASIS_COMMIT}:{datei} nicht lesbar (Clone ohne Historie?): {p.stderr.strip()}")
    return p.stdout


def lade_basis_modul(datei, name, verz):
    """Modul aus BASIS_COMMIT als eigenes Modul -- der echte alte Ladepfad."""
    pfad = os.path.join(verz, f"{name}.py")
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(lade_basis_quelle(datei))
    spec = importlib.util.spec_from_file_location(name, pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


# ===================================================================================
# Basis
# ===================================================================================
class ErgBasis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "data")
        self.index = os.path.join(self.data, "index.sqlite")
        self.netz = Netz()
        for p in (mock.patch("requests.post", side_effect=self.netz),
                  mock.patch.multiple(rag, DATA_DIR=self.data, INDEX_PATH=self.index, OLLAMA="http://stub",
                                      EMBED_MODEL="bge-m3", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_BATCH=3,
                                      HYBRID=False, RERANK=False, CANDIDATES=20),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        for name in ("DROP_TYPES", "SOURCE", "KNOWLEDGE_JSONL", "GOLDEN_DATEI"):
            os.environ.pop(name, None)

    # ---------- Daten ----------
    def ort(self, data=None, index=None):
        return mock.patch.multiple(rag, DATA_DIR=data or self.data, INDEX_PATH=index or self.index)

    def lege_an(self, sid, name, eintraege, erg=None, data=None):
        with self.ort(data):
            rag.lege_spiel_an(name, spiel_id=sid)
            rag.schreibe_jsonl(rag.knowledge_pfad(sid), eintraege)
        if erg is not None:
            self.schreibe_erg(sid, erg, data)

    def erg_pfad(self, sid=SID_A, data=None):
        return os.path.join(data or self.data, sid, "ergaenzung.jsonl")

    def schreibe_erg(self, sid, eintraege, data=None):
        self.schreibe_erg_roh(sid, als_jsonl(eintraege), data)

    def schreibe_erg_roh(self, sid, text, data=None):
        with open(self.erg_pfad(sid, data), "w", encoding="utf-8") as f:
            f.write(text)

    def golden(self, fragen, sid=SID_A, data=None):
        with open(os.path.join(data or self.data, sid, "golden_set.json"), "w", encoding="utf-8") as f:
            json.dump({"spiel_id": sid, "fragen": fragen}, f, ensure_ascii=False)

    def anderer_ort(self, tag):
        data = os.path.join(self.tmp.name, tag, "data")
        return data, os.path.join(data, "index.sqlite")

    # ---------- Ablauf ----------
    def baue(self, ids=None, data=None, index=None):
        """(ergebnis, Ausgabezeilen, neu eingebettete Texte)."""
        ausgabe = []
        vorher = len(self.netz.eingebettet)
        with self.ort(data, index):
            erg = rag.aktualisiere_index(ids, ausgabe=ausgabe.append)
        return erg, ausgabe, self.netz.eingebettet[vorher:]

    def lade(self, sid=SID_A, drop=frozenset(), index=None):
        con = rag.oeffne_index(index or self.index)
        try:
            return rag.lade_spiel(con, sid, drop)
        finally:
            con.close()

    def suche(self, frage, k, sid=SID_A, index=None):
        con = rag.oeffne_index(index or self.index)
        try:
            return rag.retrieve(frage, k=k, spiel_id=sid, index=con)
        finally:
            con.close()

    def gegenstueck(self, eintraege, erg, sid=SID_A, name=NAME_A, tag="gegen", bauen=True):
        """Anhaenge-Gegenstueck: gleiche spiel_id, knowledge.jsonl = Wissensbasis + Ergaenzungs-Eintraege."""
        data, index = self.anderer_ort(tag)
        self.lege_an(sid, name, list(eintraege) + list(erg), data=data)
        if bauen:
            self.baue(None, data, index)
        return data, index

    def ask(self, frage, sid=SID_A, data=None, index=None):
        """rag.cmd_ask mit Antwort-Attrappe: (stdout, hits beim Antwortmodell)."""
        bekam = []

        def antwort(q, hits, verlauf=None):
            bekam.append(hits)
            return "ANTWORT"
        puffer = io.StringIO()
        with self.ort(data, index), mock.patch.object(rag, "answer", antwort), contextlib.redirect_stdout(puffer):
            rag.cmd_ask(frage, sid)
        return puffer.getvalue(), (bekam[0] if bekam else None)


# ===================================================================================
# A. Datei und Pruefung
# ===================================================================================
T_801 = "Ein Pfeil fuehrt vom Turm zum Hafen."
T_802 = "Vom Hafen geht es zurueck zum Markt."


class TestDateiformat(ErgBasis):
    @unittest.skip("devloop: REQ-ERG-1 Ergaenzungsdatei wird gelesen")
    def test_req_erg_1_gueltige_ergaenzung_wird_indexiert(self):
        """[REQ-ERG-1] Zwei gueltige Eintraege (einer mit route/spiel und typ, einer ohne typ) -> "neu", beide im Index."""
        self.lege_an(SID_A, NAME_A, wissen(), [e(SID_A, 801, 21, T_801, spiel=NAME_A, route="vektor", typ="regel"),
                                               e(SID_A, 802, 22, T_802)])
        erg, ausgabe, _ = self.baue([SID_A])
        self.assertEqual(erg[SID_A][0], "neu")
        self.assertTrue(any(z.startswith(f"  {SID_A}: neu (") for z in ausgabe), ausgabe)
        chunks, embs = self.lade()
        self.assertEqual([(c["seite"], c["text"]) for c in chunks if c.get("herkunft") == "ergaenzung"],
                         [(21, T_801), (22, T_802)])
        self.assertEqual(len(chunks), len(rag.indexiere_stuecke(wissen())) + 2)
        self.assertEqual(embs.shape, (len(chunks), 4))
        typ = dict((t, ty) for _, _, ty, t, _ in zeilen(self.index, SID_A))
        self.assertEqual((typ[T_801], typ[T_802]), ("regel", None))

    @unittest.skip("devloop: REQ-ERG-1 Zusatzfelder ohne Wirkung")
    def test_req_erg_1_weitere_felder_ohne_wirkung(self):
        """[REQ-ERG-1] Weitere Felder (spiel, route, beliebige) aendern weder Index-Zeilen noch lade_spiel-Dicts."""
        mit = [e(SID_A, 801, 21, T_801, spiel=NAME_A, route="vektor", quelle="hand", notiz={"x": [1, 2]}),
               e(SID_A, 802, 22, T_802, route="ocr")]
        ohne = [e(SID_A, 801, 21, T_801), e(SID_A, 802, 22, T_802)]
        self.lege_an(SID_A, NAME_A, wissen(), mit)
        self.baue()
        data2, index2 = self.anderer_ort("ohne-zusatz")
        self.lege_an(SID_A, NAME_A, wissen(), ohne, data=data2)
        self.baue(None, data2, index2)
        self.assertEqual(alle_spalten(self.index, SID_A), alle_spalten(index2, SID_A))
        c1, e1 = self.lade()
        c2, e2 = self.lade(index=index2)
        self.assertEqual([{x: v for x, v in c.items() if x != "chunk_id"} for c in c1],
                         [{x: v for x, v in c.items() if x != "chunk_id"} for c in c2])
        self.assertEqual(e1.tobytes(), e2.tobytes())
        self.assertEqual([c["text"] for c in c1 if c.get("herkunft") == "ergaenzung"], [T_801, T_802])
        for c in c1:
            if c["text"] in (T_801, T_802):
                self.assertEqual(set(c), WB_SCHLUESSEL | {"herkunft"}, c)     # kein route/spiel im Haeppchen


class TestPruefung(ErgBasis):
    """REQ-ERG-2: je Fehlerfall eine synthetische Ergaenzung; kaputter Eintrag in Zeile 3, id 4711."""

    def setUp(self):
        super().setUp()
        self.lege_an(SID_A, NAME_A, wissen(), ergaenzung())
        self.lege_an(SID_B, NAME_B, wissen(SID_B, NAME_B))
        self.baue()
        self.vorher = (zeilen_hash(self.index, SID_A), stand(self.index, SID_A))

    @staticmethod
    def gueltig(i, seite=21, text="Ein Pfeil zeigt nach oben."):
        return json.dumps(e(SID_A, i, seite, text), ensure_ascii=False)

    def datei(self, kaputt):
        """Zeilen 1, 2, 4 gueltig, Zeile 3 die uebergebene."""
        return "\n".join([self.gueltig(501), self.gueltig(502), kaputt, self.gueltig(504)]) + "\n"

    def bricht_ab(self, inhalt, zeile=None, eid=None, weitere=()):
        self.schreibe_erg_roh(SID_A, inhalt)
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue([SID_A])
        msg = str(ctx.exception)
        pfad = self.erg_pfad()
        self.assertTrue(nennt_pfad(msg, pfad), f"Pfad fehlt: {msg}")
        for n in ([zeile] if zeile else []) + list(weitere):
            self.assertTrue(nennt_zeile(msg, pfad, n), f"Zeile {n} fehlt: {msg}")
        if eid is not None:
            self.assertTrue(nennt_id(msg, eid), f"id {eid} fehlt: {msg}")
        self.assertEqual((zeilen_hash(self.index, SID_A), stand(self.index, SID_A)), self.vorher,
                         "alter Index-Stand des Bestands wurde veraendert")
        return msg

    def mit(self, **felder):
        d = {"id": 4711, "spiel_id": SID_A, "seite": 21, "text": "Ein Pfeil ohne Ziel."}
        d.update(felder)
        return {x: v for x, v in d.items() if v is not FEHLT}

    @unittest.skip("devloop: REQ-ERG-2 Fall 1 kein JSON-Objekt")
    def test_req_erg_2_fall_1_zeile_kein_json_objekt(self):
        """[REQ-ERG-2] Fall 1: Zeile ist kein JSON-Objekt -> KonfigFehler mit Pfad und Zeile, alter Stand bleibt."""
        for kaputt in ('{"id": 4711, "spiel_id": "probespiel-alpha", "seite": 21, "text": "abgeschnitten"',
                       "[4711, 21]", "4711", '"nur ein Text"', "null"):
            with self.subTest(kaputt=kaputt):
                self.bricht_ab(self.datei(kaputt), zeile=3)

    @unittest.skip("devloop: REQ-ERG-2 Fall 2 spiel_id")
    def test_req_erg_2_fall_2_spiel_id_fehlt_oder_fremd(self):
        """[REQ-ERG-2] Fall 2: spiel_id fehlt oder weicht vom Verzeichnis ab -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in (FEHLT, "anderes-spiel", SID_B, None, ""):
            with self.subTest(spiel_id=wert):
                self.bricht_ab(self.datei(json.dumps(self.mit(spiel_id=wert))), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERG-2 Fall 3 seite")
    def test_req_erg_2_fall_3_seite_ungueltig(self):
        """[REQ-ERG-2] Fall 3: seite fehlt, keine ganze Zahl, < 1 oder Wahrheitswert -> KonfigFehler."""
        for wert in (FEHLT, "21", 21.5, 0, -3, True, None, [21]):
            with self.subTest(seite=wert):
                self.bricht_ab(self.datei(json.dumps(self.mit(seite=wert))), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERG-2 Fall 4 text")
    def test_req_erg_2_fall_4_text_ungueltig(self):
        """[REQ-ERG-2] Fall 4: text fehlt, keine Zeichenkette oder nur Leerraum -> KonfigFehler."""
        for wert in (FEHLT, 17, ["Ein Pfeil"], None, "", "   \t\n  "):
            with self.subTest(text=wert):
                self.bricht_ab(self.datei(json.dumps(self.mit(text=wert))), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERG-2 Fall 5 id")
    def test_req_erg_2_fall_5_id_fehlt_oder_keine_ganze_zahl(self):
        """[REQ-ERG-2] Fall 5: id fehlt oder ist keine ganze Zahl -> KonfigFehler mit Pfad und Zeile."""
        for wert in (FEHLT, "4711", 47.5, None):
            with self.subTest(id=wert):
                self.bricht_ab(self.datei(json.dumps(self.mit(id=wert))), zeile=3)

    @unittest.skip("devloop: REQ-ERG-2 Fall 5 doppelte id")
    def test_req_erg_2_fall_5_doppelte_id_nennt_beide_zeilen(self):
        """[REQ-ERG-2] Fall 5: doppelte id in der Ergaenzung -> KonfigFehler nennt beide Zeilen (2 und 4) und die id."""
        inhalt = "\n".join([self.gueltig(501), self.gueltig(4711, 22, "Erster Pfeil."), self.gueltig(503),
                            self.gueltig(4711, 23, "Zweiter Pfeil.")]) + "\n"
        self.bricht_ab(inhalt, eid=4711, weitere=(2, 4))

    @unittest.skip("devloop: REQ-ERG-2 Gegenprobe Fall 5 (E3)")
    def test_req_erg_2_gegenprobe_id_auch_in_der_wissensbasis(self):
        """[REQ-ERG-2] Gegenprobe Fall 5 (E3): eine id, die auch in der Wissensbasis vorkommt, wird ohne Fehler indexiert."""
        self.assertIn(1, [x["id"] for x in wissen()])
        self.schreibe_erg(SID_A, [e(SID_A, 1, 21, "Gleiche id wie in der Wissensbasis.")])
        erg, _, _ = self.baue([SID_A])
        self.assertEqual(erg[SID_A][0], "neu")
        chunks, _ = self.lade()
        self.assertEqual([(c["seite"], c["text"]) for c in chunks if c.get("herkunft") == "ergaenzung"],
                         [(21, "Gleiche id wie in der Wissensbasis.")])

    @unittest.skip("devloop: REQ-ERG-2 Fall 6 typ")
    def test_req_erg_2_fall_6_typ_nicht_aus_chunk_typen(self):
        """[REQ-ERG-2] Fall 6: typ gesetzt, aber nicht aus rag.CHUNK_TYPEN -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in ("Regel", "diagramm", "", 3):
            self.assertNotIn(wert, rag.CHUNK_TYPEN)
            with self.subTest(typ=wert):
                self.bricht_ab(self.datei(json.dumps(self.mit(typ=wert))), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERG-2 Fall 7 leere Datei")
    def test_req_erg_2_fall_7_datei_ohne_eintrag(self):
        """[REQ-ERG-2] Fall 7: leere Datei oder nur Leerzeilen -> KonfigFehler mit Pfad, alter Stand bleibt."""
        for inhalt in ("", "\n", "\n\n   \n\t\n"):
            with self.subTest(inhalt=inhalt):
                self.bricht_ab(inhalt)

    @unittest.skip("devloop: REQ-ERG-2 --alle laeuft weiter")
    def test_req_erg_2_alle_indexiert_uebrige_weiter(self):
        """[REQ-ERG-2] index --alle: kaputte Ergaenzung -> alter Stand bleibt, der andere Bestand steht danach auf "neu", Ende mit KonfigFehler."""
        self.schreibe_erg_roh(SID_A, self.datei(json.dumps(self.mit(seite=0))))
        neu_b = wissen(SID_B, NAME_B) + [k(SID_B, NAME_B, 8, 17, "Neue Regel zur Kette.")]
        with self.ort():
            rag.schreibe_jsonl(rag.knowledge_pfad(SID_B), neu_b)
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue()
        self.assertTrue(nennt_pfad(str(ctx.exception), self.erg_pfad()), str(ctx.exception))
        self.assertEqual(ctx.exception.ergebnis[SID_A][0], "fehler")
        self.assertEqual(ctx.exception.ergebnis[SID_B], ("neu", len(rag.indexiere_stuecke(neu_b))))
        self.assertEqual((zeilen_hash(self.index, SID_A), stand(self.index, SID_A)), self.vorher)
        self.assertIn("Neue Regel zur Kette.", texte(self.lade(SID_B)[0]))

    @unittest.skip("devloop: REQ-ERG-2 ask antwortet nicht aus altem Stand")
    def test_req_erg_2_ask_bricht_ab_statt_alt_zu_antworten(self):
        """[REQ-ERG-2] `ask --spiel` indexiert zuerst: kaputte Ergaenzung -> KonfigFehler, kein Antwortaufruf, keine Ausgabe."""
        self.schreibe_erg_roh(SID_A, self.datei(json.dumps(self.mit(text="   "))))
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.ask("Wie viel Geld?")
        self.assertTrue(nennt_pfad(str(ctx.exception), self.erg_pfad()))
        self.assertEqual((zeilen_hash(self.index, SID_A), stand(self.index, SID_A)), self.vorher)

        bekam = []
        puffer = io.StringIO()
        with mock.patch.object(rag, "answer", lambda q, h, verlauf=None: bekam.append(h) or "ANTWORT"), \
                contextlib.redirect_stdout(puffer), self.assertRaises(rag.KonfigFehler):
            rag.cmd_ask("Wie viel Geld?", SID_A)
        self.assertEqual(bekam, [])
        self.assertNotIn("Abgerufen", puffer.getvalue())

    @unittest.skip("devloop: REQ-ERG-2 CLI Exit-Code 2")
    def test_req_erg_2_cli_exit_code_2_bei_index_und_ask(self):
        """[REQ-ERG-2] `rag.py index <id>`, `index --alle`, `ask --spiel`: Exit-Code 2, Meldung mit Pfad/Zeile/id, Zeilen unveraendert."""
        self.schreibe_erg_roh(SID_A, self.datei(json.dumps(self.mit(spiel_id=FEHLT))))
        env = dict(os.environ, DATA_DIR=self.data, INDEX_PATH=self.index, OLLAMA_URL="http://127.0.0.1:9",
                   CHUNK_SIZE="400", CHUNK_OVERLAP="150", EMBED_MODEL="bge-m3", PYTHONDONTWRITEBYTECODE="1")
        for name in ("DROP_TYPES", "SOURCE", "KNOWLEDGE_JSONL", "HYBRID", "RERANK", "TOP_K"):
            env.pop(name, None)
        for args in (["index", SID_A], ["index", "--alle"], ["ask", "--spiel", SID_A, "Wie viel Geld?"]):
            with self.subTest(args=args):
                p = subprocess.run([sys.executable, os.path.join(BASE, "rag.py"), *args], cwd=self.tmp.name,
                                   env=env, capture_output=True, text=True, timeout=120)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertTrue(nennt_pfad(p.stderr, self.erg_pfad()), p.stderr)
                self.assertTrue(nennt_zeile(p.stderr, self.erg_pfad(), 3), p.stderr)
                self.assertTrue(nennt_id(p.stderr, 4711), p.stderr)
                self.assertNotIn("Abgerufen", p.stdout)
                self.assertEqual((zeilen_hash(self.index, SID_A), stand(self.index, SID_A)), self.vorher)



def buch(bid, titel, fassung):
    return {"buch_id": bid, "titel": titel, "fassung": fassung, "sprache": "de", "quelle": f"{bid}.pdf",
            "inhaltsart": "regel"}


def buch_eintrag(bid, i, seite, text, sid=SID_M, name=NAME_M):
    return {"id": i, "seite": seite, "typ": "regel", "text": text, "spiel": name, "spiel_id": sid,
            "buch_id": bid, "abschnittspfad": ["Kapitel"]}


class MehrbuchBasis(ErgBasis):
    def lege_mehrbuch_an(self, data=None):
        verz = os.path.join(data or self.data, SID_M)
        os.makedirs(verz, exist_ok=True)
        meta = {"spiel_id": SID_M, "name": NAME_M, "aliase": [], "sprache": "de", "quelle_pdf": None,
                "buecher": [buch("nord", "Buch Nord", "alpha"), buch("sued", "Buch Sued", "beta")]}
        with open(os.path.join(verz, "spiel.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        for bid, eintraege in (("nord", [buch_eintrag("nord", 1, 4, "Geld im Norden."),
                                         buch_eintrag("nord", 2, 5, "Die Kette im Norden.")]),
                               ("sued", [buch_eintrag("sued", 1, 7, "Werbung im Sueden. Geld.")])):
            pfad = os.path.join(verz, "buecher", bid, "knowledge.jsonl")
            os.makedirs(os.path.dirname(pfad), exist_ok=True)
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(als_jsonl(eintraege))


class TestMehrbuch(MehrbuchBasis):
    @unittest.skip("devloop: REQ-ERG-3 Mehr-Buecher-Bestand lehnt Ergaenzung ab")
    def test_req_erg_3_mehrbuch_mit_ergaenzung_bricht_ab(self):
        """[REQ-ERG-3] Zwei-Buecher-Bestand mit gueltiger Ergaenzung -> KonfigFehler "nur Altbestaende" mit Pfad; alter Stand und --alle wie REQ-ERG-2; ohne Datei wie heute."""
        self.lege_mehrbuch_an()
        self.lege_an(SID_B, NAME_B, wissen(SID_B, NAME_B))
        erg, _, _ = self.baue()
        self.assertEqual(erg[SID_M][0], "neu")
        vorher = (zeilen_hash(self.index, SID_M), stand(self.index, SID_M))
        self.schreibe_erg(SID_M, [e(SID_M, 901, 4, "Ein Pfeil zeigt vom Nordbuch ins Suedbuch.")])
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue([SID_M])
        msg = str(ctx.exception)
        self.assertTrue(nennt_pfad(msg, self.erg_pfad(SID_M)), msg)
        self.assertRegex(msg, r"nur\b[^\n]{0,40}Altbest(?:ä|ae)nd")
        self.assertEqual((zeilen_hash(self.index, SID_M), stand(self.index, SID_M)), vorher)
        # --alle: der andere Bestand laeuft weiter, Ende mit KonfigFehler
        neu_b = wissen(SID_B, NAME_B) + [k(SID_B, NAME_B, 8, 17, "Neue Regel zur Kette.")]
        with self.ort():
            rag.schreibe_jsonl(rag.knowledge_pfad(SID_B), neu_b)
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue()
        self.assertTrue(nennt_pfad(str(ctx.exception), self.erg_pfad(SID_M)), str(ctx.exception))
        self.assertEqual(ctx.exception.ergebnis[SID_M][0], "fehler")
        self.assertEqual(ctx.exception.ergebnis[SID_B][0], "neu")
        self.assertEqual((zeilen_hash(self.index, SID_M), stand(self.index, SID_M)), vorher)
        # ohne die Datei laeuft derselbe Bestand wie heute: aktuell, nichts eingebettet
        os.remove(self.erg_pfad(SID_M))
        erg, ausgabe, eingebettet = self.baue([SID_M])
        self.assertEqual(erg[SID_M][0], "aktuell")
        self.assertEqual(eingebettet, [])
        self.assertEqual((zeilen_hash(self.index, SID_M), stand(self.index, SID_M)), vorher)


# ===================================================================================
# B. Indexierung
# ===================================================================================
class TestAufnahme(ErgBasis):
    @unittest.skip("devloop: REQ-ERG-4 Reihenfolge und Herkunft")
    def test_req_erg_4_hinter_der_wissensbasis_wie_anhaenge_gegenstueck(self):
        """[REQ-ERG-4] (a) K+E gegen Anhaenge-Gegenstueck: gleiche (seite, text), bitgleiche Vektoren, gleiche typ-Spalte; |K| ohne herkunft, Rest "ergaenzung"."""
        K, E = wissen(), ergaenzung()
        self.lege_an(SID_A, NAME_A, K, E)
        erg, _, _ = self.baue()
        self.assertEqual(erg[SID_A][0], "neu")
        _, index_y = self.gegenstueck(K, E)
        data_z, index_z = self.anderer_ort("ohne")
        self.lege_an(SID_A, NAME_A, K, data=data_z)
        self.baue(None, data_z, index_z)

        cx, ex = self.lade()
        cy, ey = self.lade(index=index_y)
        nk, ne = len(rag.indexiere_stuecke(K)), len(rag.indexiere_stuecke(E))
        self.assertEqual(len(cx), nk + ne)
        self.assertEqual([(c["seite"], c["text"]) for c in cx], [(c["seite"], c["text"]) for c in cy])
        self.assertEqual(ex.tobytes(), ey.tobytes())
        self.assertEqual(zeilen(self.index, SID_A, "typ"), zeilen(index_y, SID_A, "typ"))
        for c in cx[:nk]:
            self.assertEqual(set(c), WB_SCHLUESSEL, c)                  # gleiches Dict wie heute
        for c in cx[nk:]:
            self.assertEqual(c.get("herkunft"), "ergaenzung", c)
            self.assertEqual(set(c), WB_SCHLUESSEL | {"herkunft"}, c)
        self.assertEqual({c["doc"] for c in cx}, {"knowledge"})
        # Ergaenzung in Dateireihenfolge hinter der Wissensbasis, geschnitten wie sie
        self.assertEqual([(c["seite"], c["text"]) for c in cx[nk:]],
                         [(s, t) for s, _, t in rag.indexiere_stuecke(E)])
        # Wissensbasis-Haeppchen wie ohne Ergaenzung (Position, Seite, typ, Text, Vektor)
        self.assertEqual(zeilen(self.index, SID_A)[:nk], zeilen(index_z, SID_A))
        self.assertEqual([p for p, *_ in zeilen(self.index, SID_A)], list(range(nk + ne)))

    @unittest.skip("devloop: REQ-ERG-4 Herkunft aus der Indexzeile")
    def test_req_erg_4_herkunft_kommt_aus_der_zeile(self):
        """[REQ-ERG-4] (b) Nach dem Indexbau Ergaenzung loeschen, lade_spiel direkt -> die Haeppchen tragen weiter herkunft."""
        K, E = wissen(), ergaenzung()
        self.lege_an(SID_A, NAME_A, K, E)
        self.baue()
        os.remove(self.erg_pfad())
        chunks, _ = self.lade()
        nk = len(rag.indexiere_stuecke(K))
        self.assertEqual([c.get("herkunft") for c in chunks],
                         [None] * nk + ["ergaenzung"] * len(rag.indexiere_stuecke(E)))

    @unittest.skip("devloop: REQ-ERG-4 Teilung ab Schrittweite")
    def test_req_erg_4_teilung_ab_schrittweite(self):
        """[REQ-ERG-4] (c) 400/150: 250 Zeichen -> 1 Haeppchen, 251 -> 2, 520 -> 3, je mit seiner Seite; Zahl = len(zerteile(text))."""
        self.assertEqual((rag.CHUNK_SIZE, rag.CHUNK_OVERLAP), (400, 150))
        satz = "Ein Pfeil fuehrt vom Turm zum Hafen. "
        t250, t251, t520 = (satz * 20)[:250], (satz * 20)[:251], (satz * 20)[:520]
        self.assertEqual([len(rag.zerteile(t)) for t in (t250, t251, t520)], [1, 2, 3])
        self.lege_an(SID_A, NAME_A, wissen(), [e(SID_A, 1, 21, t250), e(SID_A, 2, 22, t251), e(SID_A, 3, 23, t520)])
        _, ausgabe, _ = self.baue([SID_A])
        chunks, _ = self.lade()
        erg = [(c["seite"], c["text"]) for c in chunks if c.get("herkunft") == "ergaenzung"]
        erwartet = [(s, stueck) for s, t in ((21, t250), (22, t251), (23, t520)) for stueck in rag.zerteile(t)]
        self.assertEqual(erg, erwartet)
        self.assertEqual([s for s, _ in erg], [21, 22, 22, 23, 23, 23])
        self.assertIn("    ergaenzung: 6 Haeppchen", ausgabe)

    @unittest.skip("devloop: REQ-ERG-4 Index-Ausgabe")
    def test_req_erg_4_indexausgabe_nennt_ergaenzungs_haeppchen(self):
        """[REQ-ERG-4] (d) Unter der Statuszeile eines Bestands mit Ergaenzung "    ergaenzung: <n> Haeppchen"; ohne Ergaenzung unveraendert."""
        K, E = wissen(), ergaenzung()
        KB = wissen(SID_B, NAME_B)
        self.lege_an(SID_A, NAME_A, K, E)
        self.lege_an(SID_B, NAME_B, KB)
        _, ausgabe, _ = self.baue()
        i = next(i for i, z in enumerate(ausgabe) if z.startswith(f"  {SID_A}: neu ("))
        n = sum(len(rag.zerteile(x["text"])) for x in E)
        self.assertEqual(ausgabe[i + 1], f"    ergaenzung: {n} Haeppchen")
        self.assertEqual([z for z in ausgabe if "ergaenzung" in z], [f"    ergaenzung: {n} Haeppchen"])
        self.assertEqual([z for z in ausgabe if SID_B in z], [f"  {SID_B}: neu ({len(rag.indexiere_stuecke(KB))} Chunks)"])
        j = ausgabe.index(f"  {SID_B}: neu ({len(rag.indexiere_stuecke(KB))} Chunks)")
        self.assertFalse(j + 1 < len(ausgabe) and ausgabe[j + 1].startswith("    "), ausgabe)


class TestFingerprint(ErgBasis):
    @unittest.skip("devloop: REQ-ERG-5 ohne Ergaenzung bitgleich")
    def test_req_erg_5_ohne_ergaenzung_wie_bisher(self):
        """[REQ-ERG-5] Ohne Ergaenzung: bestand_fingerprint == fingerprint(knowledge.jsonl, konfig) == staende.fingerprint; zweiter Lauf bettet nichts ein."""
        self.lege_an(SID_A, NAME_A, wissen())
        self.baue()
        konfig = rag.index_konfig()
        fp = rag.fingerprint(rag.knowledge_pfad(SID_A), konfig)
        self.assertEqual(rag.bestand_fingerprint(SID_A), fp)
        self.assertEqual(stand(self.index, SID_A)[0][1], fp)
        erg, _, eingebettet = self.baue()
        self.assertEqual((erg[SID_A][0], eingebettet), ("aktuell", []))

    @unittest.skip("devloop: REQ-ERG-5 Fingerprint mit Ergaenzung")
    def test_req_erg_5_mit_ergaenzung_zweiter_lauf_aktuell(self):
        """[REQ-ERG-5] Mit Ergaenzung: Fingerprint haengt von ihr ab, steht in staende; zweiter Lauf "aktuell", 0 Texte eingebettet."""
        self.lege_an(SID_A, NAME_A, wissen(), ergaenzung())
        erg, _, eingebettet = self.baue()
        self.assertEqual(erg[SID_A][0], "neu")
        self.assertEqual(len(eingebettet), len(rag.indexiere_stuecke(wissen() + ergaenzung())))
        fp = rag.bestand_fingerprint(SID_A)
        self.assertNotEqual(fp, rag.fingerprint(rag.knowledge_pfad(SID_A), rag.index_konfig()))
        self.assertEqual(stand(self.index, SID_A)[0][1], fp)
        erg, _, eingebettet = self.baue()
        self.assertEqual((erg[SID_A][0], eingebettet), ("aktuell", []))

    @unittest.skip("devloop: REQ-ERG-5 Byte-Aenderung")
    def test_req_erg_5_byte_aenderung_hinter_dem_ersten_kib(self):
        """[REQ-ERG-5] Ein Byte in der Ergaenzung hinter dem ersten KiB, gleiche Groesse, alte mtime -> "neu", neuer Text im Index."""
        lang = [e(SID_A, 100 + i, 30 + i, f"Pfeil Nummer {i} fuehrt vom Turm zum Hafen und weiter. " * 3)
                for i in range(8)]
        lang.append(e(SID_A, 199, 40, "Der letzte Pfeil zeigt nach ZIEL-A."))
        self.lege_an(SID_A, NAME_A, wissen(), lang)
        self.baue()
        fp_vorher = rag.bestand_fingerprint(SID_A)
        pfad = self.erg_pfad()
        st = os.stat(pfad)
        with open(pfad, "rb") as f:
            roh = f.read()
        self.assertGreater(roh.index(b"ZIEL-A"), 1024)
        neu = roh.replace(b"ZIEL-A", b"ZIEL-B")
        self.assertEqual(len(neu), len(roh))
        with open(pfad, "wb") as f:
            f.write(neu)
        os.utime(pfad, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertNotEqual(rag.bestand_fingerprint(SID_A), fp_vorher)
        erg, _, eingebettet = self.baue([SID_A])
        self.assertEqual(erg[SID_A][0], "neu")
        self.assertGreater(len(eingebettet), 0)
        self.assertIn("Der letzte Pfeil zeigt nach ZIEL-B.", texte(self.lade()[0]))
        self.assertNotIn("Der letzte Pfeil zeigt nach ZIEL-A.", texte(self.lade()[0]))

    @unittest.skip("devloop: REQ-ERG-5 Aenderung der Wissensbasis")
    def test_req_erg_5_aenderung_der_wissensbasis_mit_ergaenzung(self):
        """[REQ-ERG-5] Mit Ergaenzung aendert auch eine Byte-Aenderung der Wissensbasis den Stand -> "neu"."""
        self.lege_an(SID_A, NAME_A, wissen(), ergaenzung())
        self.baue()
        fp = rag.bestand_fingerprint(SID_A)
        with self.ort():
            rag.schreibe_jsonl(rag.knowledge_pfad(SID_A),
                               [dict(x, text=x["text"].replace("Markt", "Mark!")) for x in wissen()])
        self.assertNotEqual(rag.bestand_fingerprint(SID_A), fp)
        erg, _, eingebettet = self.baue([SID_A])
        self.assertEqual(erg[SID_A][0], "neu")
        self.assertGreater(len(eingebettet), 0)
        self.assertIn("Geld Geld am Pfeil.", texte(self.lade()[0]))      # Ergaenzung bleibt dabei

    @unittest.skip("devloop: REQ-ERG-5 Hinzufuegen")
    def test_req_erg_5_ergaenzung_hinzufuegen(self):
        """[REQ-ERG-5] Ergaenzung hinzufuegen -> "neu", ihre Haeppchen sind im Index."""
        self.lege_an(SID_A, NAME_A, wissen())
        self.baue()
        fp = rag.bestand_fingerprint(SID_A)
        self.schreibe_erg(SID_A, ergaenzung())
        self.assertNotEqual(rag.bestand_fingerprint(SID_A), fp)
        erg, _, _ = self.baue()
        self.assertEqual(erg[SID_A][0], "neu")
        self.assertIn("Geld Geld am Pfeil.", texte(self.lade()[0]))

    @unittest.skip("devloop: REQ-ERG-5 Entfernen")
    def test_req_erg_5_entfernen_gleich_frischbau_ohne_ergaenzung(self):
        """[REQ-ERG-5] Ergaenzung entfernen -> "neu"; danach Zeilen und Stand gleich einem frisch gebauten Bestand ohne Ergaenzung."""
        self.lege_an(SID_A, NAME_A, wissen(), ergaenzung())
        self.baue()
        os.remove(self.erg_pfad())
        erg, _, _ = self.baue()
        self.assertEqual(erg[SID_A][0], "neu")
        _, frisch = self.anderer_ort("frisch")
        self.baue(None, self.data, frisch)                          # dieselben Daten, eigener Index
        self.assertEqual(alle_spalten(self.index, SID_A), alle_spalten(frisch, SID_A))
        self.assertEqual(stand(self.index, SID_A), stand(frisch, SID_A))
        self.assertEqual(rag.bestand_fingerprint(SID_A), rag.fingerprint(rag.knowledge_pfad(SID_A), rag.index_konfig()))
        c1, _ = self.lade()
        c2, _ = self.lade(index=frisch)
        self.assertEqual([{x: v for x, v in c.items() if x != "chunk_id"} for c in c1],
                         [{x: v for x, v in c.items() if x != "chunk_id"} for c in c2])
        self.assertTrue(all("herkunft" not in c for c in c1))

    @unittest.skip("devloop: REQ-ERG-5 Dateigrenze im Fingerprint")
    def test_req_erg_5_verschieben_ueber_die_dateigrenze(self):
        """[REQ-ERG-5] Letzte Zeile der Wissensbasis an den Anfang der Ergaenzung -> anderer Fingerprint, "neu", Haeppchen wechselt die Herkunft."""
        zk = [json.dumps(x, ensure_ascii=False) + "\n" for x in wissen()]
        ze = [json.dumps(x, ensure_ascii=False) + "\n" for x in ergaenzung()]
        k1, e1 = "".join(zk), "".join(ze)
        k2, e2 = "".join(zk[:-1]), zk[-1] + "".join(ze)
        self.assertEqual(k1 + e1, k2 + e2)                    # Verkettung beider Staende ist byte-gleich
        self.lege_an(SID_A, NAME_A, wissen())
        wissen_pfad = os.path.join(self.data, SID_A, "knowledge.jsonl")
        for pfad, text in ((wissen_pfad, k1), (self.erg_pfad(), e1)):
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(text)
        self.baue()
        fp1 = rag.bestand_fingerprint(SID_A)
        for pfad, text in ((wissen_pfad, k2), (self.erg_pfad(), e2)):
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(text)
        self.assertNotEqual(rag.bestand_fingerprint(SID_A), fp1)
        erg, _, _ = self.baue()
        self.assertEqual(erg[SID_A][0], "neu")
        verschoben = wissen()[-1]["text"]
        herkunft = {c["text"]: c.get("herkunft") for c in self.lade()[0]}
        self.assertEqual(herkunft.get(verschoben), "ergaenzung")


class TestRueckwaerts(MehrbuchBasis):
    """REQ-ERG-6: ohne Ergaenzung alles wie vor der Spec -- gemessen gegen den Code aus BASIS_COMMIT."""

    SPALTEN_VORHER = ("pos, seite, typ, text, emb, buch_id, fassung, sprache, abschnittspfad, inhaltsart, "
                      "seite_pdf, seiten, buch_pos")

    def alt(self):
        verz = os.path.join(self.tmp.name, "basis")
        os.makedirs(verz, exist_ok=True)
        modul = lade_basis_modul("rag.py", "rag_vor_ergaenzung", verz)
        p = mock.patch.multiple(modul, DATA_DIR=self.data, OLLAMA="http://stub", EMBED_MODEL="bge-m3",
                                CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_BATCH=3, HYBRID=False, RERANK=False,
                                CANDIDATES=20)
        p.start()
        self.addCleanup(p.stop)
        return modul

    def bestaende(self):
        self.lege_an(SID_A, NAME_A, wissen())
        self.lege_an(SID_B, NAME_B, wissen(SID_B, NAME_B))
        self.lege_mehrbuch_an()
        self.golden([{"id": 1, "frage": "Wie viel Geld?", "typ": "fakt", "erwartet": "Markt", "keywords": ["Markt"],
                      "seiten": [3]},
                     {"id": 2, "frage": "Wann die Kette?", "typ": "fakt", "erwartet": "zuerst", "keywords": ["zuerst"],
                      "seiten": [12]}])

    @unittest.skip("devloop: REQ-ERG-6 ohne Ergaenzung wie vor der Spec")
    def test_req_erg_6_ohne_ergaenzung_gleich_dem_code_vor_der_spec(self):
        """[REQ-ERG-6] Ohne Ergaenzung (Alt- und Mehr-Buecher-Bestand): Index-Inhalt, Fingerprint, Retrieval, Prompt, Entscheid-Texte, Pipe-Fusszeile, ask- und eval-Ausgabe gleich BASIS_COMMIT."""
        self.bestaende()
        alt = self.alt()
        _, index_alt = self.anderer_ort("alt")
        aus_alt = []
        with mock.patch.object(alt, "INDEX_PATH", index_alt):
            alt.aktualisiere_index(None, ausgabe=aus_alt.append)
        _, aus_neu, _ = self.baue()
        self.assertEqual(aus_neu, aus_alt)
        op_alt = lade_basis_modul("openwebui_pipe.py", "pipe_vor_ergaenzung", os.path.join(self.tmp.name, "basis"))
        con_neu, con_alt = rag.oeffne_index(self.index), alt.oeffne_index(index_alt)
        self.addCleanup(con_neu.close)
        self.addCleanup(con_alt.close)
        for sid in (SID_A, SID_B, SID_M):
            with self.subTest(sid=sid):
                self.assertEqual(zeilen(self.index, sid, self.SPALTEN_VORHER), zeilen(index_alt, sid, self.SPALTEN_VORHER))
                self.assertEqual(stand(self.index, sid), stand(index_alt, sid))
                self.assertEqual(rag.bestand_fingerprint(sid), alt.bestand_fingerprint(sid))
                cn, en = rag.lade_spiel(con_neu, sid)
                ca, ea = alt.lade_spiel(con_alt, sid)
                self.assertEqual([set(c) for c in cn], [set(c) for c in ca])
                self.assertEqual([{x: v for x, v in c.items() if x != "chunk_id"} for c in cn],
                                 [{x: v for x, v in c.items() if x != "chunk_id"} for c in ca])
                self.assertEqual(en.tobytes(), ea.tobytes())
        for sid, name in ((SID_A, NAME_A), (SID_M, NAME_M)):
            for hybrid in (False, True):
                for drop in ("", "flavor"):
                    for frage in ("Geld", "Kette", "Werbung"):
                        with self.subTest(sid=sid, hybrid=hybrid, drop=drop, frage=frage), \
                                mock.patch.object(rag, "HYBRID", hybrid), mock.patch.object(alt, "HYBRID", hybrid), \
                                mock.patch.dict(os.environ, {"DROP_TYPES": drop}):
                            hn = rag.retrieve(frage, k=3, spiel_id=sid, index=con_neu)
                            ha = alt.retrieve(frage, k=3, spiel_id=sid, index=con_alt)
                            self.assertEqual([(h["seite"], h["text"], s) for h, s in hn],
                                             [(h["seite"], h["text"], s) for h, s in ha])
                            self.assertEqual(rag.baue_nachrichten(frage, hn), alt.baue_nachrichten(frage, ha))
                            for sprache in (False, True):
                                self.assertEqual(rag.entscheid_text_nichts(hn, sprache), alt.entscheid_text_nichts(ha, sprache))
                                self.assertEqual(rag.entscheid_hinweis(hn, sprache), alt.entscheid_hinweis(ha, sprache))
                            fn = [(dict(h, fundstelle=rag.fundstelle(h)) if "buch_id" in h else h, s) for h, s in hn]
                            fa = [(dict(h, fundstelle=alt.fundstelle(h)) if "buch_id" in h else h, s) for h, s in ha]
                            self.assertEqual(op.fundstellen_spiel(fn, name), op_alt.fundstellen_spiel(fa, name))
        # ask und eval: gleiche Ausgabe
        for sid in (SID_A, SID_M):
            with self.subTest(ask=sid):
                neu, _ = self.ask("Wie viel Geld?", sid)
                puffer = io.StringIO()
                with mock.patch.object(alt, "answer", lambda q, h, verlauf=None: "ANTWORT"), \
                        mock.patch.object(alt, "INDEX_PATH", index_alt), contextlib.redirect_stdout(puffer):
                    alt.cmd_ask("Wie viel Geld?", sid)
                self.assertEqual(neu, puffer.getvalue())
        p_neu, p_alt = io.StringIO(), io.StringIO()
        with mock.patch.object(rag, "answer", lambda q, h, verlauf=None: "Am Markt."), contextlib.redirect_stdout(p_neu):
            s_neu = rag.cmd_eval_spiel(SID_A)
        with mock.patch.object(alt, "answer", lambda q, h, verlauf=None: "Am Markt."), \
                mock.patch.object(alt, "INDEX_PATH", index_alt), contextlib.redirect_stdout(p_alt):
            s_alt = alt.cmd_eval_spiel(SID_A)
        self.assertEqual((p_neu.getvalue(), s_neu), (p_alt.getvalue(), s_alt))

    @unittest.skip("devloop: REQ-ERG-6 Migration eines alten Index")
    def test_req_erg_6_migration_index_vom_stand_vor_der_spec(self):
        """[REQ-ERG-6] Index von BASIS_COMMIT: read-only lesbar ohne herkunft; danach `index --alle` "aktuell", 0 Einbettungen, gleiche Abfrageergebnisse."""
        self.bestaende()
        alt = self.alt()
        with mock.patch.object(alt, "INDEX_PATH", self.index):
            alt.aktualisiere_index(None, ausgabe=lambda *_: None)
        con = alt.oeffne_index(self.index)
        vorher = {sid: alt.lade_spiel(con, sid) for sid in (SID_A, SID_B, SID_M)}
        suche_vorher = {(sid, f): [(h["seite"], h["text"], s) for h, s in alt.retrieve(f, k=3, spiel_id=sid, index=con)]
                        for sid in (SID_A, SID_M) for f in ("Geld", "Kette", "Werbung")}
        con.close()
        zeilen_vorher = {sid: zeilen(self.index, sid, self.SPALTEN_VORHER) for sid in (SID_A, SID_B, SID_M)}
        # 1. read-only (Pipe-Mount) mit dem neuen Code, noch vor jeder Migration
        os.chmod(self.index, 0o444)
        try:
            for sid, (chunks, embs) in vorher.items():
                with self.subTest(read_only=sid):
                    neu, neu_embs = self.lade(sid)
                    self.assertEqual(neu, chunks)                          # gleiche Dicts, kein Feld herkunft
                    self.assertTrue(all("herkunft" not in c for c in neu))
                    self.assertEqual(neu_embs.tobytes(), embs.tobytes())
        finally:
            os.chmod(self.index, 0o644)
        # 2. index --alle mit dem neuen Code: nichts neu eingebettet
        erg, _, eingebettet = self.baue()
        self.assertEqual({sid: v[0] for sid, v in erg.items()}, {SID_A: "aktuell", SID_B: "aktuell", SID_M: "aktuell"})
        self.assertEqual(eingebettet, [])
        for sid in (SID_A, SID_B, SID_M):
            self.assertEqual(zeilen(self.index, sid, self.SPALTEN_VORHER), zeilen_vorher[sid])
            self.assertEqual(self.lade(sid)[0], vorher[sid][0])
        for (sid, f), erwartet in suche_vorher.items():
            with self.subTest(sid=sid, frage=f):
                self.assertEqual([(h["seite"], h["text"], s) for h, s in self.suche(f, 3, sid)], erwartet)

    @unittest.skip("devloop: REQ-ERG-6 Referenzdateien unveraendert")
    def test_req_erg_6_referenzdateien_unveraendert(self):
        """[REQ-ERG-6] regression_referenz.json, pipe_referenz.json, pipe_verlauf_referenz.json byte-gleich zu BASIS_COMMIT."""
        for datei in ("regression_referenz.json", "pipe_referenz.json", "pipe_verlauf_referenz.json"):
            with self.subTest(datei=datei):
                with open(os.path.join(BASE, datei), encoding="utf-8") as f:
                    self.assertEqual(f.read(), lade_basis_quelle(datei))


class TestNurLesen(ErgBasis):
    @unittest.skip("devloop: REQ-ERG-7 nur lesen")
    def test_req_erg_7_symlink_wird_nur_gelesen(self):
        """[REQ-ERG-7] Ergaenzung als Symlink: nach index, ask, eval Ziel unveraendert (Hash, mtime), keine neue Datei; gelesen wird durch ihn."""
        self.lege_an(SID_A, NAME_A, wissen())
        self.lege_an(SID_B, NAME_B, wissen(SID_B, NAME_B))
        extern = os.path.join(self.tmp.name, "extern")
        os.makedirs(extern)
        ziel = os.path.join(extern, "ergaenzung-quelle.jsonl")
        with open(ziel, "w", encoding="utf-8") as f:
            f.write(als_jsonl(ergaenzung()))
        os.symlink(ziel, self.erg_pfad())
        frage = [{"id": 1, "frage": "Werbung?", "typ": "fakt", "erwartet": "Turm", "keywords": ["Turm"], "seiten": [9]}]
        self.golden(frage, SID_A)
        self.golden([dict(frage[0], seiten=[14])], SID_B)
        st = os.stat(ziel)
        vorher = (datei_hash(ziel), st.st_mtime_ns, st.st_size)
        verz = {p: sorted(os.listdir(p)) for p in (extern, os.path.join(self.data, SID_A), os.path.join(self.data, SID_B))}

        self.baue()
        for sid in (SID_A, SID_B):
            self.ask("Werbung?", sid)
            with mock.patch.object(rag, "answer", lambda q, h, verlauf=None: "Am Turm."), \
                    contextlib.redirect_stdout(io.StringIO()):
                rag.cmd_eval_spiel(sid)

        st = os.stat(ziel)
        self.assertEqual((datei_hash(ziel), st.st_mtime_ns, st.st_size), vorher)
        self.assertEqual({p: sorted(os.listdir(p)) for p in verz}, verz)
        self.assertTrue(os.path.islink(self.erg_pfad()))
        self.assertEqual(os.readlink(self.erg_pfad()), ziel)
        self.assertFalse(os.path.lexists(self.erg_pfad(SID_B)))           # kein Skript legt eine an
        # gelesen wurde durch den Symlink
        herkunft = {c["text"]: c.get("herkunft") for c in self.lade()[0]}
        self.assertEqual(herkunft.get("Der Werbung folgt der Turm."), "ergaenzung")


# ===================================================================================
# C. Retrieval, Antwort und Fundstelle
# ===================================================================================
class TestGleichbehandlung(ErgBasis):
    @unittest.skip("devloop: REQ-ERG-8 Retrieval und Prompt wie Anhaenge-Gegenstueck")
    def test_req_erg_8_retrieval_und_prompt_wie_anhaenge_gegenstueck(self):
        """[REQ-ERG-8] Vektor, HYBRID=1, HYBRID=1 RERANK=1: Top-k gleich in text, seite, Reihenfolge, Score; Nachrichten byte-gleich, ohne Kennzeichnung."""
        K, E = wissen(), ergaenzung()
        self.lege_an(SID_A, NAME_A, K, E)
        self.baue()
        _, index_y = self.gegenstueck(K, E)
        e_texte = {t for _, _, t in rag.indexiere_stuecke(E)}
        reranker = Reranker()
        for hybrid, rerank in ((False, False), (True, False), (True, True)):
            for drop in ("", "flavor"):
                for frage, mit_e in (("Werbung", True), ("Kette", False)):
                    with self.subTest(hybrid=hybrid, rerank=rerank, drop=drop, frage=frage), \
                            mock.patch.multiple(rag, HYBRID=hybrid, RERANK=rerank, get_reranker=lambda: reranker), \
                            mock.patch.dict(os.environ, {"DROP_TYPES": drop}):
                        hy = self.suche(frage, 3, index=index_y)
                        # Vorbedingung am Gegenstueck: Ergaenzungs-Haeppchen unter den Top-k oder keines
                        self.assertEqual(any(h["text"] in e_texte for h, _ in hy), mit_e, hy)
                        if mit_e and not hybrid:
                            self.assertIn(hy[0][0]["text"], e_texte)          # bester Treffer = Ergaenzung
                        hx = self.suche(frage, 3)
                        self.assertEqual([(h["text"], h["seite"], s) for h, s in hx],
                                         [(h["text"], h["seite"], s) for h, s in hy])
                        nx = rag.baue_nachrichten(frage, hx)
                        self.assertEqual(json.dumps(nx, ensure_ascii=False),
                                         json.dumps(rag.baue_nachrichten(frage, hy), ensure_ascii=False))
                        self.assertNotRegex(json.dumps(nx, ensure_ascii=False), r"(?i)erg(?:ä|ae|\\u00e4)nzung")
                        for h, _ in hx:
                            if h["text"] in e_texte:            # Quellenkopf wie bei der Wissensbasis
                                self.assertIn(f"[knowledge, Seite {h['seite']}]\n{h['text']}", nx[-1]["content"])

    @unittest.skip("devloop: REQ-ERG-8 DROP_TYPES ueber typ")
    def test_req_erg_8_drop_types_wirkt_ueber_typ(self):
        """[REQ-ERG-8] DROP_TYPES=flavor: Ergaenzungs-Eintrag mit typ "flavor" fehlt in den Kandidaten (auch beim Reranker), "regel" und ohne typ nicht."""
        self.lege_an(SID_A, NAME_A, wissen(), ergaenzung())
        self.baue()
        flavor, regel, ohne_typ = ("Werbung Werbung Werbung als Bild.", "Ein Pfeil zeigt vom Hafen zum Markt.",
                                   "Vom Turm fuehrt ein Pfeil zum Hafen.")
        alle = texte(self.lade()[0])
        ohne = texte(self.lade(drop={"flavor"})[0])
        self.assertTrue({flavor, regel, ohne_typ} <= set(alle), alle)
        self.assertNotIn(flavor, ohne)
        self.assertIn(regel, ohne)
        self.assertIn(ohne_typ, ohne)
        for drop, erwartet in (("", True), ("flavor", False)):
            reranker = Reranker()
            with self.subTest(drop=drop), mock.patch.multiple(rag, HYBRID=True, RERANK=True,
                                                              get_reranker=lambda: reranker), \
                    mock.patch.dict(os.environ, {"DROP_TYPES": drop}):
                self.suche("Werbung", 3)
                kandidaten = {t for _, t in reranker.paare}
                self.assertEqual(flavor in kandidaten, erwartet)
                self.assertIn(regel, kandidaten)
                self.assertIn(ohne_typ, kandidaten)


class TestKennzeichnungCli(ErgBasis):
    @staticmethod
    def abgerufen(ausgabe):
        z = [x for x in ausgabe.splitlines() if x.startswith("Abgerufen:")]
        if len(z) != 1:
            raise AssertionError(f"keine eindeutige Zeile 'Abgerufen:' in {ausgabe!r}")
        return ast.literal_eval(z[0][len("Abgerufen:"):].strip())

    @unittest.skip("devloop: REQ-ERG-9 ask kennzeichnet die Ergaenzung")
    def test_req_erg_9_ask_kennzeichnet_nur_das_ergaenzungs_haeppchen(self):
        """[REQ-ERG-9] `ask --spiel`: Eintrag des Ergaenzungs-Haeppchens enthaelt "Ergänzung" und seine Seite, alle anderen gleich dem Anhaenge-Gegenstueck; Entscheid-Texte unveraendert."""
        K, E = wissen(), ergaenzung()
        self.lege_an(SID_A, NAME_A, K, E)                      # ohne Vorab-Bau: ask indexiert selbst
        data_y, index_y = self.gegenstueck(K, E, bauen=False)
        aus_x, hits_x = self.ask("Wie viel Geld?")
        aus_y, hits_y = self.ask("Wie viel Geld?", data=data_y, index=index_y)
        ist_e = [h.get("herkunft") == "ergaenzung" for h, _ in hits_x]
        self.assertTrue(any(ist_e) and not all(ist_e), hits_x)
        ex, ey = self.abgerufen(aus_x), self.abgerufen(aus_y)
        self.assertEqual(len(ex), len(ey))
        for (h, _), a, b, erg in zip(hits_x, ex, ey, ist_e):
            self.assertNotIn("Ergänzung", str(b))
            if erg:
                self.assertIn("Ergänzung", str(a))
                self.assertRegex(str(a), rf"S\.\s?{h['seite']}(?!\d)")
            else:
                self.assertEqual(a, b)
        self.assertEqual(aus_x.count("Ergänzung"), sum(ist_e))
        self.assertEqual(aus_x.split("\nAbgerufen:")[0], aus_y.split("\nAbgerufen:")[0])
        # Sprachmodus/Entscheidungsschritt: Seitenangaben unveraendert
        for sprache in (False, True):
            self.assertEqual(rag.entscheid_text_nichts(hits_x, sprache), rag.entscheid_text_nichts(hits_y, sprache))
            self.assertEqual(rag.entscheid_hinweis(hits_x, sprache), rag.entscheid_hinweis(hits_y, sprache))
        self.assertEqual(rag.abgerufene_seiten(hits_x), rag.abgerufene_seiten(hits_y))


# ===================================================================================
# Pipe (Index-Weg, read-only wie im Betrieb)
# ===================================================================================
class PipeBasis(ErgBasis):
    def setUp(self):
        super().setUp()
        self.lege_an(SID_A, NAME_A, wissen())
        self.lege_an(SID_B, NAME_B, [k(SID_B, NAME_B, 1, 21, "Geld Geld Geld."),
                                     k(SID_B, NAME_B, 2, 22, "Die Kette im Beta-Spiel.")])
        self.pipe = self.neue_pipe(BASE)
        self.llm_bekam = []

        def handler(req):
            self.llm_bekam.append(json.loads(req.content))
            return httpx.Response(200, text=ollama_ndjson("Ant", "wort"))
        echter_client = httpx.AsyncClient
        p = mock.patch.object(op.httpx, "AsyncClient",
                              lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw))
        p.start()
        self.addCleanup(p.stop)

    def neue_pipe(self, rag_dir, modul=op):
        p = modul.Pipe()
        p.valves = modul.Pipe.Valves(RAG_DIR=rag_dir, INDEX_PATH=self.index, OLLAMA_URL="http://stub", TOP_K=2,
                                     DROP_TYPES="flavor", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_MODEL="bge-m3")
        return p

    def frage(self, text, spiel=NAME_A, verlauf=(), pipe=None, **rf):
        body = {"messages": list(verlauf) + [{"role": "user", "content": text}], "regelfrage": {"spiel": spiel, **rf}}
        return "".join(sammle((pipe or self.pipe).pipe(body)))

    def quellen(self):
        return self.llm_bekam[-1]["messages"][-1]["content"]

    def clone(self, quelltext, tag):
        verz = os.path.join(self.tmp.name, tag)
        os.makedirs(verz, exist_ok=True)
        with open(os.path.join(verz, "rag.py"), "w", encoding="utf-8") as f:
            f.write(quelltext)
        return verz


class TestPipeFusszeile(PipeBasis):
    @unittest.skip("devloop: REQ-ERG-9 Pipe-Fusszeile kennzeichnet die Ergaenzung")
    def test_req_erg_9_fusszeile_kennzeichnet_ergaenzung(self):
        """[REQ-ERG-9] Top-k mit Wissensbasis- und Ergaenzungs-Haeppchen derselben Seite: genau einmal "S. 3 Ergänzung (" und "S. 3 (", "Seite 3" einmal; einzeilig, nicht im Verlauf."""
        self.schreibe_erg(SID_A, ergaenzung())
        self.baue()
        text = self.frage("Geld")
        self.assertTrue(text.startswith("Antwort\n\n---\n*Quelle: Probespiel Alpha, "), text)
        fuss = text[len("Antwort\n\n---\n"):]
        self.assertTrue(fuss.endswith("*") and "\n" not in fuss, fuss)          # einzeilig
        self.assertEqual(fuss.count("S. 3 Ergänzung ("), 1, fuss)
        self.assertEqual(fuss.count("S. 3 ("), 1, fuss)
        self.assertEqual(fuss.count("Seite 3"), 1, fuss)
        self.assertNotIn("Seiten", fuss)
        self.assertEqual(op.ohne_fusszeile(text, index_weg=True), "Antwort")
        # Folgefrage mit diesem Verlauf: kein Text der Fusszeile geht ans LLM
        self.frage("Und die Kette?", verlauf=[{"role": "user", "content": "Geld"}, {"role": "assistant", "content": text}])
        msgs = self.llm_bekam[-1]["messages"]
        self.assertIn({"role": "assistant", "content": "Antwort"}, msgs)
        gesendet = json.dumps(msgs, ensure_ascii=False)
        for stueck in ("Ergänzung", "Abgerufen", "*Quelle: Probespiel"):
            self.assertNotIn(stueck, gesendet)
        # Sprachmodus: keine Fusszeile, unveraendert
        self.assertEqual(self.frage("Geld", sprache=True), "Antwort")


class TestPipeVeraltet(PipeBasis):
    def veraltet(self, text, n_llm):
        self.assertIn("veraltet", text)
        self.assertIn(f"rag.py index {SID_A}", text)
        self.assertEqual(len(self.llm_bekam), n_llm, "das LLM wurde trotz veraltetem Stand gerufen")

    @unittest.skip("devloop: REQ-ERG-10 Ergaenzung hinzugekommen")
    def test_req_erg_10_ergaenzung_hinzugekommen(self):
        """[REQ-ERG-10] Ergaenzung nach dem Index-Lauf hinzugefuegt -> "veraltet" mit Index-Befehl, kein LLM; andere Spiele nutzbar; nach index Fusszeile mit Ergänzung."""
        self.baue()
        text = self.frage("Geld")
        self.assertNotIn("veraltet", text)
        self.assertNotIn("Ergänzung", text)
        self.schreibe_erg(SID_A, ergaenzung())
        self.veraltet(self.frage("Geld"), len(self.llm_bekam))
        self.assertIn("S. 21 ", self.frage("Geld", spiel=NAME_B))
        self.baue()
        text = self.frage("Geld")
        self.assertNotIn("veraltet", text)
        self.assertIn("S. 3 Ergänzung (", text)

    @unittest.skip("devloop: REQ-ERG-10 Ergaenzung geaendert")
    def test_req_erg_10_ergaenzung_geaendert(self):
        """[REQ-ERG-10] Ergaenzung geaendert (Cache schon gefuellt) -> "veraltet", kein LLM; nach index ohne Neustart der neue Text."""
        self.schreibe_erg(SID_A, ergaenzung())
        self.baue()
        self.assertIn("S. 3 Ergänzung (", self.frage("Geld"))
        geaendert = [dict(x, text="Geld Geld am Doppelpfeil.") if x["id"] == 905 else x for x in ergaenzung()]
        self.schreibe_erg(SID_A, geaendert)
        self.veraltet(self.frage("Geld"), len(self.llm_bekam))
        self.assertIn("S. 21 ", self.frage("Geld", spiel=NAME_B))
        self.baue()
        text = self.frage("Geld")
        self.assertIn("S. 3 Ergänzung (", text)
        self.assertIn("Doppelpfeil", self.quellen())

    @unittest.skip("devloop: REQ-ERG-10 Ergaenzung entfernt")
    def test_req_erg_10_ergaenzung_entfernt(self):
        """[REQ-ERG-10] Ergaenzung entfernt -> "veraltet", kein LLM; nach index verschwindet Ergänzung aus der Fusszeile."""
        self.schreibe_erg(SID_A, ergaenzung())
        self.baue()
        self.assertIn("S. 3 Ergänzung (", self.frage("Geld"))
        os.remove(self.erg_pfad())
        self.veraltet(self.frage("Geld"), len(self.llm_bekam))
        self.baue()
        text = self.frage("Geld")
        self.assertNotIn("veraltet", text)
        self.assertNotIn("Ergänzung", text)
        self.assertIn("S. 3 (", text)

    @unittest.skip("devloop: REQ-ERG-10 unveraenderte Ergaenzung")
    def test_req_erg_10_unveraenderte_ergaenzung_normale_antwort(self):
        """[REQ-ERG-10] Bestand mit unveraenderter Ergaenzung -> normale Antwort aus dem Index, kein "veraltet"."""
        self.schreibe_erg(SID_A, ergaenzung())
        self.baue()
        for _ in range(2):                                    # auch beim Cache-Treffer
            text = self.frage("Geld")
            self.assertNotIn("veraltet", text)
            self.assertIn("S. 3 Ergänzung (", text)
            self.assertIn("Geld Geld am Pfeil.", self.quellen())


class TestPipeSchnittstelle(PipeBasis):
    @unittest.skip("devloop: REQ-ERG-11 rag.py ohne Ergaenzungen wird abgelehnt")
    def test_req_erg_11_rag_vor_der_spec_wird_abgelehnt(self):
        """[REQ-ERG-11] Pipe mit rag.py aus BASIS_COMMIT und vorhandener Ergaenzung -> sichtbarer Schnittstellen-Fehler mit Version, kein LLM-Aufruf."""
        self.schreibe_erg(SID_A, ergaenzung())
        self.baue()
        quelle = lade_basis_quelle("rag.py")
        alt_version = int(re.search(r"^SCHNITTSTELLE = (\d+)", quelle, re.M).group(1))
        self.pipe.valves.RAG_DIR = self.clone(quelle, "clone-basis")
        text = self.frage("Geld")
        self.assertIn("passt nicht zu dieser Pipe", text)
        self.assertIn(f"Schnittstelle {alt_version}", text)
        self.assertNotIn("Abgerufen", text)
        self.assertEqual(self.llm_bekam, [])

    @unittest.skip("devloop: REQ-ERG-11 alte Schnittstellennummer")
    def test_req_erg_11_alte_schnittstellennummer_wird_abgelehnt(self):
        """[REQ-ERG-11] Aktuelles rag.py mit der Schnittstellennummer von BASIS_COMMIT -> Schnittstellen-Fehler, kein LLM-Aufruf."""
        alt_version = int(re.search(r"^SCHNITTSTELLE = (\d+)", lade_basis_quelle("rag.py"), re.M).group(1))
        with open(os.path.join(BASE, "rag.py"), encoding="utf-8") as f:
            quelle = f.read()
        jetzt = f"SCHNITTSTELLE = {rag.SCHNITTSTELLE}"
        self.assertEqual(quelle.count(jetzt), 1)
        self.baue()
        self.pipe.valves.RAG_DIR = self.clone(quelle.replace(jetzt, f"SCHNITTSTELLE = {alt_version}"), "clone-alt")
        text = self.frage("Geld")
        self.assertIn("passt nicht zu dieser Pipe", text)
        self.assertIn(f"Schnittstelle {alt_version}", text)
        self.assertEqual(self.llm_bekam, [])


class TestPipeRueckwaerts(PipeBasis):
    @unittest.skip("devloop: REQ-ERG-6 Pipe ohne Ergaenzung wie vor der Spec")
    def test_req_erg_6_pipe_ohne_ergaenzung_wie_vor_der_spec(self):
        """[REQ-ERG-6] Ohne Ergaenzung: Pipe-Antwort (Fusszeile) und LLM-Nachrichten gleich Pipe + rag.py aus BASIS_COMMIT."""
        self.baue()
        p_alt = self.neue_pipe(self.clone(lade_basis_quelle("rag.py"), "clone-basis"),
                               modul=lade_basis_modul("openwebui_pipe.py", "pipe_vor_ergaenzung", self.tmp.name))
        verlauf = [{"role": "user", "content": "Geld"},
                   {"role": "assistant", "content": "Antwort\n\n---\n*Quelle: Probespiel Alpha, Seite 3 -- Abgerufen: S. 3 (0.999)*"}]
        for spiel, frage, extra in ((NAME_A, "Geld", {}), (NAME_A, "Kette", {}), (NAME_A, "Werbung", {}),
                                    (NAME_B, "Geld", {}), (NAME_A, "Geld", {"sprache": True}),
                                    (NAME_A, "Und die Kette?", {"verlauf": verlauf})):
            with self.subTest(spiel=spiel, frage=frage, extra=sorted(extra)):
                self.llm_bekam.clear()
                neu = self.frage(frage, spiel, **extra)
                msgs_neu = list(self.llm_bekam)
                self.llm_bekam.clear()
                alt = self.frage(frage, spiel, pipe=p_alt, **extra)
                self.assertEqual(neu, alt)
                self.assertEqual(msgs_neu, self.llm_bekam)


# ===================================================================================
# D. Messung
# ===================================================================================
class TestMessprotokoll(ErgBasis):
    FRAGEN = [{"id": 1, "frage": "Werbung?", "typ": "fakt", "erwartet": "Turm", "keywords": ["Turm"], "seiten": [9]},
              {"id": 2, "frage": "Kette?", "typ": "fakt", "erwartet": "zuerst", "keywords": ["zuerst"], "seiten": [12]}]

    def messe(self, data, index, tag):
        aus = os.path.join(self.tmp.name, tag)
        stdout = io.StringIO()
        with self.ort(data, index), \
                mock.patch.object(rag, "answer", lambda q, h, *rest: "Der Turm steht oben."), \
                mock.patch.object(messlauf.time, "perf_counter", lambda: 0.0), \
                mock.patch.dict(os.environ, {"DROP_TYPES": "flavor"}), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            messlauf.fuehre_aus(aus, (SID_A,))
        with open(os.path.join(aus, "antworten.jsonl"), encoding="utf-8") as f:
            return f.read().splitlines(), stdout.getvalue()

    @unittest.skip("devloop: REQ-ERG-12 herkunft im Messprotokoll")
    def test_req_erg_12_herkunft_im_messprotokoll(self):
        """[REQ-ERG-12] Messlauf: Zeile mit Ergaenzungs-Treffer hat herkunft parallel zu abgerufen, Zeile ohne ist byte-gleich zum Anhaenge-Gegenstueck; eval zaehlt den Treffer."""
        K, E = wissen(), ergaenzung()
        self.lege_an(SID_A, NAME_A, K, E)
        self.golden(self.FRAGEN)
        data_y, index_y = self.gegenstueck(K, E, bauen=False)
        self.golden(self.FRAGEN, data=data_y)
        zx, ox = self.messe(self.data, self.index, "lauf-x")
        zy, oy = self.messe(data_y, index_y, "lauf-y")
        self.assertEqual((len(zx), len(zy)), (2, 2))
        x1, x2 = (json.loads(z) for z in zx)
        y1, y2 = (json.loads(z) for z in zy)
        # Vorbedingung am Gegenstueck: Frage 1 trifft eine Seite, die nur die Ergaenzung kennt, Frage 2 nicht
        self.assertTrue(set(y1["abgerufen"]) & ERG_SEITEN, y1)
        self.assertFalse(set(y2["abgerufen"]) & ERG_SEITEN, y2)
        self.assertNotIn(3, y1["abgerufen"] + y2["abgerufen"])          # Seite 3 teilen sich beide Herkuenfte
        self.assertEqual(x1.get("herkunft"), ["ergaenzung" if s in ERG_SEITEN else "knowledge" for s in x1["abgerufen"]])
        self.assertEqual({x: v for x, v in x1.items() if x != "herkunft"}, y1)
        self.assertNotIn("herkunft", y1)
        self.assertNotIn("herkunft", x2)
        self.assertEqual(zx[1], zy[1])                                   # byte-gleich
        # Wertung unveraendert: Seite 9 aus der Ergaenzung zaehlt fuer die erwartete Seite 9
        self.assertIn("  getroffen : 2/2", ox)
        self.assertIn("  getroffen : 2/2", oy)


# ===================================================================================
# E. Nicht-funktional
# ===================================================================================
class TestSynthetisch(ErgBasis):
    @unittest.skip("devloop: REQ-ERG-13 kein Sonderfall je spiel_id")
    def test_req_erg_13_zweite_spiel_id_verhaelt_sich_gleich(self):
        """[REQ-ERG-13] Gleicher Inhalt unter einer zweiten beliebigen spiel_id: gleiche Haeppchen, Herkunft, Vektoren, Ausgabe und Treffer."""
        self.lege_an(SID_A, NAME_A, wissen(), ergaenzung())
        self.lege_an(SID_C, NAME_C, wissen(SID_C, NAME_C), ergaenzung(SID_C, NAME_C))
        erg, ausgabe, _ = self.baue()
        self.assertEqual((erg[SID_A][0], erg[SID_C][0]), ("neu", "neu"))
        ca, ea = self.lade(SID_A)
        cc, ec = self.lade(SID_C)
        self.assertIn("ergaenzung", [c.get("herkunft") for c in ca])
        self.assertEqual([(c["seite"], c["text"], c.get("herkunft")) for c in ca],
                         [(c["seite"], c["text"], c.get("herkunft")) for c in cc])
        self.assertEqual(ea.tobytes(), ec.tobytes())
        nach = {sid: ausgabe[next(i for i, z in enumerate(ausgabe) if z.startswith(f"  {sid}: neu (")) + 1]
                for sid in (SID_A, SID_C)}
        self.assertEqual(nach[SID_A], nach[SID_C])
        self.assertTrue(nach[SID_A].startswith("    ergaenzung: "), nach)
        for frage in ("Werbung", "Geld", "Kette"):
            self.assertEqual([(h["seite"], h["text"], s, h.get("herkunft")) for h, s in self.suche(frage, 4, SID_A)],
                             [(h["seite"], h["text"], s, h.get("herkunft")) for h, s in self.suche(frage, 4, SID_C)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
