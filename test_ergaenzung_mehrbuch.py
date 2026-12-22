#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ergaenzungsdatei im Mehr-Buecher-Bestand (Spec .specify/specs/ergaenzung-mehrbuch/spec.md):
REQ-ERGMB-1 bis REQ-ERGMB-16.

    python test_ergaenzung_mehrbuch.py

Spec-Stand: jeder Test einzeln @unittest.skip("devloop: REQ-ERGMB-<n> ..."), [REQ-ERGMB-<n>] im Docstring.
implement entfernt NUR das skip.

Testdaten ausschliesslich synthetisch (REQ-ERGMB-8, -14): Bestand "testwelt" mit den Buechern "alpha-buch",
"beta-buch", "gamma-buch" (Fassungen alpha/beta/gamma), Nachbarbestaende "nachbarwelt" und "altwelt".
Kein Lesen aus einem Daten-Repo, aus ~/Downloads oder aus DATA_DIR-Inhalten ausserhalb des Temp-Verzeichnisses.

Embeddings: Themenachsen feuer/wasser/erde (achsen_vektor) ueber eine requests.post-Attrappe -- dieselbe
fuer rag.py und fuer das rag.py, das die Pipe selbst laedt. Gezaehlt wird, was wirklich an /api/embed geht.
LLM: rag.answer-Attrappe bzw. httpx.MockTransport. Kein Ollama, kein Netz (CLI-Kindprozesse zeigen auf
127.0.0.1:9 und duerfen es nie erreichen).

Vergleichsmassstab "Anhaenge-Gegenstueck" (Begriffe der Spec): derselbe Bestand (gleiche spiel_id, gleiche
Deklaration) in eigenem data/ und eigenem Index, dessen Buchdatei je Buch aus Buch-Eintraegen + den
Eintraegen der Buch-Ergaenzung besteht; keine Buch-Ergaenzung.
Vergleichsmassstab "Stand e1c0672" (REQ-ERGMB-6, -7, -12, -15): rag.py / openwebui_pipe.py aus BASIS_COMMIT
per git show, im selben Lauf -- der echte alte Code, keine Nachbildung.

Vom Test erwartete Schnittstellen (alle Namen und Texte aus der Spec):
  data/<spiel_id>/buecher/<buch_id>/ergaenzung.jsonl                                     (REQ-ERGMB-1)
  rag.aktualisiere_index -> KonfigFehler; Meldung mit Dateipfad, Zeilennummer, id         (REQ-ERGMB-2/-3/-4)
      Lesart Zeilennummer: "Zeile <n>" / "Zeilen <a> und <b>" oder "<pfad>:<n>" (nennt_zeile)
      Lesart id: "id <n>" / "id=<n>" / "id: <n>" (nennt_id)
  Spalte chunks.herkunft = "ergaenzung" fuer Ergaenzungs-Haeppchen (wie Spec 3)           (REQ-ERGMB-5)
  rag.lade_spiel: Ergaenzungs-Haeppchen = Dict eines Buch-Haeppchens + "herkunft": "ergaenzung"
  Ausgabe von aktualisiere_index: unter der Buchzeile "      ergaenzung: <n> Haeppchen"   (REQ-ERGMB-5)
  buch_staende.fingerprint / rag.bestand_fingerprint                                      (REQ-ERGMB-6)
  Pipe-Fusszeile: "<rag.fundstelle(h)> Ergänzung (<score>)"                               (REQ-ERGMB-10)
  `rag.py ask --spiel`: "Abgerufen: " + "; ".join("<fundstelle>[ Ergänzung] (<score>)")  (REQ-ERGMB-10)
  rag.SCHNITTSTELLE > Stand BASIS_COMMIT, die Pipe lehnt das alte rag.py ab                (REQ-ERGMB-12)
  messung/lauf.py: "herkunft" in antworten.jsonl parallel zu "abgerufen"                  (REQ-ERGMB-13)
  test_mutationen.MUTATIONEN: die Mutationen ERG2a..ERG2h der gemeinsamen Pruefung        (REQ-ERGMB-14)
"""
import contextlib
import gc
import hashlib
import importlib.util
import io
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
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
from test_openwebui_pipe import sammle, ollama_ndjson  # noqa: E402

# Letzter Stand vor dieser Spec (Spec: "main e1c0672"). Bewusst ein fester Commit: HEAD von main waere
# nach dem Merge schon der neue Code.
BASIS_COMMIT = "e1c0672ffc1cbfbfcb969711ef159803aeeeba62"

SID, NAME = "testwelt", "Testwelt"
SID2, NAME2 = "nachbarwelt", "Nachbarwelt"        # zweiter Mehr-Buecher-Bestand
SID_ALT, NAME_ALT = "altwelt", "Altwelt"          # Altbestand
A, B, G = "alpha-buch", "beta-buch", "gamma-buch"
TITEL = {A: "Alphabuch", B: "Betabuch", G: "Gammabuch"}
FASSUNG = {A: "alpha", B: "beta", G: "gamma"}
HINWEIS = "Fassung beta -- Werte fuer die massgebliche Fassung umrechnen"
ACHSEN = ("feuer", "wasser", "erde")
FEHLT = object()   # Marker: Feld weglassen
SPALTEN_BASIS = ("pos, seite, typ, text, emb, buch_id, fassung, sprache, abschnittspfad, inhaltsart, "
                 "seite_pdf, seiten, buch_pos, herkunft")
KENNZEICHEN = "Ergänzung"


def achsen_vektor(text):
    """Themenachsen: Anzahl der Achsenwoerter, letzte Komponente 0,1 (bzw. 1,0 ohne Achse).

    Titelvorsaetze, Buchtitel und Kennwoerter enthalten keine Achsenwoerter -- sie veraendern den Vektor nicht."""
    t = text.lower()
    v = [float(t.count(a)) for a in ACHSEN]
    return v + [0.1 if any(v) else 1.0]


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
            return _Antwort({"embeddings": [achsen_vektor(t) for t in json["input"]]})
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


# ---------- Daten ----------
def buch(bid, fassung=None, titel=None, sprache="de", inhaltsart="regel", inhaltsarten=None):
    d = {"buch_id": bid, "titel": titel or TITEL.get(bid, bid), "fassung": fassung or FASSUNG.get(bid, "alpha"),
         "sprache": sprache, "quelle": f"{bid}.pdf", "inhaltsart": inhaltsart}
    if inhaltsarten:
        d["inhaltsarten"] = [{"praefix": list(p), "inhaltsart": a} for p, a in inhaltsarten]
    return d


def eintrag(bid, i, seite, text, pfad=("Kapitel",), sid=SID, name=NAME, typ="regel"):
    """Eintrag einer Buchdatei (Format von Spec 1)."""
    return {"id": i, "seite": seite, "typ": typ, "text": text, "spiel": name, "spiel_id": sid,
            "buch_id": bid, "abschnittspfad": list(pfad)}


def ee(bid, i, seite, text, sid=SID, **extra):
    """Eintrag einer Buch-Ergaenzung: Pflichtfelder id, spiel_id, buch_id, seite, text (REQ-ERGMB-1)."""
    d = {"id": i, "spiel_id": sid, "buch_id": bid, "seite": seite, "text": text}
    d.update(extra)
    return d


def k_alt(sid, name, i, seite, text, typ="regel"):
    """Eintrag einer Altbestand-Wissensbasis (knowledge.jsonl)."""
    return {"id": i, "seite": seite, "typ": typ, "text": text, "spiel": name, "spiel_id": sid}


def e_alt(sid, i, seite, text, **extra):
    """Eintrag einer Bestands-Ergaenzung (Spec 3)."""
    d = {"id": i, "spiel_id": sid, "seite": seite, "text": text}
    d.update(extra)
    return d


def alpha(sid=SID, name=NAME):
    return [eintrag(A, 1, 10, "Wasser Wasser alphazehn", ("Kapitel",), sid, name),
            eintrag(A, 2, 11, "Erde Erde alphaelf", ("Kapitel", "Unterteil"), sid, name),
            eintrag(A, 3, 12, "Wasser Erde alphazwoelf", ("Anhang",), sid, name)]


def beta(sid=SID, name=NAME):
    return [eintrag(B, 1, 12, "Feuer Wasser Wasser betazwoelf", ("Kapitel",), sid, name),
            eintrag(B, 2, 14, "Erde Wasser Wasser betavierzehn", ("Kapitel",), sid, name)]


def erg_beta(sid=SID):
    """Buch-Ergaenzung von beta-buch: einer mit quelle/fassung/abschnittspfad, einer ohne typ/fassung/Pfad."""
    return [ee(B, 901, 12, "Feuer ergzwoelf", sid, quelle="handnotiz", fassung="beta", abschnittspfad=["Nachtrag"]),
            ee(B, 902, 15, "Feuer Erde ergfuenfzehn", sid)]


def erg_alpha(sid=SID):
    return [ee(A, 801, 10, "Feuer Feuer Wasser ergalphazehn", sid, typ="regel")]


def alt_wissen(sid=SID_ALT, name=NAME_ALT):
    return [k_alt(sid, name, 1, 3, "Feuer Feuer Wasser altdrei"),
            k_alt(sid, name, 2, 4, "Wasser Erde altvier"),
            k_alt(sid, name, 3, 5, "Erde Erde altfuenf"),
            k_alt(sid, name, 4, 2, "Feuer Deckblatt altzwei", "flavor")]


def alt_erg(sid=SID_ALT):
    return [e_alt(sid, 901, 7, "Feuer Feuer altergsieben"),
            e_alt(sid, 902, 3, "Wasser altergdrei", typ="regel")]


def als_jsonl(eintraege):
    return "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in eintraege)


def texte(chunks):
    return [c["text"] for c in chunks]


def ohne(d, *schluessel):
    return {x: v for x, v in d.items() if x not in schluessel}


# ---------- Index direkt lesen (Beobachtung von aussen, nicht ueber den Code unter Test) ----------
def zeilen(index, sid, spalten="pos, seite, typ, text, emb", wo="", werte=()):
    con = sqlite3.connect(index)
    try:
        return con.execute(f"SELECT {spalten} FROM chunks WHERE spiel_id=? {wo} ORDER BY pos",
                           (sid,) + tuple(werte)).fetchall()
    finally:
        con.close()


def zeilen_hash(index, sid):
    """Hash ueber text, seite, pos, emb, buch_id der Zeilen eines Bestands (Detektor REQ-ERGMB-2)."""
    h = hashlib.sha256()
    n = 0
    for text, seite, pos, emb, bid in zeilen(index, sid, "text, seite, pos, emb, buch_id"):
        h.update(json.dumps([text, seite, pos, bid]).encode())
        h.update(bytes(emb))
        n += 1
    return n, h.hexdigest()


def alle_spalten(index, sid, wo="", werte=()):
    """Alle Spalten ausser der rowid, in pos-Folge."""
    con = sqlite3.connect(index)
    try:
        namen = [r[1] for r in con.execute("PRAGMA table_info(chunks)") if r[1] != "id"]
        return namen, con.execute(f"SELECT {', '.join(namen)} FROM chunks WHERE spiel_id=? {wo} ORDER BY pos",
                                  (sid,) + tuple(werte)).fetchall()
    finally:
        con.close()


def staende(index, sid):
    con = sqlite3.connect(index)
    try:
        return sorted(con.execute("SELECT konfig, fingerprint, chunks, dim FROM staende WHERE spiel_id=?",
                                  (sid,)).fetchall())
    finally:
        con.close()


def buch_staende(index, sid):
    con = sqlite3.connect(index)
    try:
        return sorted(con.execute("SELECT buch_id, konfig, fingerprint, deklaration, chunks, dim FROM buch_staende "
                                  "WHERE spiel_id=?", (sid,)).fetchall())
    finally:
        con.close()


def buch_fp(index, sid, bid):
    (fp,) = [r[2] for r in buch_staende(index, sid) if r[0] == bid]
    return fp


def herkunft_je_text(index, sid):
    """{text: (buch_id, herkunft, fassung, sprache)} aus der Zeile."""
    return {t: (b, h, f, s) for t, b, h, f, s in zeilen(index, sid, "text, buch_id, herkunft, fassung, sprache")}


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


def ohne_pfade_und_buecher(msg, pfade):
    """Meldung ohne Pfade und buch_ids -- damit "beta" nicht schon aus "beta-buch" kommt."""
    for p in pfade:
        for q in sorted(_pfade(p), key=len, reverse=True):
            msg = msg.replace(q, " ")
    for bid in (A, B, G):
        msg = msg.replace(bid, " ")
    return msg


# ---------- Code vom Stand BASIS_COMMIT ----------
def lade_basis_quelle(datei):
    """Datei aus BASIS_COMMIT (git show) als Text."""
    p = subprocess.run(["git", "-C", BASE, "show", f"{BASIS_COMMIT}:{datei}"], capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(f"Basis {BASIS_COMMIT}:{datei} nicht lesbar (Clone ohne Historie?): {p.stderr.strip()}")
    return p.stdout


def lade_modul_aus_quelle(quelle, name, verz):
    os.makedirs(verz, exist_ok=True)
    pfad = os.path.join(verz, f"{name}.py")
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(quelle)
    spec = importlib.util.spec_from_file_location(name, pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def lade_basis_modul(datei, name, verz):
    """Modul aus BASIS_COMMIT als eigenes Modul -- der echte alte Ladepfad."""
    return lade_modul_aus_quelle(lade_basis_quelle(datei), name, verz)


def basis_schnittstelle():
    return int(re.search(r"^SCHNITTSTELLE = (\d+)", lade_basis_quelle("rag.py"), re.M).group(1))


# ===================================================================================
# Basis
# ===================================================================================
class ErgMbBasis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "data")
        self.index = os.path.join(self.data, "index.sqlite")
        self.netz = Netz()
        for p in (mock.patch("requests.post", side_effect=self.netz),
                  mock.patch.multiple(rag, DATA_DIR=self.data, INDEX_PATH=self.index, OLLAMA="http://stub",
                                      EMBED_MODEL="bge-m3", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_BATCH=64,
                                      HYBRID=False, RERANK=False, CANDIDATES=20),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        for name in ("DROP_TYPES", "SOURCE", "KNOWLEDGE_JSONL", "GOLDEN_DATEI", "GOLDEN_SET"):
            os.environ.pop(name, None)

    # ---------- Orte ----------
    def ort(self, data=None, index=None):
        return mock.patch.multiple(rag, DATA_DIR=data or self.data, INDEX_PATH=index or self.index)

    def anderer_ort(self, tag):
        data = os.path.join(self.tmp.name, tag, "data")
        return data, os.path.join(data, "index.sqlite")

    def verz(self, sid=SID, data=None):
        return os.path.join(data or self.data, sid)

    def buchdatei(self, bid, sid=SID, data=None):
        return os.path.join(self.verz(sid, data), "buecher", bid, "knowledge.jsonl")

    def erg_pfad(self, bid, sid=SID, data=None):
        return os.path.join(self.verz(sid, data), "buecher", bid, "ergaenzung.jsonl")

    def bestands_erg_pfad(self, sid=SID, data=None):
        return os.path.join(self.verz(sid, data), "ergaenzung.jsonl")

    # ---------- Daten ----------
    def bestand(self, buecher, regeln=None, sid=SID, name=NAME, data=None):
        verz = self.verz(sid, data)
        os.makedirs(verz, exist_ok=True)
        meta = {"spiel_id": sid, "name": name, "aliase": [], "sprache": "de", "quelle_pdf": None, "buecher": buecher}
        if regeln is not None:
            meta["fassungsregeln"] = regeln
        with open(os.path.join(verz, "spiel.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        return meta

    def schreibe_buch(self, bid, eintraege, sid=SID, data=None):
        pfad = self.buchdatei(bid, sid, data)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(als_jsonl(eintraege))

    def schreibe_erg(self, bid, eintraege, sid=SID, data=None):
        self.schreibe_erg_roh(bid, als_jsonl(eintraege), sid, data)

    def schreibe_erg_roh(self, bid, text, sid=SID, data=None):
        pfad = self.erg_pfad(bid, sid, data)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)

    def lege_an(self, buecher, inhalte, ergs=None, regeln=None, sid=SID, name=NAME, data=None):
        """Mehr-Buecher-Bestand: Deklaration, Buchdateien, Buch-Ergaenzungen ({buch_id: Eintraege})."""
        self.bestand(buecher, regeln, sid, name, data)
        for bid, eintraege in inhalte.items():
            self.schreibe_buch(bid, eintraege, sid, data)
        for bid, eintraege in (ergs or {}).items():
            self.schreibe_erg(bid, eintraege, sid, data)

    def standard(self, ergs=None, sid=SID, name=NAME, data=None, buecher=None):
        """testwelt mit alpha-buch und beta-buch; ergs Default: nur beta-buch mit Ergaenzung."""
        ergs = {B: erg_beta(sid)} if ergs is None else ergs
        self.lege_an(buecher or [buch(A), buch(B)], {A: alpha(sid, name), B: beta(sid, name)}, ergs,
                     sid=sid, name=name, data=data)

    def gegenstueck(self, buecher, inhalte, ergs, regeln=None, tag="gegen", bauen=True, sid=SID, name=NAME):
        """Anhaenge-Gegenstueck: gleiche Deklaration, Buchdatei = Buch-Eintraege + Ergaenzungs-Eintraege."""
        data, index = self.anderer_ort(tag)
        self.lege_an(buecher, {bid: list(e) + list(ergs.get(bid, [])) for bid, e in inhalte.items()}, None, regeln,
                     sid, name, data)
        if bauen:
            self.baue(None, data, index)
        return data, index

    def lege_alt_an(self, sid, name, eintraege, erg=None, data=None):
        with self.ort(data):
            rag.lege_spiel_an(name, spiel_id=sid)
            rag.schreibe_jsonl(rag.knowledge_pfad(sid), eintraege)
        if erg is not None:
            with open(self.bestands_erg_pfad(sid, data), "w", encoding="utf-8") as f:
                f.write(als_jsonl(erg))

    def golden(self, fragen, sid=SID, data=None):
        with open(os.path.join(self.verz(sid, data), "golden_set.json"), "w", encoding="utf-8") as f:
            json.dump({"spiel_id": sid, "fragen": fragen}, f, ensure_ascii=False)

    # ---------- Ablauf ----------
    def baue(self, ids=None, data=None, index=None):
        """(ergebnis, Ausgabezeilen, neu eingebettete Texte)."""
        ausgabe = []
        vorher = len(self.netz.eingebettet)
        with self.ort(data, index):
            erg = rag.aktualisiere_index(ids, ausgabe=ausgabe.append)
        return erg, ausgabe, self.netz.eingebettet[vorher:]

    def lade(self, sid=SID, drop=frozenset(), index=None):
        con = rag.oeffne_index(index or self.index)
        try:
            return rag.lade_spiel(con, sid, drop)
        finally:
            con.close()

    def suche(self, frage, k, sid=SID, index=None, filter=None):
        con = rag.oeffne_index(index or self.index)
        try:
            kw = {} if filter is None else {"filter": filter}
            return rag.retrieve(frage, k=k, spiel_id=sid, index=con, **kw)
        finally:
            con.close()

    def ask(self, frage, sid=SID, data=None, index=None):
        """rag.cmd_ask mit Antwort-Attrappe: (stdout, hits beim Antwortmodell)."""
        bekam = []

        def antwort(q, hits, verlauf=None):
            bekam.append(hits)
            return "ANTWORT"
        puffer = io.StringIO()
        with self.ort(data, index), mock.patch.object(rag, "answer", antwort), contextlib.redirect_stdout(puffer):
            rag.cmd_ask(frage, sid)
        return puffer.getvalue(), (bekam[0] if bekam else None)

    def cli_umgebung(self):
        env = dict(os.environ, DATA_DIR=self.data, INDEX_PATH=self.index, OLLAMA_URL="http://127.0.0.1:9",
                   CHUNK_SIZE="400", CHUNK_OVERLAP="150", EMBED_MODEL="bge-m3", PYTHONDONTWRITEBYTECODE="1")
        for name in ("DROP_TYPES", "SOURCE", "KNOWLEDGE_JSONL", "HYBRID", "RERANK", "TOP_K"):
            env.pop(name, None)
        return env

    def cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(BASE, "rag.py"), *args], cwd=self.tmp.name,
                              env=self.cli_umgebung(), capture_output=True, text=True, timeout=120)


class PipeBasis(ErgMbBasis):
    """Pipe auf dem Index-Weg (read-only wie im Betrieb), LLM ueber httpx.MockTransport."""

    def setUp(self):
        super().setUp()
        self.llm_bekam = []

        def handler(req):
            self.llm_bekam.append(json.loads(req.content))
            return httpx.Response(200, text=ollama_ndjson("Ant", "wort"))
        echter_client = httpx.AsyncClient
        p = mock.patch.object(op.httpx, "AsyncClient",
                              lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw))
        p.start()
        self.addCleanup(p.stop)

    def neue_pipe(self, rag_dir=BASE, modul=op, top_k=3, drop=""):
        p = modul.Pipe()
        p.valves = modul.Pipe.Valves(RAG_DIR=rag_dir, INDEX_PATH=self.index, OLLAMA_URL="http://stub", TOP_K=top_k,
                                     DROP_TYPES=drop, CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_MODEL="bge-m3")
        return p

    def frage(self, pipe, text, spiel=NAME, verlauf=(), **rf):
        body = {"messages": list(verlauf) + [{"role": "user", "content": text}], "regelfrage": {"spiel": spiel, **rf}}
        return "".join(sammle(pipe.pipe(body)))

    def quellen(self):
        return self.llm_bekam[-1]["messages"][-1]["content"]

    @staticmethod
    def fuss(text):
        assert "\n\n---\n" in text, text
        return text.split("\n\n---\n", 1)[1]

    def clone(self, quelltext, tag):
        verz = os.path.join(self.tmp.name, tag)
        os.makedirs(verz, exist_ok=True)
        with open(os.path.join(verz, "rag.py"), "w", encoding="utf-8") as f:
            f.write(quelltext)
        return verz


# ===================================================================================
# A. Ablage, Pruefung, Uebergang
# ===================================================================================
class TestAblage(ErgMbBasis):
    @unittest.skip("devloop: REQ-ERGMB-1 Buch-Ergaenzung wird unter ihrem Buch indexiert")
    def test_req_ergmb_1_buch_ergaenzung_unter_ihrem_buch(self):
        """[REQ-ERGMB-1] Nur beta-buch hat eine Ergaenzung (mit quelle/fassung/Pfad, ohne typ/fassung/Pfad) -> "neu"; beide Eintraege unter beta-buch, keiner unter alpha-buch."""
        self.standard()
        erg, ausgabe, _ = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertTrue(any(z.startswith(f"  {SID}: neu (") for z in ausgabe), ausgabe)
        e_zeilen = zeilen(self.index, SID, "buch_id, seite, text", "AND herkunft=?", ("ergaenzung",))
        self.assertEqual(e_zeilen, [(B, "12", "Nachtrag\nFeuer ergzwoelf"), (B, "15", "Feuer Erde ergfuenfzehn")])
        self.assertEqual(zeilen(self.index, SID, "text", "AND buch_id=? AND herkunft IS NOT NULL", (A,)), [])
        chunks, _ = self.lade()
        self.assertEqual([(c["buch_id"], c["seite"]) for c in chunks if c.get("herkunft") == "ergaenzung"],
                         [(B, 12), (B, 15)])
        n_buch = len(rag.buch_stuecke(alpha(), buch(A))) + len(rag.buch_stuecke(beta(), buch(B)))
        self.assertEqual(len(chunks), n_buch + 2)

    @unittest.skip("devloop: REQ-ERGMB-1 weitere Felder ohne Wirkung")
    def test_req_ergmb_1_weitere_felder_ohne_wirkung(self):
        """[REQ-ERGMB-1] (E3) quelle, route, spiel und beliebige Zusatzfelder aendern weder Index-Zeilen noch lade_spiel-Dicts."""
        mit = [ee(B, 901, 12, "Feuer ergzwoelf", quelle="handnotiz", route="vektor", spiel=NAME, notiz={"x": [1]}),
               ee(B, 902, 15, "Feuer Erde ergfuenfzehn", quelle="zweite-quelle")]
        ohne_zusatz = [ee(B, 901, 12, "Feuer ergzwoelf"), ee(B, 902, 15, "Feuer Erde ergfuenfzehn")]
        self.standard({B: mit})
        self.baue()
        data2, index2 = self.anderer_ort("ohne-zusatz")
        self.standard({B: ohne_zusatz}, data=data2)
        self.baue(None, data2, index2)
        self.assertEqual(alle_spalten(self.index, SID), alle_spalten(index2, SID))
        c1, e1 = self.lade()
        c2, e2 = self.lade(index=index2)
        self.assertEqual([ohne(c, "chunk_id") for c in c1], [ohne(c, "chunk_id") for c in c2])
        self.assertEqual(e1.tobytes(), e2.tobytes())
        for c in c1:
            self.assertFalse({"quelle", "route", "notiz"} & set(c), c)
        self.assertEqual(sum(c.get("herkunft") == "ergaenzung" for c in c1), 2)

    @unittest.skip("devloop: REQ-ERGMB-1 fehlende Ergaenzung ist kein Fehler")
    def test_req_ergmb_1_ohne_datei_kein_fehler(self):
        """[REQ-ERGMB-1] Ohne Buch-Ergaenzung: "neu", keine Zeile mit herkunft, kein Feld herkunft in lade_spiel."""
        self.standard({})
        erg, _, _ = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertEqual(zeilen(self.index, SID, "text", "AND herkunft IS NOT NULL"), [])
        self.assertTrue(all("herkunft" not in c for c in self.lade()[0]))


class TestPruefung(ErgMbBasis):
    """REQ-ERGMB-2: je Fehlerfall eine synthetische Buch-Ergaenzung von beta-buch; kaputter Eintrag in Zeile 3, id 4711."""

    def setUp(self):
        super().setUp()
        self.standard({A: erg_alpha(), B: erg_beta()})
        self.baue()
        self.vorher = self.stand_jetzt()

    def stand_jetzt(self):
        return zeilen_hash(self.index, SID), buch_staende(self.index, SID), staende(self.index, SID)

    @staticmethod
    def gueltig(i, seite=21, text="Ein Pfeil zeigt nach oben."):
        return json.dumps(ee(B, i, seite, text), ensure_ascii=False)

    def datei(self, kaputt):
        """Zeilen 1, 2, 4 gueltig, Zeile 3 die uebergebene."""
        return "\n".join([self.gueltig(501), self.gueltig(502), kaputt, self.gueltig(504)]) + "\n"

    def mit(self, **felder):
        d = {"id": 4711, "spiel_id": SID, "buch_id": B, "seite": 21, "text": "Ein Pfeil ohne Ziel."}
        d.update(felder)
        return json.dumps({x: v for x, v in d.items() if v is not FEHLT}, ensure_ascii=False)

    def bricht_ab(self, inhalt, zeile=None, eid=None, weitere=()):
        self.schreibe_erg_roh(B, inhalt)
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue([SID])
        msg = str(ctx.exception)
        pfad = self.erg_pfad(B)
        self.assertTrue(nennt_pfad(msg, pfad), f"Pfad fehlt: {msg}")
        for n in ([zeile] if zeile else []) + list(weitere):
            self.assertTrue(nennt_zeile(msg, pfad, n), f"Zeile {n} fehlt: {msg}")
        if eid is not None:
            self.assertTrue(nennt_id(msg, eid), f"id {eid} fehlt: {msg}")
        self.assertEqual(self.stand_jetzt(), self.vorher, "alter Index-Stand des Bestands wurde veraendert")
        return msg

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 1 kein JSON-Objekt")
    def test_req_ergmb_2_fall_1_kein_json_objekt(self):
        """[REQ-ERGMB-2] Fall 1: Zeile ist kein JSON-Objekt -> KonfigFehler mit Pfad und Zeile; Zeilen und buch_staende unveraendert."""
        for kaputt in ('{"id": 4711, "spiel_id": "testwelt", "buch_id": "beta-buch", "seite": 21, "text": "ab',
                       "[4711, 21]", "4711", '"nur ein Text"', "null"):
            with self.subTest(kaputt=kaputt):
                self.bricht_ab(self.datei(kaputt), zeile=3)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 2 spiel_id")
    def test_req_ergmb_2_fall_2_spiel_id_fehlt_oder_fremd(self):
        """[REQ-ERGMB-2] Fall 2: spiel_id fehlt oder weicht vom Bestandsverzeichnis ab -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in (FEHLT, "anderes-spiel", SID2, None, ""):
            with self.subTest(spiel_id=wert):
                self.bricht_ab(self.datei(self.mit(spiel_id=wert)), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 3 seite")
    def test_req_ergmb_2_fall_3_seite_ungueltig(self):
        """[REQ-ERGMB-2] Fall 3: seite fehlt, keine ganze Zahl, < 1 oder Wahrheitswert -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in (FEHLT, "21", 21.5, 0, -3, True, None, [21]):
            with self.subTest(seite=wert):
                self.bricht_ab(self.datei(self.mit(seite=wert)), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 4 text")
    def test_req_ergmb_2_fall_4_text_ungueltig(self):
        """[REQ-ERGMB-2] Fall 4: text fehlt, keine Zeichenkette oder nur Leerraum -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in (FEHLT, 17, ["Ein Pfeil"], None, "", "   \t\n  "):
            with self.subTest(text=wert):
                self.bricht_ab(self.datei(self.mit(text=wert)), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 5 id keine ganze Zahl")
    def test_req_ergmb_2_fall_5_id_fehlt_oder_keine_ganze_zahl(self):
        """[REQ-ERGMB-2] Fall 5: id fehlt oder ist keine ganze Zahl -> KonfigFehler mit Pfad und Zeile."""
        for wert in (FEHLT, "4711", 47.5, None):
            with self.subTest(id=wert):
                self.bricht_ab(self.datei(self.mit(id=wert)), zeile=3)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 5 doppelte id")
    def test_req_ergmb_2_fall_5_doppelte_id_nennt_beide_zeilen(self):
        """[REQ-ERGMB-2] Fall 5: doppelte id innerhalb der Datei -> KonfigFehler nennt beide Zeilen (2 und 4) und die id."""
        inhalt = "\n".join([self.gueltig(501), self.gueltig(4711, 22, "Erster Pfeil."), self.gueltig(503),
                            self.gueltig(4711, 23, "Zweiter Pfeil.")]) + "\n"
        self.bricht_ab(inhalt, eid=4711, weitere=(2, 4))

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 6 typ")
    def test_req_ergmb_2_fall_6_typ_unbekannt(self):
        """[REQ-ERGMB-2] Fall 6: typ gesetzt, aber nicht aus rag.CHUNK_TYPEN -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in ("Regel", "diagramm", "", 3):
            self.assertNotIn(wert, rag.CHUNK_TYPEN)
            with self.subTest(typ=wert):
                self.bricht_ab(self.datei(self.mit(typ=wert)), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 7 leere Datei")
    def test_req_ergmb_2_fall_7_datei_ohne_eintrag(self):
        """[REQ-ERGMB-2] Fall 7: Datei ohne einen einzigen Eintrag (leer oder nur Leerzeilen) -> KonfigFehler mit Pfad."""
        for inhalt in ("", "\n", "\n\n   \n\t\n"):
            with self.subTest(inhalt=inhalt):
                self.bricht_ab(inhalt)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 8 buch_id")
    def test_req_ergmb_2_fall_8_buch_id_fehlt_oder_fremd(self):
        """[REQ-ERGMB-2] Fall 8: buch_id fehlt oder weicht vom Buchverzeichnis ab (auch ein anderes deklariertes Buch) -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in (FEHLT, A, "anderes-buch", None, "", "Beta-Buch", 7):
            with self.subTest(buch_id=wert):
                self.bricht_ab(self.datei(self.mit(buch_id=wert)), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 9 abschnittspfad")
    def test_req_ergmb_2_fall_9_abschnittspfad_ungueltig(self):
        """[REQ-ERGMB-2] Fall 9: abschnittspfad gesetzt, aber keine Liste nicht leerer Zeichenketten -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in ("Nachtrag", [""], ["Nachtrag", ""], [1], ["Nachtrag", None], {"a": 1}, 5):
            with self.subTest(abschnittspfad=wert):
                self.bricht_ab(self.datei(self.mit(abschnittspfad=wert)), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 10 fassung ungleich")
    def test_req_ergmb_2_fall_10_fassung_ungleich(self):
        """[REQ-ERGMB-2] Fall 10: fassung gesetzt und ungleich der deklarierten (exakt; Nicht-Zeichenkette gilt als ungleich) -> KonfigFehler mit Pfad, Zeile, id."""
        for wert in ("alpha", "Beta", "beta ", "gamma", 7, ["beta"]):
            with self.subTest(fassung=wert):
                self.bricht_ab(self.datei(self.mit(fassung=wert)), zeile=3, eid=4711)

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 10 mit Wirkung und Gegenfall")
    def test_req_ergmb_2_fall_10_meldung_wirkung_und_gegenfall(self):
        """[REQ-ERGMB-2] Fall 10 (E2): fassung "alpha" an beta-buch -> Meldung mit Pfad, Zeile, id, "alpha" und "beta"; mit "beta" und ohne fassung -> "neu", beide Haeppchen tragen beta."""
        msg = self.bricht_ab(als_jsonl([ee(B, 4711, 12, "Feuer fassungstext", fassung="alpha")]), zeile=1, eid=4711)
        rest = ohne_pfade_und_buecher(msg, [self.erg_pfad(B)])
        self.assertRegex(rest, r"\balpha\b", msg)
        self.assertRegex(rest, r"\bbeta\b", msg)
        self.schreibe_erg(B, [ee(B, 4711, 12, "Feuer fassungstext", fassung="beta"),
                              ee(B, 4712, 13, "Erde ohnefassung")])
        erg, _, _ = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        h = herkunft_je_text(self.index, SID)
        self.assertEqual(h["Feuer fassungstext"], (B, "ergaenzung", "beta", "de"))
        self.assertEqual(h["Erde ohnefassung"], (B, "ergaenzung", "beta", "de"))

    @unittest.skip("devloop: REQ-ERGMB-2 Fall 10 Buchersatz")
    def test_req_ergmb_2_fall_10_buchersatz(self):
        """[REQ-ERGMB-2] Fall 10: beta-buch auf Fassung delta umgestellt, Eintrag mit fassung "beta" unveraendert -> KonfigFehler (beta und delta); Eintraege ohne fassung gehen mit und tragen delta."""
        self.schreibe_erg(B, [ee(B, 4711, 12, "Feuer fassungstext", fassung="beta"),
                              ee(B, 4712, 13, "Erde ohnefassung")])
        self.baue([SID])
        vorher = self.stand_jetzt()
        self.bestand([buch(A), buch(B, fassung="delta")])
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue([SID])
        msg = str(ctx.exception)
        self.assertTrue(nennt_pfad(msg, self.erg_pfad(B)), msg)
        self.assertTrue(nennt_zeile(msg, self.erg_pfad(B), 1), msg)
        self.assertTrue(nennt_id(msg, 4711), msg)
        rest = ohne_pfade_und_buecher(msg, [self.erg_pfad(B)])
        self.assertRegex(rest, r"\bbeta\b", msg)
        self.assertRegex(rest, r"\bdelta\b", msg)
        self.assertEqual(self.stand_jetzt(), vorher)
        self.schreibe_erg(B, [ee(B, 4712, 13, "Erde ohnefassung")])
        erg, _, _ = self.baue([SID])
        self.assertIn(erg[SID][0], ("neu", "aktualisiert"))
        h = herkunft_je_text(self.index, SID)
        self.assertEqual(h["Erde ohnefassung"], (B, "ergaenzung", "delta", "de"))
        self.assertNotIn("Feuer fassungstext", h)

    @unittest.skip("devloop: REQ-ERGMB-2 index --alle laeuft weiter")
    def test_req_ergmb_2_alle_indexiert_uebrige_weiter(self):
        """[REQ-ERGMB-2] index --alle: kaputte Buch-Ergaenzung -> alter Stand des ganzen Bestands bleibt, der andere Bestand steht danach auf "neu", Ende mit KonfigFehler."""
        self.schreibe_erg_roh(B, self.datei(self.mit(buch_id=FEHLT)))
        self.lege_an([buch(A)], {A: alpha(SID2, NAME2)}, sid=SID2, name=NAME2)
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue()
        self.assertTrue(nennt_pfad(str(ctx.exception), self.erg_pfad(B)), str(ctx.exception))
        self.assertEqual(ctx.exception.ergebnis[SID][0], "fehler")
        self.assertEqual(ctx.exception.ergebnis[SID2][0], "neu")
        self.assertEqual(self.stand_jetzt(), self.vorher)
        self.assertIn("Kapitel\nWasser Wasser alphazehn", texte(self.lade(SID2)[0]))

    @unittest.skip("devloop: REQ-ERGMB-2 gleiche id in zwei Ergaenzungen ist kein Fehler")
    def test_req_ergmb_2_gegenprobe_gleiche_id_in_zwei_buechern(self):
        """[REQ-ERGMB-2] Gegenprobe: dieselbe id in den Ergaenzungen zweier Buecher und eine id, die auch in der Buchdatei steht -> kein Fehler, "neu"."""
        self.schreibe_erg(A, [ee(A, 901, 10, "Wasser gleicheid-alpha")])
        self.schreibe_erg(B, [ee(B, 901, 12, "Feuer gleicheid-beta"), ee(B, 1, 13, "Erde wie-buchdatei")])
        self.assertIn(1, [x["id"] for x in beta()])
        erg, _, _ = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        h = herkunft_je_text(self.index, SID)
        self.assertEqual(h["Wasser gleicheid-alpha"][:2], (A, "ergaenzung"))
        self.assertEqual(h["Feuer gleicheid-beta"][:2], (B, "ergaenzung"))
        self.assertEqual(h["Erde wie-buchdatei"][:2], (B, "ergaenzung"))

    @unittest.skip("devloop: REQ-ERGMB-2 Exit-Code 2 bei index und ask")
    def test_req_ergmb_2_cli_exit_code_2_bei_index_und_ask(self):
        """[REQ-ERGMB-2] `rag.py index <id>`, `index --alle`, `ask --spiel`: Exit-Code 2, Meldung mit Pfad/Zeile/id, keine Antwort, Zeilen unveraendert."""
        self.schreibe_erg_roh(B, self.datei(self.mit(buch_id=FEHLT)))
        for args in (["index", SID], ["index", "--alle"], ["ask", "--spiel", SID, "Feuer"]):
            with self.subTest(args=args):
                p = self.cli(*args)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertTrue(nennt_pfad(p.stderr, self.erg_pfad(B)), p.stderr)
                self.assertTrue(nennt_zeile(p.stderr, self.erg_pfad(B), 3), p.stderr)
                self.assertTrue(nennt_id(p.stderr, 4711), p.stderr)
                self.assertNotIn("Abgerufen", p.stdout)
                self.assertEqual(self.stand_jetzt(), self.vorher)


class TestUndeklariert(ErgMbBasis):
    @unittest.skip("devloop: REQ-ERGMB-3 Ergaenzung ohne deklariertes Buch")
    def test_req_ergmb_3_ergaenzung_in_undeklariertem_verzeichnis(self):
        """[REQ-ERGMB-3] buecher/alt-buch/ergaenzung.jsonl (gueltig, buch_id alt-buch) bei deklarierten alpha-buch/beta-buch -> KonfigFehler mit Pfad und beiden buch_ids; Zeilen unveraendert."""
        self.standard({})
        self.baue()
        vorher = (zeilen_hash(self.index, SID), buch_staende(self.index, SID), staende(self.index, SID))
        self.schreibe_erg("alt-buch", [ee("alt-buch", 1, 12, "Feuer umbenannt"), ee("alt-buch", 2, 13, "Erde zwei")])
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue([SID])
        msg = str(ctx.exception)
        self.assertTrue(nennt_pfad(msg, self.erg_pfad("alt-buch")), msg)
        rest = msg
        for p in _pfade(self.erg_pfad("alt-buch")):
            rest = rest.replace(p, " ")
        self.assertIn(A, rest)
        self.assertIn(B, rest)
        self.assertEqual((zeilen_hash(self.index, SID), buch_staende(self.index, SID), staende(self.index, SID)), vorher)
        # ask --spiel bricht ebenso ab
        with self.assertRaises(rag.KonfigFehler):
            self.ask("Feuer")

    @unittest.skip("devloop: REQ-ERGMB-3 leeres Verzeichnis ohne Datei wie heute")
    def test_req_ergmb_3_leeres_verzeichnis_ohne_datei_wie_heute(self):
        """[REQ-ERGMB-3] Ohne die Datei (das leere Verzeichnis alt-buch bleibt liegen) -> "aktuell", nichts eingebettet, Zeilen unveraendert."""
        self.standard({})
        self.baue()
        vorher = (zeilen_hash(self.index, SID), buch_staende(self.index, SID), staende(self.index, SID))
        self.schreibe_erg("alt-buch", [ee("alt-buch", 1, 12, "Feuer umbenannt")])
        with self.assertRaises(rag.KonfigFehler):
            self.baue([SID])
        os.remove(self.erg_pfad("alt-buch"))
        self.assertTrue(os.path.isdir(os.path.dirname(self.erg_pfad("alt-buch"))))
        erg, _, eingebettet = self.baue([SID])
        self.assertEqual((erg[SID][0], eingebettet), ("aktuell", []))
        self.assertEqual((zeilen_hash(self.index, SID), buch_staende(self.index, SID), staende(self.index, SID)), vorher)


class TestUebergang(ErgMbBasis):
    """REQ-ERGMB-4: Altbestand mit Bestands-Ergaenzung -> Mehr-Buecher-Bestand."""

    def altbestand_mit_ergaenzung(self):
        self.lege_alt_an(SID, NAME, alt_wissen(SID, NAME), alt_erg(SID))
        erg, ausgabe, _ = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertTrue(any(z.strip().startswith("ergaenzung:") for z in ausgabe), ausgabe)
        return zeilen_hash(self.index, SID), staende(self.index, SID)

    def umstellen(self, buecher=(A, B)):
        self.bestand([buch(b) for b in buecher])
        for b in buecher:
            self.schreibe_buch(b, {A: alpha(), B: beta()}[b])

    @unittest.skip("devloop: REQ-ERGMB-4 (a) Meldung beim Uebergang")
    def test_req_ergmb_4_a_bestands_ergaenzung_liegen_gelassen(self):
        """[REQ-ERGMB-4] (a) Umgestellt auf zwei Buecher, Bestands-Ergaenzung liegt -> KonfigFehler mit Pfad, beiden Zielpfaden, "buch_id", "nur ... Altbestaende"; Zeilen unveraendert; ask ebenso."""
        vorher = self.altbestand_mit_ergaenzung()
        self.umstellen()
        for weg in ("index", "ask"):
            with self.subTest(weg=weg):
                with self.assertRaises(rag.KonfigFehler) as ctx:
                    if weg == "index":
                        self.baue([SID])
                    else:
                        self.ask("Feuer")
                msg = str(ctx.exception)
                self.assertTrue(nennt_pfad(msg, self.bestands_erg_pfad()), msg)
                for bid in (A, B):
                    self.assertIn(os.path.join("buecher", bid, "ergaenzung.jsonl"), msg)
                self.assertIn("buch_id", msg)
                self.assertRegex(msg, r"nur\b[^\n]{0,40}Altbest(?:ä|ae)nd")
                self.assertEqual((zeilen_hash(self.index, SID), staende(self.index, SID)), vorher)

    @unittest.skip("devloop: REQ-ERGMB-4 (a) keine automatische Zuordnung bei einem Buch")
    def test_req_ergmb_4_a_ein_buch_keine_automatische_zuordnung(self):
        """[REQ-ERGMB-4] (a) Auch bei genau einem deklarierten Buch -> KonfigFehler mit Zielpfad dieses Buchs; keine Zeile mit herkunft, Zeilen unveraendert."""
        vorher = self.altbestand_mit_ergaenzung()
        self.umstellen((A,))
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue([SID])
        msg = str(ctx.exception)
        self.assertTrue(nennt_pfad(msg, self.bestands_erg_pfad()), msg)
        self.assertIn(os.path.join("buecher", A, "ergaenzung.jsonl"), msg)
        self.assertIn("buch_id", msg)
        self.assertEqual((zeilen_hash(self.index, SID), staende(self.index, SID)), vorher)
        self.assertEqual(zeilen(self.index, SID, "text", "AND buch_id IS NOT NULL"), [])

    @unittest.skip("devloop: REQ-ERGMB-4 (b) verschoben ohne buch_id")
    def test_req_ergmb_4_b_verschoben_ohne_buch_id(self):
        """[REQ-ERGMB-4] (b) Eintraege nach buecher/alpha-buch/ergaenzung.jsonl verschoben, ohne buch_id -> KonfigFehler Fall 8 mit Zeile 1 und deren id; Zeilen unveraendert."""
        vorher = self.altbestand_mit_ergaenzung()
        self.umstellen()
        os.makedirs(os.path.dirname(self.erg_pfad(A)), exist_ok=True)
        os.replace(self.bestands_erg_pfad(), self.erg_pfad(A))
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue([SID])
        msg = str(ctx.exception)
        self.assertTrue(nennt_pfad(msg, self.erg_pfad(A)), msg)
        self.assertTrue(nennt_zeile(msg, self.erg_pfad(A), 1), msg)
        self.assertTrue(nennt_id(msg, alt_erg(SID)[0]["id"]), msg)
        self.assertEqual((zeilen_hash(self.index, SID), staende(self.index, SID)), vorher)

    @unittest.skip("devloop: REQ-ERGMB-4 (c) mit buch_id neu")
    def test_req_ergmb_4_c_mit_buch_id_neu(self):
        """[REQ-ERGMB-4] (c) Verschoben und mit buch_id -> "neu", Ergaenzungs-Haeppchen unter dem gewaehlten Buch."""
        self.altbestand_mit_ergaenzung()
        self.umstellen()
        os.remove(self.bestands_erg_pfad())
        self.schreibe_erg(A, [dict(x, buch_id=A) for x in alt_erg(SID)])
        erg, _, _ = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertEqual(zeilen(self.index, SID, "buch_id, seite, text", "AND herkunft=?", ("ergaenzung",)),
                         [(A, "7", "Feuer Feuer altergsieben"), (A, "3", "Wasser altergdrei")])
        self.assertEqual(zeilen(self.index, SID, "text", "AND buch_id IS NULL"), [])


class TestUebergangPipe(PipeBasis):
    @unittest.skip("devloop: REQ-ERGMB-4 (d) Pipe meldet veraltet bei Bestands-Ergaenzung")
    def test_req_ergmb_4_d_pipe_veraltet_bei_bestands_ergaenzung(self):
        """[REQ-ERGMB-4] (d) Mehr-Buecher-Bestand indexiert, danach Bestands-Ergaenzung abgelegt -> "veraltet" und Index-Befehl, kein LLM; Datei entfernt -> normale Antwort."""
        self.standard({})
        self.baue()
        p = self.neue_pipe()
        text = self.frage(p, "Feuer")
        self.assertNotIn("veraltet", text)
        self.assertEqual(len(self.llm_bekam), 1)
        with open(self.bestands_erg_pfad(), "w", encoding="utf-8") as f:
            f.write(als_jsonl([e_alt(SID, 901, 12, "Feuer liegengelassen")]))
        text = self.frage(p, "Feuer")
        self.assertIn("veraltet", text)
        self.assertIn(f"rag.py index {SID}", text)
        self.assertEqual(len(self.llm_bekam), 1, "aus dem vorhandenen Index geantwortet")
        os.remove(self.bestands_erg_pfad())
        text = self.frage(p, "Feuer")
        self.assertNotIn("veraltet", text)
        self.assertEqual(len(self.llm_bekam), 2)
        self.assertIn(f"{TITEL[B]} ({FASSUNG[B]}), S. 12", text)


# ===================================================================================
# B. Indexierung
# ===================================================================================
class TestAufnahme(ErgMbBasis):
    @unittest.skip("devloop: REQ-ERGMB-5 (a) wie Anhaenge-Gegenstueck")
    def test_req_ergmb_5_a_wie_anhaenge_gegenstueck(self):
        """[REQ-ERGMB-5] (a) Zwei Buecher mit Ergaenzung gegen Anhaenge-Gegenstueck: gleiche Folge (buch_id, fassung, seite, seiten, abschnittspfad, inhaltsart, text), gleiche Dicts, bitgleiche Vektoren; nur Ergaenzungs-Haeppchen mit herkunft."""
        buecher = [buch(A), buch(B, inhaltsarten=[(("Nachtrag",), "welt")])]
        inhalte = {A: alpha(), B: beta()}
        ergs = {A: erg_alpha(), B: erg_beta()}
        self.lege_an(buecher, inhalte, ergs)
        erg, _, _ = self.baue()
        self.assertEqual(erg[SID][0], "neu")
        _, index_y = self.gegenstueck(buecher, inhalte, ergs)
        cx, ex = self.lade()
        cy, ey = self.lade(index=index_y)
        felder = ("buch_id", "fassung", "seite", "seiten", "abschnittspfad", "inhaltsart", "text")
        self.assertEqual([tuple(c[f] for f in felder) for c in cx], [tuple(c[f] for f in felder) for c in cy])
        self.assertEqual(ex.tobytes(), ey.tobytes())
        self.assertEqual([ohne(c, "chunk_id", "herkunft") for c in cx], [ohne(c, "chunk_id") for c in cy])
        self.assertEqual(zeilen(self.index, SID, "typ"), zeilen(index_y, SID, "typ"))
        erg_texte = {t for bid, es in ergs.items() for s in rag.buch_stuecke(es, buecher[[A, B].index(bid)])
                     for t in [s["text"]]}
        for c in cx:
            if c["text"] in erg_texte:
                self.assertEqual(c.get("herkunft"), "ergaenzung", c)
            else:
                self.assertNotIn("herkunft", c)
        self.assertEqual(sum("herkunft" in c for c in cx), 3)
        # Reihenfolge: je Buch erst Buch-, dann Ergaenzungs-Haeppchen; Buecher in Deklarationsfolge
        self.assertEqual([(c["buch_id"], "herkunft" in c) for c in cx],
                         [(A, False)] * 3 + [(A, True)] + [(B, False)] * 2 + [(B, True)] * 2)
        # Titelvorsatz nur mit Pfad, ohne Pfad der Text wie im Eintrag
        self.assertIn("Nachtrag\nFeuer ergzwoelf", texte(cx))
        self.assertIn("Feuer Erde ergfuenfzehn", texte(cx))

    @unittest.skip("devloop: REQ-ERGMB-5 (a) Felder der Zeile")
    def test_req_ergmb_5_a_felder_der_zeile(self):
        """[REQ-ERGMB-5] Ergaenzungs-Zeile: buch_id/fassung/sprache des Buchs, seite des Eintrags, seiten = [seite], seite_pdf leer, typ aus dem Eintrag, herkunft "ergaenzung"."""
        self.lege_an([buch(A), buch(B, sprache="en")], {A: alpha(), B: beta()},
                     {B: erg_beta() + [ee(B, 903, 16, "Erde flavortext", typ="flavor")]})
        self.baue()
        z = zeilen(self.index, SID, "buch_id, fassung, sprache, seite, seiten, seite_pdf, typ, abschnittspfad, text",
                   "AND herkunft=?", ("ergaenzung",))
        self.assertEqual([(r[0], r[1], r[2], json.loads(r[3]), json.loads(r[4]), r[5], r[6], json.loads(r[7]), r[8])
                          for r in z],
                         [(B, "beta", "en", 12, [12], None, None, ["Nachtrag"], "Nachtrag\nFeuer ergzwoelf"),
                          (B, "beta", "en", 15, [15], None, None, [], "Feuer Erde ergfuenfzehn"),
                          (B, "beta", "en", 16, [16], None, "flavor", [], "Erde flavortext")])

    @unittest.skip("devloop: REQ-ERGMB-5 (b) herkunft aus der Zeile")
    def test_req_ergmb_5_b_herkunft_kommt_aus_der_zeile(self):
        """[REQ-ERGMB-5] (b) Nach dem Bau die Ergaenzungsdateien loeschen, lade_spiel direkt -> herkunft bleibt."""
        self.standard({A: erg_alpha(), B: erg_beta()})
        self.baue()
        vorher = [c.get("herkunft") for c in self.lade()[0]]
        os.remove(self.erg_pfad(A))
        os.remove(self.erg_pfad(B))
        chunks, _ = self.lade()
        self.assertEqual([c.get("herkunft") for c in chunks], vorher)
        self.assertEqual(vorher.count("ergaenzung"), 3)

    @unittest.skip("devloop: REQ-ERGMB-5 (c) Teilung ab Schrittweite")
    def test_req_ergmb_5_c_teilung_ab_schrittweite(self):
        """[REQ-ERGMB-5] (c) 400/150: Eintrag mit 250 Zeichen -> 1 Haeppchen, 251 -> 2, je mit seiner Seite."""
        self.assertEqual((rag.CHUNK_SIZE, rag.CHUNK_OVERLAP), (400, 150))
        satz = "Ein Pfeil fuehrt vom Turm zum Hafen. "
        t250, t251 = (satz * 20)[:250], (satz * 20)[:251]
        self.assertEqual([len(rag.zerteile(t)) for t in (t250, t251)], [1, 2])
        self.standard({B: [ee(B, 1, 21, t250), ee(B, 2, 22, t251)]})
        _, ausgabe, _ = self.baue([SID])
        chunks, _ = self.lade()
        e = [(c["seite"], c["seiten"], c["text"]) for c in chunks if c.get("herkunft") == "ergaenzung"]
        self.assertEqual(e, [(21, [21], t250)] + [(22, [22], s) for s in rag.zerteile(t251)])
        self.assertIn("      ergaenzung: 3 Haeppchen", ausgabe)

    @unittest.skip("devloop: REQ-ERGMB-5 (d) Inhaltsart nach Praefix")
    def test_req_ergmb_5_d_inhaltsart_nach_praefix(self):
        """[REQ-ERGMB-5] (d) Praefix ["Nachtrag"] -> welt bei Standard regel: Eintrag mit Pfad ["Nachtrag", "X"] traegt welt, ohne Pfad regel."""
        self.lege_an([buch(A), buch(B, inhaltsarten=[(("Nachtrag",), "welt")])], {A: alpha(), B: beta()},
                     {B: [ee(B, 1, 21, "Feuer mitpfad", abschnittspfad=["Nachtrag", "X"]),
                          ee(B, 2, 22, "Feuer ohnepfad")]})
        self.baue()
        art = {c["text"]: c["inhaltsart"] for c in self.lade()[0] if c.get("herkunft") == "ergaenzung"}
        self.assertEqual(art, {"Nachtrag › X\nFeuer mitpfad": "welt", "Feuer ohnepfad": "regel"})

    @unittest.skip("devloop: REQ-ERGMB-5 (e) Index-Ausgabe neu und aktuell")
    def test_req_ergmb_5_e_index_ausgabe_neu_und_aktuell(self):
        """[REQ-ERGMB-5] (e) Zeile "      ergaenzung: <n> Haeppchen" direkt unter der Buchzeile, im ersten Lauf ("neu") und im zweiten ("aktuell") gleich; Buchzeile zaehlt beides; ohne Ergaenzung keine Zeile."""
        self.standard()
        _, aus1, _ = self.baue()
        n_e = len(zeilen(self.index, SID, "text", "AND buch_id=? AND herkunft=?", (B, "ergaenzung")))
        n_b = len(zeilen(self.index, SID, "text", "AND buch_id=?", (B,)))
        n_a = len(zeilen(self.index, SID, "text", "AND buch_id=?", (A,)))
        self.assertEqual((n_e, n_b), (2, 4))
        for status, aus in (("neu", aus1), ("aktuell", self.baue()[1])):
            with self.subTest(status=status):
                i = aus.index(f"    {B}: {status} ({n_b} Haeppchen)")
                self.assertEqual(aus[i + 1], f"      ergaenzung: {n_e} Haeppchen")
                j = aus.index(f"    {A}: {status} ({n_a} Haeppchen)")
                self.assertFalse(aus[j + 1].startswith("      "), aus)
                self.assertEqual([z for z in aus if "ergaenzung" in z], [f"      ergaenzung: {n_e} Haeppchen"])
                self.assertIn(f"  {SID}: {status} ({n_a + n_b} Chunks)", aus)

    @unittest.skip("devloop: REQ-ERGMB-5 (e) Index-Ausgabe bei aktualisiert")
    def test_req_ergmb_5_e_index_ausgabe_aktualisiert(self):
        """[REQ-ERGMB-5] (e) Nur Deklaration geaendert (Sprache) -> Buch "aktualisiert", Zeile ergaenzung darunter, nichts eingebettet; Ergaenzungs-Zeilen tragen die neue Sprache."""
        self.standard()
        self.baue()
        self.bestand([buch(A), buch(B, sprache="en")])
        _, aus, eingebettet = self.baue()
        self.assertEqual(eingebettet, [])
        i = aus.index(f"    {B}: aktualisiert (4 Haeppchen)")
        self.assertEqual(aus[i + 1], "      ergaenzung: 2 Haeppchen")
        self.assertEqual({r[0] for r in zeilen(self.index, SID, "sprache", "AND herkunft=?", ("ergaenzung",))}, {"en"})

    @unittest.skip("devloop: REQ-ERGMB-5 Wege ueber aktualisiere_index")
    def test_req_ergmb_5_ask_und_eval_indexieren_mit_ergaenzung(self):
        """[REQ-ERGMB-5] ask --spiel und eval indexieren selbst: das Antwortmodell bekommt das Ergaenzungs-Haeppchen mit herkunft."""
        self.standard()
        aus, hits = self.ask("Feuer")
        self.assertEqual(hits[0][0]["text"], "Nachtrag\nFeuer ergzwoelf")
        self.assertEqual(hits[0][0].get("herkunft"), "ergaenzung")
        self.golden([{"id": 1, "frage": "Feuer", "typ": "fakt", "erwartet": "-", "keywords": [],
                      "seiten": [{"buch_id": B, "seite": 12}]}])
        bekam = []
        with mock.patch.object(rag, "answer", lambda q, h, verlauf=None: bekam.append(h) or "x"), \
                contextlib.redirect_stdout(io.StringIO()):
            saetze = rag.cmd_eval_spiel(SID)
        self.assertEqual([s["kategorie"] for s in saetze], [rag.KAT_GETROFFEN])
        self.assertIn("ergaenzung", [h.get("herkunft") for h, _ in bekam[0]])


class TestFingerprint(ErgMbBasis):
    def langes_beta(self):
        lang = [ee(B, 100 + i, 30 + i, f"Pfeil Nummer {i} fuehrt vom Turm zum Hafen und weiter. " * 3)
                for i in range(8)]
        return lang + [ee(B, 199, 40, "Der letzte Pfeil zeigt nach ZIEL-A.")]

    def n_buch(self, bid):
        return len(zeilen(self.index, SID, "text", "AND buch_id=?", (bid,)))

    @unittest.skip("devloop: REQ-ERGMB-6 zweiter Lauf bettet nichts ein")
    def test_req_ergmb_6_zweiter_lauf_aktuell(self):
        """[REQ-ERGMB-6] Mit Buch-Ergaenzung: zweiter Lauf "aktuell", 0 Texte eingebettet."""
        self.standard()
        erg, _, eingebettet = self.baue()
        self.assertEqual(erg[SID][0], "neu")
        self.assertEqual(len(eingebettet), self.n_buch(A) + self.n_buch(B))
        erg, _, eingebettet = self.baue()
        self.assertEqual((erg[SID][0], eingebettet), ("aktuell", []))

    @unittest.skip("devloop: REQ-ERGMB-6 Byte-Aenderung bettet nur dieses Buch ein")
    def test_req_ergmb_6_byte_aenderung_nur_dieses_buch(self):
        """[REQ-ERGMB-6] Ein Byte in der Ergaenzung von beta-buch hinter dem ersten KiB, gleiche Groesse, alte mtime -> genau die Haeppchenzahl von beta-buch eingebettet, kein Text von alpha-buch."""
        self.standard({B: self.langes_beta()})
        self.baue()
        fp_b, fp_a = buch_fp(self.index, SID, B), buch_fp(self.index, SID, A)
        fp_bestand = rag.bestand_fingerprint(SID)
        pfad = self.erg_pfad(B)
        st = os.stat(pfad)
        with open(pfad, "rb") as f:
            roh = f.read()
        self.assertGreater(roh.index(b"ZIEL-A"), 1024)
        neu = roh.replace(b"ZIEL-A", b"ZIEL-B")
        self.assertEqual(len(neu), len(roh))
        with open(pfad, "wb") as f:
            f.write(neu)
        os.utime(pfad, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertNotEqual(rag.bestand_fingerprint(SID), fp_bestand)
        erg, _, eingebettet = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertEqual(len(eingebettet), self.n_buch(B))
        self.assertFalse([t for t in eingebettet if "alpha" in t], eingebettet)
        self.assertIn("Der letzte Pfeil zeigt nach ZIEL-B.", texte(self.lade()[0]))
        self.assertNotIn("Der letzte Pfeil zeigt nach ZIEL-A.", texte(self.lade()[0]))
        self.assertNotEqual(buch_fp(self.index, SID, B), fp_b)
        self.assertEqual(buch_fp(self.index, SID, A), fp_a)

    @unittest.skip("devloop: REQ-ERGMB-6 Hinzufuegen und Entfernen")
    def test_req_ergmb_6_hinzufuegen_und_entfernen_nur_dieses_buch(self):
        """[REQ-ERGMB-6] Ergaenzung hinzufuegen bzw. entfernen -> jeweils nur beta-buch eingebettet; danach Zeilen von beta-buch gleich einem Frischbau, Fingerprints wie ohne Ergaenzung."""
        self.standard({})
        self.baue()
        fp_ohne, bestand_ohne = buch_fp(self.index, SID, B), rag.bestand_fingerprint(SID)
        self.schreibe_erg(B, erg_beta())
        self.assertNotEqual(rag.bestand_fingerprint(SID), bestand_ohne)
        erg, _, eingebettet = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertEqual(len(eingebettet), self.n_buch(B))
        self.assertEqual(self.n_buch(B), 4)
        self.assertFalse([t for t in eingebettet if "alpha" in t], eingebettet)
        self.assertNotEqual(buch_fp(self.index, SID, B), fp_ohne)
        os.remove(self.erg_pfad(B))
        erg, _, eingebettet = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertEqual(len(eingebettet), self.n_buch(B))
        self.assertEqual(self.n_buch(B), 2)
        self.assertFalse([t for t in eingebettet if "alpha" in t], eingebettet)
        self.assertEqual((buch_fp(self.index, SID, B), rag.bestand_fingerprint(SID)), (fp_ohne, bestand_ohne))
        _, frisch = self.anderer_ort("frisch")
        self.baue(None, self.data, frisch)
        self.assertEqual(alle_spalten(self.index, SID, "AND buch_id=?", (B,)),
                         alle_spalten(frisch, SID, "AND buch_id=?", (B,)))
        self.assertEqual(alle_spalten(self.index, SID), alle_spalten(frisch, SID))
        self.assertEqual(buch_staende(self.index, SID), buch_staende(frisch, SID))
        self.assertEqual(staende(self.index, SID), staende(frisch, SID))

    @unittest.skip("devloop: REQ-ERGMB-6 Verschieben ueber die Dateigrenze")
    def test_req_ergmb_6_verschieben_ueber_die_dateigrenze(self):
        """[REQ-ERGMB-6] Letzte Zeile der Buchdatei an den Anfang der Ergaenzung -> anderer Buch-Fingerprint und Bestands-Fingerprint, "neu", Haeppchen wechselt die Herkunft."""
        zb = [json.dumps(x, ensure_ascii=False) + "\n" for x in beta()]
        ze = [json.dumps(x, ensure_ascii=False) + "\n" for x in erg_beta()]
        b1, e1 = "".join(zb), "".join(ze)
        b2, e2 = "".join(zb[:-1]), zb[-1] + "".join(ze)
        self.assertEqual(b1 + e1, b2 + e2)                    # Verkettung beider Staende ist byte-gleich
        self.standard({})
        for pfad, text in ((self.buchdatei(B), b1), (self.erg_pfad(B), e1)):
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(text)
        self.baue()
        fp1, gesamt1 = buch_fp(self.index, SID, B), rag.bestand_fingerprint(SID)
        for pfad, text in ((self.buchdatei(B), b2), (self.erg_pfad(B), e2)):
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(text)
        self.assertNotEqual(rag.bestand_fingerprint(SID), gesamt1)
        erg, _, _ = self.baue()
        self.assertEqual(erg[SID][0], "neu")
        self.assertNotEqual(buch_fp(self.index, SID, B), fp1)
        verschoben = "Kapitel\n" + beta()[-1]["text"]
        self.assertEqual(herkunft_je_text(self.index, SID)[verschoben][:2], (B, "ergaenzung"))

    @unittest.skip("devloop: REQ-ERGMB-6 Aenderung der Buchdatei mit Ergaenzung")
    def test_req_ergmb_6_aenderung_der_buchdatei_mit_ergaenzung(self):
        """[REQ-ERGMB-6] Mit Ergaenzung aendert auch eine Byte-Aenderung der Buchdatei den Stand -> nur beta-buch eingebettet, Ergaenzung bleibt dabei."""
        self.standard()
        self.baue()
        fp = rag.bestand_fingerprint(SID)
        self.schreibe_buch(B, [dict(x, text=x["text"].replace("betazwoelf", "betazwoelf2")) for x in beta()])
        self.assertNotEqual(rag.bestand_fingerprint(SID), fp)
        erg, _, eingebettet = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        self.assertEqual(len(eingebettet), self.n_buch(B))
        self.assertFalse([t for t in eingebettet if "alpha" in t], eingebettet)
        self.assertEqual(herkunft_je_text(self.index, SID)["Nachtrag\nFeuer ergzwoelf"][:2], (B, "ergaenzung"))

    @unittest.skip("devloop: REQ-ERGMB-6 ohne Ergaenzung bitgleich zum Stand e1c0672")
    def test_req_ergmb_6_ohne_ergaenzung_gleich_basis(self):
        """[REQ-ERGMB-6] Ohne Buch-Ergaenzung: bestand_fingerprint und alle buch_staende.fingerprint gleich den Werten, die der Code von e1c0672 berechnet."""
        self.standard({})
        verz = os.path.join(self.tmp.name, "basis")
        alt = lade_basis_modul("rag.py", "rag_vor_ergmb", verz)
        _, index_alt = self.anderer_ort("alt")
        with mock.patch.multiple(alt, DATA_DIR=self.data, INDEX_PATH=index_alt, OLLAMA="http://stub",
                                 EMBED_MODEL="bge-m3", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_BATCH=64,
                                 HYBRID=False, RERANK=False):
            alt.aktualisiere_index(None, ausgabe=lambda *_: None)
            fp_alt = alt.bestand_fingerprint(SID)
        self.baue()
        self.assertEqual(rag.bestand_fingerprint(SID), fp_alt)
        self.assertEqual(buch_staende(self.index, SID), buch_staende(index_alt, SID))
        self.assertEqual(staende(self.index, SID), staende(index_alt, SID))


class TestRueckwaerts(ErgMbBasis):
    """REQ-ERGMB-7: Altbestand (mit/ohne Bestands-Ergaenzung) und Mehr-Buecher-Bestand ohne Buch-Ergaenzung wie e1c0672."""

    def alt(self, index):
        modul = lade_basis_modul("rag.py", "rag_vor_ergmb", os.path.join(self.tmp.name, "basis"))
        p = mock.patch.multiple(modul, DATA_DIR=self.data, INDEX_PATH=index, OLLAMA="http://stub",
                                EMBED_MODEL="bge-m3", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_BATCH=64,
                                HYBRID=False, RERANK=False, CANDIDATES=20)
        p.start()
        self.addCleanup(p.stop)
        return modul

    def bestaende(self):
        self.lege_alt_an(SID_ALT, NAME_ALT, alt_wissen(), alt_erg())
        self.lege_alt_an("altohne", "Altohne", alt_wissen("altohne", "Altohne"))
        self.standard({})
        self.golden([{"id": 1, "frage": "Feuer", "typ": "fakt", "erwartet": "-", "keywords": [], "seiten": [7]},
                     {"id": 2, "frage": "Erde", "typ": "fakt", "erwartet": "-", "keywords": [], "seiten": [5]}],
                    SID_ALT)
        self.golden([{"id": 1, "frage": "Feuer", "typ": "fakt", "erwartet": "-", "keywords": [],
                      "seiten": [{"buch_id": B, "seite": 12}]},
                     {"id": 2, "frage": "Erde", "typ": "fakt", "erwartet": "-", "keywords": [],
                      "seiten": [{"buch_id": A, "seite": 11}]}])

    @unittest.skip("devloop: REQ-ERGMB-7 gleich dem Code von e1c0672")
    def test_req_ergmb_7_ohne_buch_ergaenzung_gleich_dem_code_vor_der_spec(self):
        """[REQ-ERGMB-7] Altbestand mit/ohne Bestands-Ergaenzung und Mehr-Buecher-Bestand ohne Buch-Ergaenzung: Index-Ausgabe/-Inhalt, Fingerprints, lade_spiel, Retrieval, Prompt, Entscheid-Texte, Fusszeile, ask und eval gleich e1c0672."""
        self.bestaende()
        _, index_alt = self.anderer_ort("alt")
        alt = self.alt(index_alt)
        aus_alt = []
        alt.aktualisiere_index(None, ausgabe=aus_alt.append)
        _, aus_neu, _ = self.baue()
        self.assertEqual(aus_neu, aus_alt)
        op_alt = lade_basis_modul("openwebui_pipe.py", "pipe_vor_ergmb", os.path.join(self.tmp.name, "basis"))
        con_neu, con_alt = rag.oeffne_index(self.index), alt.oeffne_index(index_alt)
        self.addCleanup(con_neu.close)
        self.addCleanup(con_alt.close)
        for sid in (SID_ALT, "altohne", SID):
            with self.subTest(sid=sid):
                self.assertEqual(zeilen(self.index, sid, SPALTEN_BASIS), zeilen(index_alt, sid, SPALTEN_BASIS))
                self.assertEqual(staende(self.index, sid), staende(index_alt, sid))
                self.assertEqual(buch_staende(self.index, sid), buch_staende(index_alt, sid))
                self.assertEqual(rag.bestand_fingerprint(sid), alt.bestand_fingerprint(sid))
                cn, en = rag.lade_spiel(con_neu, sid)
                ca, ea = alt.lade_spiel(con_alt, sid)
                self.assertEqual([ohne(c, "chunk_id") for c in cn], [ohne(c, "chunk_id") for c in ca])
                self.assertEqual(en.tobytes(), ea.tobytes())
        for sid, name in ((SID_ALT, NAME_ALT), ("altohne", "Altohne"), (SID, NAME)):
            for hybrid in (False, True):
                for drop in ("", "flavor"):
                    for frage in ("Feuer", "Wasser", "Erde"):
                        with self.subTest(sid=sid, hybrid=hybrid, drop=drop, frage=frage), \
                                mock.patch.object(rag, "HYBRID", hybrid), mock.patch.object(alt, "HYBRID", hybrid), \
                                mock.patch.dict(os.environ, {"DROP_TYPES": drop}):
                            hn = rag.retrieve(frage, k=3, spiel_id=sid, index=con_neu)
                            ha = alt.retrieve(frage, k=3, spiel_id=sid, index=con_alt)
                            self.assertEqual([(ohne(h, "chunk_id"), s) for h, s in hn],
                                             [(ohne(h, "chunk_id"), s) for h, s in ha])
                            self.assertEqual(rag.baue_nachrichten(frage, hn), alt.baue_nachrichten(frage, ha))
                            for sprache in (False, True):
                                self.assertEqual(rag.entscheid_text_nichts(hn, sprache),
                                                 alt.entscheid_text_nichts(ha, sprache))
                                self.assertEqual(rag.entscheid_hinweis(hn, sprache), alt.entscheid_hinweis(ha, sprache))
                            self.assertEqual(rag.abgerufene_seiten(hn), alt.abgerufene_seiten(ha))
                            fn = [(dict(h, fundstelle=rag.fundstelle(h)) if "buch_id" in h else h, s) for h, s in hn]
                            fa = [(dict(h, fundstelle=alt.fundstelle(h)) if "buch_id" in h else h, s) for h, s in ha]
                            self.assertEqual(op.fundstellen_spiel(fn, name), op_alt.fundstellen_spiel(fa, name))
        for sid in (SID_ALT, "altohne", SID):
            with self.subTest(ask=sid):
                neu, _ = self.ask("Feuer", sid)
                puffer = io.StringIO()
                with mock.patch.object(alt, "answer", lambda q, h, verlauf=None: "ANTWORT"), \
                        contextlib.redirect_stdout(puffer):
                    alt.cmd_ask("Feuer", sid)
                self.assertEqual(neu, puffer.getvalue())
        for sid in (SID_ALT, SID):
            with self.subTest(eval=sid):
                p_neu, p_alt = io.StringIO(), io.StringIO()
                with mock.patch.object(rag, "answer", lambda q, h, verlauf=None: "Am Markt."), \
                        contextlib.redirect_stdout(p_neu):
                    s_neu = rag.cmd_eval_spiel(sid)
                with mock.patch.object(alt, "answer", lambda q, h, verlauf=None: "Am Markt."), \
                        contextlib.redirect_stdout(p_alt):
                    s_alt = alt.cmd_eval_spiel(sid)
                self.assertEqual((p_neu.getvalue(), s_neu), (p_alt.getvalue(), s_alt))

    @unittest.skip("devloop: REQ-ERGMB-7 Migration eines Index vom Stand e1c0672")
    def test_req_ergmb_7_migration_index_vom_stand_e1c0672(self):
        """[REQ-ERGMB-7] Index von e1c0672 (Altbestand mit Ergaenzung, Mehr-Buecher-Bestand ohne): read-only lesbar; index --alle "aktuell", 0 Einbettungen, gleiche Abfrageergebnisse."""
        self.lege_alt_an(SID_ALT, NAME_ALT, alt_wissen(), alt_erg())
        self.standard({})
        alt = self.alt(self.index)
        alt.aktualisiere_index(None, ausgabe=lambda *_: None)
        con = alt.oeffne_index(self.index)
        vorher = {sid: alt.lade_spiel(con, sid) for sid in (SID_ALT, SID)}
        suche_vorher = {(sid, f): [(ohne(h, "chunk_id"), s) for h, s in alt.retrieve(f, k=3, spiel_id=sid, index=con)]
                        for sid in (SID_ALT, SID) for f in ("Feuer", "Wasser", "Erde")}
        con.close()
        zeilen_vorher = {sid: zeilen(self.index, sid, SPALTEN_BASIS) for sid in (SID_ALT, SID)}
        os.chmod(self.index, 0o444)
        try:
            for sid, (chunks, embs) in vorher.items():
                with self.subTest(read_only=sid):
                    neu, neu_embs = self.lade(sid)
                    self.assertEqual(neu, chunks)
                    self.assertEqual(neu_embs.tobytes(), embs.tobytes())
        finally:
            os.chmod(self.index, 0o644)
        erg, _, eingebettet = self.baue()
        self.assertEqual({sid: v[0] for sid, v in erg.items()}, {SID_ALT: "aktuell", SID: "aktuell"})
        self.assertEqual(eingebettet, [])
        for sid in (SID_ALT, SID):
            self.assertEqual(zeilen(self.index, sid, SPALTEN_BASIS), zeilen_vorher[sid])
            self.assertEqual(self.lade(sid)[0], vorher[sid][0])
        for (sid, f), erwartet in suche_vorher.items():
            with self.subTest(sid=sid, frage=f):
                self.assertEqual([(ohne(h, "chunk_id"), s) for h, s in self.suche(f, 3, sid)], erwartet)

    @unittest.skip("devloop: REQ-ERGMB-7 Referenzdateien unveraendert")
    def test_req_ergmb_7_referenzdateien_unveraendert(self):
        """[REQ-ERGMB-7] regression_referenz.json, pipe_referenz.json, pipe_verlauf_referenz.json byte-gleich zu e1c0672."""
        for datei in ("regression_referenz.json", "pipe_referenz.json", "pipe_verlauf_referenz.json"):
            with self.subTest(datei=datei):
                with open(os.path.join(BASE, datei), encoding="utf-8") as f:
                    self.assertEqual(f.read(), lade_basis_quelle(datei))


class TestRueckwaertsPipe(PipeBasis):
    @unittest.skip("devloop: REQ-ERGMB-7 Pipe gleich e1c0672")
    def test_req_ergmb_7_pipe_ohne_buch_ergaenzung_wie_vor_der_spec(self):
        """[REQ-ERGMB-7] Altbestand mit Bestands-Ergaenzung und Mehr-Buecher-Bestand ohne Buch-Ergaenzung: Pipe-Antwort und LLM-Nachrichten gleich Pipe + rag.py aus e1c0672."""
        self.lege_alt_an(SID_ALT, NAME_ALT, alt_wissen(), alt_erg())
        self.standard({})
        self.baue()
        neu = self.neue_pipe(top_k=3, drop="flavor")
        alt = self.neue_pipe(self.clone(lade_basis_quelle("rag.py"), "clone-basis"),
                             modul=lade_basis_modul("openwebui_pipe.py", "pipe_vor_ergmb", self.tmp.name),
                             top_k=3, drop="flavor")
        verlauf = [{"role": "user", "content": "Feuer"},
                   {"role": "assistant", "content": "Antwort\n\n---\n*Quelle: Testwelt -- Abgerufen: "
                                                    "Betabuch (beta), S. 12 (0.447)*"}]
        for spiel, frage, extra in ((NAME_ALT, "Feuer", {}), (NAME_ALT, "Wasser", {}), (NAME, "Feuer", {}),
                                    (NAME, "Erde", {}), (NAME, "Feuer", {"sprache": True}),
                                    (NAME, "Und Wasser?", {"verlauf": verlauf})):
            with self.subTest(spiel=spiel, frage=frage, extra=sorted(extra)):
                self.llm_bekam.clear()
                t_neu = self.frage(neu, frage, spiel, **extra)
                msgs_neu = list(self.llm_bekam)
                self.llm_bekam.clear()
                t_alt = self.frage(alt, frage, spiel, **extra)
                self.assertEqual(t_neu, t_alt)
                self.assertEqual(msgs_neu, self.llm_bekam)


class TestNurLesen(ErgMbBasis):
    @unittest.skip("devloop: REQ-ERGMB-8 Symlink wird nur gelesen")
    def test_req_ergmb_8_symlink_wird_nur_gelesen(self):
        """[REQ-ERGMB-8] Buch-Ergaenzung als Symlink: nach index, ask, eval Ziel unveraendert (Hash, mtime), keine neue Datei, kein Skript legt eine Ergaenzung an; gelesen wird durch den Symlink."""
        self.standard({})
        extern = os.path.join(self.tmp.name, "extern")
        os.makedirs(extern)
        ziel = os.path.join(extern, "ergaenzung-quelle.jsonl")
        with open(ziel, "w", encoding="utf-8") as f:
            f.write(als_jsonl(erg_beta()))
        os.symlink(ziel, self.erg_pfad(B))
        self.golden([{"id": 1, "frage": "Feuer", "typ": "fakt", "erwartet": "-", "keywords": [],
                      "seiten": [{"buch_id": B, "seite": 12}]}])
        st = os.stat(ziel)
        vorher = (datei_hash(ziel), st.st_mtime_ns, st.st_size)
        verz = {p: sorted(os.listdir(p)) for p in (extern, self.verz(), os.path.dirname(self.erg_pfad(A)),
                                                   os.path.dirname(self.erg_pfad(B)))}
        self.baue()
        self.ask("Feuer")
        with mock.patch.object(rag, "answer", lambda q, h, verlauf=None: "x"), contextlib.redirect_stdout(io.StringIO()):
            rag.cmd_eval_spiel(SID)
        st = os.stat(ziel)
        self.assertEqual((datei_hash(ziel), st.st_mtime_ns, st.st_size), vorher)
        self.assertEqual({p: sorted(os.listdir(p)) for p in verz}, verz)
        self.assertTrue(os.path.islink(self.erg_pfad(B)))
        self.assertEqual(os.readlink(self.erg_pfad(B)), ziel)
        self.assertFalse(os.path.lexists(self.erg_pfad(A)))
        self.assertEqual(herkunft_je_text(self.index, SID)["Nachtrag\nFeuer ergzwoelf"][:2], (B, "ergaenzung"))

    @unittest.skip("devloop: REQ-ERGMB-8 Uebergang verschiebt nichts")
    def test_req_ergmb_8_uebergang_verschiebt_nichts(self):
        """[REQ-ERGMB-8] Uebergangsfall (REQ-ERGMB-4 a): nach index und ask liegt die Bestands-Ergaenzung byte-gleich am alten Ort, unter buecher/ ist keine ergaenzung.jsonl entstanden."""
        self.lege_alt_an(SID, NAME, alt_wissen(SID, NAME), alt_erg(SID))
        self.baue([SID])
        self.bestand([buch(A), buch(B)])
        self.schreibe_buch(A, alpha())
        self.schreibe_buch(B, beta())
        pfad = self.bestands_erg_pfad()
        st = os.stat(pfad)
        vorher = (datei_hash(pfad), st.st_mtime_ns, st.st_size)
        with self.assertRaises(rag.KonfigFehler):
            self.baue([SID])
        with self.assertRaises(rag.KonfigFehler):
            self.ask("Feuer")
        p = self.cli("index", SID)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        st = os.stat(pfad)
        self.assertEqual((datei_hash(pfad), st.st_mtime_ns, st.st_size), vorher)
        gefunden = [os.path.join(w, d) for w, _, ds in os.walk(os.path.join(self.verz(), "buecher"))
                    for d in ds if d == "ergaenzung.jsonl"]
        self.assertEqual(gefunden, [])


# ===================================================================================
# C. Retrieval, Antwort und Fundstelle
# ===================================================================================
class TestGleichbehandlung(PipeBasis):
    @unittest.skip("devloop: REQ-ERGMB-9 Retrieval wie Anhaenge-Gegenstueck")
    def test_req_ergmb_9_retrieval_und_prompt_wie_anhaenge_gegenstueck(self):
        """[REQ-ERGMB-9] Vektor, HYBRID=1, HYBRID=1 RERANK=1: Top-k gleich in text, buch_id, seite, Reihenfolge, Score; baue_nachrichten byte-gleich, ohne Kennzeichnung."""
        buecher = [buch(A), buch(B)]
        inhalte = {A: alpha(), B: beta()}
        ergs = {A: erg_alpha(), B: erg_beta()}
        self.lege_an(buecher, inhalte, ergs)
        self.baue()
        _, index_y = self.gegenstueck(buecher, inhalte, ergs)
        e_texte = {s["text"] for bid, es in ergs.items() for s in rag.buch_stuecke(es, buch(bid))}
        reranker = Reranker()
        for hybrid, rerank in ((False, False), (True, False), (True, True)):
            for frage, mit_e in (("Feuer", True), ("Wasser", False)):
                with self.subTest(hybrid=hybrid, rerank=rerank, frage=frage), \
                        mock.patch.multiple(rag, HYBRID=hybrid, RERANK=rerank, get_reranker=lambda: reranker):
                    hy = self.suche(frage, 3, index=index_y)
                    # Vorbedingung am Gegenstueck: Ergaenzungs-Haeppchen unter den Top-k oder keines
                    self.assertEqual(any(h["text"] in e_texte for h, _ in hy), mit_e, hy)
                    if mit_e and not hybrid:
                        self.assertIn(hy[0][0]["text"], e_texte)          # bester Treffer = Ergaenzung
                    hx = self.suche(frage, 3)
                    self.assertEqual([(h["text"], h["buch_id"], h["seite"], s) for h, s in hx],
                                     [(h["text"], h["buch_id"], h["seite"], s) for h, s in hy])
                    nx = rag.baue_nachrichten(frage, hx)
                    self.assertEqual(json.dumps(nx, ensure_ascii=False),
                                     json.dumps(rag.baue_nachrichten(frage, hy), ensure_ascii=False))
                    self.assertNotRegex(json.dumps(nx, ensure_ascii=False), r"(?i)erg(?:ä|ae|\\u00e4)nzung")
                    for h, _ in hx:
                        if h["text"] in e_texte:            # Quellenkopf wie beim Buch-Haeppchen
                            self.assertIn(f"[{rag.fundstelle(h)}]\n{h['text']}", nx[-1]["content"])

    @unittest.skip("devloop: REQ-ERGMB-9 Fassungsregel ueber das Buch")
    def test_req_ergmb_9_fassungsregel_wirkt_ueber_das_buch(self):
        """[REQ-ERGMB-9] Regel: massgeblich alpha, gekennzeichnet beta; alle Score 1,0 -> Ergaenzung von gamma-buch in keinem Kandidatenfeld, Ergaenzung von beta-buch mit Hinweistext in Quellenkopf und Fusszeile."""
        regeln = {"regel": {"massgeblich": ["alpha"], "gekennzeichnet": {"beta": HINWEIS}}}
        kennungen = ["alphabuchtext", "alphaergtext", "betabuchtext", "betaergtext", "gammabuchtext", "gammaergtext"]
        self.lege_an([buch(A), buch(B), buch(G)],
                     {A: [eintrag(A, 1, 10, "Feuer alphabuchtext")], B: [eintrag(B, 1, 20, "Feuer betabuchtext")],
                      G: [eintrag(G, 1, 30, "Feuer gammabuchtext")]},
                     {A: [ee(A, 1, 11, "Feuer alphaergtext")], B: [ee(B, 1, 21, "Feuer betaergtext")],
                      G: [ee(G, 1, 31, "Feuer gammaergtext")]}, regeln)
        self.baue()

        def kennung(text):
            (k,) = [x for x in kennungen if x in text]
            return k
        erreichbar = ["alphabuchtext", "alphaergtext", "betabuchtext", "betaergtext"]
        self.assertEqual(sorted(kennung(c["text"]) for c in self.lade()[0]), erreichbar)
        hits = self.suche("Feuer", 10)
        self.assertEqual(sorted(kennung(h["text"]) for h, _ in hits), erreichbar)
        self.assertTrue(all(abs(s - 1.0) < 1e-5 for _, s in hits))
        gesehen = []
        echt = rag.bm25_rangfolge

        def zeichne_auf(con_, query, chunks, n):
            folge = echt(con_, query, chunks, n)
            gesehen.extend(kennung(chunks[i]["text"]) for i in folge)
            return folge
        with mock.patch.multiple(rag, HYBRID=True, bm25_rangfolge=zeichne_auf):
            self.suche("Feuer", 10)
        self.assertTrue(gesehen, "BM25 wurde nicht gefragt")
        self.assertNotIn("gammaergtext", gesehen)
        for hybrid in (False, True):
            rec = Reranker()
            with mock.patch.multiple(rag, RERANK=True, HYBRID=hybrid, get_reranker=lambda: rec):
                self.suche("Feuer", 10)
            self.assertTrue(rec.paare)
            self.assertEqual(sorted({kennung(t) for _, t in rec.paare}), erreichbar)
        (h_be,) = [h for h, _ in hits if "betaergtext" in h["text"]]
        self.assertEqual(h_be.get("herkunft"), "ergaenzung")
        self.assertIn(HINWEIS, rag.fundstelle(h_be))
        self.assertIn(f"[{rag.fundstelle(h_be)}]\n{h_be['text']}", rag.baue_kontext(hits))
        text = self.frage(self.neue_pipe(top_k=6), "Feuer")
        self.assertIn(f"{rag.fundstelle(h_be)} {KENNZEICHEN} (", self.fuss(text))
        self.assertNotIn("gammaergtext", self.quellen())
        self.assertIn("betaergtext", self.quellen())

    @unittest.skip("devloop: REQ-ERGMB-9 Filter wirkt ueber das Buch")
    def test_req_ergmb_9_filter_buch_id(self):
        """[REQ-ERGMB-9] Filter buch_id = alpha-buch -> keine Ergaenzung von beta-buch unter den Kandidaten (Vektor und Reranker-Feld); ohne Filter ist sie dabei."""
        self.standard({A: erg_alpha(), B: erg_beta()})
        self.baue()
        beta_erg = {"Nachtrag\nFeuer ergzwoelf", "Feuer Erde ergfuenfzehn"}
        ungefiltert = self.suche("Feuer", 10)
        self.assertTrue(beta_erg <= {h["text"] for h, _ in ungefiltert})
        for f in ({"buch_id": A}, {"fassung": "alpha"}):
            with self.subTest(filter=f):
                hits = self.suche("Feuer", 10, filter=f)
                self.assertEqual({h["buch_id"] for h, _ in hits}, {A})
                self.assertIn("Feuer Feuer Wasser ergalphazehn", [h["text"] for h, _ in hits])
                rec = Reranker()
                with mock.patch.multiple(rag, RERANK=True, HYBRID=True, get_reranker=lambda: rec):
                    self.suche("Feuer", 10, filter=f)
                self.assertFalse(beta_erg & {t for _, t in rec.paare})

    @unittest.skip("devloop: REQ-ERGMB-9 DROP_TYPES wirkt nicht")
    def test_req_ergmb_9_drop_types_wirkt_nicht(self):
        """[REQ-ERGMB-9] Ergaenzungs-Eintrag mit typ "flavor" bleibt bei DROP_TYPES=flavor Kandidat (lade_spiel, Suche, Pipe)."""
        self.standard({B: [ee(B, 1, 12, "Feuer flavorerg", typ="flavor")]})
        self.baue()
        self.assertIn("Feuer flavorerg", texte(self.lade(drop={"flavor"})[0]))
        with mock.patch.dict(os.environ, {"DROP_TYPES": "flavor"}):
            hits = self.suche("Feuer", 3)
        self.assertEqual(hits[0][0]["text"], "Feuer flavorerg")
        self.frage(self.neue_pipe(top_k=3, drop="flavor"), "Feuer")
        self.assertIn("Feuer flavorerg", self.quellen())


class TestKennzeichnung(PipeBasis):
    """REQ-ERGMB-10: Top-3 zur Frage "Feuer" = ein Buch-Haeppchen und zwei Ergaenzungs-Haeppchen, alle beta-buch S. 12."""

    BUECHER = [buch(A), buch(B)]

    def inhalte(self):
        return {A: [eintrag(A, 1, 10, "Wasser Wasser alphazehn")],
                B: [eintrag(B, 1, 12, "Feuer betazwoelf"), eintrag(B, 2, 14, "Erde Wasser betavierzehn")]}

    def ergs(self):
        return {B: [ee(B, 901, 12, "Feuer ergzwoelf"), ee(B, 903, 12, "Feuer ergzwoelfzwei")]}

    def setUp(self):
        super().setUp()
        self.lege_an(self.BUECHER, self.inhalte(), self.ergs())

    @unittest.skip("devloop: REQ-ERGMB-10 Fusszeile kennzeichnet jedes Ergaenzungs-Haeppchen")
    def test_req_ergmb_10_fusszeile_zwei_ergaenzungen_ein_buchhaeppchen(self):
        """[REQ-ERGMB-10] Fusszeile: genau zweimal "<Fundstelle> Ergänzung (" und einmal "<Fundstelle> ("; einzeilig; Folgefrage schickt keinen Fusszeilentext ans LLM; Sprachmodus ohne Fusszeile."""
        self.baue()
        p = self.neue_pipe(top_k=3)
        text = self.frage(p, "Feuer")
        fs = f"{TITEL[B]} ({FASSUNG[B]}), S. 12"
        self.assertTrue(text.startswith("Antwort\n\n---\n*Quelle: Testwelt -- Abgerufen: "), text)
        fuss = self.fuss(text)
        self.assertTrue(fuss.endswith("*") and "\n" not in fuss, fuss)
        self.assertEqual(fuss.count(f"{fs} {KENNZEICHEN} ("), 2, fuss)
        self.assertEqual(fuss.count(f"{fs} ("), 1, fuss)
        self.assertEqual(fuss.count(KENNZEICHEN), 2, fuss)
        self.assertEqual(op.ohne_fusszeile(text, index_weg=True), "Antwort")
        self.frage(p, "Und Wasser?", verlauf=[{"role": "user", "content": "Feuer"},
                                              {"role": "assistant", "content": text}])
        msgs = self.llm_bekam[-1]["messages"]
        self.assertIn({"role": "assistant", "content": "Antwort"}, msgs)
        gesendet = json.dumps(msgs, ensure_ascii=False)
        for stueck in (KENNZEICHEN, "Abgerufen", "*Quelle: Testwelt"):
            self.assertNotIn(stueck, gesendet)
        self.assertEqual(self.frage(p, "Feuer", sprache=True), "Antwort")

    @unittest.skip("devloop: REQ-ERGMB-10 ask kennzeichnet nur Ergaenzungs-Haeppchen")
    def test_req_ergmb_10_ask_kennzeichnet_nur_ergaenzungs_haeppchen(self):
        """[REQ-ERGMB-10] `ask --spiel`: Eintraege der Ergaenzungs-Haeppchen "<Fundstelle> Ergänzung (<score>)", uebrige byte-gleich zum Anhaenge-Gegenstueck; Entscheid-Texte unveraendert."""
        data_y, index_y = self.gegenstueck(self.BUECHER, self.inhalte(), self.ergs(), bauen=False)
        aus_x, hits_x = self.ask("Feuer")
        aus_y, hits_y = self.ask("Feuer", data=data_y, index=index_y)

        def eintraege(aus):
            (z,) = [x for x in aus.splitlines() if x.startswith("Abgerufen: ")]
            return z[len("Abgerufen: "):].split("; ")
        ex, ey = eintraege(aus_x), eintraege(aus_y)
        self.assertEqual(len(ex), len(ey))
        ist_e = [h.get("herkunft") == "ergaenzung" for h, _ in hits_x]
        self.assertEqual(sum(ist_e), 2)
        self.assertFalse(all(ist_e))
        for (h, s), a, b, erg in zip(hits_x, ex, ey, ist_e):
            self.assertNotIn(KENNZEICHEN, b)
            if erg:
                self.assertEqual(a, f"{rag.fundstelle(h)} {KENNZEICHEN} ({s:.3f})")
                self.assertEqual(a.replace(f" {KENNZEICHEN}", ""), b)
            else:
                self.assertEqual(a, b)
        self.assertEqual(aus_x.count(KENNZEICHEN), 2)
        self.assertEqual(aus_x.split("\nAbgerufen:")[0], aus_y.split("\nAbgerufen:")[0])
        for sprache in (False, True):
            self.assertEqual(rag.entscheid_text_nichts(hits_x, sprache), rag.entscheid_text_nichts(hits_y, sprache))
            self.assertEqual(rag.entscheid_hinweis(hits_x, sprache), rag.entscheid_hinweis(hits_y, sprache))
        self.assertEqual(rag.abgerufene_seiten(hits_x), rag.abgerufene_seiten(hits_y))


class TestPipeVeraltet(PipeBasis):
    """REQ-ERGMB-11: Ergaenzung des ZWEITEN Buchs (beta-buch) nach dem Index-Lauf geaendert."""

    def setUp(self):
        super().setUp()
        self.lege_alt_an(SID_ALT, NAME_ALT, alt_wissen())
        self.pipe = self.neue_pipe(top_k=3)

    def veraltet(self, text, n_llm):
        self.assertIn("veraltet", text)
        self.assertIn(f"rag.py index {SID}", text)
        self.assertEqual(len(self.llm_bekam), n_llm, "das LLM wurde trotz veraltetem Stand gerufen")
        self.assertIn("S. 3 ", self.frage(self.pipe, "Feuer", spiel=NAME_ALT))     # andere Spiele nutzbar

    @unittest.skip("devloop: REQ-ERGMB-11 Ergaenzung hinzugekommen")
    def test_req_ergmb_11_ergaenzung_hinzugekommen(self):
        """[REQ-ERGMB-11] Ergaenzung von beta-buch nach dem Index-Lauf angelegt -> "veraltet" mit Index-Befehl, kein LLM; andere Spiele nutzbar; nach index Ergänzung in der Fusszeile."""
        self.standard({})
        self.baue()
        text = self.frage(self.pipe, "Feuer")
        self.assertNotIn("veraltet", text)
        self.assertNotIn(KENNZEICHEN, text)
        self.schreibe_erg(B, erg_beta())
        self.veraltet(self.frage(self.pipe, "Feuer"), 1)
        self.baue()
        text = self.frage(self.pipe, "Feuer")
        self.assertNotIn("veraltet", text)
        self.assertIn(f"{TITEL[B]} ({FASSUNG[B]}), S. 12 {KENNZEICHEN} (", text)

    @unittest.skip("devloop: REQ-ERGMB-11 Ergaenzung geaendert")
    def test_req_ergmb_11_ergaenzung_geaendert(self):
        """[REQ-ERGMB-11] Ergaenzung geaendert (Cache schon gefuellt) -> "veraltet", kein LLM; nach index ohne Neustart der neue Text."""
        self.standard()
        self.baue()
        self.assertIn(KENNZEICHEN, self.frage(self.pipe, "Feuer"))
        n = len(self.llm_bekam)
        self.schreibe_erg(B, [dict(x, text="Feuer ergzwoelfneu") if x["id"] == 901 else x for x in erg_beta()])
        self.veraltet(self.frage(self.pipe, "Feuer"), n)
        self.baue()
        text = self.frage(self.pipe, "Feuer")
        self.assertIn(f"S. 12 {KENNZEICHEN} (", text)
        self.assertIn("ergzwoelfneu", self.quellen())

    @unittest.skip("devloop: REQ-ERGMB-11 Ergaenzung entfernt")
    def test_req_ergmb_11_ergaenzung_entfernt(self):
        """[REQ-ERGMB-11] Ergaenzung entfernt -> "veraltet", kein LLM; nach index verschwindet Ergänzung aus der Fusszeile."""
        self.standard()
        self.baue()
        self.assertIn(KENNZEICHEN, self.frage(self.pipe, "Feuer"))
        n = len(self.llm_bekam)
        os.remove(self.erg_pfad(B))
        self.veraltet(self.frage(self.pipe, "Feuer"), n)
        self.baue()
        text = self.frage(self.pipe, "Feuer")
        self.assertNotIn("veraltet", text)
        self.assertNotIn(KENNZEICHEN, text)

    @unittest.skip("devloop: REQ-ERGMB-11 unveraenderte Ergaenzung")
    def test_req_ergmb_11_unveraendert_normale_antwort(self):
        """[REQ-ERGMB-11] Unveraenderte Ergaenzungen -> normale Antwort aus dem Index, auch beim Cache-Treffer."""
        self.standard({A: erg_alpha(), B: erg_beta()})
        self.baue()
        for i in range(2):
            text = self.frage(self.pipe, "Feuer")
            self.assertNotIn("veraltet", text)
            self.assertIn(KENNZEICHEN, text)
            self.assertEqual(len(self.llm_bekam), i + 1)


class TestSchnittstelle(PipeBasis):
    @unittest.skip("devloop: REQ-ERGMB-12 rag.py von e1c0672 wird abgelehnt")
    def test_req_ergmb_12_rag_vor_der_spec_wird_abgelehnt(self):
        """[REQ-ERGMB-12] Pipe mit rag.py aus e1c0672 und vorhandener Buch-Ergaenzung -> sichtbarer Schnittstellen-Fehler mit Version, kein LLM-Aufruf."""
        self.standard()
        self.baue()
        alt_version = basis_schnittstelle()
        p = self.neue_pipe(self.clone(lade_basis_quelle("rag.py"), "clone-basis"))
        text = self.frage(p, "Feuer")
        self.assertIn("passt nicht zu dieser Pipe", text)
        self.assertIn(f"Schnittstelle {alt_version}", text)
        self.assertNotIn("Abgerufen", text)
        self.assertEqual(self.llm_bekam, [])

    @unittest.skip("devloop: REQ-ERGMB-12 alte Schnittstellennummer wird abgelehnt")
    def test_req_ergmb_12_alte_schnittstellennummer_wird_abgelehnt(self):
        """[REQ-ERGMB-12] Aktuelles rag.py mit der Schnittstellennummer von e1c0672 -> Schnittstellen-Fehler mit Version, kein LLM-Aufruf."""
        alt_version = basis_schnittstelle()
        with open(os.path.join(BASE, "rag.py"), encoding="utf-8") as f:
            quelle = f.read()
        jetzt = f"SCHNITTSTELLE = {rag.SCHNITTSTELLE}"
        self.assertEqual(quelle.count(jetzt), 1)
        self.standard()
        self.baue()
        p = self.neue_pipe(self.clone(quelle.replace(jetzt, f"SCHNITTSTELLE = {alt_version}"), "clone-alt"))
        text = self.frage(p, "Feuer")
        self.assertIn("passt nicht zu dieser Pipe", text)
        self.assertIn(f"Schnittstelle {alt_version}", text)
        self.assertEqual(self.llm_bekam, [])


class TestLiegenGeblieben(PipeBasis):
    @unittest.skip("devloop: REQ-ERGMB-16 liegen gebliebene knowledge.jsonl ohne Wirkung")
    def test_req_ergmb_16_liegen_gebliebene_wissensbasis(self):
        """[REQ-ERGMB-16] Altbestand indexiert, auf zwei Buecher umgestellt, knowledge.jsonl liegen gelassen, index gelaufen -> Pipe antwortet normal mit Buch-Fundstellen; danach Buchdatei geaendert -> "veraltet"."""
        self.lege_alt_an(SID, NAME, alt_wissen(SID, NAME))
        self.baue()
        p = self.neue_pipe(top_k=3)
        self.assertNotIn("veraltet", self.frage(p, "Feuer"))
        self.bestand([buch(A), buch(B)])
        self.schreibe_buch(A, alpha())
        self.schreibe_buch(B, beta())
        self.assertTrue(os.path.exists(os.path.join(self.verz(), "knowledge.jsonl")))
        erg, _, _ = self.baue([SID])
        self.assertEqual(erg[SID][0], "neu")
        n = len(self.llm_bekam)
        text = self.frage(p, "Feuer")
        self.assertNotIn("veraltet", text)
        self.assertEqual(len(self.llm_bekam), n + 1)
        self.assertRegex(self.fuss(text), r"(Alphabuch \(alpha\)|Betabuch \(beta\)), S\. \d+ \(")
        self.assertNotIn("altdrei", self.quellen())
        self.schreibe_buch(B, beta() + [eintrag(B, 9, 19, "Wasser betaneu")])
        text = self.frage(p, "Feuer")
        self.assertIn("veraltet", text)
        self.assertIn(f"rag.py index {SID}", text)
        self.assertEqual(len(self.llm_bekam), n + 1)

    @unittest.skip("devloop: REQ-ERGMB-16 Gegenprobe Altbestand")
    def test_req_ergmb_16_gegenprobe_altbestand(self):
        """[REQ-ERGMB-16] Gegenprobe Altbestand: knowledge.jsonl nach index geaendert -> "veraltet" wie heute, kein LLM."""
        self.lege_alt_an(SID_ALT, NAME_ALT, alt_wissen())
        self.baue()
        p = self.neue_pipe(top_k=3)
        self.assertNotIn("veraltet", self.frage(p, "Feuer", spiel=NAME_ALT))
        with self.ort():
            rag.schreibe_jsonl(rag.knowledge_pfad(SID_ALT), alt_wissen() + [k_alt(SID_ALT, NAME_ALT, 5, 9, "Erde neu")])
        text = self.frage(p, "Feuer", spiel=NAME_ALT)
        self.assertIn("veraltet", text)
        self.assertIn(f"rag.py index {SID_ALT}", text)
        self.assertEqual(len(self.llm_bekam), 1)


# ===================================================================================
# D. Messung
# ===================================================================================
class TestMessprotokoll(ErgMbBasis):
    """REQ-ERGMB-13: Zwei-Buecher-Bestand, Ergaenzung nur in beta-buch auf Seite 12 (Seite 12 hat sonst nur alpha-buch)."""

    BUECHER = [buch(A), buch(B)]
    FRAGEN = [{"id": 1, "frage": "Feuer", "typ": "fakt", "erwartet": "-", "keywords": [],
               "seiten": [{"buch_id": B, "seite": 12}]},
              {"id": 2, "frage": "Feuer", "typ": "fakt", "erwartet": "-", "keywords": [],
               "seiten": [{"buch_id": A, "seite": 12}]},
              {"id": 3, "frage": "Wasser", "typ": "fakt", "erwartet": "-", "keywords": [],
               "seiten": [{"buch_id": A, "seite": 10}]}]

    @staticmethod
    def inhalte():
        return {A: [eintrag(A, 1, 10, "Wasser Wasser alphazehn"), eintrag(A, 2, 11, "Erde Erde alphaelf"),
                    eintrag(A, 3, 12, "Wasser Wasser Erde Erde Erde alphazwoelf")],
                B: [eintrag(B, 1, 13, "Wasser Erde Erde betadreizehn"),
                    eintrag(B, 2, 14, "Erde Wasser Wasser betavierzehn")]}

    @staticmethod
    def ergs():
        return {B: [ee(B, 901, 12, "Feuer ergzwoelf")]}

    def messe(self, data, index, tag):
        aus = os.path.join(self.tmp.name, tag)
        saetze = []

        def ev(args, data_dir=None):
            s = rag.cmd_eval_spiele(args, data_dir=data_dir)
            saetze.extend(s)
            return s
        with self.ort(data, index), \
                mock.patch.object(rag, "answer", lambda q, h, *rest: "Antwort."), \
                mock.patch.object(messlauf.time, "perf_counter", lambda: 0.0), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            messlauf.fuehre_aus(aus, (SID,), eval_fn=ev)
        with open(os.path.join(aus, "antworten.jsonl"), encoding="utf-8") as f:
            return f.read().splitlines(), [s["kategorie"] for s in saetze]

    @unittest.skip("devloop: REQ-ERGMB-13 herkunft im Messprotokoll")
    def test_req_ergmb_13_herkunft_und_wertung_je_buch(self):
        """[REQ-ERGMB-13] Ergaenzungs-Treffer (beta-buch, 12): bei Erwartung (beta-buch, 12) getroffen mit herkunft, bei (alpha-buch, 12) verfehlt; Zeile ohne Ergaenzungs-Treffer byte-gleich zum Anhaenge-Gegenstueck."""
        self.lege_an(self.BUECHER, self.inhalte(), self.ergs())
        self.golden(self.FRAGEN)
        data_y, index_y = self.gegenstueck(self.BUECHER, self.inhalte(), self.ergs(), bauen=False)
        self.golden(self.FRAGEN, data=data_y)
        zx, kx = self.messe(self.data, self.index, "lauf-x")
        zy, ky = self.messe(data_y, index_y, "lauf-y")
        self.assertEqual((len(zx), len(zy)), (3, 3))
        x1, x2, x3 = (json.loads(z) for z in zx)
        y1, y2, y3 = (json.loads(z) for z in zy)
        # Vorbedingung am Gegenstueck: Fragen 1/2 treffen (beta-buch, 12), aber keine (alpha-buch, 12); Frage 3 nicht
        for y in (y1, y2):
            self.assertIn({"buch_id": B, "seite": 12}, y["abgerufen"])
            self.assertNotIn({"buch_id": A, "seite": 12}, y["abgerufen"])
        self.assertNotIn({"buch_id": B, "seite": 12}, y3["abgerufen"])
        for x, y in ((x1, y1), (x2, y2)):
            self.assertEqual(x.get("herkunft"), ["ergaenzung" if a == {"buch_id": B, "seite": 12} else "knowledge"
                                                 for a in x["abgerufen"]])
            self.assertEqual(ohne(x, "herkunft"), y)
            self.assertNotIn("herkunft", y)
        self.assertEqual(list(x1), ["spiel_id", "frage_id", "frage", "antwort", "abgerufen", "herkunft", "scores",
                                    "entscheid", "probs", "t_antwort"])
        self.assertNotIn("herkunft", x3)
        self.assertEqual(zx[2], zy[2])                                   # byte-gleich
        self.assertEqual(kx, [rag.KAT_GETROFFEN, rag.KAT_VERFEHLT, rag.KAT_GETROFFEN])
        self.assertEqual(ky, kx)


# ===================================================================================
# E. Nicht-funktional
# ===================================================================================
class TestDatenStattCode(ErgMbBasis):
    NAMEN_A = {"sid": SID, "name": NAME, "buecher": (A, B), "titel": (TITEL[A], TITEL[B]),
               "fassungen": (FASSUNG[A], FASSUNG[B])}
    NAMEN_B = {"sid": "andere-runde", "name": "Andere Runde", "buecher": ("rot-heft", "gruen-heft"),
               "titel": ("Rotes Heft", "Gruenes Heft"), "fassungen": ("v7", "v8")}

    def szenario(self, n, tag):
        """Gleicher Inhalt unter anderen Bezeichnern; Ergebnis mit Platzhaltern statt Namen."""
        data, index = self.anderer_ort(tag)
        sid, name = n["sid"], n["name"]
        (b1, b2), (t1, t2), (f1, f2) = n["buecher"], n["titel"], n["fassungen"]
        buecher = [buch(b1, f1, t1), buch(b2, f2, t2, inhaltsarten=[(("Nachtrag",), "welt")])]
        inhalte = {b1: [dict(x, buch_id=b1) for x in alpha(sid, name)],
                   b2: [dict(x, buch_id=b2) for x in beta(sid, name)]}
        ergs = {b2: [dict(x, buch_id=b2, **({"fassung": f2} if "fassung" in x else {})) for x in erg_beta(sid)]}
        self.lege_an(buecher, inhalte, ergs, sid=sid, name=name, data=data)
        erg, ausgabe, _ = self.baue(None, data, index)

        def neutral(s):
            for alt_, neu_ in ((sid, "<SID>"), (name, "<NAME>"), (b1, "<B1>"), (b2, "<B2>"), (t1, "<T1>"),
                               (t2, "<T2>"), (f"({f1})", "(<F1>)"), (f"({f2})", "(<F2>)")):
                s = s.replace(alt_, neu_)
            return s
        chunks, embs = self.lade(sid, index=index)
        geladen = [({b1: "<B1>", b2: "<B2>"}[c["buch_id"]], {f1: "<F1>", f2: "<F2>"}[c["fassung"]], c["seite"],
                    c["inhaltsart"], c["text"], c.get("herkunft")) for c in chunks]
        suche = {}
        for frage in ("Feuer", "Wasser", "Erde"):
            hits = self.suche(frage, 4, sid=sid, index=index)
            suche[frage] = [(neutral(rag.fundstelle(h)), h["text"], round(s, 6), h.get("herkunft")) for h, s in hits]
        aus, _ = self.ask("Feuer", sid, data, index)
        return {"ausgabe": [neutral(z) for z in ausgabe], "geladen": geladen, "embs": embs.tobytes(), "suche": suche,
                "ask": neutral(aus)}

    @unittest.skip("devloop: REQ-ERGMB-14 Umbenennen aendert kein Ergebnis")
    def test_req_ergmb_14_umbenennen_aendert_kein_ergebnis(self):
        """[REQ-ERGMB-14] Gleicher Inhalt unter anderen spiel_id, buch_ids, Titeln und Fassungen: gleiche Index-Ausgabe, Haeppchen, Herkunft, Vektoren, Treffer und ask-Ausgabe (Namen durch Platzhalter ersetzt)."""
        a = self.szenario(self.NAMEN_A, "namen-a")
        b = self.szenario(self.NAMEN_B, "namen-b")
        self.assertIn("ergaenzung", [g[5] for g in a["geladen"]])
        self.assertIn(KENNZEICHEN, a["ask"])
        self.assertTrue(any("ergaenzung:" in z for z in a["ausgabe"]), a["ausgabe"])
        for schluessel in ("ausgabe", "geladen", "embs", "suche", "ask"):
            with self.subTest(teil=schluessel):
                self.assertEqual(a[schluessel], b[schluessel])

    @unittest.skip("devloop: REQ-ERGMB-14 eine Pruefung fuer Buch- und Bestands-Ergaenzung")
    def test_req_ergmb_14_eine_pruefung_fuer_beide_ergaenzungen(self):
        """[REQ-ERGMB-14] (auch REQ-ERGMB-2 Mutationsprobe) Jede Mutation ERG2a..ERG2h an der gemeinsamen Pruefung (test_mutationen) laesst auch den Fehler in der Buch-Ergaenzung durch -- kein zweiter Pruefweg."""
        import test_mutationen
        mutationen = {m[0].split()[0]: m for m in test_mutationen.MUTATIONEN if m[1] == "rag.py"}

        def mit(**felder):
            d = {"id": 4711, "spiel_id": SID, "buch_id": B, "seite": 21, "text": "Ein Pfeil ohne Ziel."}
            d.update(felder)
            return json.dumps(d, ensure_ascii=False)

        def gueltig(i, text="Ein Pfeil zeigt nach oben."):
            return json.dumps(ee(B, i, 21, text), ensure_ascii=False)

        def datei(kaputt):
            return "\n".join([gueltig(501), gueltig(502), kaputt, gueltig(504)]) + "\n"
        faelle = {"ERG2a": datei("[4711, 21]"), "ERG2b": datei(mit(spiel_id="anderes-spiel")),
                  "ERG2c": datei(mit(seite=0)), "ERG2c2": datei(mit(seite=True)), "ERG2d": datei(mit(text="   ")),
                  "ERG2e": datei(mit(id="4711")),
                  "ERG2f": "\n".join([gueltig(501), gueltig(4711, "Erster."), gueltig(503), gueltig(4711, "Zweiter.")]) + "\n",
                  "ERG2g": datei(mit(typ="Regel")), "ERG2h": ""}
        self.assertEqual(sorted(k for k in mutationen if k.startswith("ERG2")), sorted(faelle))
        with open(os.path.join(BASE, "rag.py"), encoding="utf-8") as f:
            quelle = f.read()
        for name, inhalt in faelle.items():
            with self.subTest(mutation=name):
                _, _, alt_, neu_ = mutationen[name][:4]
                self.assertIn(alt_, quelle, f"Muster von {name} fehlt in rag.py -- Mutation nachziehen")
                data, index = self.anderer_ort(f"mut-{name}")
                self.standard({}, data=data)
                self.schreibe_erg_roh(B, inhalt, data=data)
                pfad = self.erg_pfad(B, data=data)
                # unverfaelscht: die Buch-Ergaenzung wird abgelehnt
                with self.ort(data, index), self.assertRaises(rag.KonfigFehler) as ctx:
                    rag.aktualisiere_index([SID], ausgabe=lambda *_: None)
                self.assertTrue(nennt_pfad(str(ctx.exception), pfad), str(ctx.exception))
                # verfaelscht an der gemeinsamen Pruefung: dieselbe Datei geht durch (oder scheitert ohne Pruefmeldung)
                modul = lade_modul_aus_quelle(quelle.replace(alt_, neu_, 1), f"rag_mut_{name.lower()}",
                                              os.path.join(self.tmp.name, f"mut-code-{name}"))
                with mock.patch.multiple(modul, DATA_DIR=data, INDEX_PATH=index, OLLAMA="http://stub",
                                         EMBED_MODEL="bge-m3", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_BATCH=64,
                                         HYBRID=False, RERANK=False):
                    try:
                        modul.aktualisiere_index([SID], ausgabe=lambda *_: None)
                        meldung = ""
                    except Exception as e:      # noqa: BLE001 -- jede Meldung zaehlt, auch ein Folgefehler
                        meldung = str(e)
                self.assertFalse(nennt_pfad(meldung, pfad),
                                 f"{name}: die Buch-Ergaenzung wird trotz verfaelschter gemeinsamer Pruefung "
                                 f"abgelehnt -- zweiter Pruefweg? {meldung}")


class TestPerformance(ErgMbBasis):
    """REQ-ERGMB-15: Laden + Vektorsuche je Frage, 5 Buecher / 3.000 Haeppchen (300 aus Ergaenzungen in 3 Buechern),
    1.024 Dimensionen, Filter und Fassungsregel aktiv. Ausgabe: typisch (Median) und Maximum ueber 200 Fragen."""
    DIM = 1024
    REGELN = {"regel": {"massgeblich": ["alpha"], "gekennzeichnet": {"beta": HINWEIS}}}
    FASSUNGEN = ("alpha", "alpha", "beta", "gamma", "gamma")

    def setUp(self):
        super().setUp()

        def zufall(texte_):
            out = []
            for t in texte_:
                seed = int.from_bytes(hashlib.sha256(t.encode()).digest()[:8], "little")
                out.append(np.random.default_rng(seed).standard_normal(self.DIM).astype(np.float32))
            return np.array(out, dtype=np.float32)
        p = mock.patch.object(rag, "embed", zufall)
        p.start()
        self.addCleanup(p.stop)

    def lege_messbestand_an(self, mit_ergaenzung):
        self.bestand([buch(f"buch{i}", f, f"Testbuch {i}", inhaltsarten=[(("Welt",), "welt")])
                      for i, f in enumerate(self.FASSUNGEN)], self.REGELN)
        mit_erg = (0, 2, 3) if mit_ergaenzung else ()
        for i in range(5):
            n_buch = 500 if i in mit_erg else 600
            self.schreibe_buch(f"buch{i}", [eintrag(f"buch{i}", j, j // 3 + 1, f"Regeltext {i}-{j} " * 8,
                                                    ("Welt",) if j % 2 else ("Regeln",)) for j in range(n_buch)])
            if i in mit_erg:
                self.schreibe_erg(f"buch{i}", [ee(f"buch{i}", 9000 + j, j // 3 + 1, f"Nachtragstext {i}-{j} " * 6,
                                                  abschnittspfad=["Welt"] if j % 2 else ["Regeln"]) for j in range(100)])

    @staticmethod
    def miss(fn, n=200):
        fn(-1)
        zeiten = []
        for i in range(n):
            t = time.perf_counter()
            fn(i)
            zeiten.append((time.perf_counter() - t) * 1000)
        return statistics.median(zeiten), max(zeiten)

    @staticmethod
    def miss_paar(fa, fb, n=200):
        """Eine Wiederholung: fa und fb abwechselnd (Reihenfolge je Frage getauscht), GC aus."""
        fa(-1)
        fb(-1)
        ta, tb = [], []
        gc.collect()
        gc.disable()
        try:
            for i in range(n):
                for f, t in (((fa, ta), (fb, tb)) if i % 2 == 0 else ((fb, tb), (fa, ta))):
                    s = time.perf_counter()
                    f(i)
                    t.append((time.perf_counter() - s) * 1000)
        finally:
            gc.enable()
        return ta, tb

    @unittest.skip("devloop: REQ-ERGMB-15 typisch 15 ms, Maximum 45 ms mit Ergaenzungen")
    def test_req_ergmb_15_mit_ergaenzung_typisch_15_max_45_ms(self):
        """[REQ-ERGMB-15] 5 Buecher, 3.000 Haeppchen davon 300 aus Ergaenzungen (3 Buecher), 1.024 Dim., Filter + Fassungsregel: typisch <= 15 ms, Maximum <= 45 ms."""
        self.lege_messbestand_an(True)
        self.baue()
        con = rag.oeffne_index(self.index)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("SELECT count(*) FROM chunks WHERE spiel_id=?", (SID,)).fetchone()[0], 3000)
        self.assertEqual(con.execute("SELECT count(*) FROM chunks WHERE spiel_id=? AND herkunft=?",
                                     (SID, "ergaenzung")).fetchone()[0], 300)
        filt = {"sprache": "de"}
        hits = rag.retrieve("Frage 0", k=4, spiel_id=SID, index=con, filter=filt)
        self.assertEqual(len(hits), 4)
        self.assertTrue(all(not (h["fassung"] == "gamma" and h["inhaltsart"] == "regel") for h, _ in hits))
        typ, mx = self.miss(lambda i: rag.retrieve(f"Frage {i}", k=4, spiel_id=SID, index=con, filter=filt))
        print(f"\n  REQ-ERGMB-15 mit Ergaenzung (3000 Haeppchen, 300 Ergaenzung, 1024 Dim.): typisch {typ:.2f} ms, "
              f"max {mx:.2f} ms")
        self.assertLessEqual(typ, 15.0)
        self.assertLessEqual(mx, 45.0)

    @unittest.skip("devloop: REQ-ERGMB-15 ohne Ergaenzung nicht langsamer als e1c0672")
    def test_req_ergmb_15_ohne_ergaenzung_hoechstens_20_prozent_ueber_e1c0672(self):
        """[REQ-ERGMB-15] Mehr-Buecher-Bestand ohne Ergaenzung (3.000 Haeppchen): typisch <= 1,2 x e1c0672; Median der 5 Maxima <= 1,2 x Median der Basis."""
        self.lege_messbestand_an(False)
        self.baue()
        con = rag.oeffne_index(self.index)
        self.addCleanup(con.close)
        basis = lade_basis_modul("rag.py", "rag_vor_ergmb_perf", os.path.join(self.tmp.name, "basis"))
        filt = {"sprache": "de"}
        with mock.patch.multiple(basis, embed=rag.embed, CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_MODEL="bge-m3",
                                 HYBRID=False, RERANK=False, OLLAMA="http://stub"):
            def alt(i):
                return basis.retrieve(f"Frage {i}", k=4, spiel_id=SID, index=con, filter=filt)

            def neu(i):
                return rag.retrieve(f"Frage {i}", k=4, spiel_id=SID, index=con, filter=filt)
            for i in range(3):          # gleiche Treffer -- sonst waere der Vergleich keiner
                self.assertEqual([(ohne(h, "chunk_id"), round(s, 6)) for h, s in neu(i)],
                                 [(ohne(h, "chunk_id"), round(s, 6)) for h, s in alt(i)])
            zeiten_a, zeiten_n, maxima_a, maxima_n = [], [], [], []
            for w in range(5):
                if w % 2 == 0:
                    ta, tn = self.miss_paar(alt, neu)
                else:
                    tn, ta = self.miss_paar(neu, alt)
                zeiten_a += ta
                zeiten_n += tn
                maxima_a.append(max(ta))
                maxima_n.append(max(tn))
        typ_a, typ_n = statistics.median(zeiten_a), statistics.median(zeiten_n)
        max_a, max_n = statistics.median(maxima_a), statistics.median(maxima_n)
        print(f"\n  REQ-ERGMB-15 ohne Ergaenzung (3000 Haeppchen, 1024 Dim., 5 x 200 Fragen): Basis typisch {typ_a:.2f} ms, "
              f"Maxima {[round(m, 2) for m in maxima_a]} (Median {max_a:.2f}); neu typisch {typ_n:.2f} ms, "
              f"Maxima {[round(m, 2) for m in maxima_n]} (Median {max_n:.2f})")
        self.assertLessEqual(typ_n, 1.2 * typ_a)
        self.assertLessEqual(max_n, 1.2 * max_a)


if __name__ == "__main__":
    unittest.main(verbosity=2)
