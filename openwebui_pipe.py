"""
title: Brettspiel-Regeln (RAG)
description: Beantwortet Regelfragen aus dem Index (viele Spiele) oder knowledge.jsonl mit derselben Retrieval-Logik wie rag.py.
version: 0.5.2

Open-WebUI-Pipe: erscheint in der Modellauswahl als eigenes Modell. Die Logik
(Chunking, Embedding, Retrieval, Prompt) kommt aus rag.py -- diese Datei laedt
rag.py zur Laufzeit aus RAG_DIR und reicht nur durch. Mit denselben Werten fuer
CHUNK_SIZE, CHUNK_OVERLAP, DROP_TYPES und TOP_K misst `rag.py eval` also dieselbe
Pipeline, die im Chat antwortet.

Zwei Betriebsarten, per Valve INDEX_PATH gewaehlt:
  - INDEX_PATH leer (Default): der alte Ein-Spiel-Weg. Die Pipe liest
    KNOWLEDGE_PATH und bettet selbst ein; das Spiel steht in den Valves SPIEL/SPIEL_ALIASE.
  - INDEX_PATH gesetzt: der persistente Index aus `rag.py index` (read-only).
    Gesucht wird nur im zugeordneten Spiel; die Zuordnung laeuft gegen Name und
    Aliase ALLER Spiele im Index. Die Pipe bettet nur noch die Frage ein.

Bewusst async: Open WebUI ruft eine synchrone Pipe direkt im Event-Loop auf,
eine blockierende Pipe wuerde die Oberflaeche fuer alle einfrieren, solange das
Modell rechnet. Die requests-basierten rag.py-Funktionen laufen deshalb per
asyncio.to_thread, die Antwort streamt ueber httpx.
"""
import asyncio
import contextlib
import datetime
import difflib
import functools
import importlib.util
import json
import os
import re
import sys
import threading
import time

import httpx
from pydantic import BaseModel, Field

FUSSZEILE_START = "\n\n---\n*Abgerufen: "
# Am Antwortende verankert -- Nutzertext, der so aussieht, bleibt unangetastet.
# Das fuehrende "\n\n" ist optional: Open WebUI strippt den letzten Textteil, bei
# leerer Modellantwort steht die Fusszeile dann ohne Leerzeilen da.
_FUSSZEILE = re.compile(r"(?:\n\n)?---\n\*Abgerufen: [^\n]*\*\s*\Z")
_FEHLERZEILE = re.compile(r"(?:\n\n)?\*\*Fehler in der RAG-Pipe:\*\*.*\Z", re.S)
# Index-Weg: die Fusszeile nennt das Spiel ("Quelle: Food Chain Magnate, Seite 11 ...").
# Der alte Weg behaelt seine Fusszeile unveraendert (byte-gleich zu ed36f99).
_FUSSZEILE_INDEX = re.compile(r"(?:\n\n)?---\n\*Quelle: [^\n]*\*\s*\Z")
# Hinweis des Entscheidungsschritts bei B (rag.entscheid_hinweis), vor der Fusszeile. Er nennt
# Seiten ohne deren Text -- aus demselben Grund wie die Fusszeile nicht in den Verlauf.
_HINWEIS_TEILWEISE = re.compile(r"(?:\n\n)?Hinweis: nur teilweise belegt[^\n]*\s*\Z")
# Ansage eines Wechsels aus dem Freitext (Spec spiel-freitext, REQ-SPF-9, A19): erste Zeile der Antwort.
# Sie beginnt weder mit rag.RUECKFRAGE noch mit rag.KEIN_REGELHEFT und zaehlt damit nicht als Rueckfrage.
# Am Antwortanfang verankert (A20): Sie geht wie die Fusszeile nicht in den Verlauf -- eine Zeile
# "vorher <X>" luede das Modell ein, ueber X zu reden. Nutzertext und Ansagen mitten im Text bleiben.
ANSAGE_START = "*Gewechselt zu "
_ANSAGE = re.compile(r"\A\*Gewechselt zu [^\n]*\*[ \t]*(?:\n[ \t]*)*")
# Hinweis hinter einer Antwort, die Ollama wegen des vollen Kontextfensters abgebrochen hat (done_reason "length").
# Steht vor der Fusszeile und geht wie sie nicht in den Verlauf.
ABGESCHNITTEN = "\n\n*Hinweis: Die Antwort ist unvollständig, das Gespräch ist zu lang geworden. Ein neuer Chat hilft.*"
_ABGESCHNITTEN = re.compile(re.escape(ABGESCHNITTEN.strip()) + r"\s*\Z")
# Platzbedarf vorsichtig geschaetzt (Live-Log 2026-12: gut 3 Zeichen je Token bei deutschem Regeltext)
ZEICHEN_JE_TOKEN = 2.5
TOKEN_FUER_ANTWORT = 2048
# Mindest-Schnittstelle des geladenen rag.py fuer den Index-Weg (rag.SCHNITTSTELLE).
# Ein aelterer Clone im Mount ergaebe sonst AttributeError mitten in der Antwort.
MIN_SCHNITTSTELLE = 14     # 14: wortschatz, hoerfehler; 13: baue_nachrichten(..., sprache); 12: suchanfrage(frage, verlauf, spiel, wb) (REQ-SON-14); 11: Spiel im Freitext (REQ-SPF-17)
_RAG_ALTER_WEG = ("lies_drop_types", "baue_knowledge_chunks", "l2norm", "embed", "retrieve", "baue_nachrichten",
                   "setze_verlauf_ein")
# Nur mit Valve ENTSCHEIDUNG gebraucht -- ein aelterer Clone bleibt ohne es nutzbar.
_RAG_ENTSCHEIDUNG = ("entscheide", "entscheid_text_nichts", "entscheid_hinweis")
_RAG_INDEX_WEG = _RAG_ALTER_WEG + ("oeffne_index", "spiele_im_index", "katalog_aus_index", "ordne_spiel",
                                   "chat_woerterbuch", "spiel_im_chat", "RUECKFRAGE", "KEIN_REGELHEFT", "index_konfig",
                                   "stand_im_index", "altbestand_fingerprint", "lade_spiel", "knowledge_pfad",
                                   "ergaenzung_pfad", "KonfigFehler", "bestand_fingerprint", "wissens_dateien",
                                   "fundstelle", "chat_wechsel", "suchanfrage", "wortschatz", "hoerfehler")


# ---------- reine Helfer (ohne Netz, testbar) ----------
def text_von(inhalt):
    """Nachrichteninhalt als Text -- Open WebUI schickt bei Anhaengen eine Liste von Teilen."""
    if isinstance(inhalt, list):
        return " ".join(t.get("text", "") for t in inhalt if isinstance(t, dict) and t.get("type") == "text")
    return inhalt or ""


def ohne_fusszeile(text, index_weg=False):
    """Eigene Fundstellen- oder Fehlerzeile vom Ende einer frueheren Antwort entfernen.

    Open WebUI speichert sie als Teil der Assistant-Antwort. Ginge die Fusszeile im
    Verlauf mit, saehe das Modell Seitenzahlen ohne deren Text -- der Systemprompt
    verlangt aber, nur bereitgestellte Quellen zu zitieren.
    """
    if index_weg:
        text = _FUSSZEILE_INDEX.sub("", text)
        text = _ABGESCHNITTEN.sub("", text).rstrip() if _ABGESCHNITTEN.search(text) else text
        text = _ANSAGE.sub("", text)
    return _HINWEIS_TEILWEISE.sub("", _FEHLERZEILE.sub("", _FUSSZEILE.sub("", text)))


def zerlege_verlauf(messages, index_weg=False):
    """(frage, verlauf): letzte Nutzernachricht und die Wortwechsel davor.

    Retrieval laeuft nur auf der letzten Frage. Der Verlauf geht ohne seine alten
    Quellen mit, damit Rueckfragen ("und bei zwei Spielern?") verstanden werden.
    System-Nachrichten (Systemprompt aus Modell- oder Nutzereinstellungen) fallen
    weg: Der Regel-Systemprompt aus rag.py gilt allein.
    """
    letzte = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=None)
    if letzte is None:
        return "", []
    verlauf = []
    for m in messages[:letzte]:
        if m.get("role") == "user":
            verlauf.append({"role": "user", "content": text_von(m.get("content"))})
        elif m.get("role") == "assistant":
            verlauf.append({"role": "assistant", "content": ohne_fusszeile(text_von(m.get("content")), index_weg)})
    return text_von(messages[letzte].get("content")).strip(), verlauf


def kuerze_verlauf(verlauf, rest, num_ctx):
    """Aelteste Wortwechsel weglassen, bis Prompt und Antwort ins Kontextfenster passen.

    rest: die uebrigen Nachrichten (Systemprompt, Quellen, Frage). Ohne das kuerzt Ollama selbst, laesst der
    Antwort aber keinen Platz: sie bricht dann mitten im Wort ab. num_ctx 0 = unveraendert."""
    if not num_ctx:
        return verlauf
    frei = (num_ctx - TOKEN_FUER_ANTWORT) * ZEICHEN_JE_TOKEN - sum(len(m["content"]) for m in rest)
    i = len(verlauf)
    while i and len(verlauf[i - 1]["content"]) <= frei:
        i -= 1
        frei -= len(verlauf[i]["content"])
    while i and i < len(verlauf) and verlauf[i]["role"] != "user":     # nicht mit einer Antwort ohne Frage beginnen
        i += 1
    return verlauf[i:]


def ansage(neu, alt):
    """Ansage-Zeile eines Wechsels aus dem Freitext (REQ-SPF-9, A19); <deine Frage> steht woertlich da."""
    return f"{ANSAGE_START}{neu}, vorher {alt}. Falls {alt} gemeint war: „Spiel: {alt}: <deine Frage>“.*"


def fundstellen(hits):
    """Fusszeile wie bei `rag.py ask`: welche Seiten wirklich im Kontext lagen."""
    teile = [f"S. {h['seite']} ({s:.3f})" for h, s in hits]
    return FUSSZEILE_START + ", ".join(teile) + "*"


def _kennzeichen_buch(h):
    """Kennzeichnung eines Ergaenzungs-Haeppchens eines Mehr-Buecher-Bestands in der Fusszeile (REQ-ERGMB-10)."""
    return " Ergänzung" if h.get("herkunft") == "ergaenzung" else ""


def _mitgeliefert(h):
    """" mit S. 7, 8": weitere Seiten des Oberabschnitts, den ein gegliederter Treffer mitbringt."""
    seiten = dict.fromkeys(c["seite"] for c, _ in h.get("lieferung") or () if c["seite"] not in (None, h["seite"]))
    return f" mit S. {', '.join(map(str, seiten))}" if seiten else ""


def fundstellen_spiel(hits, spiel):
    """Fusszeile des Index-Wegs: welches Spiel, welche Seiten -- sichtbar, welches Heft
    geantwortet hat (auch bei STANDARD_SPIEL und im Chat ohne Nennung).

    Mehr-Buecher-Bestand: je Treffer seine Fundstelle (Buch, Fassung, Seite, ggf. Hinweis), wie sie
    _suche_spiel mit rag.fundstelle angehaengt hat -- dieselbe Funktion wie Prompt und CLI."""
    if any("fundstelle" in h for h, _ in hits):
        # jedes Ergaenzungs-Haeppchen als "<Fundstelle> Ergänzung (score)" (Spec ergaenzung-mehrbuch, REQ-ERGMB-10)
        teile = [f"{h['fundstelle']}{_kennzeichen_buch(h)}{_mitgeliefert(h)} ({s:.3f})" for h, s in hits]
        return f"\n\n---\n*Quelle: {spiel} -- Abgerufen: {'; '.join(teile)}*"
    seiten = list(dict.fromkeys(str(h["seite"]) for h, _ in hits))
    # Ergaenzungs-Haeppchen (Spec ergaenzungsdatei, REQ-ERG-9) als "S. n Ergänzung (score)"; die Seitenliste
    # nennt jede Seite einmal, gleich welcher Herkunft
    teile = [f"S. {h['seite']}{' Ergänzung' if h.get('herkunft') == 'ergaenzung' else ''}{_mitgeliefert(h)} ({s:.3f})"
             for h, s in hits]
    wort = "Seite" if len(seiten) == 1 else "Seiten"
    return f"\n\n---\n*Quelle: {spiel}, {wort} {', '.join(seiten)} -- Abgerufen: {', '.join(teile)}*"


# ---------- Spielzuordnung des alten Wegs (Valves SPIEL/SPIEL_ALIASE) ----------
# Woertlich ed36f99. Der alte Weg hat genau ein Spiel; dort gilt dieses Verhalten
# (Entscheidung Tobias), und es braucht rag.py nicht: "kein Regelheft" kommt auch,
# wenn RAG_DIR fehlt. Mehrere Spiele ordnet rag.ordne_spiel zu.
def normalisiere_valves(name):
    """Spielname fuer den Vergleich: klein, ohne Satzzeichen und Leerraum."""
    return re.sub(r"[\W_]+", "", (name or "").casefold())


def katalog_aus_valves(name, aliase):
    """{kanonischer Name: [normalisierte Schreibweisen]} aus den Valves."""
    formen = [name] + [a for a in (aliase or "").split(",") if a.strip()]
    return {name: sorted({normalisiere_valves(f) for f in formen if normalisiere_valves(f)})}


def ordne_spiel_valves(anfrage, katalog, schwelle=0.8):
    """("treffer", Name) oder ("unbekannt", [Vorschlaege]) -- ed36f99."""
    n = normalisiere_valves(anfrage)
    if not n:
        return "unbekannt", []
    bewertet = []
    for kanon, formen in katalog.items():
        if n in formen:
            return "treffer", kanon
        bewertet.append((max(difflib.SequenceMatcher(None, n, f).ratio() for f in formen), kanon))
    bewertet.sort(reverse=True)
    if bewertet and bewertet[0][0] >= schwelle:
        return "treffer", bewertet[0][1]
    return "unbekannt", [k for r, k in bewertet if r >= 0.5]


def ollama_zeile(zeile):
    """Eine NDJSON-Zeile von /api/chat -> Textstueck ('' wenn keins)."""
    if not zeile.strip():
        return ""
    d = json.loads(zeile)
    if "error" in d:
        raise RuntimeError(f"Ollama: {d['error']}")
    return (d.get("message") or {}).get("content", "")


# Spielzuordnung (normalisiere, katalog_aus, katalog_aus_index, ordne_spiel) liegt in
# rag.py: dieselbe Zuordnung fuer Pipe und CLI (`rag.py ask --spiel`, `eval`).


def datei_stand(pfad):
    """Aenderungsmerkmal einer Datei. mtime allein reicht nicht: `cp -p` oder ein
    Restore schreiben neuen Inhalt mit alter mtime."""
    st = os.stat(pfad)
    return (st.st_mtime_ns, st.st_size, st.st_ino)


# ---------- Mitschrift (Valve MITSCHRIFT, Default aus) ----------
# Eine JSON-Zeile je Antwort, eine Datei je Tag (UTC). Ohne Nutzer, Chat-ID oder Anhaenge: die Pipe bekommt
# diese Angaben von Open WebUI gar nicht erst (sie fragt __user__/__metadata__ nicht an).
_MITSCHRIFT_DATEI = re.compile(r"(\d{4}-\d{2}-\d{2})\.jsonl")


def raeume_mitschrift_auf(ordner, tage, heute):
    """Tagesdateien loeschen, die aelter als `tage` sind. Nur Dateien mit genau diesem Namensmuster."""
    grenze = heute - datetime.timedelta(days=tage)
    for name in os.listdir(ordner):
        m = _MITSCHRIFT_DATEI.fullmatch(name)
        if not m:
            continue
        try:
            tag = datetime.date.fromisoformat(m.group(1))
        except ValueError:          # 2026-99-99.jsonl ist keine Tagesdatei
            continue
        if tag < grenze:
            os.remove(os.path.join(ordner, name))


def schreibe_mitschrift(ordner, eintrag, jetzt):
    """Eintrag als eine Zeile anhaengen; Ordner und Datei sind nur fuer den Besitzer lesbar."""
    os.makedirs(ordner, mode=0o700, exist_ok=True)
    pfad = os.path.join(ordner, f"{jetzt.date().isoformat()}.jsonl")
    zeile = json.dumps({"zeit": jetzt.isoformat(timespec="seconds"), **eintrag}, ensure_ascii=False) + "\n"
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(zeile)


def treffer_fuer_mitschrift(hits):
    """Treffer mit Text: nach einem neuen Index waere sonst nicht mehr nachvollziehbar, was das Modell bekam."""
    return [{**{k: h[k] for k in ("buch_id", "seite", "herkunft") if h.get(k) is not None},
             # gegliederter Treffer: der gelieferte Oberabschnitt je Seite ([] = steht schon bei einem besseren Treffer)
             **({"lieferung": [{"seite": c["seite"], "text": t} for c, t in h["lieferung"]]} if "lieferung" in h else {}),
             "score": round(float(s), 4), "text": h["text"]} for h, s in hits]


# ---------- Pipe ----------
class Pipe:
    class Valves(BaseModel):
        RAG_DIR: str = Field("/rag/code", description="Ordner mit rag.py (Repo-Clone, read-only gemountet)")
        KNOWLEDGE_PATH: str = Field("/rag/data/knowledge.jsonl", description="Wissensbasis, gemountet")
        OLLAMA_URL: str = Field("http://ollama:11434", description="Ollama aus Sicht des Containers")
        EMBED_MODEL: str = "bge-m3"
        LLM_MODEL: str = "qwen3:14b"
        # Defaults = die in der README gemessene Konfiguration
        CHUNK_SIZE: int = Field(400, ge=1, description="Zeichen pro Chunk (wie CHUNK_SIZE bei rag.py)")
        CHUNK_OVERLAP: int = Field(150, ge=0, description="Ueberlappung (wie CHUNK_OVERLAP bei rag.py)")
        TOP_K: int = Field(4, ge=1)
        DROP_TYPES: str = Field("flavor,meta", description="Chunk-Typen, die nicht in den Index gehen (regel, flavor, meta)")
        THINK: bool = False
        NUM_CTX: int = Field(0, ge=0, description="Kontextfenster in Token (Ollama num_ctx); 0 = Vorgabe von Ollama (oft 4096, fuer lange Chats zu klein)")
        PROMPT_VERSION: str = Field("v1", description="Systemprompt: v1 (Bestand) oder v2 (Regel 6 ersetzt, Regel 9 neu); wie PROMPT_VERSION bei rag.py")
        ENTSCHEIDUNG: bool = Field(False, description="Entscheidungsschritt vor der Antwort (A/B/C); C = fester Text ohne Antwort-Aufruf, B = Hinweis; wie ENTSCHEIDUNG=1 bei rag.py")
        # Welches Spiel knowledge.jsonl beschreibt -- fuer Anfragen mit "regelfrage.spiel"
        # (Home Assistant). Solange es eine Wissensbasis gibt, ist das ein Eintrag.
        SPIEL: str = "Food Chain Magnate"
        SPIEL_ALIASE: str = Field("Food Chain, FCM", description="Kurzformen, kommagetrennt")
        # Viele Spiele: persistenter Index aus `rag.py index`. Gesetzt schaltet er die
        # Pipe auf den Index-Weg; SPIEL/SPIEL_ALIASE und KNOWLEDGE_PATH gelten dann nicht.
        INDEX_PATH: str = Field("", description="z.B. /rag/data/index.sqlite; leer = Ein-Spiel-Weg ueber KNOWLEDGE_PATH")
        STANDARD_SPIEL: str = Field("", description="spiel_id fuer Anfragen ohne regelfrage.spiel; leer = nur bei genau einem Spiel im Index")
        HYBRID: bool = Field(False, description="Vektor + BM25 (nur Index-Weg), wie HYBRID=1 bei rag.py")
        OHNE_DOPPEL: bool = Field(False, description="wortgleiche Haeppchen nur einmal unter den Treffern; wie OHNE_DOPPEL=1 bei rag.py")
        CACHE_SPIELE: int = Field(16, ge=1, description="so viele Spiele haelt die Pipe im Speicher")
        MITSCHRIFT: bool = Field(False, description="Fragen, Suche, Treffer und Antworten mitschreiben (nur Index-Weg, ohne Nutzernamen)")
        MITSCHRIFT_DIR: str = Field("/app/backend/data/rag-mitschrift", description="Ordner der Mitschrift, eine Datei je Tag")
        MITSCHRIFT_TAGE: int = Field(90, ge=1, description="aeltere Tagesdateien werden geloescht, auch wenn MITSCHRIFT aus ist")

    def __init__(self):
        self.valves = self.Valves()
        self._lock = threading.Lock()
        self._rag = None
        self._rag_key = None
        self._index = None
        self._index_key = None
        self._spiel_cache = {}      # key -> (chunks, embs), Einfuegereihenfolge = LRU
        self._katalog = None
        self._katalog_key = None
        self._wortschatz = None     # Woerter aller Hefte im Index (nur Sprachmodus)
        self._wortschatz_key = None
        self._aufgeraeumt = None    # (Tag, Ordner, Tage) des letzten Aufraeumens der Mitschrift

    # rag.py neu laden, wenn es sich geaendert hat (git pull im gemounteten Clone)
    def _lade_rag(self, v):
        pfad = os.path.join(v.RAG_DIR, "rag.py")
        if not os.path.exists(pfad):
            raise RuntimeError(f"rag.py nicht gefunden unter RAG_DIR={v.RAG_DIR!r} -- Valve RAG_DIR und "
                               "den Mount des Clones pruefen.")
        key = (pfad, datei_stand(pfad))
        if key != self._rag_key:
            spec = importlib.util.spec_from_file_location("boardgame_rag", pfad)
            modul = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modul)
            self._rag, self._rag_key, self._index_key = modul, key, None
        # Deployment-Schutz: passt das rag.py im Mount zu dieser Pipe?
        noetig = _RAG_INDEX_WEG if v.INDEX_PATH else _RAG_ALTER_WEG
        fehlt = [n for n in noetig if not hasattr(self._rag, n)]
        version = getattr(self._rag, "SCHNITTSTELLE", 0)
        if fehlt or (v.INDEX_PATH and version < MIN_SCHNITTSTELLE):
            raise RuntimeError(
                f"rag.py unter {pfad} passt nicht zu dieser Pipe (Schnittstelle {version}, noetig "
                f"{MIN_SCHNITTSTELLE if v.INDEX_PATH else '-'}; fehlt: {', '.join(fehlt) or '-'}). "
                "Clone aktualisieren (git pull) oder die Pipe passend installieren.")
        # rag.py liest seine Konfiguration beim Import aus os.environ -- das ist hier
        # die Umgebung von Open WebUI, die CHUNK_SIZE/CHUNK_OVERLAP fuer ihre eigene
        # Dokumentsuche benutzt. Deshalb alles, was wirkt, explizit aus den Valves.
        rag = self._rag
        rag.OLLAMA = v.OLLAMA_URL
        rag.EMBED_MODEL = v.EMBED_MODEL
        rag.CHUNK_SIZE = v.CHUNK_SIZE
        rag.CHUNK_OVERLAP = v.CHUNK_OVERLAP
        rag.RERANK = False  # braucht torch, das im Open-WebUI-Image fehlt
        rag.HYBRID = v.HYBRID  # nie aus der Container-Umgebung
        if v.OHNE_DOPPEL and not hasattr(rag, "ohne_doppel"):
            raise RuntimeError(f"rag.py unter {pfad} kennt OHNE_DOPPEL nicht, das Valve waere wirkungslos. "
                               "Clone aktualisieren.")
        rag.OHNE_DOPPEL = v.OHNE_DOPPEL
        # Prompt-Version: das Valve gilt immer, auch ueber eine PROMPT_VERSION in der Container-
        # Umgebung. Ein rag.py ohne SYSTEM_PROMPTS wuerde v2 still ignorieren -> laut abbrechen.
        if v.PROMPT_VERSION != "v1" and not hasattr(rag, "SYSTEM_PROMPTS"):
            raise RuntimeError(f"rag.py unter {pfad} kennt keine Prompt-Versionen, Valve PROMPT_VERSION="
                               f"{v.PROMPT_VERSION!r} waere wirkungslos. Clone aktualisieren.")
        rag.PROMPT_VERSION = v.PROMPT_VERSION
        # Entscheidungsschritt: ebenso allein das Valve. Ein rag.py ohne ihn -> laut abbrechen.
        fehlt = [n for n in _RAG_ENTSCHEIDUNG if not hasattr(rag, n)]
        if v.ENTSCHEIDUNG and fehlt:
            raise RuntimeError(f"rag.py unter {pfad} kennt keinen Entscheidungsschritt (fehlt: {', '.join(fehlt)}), "
                               "Valve ENTSCHEIDUNG waere wirkungslos. Clone aktualisieren.")
        rag.ENTSCHEIDUNG = "1" if v.ENTSCHEIDUNG else "0"
        return rag

    def _lade_index(self, rag, v):
        key = (self._rag_key, v.KNOWLEDGE_PATH, datei_stand(v.KNOWLEDGE_PATH),
               v.DROP_TYPES, v.EMBED_MODEL, v.OLLAMA_URL, v.CHUNK_SIZE, v.CHUNK_OVERLAP)
        if key != self._index_key:
            # Gleiche Validierung wie die CLI mit SOURCE=knowledge
            drop = rag.lies_drop_types({"SOURCE": "knowledge", "DROP_TYPES": v.DROP_TYPES})
            with open(v.KNOWLEDGE_PATH) as f:
                roh = [json.loads(z) for z in f if z.strip()]
            chunks = rag.baue_knowledge_chunks(roh, drop)
            if not chunks:
                raise ValueError(f"Index leer: {v.KNOWLEDGE_PATH} enthaelt nach DROP_TYPES={v.DROP_TYPES!r} keinen Chunk.")
            embs = rag.l2norm(rag.embed([c["text"] for c in chunks]))
            self._index, self._index_key = (chunks, embs), key
        return self._index

    def _suche(self, frage, v):
        # Auch retrieve gehoert unter den Lock: es bettet die Frage mit den Modul-
        # Globalen OLLAMA/EMBED_MODEL ein, die _lade_rag fuer die Valves DIESER
        # Anfrage gesetzt hat. Ausserhalb koennte eine parallele Anfrage mit anderen
        # Valves sie umsetzen -> Frage mit Modell B gegen Index aus Modell A.
        with self._lock:
            rag = self._lade_rag(v)
            chunks, embs = self._lade_index(rag, v)
            hits = rag.retrieve(frage, chunks, embs, k=v.TOP_K)
        return rag.baue_nachrichten(frage, hits), hits

    def _rag_fuer(self, v):
        with self._lock:
            return self._lade_rag(v)

    def _entscheide(self, frage, hits, v, sprache):
        """(option, Text) des Entscheidungsschritts: C -> fester Text statt Antwort, B -> Hinweis
        hinter die Antwort, A -> "". Modell und Ollama aus den Valves, nicht aus Modul-Globalen."""
        rag = self._rag_fuer(v)
        option, _ = rag.entscheide(frage, hits, modell=v.LLM_MODEL, ollama=v.OLLAMA_URL)
        if option == "C":
            return option, rag.entscheid_text_nichts(hits, sprache=sprache)
        if option == "B":
            return option, rag.entscheid_hinweis(hits, sprache=sprache)
        return option, ""

    async def _mit_verlauf(self, nachrichten, verlauf):
        """Verlauf einsetzen -- mit rag.setze_verlauf_ein, derselben Funktion, die der Eval benutzt.

        self._rag ist nach der Suche geladen; ohne (Suche ersetzt) wird es im Thread geholt, nie
        unter dem Lock im Event-Loop (er liegt waehrend eines Embeddings in einem anderen Thread)."""
        rag = self._rag or await asyncio.to_thread(self._rag_fuer, self.valves)
        return rag.setze_verlauf_ein(nachrichten, kuerze_verlauf(verlauf, nachrichten, self.valves.NUM_CTX))

    async def _entscheid_fuer(self, frage, hits, sprache):
        """(option, Text) -- ohne Valve ENTSCHEIDUNG (None, "") und kein Aufruf."""
        v = self.valves
        if not v.ENTSCHEIDUNG:
            return None, ""
        return await asyncio.to_thread(self._entscheide, frage, hits, v, sprache)

    async def _antwort_oder_fest(self, nachrichten, entscheid, ende=None):
        """LLM-Antwort nach dem Entscheidungsschritt. Bei C laeuft KEIN Stream vom LLM, die
        Pipe gibt den festen Text aus; bei B folgt der Hinweis; ohne Schritt wie bisher."""
        option, zusatz = entscheid
        if option == "C":
            yield zusatz
            return
        async for stueck in (self._stream(nachrichten) if ende is None else self._stream(nachrichten, ende)):
            yield stueck
        if zusatz:
            yield zusatz

    # ---------- Index-Weg (viele Spiele) ----------
    def _lade_katalog(self, rag, v):
        """Katalog aller Spiele im Index, neu gelesen, wenn sich die Indexdatei aendert."""
        key = (self._rag_key, v.INDEX_PATH, datei_stand(v.INDEX_PATH))
        if key != self._katalog_key:
            con = rag.oeffne_index(v.INDEX_PATH)
            try:
                spiele = rag.spiele_im_index(con)
            finally:
                con.close()
            katalog, ids = rag.katalog_aus_index(spiele)
            # Markierung aus dem Index (REQ-SPF-2); fehlt der Schluessel, ist das Spiel nicht markiert (REQ-SPF-3)
            markiert = {s["name"] for s in spiele if s.get("im_freitext")}
            self._katalog, self._katalog_key = (spiele, katalog, ids, rag.chat_woerterbuch(katalog, markiert)), key
        return self._katalog

    def _lade_wortschatz(self, rag, v, con):
        """Woerter aller Hefte, neu gelesen, wenn sich die Indexdatei oder der Zuschnitt aendert."""
        konfig = rag.index_konfig()
        key = (self._rag_key, v.INDEX_PATH, datei_stand(v.INDEX_PATH), konfig)
        if key != self._wortschatz_key:
            self._wortschatz, self._wortschatz_key = rag.wortschatz(con, konfig), key
        return self._wortschatz

    def _waehle_spiel(self, anfrage, v):
        """(spiel_id, None) oder (None, Meldung) -- ohne Suche und ohne LLM."""
        with self._lock:
            rag = self._lade_rag(v)
            spiele, katalog, ids, _ = self._lade_katalog(rag, v)
        if not spiele:
            return None, "Im Index ist noch kein Spiel. Erst `python rag.py index --alle` laufen lassen."
        namen = [s["name"] for s in spiele]
        verfuegbar = ", ".join(namen) if len(namen) <= 10 else f"{len(namen)} Spiele"
        if anfrage is None:
            if v.STANDARD_SPIEL:
                if v.STANDARD_SPIEL not in ids.values():
                    return None, f"STANDARD_SPIEL {v.STANDARD_SPIEL!r} ist nicht im Index."
                return v.STANDARD_SPIEL, None
            if len(spiele) == 1:
                return spiele[0]["spiel_id"], None
            return None, f"{rag.RUECKFRAGE} Schreib zum Beispiel „Spiel: {namen[0]}“. Im Index: {verfuegbar}."
        status, ergebnis = rag.ordne_spiel(anfrage, katalog)
        if status == "treffer":
            return ids[ergebnis], None
        vorschlag = f" Meintest du {' oder '.join(ergebnis[:3])}?" if ergebnis else ""
        return None, f"Zu „{anfrage}“ habe ich kein Regelheft.{vorschlag} Verfuegbar: {verfuegbar}."

    def _lade_spiel(self, rag, v, spiel_id, con):
        """(chunks, embs) eines Spiels aus dem Index, mit Cache und Veraltet-Pruefung.

        Liegt die knowledge.jsonl des Spiels neben dem Index (data/ gemountet), wird
        ihr Fingerprint gegen den gespeicherten Stand geprueft: ein veralteter Index
        ist ein sichtbarer Fehler, keine stille Antwort aus altem Material. Eine
        Ergaenzung daneben zaehlt mit, auch wenn sie hinzukommt oder verschwindet (REQ-ERG-10).
        """
        data_dir = os.path.dirname(os.path.abspath(v.INDEX_PATH))
        wissen = rag.knowledge_pfad(spiel_id, data_dir)
        stand_wissen = datei_stand(wissen) if os.path.exists(wissen) else None
        erg = rag.ergaenzung_pfad(spiel_id, data_dir)
        stand_erg = datei_stand(erg) if os.path.exists(erg) else None
        # Mehr-Buecher-Bestand (REQ-MB-26): alle Buchdateien und spiel.json zaehlen, nicht nur eine Datei
        buecher = self._buchdateien(rag, spiel_id, data_dir)
        stand_buecher = None if buecher is None else tuple(
            datei_stand(p) if os.path.exists(p) else None for p in buecher)
        key = (self._rag_key, v.INDEX_PATH, datei_stand(v.INDEX_PATH), spiel_id, stand_wissen,
               v.DROP_TYPES, v.EMBED_MODEL, v.CHUNK_SIZE, v.CHUNK_OVERLAP)
        key += (stand_buecher,)
        key += (stand_erg,)
        if key in self._spiel_cache:
            self._spiel_cache[key] = self._spiel_cache.pop(key)   # zuletzt benutzt nach hinten
            return self._spiel_cache[key]
        konfig = rag.index_konfig()
        if stand_buecher is not None:
            if stand_erg is not None:
                # Bestands-Ergaenzung in einem Mehr-Buecher-Bestand: `rag.py index` lehnt sie ab und nennt den
                # Uebergang -- nicht still aus dem Index antworten (REQ-ERGMB-4)
                raise rag.KonfigFehler(
                    f"Index fuer {spiel_id!r} ist veraltet: neben den Buechern liegt die Ergaenzung {erg}, die nur "
                    f"fuer Altbestaende gilt. Auf dem Host `CHUNK_SIZE={v.CHUNK_SIZE} CHUNK_OVERLAP={v.CHUNK_OVERLAP} "
                    f"EMBED_MODEL={v.EMBED_MODEL} python rag.py index {spiel_id}` laufen lassen; es nennt den Weg.")
            stand = rag.stand_im_index(con, spiel_id, konfig)
            if stand and stand[0] != rag.bestand_fingerprint(spiel_id, data_dir, konfig):
                raise rag.KonfigFehler(
                    f"Index fuer {spiel_id!r} ist veraltet: eine Buchdatei, eine Buch-Ergaenzung oder die "
                    f"Deklaration in spiel.json hat "
                    f"sich seit dem letzten `rag.py index` geaendert. Auf dem Host `CHUNK_SIZE={v.CHUNK_SIZE} "
                    f"CHUNK_OVERLAP={v.CHUNK_OVERLAP} EMBED_MODEL={v.EMBED_MODEL} "
                    f"python rag.py index {spiel_id}` laufen lassen.")
        # Altbestand-Pruefung nur fuer Altbestaende: eine liegen gebliebene knowledge.jsonl eines
        # Mehr-Buecher-Bestands wirkt nicht (REQ-ERGMB-16), wie in `rag.py index`
        if stand_buecher is None and stand_wissen is not None:
            stand = rag.stand_im_index(con, spiel_id, konfig)
            if stand and stand[0] != rag.altbestand_fingerprint(spiel_id, data_dir, konfig):
                raise rag.KonfigFehler(
                    f"Index fuer {spiel_id!r} ist veraltet: {wissen} oder die Ergaenzung {erg} (auch neu "
                    f"hinzugekommen oder entfernt) hat sich seit dem letzten "
                    f"`rag.py index` geaendert. Auf dem Host `CHUNK_SIZE={v.CHUNK_SIZE} "
                    f"CHUNK_OVERLAP={v.CHUNK_OVERLAP} EMBED_MODEL={v.EMBED_MODEL} "
                    f"python rag.py index {spiel_id}` laufen lassen.")
        drop = rag.lies_drop_types({"SOURCE": "knowledge", "DROP_TYPES": v.DROP_TYPES})
        chunks, embs = rag.lade_spiel(con, spiel_id, drop, konfig)
        if not chunks:
            raise ValueError(f"Index leer: {spiel_id} enthaelt nach DROP_TYPES={v.DROP_TYPES!r} keinen Chunk.")
        self._spiel_cache[key] = (chunks, embs)
        while len(self._spiel_cache) > v.CACHE_SPIELE:
            self._spiel_cache.pop(next(iter(self._spiel_cache)))
        return chunks, embs

    @staticmethod
    def _buchdateien(rag, spiel_id, data_dir):
        """spiel.json + Buchdateien (mit Buch-Ergaenzungen, REQ-ERGMB-11) eines Mehr-Buecher-Bestands neben dem
        Index, sonst None."""
        meta_pfad = os.path.join(data_dir, spiel_id, "spiel.json")
        if not hasattr(rag, "wissens_dateien") or not os.path.exists(meta_pfad):
            return None
        if not rag.ist_mehrbuch(rag.lies_spiel(spiel_id, data_dir)):
            return None
        return [meta_pfad] + rag.wissens_dateien(spiel_id, data_dir)

    def _ist_deutsch(self, rag, v, spiel_id):
        return any(s["spiel_id"] == spiel_id and s.get("sprache") == "de" for s in self._lade_katalog(rag, v)[0])

    def _suche_spiel(self, frage, v, spiel_id, verlauf=(), spiel_name=None, notiz=None, sprache=False,
                     verhoert=None):
        # verhoert (Liste, nur Sprachmodus): wird mit (gehoert, gemeint) gefuellt, dann gelten Suche UND Frage ans
        # Modell mit dem gemeinten Wort -- sonst sucht es die Antwort zu einem Wort, das es nicht gibt.
        # Unter dem Lock aus demselben Grund wie _suche: Modul-Globale gehoeren zu DIESER Anfrage.
        # Gesucht wird mit der Suchanfrage (REQ-SON-7): ohne die Nennung des gewaehlten Spiels, wenn spiel_name
        # gesetzt ist; das Antwortmodell bekommt weiter die Frage selbst. Ohne spiel_name ist sie die Frage.
        with self._lock:
            rag = self._lade_rag(v)
            wb = self._lade_katalog(rag, v)[3] if spiel_name else None
            such = rag.suchanfrage(frage, verlauf, spiel_name, wb)
            if notiz is not None:
                notiz["suchanfrage"] = such
            con = rag.oeffne_index(v.INDEX_PATH)
            try:
                chunks, embs = self._lade_spiel(rag, v, spiel_id, con)
                if verhoert is not None and self._ist_deutsch(rag, v, spiel_id):
                    verhoert += rag.hoerfehler(such, chunks, self._lade_wortschatz(rag, v, con))
                    for gehoert, gemeint in verhoert:
                        wort = re.compile(rf"\b{re.escape(gehoert)}\b")
                        such, frage = wort.sub(gemeint, such), wort.sub(gemeint, frage)
                    if verhoert and notiz is not None:
                        notiz.update(suchanfrage=such, verhoert=[list(p) for p in verhoert])
                hits = rag.retrieve(such, chunks, embs, k=v.TOP_K, spiel_id=spiel_id, index=con)
                # Mehr-Buecher-Bestand: die Fusszeile nennt je Treffer rag.fundstelle (REQ-MB-6, -21)
                hits = [(dict(h, fundstelle=rag.fundstelle(h)) if "buch_id" in h else h, s) for h, s in hits]
            finally:
                con.close()
        return rag.baue_nachrichten(frage, hits, sprache=sprache), hits

    async def _stream(self, nachrichten, ende=None):
        """ende: dict, bekommt aus Ollamas letzter Zeile den Grund des Endes und die Tokenzahlen."""
        v = self.valves
        payload = {"model": v.LLM_MODEL, "messages": nachrichten, "think": v.THINK, "stream": True}
        if v.NUM_CTX:
            payload["options"] = {"num_ctx": v.NUM_CTX}
        async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=10)) as client:
            async with client.stream("POST", f"{v.OLLAMA_URL}/api/chat", json=payload) as r:
                if r.status_code >= 400:
                    body = (await r.aread()).decode(errors="replace")
                    try:
                        grund = json.loads(body).get("error", body)
                    except ValueError:
                        grund = body
                    raise RuntimeError(f"Ollama antwortet {r.status_code}: {grund}")
                async for zeile in r.aiter_lines():
                    stueck = ollama_zeile(zeile)
                    if stueck:
                        yield stueck
                    if ende is not None and '"done":true' in zeile.replace(" ", ""):
                        d = json.loads(zeile)
                        ende.update(grund=d.get("done_reason"), ein=d.get("prompt_eval_count"), aus=d.get("eval_count"))

    async def pipe(self, body: dict, __task__=None):
        # Ein async-Generator wird von Open WebUI erst ausserhalb seines
        # Fehler-Handlers iteriert -- was hier entkommt, erreicht den Chat nicht.
        # Deshalb jeder Fehler als sichtbarer Text.
        try:
            # aclosing: beim Abbruch im Chat endet die Kette sofort, nicht erst bei der Speicherbereinigung
            async with contextlib.aclosing(self._antworte(body, __task__)) as stuecke:
                async for stueck in stuecke:
                    yield stueck
        except Exception as e:
            yield f"\n\n**Fehler in der RAG-Pipe:** {type(e).__name__}: {e}"

    async def _antworte(self, body, task):
        messages = body.get("messages", [])
        if task:
            # Titel, Tags, Folgefragen: Open WebUI fragt dafuer das gewaehlte Modell.
            # Ohne Retrieval durchreichen -- sonst sucht die Pipe Regeln zu "Erzeuge einen Titel".
            async for stueck in self._stream([{"role": m["role"], "content": text_von(m.get("content"))}
                                              for m in messages]):
                yield stueck
            return
        # Optionales Feld fuer Aufrufer wie Home Assistant:
        #   "regelfrage": {"spiel": "Food Chain Magnate", "sprache": true}
        # Ohne das Feld (Chat in Open WebUI) aendert sich nichts.
        rf = body.get("regelfrage") if isinstance(body.get("regelfrage"), dict) else {}
        if self.valves.INDEX_PATH:
            self._raeume_auf()
            strom = self._mitgeschrieben if self.valves.MITSCHRIFT else self._antworte_index
            async with contextlib.aclosing(strom(messages, rf)) as stuecke:
                async for stueck in stuecke:
                    yield stueck
            return
        if rf.get("spiel") is not None:
            v = self.valves
            status, ergebnis = ordne_spiel_valves(rf["spiel"], katalog_aus_valves(v.SPIEL, v.SPIEL_ALIASE))
            if status != "treffer":
                vorschlag = f" Meintest du {' oder '.join(ergebnis)}?" if ergebnis else ""
                yield (f"Zu „{rf['spiel']}“ habe ich kein Regelheft.{vorschlag} "
                       f"Verfuegbar: {v.SPIEL}.")
                return
        frage, verlauf = zerlege_verlauf(messages)
        if not frage:
            yield "Keine Frage gefunden."
            return
        nachrichten, hits = await asyncio.to_thread(self._suche, frage, self.valves)
        entscheid = await self._entscheid_fuer(frage, hits, bool(rf.get("sprache")))
        async for stueck in self._antwort_oder_fest(await self._mit_verlauf(nachrichten, verlauf), entscheid):
            yield stueck
        # Fuer Sprache keine Fusszeile -- Scores wuerden sonst vorgelesen. Der Prompt
        # bleibt derselbe wie bei der CLI, damit das Golden Set weiter gilt.
        if not rf.get("sprache"):
            yield fundstellen(hits)

    # ---------- Mitschrift ----------
    @staticmethod
    def _mitschrift_fehler(e):
        # Nie die Antwort stoeren und nie Fragetext ins Container-Log schreiben: nur Art und Fehlernummer.
        print(f"RAG-Pipe: Mitschrift nicht moeglich ({type(e).__name__}, errno {getattr(e, 'errno', None)})",
              file=sys.stderr, flush=True)

    def _raeume_auf(self):
        """Hoechstens einmal je Tag (UTC) alte Tagesdateien loeschen -- auch bei abgeschalteter Mitschrift."""
        v = self.valves
        heute = datetime.datetime.now(datetime.timezone.utc).date()
        stand = (heute, v.MITSCHRIFT_DIR, v.MITSCHRIFT_TAGE)
        if stand == self._aufgeraeumt:
            return
        self._aufgeraeumt = stand
        try:
            if os.path.isdir(v.MITSCHRIFT_DIR):
                raeume_mitschrift_auf(v.MITSCHRIFT_DIR, v.MITSCHRIFT_TAGE, heute)
        except Exception as e:
            self._mitschrift_fehler(e)

    async def _mitgeschrieben(self, messages, rf):
        """_antworte_index durchreichen und danach EINE Zeile schreiben, auch bei Fehler oder Abbruch."""
        v = self.valves
        start, erstes, teile = time.monotonic(), None, []
        notiz = {"weg": "ha" if rf.get("spiel") is not None else "sprache" if rf.get("sprache") else "chat",
                 "eingabe": zerlege_verlauf(messages, index_weg=True)[0], "ende": "abgebrochen"}
        try:
            async with contextlib.aclosing(self._antworte_index(messages, rf, notiz)) as stuecke:
                async for stueck in stuecke:
                    if erstes is None:
                        erstes = time.monotonic()
                    teile.append(stueck)
                    yield stueck
            notiz["ende"] = "fehler" if "fehler" in notiz else "ok"
        except Exception as e:
            notiz.update(ende="fehler", fehler=f"{type(e).__name__}: {e}")
            raise
        finally:
            # Ein Anhaengen dauert Bruchteile einer Millisekunde; ein Thread waere beim Abbruch nicht mehr sicher
            try:
                notiz["antwort"] = ohne_fusszeile("".join(teile), index_weg=True)
                notiz["sekunden"] = {"erstes_zeichen": None if erstes is None else round(erstes - start, 2),
                                     "gesamt": round(time.monotonic() - start, 2)}
                notiz["konfig"] = {"llm": v.LLM_MODEL, "embed": v.EMBED_MODEL, "top_k": v.TOP_K,
                                   "chunk": [v.CHUNK_SIZE, v.CHUNK_OVERLAP], "prompt": v.PROMPT_VERSION,
                                   "num_ctx": v.NUM_CTX, "hybrid": v.HYBRID, "ohne_doppel": v.OHNE_DOPPEL,
                                   "entscheidung": v.ENTSCHEIDUNG,
                                   "schnittstelle": getattr(self._rag, "SCHNITTSTELLE", None)}
                schreibe_mitschrift(v.MITSCHRIFT_DIR, notiz, datetime.datetime.now(datetime.timezone.utc))
            except Exception as e:
                self._mitschrift_fehler(e)

    def _spiel_aus_verlauf(self, messages, v, freitext=True):
        """(spiel_id, Nachrichten bis zur eigentlichen Frage, Meldung, vorher) fuer den Chat.

        Regeln in rag.spiel_im_chat (Spec D'): das Spiel wird explizit gewaehlt
        ("Spiel: X", "Wechsel zu X", optional ": <Frage>"; direkt nach unserer
        Rueckfrage auch "X", "fuer X", "bei X", "Spiel X" ...). Im Freitext zaehlen nur Spiele
        mit "im_freitext": true im Index (Spec spiel-freitext): eine eindeutige Nennung waehlt,
        im laufenden Chat mit Ansage -- vorher ist dann das zuvor gewaehlte Spiel (REQ-SPF-9);
        zwei Nennungen ergeben eine Rueckfrage. freitext=False (Sprachmodus ohne Fusszeile,
        REQ-SPF-12 (6)): keine Erkennung im Freitext, wie D'.
        """
        with self._lock:
            rag = self._lade_rag(v)
            spiele, katalog, ids, wb = self._lade_katalog(rag, v)
        if not spiele:
            spiel_id, meldung = self._waehle_spiel(None, v)
            return spiel_id, messages, meldung, None
        if not freitext:
            wb = rag.chat_woerterbuch(katalog)
        als_text = [{"role": m.get("role"), "content": text_von(m.get("content"))} for m in messages]
        art, erg, bis, frage = rag.spiel_im_chat(als_text, wb)
        if art == "gewechselt":
            return None, messages, f"Ok, ab jetzt {erg}.", None
        if art == "unbekannt":
            # Wahl(-Versuch) eines Spiels, das es so nicht gibt: nie still im alten Spiel
            # antworten. Das bisherige Spiel bleibt gewaehlt, die Frage bleibt gemerkt --
            # die Meldung beginnt mit rag.KEIN_REGELHEFT und zaehlt damit als Rueckfrage.
            vorschlaege = frage or []
            meintest = f" Meintest du {' oder '.join(vorschlaege[:3])}?" if vorschlaege else ""
            beispiel = vorschlaege[0] if vorschlaege else spiele[0]["name"]
            return None, messages, (f"{rag.KEIN_REGELHEFT}{erg}“ im Index.{meintest} "
                                    f"Schreib zum Beispiel „Spiel: {beispiel}“."), None
        if art == "mehrdeutig":
            return None, messages, (f"{rag.RUECKFRAGE} Meintest du {' oder '.join(erg[:3])}? "
                                    f"Schreib zum Beispiel „Spiel: {erg[0]}“."), None
        teil = messages if bis is None else messages[:bis + 1]
        if frage:                   # "Spiel: X: <Frage>" -> gesucht wird mit <Frage>
            teil = teil[:-1] + [dict(teil[-1], content=frage)]
        if erg is None:
            spiel_id, meldung = self._waehle_spiel(None, v)
            return spiel_id, teil, meldung, None
        return ids[erg], teil, None, rag.chat_wechsel(als_text, wb, (art, erg, bis, frage))

    async def _antworte_index(self, messages, rf, notiz=None):
        """notiz: dict der Mitschrift, wird unterwegs gefuellt; None (Mitschrift aus) aendert nichts."""
        v = self.valves
        merke = (lambda **k: None) if notiz is None else notiz.update
        vorher = None
        if rf.get("spiel") is not None:
            spiel_id, meldung = await asyncio.to_thread(self._waehle_spiel, rf["spiel"], v)
        else:
            spiel_id, messages, meldung, vorher = await asyncio.to_thread(
                self._spiel_aus_verlauf, messages, v, not rf.get("sprache"))
        if meldung:
            merke(art="meldung")        # Rueckfrage, Bestaetigung der Spielwahl, "kein Regelheft"
            yield meldung
            return
        frage, verlauf = zerlege_verlauf(messages, index_weg=True)
        if not frage:
            yield "Keine Frage gefunden."
            return
        name = next((s["name"] for s in self._katalog[0] if s["spiel_id"] == spiel_id), spiel_id)
        merke(art="antwort", spiel_id=spiel_id, frage=frage, gewechselt_von=vorher,
              vorfragen=[m["content"] for m in verlauf if m["role"] == "user"])
        if vorher:
            # Wechsel aus dem Freitext (REQ-SPF-9): erste Zeile, dann Leerzeile, dann die Antwort aus dem neuen Spiel
            yield ansage(name, vorher) + "\n\n"
        try:
            # Der Name des gewaehlten Spiels faellt auf jedem Weg aus der Suchanfrage, auch bei Home Assistant
            # (regelfrage.spiel) und im Sprachmodus (REQ-SON-16)
            # Im Sprachmodus wird die Antwort vorgelesen: kurz und ohne Formatierung (rag.SPRACH_PROMPT)
            extra, verhoert = {"sprache": bool(rf.get("sprache"))}, []
            if rf.get("sprache"):
                extra["verhoert"] = verhoert
            if notiz is not None:
                extra["notiz"] = notiz
            nachrichten, hits = await asyncio.to_thread(functools.partial(self._suche_spiel, **extra), frage, v,
                                                        spiel_id, verlauf,
                                                        name)
            merke(treffer=treffer_fuer_mitschrift(hits))
            entscheid = await self._entscheid_fuer(frage, hits, bool(rf.get("sprache")))
            if entscheid[0]:
                merke(entscheid=entscheid[0])
        except Exception as e:
            # Embedding/Index-Ausfall (auch der Entscheidungsschritt): sichtbar, welches Heft gefragt war
            grund = " ".join(f"{type(e).__name__}: {e}".split())
            merke(fehler=grund)
            yield f"**Fehler in der RAG-Pipe:** {grund}\n\n---\n*Quelle: {name} -- keine Antwort*"
            return
        ende = {}
        if verhoert:
            # Sagen, was verstanden wurde: eine falsche Deutung faellt so sofort auf
            yield f"Ich nehme an, du meinst {' und '.join(gemeint for _, gemeint in verhoert)}. "
        try:
            async for stueck in self._antwort_oder_fest(await self._mit_verlauf(nachrichten, verlauf), entscheid, ende):
                yield stueck
            merke(token=ende)
        except Exception as e:
            # Auch im Fehlerpfad sichtbar, welches Heft geantwortet hat (Teilantwort!)
            grund = " ".join(f"{type(e).__name__}: {e}".split())
            merke(fehler=grund)
            yield f"\n\n---\n*Quelle: {name} -- Antwort unvollstaendig: {grund}*"
            return
        if not rf.get("sprache"):
            if ende.get("grund") == "length":
                yield ABGESCHNITTEN
            yield fundstellen_spiel(hits, name)
