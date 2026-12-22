#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Heft direkt als Buch einlesen, auch als Doppelseiten (Spec .specify/specs/ingest-buch/spec.md,
REQ-INGB-1 bis -17).

    python test_ingest_buch.py

Spec-Station: jeder Test ist einzeln mit @unittest.skip("devloop: REQ-INGB-<n> ...") markiert und
traegt die REQ-ID im Namen (test_req_ingb_<n>_...) und in der ersten Docstring-Zeile. implement
entfernt NUR das skip.

Geprueft wird die WIRKUNG: geschriebene Buchdateien, Index-Zeilen, Kandidaten der Suche, was beim
Modell ankommt (requests.post-Attrappe zaehlt jeden Aufruf), Abbrueche (KonfigFehler) und die
Konsolenausgabe -- nie der Quelltext.

Ohne Docling, ohne Ollama, ohne Netz: Docling ist eine Attrappe (Elemente mit prov/bbox/page_no,
Klassennamen wie Docling), jeder Modell- und Embedding-Aufruf geht an requests.post (ersetzt).
PDFs entstehen im Test mit pymupdf (Seiten in vorgegebener Groesse, Seitenlabels, eine schwarz
gefuellte Haelfte); pymupdf ist Pflicht (REQ-INGB-14, A24), der Bildtest rendert echt.
Testdaten synthetisch: Bestand "testwelt", Buecher "alpha-buch"/"beta-buch" (REQ-INGB-14).

Vom Test erwartete Schnittstellen (aus der Spec, Namen dort festgelegt):
  auto_ingest.main([<pdf>], "--spiel-id", <spiel_id>, "--buch-id", <buch_id>, ["--ueberschreiben"])
      Ziel data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl; Fehler als rag.KonfigFehler
      (__main__: "ABBRUCH: ...", Exit != 0)
  spiel.json, Buchdeklaration "seitenzahlen":
      {"quelle": "labels" | "versatz" (+ "versatz") | "seitenfolge" (+ "seitenfolge": [[..], ..])
                 | "faltung" (+ "faltung": "umschlag-vorn" | "fortlaufend" | "einzelseiten"),
       "kontrollpunkte": {...}, "gedruckte_pruefen": bool, "zuordnung_beleg": str}
      Buchdeklaration "typ_filter": [<typ>, ...]
  Eintrag der Buchdatei: id, seite, seite_pdf, route, text, spiel, spiel_id, buch_id (+ haelfte
      "links"/"rechts" auf Doppelseiten)
  classify.main([<spiel_id>, <buch_id>])
  Meldungen: "PDF-Seite <n>" fuer die betroffene PDF-Seite (wie im Detektor von REQ-INGB-9);
      Pruefstatus "bestätigt"/"ungeprüft" (auch ASCII "bestaetigt"/"ungeprueft" zugelassen)
REQ-INGB-13/-17: Vergleich gegen den Code von main bdc308f (ALT_COMMIT), per git show im selben Lauf
in ein Temp-Verzeichnis geladen -- der echte alte Code, keine Nachbildung.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import httpx
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis
import rag  # noqa: E402
import auto_ingest  # noqa: E402
import classify  # noqa: E402
import einlesen  # noqa: E402
import openwebui_pipe as op  # noqa: E402
import pymupdf  # noqa: E402  -- Pflicht (A24); fehlt es, ist der Bildtest rot
from docling_attrappe import Label, BoundingBox, CoordOrigin, Prov  # noqa: E402
from test_openwebui_pipe import sammle, ollama_ndjson  # noqa: E402

SID, NAME = "testwelt", "Testwelt"
A, B = "alpha-buch", "beta-buch"
QUER, HOCH, QUADRAT = (1000.0, 500.0), (500.0, 1000.0), (500.0, 500.0)
BELEG = "Aufbau geprüft"
FOLGE = [[4, 1], [2, 3]]
BEST = r"best(ä|ae)tigt"
UNGEPR = r"ungepr(ü|ue)ft"
LUECKE = r"L(ü|ue)cke"
TABELLE = "| Feld | Wert |\n| --- | --- |\n| Eintrag | 3 |"
VISION_ANTWORT = "Feld A: Wert 3\nFeld B: Wert 4"
# Letzter Stand vor dieser Spec (main bdc308f, in der Spec genannt). Fest, nicht "HEAD von main".
ALT_COMMIT = "bdc308fc5a193c0aa1c07cddcb89bcd3f0c60f94"


# ===================================================================================
# Docling-Attrappe mit Lagen (nach der Docling-API wie docling_attrappe.py)
# ===================================================================================
class TextItem:
    """Docling-Textelement. x = (linke, rechte Kante) als Anteil der Seitenbreite; die Lage wird wie bei
    Docling als bbox mit Ursprung unten links gespeichert, sobald das Dokument die Seitengroesse kennt."""

    def __init__(self, text, seite, x=(0.1, 0.3), label="text", mit_prov=True, mit_bbox=True):
        self.text, self.label = text, Label(label)
        self.seite, self.x, self.mit_prov, self.mit_bbox = seite, x, mit_prov, mit_bbox
        self.prov = []

    def setze_lage(self, groessen):
        if not self.mit_prov:
            self.prov = []
            return
        breite, hoehe = groessen[self.seite - 1]
        bbox = None
        if self.mit_bbox:
            bbox = BoundingBox(self.x[0] * breite, hoehe - 20, self.x[1] * breite, hoehe - 40,
                               CoordOrigin.BOTTOMLEFT)
        self.prov = [Prov(self.seite, bbox)]


class TableItem(TextItem):
    """Klassenname wie Docling (die Weiche in auto_ingest.py)."""

    def __init__(self, markdown, seite, x=(0.1, 0.3)):
        super().__init__("", seite, x, label="table")
        self._markdown = markdown

    def export_to_markdown(self, doc=None):
        return self._markdown


def fragmente(seite, x, n=None, praefix="frag"):
    """n Fragment-Elemente (Standard: eins ueber FRAGMENT_THRESHOLD) auf einer Seite bzw. Haelfte."""
    n = auto_ingest.FRAGMENT_THRESHOLD + 1 if n is None else n
    return [TextItem(f"{praefix}{seite}-{i}", seite, x) for i in range(n)]


LINKS, RECHTS = (0.1, 0.4), (0.6, 0.9)


def bogen(*extra):
    """Doppelseiten-Aufbau aus REQ-INGB-5: zwei Querformat-Seiten, je ein Element links und rechts."""
    return [TextItem("Marke-L1", 1, LINKS), TextItem("Marke-R1", 1, RECHTS),
            TextItem("Marke-L2", 2, LINKS), TextItem("Marke-R2", 2, RECHTS), *extra]


class Dokument:
    def __init__(self, elemente, groessen):
        for e in elemente:
            e.setze_lage(groessen)
        self.elemente = list(elemente)
        self.pages = {i + 1: types.SimpleNamespace(page_no=i + 1, size=types.SimpleNamespace(width=w, height=h))
                      for i, (w, h) in enumerate(groessen)}

    def iterate_items(self, *a, **k):
        for e in self.elemente:
            yield e, 1

    def num_pages(self):
        return len(self.pages)


def konverter(doc, aufrufe, fehler=None):
    class DocumentConverter:
        def __init__(self, *a, **k):
            pass

        def convert(self, source, *a, **k):
            aufrufe.append(str(source))
            if fehler is not None:
                raise fehler
            return types.SimpleNamespace(document=doc)
    return DocumentConverter


# ===================================================================================
# Netz-Attrappe: Verbalisierung (/api/chat), Klassifikation (/api/chat), Vision (/api/generate), Embedding
# ===================================================================================
class _Antwort:
    def __init__(self, daten):
        self._daten = daten

    def raise_for_status(self):
        pass

    def json(self):
        return self._daten


def vektor(text):
    t = text.lower()
    return [1.0 + len(t) % 5, float(t.count("e")), float(t.count("a")), 0.5]


class Netz:
    """requests.post-Attrappe: zaehlt jeden Modellaufruf (chat/generate) und jeden eingebetteten Text."""

    def __init__(self):
        self.aufrufe = []          # [(art, json)] art = "chat" | "generate"
        self.eingebettet = []
        self.vision_fehler_ab = None

    def __call__(self, url, json=None, timeout=None, **k):
        if url.endswith("/api/embed"):
            self.eingebettet.extend(json["input"])
            return _Antwort({"embeddings": [vektor(t) for t in json["input"]]})
        if url.endswith("/api/chat"):
            self.aufrufe.append(("chat", json))
            system, user = json["messages"][0]["content"], json["messages"][-1]["content"]
            if system == classify.PROMPT:
                inhalt = "flavor" if "stimmung" in user.lower() else "regel"
            else:
                inhalt = "Verbalisiert: " + " ".join(user.split())[:80]
            return _Antwort({"message": {"content": inhalt}})
        if url.endswith("/api/generate"):
            self.aufrufe.append(("generate", json))
            n = sum(1 for a, _ in self.aufrufe if a == "generate")
            if self.vision_fehler_ab is not None and n >= self.vision_fehler_ab:
                raise RuntimeError("Vision-Modell nicht erreichbar (Attrappe)")
            return _Antwort({"response": VISION_ANTWORT})
        raise AssertionError(f"unerwartete URL {url}")

    def art(self, art):
        return [j for a, j in self.aufrufe if a == art]


# ===================================================================================
# Daten
# ===================================================================================
def buch(bid, sprache, quelle, seitenzahlen, **extra):
    d = {"buch_id": bid, "titel": f"Titel {bid}", "fassung": bid.split("-")[0], "sprache": sprache,
         "quelle": quelle, "inhaltsart": "regel"}
    if seitenzahlen is not None:
        d["seitenzahlen"] = seitenzahlen
    d.update(extra)
    return d


VERSATZ0 = {"quelle": "versatz", "versatz": 0}


def doppel(folge=None, beleg=BELEG, **extra):
    d = {"quelle": "seitenfolge", "seitenfolge": FOLGE if folge is None else folge}
    if beleg is not None:
        d["zuordnung_beleg"] = beleg
    d.update(extra)
    return d


def faltung(wert, beleg=BELEG, **extra):
    d = {"quelle": "faltung", "faltung": wert}
    if beleg is not None:
        d["zuordnung_beleg"] = beleg
    d.update(extra)
    return d


def eintrag(bid, i, seite, text, typ=None, sid=SID, name=NAME):
    """Eintrag einer Buchdatei im Format von REQ-INGB-1 (fuer Index-/classify-Tests von Hand geschrieben)."""
    d = {"id": i, "seite": seite, "seite_pdf": seite, "route": "text-roh", "text": text, "spiel": name,
         "spiel_id": sid, "buch_id": bid}
    if typ is not None:
        d["typ"], d["typ_antwort"] = typ, typ
    return d


def lies(pfad):
    with open(pfad, encoding="utf-8") as f:
        return [json.loads(z) for z in f if z.strip()]


def roh(pfad):
    with open(pfad, "rb") as f:
        return f.read()


def zeilen_von(eintraege):
    """Alle Textzeilen der Eintraege (text-roh fasst die Elemente einer Einheit zeilenweise zusammen)."""
    return [z for e in eintraege for z in e["text"].splitlines()]


class BuchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "data")
        self.pdfs = os.path.join(self.tmp.name, "pdfs")
        os.makedirs(self.pdfs)
        self.index = os.path.join(self.data, "index.sqlite")
        self.know = os.path.join(self.tmp.name, "knowledge.jsonl")
        self.netz = Netz()
        self.docling = []
        self.ausgabe = ""
        patches = [mock.patch("requests.post", side_effect=self.netz),
                   mock.patch.multiple(rag, DATA_DIR=self.data, INDEX_PATH=self.index, PDF_DIR=self.pdfs,
                                       OLLAMA="http://stub", EMBED_MODEL="bge-m3", CHUNK_SIZE=400,
                                       CHUNK_OVERLAP=150, EMBED_BATCH=64, HYBRID=False, RERANK=False,
                                       CANDIDATES=20),
                   mock.patch.object(auto_ingest, "KNOW", self.know),
                   mock.patch.object(classify, "KNOW", self.know),
                   mock.patch.dict(os.environ)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("DROP_TYPES", None)

    # ---------- Daten ----------
    def bestand(self, beta=VERSATZ0, alpha=VERSATZ0, buecher=None, beta_extra=None, sid=SID, name=NAME):
        if buecher is None:
            buecher = [buch(A, "de", "alpha.pdf", alpha), buch(B, "en", "beta.pdf", beta, **(beta_extra or {}))]
        verz = os.path.join(self.data, sid)
        os.makedirs(verz, exist_ok=True)
        meta = {"spiel_id": sid, "name": name, "aliase": [], "sprache": "de", "quelle_pdf": None,
                "buecher": buecher}
        with open(os.path.join(verz, "spiel.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        return meta

    def pdf(self, groessen, name="beta.pdf", schwarz_links=False, labels=None):
        pfad = os.path.join(self.pdfs, name)
        doc = pymupdf.open()
        for w, h in groessen:
            seite = doc.new_page(width=w, height=h)
            if schwarz_links:
                seite.draw_rect(pymupdf.Rect(0, 0, w / 2, h), color=(0, 0, 0), fill=(0, 0, 0))
        if labels:
            doc.set_page_labels(labels)
        doc.save(pfad)
        doc.close()
        return pfad

    def buchdatei(self, bid=B, sid=SID):
        return os.path.join(self.data, sid, "buecher", bid, "knowledge.jsonl")

    def schreibe_buch(self, bid, eintraege, sid=SID):
        pfad = self.buchdatei(bid, sid)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        rag.schreibe_jsonl(pfad, eintraege)
        return pfad

    def eintraege(self, bid=B, sid=SID):
        return lies(self.buchdatei(bid, sid))

    def stand(self, wurzel=None):
        """{relativer Pfad: sha256 | "<verz>"} aller Dateien und Verzeichnisse (ohne Index-Dateien)."""
        wurzel = wurzel or self.data
        out = {}
        for w, verz, dateien in os.walk(wurzel):
            for d in verz:
                out[os.path.relpath(os.path.join(w, d), wurzel) + "/"] = "<verz>"
            for d in dateien:
                if d.startswith("index.sqlite"):
                    continue
                p = os.path.join(w, d)
                out[os.path.relpath(p, wurzel)] = hashlib.sha256(roh(p)).hexdigest()
        return out

    def modell(self):
        return [a for a in self.netz.aufrufe if a[0] in ("chat", "generate")]

    # ---------- Ablauf ----------
    def lauf(self, argv, elemente, groessen, fehler=None):
        """auto_ingest.main mit Docling-Attrappe (gezaehlt in self.docling); Ausgabe in self.ausgabe."""
        klasse = konverter(Dokument(list(elemente), list(groessen)), self.docling, fehler)
        dc = types.ModuleType("docling.document_converter")
        dc.DocumentConverter = klasse
        dl = types.ModuleType("docling")
        dl.document_converter = dc
        puffer = io.StringIO()
        try:
            with mock.patch.object(auto_ingest, "DocumentConverter", klasse), \
                    mock.patch.dict(sys.modules, {"docling": dl, "docling.document_converter": dc}), \
                    contextlib.redirect_stdout(puffer):
                auto_ingest.main(list(argv))
        finally:
            self.ausgabe = puffer.getvalue()
        return self.ausgabe

    def buchlauf(self, seitenzahlen, groessen, elemente, extra=(), beta_extra=None, pdf_kw=None, fehler=None):
        """Bestand anlegen, PDF fuer beta-buch erzeugen, beta-buch ueber den Buch-Weg einlesen."""
        self.bestand(beta=seitenzahlen, beta_extra=beta_extra)
        pdf = self.pdf(groessen, **(pdf_kw or {}))
        return self.lauf([pdf, "--spiel-id", SID, "--buch-id", B, *extra], elemente, groessen, fehler)

    def abbruch_vor_docling(self, argv, elemente=(), groessen=(QUER,)):
        """KonfigFehler, bevor Docling oder ein Modell gerufen wird; unter data/ aendert sich nichts."""
        self.docling.clear()
        self.netz.aufrufe.clear()
        vorher = self.stand()
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.lauf(argv, list(elemente), groessen)
        self.assertEqual(self.docling, [], "Docling vor der Vorbedingung gerufen")
        self.assertEqual(self.modell(), [])
        self.assertEqual(self.stand(), vorher)
        return str(ctx.exception)

    def abbruch_nach_docling(self, argv, elemente, groessen):
        """KonfigFehler nach Docling, vor jedem Modellaufruf; keine Buchdatei veraendert/angelegt."""
        self.docling.clear()
        self.netz.aufrufe.clear()
        vorher = self.stand()
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.lauf(argv, list(elemente), groessen)
        self.assertEqual(len(self.docling), 1)
        self.assertEqual(self.modell(), [], "Modell vor der Pruefung gerufen")
        self.assertEqual(self.stand(), vorher)
        return str(ctx.exception)

    def argv(self, *extra, bid=B, pdf_name="beta.pdf"):
        return [os.path.join(self.pdfs, pdf_name), "--spiel-id", SID, "--buch-id", bid, *extra]

    # ---------- Index ----------
    def baue(self, ids=(SID,)):
        vorher = len(self.netz.eingebettet)
        zeilen = []
        erg = rag.aktualisiere_index(list(ids), ausgabe=zeilen.append)
        return erg, zeilen, self.netz.eingebettet[vorher:]

    def oeffne(self):
        con = rag.oeffne_index(rag.INDEX_PATH)
        self.addCleanup(con.close)
        return con

    def zeilen(self, pfad=None, sid=SID):
        con = sqlite3.connect(pfad or self.index)
        try:
            return con.execute("SELECT buch_id, fassung, sprache, seite, seite_pdf, typ, text FROM chunks "
                               "WHERE spiel_id=? ORDER BY pos", (sid,)).fetchall()
        finally:
            con.close()

    def pipe(self, top_k):
        p = op.Pipe()
        p.valves = op.Pipe.Valves(RAG_DIR=BASE, INDEX_PATH=self.index, OLLAMA_URL="http://stub", TOP_K=top_k,
                                  DROP_TYPES="", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_MODEL="bge-m3")
        self.llm_bekam = []

        def handler(req):
            self.llm_bekam.append(json.loads(req.content))
            return httpx.Response(200, text=ollama_ndjson("Ant", "wort"))
        echter_client = httpx.AsyncClient
        patch = mock.patch.object(op.httpx, "AsyncClient",
                                  lambda **kw: echter_client(transport=httpx.MockTransport(handler), **kw))
        patch.start()
        self.addCleanup(patch.stop)
        return p

    def frage_pipe(self, p, text):
        return "".join(sammle(p.pipe({"messages": [{"role": "user", "content": text}],
                                      "regelfrage": {"spiel": NAME}})))

    # ---------- Ausgabe ----------
    def einheitenzeilen(self):
        """Zeilen der Ausgabe, die eine Doppelseiten-Einheit beschreiben (Haelfte und Pruefstatus)."""
        return [z for z in self.ausgabe.splitlines()
                if re.search(r"\b(links|rechts)\b", z) and re.search(f"{BEST}|{UNGEPR}", z)]


# ===================================================================================
# A. Aufruf, Ziel, Schutz
# ===================================================================================
class TestBuchWeg(BuchTest):
    def einlesen_beta(self):
        self.bestand()
        groessen = [QUADRAT, QUADRAT]
        pdf = self.pdf(groessen)
        el = [TableItem(TABELLE, 1), TextItem("Regeltext eins.", 1), *fragmente(2, (0.1, 0.9))]
        self.lauf([pdf, "--spiel-id", SID, "--buch-id", B], el, groessen)
        return self.eintraege(B)

    @unittest.skip("devloop: REQ-INGB-1 Buchdatei mit allen Feldern")
    def test_req_ingb_1_buchdatei_mit_allen_feldern(self):
        """[REQ-INGB-1] --spiel-id testwelt --buch-id beta-buch -> Buchdatei; jeder Eintrag mit id, seite, seite_pdf, route, text, spiel, spiel_id, buch_id; Routen wie auf dem Altbestand-Weg."""
        eintraege = self.einlesen_beta()
        self.assertTrue(eintraege)
        self.assertEqual([e["id"] for e in eintraege], list(range(1, len(eintraege) + 1)))
        for e in eintraege:
            for feld in ("id", "seite", "seite_pdf", "route", "text", "spiel", "spiel_id", "buch_id"):
                self.assertIn(feld, e, e)
            self.assertEqual((e["spiel"], e["spiel_id"], e["buch_id"]), (NAME, SID, B))
            self.assertEqual(e["seite"], e["seite_pdf"])                       # versatz 0
        routen = {s: {e["route"] for e in eintraege if e["seite_pdf"] == s} for s in (1, 2)}
        self.assertEqual(routen, {1: {"table", "text-roh"}, 2: {"vision"}})
        self.assertIn("Regeltext eins.", [e["text"] for e in eintraege if e["route"] == "text-roh"])
        self.assertEqual(sorted(e["text"] for e in eintraege if e["route"] == "vision"),
                         ["Feld A: Wert 3", "Feld B: Wert 4"])
        self.assertFalse(os.path.exists(rag.knowledge_pfad(SID)), "Altbestand-Datei angelegt")
        self.assertFalse(os.path.exists(self.buchdatei(A)), "anderes Buch angelegt")

    @unittest.skip("devloop: REQ-INGB-1 Sprache des Buchs in Verbalisierung und Vision")
    def test_req_ingb_1_sprache_des_buchs(self):
        """[REQ-INGB-1] beta-buch (en) im Bestand mit sprache de: Verbalisierung und Vision-Prompt in der Sprache des Buchs, Vision nennt den Bestandsnamen (A14)."""
        self.einlesen_beta()
        verb = self.netz.art("chat")
        self.assertEqual(len(verb), 1)
        self.assertEqual(verb[0]["messages"][0]["content"], auto_ingest.verb_prompt("en"))
        vision = self.netz.art("generate")
        self.assertEqual(len(vision), 1)
        self.assertEqual(vision[0]["prompt"], rag.vision_prompt(NAME, "en"))
        self.assertIn("Antworte auf Englisch", vision[0]["prompt"])

    @unittest.skip("devloop: REQ-INGB-1 Index nimmt die Buchdatei an")
    def test_req_ingb_1_index_und_lade_spiel(self):
        """[REQ-INGB-1] Danach meldet rag.py index testwelt 'beta-buch: neu (n Haeppchen)' mit n >= Eintraege, ohne KonfigFehler; lade_spiel liefert beta-buch-Haeppchen mit den Seiten der Buchdatei."""
        eintraege = self.einlesen_beta()
        self.schreibe_buch(A, [eintrag(A, 1, 1, "Alphatext eins.")])
        _, zeilen, _ = self.baue()
        treffer = [re.search(rf"{B}: neu \((\d+) Haeppchen\)", z) for z in zeilen]
        treffer = [t for t in treffer if t]
        self.assertEqual(len(treffer), 1, zeilen)
        self.assertGreaterEqual(int(treffer[0].group(1)), len(eintraege))
        chunks, _ = rag.lade_spiel(self.oeffne(), SID)
        beta = [c for c in chunks if c["buch_id"] == B]
        self.assertTrue(beta)
        self.assertEqual({c["seite"] for c in beta}, {e["seite"] for e in eintraege})

    @unittest.skip("devloop: REQ-INGB-1 ohne <pdf> gilt pdfs/<quelle> des Buchs")
    def test_req_ingb_1_ohne_pdf_gilt_quelle_des_buchs(self):
        """[REQ-INGB-1] Ohne <pdf> liest die Strecke pdfs/<quelle> des Buchs (wie einlesen.py), nicht irgendein PDF."""
        self.bestand()
        self.pdf([QUADRAT], name="alpha.pdf")
        beta = self.pdf([QUADRAT], name="beta.pdf")
        self.lauf(["--spiel-id", SID, "--buch-id", B], [TextItem("Betatext.", 1)], [QUADRAT])
        self.assertEqual(len(self.docling), 1)
        self.assertTrue(os.path.samefile(self.docling[0], beta), self.docling)
        self.assertEqual([e["text"] for e in self.eintraege(B)], ["Betatext."])


class TestVorbedingungen(BuchTest):
    EL = [TableItem(TABELLE, 1), TextItem("Text.", 1)]

    @unittest.skip("devloop: REQ-INGB-2 Fall 1 Bestand fehlt")
    def test_req_ingb_2_fall1_bestand_fehlt(self):
        """[REQ-INGB-2] Fall 1: kein spiel.json -> KonfigFehler vor Docling, nichts geschrieben."""
        self.pdf([QUADRAT])
        self.abbruch_vor_docling(self.argv(), self.EL, [QUADRAT])
        self.assertFalse(os.path.exists(os.path.join(self.data, SID)))

    @unittest.skip("devloop: REQ-INGB-2 Fall 2 Altbestand")
    def test_req_ingb_2_fall2_altbestand(self):
        """[REQ-INGB-2] Fall 2: spiel.json ohne buecher -> KonfigFehler vor Docling; Meldung: Buch-Weg braucht Mehr-Buecher-Bestand, Umstellung von Hand; spiel.json byte-gleich."""
        rag.lege_spiel_an(NAME, SID)
        self.pdf([QUADRAT])
        msg = self.abbruch_vor_docling(self.argv(), self.EL, [QUADRAT])
        self.assertRegex(msg, r"(?i)mehr-b(ü|ue)cher")
        self.assertRegex(msg, r"(?i)von hand")

    @unittest.skip("devloop: REQ-INGB-2 Abbruch als ABBRUCH und Exit != 0")
    def test_req_ingb_2_abbruch_ueber_main_mit_exit(self):
        """[REQ-INGB-2] Aufruf als Skript (Altbestand, Fall 2): Ausgabe 'ABBRUCH: ...', Exit != 0, Docling nicht gerufen."""
        rag.lege_spiel_an(NAME, SID)
        pdf = self.pdf([QUADRAT])
        vorher = self.stand()
        klasse = konverter(Dokument(list(self.EL), [QUADRAT]), self.docling)
        dc = types.ModuleType("docling.document_converter")
        dc.DocumentConverter = klasse
        dl = types.ModuleType("docling")
        dl.document_converter = dc
        with mock.patch.dict(sys.modules, {"docling": dl, "docling.document_converter": dc}), \
                mock.patch.object(sys, "argv", ["auto_ingest.py", pdf, "--spiel-id", SID, "--buch-id", B]), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            runpy.run_path(os.path.join(BASE, "auto_ingest.py"), run_name="__main__")
        self.assertIsInstance(ctx.exception.code, str)
        self.assertTrue(ctx.exception.code.startswith("ABBRUCH: "), ctx.exception.code)
        self.assertEqual(self.docling, [])
        self.assertEqual(self.stand(), vorher)

    @unittest.skip("devloop: REQ-INGB-2 Fall 3 buch_id kein Slug oder nicht deklariert")
    def test_req_ingb_2_fall3_buch_id(self):
        """[REQ-INGB-2] Fall 3: --buch-id kein Slug oder nicht deklariert -> KonfigFehler vor Docling, Meldung nennt alpha-buch und beta-buch."""
        self.bestand()
        self.pdf([QUADRAT])
        for bid in ("Beta Buch", "gamma-buch"):
            with self.subTest(bid=bid):
                msg = self.abbruch_vor_docling(self.argv(bid=bid), self.EL, [QUADRAT])
                self.assertIn(A, msg)
                self.assertIn(B, msg)
        self.assertFalse(os.path.exists(os.path.join(self.data, SID, "buecher", "gamma-buch")))

    @unittest.skip("devloop: REQ-INGB-2 Fall 4 Buchdeklaration verletzt pruefe_buecher")
    def test_req_ingb_2_fall4_deklaration_ungueltig(self):
        """[REQ-INGB-2] Fall 4: Buchdeklaration verletzt rag.pruefe_buecher (Sprache unbekannt, Titel fehlt) -> KonfigFehler vor Docling."""
        self.pdf([QUADRAT])
        for kaputt in ({"sprache": "xx"}, {"titel": ""}):
            with self.subTest(kaputt=kaputt):
                b = buch(B, "en", "beta.pdf", VERSATZ0)
                b.update(kaputt)
                self.bestand(buecher=[buch(A, "de", "alpha.pdf", VERSATZ0), b])
                self.abbruch_vor_docling(self.argv(), self.EL, [QUADRAT])

    @unittest.skip("devloop: REQ-INGB-2 Fall 5 seitenzahlen, faltung, zuordnung_beleg ungueltig")
    def test_req_ingb_2_fall5_seitenzahlen_ungueltig(self):
        """[REQ-INGB-2] Fall 5: seitenzahlen fehlt, quelle unbekannt, faltung unbekannt, zuordnung_beleg keine nicht leere Zeichenkette -> KonfigFehler vor Docling."""
        faelle = [("seitenzahlen fehlt", None, [QUADRAT]),
                  ("quelle unbekannt", {"quelle": "raten"}, [QUADRAT]),
                  ("faltung unbekannt", faltung("zickzack"), [QUER]),
                  ("beleg leer", doppel([[2, 1]], beleg=""), [QUER]),
                  ("beleg leerraum", doppel([[2, 1]], beleg="  \t"), [QUER]),
                  ("beleg zahl", doppel([[2, 1]], beleg=3), [QUER]),
                  ("beleg liste", doppel([[2, 1]], beleg=["Aufbau"]), [QUER])]
        for name, sz, groessen in faelle:
            with self.subTest(name):
                self.bestand(beta=sz)
                self.pdf(groessen)
                self.abbruch_vor_docling(self.argv(), [TextItem("L", 1, LINKS), TextItem("R", 1, RECHTS)],
                                         groessen)

    @unittest.skip("devloop: REQ-INGB-2 Fall 6 --spiel/--sprache/--aliase mit --buch-id")
    def test_req_ingb_2_fall6_spieloptionen_mit_buch_id(self):
        """[REQ-INGB-2] Fall 6: --spiel, --sprache oder --aliase zusammen mit --buch-id -> KonfigFehler vor Docling, spiel.json byte-gleich."""
        self.bestand()
        self.pdf([QUADRAT])
        spiel_json = os.path.join(self.data, SID, "spiel.json")
        vorher = roh(spiel_json)
        for zusatz in (["--spiel", NAME], ["--sprache", "de"], ["--aliase", "Probe"]):
            with self.subTest(zusatz=zusatz):
                self.abbruch_vor_docling(self.argv(*zusatz), self.EL, [QUADRAT])
                self.assertEqual(roh(spiel_json), vorher)

    @unittest.skip("devloop: REQ-INGB-2 Fall 7 Quell-PDF fehlt")
    def test_req_ingb_2_fall7_pdf_fehlt(self):
        """[REQ-INGB-2] Fall 7: Quell-PDF fehlt (ausdruecklich genannt oder pdfs/<quelle>) -> KonfigFehler vor Docling."""
        self.bestand()
        self.pdf([QUADRAT], name="alpha.pdf")                 # nur das andere Buch liegt da
        self.abbruch_vor_docling([os.path.join(self.pdfs, "gibt-es-nicht.pdf"), "--spiel-id", SID, "--buch-id", B],
                                 self.EL, [QUADRAT])
        self.abbruch_vor_docling(["--spiel-id", SID, "--buch-id", B], self.EL, [QUADRAT])

    @unittest.skip("devloop: REQ-INGB-2 Fall 8 --buch-id ohne --spiel-id")
    def test_req_ingb_2_fall8_buch_id_ohne_spiel_id(self):
        """[REQ-INGB-2] Fall 8: --buch-id ohne --spiel-id -> KonfigFehler vor Docling, auch keine Einzeldatei."""
        self.bestand()
        pdf = self.pdf([QUADRAT])
        self.abbruch_vor_docling([pdf, "--buch-id", B], self.EL, [QUADRAT])
        self.assertFalse(os.path.exists(self.know))


class TestVorhandenesBuch(BuchTest):
    def setUp(self):
        super().setUp()
        self.bestand()
        self.pdf([QUADRAT])
        self.schreibe_buch(A, [eintrag(A, 1, 1, "Alphamarke eins."), eintrag(A, 2, 2, "Alphamarke zwei.")])
        self.schreibe_buch(B, [eintrag(B, 1, 1, "Alter Betatext.")])
        with open(os.path.join(self.data, SID, "buecher", B, "ergaenzung.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": 1, "spiel_id": SID, "buch_id": B, "seite": 1, "text": "Ergaenzungsmarke."},
                               ensure_ascii=False) + "\n")
        with open(rag.knowledge_pfad(SID), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": 1, "seite": 1, "text": "Liegengebliebener Altbestand.", "spiel_id": SID})
                    + "\n")

    @unittest.skip("devloop: REQ-INGB-3 vorhandenes Buch ohne --ueberschreiben")
    def test_req_ingb_3_ohne_ueberschreiben_bricht_ab(self):
        """[REQ-INGB-3] Buchdatei vorhanden, ohne --ueberschreiben -> KonfigFehler vor Docling mit '--ueberschreiben'; alle Dateien unter data/testwelt byte-gleich."""
        msg = self.abbruch_vor_docling(self.argv(), [TextItem("Neuer Betatext.", 1)], [QUADRAT])
        self.assertIn("--ueberschreiben", msg)
        # auch ohne liegen gebliebene data/testwelt/knowledge.jsonl (die allein schon einen Abbruch ausloesen koennte)
        os.remove(rag.knowledge_pfad(SID))
        msg = self.abbruch_vor_docling(self.argv(), [TextItem("Neuer Betatext.", 1)], [QUADRAT])
        self.assertIn("--ueberschreiben", msg)

    @unittest.skip("devloop: REQ-INGB-3 --ueberschreiben ersetzt nur diese Buchdatei")
    def test_req_ingb_3_ueberschreiben_nur_dieses_buch(self):
        """[REQ-INGB-3] Mit --ueberschreiben aendert sich nur der Hash der Buchdatei von beta-buch; danach bettet index nur Haeppchen von beta-buch ein (REQ-MB-8)."""
        self.baue()
        vorher = self.stand()
        self.lauf(self.argv("--ueberschreiben"), [TextItem("Neuer Betatext.", 1)], [QUADRAT])
        nachher = self.stand()
        geaendert = sorted(k for k in set(vorher) | set(nachher) if vorher.get(k) != nachher.get(k))
        self.assertEqual(geaendert, [os.path.join(SID, "buecher", B, "knowledge.jsonl")])
        self.assertEqual([e["text"] for e in self.eintraege(B)], ["Neuer Betatext."])
        _, zeilen, eingebettet = self.baue()
        self.assertTrue(eingebettet)
        self.assertFalse([t for t in eingebettet if "Alphamarke" in t], eingebettet)
        self.assertTrue(any("Neuer Betatext." in t for t in eingebettet), eingebettet)
        self.assertTrue(any(re.search(rf"{A}: aktuell", z) for z in zeilen), zeilen)

    @unittest.skip("devloop: REQ-INGB-3 Abbruch mitten im Lauf laesst die Buchdatei stehen")
    def test_req_ingb_3_abbruch_mitten_im_lauf(self):
        """[REQ-INGB-3] Vision-Attrappe wirft auf der zweiten Einheit, Docling wirft, Pruefung nach REQ-INGB-9/-16 bricht ab -> vorhandene Buchdatei byte-gleich, keine halbe Datei daneben."""
        verz = os.path.join(self.data, SID, "buecher", B)
        vorher = self.stand()
        zwei = [QUADRAT, QUADRAT]
        self.pdf(zwei)
        self.netz.vision_fehler_ab = 2
        with self.assertRaises(Exception):
            self.lauf(self.argv("--ueberschreiben"), fragmente(1, (0.1, 0.9)) + fragmente(2, (0.1, 0.9)), zwei)
        self.assertEqual(len(self.netz.art("generate")), 2)
        self.assertEqual(self.stand(), vorher)
        self.netz.vision_fehler_ab = None
        with self.assertRaises(Exception):
            self.lauf(self.argv("--ueberschreiben"), [TextItem("Text.", 1)], zwei, fehler=RuntimeError("Docling"))
        self.assertEqual(self.stand(), vorher)
        # REQ-INGB-16 (Doppelseiten ohne Beleg) und REQ-INGB-9 (falsche gedruckte Seitenzahl)
        self.bestand(beta=doppel(beleg=None))
        self.pdf([QUER, QUER])
        vorher = self.stand()
        with self.assertRaises(rag.KonfigFehler):
            self.lauf(self.argv("--ueberschreiben"), bogen(), [QUER, QUER])
        self.bestand(beta=doppel())
        with self.assertRaises(rag.KonfigFehler):
            self.lauf(self.argv("--ueberschreiben"), bogen(TextItem("5", 2, (0.7, 0.75), label="page_footer")),
                      [QUER, QUER])
        self.bestand(beta=doppel(beleg=None))
        self.assertEqual(self.stand(), vorher)
        self.assertEqual(sorted(os.listdir(verz)), ["ergaenzung.jsonl", "knowledge.jsonl"])

    @unittest.skip("devloop: REQ-INGB-3 Abbruch ohne vorhandene Buchdatei hinterlaesst keine")
    def test_req_ingb_3_abbruch_ohne_vorhandene_datei(self):
        """[REQ-INGB-3] Buchdatei existiert noch nicht, Vision wirft auf der zweiten Einheit -> es entsteht keine (auch keine halbe) Buchdatei."""
        os.remove(self.buchdatei(B))
        zwei = [QUADRAT, QUADRAT]
        self.pdf(zwei)
        self.netz.vision_fehler_ab = 2
        with self.assertRaises(Exception):
            self.lauf(self.argv(), fragmente(1, (0.1, 0.9)) + fragmente(2, (0.1, 0.9)), zwei)
        self.assertEqual(sorted(os.listdir(os.path.join(self.data, SID, "buecher", B))), ["ergaenzung.jsonl"])
        # Gegenprobe: derselbe Lauf ohne Fehler schreibt die Buchdatei (der Weg fuehrt wirklich dorthin)
        self.netz.vision_fehler_ab = None
        self.lauf(self.argv(), fragmente(1, (0.1, 0.9)) + fragmente(2, (0.1, 0.9)), zwei)
        self.assertEqual({e["route"] for e in self.eintraege(B)}, {"vision"})


# ===================================================================================
# B. Seitenzuordnung
# ===================================================================================
class TestEinzelseiten(BuchTest):
    VIER = [QUADRAT] * 4

    def elemente(self):
        return [TextItem(f"Inhalt-S{n}", n) for n in range(1, 5)]

    def ergebnis(self):
        return [(e["seite"], e["seite_pdf"], e["text"]) for e in self.eintraege(B)]

    @unittest.skip("devloop: REQ-INGB-4 versatz ergibt gedruckte Seite, PDF-Seite und PDF-S. n")
    def test_req_ingb_4_versatz(self):
        """[REQ-INGB-4] 4 Seiten, versatz 2: PDF-Seite 3 -> seite 1, seite_pdf 3; PDF-Seiten 1, 2 -> seite null; nach index nennt fundstelle 'PDF-S. 1'."""
        self.buchlauf({"quelle": "versatz", "versatz": 2}, self.VIER, self.elemente())
        self.assertEqual(self.ergebnis(), [(None, 1, "Inhalt-S1"), (None, 2, "Inhalt-S2"), (1, 3, "Inhalt-S3"),
                                           (2, 4, "Inhalt-S4")])
        self.schreibe_buch(A, [eintrag(A, 1, 1, "Alphatext.")])
        self.baue()
        chunks, _ = rag.lade_spiel(self.oeffne(), SID)
        erstes = [c for c in chunks if "Inhalt-S1" in c["text"]]
        self.assertEqual(len(erstes), 1)
        self.assertIn("PDF-S. 1", rag.fundstelle(erstes[0]))
        drittes = [c for c in chunks if "Inhalt-S3" in c["text"]]
        self.assertIn("S. 1", rag.fundstelle(drittes[0]))
        self.assertNotIn("PDF-S.", rag.fundstelle(drittes[0]))

    @unittest.skip("devloop: REQ-INGB-4 labels ergibt dasselbe wie versatz")
    def test_req_ingb_4_labels_wie_versatz(self):
        """[REQ-INGB-4] Dasselbe PDF mit Seitenlabels i, ii, 1, 2 und quelle labels -> gleiches Ergebnis wie versatz 2."""
        self.buchlauf({"quelle": "versatz", "versatz": 2}, self.VIER, self.elemente())
        mit_versatz = self.ergebnis()
        labels = [{"startpage": 0, "prefix": "", "style": "r", "firstpagenum": 1},
                  {"startpage": 2, "prefix": "", "style": "D", "firstpagenum": 1}]
        self.buchlauf({"quelle": "labels"}, self.VIER, self.elemente(), extra=("--ueberschreiben",),
                      pdf_kw={"labels": labels})
        self.assertEqual(einlesen.seitenlabels_aus_pdf(os.path.join(self.pdfs, "beta.pdf")), ["i", "ii", "1", "2"])
        self.assertEqual(self.ergebnis(), mit_versatz)

    @unittest.skip("devloop: REQ-INGB-4 Kontrollpunkt widerspricht")
    def test_req_ingb_4_kontrollpunkt_widerspricht(self):
        """[REQ-INGB-4] versatz 0 mit Kontrollpunkt {"3": 2} -> KonfigFehler vor Docling."""
        self.bestand(beta={"quelle": "versatz", "versatz": 0, "kontrollpunkte": {"3": 2}})
        self.pdf(self.VIER)
        self.abbruch_vor_docling(self.argv(), self.elemente(), self.VIER)
        # Gegenprobe: passender Kontrollpunkt laeuft durch
        self.bestand(beta={"quelle": "versatz", "versatz": 0, "kontrollpunkte": {"3": 3}})
        self.lauf(self.argv(), self.elemente(), self.VIER)
        self.assertEqual([e["seite"] for e in self.eintraege(B)], [1, 2, 3, 4])

    @unittest.skip("devloop: REQ-INGB-4 dieselbe Seitenrechnung wie einlesen.py")
    def test_req_ingb_4_rechnet_mit_einlesen_seitenzahlen(self):
        """[REQ-INGB-4] Die Seiten kommen aus einlesen._seitenzahlen (keine zweite Rechnung): eine veraenderte Rechnung dort wirkt in der Buchdatei."""
        echt = einlesen._seitenzahlen

        def verschoben(buch_, labels, pdf):
            gedruckt, physisch = echt(buch_, labels, pdf)
            return (lambda p: None if gedruckt(p) is None else gedruckt(p) + 100), physisch
        with mock.patch.object(einlesen, "_seitenzahlen", verschoben):
            self.buchlauf({"quelle": "versatz", "versatz": 2}, self.VIER, self.elemente())
        self.assertEqual([(e["seite"], e["seite_pdf"]) for e in self.eintraege(B)],
                         [(None, 1), (None, 2), (101, 3), (102, 4)])


class TestSeitenfolge(BuchTest):
    @unittest.skip("devloop: REQ-INGB-5 Doppelseiten in Heftreihenfolge")
    def test_req_ingb_5_heftreihenfolge(self):
        """[REQ-INGB-5] seitenfolge [[4, 1], [2, 3]] auf 2 Querformat-Seiten -> Buchdatei: Heftseite 1 (Marke-R1), 2 (Marke-L2), 3 (Marke-R2), 4 (Marke-L1); seite_pdf 1, 2, 2, 1; haelfte rechts, links, rechts, links; id 1..4."""
        self.buchlauf(doppel(), [QUER, QUER], bogen())
        e = self.eintraege(B)
        self.assertEqual([(x["id"], x["seite"], x["seite_pdf"], x["haelfte"], x["text"]) for x in e],
                         [(1, 1, 1, "rechts", "Marke-R1"), (2, 2, 2, "links", "Marke-L2"),
                          (3, 3, 2, "rechts", "Marke-R2"), (4, 4, 1, "links", "Marke-L1")])
        self.assertEqual({x["route"] for x in e}, {"text-roh"})

    @unittest.skip("devloop: REQ-INGB-5 null-Haelfte wird nicht eingelesen")
    def test_req_ingb_5_null_haelfte(self):
        """[REQ-INGB-5] Eintrag null fuer die linke Haelfte von PDF-Seite 1 -> kein Eintrag mit Marke-L1."""
        self.buchlauf(doppel([[None, 1], [2, 3]]), [QUER, QUER], bogen())
        e = self.eintraege(B)
        self.assertNotIn("Marke-L1", zeilen_von(e))
        self.assertEqual([(x["seite"], x["text"]) for x in e], [(1, "Marke-R1"), (2, "Marke-L2"), (3, "Marke-R2")])

    @unittest.skip("devloop: REQ-INGB-5 Fragment-Schwelle je Haelfte")
    def test_req_ingb_5_fragmentschwelle_je_haelfte(self):
        """[REQ-INGB-5] Rechte Haelfte mit mehr als FRAGMENT_THRESHOLD Elementen geht ueber Vision, die linke derselben PDF-Seite nicht."""
        el = [TextItem("Marke-L1", 1, LINKS), *fragmente(1, RECHTS), TextItem("Marke-L2", 2, LINKS),
              TextItem("Marke-R2", 2, RECHTS)]
        self.buchlauf(doppel(), [QUER, QUER], el)
        self.assertEqual(len(self.netz.art("generate")), 1)
        e = self.eintraege(B)
        self.assertEqual({x["route"] for x in e if x["seite"] == 1}, {"vision"})
        self.assertEqual([(x["route"], x["text"]) for x in e if x["seite"] == 4], [("text-roh", "Marke-L1")])

    @unittest.skip("devloop: REQ-INGB-5 Schwelle nicht ueber die ganze PDF-Seite")
    def test_req_ingb_5_schwelle_nicht_ueber_ganze_seite(self):
        """[REQ-INGB-5] Beide Haelften knapp unter der Schwelle (zusammen darueber) -> keine Vision, beide text-roh."""
        t = auto_ingest.FRAGMENT_THRESHOLD
        self.assertGreaterEqual(t, 10)
        n = t - 2
        self.assertGreater(2 * n, t)
        el = [*fragmente(1, LINKS, n, "lf"), *fragmente(1, RECHTS, n, "rf"), TextItem("Marke-L2", 2, LINKS),
              TextItem("Marke-R2", 2, RECHTS)]
        self.buchlauf(doppel(), [QUER, QUER], el)
        self.assertEqual(self.netz.art("generate"), [])
        e = self.eintraege(B)
        self.assertEqual({x["route"] for x in e}, {"text-roh"})
        self.assertEqual(sorted(z for z in zeilen_von(e) if z.startswith("lf")),
                         sorted(f"lf1-{i}" for i in range(n)))
        self.assertTrue(all(x["haelfte"] == "links" for x in e if any(z.startswith("lf") for z in x["text"].splitlines())))


class TestHaelften(BuchTest):
    @unittest.skip("devloop: REQ-INGB-6 Zuordnung nach dem waagerechten Mittelpunkt")
    def test_req_ingb_6_mittelpunkt(self):
        """[REQ-INGB-6] Mittelpunkt bei 0,49 x Breite -> links, bei 0,51 -> rechts, Element ueber die Mitte (0,4-0,7) -> rechts."""
        el = [TextItem("Mitte-links", 1, (0.47, 0.51)), TextItem("Mitte-rechts", 1, (0.49, 0.53)),
              TextItem("Ueberbreit", 1, (0.4, 0.7))]
        self.buchlauf(doppel([[2, 1]]), [QUER], el)
        e = self.eintraege(B)
        self.assertEqual({x["haelfte"]: sorted(x["text"].splitlines()) for x in e},
                         {"links": ["Mitte-links"], "rechts": ["Mitte-rechts", "Ueberbreit"]})
        self.assertEqual({x["haelfte"]: x["seite"] for x in e}, {"links": 2, "rechts": 1})

    @unittest.skip("devloop: REQ-INGB-6 kein Text doppelt, keiner verloren, null-Haelfte gemeldet")
    def test_req_ingb_6_vollstaendig_und_eindeutig(self):
        """[REQ-INGB-6] Menge aller Texte der Buchdatei = Elementtexte ausserhalb der null-Haelfte, keiner doppelt; die Elemente der null-Haelfte fehlen und stehen mit Anzahl und Textanfang in der Ausgabe."""
        verworfen = [TextItem("Verlagsangabe Nummer eins", 1, (0.05, 0.2)), TextItem("Impressumzeile zwei", 1, (0.2, 0.3))]
        weitere = [TextItem(f"Zusatz-{s}-{h}-{i}", s, x) for s in (1, 2) for h, x in (("l", LINKS), ("r", RECHTS))
                   for i in range(3)]
        el = verworfen + bogen(*weitere)
        self.buchlauf(doppel([[None, 1], [2, 3]]), [QUER, QUER], el)
        zeilen = zeilen_von(self.eintraege(B))
        erwartet = [x.text for x in el if not (x.seite == 1 and (x.x[0] + x.x[1]) / 2 < 0.5)]
        self.assertNotIn("Marke-L1", erwartet)
        self.assertEqual(sorted(zeilen), sorted(erwartet))
        self.assertEqual(len(zeilen), len(set(zeilen)), "Text in mehr als einem Eintrag")
        self.assertIn("Verlagsangabe", self.ausgabe)
        self.assertIn("Impressumzeile", self.ausgabe)
        # 2 verworfene Elemente plus Marke-L1 und drei Zusatzelemente links auf PDF-Seite 1
        n = 2 + 1 + 3
        self.assertTrue(any(re.search(rf"\b{n}\b", z) for z in self.ausgabe.splitlines()
                            if "Verlagsangabe" in z or "links" in z), self.ausgabe)

    @unittest.skip("devloop: REQ-INGB-6 Element ohne Lage auf Doppelseite bricht ab")
    def test_req_ingb_6_ohne_bbox_bricht_ab(self):
        """[REQ-INGB-6] Element mit prov auf einer Doppelseite, aber ohne bbox -> KonfigFehler (PDF-Seite und Textanfang) nach Docling, vor jedem Modellaufruf."""
        self.bestand(beta=doppel())
        self.pdf([QUER, QUER])
        el = bogen(TableItem(TABELLE, 1, LINKS), TextItem("Lageloser Absatz ohne Kasten", 2, mit_bbox=False))
        msg = self.abbruch_nach_docling(self.argv(), el, [QUER, QUER])
        self.assertRegex(msg, r"PDF-Seite 2\b")
        self.assertIn("Lageloser", msg)
        self.assertFalse(os.path.exists(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-6 Element ganz ohne prov wird uebersprungen")
    def test_req_ingb_6_ohne_prov_uebersprungen(self):
        """[REQ-INGB-6] Element ganz ohne prov -> uebersprungen, kein Abbruch (A17)."""
        self.buchlauf(doppel(), [QUER, QUER], [TextItem("Wurzelknoten", 1, mit_prov=False)] + bogen())
        self.assertNotIn("Wurzelknoten", zeilen_von(self.eintraege(B)))
        self.assertEqual(len(self.eintraege(B)), 4)

    def bild(self, fragmente_links):
        """Eine Querformat-Seite, linke Haelfte schwarz; eine Haelfte mit Fragmenten -> genau ein Vision-Bild."""
        self.assertTrue(hasattr(pymupdf, "Pixmap") and hasattr(pymupdf, "open"),
                        "pymupdf fehlt -- der Bildtest ist Pflicht (A24)")
        if fragmente_links:
            el = fragmente(1, (0.1, 0.4)) + [TextItem("Rechter Text", 1, RECHTS)]
        else:
            el = [TextItem("Linker Text", 1, LINKS)] + fragmente(1, (0.6, 0.9))
        self.buchlauf(doppel([[1, 2]]), [QUER], el, pdf_kw={"schwarz_links": True})
        vision = self.netz.art("generate")
        self.assertEqual(len(vision), 1)
        png = base64_decode(vision[0]["images"][0])
        pix = pymupdf.Pixmap(png)
        soll = QUER[0] / 2 / 72 * auto_ingest.DPI
        self.assertLessEqual(abs(pix.width - soll), 1, (pix.width, soll))
        self.assertLessEqual(abs(pix.height - QUER[1] / 72 * auto_ingest.DPI), 1)
        werte = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        schwarz = werte[:, :, :min(pix.n, 3)].max(axis=2) < 16
        return schwarz

    @unittest.skip("devloop: REQ-INGB-6 Bildtest rechte Haelfte")
    def test_req_ingb_6_bildtest_rechte_haelfte(self):
        """[REQ-INGB-6] Bildtest (A24): rechte Haelfte ueber Vision -> PNG mit halber Seitenbreite bei DPI (+-1 px), kein schwarzes Pixel (ausser der einen Spalte an der Schnittkante)."""
        schwarz = self.bild(fragmente_links=False)
        self.assertEqual(int(schwarz[:, 1:].sum()), 0, "Bild der rechten Haelfte enthaelt die schwarze linke")

    @unittest.skip("devloop: REQ-INGB-6 Bildtest linke Haelfte (Gegenprobe)")
    def test_req_ingb_6_bildtest_linke_haelfte(self):
        """[REQ-INGB-6] Gegenprobe: linke Haelfte ueber Vision -> nur schwarze Pixel (ausser der einen Spalte an der Schnittkante)."""
        schwarz = self.bild(fragmente_links=True)
        self.assertTrue(bool(schwarz[:, :-1].all()), "Bild der linken Haelfte enthaelt Weiss")


def base64_decode(text):
    import base64
    return base64.b64decode(text)


class TestSeitenfolgePruefung(BuchTest):
    @unittest.skip("devloop: REQ-INGB-7 Seitenfolge passt nicht zum PDF")
    def test_req_ingb_7_faelle(self):
        """[REQ-INGB-7] Fall 1-7 (Laenge, Eintragsform, Werte, doppelte Heftseite, zwei Werte auf Hochformat, alles null, kontrollpunkte) -> KonfigFehler vor Docling mit PDF-Seite bzw. Zahlen, keine Buchdatei."""
        zwei = [QUER, QUER]
        faelle = [
            ("1 Laenge", doppel([[4, 1], [2, 3], [5, 6]]), zwei, [r"\b3\b", r"\b2\b"]),
            ("2 keine Liste", doppel([[4, 1], 2]), zwei, [r"PDF-Seite 2\b"]),
            ("2 leer", doppel([[4, 1], []]), zwei, [r"PDF-Seite 2\b"]),
            ("2 drei Werte", doppel([[4, 1], [2, 3, 5]]), zwei, [r"PDF-Seite 2\b"]),
            ("3 null", doppel([[4, 1], [2, 0]]), zwei, [r"PDF-Seite 2\b"]),
            ("3 negativ", doppel([[4, 1], [2, -3]]), zwei, [r"PDF-Seite 2\b"]),
            ("3 Bruch", doppel([[4, 1], [2, 1.5]]), zwei, [r"PDF-Seite 2\b"]),
            ("3 Text", doppel([[4, 1], [2, "3"]]), zwei, [r"PDF-Seite 2\b"]),
            ("3 Wahrheitswert", doppel([[4, 1], [2, True]]), zwei, [r"PDF-Seite 2\b"]),
            ("4 doppelt", doppel([[4, 1], [1, 3]]), zwei, [r"PDF-Seite 1\b", r"PDF-Seite 2\b"]),
            ("5 Hochformat", doppel([[1, 2]]), [HOCH], [r"PDF-Seite 1\b"]),
            ("6 alles null", doppel([[None, None], [None, None]]), zwei, []),
            ("7 kontrollpunkte", doppel(kontrollpunkte={"1": 4}), zwei, [r"kontrollpunkte"]),
        ]
        for name, sz, groessen, muster in faelle:
            with self.subTest(name):
                self.bestand(beta=sz)
                self.pdf(groessen)
                el = [TextItem(f"T{s}{h}", s, x) for s in range(1, len(groessen) + 1)
                      for h, x in (("l", LINKS), ("r", RECHTS))]
                msg = self.abbruch_vor_docling(self.argv(), el, groessen)
                for m in muster:
                    self.assertRegex(msg, m)
                self.assertFalse(os.path.exists(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-7 Luecke ist kein Abbruch")
    def test_req_ingb_7_luecke_kein_abbruch(self):
        """[REQ-INGB-7] Gegenprobe [[5, 1], [2, 3]] -> kein Abbruch, die Ausgabe nennt die fehlende Heftseite 4 als Luecke."""
        self.buchlauf(doppel([[5, 1], [2, 3]]), [QUER, QUER], bogen())
        self.assertEqual([e["seite"] for e in self.eintraege(B)], [1, 2, 3, 5])
        self.assertTrue(any(re.search(LUECKE, z) and re.search(r"\b4\b", z) for z in self.ausgabe.splitlines()),
                        self.ausgabe)


class TestQuerformat(BuchTest):
    @unittest.skip("devloop: REQ-INGB-8 Querformat ohne seitenfolge/faltung bricht ab")
    def test_req_ingb_8_querformat_bricht_ab(self):
        """[REQ-INGB-8] Seiten 500x500 und 1000x500, versatz 0 (bzw. labels) -> KonfigFehler vor Docling mit '2', '1000', 'faltung', 'seitenfolge'."""
        groessen = [QUADRAT, QUER]
        el = [TextItem("Seite eins.", 1), TextItem("Seite zwei.", 2)]
        for sz in (VERSATZ0, {"quelle": "labels"}):
            with self.subTest(quelle=sz["quelle"]):
                self.bestand(beta=sz)
                self.pdf(groessen, labels=[{"startpage": 0, "prefix": "", "style": "D", "firstpagenum": 1}])
                msg = self.abbruch_vor_docling(self.argv(), el, groessen)
                for wort in ("2", "1000", "500", "faltung", "seitenfolge"):
                    self.assertIn(wort, msg)
                self.assertFalse(os.path.exists(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-8 faltung einzelseiten laeuft durch")
    def test_req_ingb_8_einzelseiten_laeuft(self):
        """[REQ-INGB-8] Dasselbe PDF mit faltung einzelseiten -> laeuft durch, zwei Einheiten mit seite 1 und 2."""
        self.buchlauf(faltung("einzelseiten", beleg=None), [QUADRAT, QUER],
                      [TextItem("Seite eins.", 1), TextItem("Seite zwei.", 2, (0.1, 0.9))])
        self.assertEqual([(e["seite"], e["seite_pdf"], e["text"]) for e in self.eintraege(B)],
                         [(1, 1, "Seite eins."), (2, 2, "Seite zwei.")])

    @unittest.skip("devloop: REQ-INGB-8 Schwelle 1,2 (Gegenprobe)")
    def test_req_ingb_8_schwelle_gegenprobe(self):
        """[REQ-INGB-8] Gegenprobe: 500x500 und 590x500 (Verhaeltnis < 1,2) mit versatz 0 -> laeuft durch."""
        self.buchlauf(VERSATZ0, [QUADRAT, (590.0, 500.0)], [TextItem("Seite eins.", 1), TextItem("Seite zwei.", 2)])
        self.assertEqual([e["seite"] for e in self.eintraege(B)], [1, 2])


class TestGedruckteSeitenzahl(BuchTest):
    def fuss(self, text, label="page_footer", seite=2, x=(0.7, 0.75)):
        return TextItem(text, seite, x, label=label)

    @unittest.skip("devloop: REQ-INGB-9 passende Fusszeile bestaetigt")
    def test_req_ingb_9_bestaetigt(self):
        """[REQ-INGB-9] page_footer '3' auf der rechten Haelfte von PDF-Seite 2 -> laeuft durch, Ausgabe 'bestaetigt' (auch mit Rand-Leerraum ' 3 ')."""
        for text in ("3", " 3 "):
            with self.subTest(text=text):
                self.buchlauf(doppel(beleg=None), [QUER, QUER], bogen(self.fuss(text)), extra=("--ueberschreiben",))
                self.assertRegex(self.ausgabe, BEST)
                self.assertTrue(os.path.exists(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-9 abweichende Fusszeile bricht ab")
    def test_req_ingb_9_abweichend_bricht_ab(self):
        """[REQ-INGB-9] page_footer bzw. page_header '5' auf der Haelfte mit Heftseite 3 -> KonfigFehler nach Docling, vor jedem Modellaufruf, mit 'PDF-Seite 2', 'rechts', '3', '5'; keine Buchdatei."""
        for label in ("page_footer", "page_header"):
            with self.subTest(label=label):
                self.bestand(beta=doppel())
                self.pdf([QUER, QUER])
                el = bogen(TableItem(TABELLE, 1, LINKS), self.fuss("5", label=label))
                msg = self.abbruch_nach_docling(self.argv(), el, [QUER, QUER])
                self.assertRegex(msg, r"PDF-Seite 2\b")
                self.assertIn("rechts", msg)
                self.assertRegex(msg, r"\b3\b")
                self.assertRegex(msg, r"\b5\b")
                self.assertFalse(os.path.exists(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-9 gedruckte_pruefen false")
    def test_req_ingb_9_abschaltbar(self):
        """[REQ-INGB-9] gedruckte_pruefen false -> laeuft durch, Ausgabe 'ungeprueft', der Fusszeilentext '5' steht unveraendert im Eintrag der Heftseite 3."""
        self.buchlauf(doppel(gedruckte_pruefen=False), [QUER, QUER], bogen(self.fuss("5")))
        self.assertRegex(self.ausgabe, UNGEPR)
        self.assertNotRegex(self.ausgabe, rf"\b[1-9]\d* {BEST}")
        seite3 = [e for e in self.eintraege(B) if e["seite"] == 3]
        self.assertEqual(len(seite3), 1)
        self.assertEqual(seite3[0]["text"].splitlines(), ["Marke-R2", "5"])

    @unittest.skip("devloop: REQ-INGB-9 nur Kopf-/Fusselemente zaehlen")
    def test_req_ingb_9_text_element_zaehlt_nicht(self):
        """[REQ-INGB-9] Ein text-Element (nicht Kopf/Fuss) '5' -> kein Abbruch."""
        self.buchlauf(doppel(), [QUER, QUER], bogen(self.fuss("5", label="text")))
        self.assertIn("5", zeilen_von(self.eintraege(B)))

    @unittest.skip("devloop: REQ-INGB-9 Einzelseiten mit versatz")
    def test_req_ingb_9_einzelseiten(self):
        """[REQ-INGB-9] Einzelseiten mit versatz 2: page_footer '1' auf PDF-Seite 3 -> bestaetigt; '7' -> Abbruch nach Docling, vor jedem Modellaufruf."""
        vier = [QUADRAT] * 4
        el = [TextItem(f"Inhalt-S{n}", n) for n in range(1, 5)]
        self.buchlauf({"quelle": "versatz", "versatz": 2}, vier, el + [self.fuss("1", seite=3)])
        self.assertRegex(self.ausgabe, BEST)
        msg = self.abbruch_nach_docling(self.argv("--ueberschreiben"),
                                        el + [TableItem(TABELLE, 1), self.fuss("7", seite=3)], vier)
        self.assertRegex(msg, r"PDF-Seite 3\b")
        self.assertRegex(msg, r"\b7\b")


class TestAusgabe(BuchTest):
    @unittest.skip("devloop: REQ-INGB-10 Zuordnung sichtbar in der Ausgabe")
    def test_req_ingb_10_einheiten_in_heftreihenfolge(self):
        """[REQ-INGB-10] Ausgabe nennt 'seitenfolge' und den Beleg woertlich, vier Einheitenzeilen in Heftreihenfolge mit PDF-Seite und Haelfte, Zusammenfassung '4 Einheiten, 0 bestaetigt, 4 ungeprueft', Zahl der Eintraege und Pfad der Buchdatei."""
        self.buchlauf(doppel(), [QUER, QUER], bogen(TableItem(TABELLE, 1, LINKS)))
        self.assertIn("seitenfolge", self.ausgabe)
        self.assertIn(BELEG, self.ausgabe)
        einheiten = self.einheitenzeilen()
        self.assertEqual(len(einheiten), 4, self.ausgabe)
        for z, (pdf_s, haelfte, heft) in zip(einheiten, [(1, "rechts", 1), (2, "links", 2), (2, "rechts", 3),
                                                         (1, "links", 4)]):
            self.assertRegex(z, rf"\b{haelfte}\b")
            zahlen = {int(n) for n in re.findall(r"\d+", z)}
            self.assertTrue({pdf_s, heft} <= zahlen, (z, pdf_s, heft))
        self.assertRegex(self.ausgabe, r"\b4 Einheiten\b")
        self.assertRegex(self.ausgabe, rf"\b0 {BEST}")
        self.assertRegex(self.ausgabe, rf"\b4 {UNGEPR}")
        n = len(self.eintraege(B))
        self.assertEqual(n, 5)
        self.assertTrue(any(re.search(r"Eintr(ä|ae)g", z) and re.search(rf"\b{n}\b", z)
                            for z in self.ausgabe.splitlines()), self.ausgabe)
        self.assertIn(self.buchdatei(B), self.ausgabe)

    @unittest.skip("devloop: REQ-INGB-10 Pruefstatus je Einheit")
    def test_req_ingb_10_bestaetigt_gezaehlt(self):
        """[REQ-INGB-10] Mit Fusszeilen-Element '3' auf der passenden Haelfte: Zusammenfassung 1 bestaetigt, 3 ungeprueft; die Zeile der Heftseite 3 traegt 'bestaetigt'."""
        self.buchlauf(doppel(), [QUER, QUER], bogen(TextItem("3", 2, (0.7, 0.75), label="page_footer")))
        self.assertRegex(self.ausgabe, rf"\b1 {BEST}")
        self.assertRegex(self.ausgabe, rf"\b3 {UNGEPR}")
        einheiten = self.einheitenzeilen()
        self.assertEqual([bool(re.search(BEST, z)) for z in einheiten], [False, False, True, False])

    @unittest.skip("devloop: REQ-INGB-10 Faltung zeigt die errechnete Seitenfolge")
    def test_req_ingb_10_faltung_zeigt_errechnete_folge(self):
        """[REQ-INGB-10] faltung umschlag-vorn -> Ausgabe nennt 'umschlag-vorn' und die Liste [[4, 1], [2, 3]]; Lueckenfall nennt '4'."""
        self.buchlauf(faltung("umschlag-vorn"), [QUER, QUER], bogen())
        self.assertIn("umschlag-vorn", self.ausgabe)
        self.assertIn("[[4, 1], [2, 3]]", self.ausgabe)
        self.assertIn(BELEG, self.ausgabe)
        self.buchlauf(doppel([[5, 1], [2, 3]]), [QUER, QUER], bogen(), extra=("--ueberschreiben",))
        self.assertTrue(any(re.search(LUECKE, z) and re.search(r"\b4\b", z) for z in self.ausgabe.splitlines()),
                        self.ausgabe)


class TestFaltung(BuchTest):
    def elemente(self, seiten=2):
        el = [TextItem(f"Marke-{h}{s}", s, x) for s in range(1, seiten + 1) for h, x in (("L", LINKS), ("R", RECHTS))]
        return el + [TableItem(TABELLE, 1, RECHTS)]

    def buchdatei_mit(self, sz, seiten=2):
        self.buchlauf(sz, [QUER] * seiten, self.elemente(seiten), extra=("--ueberschreiben",))
        return roh(self.buchdatei(B))

    @unittest.skip("devloop: REQ-INGB-15 umschlag-vorn gleich seitenfolge")
    def test_req_ingb_15_umschlag_vorn_wie_seitenfolge(self):
        """[REQ-INGB-15] faltung umschlag-vorn erzeugt eine Buchdatei byte-gleich zu seitenfolge [[4, 1], [2, 3]]."""
        a = self.buchdatei_mit(doppel([[4, 1], [2, 3]]))
        b = self.buchdatei_mit(faltung("umschlag-vorn"))
        self.assertEqual(b, a)
        self.assertEqual([e["seite"] for e in lies(self.buchdatei(B))][:1], [1])

    @unittest.skip("devloop: REQ-INGB-15 fortlaufend gleich seitenfolge")
    def test_req_ingb_15_fortlaufend_wie_seitenfolge(self):
        """[REQ-INGB-15] faltung fortlaufend erzeugt eine Buchdatei byte-gleich zu seitenfolge [[1, 2], [3, 4]]."""
        a = self.buchdatei_mit(doppel([[1, 2], [3, 4]]))
        b = self.buchdatei_mit(faltung("fortlaufend"))
        self.assertEqual(b, a)
        self.assertEqual([(e["seite"], e["seite_pdf"], e["haelfte"]) for e in lies(self.buchdatei(B))
                          if e["route"] == "text-roh"],
                         [(1, 1, "links"), (2, 1, "rechts"), (3, 2, "links"), (4, 2, "rechts")])

    @unittest.skip("devloop: REQ-INGB-15 umschlag-vorn mit 3 Seiten")
    def test_req_ingb_15_drei_seiten(self):
        """[REQ-INGB-15] PDF mit 3 Seiten und umschlag-vorn -> Folge [[6, 1], [2, 3], [4, 5]] in der Ausgabe und in der Buchdatei."""
        self.buchlauf(faltung("umschlag-vorn"), [QUER] * 3, self.elemente(3))
        self.assertIn("[[6, 1], [2, 3], [4, 5]]", self.ausgabe)
        text_roh = [(e["seite"], e["text"]) for e in self.eintraege(B) if e["route"] == "text-roh"]
        self.assertEqual(text_roh, [(1, "Marke-R1"), (2, "Marke-L2"), (3, "Marke-R2"), (4, "Marke-L3"),
                                    (5, "Marke-R3"), (6, "Marke-L1")])

    @unittest.skip("devloop: REQ-INGB-15 Hochformat bei umschlag-vorn/fortlaufend bricht ab")
    def test_req_ingb_15_hochformat_bricht_ab(self):
        """[REQ-INGB-15] PDF mit einer Hochformat-Seite und umschlag-vorn bzw. fortlaufend -> KonfigFehler vor Docling mit dieser Seite."""
        for wert in ("umschlag-vorn", "fortlaufend"):
            with self.subTest(wert=wert):
                self.bestand(beta=faltung(wert))
                self.pdf([QUER, HOCH])
                msg = self.abbruch_vor_docling(self.argv(), self.elemente(), [QUER, HOCH])
                self.assertRegex(msg, r"PDF-Seite 2\b")
                self.assertFalse(os.path.exists(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-15 unbekannte Faltung und kontrollpunkte")
    def test_req_ingb_15_unbekannt_und_kontrollpunkte(self):
        """[REQ-INGB-15] faltung 'zickzack' -> KonfigFehler (REQ-INGB-2 Fall 5); kontrollpunkte bei faltung -> KonfigFehler; beide vor Docling."""
        for sz in (faltung("zickzack"), faltung("umschlag-vorn", kontrollpunkte={"1": 4})):
            with self.subTest(sz=sz):
                self.bestand(beta=sz)
                self.pdf([QUER, QUER])
                self.abbruch_vor_docling(self.argv(), self.elemente(), [QUER, QUER])

    @unittest.skip("devloop: REQ-INGB-15 einzelseiten auch im Querformat")
    def test_req_ingb_15_einzelseiten(self):
        """[REQ-INGB-15] faltung einzelseiten: PDF-Seite k -> [k], auch im Querformat; keine Haelften, kein Beleg noetig."""
        self.buchlauf(faltung("einzelseiten", beleg=None), [QUER, QUER], self.elemente())
        e = [x for x in self.eintraege(B) if x["route"] == "text-roh"]
        self.assertEqual([(x["seite"], x["seite_pdf"]) for x in e], [(1, 1), (2, 2)])
        self.assertEqual(sorted(zeilen_von(e)), ["Marke-L1", "Marke-L2", "Marke-R1", "Marke-R2"])
        self.assertTrue(all("haelfte" not in x for x in self.eintraege(B)))


class TestBeleg(BuchTest):
    @unittest.skip("devloop: REQ-INGB-16 Doppelseiten ohne Bestaetigung und ohne Beleg brechen ab")
    def test_req_ingb_16_ohne_beleg_bricht_ab(self):
        """[REQ-INGB-16] Doppelseiten ohne Kopf-/Fusszahlen und ohne zuordnung_beleg -> KonfigFehler nach Docling (Zaehler 1), vor jedem Modellaufruf, Meldung nennt 'zuordnung_beleg' und die Seitenfolge; keine Buchdatei."""
        for sz, folge in ((doppel(beleg=None), "[[4, 1], [2, 3]]"), (faltung("umschlag-vorn", beleg=None),
                                                                     "[[4, 1], [2, 3]]")):
            with self.subTest(sz=sz):
                self.bestand(beta=sz)
                self.pdf([QUER, QUER])
                msg = self.abbruch_nach_docling(self.argv(), bogen(TableItem(TABELLE, 1, LINKS)), [QUER, QUER])
                self.assertIn("zuordnung_beleg", msg)
                self.assertIn(folge, msg)
                self.assertFalse(os.path.exists(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-16 Beleg laesst laufen, landet nicht in der Buchdatei")
    def test_req_ingb_16_mit_beleg(self):
        """[REQ-INGB-16] zuordnung_beleg 'Aufbau geprueft' -> laeuft durch; der Beleg steht in der Ausgabe, nicht in der Buchdatei."""
        self.buchlauf(doppel(), [QUER, QUER], bogen())
        self.assertEqual(len(self.eintraege(B)), 4)
        self.assertIn(BELEG, self.ausgabe)
        self.assertNotIn(BELEG.encode("utf-8"), roh(self.buchdatei(B)))
        self.assertNotIn(json.dumps(BELEG).encode(), roh(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-16 Beleg aus Leerraum")
    def test_req_ingb_16_beleg_leerraum(self):
        """[REQ-INGB-16] zuordnung_beleg '  ' -> KonfigFehler vor Docling (REQ-INGB-2 Fall 5)."""
        self.bestand(beta=doppel(beleg="  "))
        self.pdf([QUER, QUER])
        self.abbruch_vor_docling(self.argv(), bogen(), [QUER, QUER])

    @unittest.skip("devloop: REQ-INGB-16 bestaetigte Einheit ersetzt den Beleg")
    def test_req_ingb_16_bestaetigt_ohne_beleg(self):
        """[REQ-INGB-16] Ohne Beleg, aber mit page_footer '3' auf der passenden Haelfte -> laeuft durch."""
        self.buchlauf(doppel(beleg=None), [QUER, QUER], bogen(TextItem("3", 2, (0.7, 0.75), label="page_footer")))
        self.assertEqual([e["seite"] for e in self.eintraege(B)], [1, 2, 3, 4])

    @unittest.skip("devloop: REQ-INGB-16 Einzelseiten-Buecher nicht betroffen")
    def test_req_ingb_16_einzelseiten_nicht_betroffen(self):
        """[REQ-INGB-16] Gegenprobe: versatz 0, seitenfolge nur mit Ein-Wert-Eintraegen, faltung einzelseiten -- ohne Zahlen und ohne Beleg -> laeuft durch."""
        el = [TextItem("Seite eins.", 1), TextItem("Seite zwei.", 2)]
        for sz, groessen in ((VERSATZ0, [QUADRAT, QUADRAT]),
                             (doppel([[1], [2]], beleg=None), [QUADRAT, QUADRAT]),
                             (faltung("einzelseiten", beleg=None), [QUER, QUER])):
            with self.subTest(sz=sz):
                self.buchlauf(sz, groessen, el, extra=("--ueberschreiben",))
                self.assertEqual([(e["seite"], e["text"]) for e in self.eintraege(B)],
                                 [(1, "Seite eins."), (2, "Seite zwei.")])


# ===================================================================================
# C. Klassifikation und Typen im Buch
# ===================================================================================
class TestClassifyBuch(BuchTest):
    def setUp(self):
        super().setUp()
        self.bestand()
        self.schreibe_buch(A, [eintrag(A, 1, 1, "Alphatext eins.")])
        self.beta = [dict(eintrag(B, 1, 1, "Betatext eins."), haelfte="rechts", seite_pdf=1),
                     dict(eintrag(B, 2, 2, "Betatext zwei."), haelfte="links", seite_pdf=2),
                     dict(eintrag(B, 3, None, "Betatext drei."), seite_pdf=3, route="table")]
        self.schreibe_buch(B, self.beta)
        with open(os.path.join(self.data, SID, "buecher", B, "ergaenzung.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": 1, "spiel_id": SID, "buch_id": B, "seite": 1, "text": "Ergaenzt."}) + "\n")
        self.gefragt = []

        def attrappe(text):
            self.gefragt.append(text)
            return "regel", "regel"
        p = mock.patch.object(classify, "classify", attrappe)
        p.start()
        self.addCleanup(p.stop)

    def classify(self, argv):
        puffer = io.StringIO()
        with contextlib.redirect_stdout(puffer):
            classify.main(list(argv))
        return puffer.getvalue()

    def abbruch(self, argv):
        vorher = self.stand()
        with self.assertRaises((SystemExit, rag.KonfigFehler)) as ctx:
            self.classify(argv)
        self.assertEqual(self.gefragt, [], "Modell vor dem Abbruch gerufen")
        self.assertEqual(self.stand(), vorher)
        return str(ctx.exception)

    @unittest.skip("devloop: REQ-INGB-11 classify taggt die Buchdatei")
    def test_req_ingb_11_taggt_buchdatei(self):
        """[REQ-INGB-11] classify.py testwelt beta-buch -> je Eintrag typ und typ_antwort, alle anderen Felder, Reihenfolge und Zahl gleich; alle anderen Dateien byte-gleich."""
        with open(rag.knowledge_pfad(SID), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": 1, "seite": 1, "text": "Liegengeblieben.", "spiel_id": SID}) + "\n")
        vorher = self.stand()
        self.classify([SID, B])
        self.assertEqual(sorted(self.gefragt), sorted(e["text"] for e in self.beta))
        nachher = self.eintraege(B)
        self.assertEqual(len(nachher), len(self.beta))
        for alt, neu in zip(self.beta, nachher):
            self.assertEqual((neu["typ"], neu["typ_antwort"]), ("regel", "regel"))
            self.assertEqual({k: v for k, v in neu.items() if k not in ("typ", "typ_antwort")}, alt)
        jetzt = self.stand()
        geaendert = sorted(k for k in set(vorher) | set(jetzt) if vorher.get(k) != jetzt.get(k))
        self.assertEqual(geaendert, [os.path.join(SID, "buecher", B, "knowledge.jsonl")])

    @unittest.skip("devloop: REQ-INGB-11 Fehlerfaelle vor dem Modell")
    def test_req_ingb_11_fehlerfaelle(self):
        """[REQ-INGB-11] Buch nicht deklariert, Altbestand mit buch_id, Buchdatei fehlt -> Abbruch vor dem Modell, Meldung nennt den Grund; nichts geschrieben."""
        self.assertTrue(self.abbruch([SID, "gamma-buch"]).strip())
        meta = rag.lege_spiel_an("Altwelt")
        rag.schreibe_jsonl(rag.knowledge_pfad(meta["spiel_id"]),
                           [{"id": 1, "seite": 1, "text": "Alt.", "spiel": "Altwelt", "spiel_id": meta["spiel_id"]}])
        self.assertTrue(self.abbruch([meta["spiel_id"], B]).strip())
        os.remove(self.buchdatei(B))
        self.assertTrue(self.abbruch([SID, B]).strip())

    @unittest.skip("devloop: REQ-INGB-11 Symlink wird nicht beschrieben")
    def test_req_ingb_11_symlink(self):
        """[REQ-INGB-11] Buchdatei ist ein Symlink -> kein Schreiben, Abbruch; das Ziel bleibt byte-gleich."""
        ziel = os.path.join(self.tmp.name, "anderswo.jsonl")
        shutil.move(self.buchdatei(B), ziel)
        os.symlink(ziel, self.buchdatei(B))
        vorher = roh(ziel)
        with self.assertRaises((SystemExit, rag.KonfigFehler)) as ctx:
            self.classify([SID, B])
        self.assertIn("Symlink", str(ctx.exception))         # Abbruch durch rag.pruefe_schreibziel, nicht "fehlt"
        self.assertEqual(roh(ziel), vorher)
        self.assertTrue(os.path.islink(self.buchdatei(B)))

    @unittest.skip("devloop: REQ-INGB-11 Mehr-Buecher-Bestand ohne buch_id")
    def test_req_ingb_11_mehrbuch_ohne_buch_id(self):
        """[REQ-INGB-11] classify.py testwelt im Mehr-Buecher-Bestand -> Abbruch mit alpha-buch und beta-buch vor dem Modell, auch mit liegen gebliebener knowledge.jsonl (byte-gleich)."""
        msg = self.abbruch([SID])
        self.assertIn(A, msg)
        self.assertIn(B, msg)
        with open(rag.knowledge_pfad(SID), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": 1, "seite": 1, "text": "Liegengeblieben.", "spiel_id": SID}) + "\n")
        vorher = roh(rag.knowledge_pfad(SID))
        msg = self.abbruch([SID])
        self.assertIn(A, msg)
        self.assertIn(B, msg)
        self.assertEqual(roh(rag.knowledge_pfad(SID)), vorher)


class TypTest(BuchTest):
    def beta_mit_typen(self):
        return [eintrag(B, 1, 1, "Nebelmarke erzaehlt von Stimmung.", typ="flavor"),
                eintrag(B, 2, 2, "Impressummarke und Mitwirkende.", typ="meta"),
                eintrag(B, 3, 3, "Regelmarke: ziehe zwei Karten.", typ="regel")]

    def alpha_ohne_typ(self):
        return [eintrag(A, 1, 1, "Alphamarke eins."), eintrag(A, 2, 2, "Alphamarke zwei.")]

    def lege_an(self, beta_filter=None, alpha=None, beta=None):
        extra = {} if beta_filter is None else {"typ_filter": beta_filter}
        self.bestand(beta_extra=extra)
        self.schreibe_buch(A, alpha if alpha is not None else self.alpha_ohne_typ())
        self.schreibe_buch(B, beta if beta is not None else self.beta_mit_typen())

    def anzahl(self, drop, bid=None):
        with mock.patch.dict(os.environ, {"DROP_TYPES": drop}):
            chunks, _ = rag.lade_spiel(self.oeffne(), SID, rag.drop_fuer_index())
        return [c for c in chunks if bid is None or c["buch_id"] == bid]


class TestTypFilter(TypTest):
    @unittest.skip("devloop: REQ-INGB-12 typ_filter laesst flavor/meta des Buchs aus")
    def test_req_ingb_12_filter_im_index(self):
        """[REQ-INGB-12] beta-buch mit typ_filter [flavor, meta] -> lade_spiel liefert fuer beta-buch nur den regel-Eintrag, mit DROP_TYPES "" und flavor,meta gleich; Buchdatei byte-gleich."""
        self.lege_an(["flavor", "meta"])
        vorher = roh(self.buchdatei(B))
        self.baue()
        for drop in ("", "flavor,meta"):
            with self.subTest(drop=drop):
                beta = self.anzahl(drop, B)
                self.assertTrue(beta)
                self.assertTrue(all("Regelmarke" in c["text"] for c in beta), [c["text"] for c in beta])
        self.assertEqual(roh(self.buchdatei(B)), vorher)

    @unittest.skip("devloop: REQ-INGB-12 gefilterte Eintraege sind keine Kandidaten der Suche")
    def test_req_ingb_12_keine_kandidaten(self):
        """[REQ-INGB-12] BM25-Suche (HYBRID) nach einem Wort nur im flavor-Text findet kein Haeppchen von beta-buch; die Pipe gibt es dem Modell nicht."""
        self.lege_an(["flavor", "meta"])
        self.baue()
        with mock.patch.object(rag, "HYBRID", True):
            hits = rag.retrieve("Nebelmarke", k=10, spiel_id=SID, index=self.oeffne())
        self.assertTrue(hits)
        self.assertFalse([h for h, _ in hits if "Nebelmarke" in h["text"]])
        self.assertFalse([h for h, _ in hits if "Impressummarke" in h["text"]])
        p = self.pipe(top_k=10)
        self.frage_pipe(p, "Wie viele Karten?")
        self.assertEqual(len(self.llm_bekam), 1)
        an_modell = json.dumps(self.llm_bekam[0], ensure_ascii=False)
        self.assertIn("Regelmarke", an_modell)
        self.assertIn("Alphamarke", an_modell)
        self.assertNotIn("Nebelmarke", an_modell)
        self.assertNotIn("Impressummarke", an_modell)

    @unittest.skip("devloop: REQ-INGB-12 Buecher ohne typ_filter unveraendert (REQ-MB-30)")
    def test_req_ingb_12_ohne_filter_unveraendert(self):
        """[REQ-INGB-12] Gegenprobe: alpha-buch ohne typ_filter und ohne typ -> Haeppchenzahl gleich der mit DROP_TYPES="", kein KonfigFehler; alpha-buch ohne typ_filter mit flavor-Eintrag -> bleibt Kandidat."""
        self.lege_an(["flavor", "meta"])
        self.baue()
        self.assertEqual(len(self.anzahl("flavor,meta", A)), len(self.anzahl("", A)))
        self.assertEqual(len(self.anzahl("", A)), 2)
        alpha = self.alpha_ohne_typ() + [eintrag(A, 3, 3, "Duftmarke voller Stimmung.", typ="flavor")]
        self.schreibe_buch(A, alpha)
        self.baue()
        for drop in ("", "flavor,meta"):
            with self.subTest(drop=drop):
                self.assertTrue(any("Duftmarke" in c["text"] for c in self.anzahl(drop, A)))
        with mock.patch.object(rag, "HYBRID", True):
            hits = rag.retrieve("Duftmarke", k=10, spiel_id=SID, index=self.oeffne())
        self.assertTrue([h for h, _ in hits if "Duftmarke" in h["text"]])


class TestTypFilterStand(TypTest):
    @unittest.skip("devloop: REQ-INGB-17 typ_filter setzen und entfernen bettet nur dieses Buch neu ein")
    def test_req_ingb_17_setzen_und_entfernen(self):
        """[REQ-INGB-17] typ_filter von beta-buch setzen -> genau die Haeppchen von beta-buch nach dem Filter eingebettet, nichts von alpha-buch; zweiter Lauf 0; entfernen -> wieder nur beta-buch, Zeilen gleich einem Frischbau ohne Filter."""
        self.lege_an()
        _, _, erst = self.baue()
        self.assertTrue(erst)
        self.lege_an(["flavor", "meta"])
        _, zeilen, eingebettet = self.baue()
        soll = rag.buch_stuecke([e for e in self.beta_mit_typen() if e["typ"] == "regel"],
                                buch(B, "en", "beta.pdf", VERSATZ0))
        self.assertEqual(sorted(eingebettet), sorted(s["text"] for s in soll))
        self.assertFalse([t for t in eingebettet if "Alphamarke" in t])
        self.assertTrue(any(re.search(rf"{A}: aktuell", z) for z in zeilen), zeilen)
        _, _, nochmal = self.baue()
        self.assertEqual(nochmal, [])
        self.lege_an()
        _, _, wieder = self.baue()
        self.assertEqual(sorted(wieder), sorted(s["text"] for s in rag.buch_stuecke(
            self.beta_mit_typen(), buch(B, "en", "beta.pdf", VERSATZ0))))
        self.assertFalse([t for t in wieder if "Alphamarke" in t])
        frisch = os.path.join(self.tmp.name, "frisch.sqlite")
        with mock.patch.object(rag, "INDEX_PATH", frisch):
            self.baue()
        self.assertEqual(self.zeilen(), self.zeilen(frisch))

    @unittest.skip("devloop: REQ-INGB-17 Fingerprint ohne typ_filter bitgleich zu bdc308f")
    def test_req_ingb_17_fingerprint_ohne_filter_bitgleich(self):
        """[REQ-INGB-17] Ohne typ_filter: buch_fingerprint und bestand_fingerprint gleich den Werten des Codes von bdc308f; ein Index vom Stand bdc308f meldet 'aktuell', Zaehler 0."""
        self.lege_an()
        with open(os.path.join(self.data, SID, "buecher", B, "ergaenzung.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": 1, "spiel_id": SID, "buch_id": B, "seite": 1, "text": "Ergaenzt."}) + "\n")
        alt = lade_alt("rag.py", self.tmp.name)
        konfig = rag.index_konfig()
        for bid in (A, B):
            self.assertEqual(rag.buch_fingerprint(SID, bid, self.data, konfig),
                             alt.buch_fingerprint(SID, bid, self.data, konfig), bid)
        self.assertEqual(rag.bestand_fingerprint(SID, self.data, konfig),
                         alt.bestand_fingerprint(SID, self.data, konfig))
        with mock.patch.multiple(alt, DATA_DIR=self.data, INDEX_PATH=self.index, OLLAMA="http://stub",
                                 EMBED_MODEL="bge-m3", CHUNK_SIZE=400, CHUNK_OVERLAP=150, EMBED_BATCH=64):
            self.assertEqual(alt.index_konfig(), konfig)
            alt.aktualisiere_index([SID], ausgabe=lambda *_: None)
        self.assertTrue(self.netz.eingebettet)
        erg, _, eingebettet = self.baue()
        self.assertEqual(erg[SID][0], "aktuell")
        self.assertEqual(eingebettet, [])

    @unittest.skip("devloop: REQ-INGB-17 sortierte Liste im Fingerprint")
    def test_req_ingb_17_fingerprint_mit_filter(self):
        """[REQ-INGB-17] Mit typ_filter geht die sortierte Liste in den Buch-Fingerprint ein: Reihenfolge egal, Inhalt nicht; alpha-buch unberuehrt."""
        konfig = rag.index_konfig()
        werte = {}
        for name, f in (("ohne", None), ("fm", ["flavor", "meta"]), ("mf", ["meta", "flavor"]), ("f", ["flavor"])):
            self.lege_an(f)
            werte[name] = (rag.buch_fingerprint(SID, A, self.data, konfig),
                           rag.buch_fingerprint(SID, B, self.data, konfig))
        self.assertEqual(werte["fm"], werte["mf"])
        self.assertNotEqual(werte["fm"][1], werte["ohne"][1])
        self.assertNotEqual(werte["fm"][1], werte["f"][1])
        self.assertEqual(len({w[0] for w in werte.values()}), 1, "Fingerprint von alpha-buch haengt am Filter von beta-buch")

    @unittest.skip("devloop: REQ-INGB-17 ungueltige typ_filter brechen ab")
    def test_req_ingb_17_ungueltige_werte(self):
        """[REQ-INGB-17] typ_filter [], ["fluff"], "flavor", ["flavor", "flavor"] -> KonfigFehler bei index (und in pruefe_buecher); Zeilen des Bestands vorher = nachher."""
        self.lege_an()
        self.baue()
        vorher = self.zeilen()
        self.assertTrue(vorher)
        for wert in ([], ["fluff"], "flavor", ["flavor", "flavor"]):
            with self.subTest(wert=wert):
                self.lege_an(wert)
                with self.assertRaises(rag.KonfigFehler):
                    rag.pruefe_buecher(rag.lies_spiel(SID))
                with self.assertRaises(rag.KonfigFehler):
                    self.baue()
                self.assertEqual(self.zeilen(), vorher)

    @unittest.skip("devloop: REQ-INGB-17 typ_filter ohne typ-Felder bricht ab")
    def test_req_ingb_17_filter_ohne_typ(self):
        """[REQ-INGB-17] typ_filter gesetzt, aber kein Eintrag mit typ -> KonfigFehler bei index mit 'classify.py'; Zeilen vorher = nachher."""
        ohne = [{k: v for k, v in e.items() if k not in ("typ", "typ_antwort")} for e in self.beta_mit_typen()]
        self.lege_an(beta=ohne)
        self.baue()
        vorher = self.zeilen()
        self.lege_an(["flavor", "meta"], beta=ohne)
        with self.assertRaises(rag.KonfigFehler) as ctx:
            self.baue()
        self.assertIn("classify.py", str(ctx.exception))
        self.assertEqual(self.zeilen(), vorher)

    @unittest.skip("devloop: REQ-INGB-17 Pipe meldet veraltet bis zum index")
    def test_req_ingb_17_pipe_meldet_veraltet(self):
        """[REQ-INGB-17] Nur typ_filter geaendert -> die Pipe meldet den Bestand bis zum naechsten index als 'veraltet' (ohne Modellaufruf), danach nicht mehr."""
        self.lege_an()
        self.baue()
        p = self.pipe(top_k=5)
        self.assertNotIn("veraltet", self.frage_pipe(p, "Wie viele Karten?"))
        self.assertEqual(len(self.llm_bekam), 1)
        self.lege_an(["flavor", "meta"])
        self.assertIn("veraltet", self.frage_pipe(p, "Wie viele Karten?"))
        self.assertEqual(len(self.llm_bekam), 1, "aus veraltetem Index geantwortet")
        self.baue()
        self.assertNotIn("veraltet", self.frage_pipe(p, "Wie viele Karten?"))
        self.assertEqual(len(self.llm_bekam), 2)


# ===================================================================================
# D. Rueckwaertskompatibilitaet und Architektur
# ===================================================================================
def lade_alt(datei, verz, rag_modul=None):
    """<datei> aus ALT_COMMIT als eigenes Modul (echter alter Code). rag_modul: das rag, das der alte Code
    beim Import bekommt (sonst das aktuelle)."""
    p = subprocess.run(["git", "-C", BASE, "show", f"{ALT_COMMIT}:{datei}"], capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(f"{datei} aus {ALT_COMMIT} nicht lesbar (Clone ohne Historie?): {p.stderr.strip()}")
    name = f"{os.path.splitext(datei)[0]}_vor_ingest_buch"
    pfad = os.path.join(verz, name + ".py")
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(p.stdout)
    spec = importlib.util.spec_from_file_location(name, pfad)
    modul = importlib.util.module_from_spec(spec)
    ersatz = {} if rag_modul is None else {"rag": rag_modul}
    with mock.patch.dict(sys.modules, ersatz), mock.patch.object(sys, "path", list(sys.path)):
        spec.loader.exec_module(modul)
    return modul


class TestAltwegeUnveraendert(BuchTest):
    GROESSEN = [(500.0, 700.0), QUER, (500.0, 700.0)]

    def elemente(self):
        return [TextItem("Wurzel", 1, mit_prov=False),
                TextItem("Erste Seite Regeltext.", 1), TextItem("99", 1, (0.45, 0.5), label="page_footer"),
                TableItem(TABELLE, 2, LINKS), TextItem("Querformat links.", 2, LINKS),
                TextItem("Querformat rechts.", 2, RECHTS), TextItem("7", 2, (0.9, 0.95), label="page_footer"),
                *fragmente(3, (0.1, 0.9)), TableItem(TABELLE.replace("3", "5"), 3)]

    def setUp(self):
        super().setUp()
        self.pdf_pfad = self.pdf(self.GROESSEN, name="probe.pdf")
        self.alt_rag = lade_alt("rag.py", self.tmp.name)
        self.alt_auto = lade_alt("auto_ingest.py", self.tmp.name, self.alt_rag)
        self.alt_classify = lade_alt("classify.py", self.tmp.name)
        for m, attr in ((self.alt_rag, dict(DATA_DIR=self.data, INDEX_PATH=self.index, PDF_DIR=self.pdfs)),
                        (self.alt_auto, dict(KNOW=self.know)), (self.alt_classify, dict(KNOW=self.know))):
            p = mock.patch.multiple(m, **attr)
            p.start()
            self.addCleanup(p.stop)

    def zuruecksetzen(self):
        shutil.rmtree(self.data, ignore_errors=True)
        if os.path.exists(self.know):
            os.remove(self.know)
        self.netz.aufrufe.clear()
        self.docling.clear()

    def ergebnis(self, ausfuehren):
        puffer = io.StringIO()
        fehler = None
        try:
            with contextlib.redirect_stdout(puffer):
                ausfuehren()
        except (Exception, SystemExit) as e:                    # noqa: BLE001 -- Abbruch ist Teil des Vergleichs
            fehler = (type(e).__name__, str(e))
        dateien = {}
        for w, _, ds in os.walk(self.data):
            for d in ds:
                if not d.startswith("index.sqlite"):
                    p = os.path.join(w, d)
                    dateien[os.path.relpath(p, self.tmp.name)] = roh(p)
        if os.path.exists(self.know):
            dateien["knowledge.jsonl"] = roh(self.know)
        modell = [(a, json.dumps(j, sort_keys=True, ensure_ascii=False)) for a, j in self.netz.aufrufe]
        return {"fehler": fehler, "ausgabe": puffer.getvalue(), "dateien": dateien, "modell": modell,
                "docling": list(self.docling)}

    def auto_lauf(self, modul, argv, elemente=None):
        doc = Dokument(self.elemente() if elemente is None else elemente, self.GROESSEN)
        klasse = konverter(doc, self.docling)
        with mock.patch.object(modul, "DocumentConverter", klasse):
            modul.main(list(argv))

    def vergleiche_auto(self, argv, vorbereitung=(), elemente=None):
        """Derselbe Lauf mit auto_ingest.py von bdc308f und von heute, gleiche Ausgangslage, gleiche Pfade."""
        out = []
        for modul in (self.alt_auto, auto_ingest):
            self.zuruecksetzen()
            for vor in vorbereitung:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.auto_lauf(modul, vor)
            self.netz.aufrufe.clear()
            self.docling.clear()
            out.append(self.ergebnis(lambda: self.auto_lauf(modul, argv, elemente)))
        alt, neu = out
        for k in ("fehler", "ausgabe", "dateien", "modell", "docling"):
            self.assertEqual(neu[k], alt[k], f"{k} weicht vom Stand bdc308f ab ({argv})")
        return alt

    @unittest.skip("devloop: REQ-INGB-13 Altbestand-Weg byte-gleich zu bdc308f")
    def test_req_ingb_13_altbestand_weg_byte_gleich(self):
        """[REQ-INGB-13] Fester Attrappen-Lauf (3 PDF-Seiten, eine im Querformat mit Tabelle, eine Fragmentseite, Fusszeilen mit 'falscher' Zahl) auf dem Altbestand-Weg: knowledge.jsonl, spiel.json, Ausgabe, Modellaufrufe und Abbrueche gleich zum Code von bdc308f."""
        neu = [self.pdf_pfad, "--spiel", "Probe Spiel", "--sprache", "en", "--aliase", "PS"]
        r = self.vergleiche_auto(neu)
        self.assertIsNone(r["fehler"])
        self.assertIn(os.path.join("data", "probe-spiel", "knowledge.jsonl"), r["dateien"])
        self.assertIn(os.path.join("data", "probe-spiel", "spiel.json"), r["dateien"])
        self.assertEqual({a for a, _ in r["modell"]}, {"chat", "generate"})
        r = self.vergleiche_auto([self.pdf_pfad, "--spiel-id", "probe-spiel"], vorbereitung=[neu])
        self.assertIsNotNone(r["fehler"])
        r = self.vergleiche_auto([self.pdf_pfad, "--spiel-id", "probe-spiel", "--ueberschreiben"], vorbereitung=[neu])
        self.assertIsNone(r["fehler"])
        r = self.vergleiche_auto([self.pdf_pfad, "--spiel", "Leeres Heft"], elemente=[])
        self.assertIsNotNone(r["fehler"])

    @unittest.skip("devloop: REQ-INGB-13 Einzeldatei-Weg byte-gleich zu bdc308f")
    def test_req_ingb_13_einzeldatei_weg_byte_gleich(self):
        """[REQ-INGB-13] Derselbe Attrappen-Lauf auf dem Einzeldatei-Weg (ohne --spiel): knowledge.jsonl, Ausgabe, Modellaufrufe gleich zu bdc308f; vorhandene Einzeldatei -> gleicher Abbruch."""
        r = self.vergleiche_auto([self.pdf_pfad])
        self.assertIsNone(r["fehler"])
        self.assertIn("knowledge.jsonl", r["dateien"])
        r = self.vergleiche_auto([self.pdf_pfad], vorbereitung=[[self.pdf_pfad]])
        self.assertIsNotNone(r["fehler"])

    def classify_lauf(self, modul, argv):
        if modul is classify:
            modul.main(list(argv))
        else:
            with mock.patch.dict(sys.modules, {"rag": self.alt_rag}):
                modul.main(list(argv))

    def vergleiche_classify(self, argv, vorbereitung):
        out = []
        for modul in (self.alt_classify, classify):
            self.zuruecksetzen()
            vorbereitung()
            out.append(self.ergebnis(lambda: self.classify_lauf(modul, argv)))
        alt, neu = out
        for k in ("fehler", "ausgabe", "dateien", "modell"):
            self.assertEqual(neu[k], alt[k], f"{k} weicht vom Stand bdc308f ab (classify {argv})")
        return alt

    @unittest.skip("devloop: REQ-INGB-13 classify ohne buch_id byte-gleich zu bdc308f")
    def test_req_ingb_13_classify_ohne_buch_id_byte_gleich(self):
        """[REQ-INGB-13] classify.py <spiel_id> (Altbestand), classify.py ohne Argument und classify.py fuer einen Altbestand ohne knowledge.jsonl: Dateien, Ausgabe, Modellaufrufe und Abbruch gleich zu bdc308f."""
        texte = ["Regel: ziehe eine Karte.", "Stimmungsvoller Erzaehltext.", "Weitere Regel."]

        def altbestand():
            meta = rag.lege_spiel_an("Probe Spiel")
            rag.schreibe_jsonl(rag.knowledge_pfad(meta["spiel_id"]),
                               [{"id": i, "seite": i, "text": t, "spiel": "Probe Spiel", "spiel_id": "probe-spiel"}
                                for i, t in enumerate(texte, 1)])

        def einzeldatei():
            rag.schreibe_jsonl(self.know, [{"id": i, "seite": i, "text": t} for i, t in enumerate(texte, 1)])

        r = self.vergleiche_classify(["probe-spiel"], altbestand)
        self.assertIsNone(r["fehler"])
        self.assertEqual(len(r["modell"]), 3)
        r = self.vergleiche_classify([], einzeldatei)
        self.assertIsNone(r["fehler"])
        r = self.vergleiche_classify(["probe-spiel"], lambda: rag.lege_spiel_an("Probe Spiel"))
        self.assertIsNotNone(r["fehler"])

    @unittest.skip("devloop: REQ-INGB-13 Ausnahme b: auto_ingest ohne --buch-id im Mehr-Buecher-Bestand")
    def test_req_ingb_13_ausnahme_b_mehrbuch_ohne_buch_id(self):
        """[REQ-INGB-13] Ausnahme (b): Mehr-Buecher-Bestand testwelt, auto_ingest.py x.pdf --spiel-id testwelt --sprache en (bzw. --spiel Testwelt) -> KonfigFehler vor Docling mit '--buch-id', 'alpha-buch', 'beta-buch'; spiel.json byte-gleich, keine data/testwelt/knowledge.jsonl."""
        self.bestand()
        spiel_json = os.path.join(self.data, SID, "spiel.json")
        vorher = roh(spiel_json)
        for argv in ([self.pdf_pfad, "--spiel-id", SID, "--sprache", "en"], [self.pdf_pfad, "--spiel", NAME]):
            with self.subTest(argv=argv):
                msg = self.abbruch_vor_docling(argv, self.elemente(), self.GROESSEN)
                for wort in ("--buch-id", A, B):
                    self.assertIn(wort, msg)
                self.assertEqual(roh(spiel_json), vorher)
                self.assertFalse(os.path.exists(rag.knowledge_pfad(SID)))


class TestArchitektur(BuchTest):
    def szenario(self, sid, name, a, b):
        buecher = [buch(a, "de", "alpha.pdf", VERSATZ0), buch(b, "en", "beta.pdf", doppel())]
        self.bestand(buecher=buecher, sid=sid, name=name)
        pdf = self.pdf([QUER, QUER])
        self.lauf([pdf, "--spiel-id", sid, "--buch-id", b], bogen(TableItem(TABELLE, 1, LINKS)), [QUER, QUER])
        return [{k: v for k, v in e.items() if k not in ("spiel", "spiel_id", "buch_id")}
                for e in lies(self.buchdatei(b, sid))]

    @unittest.skip("devloop: REQ-INGB-14 Umbenennen der Bezeichner aendert kein Ergebnis")
    def test_req_ingb_14_umbenennen_aendert_nichts(self):
        """[REQ-INGB-14] Derselbe Doppelseiten-Lauf mit anderen Bezeichnern (Bestand, Name, buch_ids) ergibt dieselben Eintraege (ohne die Namensfelder) und dieselben Modellaufrufe."""
        erst = self.szenario(SID, NAME, A, B)
        modell_erst = [a for a, _ in self.modell()]
        self.netz.aufrufe.clear()
        zweit = self.szenario("probewelt", "Probewelt", "erstes-heft", "zweites-heft")
        self.assertEqual(zweit, erst)
        self.assertEqual([a for a, _ in self.modell()], modell_erst)
        self.assertTrue(erst)

    @unittest.skip("devloop: REQ-INGB-14 Tests laufen ohne Docling und ohne Ollama")
    def test_req_ingb_14_ohne_docling_und_ollama(self):
        """[REQ-INGB-14] Wirkungstests dieser Datei laufen in einem Kindprozess ohne importierbares docling und mit OLLAMA_URL=http://127.0.0.1:9 gruen und ohne Skip."""
        sperre = os.path.join(self.tmp.name, "sperre")
        os.makedirs(os.path.join(sperre, "docling"))
        with open(os.path.join(sperre, "docling", "__init__.py"), "w") as f:
            f.write("raise ImportError('docling ist in diesem Lauf absichtlich nicht vorhanden')\n")
        umgebung = dict(os.environ, PYTHONPATH=sperre, OLLAMA_URL="http://127.0.0.1:9",
                        DATA_DIR=os.path.join(self.tmp.name, "kind-data"),
                        INDEX_PATH=os.path.join(self.tmp.name, "kind-data", "index.sqlite"),
                        PYTHONDONTWRITEBYTECODE="1")
        klassen = ["TestBuchWeg", "TestSeitenfolge", "TestHaelften", "TestBeleg", "TestClassifyBuch", "TestTypFilter"]
        p = subprocess.run([sys.executable, "-m", "unittest", *[f"test_ingest_buch.{k}" for k in klassen]],
                           cwd=BASE, env=umgebung, capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stderr[-3000:])
        letzte = p.stderr.strip().splitlines()[-1]
        self.assertTrue(letzte.startswith("OK"), letzte)
        self.assertNotIn("skipped", letzte, "Tests im Kindprozess uebersprungen -- dann prueft er nichts")
        self.assertRegex(p.stderr, r"Ran (\d{2,}) tests")


if __name__ == "__main__":
    unittest.main()
