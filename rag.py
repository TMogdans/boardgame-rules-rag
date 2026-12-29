#!/usr/bin/env python3
"""
Schlankes RAG-Labor fuer Brettspiel-Regelfragen.

Alle PDFs im Ordner pdfs/ werden automatisch indiziert -> neues Spiel = PDF reinlegen.
Die Stellschrauben (Chunking, Embedding-Modell, top_k, Reranker) stehen oben in der
Konfiguration und sind der eigentliche Gegenstand des Experiments. Alle per env setzbar.

Nutzung:
    python rag.py ask "Wie verdiene ich Geld?"   # eine Frage
    python rag.py ask --spiel food-chain-magnate "Wie verdiene ich Geld?"
    HYBRID=1 python rag.py ask --spiel ...        # Vektor + BM25 (nur mit Index)
    python rag.py eval                            # Golden Set durchlaufen (Einzeldatei-Weg)
    python rag.py eval food-chain-magnate         # Golden Set eines Spiels gegen den Index
    python rag.py eval --alle                     # alle Spiele mit golden_set.json
    python rag.py index --alle                    # persistenten Index auf Stand bringen
    python rag.py migriere --spiel "Food Chain Magnate" --aliase "Food Chain,FCM"
    python rag.py vergleiche food-chain-magnate   # alter gegen neuen Weg, echte Embeddings, ohne LLM
    RERANK=1 CHUNK_SIZE=400 python rag.py eval    # mit Reranker + kleineren Chunks

Mehrere Spiele liegen je in einem eigenen Verzeichnis data/<spiel_id>/ (knowledge.jsonl,
spiel.json, golden_set.json). Die Einzeldatei knowledge.jsonl neben rag.py ist der
alte Ein-Spiel-Weg und funktioniert unveraendert weiter.

Grundsatz der Auswertung: Die Messlatte haengt an der Natur der Frage, nie an der
Konfiguration des Laufs. Keine Stellschraube (DROP_TYPES, SOURCE, CHUNK_SIZE) darf
einen Nenner verschieben -- sonst zieht dieselbe Einstellung, die das Retrieval
veraendert, auch den Beobachtungspunkt mit.
"""
import sys, json, glob, re, os, sqlite3, difflib, unicodedata, math
import itertools
import numpy as np
import requests
# pypdf wird erst im PDF-Zweig von load_chunks importiert. Die Wissensbasis-Route
# (SOURCE=knowledge) und die komplette Wertungslogik brauchen es nicht -- ohne
# Top-Level-Import laesst sich die Auswertung ohne Ingestion-Abhaengigkeiten
# und ohne laufende Modelle testen (siehe test_wertung.py).

# ---------- Konfiguration: hier drehen wir fuer das Experiment (alles per env) ----------
OLLAMA        = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL   = os.environ.get("EMBED_MODEL", "bge-m3")   # deutsches/multilinguales Embedding
LLM_MODEL     = os.environ.get("LLM_MODEL", "qwen3:14b")  # Modell fix halten, Retrieval variieren
CHUNK_SIZE    = int(os.environ.get("CHUNK_SIZE", 800))    # Zeichen pro Chunk
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", 150)) # Zeichen Ueberlappung zwischen Chunks
TOP_K         = int(os.environ.get("TOP_K", 4))           # wie viele Chunks in den Kontext wandern
THINK         = os.environ.get("THINK", "0") == "1"       # Qwen3-Reasoning an/aus (langsamer, gruendlicher)
RERANK        = os.environ.get("RERANK", "0") == "1"      # zweite Stufe: Cross-Encoder-Reranking
HYBRID        = os.environ.get("HYBRID", "0") == "1"      # Vektor + BM25 (FTS5) per Reciprocal Rank Fusion; nur mit Index
OHNE_DOPPEL   = os.environ.get("OHNE_DOPPEL", "0") == "1"  # wortgleiche Haeppchen nur einmal unter den Treffern
RRF_K         = int(os.environ.get("RRF_K", 60))          # Daempfung der Rangfusion (Cormack et al.: 60)
RERANK_MODEL  = os.environ.get("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
CANDIDATES    = int(os.environ.get("CANDIDATES", 20))     # so viele grob abrufen, bevor der Reranker auf TOP_K eindampft
PROMPT_VERSION = os.environ.get("PROMPT_VERSION", "v1")   # Systemprompt: v1 (Bestand) oder v2 (siehe SYSTEM_PROMPTS)
ENTSCHEIDUNG  = os.environ.get("ENTSCHEIDUNG", "0")      # Entscheidungsschritt vor der Antwort: "0" aus (Default), "1" an
PDF_DIR       = os.path.join(os.path.dirname(__file__), "pdfs")
DATA_DIR      = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))

# Vokabular des Klassifikators (classify.py): nur diese drei Chunk-Typen werden
# ueberhaupt vergeben. DROP_TYPES darf nichts anderes nennen -- die Frage-Typen des
# Golden Sets (fakt/falle/flavor/leerstelle/tabelle) sind eine ANDERE Taxonomie,
# Schnittmenge ist allein "flavor". Genau diese Verwechslung hat einmal einen
# Nenner verschoben.
CHUNK_TYPEN = ("regel", "flavor", "meta")

SYSTEM_PROMPT = """Du bist ein Regel-Assistent, der Fragen ausschliesslich auf Basis der dir bereitgestellten Quellen (Regelwerke) beantwortet.

Regeln:
1. Antworte immer auf Deutsch.
2. Stuetze jede sachliche Aussage ausschliesslich auf die bereitgestellten Quellen. Verlasse dich fuer konkrete Werte (Zahlen, Betraege, Kartennamen, Dauer, Reichweiten) NIEMALS auf dein Gedaechtnis - uebernimm sie woertlich aus der Quelle.
3. Nenne zu jeder Aussage die Fundstelle (Seite). Pruefe VOR jeder Aussage, ob die zitierte Stelle sie wirklich stuetzt. Wenn nicht, triff die Aussage nicht.
4. Wenn mehrere aehnliche Elemente existieren (z.B. verschiedene Karten), vergewissere dich, dass Wert UND Name aus derselben Fundstelle stammen. Ordne eine Zahl nie der falschen Karte zu.
5. Interpretiere jede Frage im Kontext der bereitgestellten Dokumente (es geht um ein Brettspiel, nicht um die reale Welt).
6. Ist eine Frage nicht durch die Quellen gedeckt, sage ausdruecklich "Dazu enthaelt das Dokument keine Angaben." und rate NICHT.
7. Kein externes Wissen einbauen.
8. Lieber knapp und korrekt als ausfuehrlich und unsicher."""

SYSTEM_PROMPTS = {"v1": SYSTEM_PROMPT}


def _baue_v2(v1):
    """v2 = v1 mit ersetzter Regel 6 und angehaengter Regel 9. Bricht laut ab, wenn v1
    sich so geaendert hat, dass die Ableitung nichts mehr trifft."""
    regel6 = '6. Ist eine Frage nicht durch die Quellen gedeckt, sage ausdruecklich "Dazu enthaelt das Dokument keine Angaben." und rate NICHT.\n'
    letzte = "8. Lieber knapp und korrekt als ausfuehrlich und unsicher."
    if v1.count(regel6) != 1 or not v1.endswith(letzte):
        raise RuntimeError("SYSTEM_PROMPTS['v1'] passt nicht mehr zur Ableitung von v2 -- _baue_v2 nachziehen.")
    neu6 = ('6. Steht die Antwort nicht eindeutig in den Quellen, rate NICHT. Sage dann: '
            '"In den gefundenen Stellen steht das nicht eindeutig." und nenne die Seiten der Quellen, '
            'die dem Thema am naechsten kommen ("Schau auf Seite X nach."). Beruehren die Quellen das '
            'Thema gar nicht, sage: "In den gefundenen Stellen steht dazu nichts."\n')
    neu9 = ("\n9. Nennen die Quellen eine Ausnahme oder widersprechen sie sich, gib beide Stellen mit Seite an, "
            "statt dich fuer eine zu entscheiden.")
    return v1.replace(regel6, neu6) + neu9


# v2: Regel 6 ersetzt (auch "nicht eindeutig" -> Seiten nennen, nicht nur verweigern), Regel 9 neu
# (Ausnahme/Widerspruch: beide Stellen nennen). Regeln 1-5, 7, 8 woertlich v1. Default bleibt v1:
# ohne PROMPT_VERSION aendert sich der LLM-Payload nicht.
SYSTEM_PROMPTS["v2"] = _baue_v2(SYSTEM_PROMPT)


def _baue_sprache(v1):
    """v1 fuer vorgelesene Antworten: kurz, reiner Fliesstext, Fundstelle einmal am Schluss. Gemessen mit
    gemma4:12b-it-qat (202 Fragen): gleich viel falsch wie v1, richtig -3,5 Punkte, hoechstens 6 statt 34 s."""
    ersetzungen = (
        ("3. Nenne zu jeder Aussage die Fundstelle (Seite). Pruefe",
         '3. Beantwortest du die Frage, nenne die Fundstelle nur einmal, im letzten Satz: "Das steht auf Seite 12." Pruefe'),
        ("und rate NICHT.",
         "und rate NICHT. Dann besteht deine ganze Antwort nur aus diesem Satz, ohne Seitenangabe."),
        ("8. Lieber knapp und korrekt als ausfuehrlich und unsicher.",
         "8. Die Antwort wird vorgelesen. Antworte in zwei bis drei kurzen, vollstaendigen Saetzen. Nur wenn "
         "ausdruecklich eine genaue Erklaerung verlangt ist, duerfen es bis zu sechs Saetze sein.\n"
         "9. Beginne mit der eigentlichen Antwort. Nenne bei einem Ablauf alle Schritte in der richtigen Reihenfolge, "
         "jeden so kurz wie moeglich. Lass Beispiele und Nebensachen weg, aber nie eine Ausnahme, die die Antwort "
         "aendert.\n"
         "10. Schreibe reinen Fliesstext: keine Sternchen, keine Listen, keine Ueberschriften, keine Klammern."))
    for alt, neu in ersetzungen:
        if v1.count(alt) != 1:
            raise RuntimeError(f"SYSTEM_PROMPTS['v1'] passt nicht mehr zur Ableitung des Sprachprompts: {alt!r}")
        v1 = v1.replace(alt, neu)
    return v1


# Fuer Antworten, die vorgelesen werden (Pipe: regelfrage.sprache). Keine PROMPT_VERSION: sie gilt dort immer.
SPRACH_PROMPT = _baue_sprache(SYSTEM_PROMPT)


def system_prompt(version=None):
    """Systemprompt der Version (Default: PROMPT_VERSION). Unbekannte Version bricht laut ab,
    statt still auf v1 zu fallen -- sonst misst ein Lauf mit Tippfehler v1 unter v2-Etikett."""
    version = PROMPT_VERSION if version is None else version
    if version not in SYSTEM_PROMPTS:
        raise KonfigFehler(f"PROMPT_VERSION {version!r} unbekannt; bekannt: {', '.join(sorted(SYSTEM_PROMPTS))}.")
    return SYSTEM_PROMPTS[version]


class KonfigFehler(RuntimeError):
    """Die Lauf-Konfiguration ist in sich widerspruechlich.

    Lieber laut abbrechen als still eine Zahl produzieren, die etwas anderes
    misst als ihr Etikett behauptet.
    """


# ---------- Guards ----------
def pruefe_schreibziel(pfad):
    """Nie durch einen Symlink schreiben -- vor JEDEM Schreibzugriff der Skripte.

    Vorfall: Die README empfahl, ~/rag-lab/knowledge.jsonl per Symlink neben rag.py
    zu legen. Ein Testlauf schrieb ueber classify.main() dorthin und damit in die
    LIVE-Wissensbasis der Pipe (79 Eintraege "flavor", 8 Minuten 0 Chunks). Lesen
    durch einen Symlink bleibt erlaubt; zum Schreiben ist er nie noetig -- wer eine
    Datei ausserhalb meint, nennt ihren echten Pfad. (Ein symlinktes Verzeichnis
    data/ ist davon nicht betroffen: geprueft wird die Datei selbst.)
    """
    if os.path.islink(pfad):
        raise KonfigFehler(
            f"{pfad} ist ein Symlink auf {os.path.realpath(pfad)} -- die Skripte schreiben nie durch "
            "Symlinks (so wurde einmal die Live-Wissensbasis ueberschrieben). Die Zieldatei direkt "
            "angeben (z.B. --spiel / echter Pfad) oder den Symlink entfernen.")
    return pfad


def pruefe_chunk_konfiguration(size=None, overlap=None):
    """CHUNK_SIZE muss echt groesser als CHUNK_OVERLAP sein.

    Sonst ist die Schrittweite <= 0 und die Chunk-Schleife kommt nie voran
    (gemessen bei CHUNK_SIZE=150 gegen den festen Overlap 150: start waechst
    nicht mehr, der Prozess haengt ohne Fehlermeldung).
    """
    size = CHUNK_SIZE if size is None else size
    overlap = CHUNK_OVERLAP if overlap is None else overlap
    if size <= overlap:
        raise KonfigFehler(
            f"CHUNK_SIZE={size} muss groesser als CHUNK_OVERLAP={overlap} sein. "
            f"Schrittweite waere {size - overlap} (<= 0) -> Endlosschleife beim Chunken. "
            f"Also CHUNK_SIZE erhoehen oder CHUNK_OVERLAP senken."
        )
    return size, overlap


def zerteile(text, size=None, overlap=None):
    """Text in ueberlappende Stuecke schneiden. Prueft die Schrittweite an der Schleife selbst."""
    size, overlap = pruefe_chunk_konfiguration(size, overlap)
    schritt = size - overlap
    return [text[start:start + size] for start in range(0, len(text), schritt)]


def chunk_seite(c):
    """Seitenzahl eines knowledge.jsonl-Eintrags -- ohne stillen Fallback.

    Frueher stand hier c.get("seite", c["id"]): fehlte das Feld, wanderte die
    Chunk-ID in das Feld "seite" und der Systemprompt druckte sie als
    "Fundstelle (Seite)" aus. Gemessen auf einer ingest.py-Basis mit 79
    Eintraegen: Seitenangaben bis 79 bei einem 15-seitigen Heft.
    """
    if "seite" not in c:
        raise KonfigFehler(
            f"knowledge.jsonl-Eintrag {c.get('id', '?')!r} hat kein Feld 'seite'. "
            "Ohne Seite gibt es keine zitierfaehige Fundstelle -- frueher rutschte "
            "hier die Chunk-ID ins Feld 'seite' und wurde als Seitenzahl ausgegeben. "
            "Die Datei muss von einem Skript geschrieben sein, das 'seite' mitschreibt: "
            "auto_ingest.py tut das in allen Zweigen; ingest.py und vision_ingest.py "
            "muessen es ebenfalls tun. Kein Fallback, weil eine erfundene Seitenzahl "
            "schlimmer ist als ein Abbruch."
        )
    return c["seite"]


def lies_drop_types(env=None):
    """DROP_TYPES lesen und validieren -- oder hart abbrechen.

    DROP_TYPES ist ein INDEX-Filter (welche Chunks gar nicht erst eingebettet
    werden). Auf die Wertung wirkt es bewusst nirgends mehr. Damit es nicht
    still ins Leere greift, wird jede Konstellation abgelehnt, in der es gesetzt
    ist, aber nicht wirken kann.
    """
    env = os.environ if env is None else env
    drop = [x.strip() for x in env.get("DROP_TYPES", "").split(",") if x.strip()]
    if not drop:
        return set()
    unbekannt = [x for x in drop if x not in CHUNK_TYPEN]
    if unbekannt:
        raise KonfigFehler(
            f"DROP_TYPES nennt unbekannte Werte: {', '.join(unbekannt)}. "
            f"classify.py vergibt ausschliesslich {', '.join(CHUNK_TYPEN)}. "
            "Die Frage-Typen des Golden Sets (fakt, falle, leerstelle, tabelle) sind "
            "eine andere Taxonomie und hier nicht zulaessig."
        )
    quelle = env.get("SOURCE")
    if quelle != "knowledge":
        raise KonfigFehler(
            f"DROP_TYPES={','.join(drop)} gesetzt, aber SOURCE={quelle!r}. "
            "Der Typ-Filter greift nur auf knowledge.jsonl (SOURCE=knowledge); "
            "auf dem pypdf-Weg gibt es keine Typen und der Filter wuerde nichts tun. "
            "Also SOURCE=knowledge setzen oder DROP_TYPES weglassen."
        )
    return set(drop)


def pruefe_typ_feld(rohchunks, drop):
    """DROP_TYPES ohne vorherigen classify.py-Lauf ist ein Irrtum, kein No-op."""
    if drop and not any("typ" in c for c in rohchunks):
        raise KonfigFehler(
            f"DROP_TYPES={','.join(sorted(drop))} gesetzt, aber kein Eintrag in "
            "knowledge.jsonl hat ein Feld 'typ' -- classify.py zuerst laufen lassen. "
            "Ohne Typen filtert der Filter nichts und die Zahl waere eine andere, "
            "als das Etikett behauptet."
        )


# ---------- Spiele: ein Verzeichnis pro Spiel unter data/ ----------
# data/<spiel_id>/knowledge.jsonl  -- Chunks, jeder mit 'spiel' und 'spiel_id'
# data/<spiel_id>/spiel.json       -- Name, Aliase, Sprache, Quell-PDF
# data/<spiel_id>/golden_set.json  -- optional, Format wie golden_set.example.json
# Die spiel_id ist ein Slug und zugleich Verzeichnisname. Sie wird streng geprueft,
# weil sie aus Aufrufen von aussen (Pipe, CLI) in einen Pfad wandert.
SPIEL_ID_MUSTER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Sprache des Regelhefts -> Wort fuer die Ingestion-Prompts. Neue Sprachen hier ergaenzen.
SPRACHEN = {"de": ("deutsche", "Deutsch"), "en": ("englische", "Englisch")}


# Buchstaben, die NFKD nicht in Grundbuchstabe + Akzent zerlegt (oder die deutsch
# ausgeschrieben werden sollen). Alles andere erledigt NFKD: é->e, â->a, ó->o, Ｆ->f, ﬁ->fi.
_TRANSLIT = (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("ł", "l"), ("ø", "o"), ("æ", "ae"),
             ("œ", "oe"), ("đ", "d"), ("ð", "d"), ("þ", "th"), ("ı", "i"))


def spiel_slug(name):
    """Anzeigename -> stabile spiel_id ("Brass: Birmingham" -> "brass-birmingham").

    Umlaute werden ausgeschrieben statt zu Bindestrichen ("Kämpfer" -> "kaempfer",
    nicht "k-mpfer"); ß wird zu ss (APFS faltet ohnehin so); sonstige Akzente
    fallen per NFKD weg ("Café Łódź" -> "cafe-lodz"). Was dann noch kein ASCII
    ist (etwa CJK), faellt weg -- bleibt nichts, ist das ein Fehler.
    """
    s = (name or "").casefold()
    for alt, neu in _TRANSLIT:
        s = s.replace(alt, neu)
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s.casefold()).strip("-")
    if not s:
        raise KonfigFehler(f"Aus dem Spielnamen {name!r} laesst sich keine spiel_id bilden.")
    return s


def pruefe_spiel_id(spiel_id):
    if not isinstance(spiel_id, str) or not SPIEL_ID_MUSTER.fullmatch(spiel_id):
        raise KonfigFehler(
            f"Ungueltige spiel_id {spiel_id!r}: erlaubt sind Kleinbuchstaben, Ziffern und "
            "einzelne Bindestriche (z.B. food-chain-magnate).")
    return spiel_id


def spiel_verzeichnis(spiel_id, data_dir=None):
    return os.path.join(data_dir or DATA_DIR, pruefe_spiel_id(spiel_id))


def knowledge_pfad(spiel_id, data_dir=None):
    return os.path.join(spiel_verzeichnis(spiel_id, data_dir), "knowledge.jsonl")


def lies_spiel(spiel_id, data_dir=None):
    """spiel.json eines Spiels -- fehlt es, ist das Verzeichnis kein Spiel."""
    pfad = os.path.join(spiel_verzeichnis(spiel_id, data_dir), "spiel.json")
    if not os.path.exists(pfad):
        raise KonfigFehler(f"{pfad} fehlt -- {spiel_id!r} ist kein angelegtes Spiel.")
    with open(pfad, encoding="utf-8") as f:
        meta = json.load(f)
    if meta.get("spiel_id") != spiel_id:
        raise KonfigFehler(f"{pfad}: spiel_id {meta.get('spiel_id')!r} passt nicht zum Verzeichnis {spiel_id!r}.")
    if not meta.get("name"):
        raise KonfigFehler(f"{pfad}: Feld 'name' fehlt.")
    return meta


def liste_spiele(data_dir=None):
    """Alle spiel_ids unter data/ (Verzeichnisse mit spiel.json), sortiert."""
    data_dir = data_dir or DATA_DIR
    if not os.path.isdir(data_dir):
        return []
    return sorted(d for d in os.listdir(data_dir)
                  if SPIEL_ID_MUSTER.fullmatch(d)
                  and os.path.exists(os.path.join(data_dir, d, "spiel.json")))


def lege_spiel_an(name, spiel_id=None, sprache=None, aliase=None, quelle_pdf=None, data_dir=None):
    """Verzeichnis + spiel.json anlegen oder ergaenzen; gibt die Metadaten zurueck.

    Vorhandene Angaben bleiben stehen, wenn der Aufruf sie nicht nennt -- ein
    zweiter Ingestion-Lauf ohne --aliase loescht also keine gepflegten Aliase.
    """
    spiel_id = pruefe_spiel_id(spiel_id or spiel_slug(name))
    verz = spiel_verzeichnis(spiel_id, data_dir)
    os.makedirs(verz, exist_ok=True)
    pfad = os.path.join(verz, "spiel.json")
    meta = {"spiel_id": spiel_id, "name": name, "aliase": [], "sprache": "de", "quelle_pdf": None}
    if os.path.exists(pfad):
        with open(pfad, encoding="utf-8") as f:
            meta.update(json.load(f))
        # Zwei verschiedene Spiele, eine spiel_id ("Die Crew" / "Die Crew?" waeren
        # dasselbe, "Café" / "Cafe!" auch -- aber "Brass" und "Brass!!" eines anderen
        # Verlags nicht unterscheidbar): laut statt still zusammenzulegen.
        if name and normalisiere(name) != normalisiere(meta["name"]):
            raise KonfigFehler(
                f"spiel_id {spiel_id!r} gehoert schon zu {meta['name']!r}, nicht zu {name!r}. "
                "Fuer ein anderes Spiel eine eigene --spiel-id waehlen; fuer eine Umbenennung "
                f"{pfad} von Hand aendern.")
        meta["name"] = name or meta["name"]
    if aliase is not None:
        meta["aliase"] = [a.strip() for a in aliase if a and a.strip()]
    if sprache is not None:
        meta["sprache"] = sprache
    if quelle_pdf is not None:
        meta["quelle_pdf"] = os.path.basename(quelle_pdf)
    if meta["sprache"] not in SPRACHEN:
        raise KonfigFehler(f"Sprache {meta['sprache']!r} unbekannt; bekannt: {', '.join(SPRACHEN)}. "
                           "Neue Sprachen in rag.SPRACHEN ergaenzen.")
    with open(pruefe_schreibziel(pfad), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return meta


def vision_prompt(spiel=None, sprache="de"):
    """Vision-Prompt fuer auto_ingest.py und vision_ingest.py.

    Frueher stand dort fest "Diagramm von Mitarbeiterkarten" (Food Chain Magnate).
    Das Spiel geht nur als Name ein, die Art der Elemente wird nicht vorgegeben.
    """
    wo = f"des Brettspiels „{spiel}“" if spiel else "eines Brettspiels"
    return (f"Auf dem Bild ist eine Seite aus dem Regelheft {wo} mit Grafiken "
            "(z.B. Karten, Plaettchen, Tabellen oder Diagramme). "
            "Liste JEDES dargestellte Element einzeln auf, ein Eintrag pro Zeile im Format "
            "'Name: Effekt und alle Werte'. Uebernimm alle Zahlen (z.B. Reichweite, "
            "Dauer, Kosten) exakt vom Bild. Erfinde nichts. "
            f"Antworte auf {SPRACHEN[sprache][1]}.")


def spiel_felder(meta):
    """Die zwei Felder, die jeder Chunk eines Spiels traegt."""
    return {"spiel": meta["name"], "spiel_id": meta["spiel_id"]}


def spiel_argumente(argv):
    """--spiel NAME [--spiel-id ID] [--sprache de] [--aliase "a,b"] aus argv loesen.

    Gibt (restliche Argumente, Optionen-dict oder None) zurueck. Ohne --spiel und
    --spiel-id bleibt es beim alten Ein-Datei-Weg. Bewusst ohne argparse, weil die
    Skripte ihre Positionsargumente weiter selbst lesen (Tests rufen main() direkt).
    """
    rest, opt = [], {}
    namen = {"--spiel": "name", "--spiel-id": "spiel_id", "--sprache": "sprache", "--aliase": "aliase"}
    i = 0
    argv = list(argv)
    while i < len(argv):
        a = argv[i]
        schluessel, wert = (a.split("=", 1) + [None])[:2] if a.startswith("--") else (a, None)
        if schluessel in namen:
            if wert is None:
                if i + 1 >= len(argv):
                    raise KonfigFehler(f"{schluessel} braucht einen Wert.")
                wert = argv[i + 1]
                i += 1
            opt[namen[schluessel]] = wert
        else:
            rest.append(a)
        i += 1
    if not opt:
        return rest, None
    if "aliase" in opt:
        opt["aliase"] = opt["aliase"].split(",")
    if "name" not in opt:
        # Nur --spiel-id: das Spiel muss schon angelegt sein, der Name kommt aus spiel.json.
        if "spiel_id" not in opt:
            raise KonfigFehler("--spiel NAME oder --spiel-id ID angeben.")
        opt["name"] = None
    return rest, opt


def bereite_spiel_vor(opt, quelle_pdf=None, data_dir=None):
    """Optionen aus spiel_argumente -> (meta, Pfad der knowledge.jsonl des Spiels)."""
    if opt.get("name") is None:
        meta_alt = lies_spiel(pruefe_spiel_id(opt["spiel_id"]), data_dir)
        opt = dict(opt, name=meta_alt["name"])
    meta = lege_spiel_an(opt["name"], opt.get("spiel_id"), opt.get("sprache"),
                         opt.get("aliase"), quelle_pdf, data_dir)
    return meta, knowledge_pfad(meta["spiel_id"], data_dir)


def lies_jsonl(pfad):
    with open(pfad, encoding="utf-8") as f:
        return [json.loads(z) for z in f if z.strip()]


def schreibe_jsonl(pfad, eintraege):
    with open(pruefe_schreibziel(pfad), "w", encoding="utf-8") as f:
        for e in eintraege:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def lies_spiel_chunks(spiel_id, data_dir=None):
    """knowledge.jsonl eines Spiels -- jeder Eintrag muss zu diesem Spiel gehoeren.

    Ein Chunk mit fremder oder fehlender spiel_id ist ein Kopierfehler: er wuerde
    im Index unter dem falschen Spiel stehen und Regeln eines anderen Spiels
    zitieren. Deshalb Abbruch statt stiller Uebernahme.
    """
    pfad = knowledge_pfad(spiel_id, data_dir)
    if not os.path.exists(pfad):
        raise KonfigFehler(f"{pfad} fehlt -- fuer {spiel_id!r} wurde noch nichts eingelesen.")
    roh = lies_jsonl(pfad)
    falsch = [c.get("id", "?") for c in roh if c.get("spiel_id") != spiel_id]
    if falsch:
        raise KonfigFehler(
            f"{pfad}: {len(falsch)} Eintrag/Eintraege ohne oder mit fremder spiel_id "
            f"(z.B. id {falsch[0]!r}). Einlesen mit --spiel wiederholen oder "
            "`python rag.py migriere` benutzen.")
    return roh


# ---------- Ergaenzung eines Altbestands (Spec ergaenzungsdatei) ----------
# data/<spiel_id>/ergaenzung.jsonl traegt Wissen nach, das im Heft nur in Diagrammen steckt. Die Datei
# wird nur gelesen (REQ-ERG-7); ihre Haeppchen stehen im Index hinter denen der Wissensbasis und
# tragen dort die Herkunft (Spalte herkunft). Der Mechanismus kennt nur Dateiname, Felder und
# Pruefregeln -- kein Spiel, keine Seite (REQ-ERG-13).
ERGAENZUNG_DATEI = "ergaenzung.jsonl"
HERKUNFT_ERGAENZUNG = "ergaenzung"   # Wert von chunks.herkunft und lade_spiel-Feld "herkunft"
ERGAENZUNG_KENNZEICHEN = "Ergänzung"   # sichtbar in ask-Ausgabe und Pipe-Fusszeile (REQ-ERG-9)


def ergaenzung_pfad(spiel_id, data_dir=None):
    return os.path.join(spiel_verzeichnis(spiel_id, data_dir), ERGAENZUNG_DATEI)


def ergaenzungs_zusatz(chunk):
    """Zusatz " Ergänzung" hinter der Fundstelle eines Ergaenzungs-Haeppchens eines Mehr-Buecher-Bestands (ask, REQ-ERGMB-10)."""
    return f" {ERGAENZUNG_KENNZEICHEN}" if chunk.get("herkunft") == HERKUNFT_ERGAENZUNG else ""


def ist_ergaenzung(chunk):
    """Stammt das Haeppchen aus der Ergaenzung? (Feld herkunft aus der Index-Zeile, REQ-ERG-4)"""
    return chunk.get("herkunft") == HERKUNFT_ERGAENZUNG


def _ganze_zahl(wert):
    """int, aber kein Wahrheitswert (True ist in Python ein int)."""
    return isinstance(wert, int) and not isinstance(wert, bool)


def lies_ergaenzung(spiel_id, data_dir=None):
    """Eintraege der Ergaenzung eines Bestands in Dateifolge, None ohne Datei (REQ-ERG-1).

    Jeder Verstoss bricht mit KonfigFehler ab -- Pfad, Zeilennummer und, soweit vorhanden, id in der
    Meldung; kein Eintrag wird uebersprungen, ergaenzt oder umgedeutet (REQ-ERG-2). Gelesen wird auch
    durch einen Symlink; ein Symlink ins Leere ist ein Fehler, keine fehlende Datei.
    """
    return pruefe_ergaenzung(ergaenzung_pfad(spiel_id, data_dir), spiel_id)


def _pruefe_buch_eintrag(d, ort, buch):
    """Zusatzpruefungen eines Eintrags der Buch-Ergaenzung (Spec ergaenzung-mehrbuch, REQ-ERGMB-2 Fall 8-10)."""
    if d.get("buch_id") != buch["buch_id"]:
        raise KonfigFehler(f"{ort}: buch_id {d.get('buch_id')!r} fehlt oder passt nicht zum Buchverzeichnis "
                           f"{buch['buch_id']!r}.")
    if "abschnittspfad" in d and not (isinstance(d["abschnittspfad"], list) and all(
            isinstance(t, str) and t.strip() for t in d["abschnittspfad"])):
        raise KonfigFehler(f"{ort}: abschnittspfad {d['abschnittspfad']!r} ist keine Liste nicht leerer "
                           "Zeichenketten.")
    if "fassung" in d and d["fassung"] != buch["fassung"]:
        raise KonfigFehler(f"{ort}: fassung {d['fassung']!r} des Eintrags passt nicht zur deklarierten Fassung "
                           f"{buch['fassung']!r} des Buchs; ohne Feld fassung gilt die Fassung des Buchs.")


def pruefe_ergaenzung(pfad, spiel_id, buch=None):
    """Eintraege einer Ergaenzungsdatei in Dateifolge, None ohne Datei -- EINE Pruefung fuer die Ergaenzung
    eines Altbestands (buch=None) und die Buch-Ergaenzung eines Mehr-Buecher-Bestands (buch = Deklaration
    des Buchs; dazu buch_id, abschnittspfad und fassung, REQ-ERGMB-2, -14)."""
    if not os.path.exists(pfad):
        if os.path.lexists(pfad):
            raise KonfigFehler(f"{pfad} ist ein Symlink ins Leere ({os.path.realpath(pfad)}).")
        return None
    try:
        with open(pfad, encoding="utf-8") as f:
            zeilen = list(f)
    except UnicodeDecodeError as e:
        raise KonfigFehler(f"{pfad}: keine UTF-8-Datei ({e}).") from e
    eintraege, zeile_der_id = [], {}
    for nr, roh in enumerate(zeilen, 1):
        if not roh.strip():
            continue
        try:
            d = json.loads(roh)
        except ValueError:
            d = None
        if not isinstance(d, dict):
            raise KonfigFehler(f"{pfad}: Zeile {nr} ist kein JSON-Objekt.")
        ort = f"{pfad}: Zeile {nr}" + (f" (id {d['id']!r})" if "id" in d else "")
        if d.get("spiel_id") != spiel_id:
            raise KonfigFehler(f"{ort}: spiel_id {d.get('spiel_id')!r} fehlt oder passt nicht zum Verzeichnis "
                               f"{spiel_id!r}.")
        if not (_ganze_zahl(d.get("seite")) and d["seite"] >= 1):
            raise KonfigFehler(f"{ort}: seite {d.get('seite')!r} fehlt oder ist keine ganze Zahl >= 1.")
        if not (isinstance(d.get("text"), str) and d["text"].strip()):
            raise KonfigFehler(f"{ort}: text fehlt, ist keine Zeichenkette oder ist leer.")
        if not _ganze_zahl(d.get("id")):
            raise KonfigFehler(f"{ort}: id fehlt oder ist keine ganze Zahl.")
        if d["id"] in zeile_der_id:
            raise KonfigFehler(f"{pfad}: Zeilen {zeile_der_id[d['id']]} und {nr} haben dieselbe id {d['id']}.")
        if "typ" in d and d["typ"] not in CHUNK_TYPEN:
            raise KonfigFehler(f"{ort}: typ {d['typ']!r} unbekannt; erlaubt: {', '.join(CHUNK_TYPEN)}.")
        if buch is not None:
            _pruefe_buch_eintrag(d, ort, buch)
        zeile_der_id[d["id"]] = nr
        eintraege.append(d)
    if not eintraege:
        raise KonfigFehler(f"{pfad} enthaelt keinen einzigen Eintrag (leer oder nur Leerzeilen). "
                           "Ohne Inhalt die Datei entfernen.")
    return eintraege


# ---------- Mehr-Buecher-Bestand (Spec mehrbuch-bestand) ----------
# Ein Bestand (data/<spiel_id>/) kann in spiel.json eine Liste "buecher" deklarieren; jedes Buch
# liegt in data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl mit eigenem Fingerprint. Ohne
# "buecher" ist es ein Altbestand: eine knowledge.jsonl, gelesen wie bisher (REQ-MB-3).
# Titel, Fassungen, Inhaltsarten und Hinweistexte sind Daten -- kein Code-Pfad kennt Namen.
FILTER_FELDER = ("buch_id", "fassung", "sprache", "inhaltsart")
PFAD_TRENNER = " › "
VORSPANN_STANDARD = "Vorspann"


def ist_mehrbuch(meta):
    """Deklariert spiel.json eine Buecherliste? (sonst Altbestand)"""
    return isinstance(meta.get("buecher"), list)


def pruefe_buch_id(buch_id):
    """buch_id: Slug nach derselben Regel wie spiel_id -- sie wird zum Verzeichnisnamen."""
    if not isinstance(buch_id, str) or not SPIEL_ID_MUSTER.fullmatch(buch_id):
        raise KonfigFehler(
            f"Ungueltige buch_id {buch_id!r}: erlaubt sind Kleinbuchstaben, Ziffern und einzelne "
            "Bindestriche (gleiche Regel wie spiel_id).")
    return buch_id


def buch_pfad(spiel_id, buch_id, data_dir=None):
    """data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl"""
    return os.path.join(spiel_verzeichnis(spiel_id, data_dir), "buecher", pruefe_buch_id(buch_id),
                        "knowledge.jsonl")


def _text_feld(b, feld, pflicht=True):
    wert = b.get(feld)
    if wert is None and not pflicht:
        return None
    if not isinstance(wert, str) or not wert.strip():
        raise KonfigFehler(f"Buch {b.get('buch_id')!r}: Feld {feld!r} fehlt oder ist leer.")
    return wert


def pruefe_buecher(meta):
    """Buecherliste aus spiel.json pruefen (REQ-MB-1, -10); Rueckgabe: die Liste in Deklarationsfolge."""
    buecher = meta.get("buecher")
    if not isinstance(buecher, list) or not buecher:
        raise KonfigFehler(f"{meta.get('spiel_id')}: 'buecher' muss eine nicht leere Liste sein.")
    ids, quellen = set(), {}
    for b in buecher:
        if not isinstance(b, dict):
            raise KonfigFehler(f"{meta.get('spiel_id')}: Eintrag {b!r} in 'buecher' ist kein Objekt.")
        bid = pruefe_buch_id(b.get("buch_id"))
        if bid in ids:
            raise KonfigFehler(f"{meta.get('spiel_id')}: buch_id {bid!r} ist doppelt deklariert.")
        ids.add(bid)
        for feld in ("titel", "fassung", "quelle", "inhaltsart"):
            _text_feld(b, feld)
        if b.get("sprache") not in SPRACHEN:
            raise KonfigFehler(f"Buch {bid!r}: Sprache {b.get('sprache')!r} unbekannt; bekannt: "
                               f"{', '.join(SPRACHEN)}.")
        quelle = os.path.normpath(b["quelle"])
        if quelle in quellen:
            raise KonfigFehler(f"Buch {bid!r} und {quellen[quelle]!r} nennen dieselbe Quelldatei {b['quelle']!r}.")
        quellen[quelle] = bid
        for z in b.get("inhaltsarten") or []:
            if (not isinstance(z, dict) or not isinstance(z.get("praefix"), list) or not z["praefix"]
                    or not all(isinstance(t, str) for t in z["praefix"]) or not isinstance(z.get("inhaltsart"), str)):
                raise KonfigFehler(f"Buch {bid!r}: Inhaltsart-Zuweisung {z!r} braucht 'praefix' (Liste von "
                                   "Ueberschriften) und 'inhaltsart'.")
        if "typ_filter" in b:
            tf = b["typ_filter"]
            if (not isinstance(tf, list) or not tf or not all(isinstance(t, str) and t in CHUNK_TYPEN for t in tf)
                    or len(set(tf)) != len(tf)):
                raise KonfigFehler(f"Buch {bid!r}: typ_filter {tf!r} muss eine nicht leere Liste ohne Doppelte aus "
                                   f"{', '.join(CHUNK_TYPEN)} sein (REQ-INGB-17).")
    return buecher


def pruefe_fassungsregeln(regeln):
    """{inhaltsart: {"massgeblich": [fassung, ...], "gekennzeichnet": {fassung: Hinweistext}}} (REQ-MB-5)."""
    regeln = regeln or {}
    if not isinstance(regeln, dict):
        raise KonfigFehler(f"'fassungsregeln' muss ein Objekt sein, nicht {type(regeln).__name__}.")
    for art, r in regeln.items():
        if (not isinstance(r, dict) or not isinstance(r.get("massgeblich", []), list)
                or not isinstance(r.get("gekennzeichnet", {}), dict)
                or not all(isinstance(t, str) and t.strip() for t in r.get("gekennzeichnet", {}).values())):
            raise KonfigFehler(f"Fassungsregel fuer {art!r}: 'massgeblich' ist eine Liste von Fassungen, "
                               "'gekennzeichnet' ein Objekt Fassung -> Hinweistext.")
    return {art: {"massgeblich": list(r.get("massgeblich", [])), "gekennzeichnet": dict(r.get("gekennzeichnet", {}))}
            for art, r in regeln.items()}


def lies_buecher(spiel_id, data_dir=None):
    """Buecher eines Bestands. Ein Altbestand gilt als genau ein Buch (aus spiel.json abgeleitet)."""
    meta = lies_spiel(spiel_id, data_dir)
    if ist_mehrbuch(meta):
        return pruefe_buecher(meta)
    quelle = meta.get("quelle_pdf")
    return [{"buch_id": spiel_id, "titel": meta["name"],
             "fassung": os.path.splitext(quelle)[0] if quelle else None,
             "sprache": meta.get("sprache"), "quelle": quelle, "inhaltsart": None, "altbestand": True}]


def buecher_fuer_judge(spiel_id, data_dir=None):
    """Buecherdeklaration fuer den Judge (REQ-MB-6): wie lies_buecher, je Buch dazu die Hinweistexte
    gekennzeichneter Fassungen ("hinweise"). None fuer Altbestaende oder ohne spiel.json."""
    try:
        verz = spiel_verzeichnis(spiel_id, data_dir)
    except KonfigFehler:
        return None
    if not os.path.exists(os.path.join(verz, "spiel.json")):
        return None
    meta = lies_spiel(spiel_id, data_dir)
    if not ist_mehrbuch(meta):
        return None
    regeln = pruefe_fassungsregeln(meta.get("fassungsregeln"))
    return [dict(b, hinweise=sorted({r["gekennzeichnet"][b["fassung"]] for r in regeln.values()
                                     if b["fassung"] in r["gekennzeichnet"]}))
            for b in pruefe_buecher(meta)]


def inhaltsart_fuer(buch, pfad):
    """Inhaltsart eines Abschnittspfads: laengstes passendes Pfad-Praefix, sonst der Standard des Buchs."""
    beste, laenge = buch["inhaltsart"], -1
    for z in buch.get("inhaltsarten") or []:
        p = [titelnorm(t) for t in z["praefix"]]          # Praefixe normalisiert wie die Pfade (REQ-MB-33)
        if len(p) > laenge and list(pfad[:len(p)]) == p:
            beste, laenge = z["inhaltsart"], len(p)
    return beste


def titelnorm(titel):
    """REQ-MB-33: NFC, jede Leerraumfolge (CR, LF, Tab, U+00A0 ...) -> ein Leerzeichen, ohne Rand-Leerraum."""
    return " ".join(unicodedata.normalize("NFC", titel or "").split())


def titelvorsatz(abschnittspfad):
    """Vorsatz, mit dem jeder Haeppchentext beginnt (REQ-MB-15) -- eine Zeile, kein Leerabsatz."""
    return PFAD_TRENNER.join(abschnittspfad) + "\n" if abschnittspfad else ""


def buch_ergaenzung_pfad(spiel_id, buch_id, data_dir=None):
    """data/<spiel_id>/buecher/<buch_id>/ergaenzung.jsonl -- die Buch-Ergaenzung (REQ-ERGMB-1)."""
    return os.path.join(os.path.dirname(buch_pfad(spiel_id, buch_id, data_dir)), ERGAENZUNG_DATEI)


def wissens_dateien(spiel_id, data_dir=None):
    """Dateien, aus denen der Index eines Bestands entsteht (Altbestand: die eine knowledge.jsonl).
    Mehr-Buecher-Bestand: je Buch die Buchdatei, dahinter seine Buch-Ergaenzung, wenn es sie gibt
    (REQ-ERGMB-11: Hinzufuegen und Entfernen aendern die Liste)."""
    meta = lies_spiel(spiel_id, data_dir)
    if not ist_mehrbuch(meta):
        return [knowledge_pfad(spiel_id, data_dir)]
    dateien = []
    for b in pruefe_buecher(meta):
        dateien.append(buch_pfad(spiel_id, b["buch_id"], data_dir))
        erg = buch_ergaenzung_pfad(spiel_id, b["buch_id"], data_dir)
        if os.path.lexists(erg):
            dateien.append(erg)
    return dateien


def buch_fingerprint(spiel_id, buch_id, data_dir=None, konfig=None):
    """Stand eines Buchs (buch_staende.fingerprint). Ohne typ_filter in der Buchdeklaration bitgleich zum
    Stand davor (_buch_dateien_fingerprint); mit typ_filter geht die sortierte Liste ein (REQ-INGB-17, A22) --
    so bettet eine Filteraenderung genau dieses Buch neu ein."""
    import hashlib
    konfig = konfig or index_konfig()
    fp = _buch_dateien_fingerprint(spiel_id, buch_id, data_dir, konfig)
    meta = lies_spiel(spiel_id, data_dir)
    deklariert = next((b for b in meta.get("buecher") or [] if isinstance(b, dict) and b.get("buch_id") == buch_id), {})
    filt = deklariert.get("typ_filter")
    if filt is None:
        return fp
    h = hashlib.sha256(b"typ_filter\0" + fp.encode() + b"\0")
    h.update(json.dumps(sorted(filt), ensure_ascii=False).encode())
    return h.hexdigest()


def _buch_dateien_fingerprint(spiel_id, buch_id, data_dir=None, konfig=None):
    """Stand der Dateien eines Buchs (REQ-ERGMB-6). Ohne Buch-Ergaenzung bitgleich zum
    Stand davor: die Buchdatei. Mit Buch-Ergaenzung ein Hash ueber den Fingerprint JEDER der beiden
    Dateien -- die Dateigrenze geht ein (wie altbestand_fingerprint)."""
    import hashlib
    konfig = konfig or index_konfig()
    pfad = buch_pfad(spiel_id, buch_id, data_dir)
    erg = buch_ergaenzung_pfad(spiel_id, buch_id, data_dir)
    if not os.path.exists(erg):
        return fingerprint(pfad, konfig)
    h = hashlib.sha256(b"buch-ergaenzung\0")
    for teil in (pfad, erg):
        h.update(fingerprint(teil, konfig).encode() + b"\0")
    return h.hexdigest()


def _deklaration_fp(meta):
    """Was aus spiel.json in den Index eines Mehr-Buecher-Bestands wirkt."""
    return json.dumps({"buecher": meta.get("buecher"), "fassungsregeln": meta.get("fassungsregeln")},
                      sort_keys=True, ensure_ascii=False)


def altbestand_fingerprint(spiel_id, data_dir=None, konfig=None):
    """Fingerprint eines Altbestands (REQ-ERG-5). Ohne Ergaenzung bitgleich zum Stand davor: die eine
    knowledge.jsonl. Mit Ergaenzung ein Hash ueber den Fingerprint JEDER der beiden Dateien -- die
    Dateigrenze geht ein, ein Eintrag, der von einer Datei in die andere wandert, aendert den Stand.
    Braucht kein spiel.json (die Pipe prueft damit nur, was neben dem Index liegt)."""
    import hashlib
    konfig = konfig or index_konfig()
    wissen = knowledge_pfad(spiel_id, data_dir)
    erg = ergaenzung_pfad(spiel_id, data_dir)
    if not os.path.exists(erg):
        return fingerprint(wissen, konfig)
    h = hashlib.sha256(b"ergaenzung\0")
    for pfad in (wissen, erg):
        h.update(fingerprint(pfad, konfig).encode() + b"\0")
    return h.hexdigest()


def bestand_fingerprint(spiel_id, data_dir=None, konfig=None):
    """Fingerprint des ganzen Bestands, wie ihn staende speichert. Altbestand: wie bisher die eine
    Datei, mit Ergaenzung beide (altbestand_fingerprint); Mehr-Buecher-Bestand: Deklaration +
    Fingerprint jeder Buchdatei (REQ-MB-26), mit Buch-Ergaenzung der Stand des Buchs (buch_fingerprint)."""
    import hashlib
    konfig = konfig or index_konfig()
    meta = lies_spiel(spiel_id, data_dir)
    if not ist_mehrbuch(meta):
        return altbestand_fingerprint(spiel_id, data_dir, konfig)
    h = hashlib.sha256((konfig + "\0" + _deklaration_fp(meta)).encode())
    for b in pruefe_buecher(meta):
        pfad = buch_pfad(spiel_id, b["buch_id"], data_dir)
        if not os.path.exists(pfad):
            raise KonfigFehler(f"{pfad} fehlt -- Buch {b['buch_id']!r} ist deklariert, aber nicht eingelesen.")
        h.update(f"\0{b['buch_id']}\0{buch_fingerprint(spiel_id, b['buch_id'], data_dir, konfig)}".encode())
    return h.hexdigest()


# ---------- Spielzuordnung: Name/Alias/Hoerfehler -> Spiel (Pipe und CLI) ----------
def normalisiere(name):
    """Spielname fuer den Vergleich: klein, ohne Satzzeichen und Leerraum.

    "Brass: Birmingham" und "brass birmingham" sollen gleich aussehen; Whisper
    und Haiku liefern Titel in wechselnder Schreibweise.
    """
    return re.sub(r"[\W_]+", "", (name or "").casefold())


def katalog_aus(name, aliase):
    """{kanonischer Name: [normalisierte Schreibweisen]} aus den Valves."""
    formen = [name] + [a for a in (aliase or "").split(",") if a.strip()]
    return {name: sorted({normalisiere(f) for f in formen if normalisiere(f)})}


# Liegen die zwei besten unscharfen Treffer naeher beieinander, ist die Zuordnung
# ein Muenzwurf -- dann lieber nachfragen. Mit vielen Spielen im Index real
# ("Brass: Lancashire" / "Brass: Birmingham").
MEHRDEUTIG_ABSTAND = 0.05


# Unscharfe Treffer nur zwischen aehnlich langen Schreibweisen -- aber NUR, wenn der
# Katalog mehr als ein Spiel hat. Mit vielen Spielen wurde ein kurzer Name sonst zum
# Auffangbecken ("Fujian" -> "Fuji": difflib 2*4/10 = 0,8 genau auf der Schwelle,
# Laengen 4 zu 6 = 0,67). Mit genau einem Spiel gilt exakt das Verhalten von ed36f99:
# dort gibt es kein falsches Spiel zu treffen, und "Food Chain Magnate Regeln" /
# "... bitte" sollen weiter treffen (Entscheidung Tobias, gemessen 0/960 Abweichung).
MIN_LAENGENVERHAELTNIS = 0.8
# Vorschlaege bei mehreren Spielen: sonst schlaegt "Fujian" auf dem Sprachweg "Fuji"
# vor. Ratio >= 0,6 UND Laenge >= 0,7: Fujian/Fuji hat Laenge 0,667 (raus),
# Foodsharing Magnet/Food Chain Magnate 0,94 (bleibt), Terraforming/... Mars 0,75.
# (Laenge >= 0,6 haette Fujian/Fuji nicht ausgeschlossen.)
VORSCHLAG_RATIO, VORSCHLAG_LAENGE = 0.6, 0.7


def _laenge(n, f):
    return min(len(n), len(f)) / max(len(n), len(f), 1)


def _treffer_wert(n, f, schwelle, laengenregel=True):
    """difflib-Ratio fuer einen TREFFER; 0, wenn Laenge oder Schnelltest ausschliessen."""
    if laengenregel and _laenge(n, f) < MIN_LAENGENVERHAELTNIS:
        return 0.0
    m = difflib.SequenceMatcher(None, n, f)
    if m.real_quick_ratio() < schwelle or m.quick_ratio() < schwelle:
        return 0.0
    return m.ratio()


def ordne_spiel(anfrage, katalog, schwelle=0.8):
    """("treffer", Name) oder ("unbekannt", [Vorschlaege]).

    Exakt nach Normalisierung, sonst unscharf (difflib) gegen jede Schreibweise --
    fuer Hoerfehler wie "Food Chain Magnet". Unterhalb der Schwelle kein Treffer:
    lieber "kein Regelheft" als die Regeln des falschen Spiels. Bei mehr als einem
    Spiel im Katalog zusaetzlich: kein Treffer, wenn die Anfrage mehrdeutig ist
    (exakt bei mehreren Spielen, etwa ein gemeinsamer Alias, oder zwei unscharfe
    Treffer fast gleichauf), kein unscharfer Treffer zwischen deutlich verschieden
    langen Schreibweisen, und Vorschlaege nur ab VORSCHLAG_RATIO/VORSCHLAG_LAENGE.
    Mit genau einem Spiel: das Verhalten von ed36f99 (Vorschlaege ab Ratio 0,5).
    """
    n = normalisiere(anfrage)
    if not n:
        return "unbekannt", []
    mehrere = len(katalog) > 1
    exakt = sorted(kanon for kanon, formen in katalog.items() if n in formen)
    if len(exakt) == 1:
        return "treffer", exakt[0]
    if exakt:
        return "unbekannt", exakt
    bewertet = []
    for kanon, formen in katalog.items():
        bewertet.append((max(_treffer_wert(n, f, schwelle, mehrere) for f in formen), kanon))
    bewertet.sort(reverse=True)
    if bewertet and bewertet[0][0] >= schwelle:
        knapp = [k for r, k in bewertet if r >= schwelle and bewertet[0][0] - r < MEHRDEUTIG_ABSTAND]
        if len(knapp) > 1:
            return "unbekannt", knapp
        return "treffer", bewertet[0][1]
    if not mehrere:
        roh = sorted(((max(difflib.SequenceMatcher(None, n, f).ratio() for f in formen), kanon)
                      for kanon, formen in katalog.items()), reverse=True)
        return "unbekannt", [k for r, k in roh if r >= 0.5]
    roh = sorted(((max((difflib.SequenceMatcher(None, n, f).ratio() for f in formen
                        if _laenge(n, f) >= VORSCHLAG_LAENGE), default=0.0), kanon)
                  for kanon, formen in katalog.items()), reverse=True)
    return "unbekannt", [k for r, k in roh if r >= VORSCHLAG_RATIO]


# ---------- Spiel im Chat (Index-Weg der Pipe, ohne regelfrage.spiel) ----------
# Entscheidung Tobias (Spec D', praezisiert in Runde 6 und 7): Im Chat wird das Spiel
# explizit gewaehlt -- fuer NICHT markierte Spiele keine Erkennung von Spielnamen im
# Freitext, auch nicht in der ersten Nachricht. Gemessen am Stand davor ("erste exakte
# Nennung"): 59/100 erste Fragen setzten ein Spiel, ~43 davon falsch ("Wie endet das
# Spiel?" -> "Das Spiel").
#   Ueberall:   Spiel: X    |    Wechsel zu X
#       ("Spiel:X", "spiel: x" gehen auch), jeweils optional ":<Frage>" dahinter --
#       dann wird <Frage> beantwortet. "Spiel X" OHNE Doppelpunkt ist hier KEINE Wahl
#       (Kollision mit dem Imperativ: "Spiel solo", "Spiel nochmal").
#   Direkt nach unserer Rueckfrage (RUECKFRAGE oder eine KEIN_REGELHEFT-Meldung) ist die
#   Nachricht ein Wahl-Versuch:
#     (a) zusaetzlich gueltig: "X", "fuer X", "bei X", "Spiel X", "Das Spiel heisst X",
#         jeweils ggf. mit "bitte"/"danke", X exakt;
#     (b) kein exakter Name, aber ein Vorschlag (chat_vorschlaege) -> "Kein Regelheft zu
#         ... Meintest du X?"; die urspruengliche Frage bleibt gemerkt;
#     (c) kein Vorschlag -> die Nachricht ist eine NEUE Frage (eine neue Kette beginnt).
#   (d) Beantwortet wird die letzte Nutzer-Nachricht VOR der ERSTEN Rueckfrage der Kette,
#       nie eine Antwort auf eine Rueckfrage -- ueber beliebig viele Runden. Eine Wahl mit
#       eigener Frage ("Spiel: X: <Frage>") beantwortet ihre Frage.
# X ist ein Name oder Alias exakt (chat_norm). Die Wahl gilt fuer den ganzen Chat bis
# zur naechsten -- kein Fenster. Eine unbekannte Wahl ("Spiel: Azull") wird gemeldet,
# nie still im alten Spiel beantwortet; das alte Spiel bleibt gewaehlt. Eine reine
# Namensnachricht eines nicht markierten Spiels ohne Rueckfrage ist eine gewoehnliche
# Frage im aktuellen Spiel.
# Spec spiel-freitext (.specify/specs/spiel-freitext/spec.md, Fassung 5a): Spiele mit "im_freitext": true
# in spiel.json (im Index, chat_woerterbuch(katalog, markiert=...)) zaehlen auch im Freitext --
# nur in Frage-Nachrichten, also ohne ausdrueckliche Wahl und nach einer Rueckfrage nur im Fall
# (c); (a) bis (d) gehen vor (REQ-SPF-11):
#   Nennung (E7, REQ-SPF-4): eine Wortfolge (Woerter ohne Trenner aneinander, chat_norm) ist EXAKT
#       eine Schreibweise eines markierten Spiels. Keine Tippfehler-Toleranz im Freitext: "Felsensage",
#       "Concordias", "Stone Age" nennen nichts, die Nachricht laeuft nach D' (Rueckfrage bzw. das
#       bisherige Spiel). Unscharf (ordne_spiel, Vorschlaege) bleibt nur die ausdrueckliche Wahl.
#   Laengster Titel (E5, REQ-SPF-18): eine Nennung, die ganz in einer laengeren exakten
#       Schreibweise eines anderen Spiels im Index liegt, faellt weg ("Brass" in "Brass:
#       Lancashire"); ein nicht markierter laengerer Titel waehlt dabei selbst nichts. Ein
#       Tippfehler im laengeren Titel verdraengt nicht ("Brass Lancashir" -> Brass, A29, G12);
#       `rag.py index` warnt vor solchen Paaren (REQ-SPF-19, warnungen_freitext).
#   Gemeinsame Schreibweise (E6): teilt ein nicht markiertes Spiel die getroffene
#       Schreibweise ("Brass"), zaehlt es mit -> Rueckfrage, auch im laufenden Chat. Wer nur
#       das markierte meint, entfernt den Alias beim anderen.
#   Genau ein Spiel genannt (markiert): es wird gewaehlt und diese Nachricht beantwortet,
#       auch im laufenden Chat (Wechsel; die Pipe sagt ihn in der ersten Zeile an, die
#       Ansage zaehlt nicht als Rueckfrage und wird hier nicht gelesen). Zwei oder mehr:
#       Rueckfrage, das Spiel bleibt (REQ-SPF-6 bis -9).
#   Namensnachricht eines markierten Spiels ohne Rueckfrage ("Brass", "Brass bitte"): Wahl
#       ohne Frage wie "Spiel: X" (REQ-SPF-10).
# Ohne Markierung ist alles wie D' (REQ-SPF-14, chat_referenz.json).
# Gesucht wird mit suchanfrage(): ohne die Nennung des gewaehlten Spiels (Spec suchanfrage-ohne-name,
# loest A11 der Spec spiel-freitext ab); das Antwortmodell bekommt die Frage unveraendert.
SCHNITTSTELLE = 14           # Version der Funktionen, die openwebui_pipe.py braucht (14: wortschatz, hoerfehler; 13: baue_nachrichten mit sprache; 12: suchanfrage mit Spiel und Woerterbuch, REQ-SON-14; 11: Spiel im Freitext, REQ-SPF-17)
RUECKFRAGE = "Zu welchem Spiel ist die Frage?"
KEIN_REGELHEFT = "Kein Regelheft zu „"   # Anfang unserer Meldung zu einer unbekannten Wahl
_WAHL = re.compile(r"^\s*(?:spiel\s*:|wechsel\s+zu\s)\s*(?P<rest>.*)\Z", re.I | re.S)
_ANTWORT = re.compile(r"^\s*(?:f(?:ü|ue|u)r\s|bei\s|spiel\s|das\s+spiel\s+hei(?:ß|ss|s)t\s)\s*(?P<rest>.*)\Z",
                      re.I | re.S)
_HINTEN = ("bitte", "danke")
_VORSCHLAG_EXTRA_WOERTER = 3   # "Azul natuerlich", "Wechsle zu Azul": Name plus hoechstens 3 Woerter
_WORT = re.compile(r"[^\W_]+")  # Wort im Freitext: Buchstaben und Ziffern (Bindestrich, Apostroph trennen)


def chat_norm(s):
    """Normalisierung fuer die exakte Chat-Suche: wie normalisiere, dazu ä->ae ... und
    Akzente weg -- "Flügelschlag", "Fluegelschlag", "FLÜGEL-SCHLAG" sind gleich."""
    s = normalisiere(s)
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        s = s.replace(alt, neu)
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))


class ChatWoerterbuch(dict):
    """{chat_norm(Schreibweise): {Name}} wie bisher (exakte Suche per Dict), dazu die markierten
    Spiele (REQ-SPF-1) und die Laenge der laengsten Schreibweise (Abbruch der Wortfolgen)."""
    markiert = frozenset()
    maxkey = 0                 # laengste Schreibweise aller Spiele (exakte Wortfolgen, REQ-SPF-18)


def chat_woerterbuch(katalog, markiert=None):
    """{chat_norm(Schreibweise): {Name}} -- exakte Suche per Dict. markiert: Namen der Spiele mit
    "im_freitext": true (None/leer: keines, wie D')."""
    wb = ChatWoerterbuch()
    for kanon, formen in katalog.items():
        for f in formen:
            wb.setdefault(chat_norm(f), set()).add(kanon)
    wb.markiert = frozenset(n for n in (markiert or ()) if n in katalog)
    if wb.markiert:
        wb.maxkey = max(len(k) for k in wb)
    return wb


def chat_nennungen(text, wb):
    """(genannt, voll): Spiele, die text nennt (REQ-SPF-4, -7, -18), und die, die die GANZE
    Wortfolge des Textes nennt (Namensnachricht). Ohne Markierung immer (set(), set()).

    Nur exakt (E7): eine Wortfolge (Woerter ohne Trenner aneinander, chat_norm) ist eine Schreibweise
    eines markierten Spiels. Tippfehler, Beugungen und aehnliche Titel nennen nichts.
    Laengster Titel (E5, REQ-SPF-18): Liegt eine exakte Wortfolge ganz in einer laengeren exakten
    Schreibweise eines Spiels im Index (markiert oder nicht), faellt sie fuer jedes Spiel weg, dem
    die laengere nicht gehoert (A28) -- "Brass" in "Brass: Lancashire". Gemeinsame Schreibweise
    (E6): Getroffen wird eine Schreibweise; gehoert sie einem markierten Spiel, zaehlen ALLE ihre
    verbliebenen Besitzer, auch nicht markierte (mehrdeutig -> Rueckfrage). Eine Schreibweise nur
    nicht markierter Spiele nennt nichts.
    Laufzeit (REQ-SPF-16): je Startwort nur Wortfolgen bis zur Laenge der laengsten Schreibweise,
    jede ein Dict-Zugriff."""
    ws, treffer = _nennstellen(text, wb)
    genannt, voll = set(), set()
    for i, j, bleiben in treffer:
        genannt |= bleiben
        if i == 0 and j == len(ws) - 1:
            voll |= bleiben
    return genannt, voll


def _nennstellen(text, wb):
    """([(anfang, ende, chat_norm)] je Wort, [(i, j, Besitzer)] je Nennung) -- die Regel von chat_nennungen
    (REQ-SPF-4, -7, -18) mit den Textstellen; i..j sind Wortnummern. Ohne Markierung ([], [])."""
    if not getattr(wb, "markiert", None):
        return [], []
    ws = [(m.start(), m.end(), chat_norm(m.group())) for m in _WORT.finditer(text or "")]
    ws = [w for w in ws if w[2]]
    n = len(ws)
    spannen = []                               # (i, j, Besitzer) jeder exakten Schreibweise im Index
    for i in range(n):
        w = ""
        for j in range(i, n):
            w += ws[j][2]
            if len(w) > wb.maxkey:
                break
            namen = wb.get(w)
            if namen:
                spannen.append((i, j, namen))
    treffer = []
    for i, j, namen in spannen:
        if not namen & wb.markiert:            # nur nicht markierte Besitzer: nennt nichts (Opt-in)
            continue
        # REQ-SPF-18 je Besitzer: weg, wenn eine laengere exakte Wortfolge eines anderen Spiels sie ganz enthaelt
        bleiben = {name for name in namen
                   if not any(a <= i and j <= b and (a, b) != (i, j) and name not in andere
                              for a, b, andere in spannen)}
        if bleiben & wb.markiert:              # E6: dann zaehlen alle verbliebenen Besitzer
            treffer.append((i, j, bleiben))
    return ws, treffer


def _ohne_hoeflichkeit(text):
    woerter = (text or "").split()
    while len(woerter) > 1 and chat_norm(woerter[-1]) in _HINTEN:
        woerter = woerter[:-1]
    return " ".join(woerter)



def explizite_wahl(text, wb):
    """None, wenn keine Wahl -- sonst (Namen, Frage, genannt).

    Namen: sortierte Treffer (leer = unbekannt, >1 = mehrdeutig); Frage: Text nach dem
    Doppelpunkt hinter dem Namen ("" ohne); genannt: der Name, wie er geschrieben war.
    Der Name endet am Nachrichtenende oder an einem Doppelpunkt; probiert wird vom
    laengsten Kandidaten her ("Spiel: 7 Wonders: Duel: wer?" -> "7 Wonders: Duel").
    "bitte"/"danke" hinter dem Namen zaehlen nicht mit, auch vor dem Doppelpunkt
    ("Spiel: FCM bitte: wer beginnt?").
    """
    m = _WAHL.match(text or "")
    if not m:
        return None
    rest = m.group("rest")
    schnitte = [len(rest)] + [i for i in range(len(rest) - 1, -1, -1) if rest[i] == ":"]
    for pos in schnitte:
        kandidat = _ohne_hoeflichkeit(rest[:pos])
        folge = chat_norm(kandidat)
        if folge and folge in wb:
            return sorted(wb[folge]), rest[pos + 1:].strip(), kandidat.strip()
    genannt = rest.split(":", 1)[0].strip()
    return [], (rest.split(":", 1)[1].strip() if ":" in rest else ""), _ohne_hoeflichkeit(genannt)


def namens_nachricht(text, wb):
    """Namen, wenn der Text NUR ein Spielname ist (ggf. "bitte"/"danke"), sonst None."""
    folge = chat_norm(_ohne_hoeflichkeit(text))
    return sorted(wb[folge]) if folge in wb else None


def antwort_namen(text, wb):
    """Namen fuer eine Antwort auf unsere Rueckfrage in einer der Formen (a) -- sonst None."""
    namen = namens_nachricht(text, wb)
    if namen:
        return namen
    m = _ANTWORT.match(text or "")
    return namens_nachricht(m.group("rest"), wb) if m else None


def chat_vorschlaege(text, wb):
    """Spielnamen, die mit text vermutlich gemeint sind -- nie eine Wahl, nur ein Vorschlag.

    1. unscharf wie ordne_spiel (mit dessen Mehrspiel-Vorschlagslogik): "Azull", "Fod Chain";
    2. ein Name/Alias steht als ganze Woerter im Text, hoechstens _VORSCHLAG_EXTRA_WOERTER
       Woerter mehr und kein Fragezeichen: "Azul natuerlich", "Wechsle zu Azul";
    3. der Text ist ein Stueck eines Namens/Alias (ab 4 Zeichen): "Food Chain".
    """
    ohne = _ohne_hoeflichkeit(text)
    s = chat_norm(ohne)
    if not s:
        return []
    katalog = {}
    for form, namen in wb.items():
        for n in namen:
            katalog.setdefault(n, []).append(form)
    status, erg = ordne_spiel(s, katalog)
    if status == "treffer":
        return [erg]
    if erg:
        return erg
    woerter = [w for w in (chat_norm(x) for x in ohne.split()) if w]
    gefunden = set()
    if "?" not in ohne:
        for i in range(len(woerter)):
            for j in range(i + 1, len(woerter) + 1):
                if len(woerter) - (j - i) <= _VORSCHLAG_EXTRA_WOERTER:
                    gefunden |= wb.get("".join(woerter[i:j]), set())
    if not gefunden and len(s) >= 4:
        for form, namen in wb.items():
            if s in form:
                gefunden |= namen
    return sorted(gefunden)


def spiel_im_chat(nachrichten, wb):
    """Entscheidung fuer einen Chat ohne regelfrage.spiel. nachrichten: role/content (Text).

    Rueckgabe (art, wert, bis, Frage):
      ("frage", Name oder None, bis, Frage oder None) -- beantworte nachrichten[:bis+1];
          Frage ersetzt den Text der Nachricht bis (bei "Spiel: X: <Frage>"); Name auch aus
          einer Nennung eines markierten Spiels im Freitext (REQ-SPF-6, -9)
      ("gewechselt", Name, None, None)     -- nur bestaetigen, keine Suche (auch Namensnachricht
          eines markierten Spiels, REQ-SPF-10)
      ("mehrdeutig", [Namen], None, None)  -- Rueckfrage mit Vorschlaegen (auch zwei markierte
          Spiele im Freitext, REQ-SPF-7)
      ("unbekannt", genannt, None, [Vorschlaege]) -- Wahl(-Versuch) eines Spiels, das es
          so nicht gibt; die Meldung dazu beginnt mit KEIN_REGELHEFT
    """
    def text(i):
        c = nachrichten[i].get("content")
        return c if isinstance(c, str) else ""

    def nach_rueckfrage(i):
        vorher = nachrichten[i - 1] if i > 0 else {}
        c = vorher.get("content") if vorher.get("role") == "assistant" else None
        return isinstance(c, str) and (c.startswith(RUECKFRAGE) or c.startswith(KEIN_REGELHEFT))

    nutzer = [i for i, m in enumerate(nachrichten) if m.get("role") == "user"]
    if not nutzer:
        return "frage", None, None, None

    gelesen = {}

    def freitext(i):
        """Frage-Nachricht i: None ohne Nennung eines markierten Spiels; ("wahl", Namen, "", Text) fuer
        eine Namensnachricht ohne Rueckfrage davor (REQ-SPF-10); sonst ("freitext", Namen)."""
        if i not in gelesen:
            genannt, voll = chat_nennungen(_ohne_hoeflichkeit(text(i)), wb)
            if not genannt:
                gelesen[i] = None
            elif voll == genannt and not nach_rueckfrage(i):
                gelesen[i] = ("wahl", sorted(voll), "", text(i).strip())
            else:
                gelesen[i] = ("freitext", sorted(genannt))
        return gelesen[i]

    def einordnen(i):
        """("wahl", Namen, Frage, genannt) | ("vorschlag", genannt, Vorschlaege) | ("freitext", Namen)
        | None (Frage ohne Nennung)."""
        w = explizite_wahl(text(i), wb)
        if w is not None:
            if not w[0]:
                return "vorschlag", w[2], chat_vorschlaege(w[2], wb)
            return ("wahl",) + w
        if nach_rueckfrage(i):
            namen = antwort_namen(text(i), wb)
            if namen:
                return "wahl", namen, "", text(i).strip()
            vorschlaege = chat_vorschlaege(text(i), wb)
            if vorschlaege:                     # (b)
                return "vorschlag", text(i).strip(), vorschlaege
        return freitext(i)                      # (c) bzw. gewoehnliche Frage, ggf. mit Nennung

    spiel = None
    for i in nutzer[:-1]:
        e = einordnen(i)
        if e and e[0] == "wahl" and len(e[1]) == 1:   # unbekannt/mehrdeutig -> das alte Spiel bleibt
            spiel = e[1][0]
        elif e and e[0] == "freitext" and len(e[1]) == 1:   # Freitext-Wahl gilt wie eine ausdrueckliche (REQ-SPF-8)
            spiel = e[1][0]
    letzte = nutzer[-1]
    e = einordnen(letzte)
    if e is not None and e[0] != "freitext":
        return _wahl_im_chat(e, letzte, nutzer, text, nach_rueckfrage, einordnen, wb)
    if e is not None:
        if len(e[1]) > 1:                       # zwei oder mehr markierte Spiele genannt (REQ-SPF-7)
            return "mehrdeutig", e[1], None, None
        spiel = e[1][0]                         # genau eines: waehlen, diese Nachricht beantworten (REQ-SPF-6, -9)
    return "frage", spiel, letzte, None


def _wahl_im_chat(e, letzte, nutzer, text, nach_rueckfrage, einordnen, wb):
    """spiel_im_chat fuer eine letzte Nachricht, die eine Wahl (oder ein Wahl-Versuch) ist."""
    if e[0] == "vorschlag":
        return "unbekannt", e[1], None, e[2]
    _, namen, frage, _ = e
    if len(namen) > 1:
        return "mehrdeutig", namen, None, None
    if frage:
        return "frage", namen[0], letzte, frage
    # Wahl ohne eigene Frage: war sie die Antwort auf unsere Rueckfrage, gilt die Frage
    # vor der ERSTEN Rueckfrage der Kette -- Antworten auf Rueckfragen sind nie die Frage.
    j = letzte
    while nach_rueckfrage(j):
        davor = [i for i in nutzer if i < j - 1]
        if not davor:
            break
        k = davor[-1]
        ek = einordnen(k)
        if ek is None and not nach_rueckfrage(k) and namens_nachricht(text(k), wb) is not None:
            ek = ("name",)                      # reine Namensnachricht ohne Rueckfrage: keine Frage
        if ek is None or ek[0] == "freitext":   # Frage, auch mit Nennungen (REQ-SPF-7: Rueckfrage, dann (d))
            return "frage", namen[0], k, None
        if ek[0] == "wahl" and ek[2]:           # "Spiel: X: <Frage>" -> diese Frage
            return "frage", namen[0], k, ek[2]
        j = k                                   # Antwort/Wahl-Versuch: weiter zurueck
    return "gewechselt", namen[0], None, None


def chat_wechsel(nachrichten, wb, ergebnis):
    """Name des vorher gewaehlten Spiels, wenn ergebnis (von spiel_im_chat fuer nachrichten) ein Wechsel
    aus dem Freitext ist -- die Pipe sagt ihn dann an (REQ-SPF-9) --, sonst None.

    Ein Wechsel ist: beantwortet wird die letzte Nachricht selbst, ohne ausdrueckliche Frage, in einem
    anderen Spiel als dem, das der Verlauf davor gewaehlt hatte. Das vorher gewaehlte Spiel ergibt
    spiel_im_chat fuer denselben Verlauf mit einer leeren letzten Nachricht (keine Wahl, keine Nennung).
    Nur gerechnet, wenn die letzte Nachricht das Spiel nennt -- sonst kein zweiter Durchlauf."""
    art, neu, bis, frage = ergebnis
    nutzer = [i for i, m in enumerate(nachrichten) if m.get("role") == "user"]
    if art != "frage" or neu is None or frage is not None or not nutzer or bis != nutzer[-1]:
        return None
    c = nachrichten[bis].get("content")
    if neu not in chat_nennungen(_ohne_hoeflichkeit(c if isinstance(c, str) else ""), wb)[0]:
        return None
    vorher = spiel_im_chat(list(nachrichten[:bis]) + [{"role": "user", "content": ""}], wb)[1]
    return vorher if vorher is not None and vorher != neu else None


def katalog_aus_index(spiele):
    """({Name: [Schreibweisen]}, {Name: spiel_id}) aus rag.spiele_im_index.

    Name, Aliase aus spiel.json und die spiel_id selbst zaehlen als Schreibweise.
    Zwei Spiele mit gleichem Namen waeren nicht unterscheidbar -> Fehler.
    """
    katalog, ids = {}, {}
    for s in spiele:
        if s["name"] in katalog:
            raise ValueError(f"Zwei Spiele im Index heissen {s['name']!r} ({ids[s['name']]}, {s['spiel_id']}) "
                             "-- Namen in spiel.json eindeutig machen.")
        formen = [s["name"], s["spiel_id"]] + list(s.get("aliase") or [])
        katalog[s["name"]] = sorted({normalisiere(f) for f in formen if normalisiere(f)})
        ids[s["name"]] = s["spiel_id"]
    return katalog, ids


def loese_spiel(anfrage, data_dir=None):
    """spiel_id zu einer Angabe auf der Kommandozeile: spiel_id ODER Name/Alias.

    Dieselbe Zuordnung wie die Pipe, damit --spiel ueberall dasselbe bedeutet.
    """
    ids = liste_spiele(data_dir)
    if anfrage in ids:
        return anfrage
    katalog, zu_id = katalog_aus_index([lies_spiel(s, data_dir) for s in ids])
    status, ergebnis = ordne_spiel(anfrage, katalog)
    if status == "treffer":
        return zu_id[ergebnis]
    vorschlag = f" Meintest du {' oder '.join(ergebnis[:3])}?" if ergebnis else ""
    raise KonfigFehler(f"Kein Spiel {anfrage!r} unter {data_dir or DATA_DIR}.{vorschlag} "
                       f"Vorhanden: {', '.join(ids) or '-'}")


# ---------- PDF -> Chunks (seitenbewusst, damit Zitate eine Seite haben) ----------
def baue_knowledge_chunks(rohchunks, drop):
    pruefe_typ_feld(rohchunks, drop)
    chunks = []
    for c in rohchunks:
        if c.get("typ") in drop:   # z.B. DROP_TYPES="flavor,meta"
            continue
        seite = chunk_seite(c)
        for stueck in zerteile(c["text"]):
            chunks.append({"doc": "knowledge", "seite": seite, "text": stueck})
    return chunks


def load_chunks():
    pruefe_chunk_konfiguration()
    # DROP_TYPES unbedingt validieren, auch auf dem PDF-Weg: die Variable wurde
    # bisher immer gelesen, wirkte aber nur bei SOURCE=knowledge.
    drop = lies_drop_types()
    # Verbalisierte Wissensbasis (Docling -> Qwen) statt roher pypdf-Extraktion?
    if os.environ.get("SOURCE") == "knowledge":
        with open(os.environ.get("KNOWLEDGE_JSONL") or os.path.join(os.path.dirname(__file__), "knowledge.jsonl")) as kf:
            rohchunks = [json.loads(line) for line in kf if line.strip()]
        return baue_knowledge_chunks(rohchunks, drop)
    from pypdf import PdfReader
    chunks = []
    for path in sorted(glob.glob(os.path.join(PDF_DIR, "*.pdf"))):
        doc = os.path.basename(path)
        for pageno, page in enumerate(PdfReader(path).pages, start=1):
            text = re.sub(r"\s+", " ", page.extract_text() or "").strip()
            if not text:
                continue
            for stueck in zerteile(text):
                chunks.append({"doc": doc, "seite": pageno, "text": stueck})
    return chunks


# ---------- Embeddings via Ollama ----------
def embed(texts):
    r = requests.post(f"{OLLAMA}/api/embed", json={"model": EMBED_MODEL, "input": texts}, timeout=300)
    r.raise_for_status()
    embs = np.array(r.json()["embeddings"], dtype=np.float32)
    # Liefert Ollama weniger (oder keine) Vektoren als Texte, liefe das sonst erst
    # spaeter als unverstaendlicher matmul-Fehler auf.
    if len(texts) and (embs.ndim != 2 or len(embs) != len(texts)):
        raise RuntimeError(f"Ollama ({EMBED_MODEL}) lieferte Embeddings der Form {embs.shape} "
                           f"fuer {len(texts)} Texte.")
    return embs


def l2norm(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def build_index():
    chunks = load_chunks()
    embs = l2norm(embed([c["text"] for c in chunks]))
    return chunks, embs


# ---------- Persistenter Index (SQLite) ----------
# Eine Datei data/index.sqlite fuer alle Spiele. Vektoren liegen als float32-BLOB
# (little endian) in einer normalen Tabelle, gesucht wird mit numpy; BM25 kommt
# aus FTS5. sqlite-vec wird bewusst NICHT benutzt, obwohl es auf der Zielmaschine
# laedt (Wheel 0.1.9 fuer py3.14/manylinux, enable_load_extension vorhanden):
#   1. Gleichstaende: bei identischen Vektoren liefert vec0 die umgekehrte
#      rowid-Reihenfolge wie np.argsort (gemessen: [6,4,3,1] statt [1,3,4,6]).
#      Duplikat-Chunks sind real (Ueberlappung, wiederholte Vision-Zeilen), und
#      an der top_k-Grenze aendert das die MENGE, nicht nur die Reihenfolge --
#      der Default-Pfad waere fuer FCM nicht mehr zahlengleich.
#   2. Gesucht wird immer innerhalb EINES Spiels (Filter vor dem Ranking). Das
#      sind hunderte bis wenige tausend Vektoren; vec0 ist in 0.1.x ohnehin
#      Brute-Force. Gemessen bei 47k x 1024, 250 Spielen, k=4, 200 Fragen:
#      pro Spiel numpy typisch 0,07 ms (max 0,12), sqlite-vec 0,29 ms (max 0,37).
#   3. Die Pipe laeuft im Open-WebUI-Container: numpy ist dort vorhanden,
#      sqlite-vec waere eine weitere Abhaengigkeit samt load_extension.
# Das BLOB-Format ist genau das, was sqlite-vec als vec_f32 liest -- ein spaeterer
# Wechsel (etwa auf ANN) ist eine Abfrage-Aenderung, kein Neu-Embedden.
INDEX_PATH   = os.environ.get("INDEX_PATH", os.path.join(DATA_DIR, "index.sqlite"))
EMBED_BATCH  = int(os.environ.get("EMBED_BATCH", 64))  # Texte pro /api/embed-Aufruf beim Indexbau
# Hochzaehlen, wenn sich zerteile() oder das Chunk-Format aendert: dann ist jeder
# gespeicherte Stand ungueltig, auch bei gleicher Datei und gleichen Stellschrauben.
INDEX_SCHEMA = 1

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS spiele (
    spiel_id   TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    aliase     TEXT NOT NULL,          -- JSON-Liste
    sprache    TEXT,
    quelle_pdf TEXT
);
-- Ein Stand je Spiel UND Konfiguration: ein eval-Lauf mit CHUNK_SIZE=800 ueberschreibt
-- nicht den 400er-Stand, den die Pipe benutzt.
CREATE TABLE IF NOT EXISTS staende (
    spiel_id    TEXT NOT NULL,
    konfig      TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    chunks      INTEGER NOT NULL,
    dim         INTEGER NOT NULL,
    PRIMARY KEY (spiel_id, konfig)
);
CREATE TABLE IF NOT EXISTS chunks (
    id       INTEGER PRIMARY KEY,
    spiel_id TEXT NOT NULL,
    konfig   TEXT NOT NULL,
    pos      INTEGER NOT NULL,         -- Reihenfolge wie beim In-Memory-Weg
    seite    TEXT NOT NULL,            -- JSON, damit der Wert unveraendert zurueckkommt
    typ      TEXT,
    text     TEXT NOT NULL,
    emb      BLOB NOT NULL,
    UNIQUE (spiel_id, konfig, pos)
);
"""
# rowid = chunks.id. Die Spalte tag traegt ein Token je (Spiel, Konfiguration): der
# Spielfilter steht damit IM MATCH-Ausdruck und FTS5 schneidet Posting-Listen. Die
# erste Fassung filterte mit rowid IN (json_each(...)) -- gemessen wuchs das mit
# (passende Zeilen gesamt) x (Chunks des Spiels): 100 Spiele x 181 Chunks 235 ms,
# 5 x 1000 schon 407 ms pro Frage; bei 47k Zeilen und einem 2000er-Heft Sekunden.
_FTS_SQL = ("CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5("
            "text, tag, tokenize='unicode61 remove_diacritics 2')")
# Mehr-Buecher-Bestand (REQ-MB-2/-3): NEUE Spalten statt eines neuen Schemas. Ein Index vom Stand
# davor bleibt gueltig (INDEX_SCHEMA und Konfig-String unveraendert, nichts wird neu eingebettet);
# bei Altbestaenden bleiben die Spalten NULL. seite bleibt JSON (gedruckte Seite oder null).
# herkunft (Spec ergaenzungsdatei, REQ-ERG-4/-6) nach demselben Muster: NULL = Wissensbasis (auch jede
# Zeile eines Index vom Stand davor), HERKUNFT_ERGAENZUNG = Haeppchen aus der Ergaenzungsdatei.
_NEUE_SPALTEN = {
    "chunks": (("buch_id", "TEXT"), ("fassung", "TEXT"), ("sprache", "TEXT"), ("abschnittspfad", "TEXT"),
               ("inhaltsart", "TEXT"), ("seite_pdf", "INTEGER"), ("seiten", "TEXT"), ("buch_pos", "INTEGER"),
               ("herkunft", "TEXT"), ("gegliedert", "INTEGER")),
    "spiele": (("buecher", "TEXT"), ("fassungsregeln", "TEXT"), ("im_freitext", "INTEGER")),
}
# gegliedert: 1 = Stueck aus einem Eintrag mit Feld "abschnitte" (gliederung.py), abschnittspfad gesetzt.
# im_freitext (Spec spiel-freitext, REQ-SPF-1/-2): 1 = Spiel zaehlt im Chat auch im Freitext. Nach demselben
# Muster: NULL (Index vom Stand davor, read-only nicht migrierbar) und 0 heissen "nicht markiert" (REQ-SPF-3).
# Ein Stand je Buch: Ersetzen/Hinzufuegen bettet nur das betroffene Buch ein (REQ-MB-8/-9).
_BUCH_STAENDE_SQL = """
CREATE TABLE IF NOT EXISTS buch_staende (
    spiel_id    TEXT NOT NULL,
    buch_id     TEXT NOT NULL,
    konfig      TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    deklaration TEXT NOT NULL,
    chunks      INTEGER NOT NULL,
    dim         INTEGER NOT NULL,
    PRIMARY KEY (spiel_id, buch_id, konfig)
);
"""


def _migriere_schema(con):
    """Fehlende Spalten/Tabellen ergaenzen -- Altwerte bleiben NULL, keine Zeile wird umgeschrieben."""
    for tabelle, spalten in _NEUE_SPALTEN.items():
        da = {r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")}
        for name, typ in spalten:
            if name not in da:
                con.execute(f"ALTER TABLE {tabelle} ADD COLUMN {name} {typ}")
    con.executescript(_BUCH_STAENDE_SQL)


def fts_tag(spiel_id, konfig):
    """Ein FTS-Token je (Spiel, Konfiguration) -- nur Buchstaben/Ziffern, damit der
    Tokenizer es nicht zerlegt."""
    import hashlib
    return "t" + hashlib.sha1(f"{spiel_id}\0{konfig}".encode()).hexdigest()[:24]


def index_konfig(embed_model=None, size=None, overlap=None):
    """Alles, was die gespeicherten Vektoren bestimmt -- ausser der Datei selbst.

    DROP_TYPES gehoert NICHT dazu: der Index enthaelt alle Chunks, gefiltert wird
    beim Laden. Ein anderer Typ-Filter braucht also kein neues Embedding.
    """
    size, overlap = pruefe_chunk_konfiguration(size, overlap)
    return json.dumps({"schema": INDEX_SCHEMA, "embed_model": embed_model or EMBED_MODEL,
                       "chunk_size": size, "chunk_overlap": overlap}, sort_keys=True)


def fingerprint(pfad, konfig):
    """Datei-Hash + Konfiguration. mtime taugt nicht (cp -p, Restore)."""
    import hashlib
    h, gegliedert = hashlib.sha256(), False
    with open(pfad, "rb") as f:
        for zeile in f:
            h.update(zeile)
            gegliedert = gegliedert or b'"abschnitte": [' in zeile
    h.update(b"\0" + konfig.encode())
    if gegliedert:
        # Nur gegliederte Dateien bekommen einen anderen Stand: Code ohne Gliederung und dieser halten den Index
        # des jeweils anderen dann nicht fuer aktuell. Zahl erhoehen, wenn sich gliederung_stuecke() aendert.
        h.update(b"\0gliederung 1")
    return h.hexdigest()


def fts5_verfuegbar(con):
    try:
        con.execute("CREATE VIRTUAL TABLE temp._fts_probe USING fts5(x)")
        con.execute("DROP TABLE temp._fts_probe")
        return True
    except sqlite3.OperationalError:
        return False


def oeffne_index(pfad=None, schreibend=False):
    """Verbindung zum Index. Lesend mit mode=ro: die Pipe hat den Index read-only gemountet."""
    pfad = pfad or INDEX_PATH
    if schreibend:
        os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
        con = sqlite3.connect(pruefe_schreibziel(pfad), timeout=30)
        con.executescript(_SCHEMA_SQL)
        _migriere_schema(con)
        if fts5_verfuegbar(con):
            con.execute(_FTS_SQL)
        con.commit()
        return con
    if not os.path.exists(pfad):
        raise KonfigFehler(f"Index {pfad} fehlt -- zuerst `python rag.py index --alle` laufen lassen.")
    with open(pfad, "rb") as f:
        kopf = f.read(20)
    # Byte 18/19 des SQLite-Kopfs = 2: WAL-Modus. Lesen braucht dann -shm/-wal neben der
    # Datei -- auf dem read-only-Mount der Pipe scheitert das, und zwar nicht sofort.
    if len(kopf) == 20 and kopf[18] == 2 and kopf[19] == 2:
        raise KonfigFehler(f"Index {pfad} ist im WAL-Modus; read-only (Pipe-Mount) geht das nicht. "
                           f"Auf dem Host: sqlite3 {pfad} 'PRAGMA journal_mode=DELETE'")
    # Pfad fuer die URI maskieren: "?", "#", "%" oder Leerzeichen im Pfad wuerden sonst als
    # URI-Syntax gelesen (Query, Fragment, Escape) und eine andere Datei oeffnen oder scheitern.
    import pathlib
    con = sqlite3.connect(pathlib.Path(os.path.abspath(pfad)).as_uri() + "?mode=ro", uri=True, timeout=30)
    try:
        con.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.OperationalError as e:
        con.close()
        # Heisses Journal: ein Schreiblauf wurde abgebrochen. Read-only (Pipe-Mount) kann
        # SQLite es nicht zurueckrollen und meldet nur "attempt to write a readonly database".
        if "readonly" in str(e) and os.path.exists(pfad + "-journal"):
            raise KonfigFehler(
                f"Neben dem Index liegt ein unvollstaendiges Journal ({pfad}-journal): ein Lauf von "
                "`rag.py index` wurde abgebrochen. Read-only laesst sich das nicht aufraeumen -- auf dem "
                "Host `python rag.py index --alle` laufen lassen (rollt es zurueck), dann erneut fragen.") from e
        raise
    return con


def _hat_fts(con):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name='chunks_fts'").fetchone() is not None


def _hat_spalte(con, tabelle, spalte):
    return any(r[1] == spalte for r in con.execute(f"PRAGMA table_info({tabelle})"))


def indexiere_stuecke(rohchunks, size=None, overlap=None):
    """[(seite, typ, stueck)] in genau der Reihenfolge von baue_knowledge_chunks.

    Anders als dort ohne DROP_TYPES: der Index nimmt alle Typen auf.
    """
    return [s[:3] for s in stuecke_mit_pfad(rohchunks, size, overlap)]


def stuecke_mit_pfad(rohchunks, size=None, overlap=None):
    """Wie indexiere_stuecke, dazu der Abschnittspfad: [(seite, typ, stueck, pfad)]. pfad ist None ausser bei
    gegliederten Eintraegen (Feld "abschnitte"); deren Stuecke beginnen mit dem Pfad."""
    out = []
    for c in rohchunks:
        seite = chunk_seite(c)
        if c.get("abschnitte"):
            out += [(seite, c.get("typ"), titelvorsatz(p) + t, p) for p, t in gliederung_stuecke(c)]
            continue
        for stueck in zerteile(c["text"], size, overlap):
            out.append((seite, c.get("typ"), stueck, None))
    return out


def embed_gebatcht(texte, batch=None):
    batch = batch or EMBED_BATCH
    teile = [embed(texte[i:i + batch]) for i in range(0, len(texte), batch)]
    return np.concatenate(teile) if teile else np.zeros((0, 0), dtype=np.float32)


_SPIELE_EINFUEGEN = ("INSERT OR REPLACE INTO spiele (spiel_id, name, aliase, sprache, quelle_pdf, buecher, "
                     "fassungsregeln, im_freitext) VALUES (?,?,?,?,?,?,?,?)")


def pruefe_im_freitext(meta, pfad):
    """Markierung "im_freitext" aus spiel.json (REQ-SPF-1): true markiert, false oder ein fehlendes Feld
    nicht; jeder andere Wert ist ein Fehler -- ein "ja" soll nicht je nach Lesart markieren oder nicht (A1).
    Geprueft nur in `rag.py index`, nicht in lies_spiel: Ingest und einlesen.py brauchen das Feld nicht."""
    wert = meta.get("im_freitext", False)
    if type(wert) is not bool:
        raise KonfigFehler(f"{pfad}: Feld 'im_freitext' muss true oder false sein, nicht "
                           f"{json.dumps(wert, ensure_ascii=False)} -- true: der Name des Spiels zaehlt im Chat "
                           "auch im Freitext.")
    return wert


def freitext_zeile(meta):
    """Ausgabezeile von `rag.py index` fuer ein markiertes Spiel: alle Schreibweisen, die im Chat wirken
    (REQ-SPF-2, A3) -- hier sieht der Betreiber einen Alias, der ein gewoehnliches Wort ist."""
    formen = []
    for f in [meta["name"]] + list(meta.get("aliase") or []) + [meta["spiel_id"]]:
        if f not in formen:
            formen.append(f)
    return "    im Freitext: " + ", ".join(formen)


STUECK_ZIEL, STUECK_MAX = 400, 600     # Zeichen je gegliedertem Stueck; ein Satz wird nie zerschnitten


def _saetze(zeile):
    """Lange Zeile an Satzenden in Teile um STUECK_ZIEL Zeichen; kurze bleiben ganz."""
    if len(zeile) <= STUECK_MAX:
        return [zeile]
    aus, akt = [], ""
    for satz in re.split(r"(?<=[.!?:])\s+", zeile):
        if akt and len(akt) + len(satz) > STUECK_ZIEL:
            aus.append(akt)
            akt = ""
        akt = (akt + " " + satz).strip()
    return aus + ([akt] if akt else [])


def gliederung_stuecke(c):
    """[(pfad, text)] eines Eintrags mit Feld "abschnitte" (gliederung.py): geschnitten an Ueberschriften,
    Zeilen- und Satzenden statt nach Zeichen. Die Ueberschrift selbst steht im Pfad, nicht im Text.

    Passt eine Marke nicht mehr zum Text (von Hand geaendert), wird abgebrochen: sonst hinge ein Absatz still
    unter der falschen Ueberschrift."""
    import gliederung
    zeilen, marken = c["text"].split("\n"), {}
    for zeile, pfad, kopf in c["abschnitte"]:
        if zeile >= len(zeilen) or (kopf and gliederung.norm(zeilen[zeile]) != gliederung.norm(pfad[-1])):
            raise KonfigFehler(f"Eintrag {c.get('id', '?')!r} (Seite {c.get('seite')}): Feld 'abschnitte' passt nicht "
                               f"mehr zum Text (Zeile {zeile}, erwartet {pfad[-1:]}). Nach einer Aenderung am Text "
                               "gliederung.py fuer dieses Heft neu laufen lassen.")
        marken[zeile] = ([titelnorm(t) for t in pfad], kopf)
    out, akt, pfad = [], [], []

    def ab():
        if akt:
            out.append((pfad, "\n".join(akt)))
            akt.clear()

    for i, zeile in enumerate(zeilen):
        if i in marken:
            ab()
            pfad, kopf = marken[i]
            if kopf:
                continue
        for teil in _saetze(zeile.strip()):
            if not teil:
                continue
            if akt and sum(map(len, akt)) + len(teil) > STUECK_ZIEL:
                ab()
            akt.append(teil)
    ab()
    return out


def aktualisiere_spiel(con, spiel_id, data_dir=None, meldungen=None):
    """Stand eines Spiels fuer die aktuelle Konfiguration herstellen.

    Neu eingebettet wird nur, wenn sich der Fingerprint geaendert hat. Die
    Metadaten aus spiel.json (Name, Aliase) werden immer uebernommen -- das
    kostet nichts und macht einen neuen Alias ohne Neu-Embedding wirksam.
    Rueckgabe: ("aktuell" | "neu", Anzahl Chunks). meldungen (Liste): je Buch
    eines Mehr-Buecher-Bestands eine Zeile mit buch_id und Haeppchenzahl (REQ-MB-14); bei einem
    Altbestand mit Ergaenzung eine Zeile mit deren Haeppchenzahl (REQ-ERG-4).
    """
    meta = lies_spiel(spiel_id, data_dir)
    if pruefe_im_freitext(meta, os.path.join(spiel_verzeichnis(spiel_id, data_dir), "spiel.json")) \
            and meldungen is not None:
        meldungen.append(freitext_zeile(meta))
    if ist_mehrbuch(meta):
        erg_pfad = ergaenzung_pfad(spiel_id, data_dir)
        if os.path.lexists(erg_pfad):
            # Uebergang vom Altbestand (REQ-ERGMB-4): sagen, wohin die Eintraege gehoeren -- zugeordnet wird
            # nichts, auch nicht bei genau einem Buch (welches Buch, welche Seitenzaehlung, weiss nur der Betreiber)
            ziele = [os.path.join(spiel_verzeichnis(spiel_id, data_dir), "buecher", str(b.get("buch_id")),
                                  ERGAENZUNG_DATEI) for b in meta["buecher"] if isinstance(b, dict)]
            raise KonfigFehler(f"{erg_pfad}: Ergaenzungen gelten nur fuer Altbestaende (spiel.json ohne "
                               "'buecher'); dieser Bestand deklariert Buecher. Uebergang: die Eintraege nach "
                               "buecher/<buch_id>/ergaenzung.jsonl des Buchs verschieben, auf das sie sich beziehen "
                               f"({', '.join(ziele)}), in jedem Eintrag das Feld buch_id ergaenzen und seite als "
                               "gedruckte Seite dieses Buchs pruefen. Oder den Bestand als Altbestand fuehren.")
        return _aktualisiere_buecher(con, meta, data_dir, meldungen)
    roh = lies_spiel_chunks(spiel_id, data_dir)
    erg = lies_ergaenzung(spiel_id, data_dir)
    # Ergaenzung mit zerteile() und derselben CHUNK_SIZE/CHUNK_OVERLAP wie die Wissensbasis (REQ-ERG-4)
    erg_stuecke = stuecke_mit_pfad(erg) if erg else []
    if erg and meldungen is not None:
        meldungen.append(f"    ergaenzung: {len(erg_stuecke)} Haeppchen")
    konfig = index_konfig()
    fp = altbestand_fingerprint(spiel_id, data_dir, konfig)
    con.execute(_SPIELE_EINFUEGEN,
                (spiel_id, meta["name"], json.dumps(meta.get("aliase") or [], ensure_ascii=False),
                 meta.get("sprache"), meta.get("quelle_pdf"), None, None, 1 if meta.get("im_freitext") else 0))
    alt = con.execute("SELECT fingerprint, chunks FROM staende WHERE spiel_id=? AND konfig=?",
                      (spiel_id, konfig)).fetchone()
    if alt and alt[0] == fp:
        con.commit()
        return "aktuell", alt[1]
    stuecke = stuecke_mit_pfad(roh)
    if not stuecke:
        raise KonfigFehler(f"{spiel_id}: knowledge.jsonl ergibt keinen einzigen Chunk.")
    n_wissen = len(stuecke)
    stuecke += erg_stuecke                     # hinter der Wissensbasis, in Dateifolge (REQ-ERG-4)
    # Erst einbetten, dann schreiben: bricht Ollama ab, bleibt der alte Stand stehen.
    embs = l2norm(embed_gebatcht([s[2] for s in stuecke])).astype("<f4")
    if len(embs) != len(stuecke):
        raise RuntimeError(f"{spiel_id}: {len(stuecke)} Texte, aber {len(embs)} Embeddings.")
    fts = _hat_fts(con)
    with con:
        if fts:
            con.execute("DELETE FROM chunks_fts WHERE rowid IN "
                        "(SELECT id FROM chunks WHERE spiel_id=? AND konfig=?)", (spiel_id, konfig))
        con.execute("DELETE FROM chunks WHERE spiel_id=? AND konfig=?", (spiel_id, konfig))
        con.execute("DELETE FROM buch_staende WHERE spiel_id=? AND konfig=?", (spiel_id, konfig))
        for pos, ((seite, typ, text, pfad), e) in enumerate(zip(stuecke, embs)):
            cur = con.execute("INSERT INTO chunks (spiel_id, konfig, pos, seite, typ, text, emb, abschnittspfad, "
                              "gegliedert) VALUES (?,?,?,?,?,?,?,?,?)",
                              (spiel_id, konfig, pos, json.dumps(seite), typ, text, e.tobytes(),
                               None if pfad is None else json.dumps(pfad, ensure_ascii=False),
                               None if pfad is None else 1))
            if fts:
                con.execute("INSERT INTO chunks_fts (rowid, text, tag) VALUES (?,?,?)",
                            (cur.lastrowid, text, fts_tag(spiel_id, konfig)))
        # Herkunft steht in der Zeile, nicht in der Datei zur Abfragezeit (REQ-ERG-4)
        con.execute("UPDATE chunks SET herkunft=? WHERE spiel_id=? AND konfig=? AND pos>=?",
                    (HERKUNFT_ERGAENZUNG, spiel_id, konfig, n_wissen))
        con.execute("INSERT OR REPLACE INTO staende VALUES (?,?,?,?,?)",
                    (spiel_id, konfig, fp, len(stuecke), int(embs.shape[1])))
    return "neu", len(stuecke)


def buch_stuecke(rohchunks, buch, size=None, overlap=None):
    """Haeppchen eines Buchs: [{seite, seite_pdf, seiten, typ, text, abschnittspfad, inhaltsart}].

    Jeder Eintrag (= ein Abschnitt) wird mit zerteile() geschnitten wie heute; CHUNK_SIZE gilt fuer den
    Abschnittstext OHNE Vorsatz, der Vorsatz (Abschnittspfad) steht vor jedem Stueck (REQ-MB-14/-15).
    "seitenwechsel" [[Zeichenoffset, gedruckte Seite, physische Seite], ...] ergibt die Seiten, ueber
    die ein Stueck laeuft (REQ-MB-16); ohne die Angabe traegt jedes Stueck die Seite des Eintrags.
    """
    size, overlap = pruefe_chunk_konfiguration(size, overlap)
    out = []
    for c in rohchunks:
        if c.get("abschnitte"):                 # gegliederter Eintrag: eine Seite, viele Pfade
            s = chunk_seite(c)
            out += [{"seite": s, "seite_pdf": c.get("seite_pdf"), "seiten": [] if s is None else [s],
                     "typ": c.get("typ"), "text": titelvorsatz(p) + t, "abschnittspfad": p,
                     "inhaltsart": inhaltsart_fuer(buch, p), "gegliedert": 1} for p, t in gliederung_stuecke(c)]
            continue
        pfad = list(c.get("abschnittspfad") or [])
        vorsatz = titelvorsatz(pfad)
        art = inhaltsart_fuer(buch, pfad)
        seite = chunk_seite(c)
        wechsel = c.get("seitenwechsel") or []
        text = c["text"]
        for start, stueck in zip(range(0, len(text), size - overlap), zerteile(text, size, overlap)):
            if wechsel:
                ende = start + len(stueck)
                teil = [w for i, w in enumerate(wechsel)
                        if w[0] < ende and (i + 1 == len(wechsel) or wechsel[i + 1][0] > start)]
                teil = teil or [max((w for w in wechsel if w[0] <= start), key=lambda w: w[0], default=wechsel[0])]
                s, s_pdf = teil[0][1], teil[0][2]
                seiten = list(dict.fromkeys(w[1] for w in teil if w[1] is not None))
            else:
                s, s_pdf = seite, c.get("seite_pdf")
                seiten = [] if seite is None else [seite]
            out.append({"seite": s, "seite_pdf": s_pdf, "seiten": seiten, "typ": c.get("typ"),
                        "text": vorsatz + stueck, "abschnittspfad": pfad, "inhaltsart": art})
    return out


def ohne_gefilterte_typen(roh, b, pfad, spiel_id):
    """REQ-INGB-12/-17: Eintraege, deren typ im typ_filter des Buchs steht, sind keine Kandidaten (die Buchdatei
    bleibt vollstaendig). Ohne typ_filter unveraendert (REQ-MB-30: DROP_TYPES wirkt auf Buecher nicht)."""
    auslassen = b.get("typ_filter")
    if auslassen is None:
        return roh
    if not any("typ" in c for c in roh):
        raise KonfigFehler(f"{pfad}: typ_filter {auslassen} ist deklariert, aber kein Eintrag hat ein Feld 'typ' -- "
                           f"erst classify.py {spiel_id} {b['buch_id']} laufen lassen.")
    return [c for c in roh if c.get("typ") not in auslassen]


def _buch_deklaration(b):
    """Was aus der Buchdeklaration in den Zeilen steht (aendert sich nur das, wird nicht neu eingebettet)."""
    return json.dumps({k: b.get(k) for k in ("fassung", "sprache", "inhaltsart", "inhaltsarten")},
                      sort_keys=True, ensure_ascii=False)


def _aktualisiere_buecher(con, meta, data_dir, meldungen):
    """Mehr-Buecher-Bestand: je Buch eigener Fingerprint; nur geaenderte Buecher werden eingebettet.

    Erst alles pruefen und einbetten, dann in einer Transaktion schreiben -- bricht etwas ab
    (kaputte Deklaration, fremde buch_id, Ollama), bleibt der alte Stand (REQ-MB-10).
    """
    spiel_id = meta["spiel_id"]
    buecher = pruefe_buecher(meta)
    regeln = pruefe_fassungsregeln(meta.get("fassungsregeln"))
    konfig = index_konfig()
    daten = []
    for b in buecher:
        pfad = buch_pfad(spiel_id, b["buch_id"], data_dir)
        if not os.path.exists(pfad):
            raise KonfigFehler(f"{pfad} fehlt -- Buch {b['buch_id']!r} ist deklariert, aber nicht eingelesen.")
        roh = lies_jsonl(pfad)
        if not roh:
            raise KonfigFehler(f"{pfad} ist leer.")
        falsch = [c.get("id", "?") for c in roh if c.get("spiel_id") != spiel_id or c.get("buch_id") != b["buch_id"]]
        if falsch:
            raise KonfigFehler(
                f"{pfad}: {len(falsch)} Eintrag/Eintraege mit fremder oder nicht deklarierter spiel_id/buch_id "
                f"(z.B. id {falsch[0]!r}).")
        roh = ohne_gefilterte_typen(roh, b, pfad, spiel_id)
        # Buch-Ergaenzung: dieselbe Pruefung wie die Ergaenzung eines Altbestands, dazu buch_id/Pfad/Fassung
        # (REQ-ERGMB-1, -2); bei jedem Lauf gelesen, auch wenn das Buch danach "aktuell" ist
        erg = pruefe_ergaenzung(buch_ergaenzung_pfad(spiel_id, b["buch_id"], data_dir), spiel_id, b)
        daten.append((b, roh, buch_fingerprint(spiel_id, b["buch_id"], data_dir, konfig), _buch_deklaration(b),
                      erg or []))
    _pruefe_undeklarierte_ergaenzungen(spiel_id, buecher, data_dir)
    gesamt_fp = bestand_fingerprint(spiel_id, data_dir, konfig)
    anzeige = [{k: b.get(k) for k in ("buch_id", "titel", "fassung", "sprache")} for b in buecher]
    con.execute(_SPIELE_EINFUEGEN,
                (spiel_id, meta["name"], json.dumps(meta.get("aliase") or [], ensure_ascii=False),
                 meta.get("sprache"), meta.get("quelle_pdf"), json.dumps(anzeige, ensure_ascii=False),
                 json.dumps(regeln, ensure_ascii=False), 1 if meta.get("im_freitext") else 0))
    alt = con.execute("SELECT fingerprint, chunks FROM staende WHERE spiel_id=? AND konfig=?",
                      (spiel_id, konfig)).fetchone()
    vorher = {r[0]: r[1:] for r in con.execute(
        "SELECT buch_id, fingerprint, deklaration, chunks, dim FROM buch_staende WHERE spiel_id=? AND konfig=?",
        (spiel_id, konfig))}
    if alt and alt[0] == gesamt_fp:
        con.commit()
        n_erg = _ergaenzungs_haeppchen(con, spiel_id, konfig)
        for b, *_ in daten:
            if meldungen is not None:
                meldungen.append(f"    {b['buch_id']}: aktuell ({vorher.get(b['buch_id'], (0, 0, 0))[2]} Haeppchen)")
                _melde_ergaenzung(meldungen, n_erg.get(b["buch_id"], 0))
        return "aktuell", alt[1]
    neu = {}
    for b, roh, fp, dekl, erg in daten:
        st = vorher.get(b["buch_id"])
        if st and st[0] == fp:
            continue
        stuecke = buch_stuecke(roh, b)
        if not stuecke:
            raise KonfigFehler(f"{spiel_id}/{b['buch_id']}: Buchdatei ergibt keinen einzigen Haeppchentext.")
        # Ergaenzungs-Haeppchen hinter den Buch-Haeppchen desselben Buchs, in Dateifolge (REQ-ERGMB-5)
        stuecke += ergaenzungs_stuecke(erg, b)
        embs = l2norm(embed_gebatcht([s["text"] for s in stuecke])).astype("<f4")
        if len(embs) != len(stuecke):
            raise RuntimeError(f"{spiel_id}/{b['buch_id']}: {len(stuecke)} Texte, aber {len(embs)} Embeddings.")
        neu[b["buch_id"]] = (stuecke, embs)
    fts = _hat_fts(con)
    tag = fts_tag(spiel_id, konfig)
    rang = {b["buch_id"]: i for i, b in enumerate(buecher)}

    def loesche(bedingung, *werte):
        if fts:
            con.execute(f"DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE spiel_id=? AND "
                        f"konfig=? AND {bedingung})", (spiel_id, konfig) + werte)
        con.execute(f"DELETE FROM chunks WHERE spiel_id=? AND konfig=? AND {bedingung}", (spiel_id, konfig) + werte)

    zeilen_meldung = []
    with con:
        loesche("buch_id IS NULL")                                    # Rest eines frueheren Altbestands
        for bid in sorted(set(vorher) - set(rang)):                    # nicht mehr deklarierte Buecher
            loesche("buch_id=?", bid)
            con.execute("DELETE FROM buch_staende WHERE spiel_id=? AND buch_id=? AND konfig=?", (spiel_id, bid, konfig))
        frei = 1 + (con.execute("SELECT max(pos) FROM chunks WHERE spiel_id=? AND konfig=?",
                                (spiel_id, konfig)).fetchone()[0] or 0)
        for b, roh, fp, dekl, _erg in daten:
            bid = b["buch_id"]
            if bid in neu:
                stuecke, embs = neu[bid]
                loesche("buch_id=?", bid)
                for i, (s, e) in enumerate(zip(stuecke, embs)):
                    cur = con.execute(
                        "INSERT INTO chunks (spiel_id, konfig, pos, seite, typ, text, emb, buch_id, fassung, sprache, "
                        "abschnittspfad, inhaltsart, seite_pdf, seiten, buch_pos, herkunft, gegliedert) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (spiel_id, konfig, frei, json.dumps(s["seite"]), s["typ"], s["text"], e.tobytes(), bid,
                         b["fassung"], b["sprache"], json.dumps(s["abschnittspfad"], ensure_ascii=False),
                         s["inhaltsart"], s["seite_pdf"], json.dumps(s["seiten"]), i, s.get("herkunft"),
                         s.get("gegliedert")))
                    frei += 1
                    if fts:
                        con.execute("INSERT INTO chunks_fts (rowid, text, tag) VALUES (?,?,?)",
                                    (cur.lastrowid, s["text"], tag))
                anzahl, dim, status = len(stuecke), int(embs.shape[1]), "neu"
            else:
                _, alte_dekl, anzahl, dim = vorher[bid]
                status = "aktuell"
                if alte_dekl != dekl:                                  # nur Deklaration: Zeilen nachziehen
                    status = "aktualisiert"
                    zeilen = con.execute("SELECT id, abschnittspfad FROM chunks WHERE spiel_id=? AND konfig=? AND "
                                         "buch_id=?", (spiel_id, konfig, bid)).fetchall()
                    con.executemany("UPDATE chunks SET fassung=?, sprache=?, inhaltsart=? WHERE id=?",
                                    [(b["fassung"], b["sprache"], inhaltsart_fuer(b, json.loads(p)), i)
                                     for i, p in zeilen])
            con.execute("INSERT OR REPLACE INTO buch_staende VALUES (?,?,?,?,?,?,?)",
                        (spiel_id, bid, konfig, fp, dekl, anzahl, dim))
            zeilen_meldung.append((bid, f"    {bid}: {status} ({anzahl} Haeppchen)"))
        # Reihenfolge wie bei einem frischen Bau: Buecher in Deklarationsfolge, darin Haeppchenfolge
        folge = sorted(con.execute("SELECT id, buch_id, buch_pos FROM chunks WHERE spiel_id=? AND konfig=?",
                                   (spiel_id, konfig)).fetchall(), key=lambda r: (rang[r[1]], r[2]))
        con.execute("UPDATE chunks SET pos = -1 - pos WHERE spiel_id=? AND konfig=?", (spiel_id, konfig))
        con.executemany("UPDATE chunks SET pos=? WHERE id=?", [(i, r[0]) for i, r in enumerate(folge)])
        dims = {r[0] for r in con.execute("SELECT dim FROM buch_staende WHERE spiel_id=? AND konfig=?",
                                          (spiel_id, konfig))}
        if len(dims) != 1:
            raise KonfigFehler(f"{spiel_id}: Buecher mit verschiedener Embedding-Dimension {sorted(dims)}.")
        con.execute("INSERT OR REPLACE INTO staende VALUES (?,?,?,?,?)",
                    (spiel_id, konfig, gesamt_fp, len(folge), dims.pop()))
        n_erg = _ergaenzungs_haeppchen(con, spiel_id, konfig)
    if meldungen is not None:
        for bid, zeile in zeilen_meldung:
            meldungen.append(zeile)
            _melde_ergaenzung(meldungen, n_erg.get(bid, 0))       # Zahl im Index nach dem Lauf
    return "neu", len(folge)


def ergaenzungs_stuecke(eintraege, buch, size=None, overlap=None):
    """Haeppchen der Buch-Ergaenzung eines Buchs (REQ-ERGMB-5): geschnitten wie Buch-Eintraege (buch_stuecke,
    Titelvorsatz nur mit abschnittspfad), Seite des Eintrags, keine physische Seite, Herkunft "ergaenzung".
    Nur die wirksamen Felder gehen hinein -- weitere Felder (quelle, route, ...) sind ohne Wirkung (E3)."""
    roh = [{"seite": e["seite"], "text": e["text"], "typ": e.get("typ"), "abschnittspfad": e.get("abschnittspfad")}
           for e in eintraege]
    return [dict(s, herkunft=HERKUNFT_ERGAENZUNG) for s in buch_stuecke(roh, buch, size, overlap)]


def _ergaenzungs_haeppchen(con, spiel_id, konfig):
    """{buch_id: Zahl der Ergaenzungs-Haeppchen im Index}."""
    return dict(con.execute("SELECT buch_id, count(*) FROM chunks WHERE spiel_id=? AND konfig=? AND herkunft=? "
                            "GROUP BY buch_id", (spiel_id, konfig, HERKUNFT_ERGAENZUNG)).fetchall())


def _melde_ergaenzung(meldungen, n):
    """Zeile unter der Buchzeile eines Buchs mit Ergaenzung (REQ-ERGMB-5); ohne Ergaenzung keine Zeile."""
    if n:
        meldungen.append(f"      ergaenzung: {n} Haeppchen")


def _pruefe_undeklarierte_ergaenzungen(spiel_id, buecher, data_dir):
    """Eine Buch-Ergaenzung in einem Verzeichnis ohne deklariertes Buch fiele still weg -- Abbruch (REQ-ERGMB-3)."""
    wurzel = os.path.join(spiel_verzeichnis(spiel_id, data_dir), "buecher")
    if not os.path.isdir(wurzel):
        return
    ids = [b["buch_id"] for b in buecher]
    for name in sorted(os.listdir(wurzel)):
        pfad = os.path.join(wurzel, name, ERGAENZUNG_DATEI)
        if name not in ids and os.path.lexists(pfad):
            raise KonfigFehler(f"{pfad}: Ergaenzung zu {name!r}, das in spiel.json kein deklariertes Buch ist "
                               f"(deklariert: {', '.join(ids)}). Datei in das Verzeichnis des richtigen Buchs "
                               "verschieben (buch_id je Eintrag anpassen) oder entfernen.")


def entferne_spiel(con, spiel_id):
    """Spiel samt allen Staenden aus dem Index (Verzeichnis unter data/ ist weg)."""
    with con:
        if _hat_fts(con):
            con.execute("DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE spiel_id=?)",
                        (spiel_id,))
        for tabelle in ("chunks", "staende", "spiele", "buch_staende"):
            con.execute(f"DELETE FROM {tabelle} WHERE spiel_id=?", (spiel_id,))


def aktualisiere_index(spiel_ids=None, pfad=None, data_dir=None, ausgabe=print):
    """Index fuer die genannten Spiele (None = alle unter data/) auf Stand bringen.

    Nur bei "alle" werden Spiele entfernt, deren Verzeichnis verschwunden ist --
    ein Einzelaufruf fasst fremde Spiele nie an.

    Ein kaputtes Spiel (spiel.json ohne oder mit leerer knowledge.jsonl, Ollama-
    Fehler ...) bricht nicht mehr alles ab: es wird gemeldet, sein alter Stand
    bleibt, die uebrigen laufen weiter, und am Ende kommt ein KonfigFehler mit
    allen Fehlern (Exit-Code 2). Wer genau ein Spiel anfordert, bekommt dessen
    eigenen Fehler.
    """
    alle = spiel_ids is None
    spiel_ids = liste_spiele(data_dir) if alle else [pruefe_spiel_id(s) for s in spiel_ids]
    con = oeffne_index(pfad, schreibend=True)
    try:
        ergebnis, fehler = {}, {}
        for sid in spiel_ids:
            buchzeilen = []
            try:
                ergebnis[sid] = aktualisiere_spiel(con, sid, data_dir, meldungen=buchzeilen)
            except Exception as e:
                con.rollback()
                if len(spiel_ids) == 1 and not alle:
                    _melde_warnungen(con, ausgabe)
                    raise
                fehler[sid] = e
                ergebnis[sid] = ("fehler", 0)
                ausgabe(f"  {sid}: FEHLER {type(e).__name__}: {e}")
                continue
            ausgabe(f"  {sid}: {ergebnis[sid][0]} ({ergebnis[sid][1]} Chunks)")
            for zeile in buchzeilen:
                ausgabe(zeile)
        if alle:
            weg = [r[0] for r in con.execute("SELECT spiel_id FROM spiele")]
            for sid in sorted(set(weg) - set(spiel_ids)):
                entferne_spiel(con, sid)
                ergebnis[sid] = ("entfernt", 0)
                ausgabe(f"  {sid}: entfernt (kein Verzeichnis mehr unter data/)")
        _melde_warnungen(con, ausgabe)          # REQ-SPF-19: ueber ALLE Spiele im Index, auch bei Fehlern
        if fehler:
            e = KonfigFehler(f"{len(fehler)} von {len(spiel_ids)} Spielen nicht indexiert (alter Stand bleibt): "
                             + "; ".join(f"{s}: {type(x).__name__}: {x}" for s, x in list(fehler.items())[:5])
                             + (" ..." if len(fehler) > 5 else ""))
            e.ergebnis = ergebnis
            raise e
        return ergebnis
    finally:
        con.close()


def warnungen_freitext(spiele):
    """REQ-SPF-19 (E8, A31): [(M, B, [Schreibweisen])] -- eine Schreibweise (Name, Alias, spiel_id) des
    markierten Spiels M liegt als echte, kuerzere Wortfolge in einer Schreibweise eines anderen Spiels B,
    und B traegt sie nicht selbst. Dann waehlt ein Tippfehler im laengeren Titel B still M ("Brass
    Lancashir" -> Brass: Birmingham, A29, G12). Traegt B die Schreibweise selbst, fragt der Chat nach (E6)
    -- keine Warnung. Woerter und Wortfolgen wie im Chat (_WORT, chat_norm); deshalb die Originalschreibweisen
    aus der Tabelle spiele, nicht katalog_aus_index (dort sind die Wortgrenzen weg: "brasslancashire").
    spiele: Eintraege wie spiele_im_index."""
    formen = {s["name"]: [s["name"], *(s.get("aliase") or []), s["spiel_id"]] for s in spiele}
    eigene = {n: {chat_norm(f) for f in fs} - {""} for n, fs in formen.items()}
    folgen = {}                                # {Name: {Wortfolge (chat_norm), die echt in einer Schreibweise liegt}}
    for n, fs in formen.items():
        teile = set()
        for f in fs:
            toks = [t for t in (chat_norm(w) for w in _WORT.findall(f)) if t]
            for i in range(len(toks)):
                for j in range(i + 1, len(toks) + 1):
                    if j - i < len(toks):      # echte Teilfolge: kuerzer als die ganze Schreibweise
                        teile.add("".join(toks[i:j]))
        folgen[n] = teile
    out = []
    for m in sorted(s["name"] for s in spiele if s.get("im_freitext")):
        for b in sorted(formen):
            if b == m:
                continue
            betroffen = sorted(f for f in eigene[m] if f not in eigene[b] and f in folgen[b])
            if betroffen:
                out.append((m, b, betroffen))
    return out


def _melde_warnungen(con, ausgabe):
    """Warnzeilen von `rag.py index` (REQ-SPF-19): nur Ausgabe -- kein Fehler, kein Exit-Code, nichts
    eingebettet; geprueft wird der Stand der Tabelle spiele nach dem Lauf (alle Spiele im Index)."""
    for m, b, betroffen in warnungen_freitext(spiele_im_index(con)):
        formen = ", ".join(betroffen)
        ausgabe(f"  Warnung: {m} (im Freitext) -- Schreibweise {formen} steckt in Name/Alias von {b}. Ein Tippfehler "
                f"in {b} waehlt im Chat still {m}. Abhilfe: {formen} bei {m} entfernen (oder {m} nicht markieren) "
                f"oder bei {b} als Alias eintragen -- dann fragt der Chat nach.")


def stand_im_index(con, spiel_id, konfig=None):
    """(fingerprint, chunks) des gespeicherten Stands oder None."""
    return con.execute("SELECT fingerprint, chunks FROM staende WHERE spiel_id=? AND konfig=?",
                       (spiel_id, konfig or index_konfig())).fetchone()


def lade_spiel(con, spiel_id, drop=frozenset(), konfig=None):
    """(chunks, embs) EINES Spiels, gefiltert vor jedem Ranking.

    Reihenfolge und Werte entsprechen dem In-Memory-Weg: gleiche Chunk-Folge
    (pos), gleiche float32-Vektoren. Deshalb liefert dieselbe Rangfolge-Rechnung
    dieselben Top-k -- inklusive Gleichstaenden.
    """
    konfig = konfig or index_konfig()
    stand = con.execute("SELECT dim FROM staende WHERE spiel_id=? AND konfig=?", (spiel_id, konfig)).fetchone()
    if stand is None:
        raise KonfigFehler(
            f"{spiel_id!r} ist fuer diese Konfiguration nicht im Index ({konfig}). "
            f"`python rag.py index {spiel_id}` mit denselben EMBED_MODEL/CHUNK_SIZE/CHUNK_OVERLAP laufen lassen.")
    info = _bestand_im_index(con, spiel_id)
    if info is not None:
        return _lade_buecher(con, spiel_id, drop, konfig, stand[0], *info)
    # spiel_id kommt aus der ZEILE, nicht aus dem Aufruf: sonst truege ein Chunk
    # eines fremden Spiels, der durch einen kaputten Filter rutscht, das richtige Etikett.
    # herkunft fehlt in einem Index vom Stand vor der Ergaenzungsdatei, der read-only (Pipe-Mount) nicht
    # migriert werden kann -- dann ist jede Zeile Wissensbasis (REQ-ERG-6)
    herkunft = "herkunft" if _hat_spalte(con, "chunks", "herkunft") else "NULL"
    pfad = "abschnittspfad" if _hat_spalte(con, "chunks", "gegliedert") else "NULL"   # Altbestand: nur gegliedert
    zeilen = con.execute(f"SELECT id, spiel_id, seite, typ, text, emb, {herkunft}, {pfad} FROM chunks "
                         "WHERE spiel_id=? AND konfig=? ORDER BY pos", (spiel_id, konfig)).fetchall()
    pruefe_typ_feld([{"typ": z[3]} for z in zeilen if z[3] is not None], drop)
    zeilen = [z for z in zeilen if z[3] not in drop]
    chunks = [{"doc": "knowledge", "seite": json.loads(z[2]), "text": z[4],
               "spiel_id": z[1], "chunk_id": z[0]} for z in zeilen]
    # Ergaenzungs-Haeppchen: dasselbe Dict plus "herkunft"; Wissensbasis-Haeppchen unveraendert (REQ-ERG-4)
    for c, z in zip(chunks, zeilen):
        if z[6] is not None:
            c["herkunft"] = z[6]
        if z[7] is not None:
            c.update(abschnittspfad=json.loads(z[7]), gegliedert=True)
    embs = np.frombuffer(b"".join(z[5] for z in zeilen), dtype="<f4").reshape(len(zeilen), stand[0])
    return chunks, embs.astype(np.float32, copy=False)


def _bestand_im_index(con, spiel_id):
    """(Buecher, Fassungsregeln) eines Mehr-Buecher-Bestands aus der Tabelle spiele, sonst None.

    Liest auch einen Index vom Stand vor dieser Spec (ohne die neuen Spalten, read-only)."""
    cur = con.execute("SELECT * FROM spiele WHERE spiel_id=?", (spiel_id,))
    zeile = cur.fetchone()
    if zeile is None:
        return None
    werte = dict(zip((d[0] for d in cur.description), zeile))
    if werte.get("buecher") is None:
        return None
    return json.loads(werte["buecher"]), json.loads(werte.get("fassungsregeln") or "{}")


def _lade_buecher(con, spiel_id, drop, konfig, dim, buecher, regeln):
    """lade_spiel fuer einen Mehr-Buecher-Bestand.

    Alle Felder kommen aus der ZEILE (REQ-MB-2), Titel und Fassungsregeln aus dem Index (Tabelle
    spiele, beim Indexbau aus spiel.json uebernommen). Die Fassungsregel wirkt hier, vor jedem
    Ranking: Haeppchen einer ausgeschlossenen Fassung kommen gar nicht erst in die Kandidaten
    (REQ-MB-5); gekennzeichnete tragen ihren Hinweistext (REQ-MB-21).
    """
    # herkunft (REQ-ERGMB-5): Ergaenzungs-Haeppchen tragen sie in der Zeile; ein Index ohne die Spalte (Stand vor
    # der Ergaenzungsdatei, read-only nicht migrierbar) hat nur Buch-Haeppchen
    sp_herkunft = "herkunft" if _hat_spalte(con, "chunks", "herkunft") else "NULL"
    sp_gegliedert = "gegliedert" if _hat_spalte(con, "chunks", "gegliedert") else "NULL"
    zeilen = con.execute("SELECT id, spiel_id, seite, typ, text, emb, buch_id, fassung, sprache, abschnittspfad, "
                         f"inhaltsart, seite_pdf, seiten, {sp_herkunft}, {sp_gegliedert} FROM chunks WHERE spiel_id=? AND konfig=? "
                         "ORDER BY pos", (spiel_id, konfig)).fetchall()
    # DROP_TYPES gilt nur fuer Altbestaende (REQ-MB-30): hier filtert inhaltsart, typ ist kein Ballast-Filter
    titel = {b["buch_id"]: b.get("titel") or b["buch_id"] for b in buecher}
    json_cache = {}

    def lies(s):
        # Pfade und Seitenlisten wiederholen sich stark -- einmal parsen (Laufzeit REQ-MB-19); jeder Chunk
        # bekommt davon eine eigene Kopie, geteilte Listen wuerden Aenderungen weiterreichen (REQ-MB-2)
        w = json_cache.get(s)
        if w is None:
            w = json_cache[s] = json.loads(s)
        return w

    chunks, behalten = [], []
    for z in zeilen:
        hinweis = ""
        regel = regeln.get(z[10])
        if regel is not None and z[7] not in regel["massgeblich"]:
            if z[7] not in regel["gekennzeichnet"]:
                continue                       # ausgeschlossene Fassung: nie Kandidat
            hinweis = regel["gekennzeichnet"][z[7]]
        behalten.append(z[5])
        chunks.append({"doc": z[6], "seite": lies(z[2]), "text": z[4], "spiel_id": z[1], "chunk_id": z[0],
                       "buch_id": z[6], "titel": titel.get(z[6], z[6]), "fassung": z[7], "sprache": z[8],
                       "abschnittspfad": list(lies(z[9])), "inhaltsart": z[10], "seite_pdf": z[11],
                       "seiten": list(lies(z[12])), "hinweis": hinweis})
        if z[13] is not None:
            chunks[-1]["herkunft"] = z[13]     # Ergaenzungs-Haeppchen: dasselbe Dict plus herkunft (REQ-ERGMB-5)
        if z[14]:
            chunks[-1]["gegliedert"] = True
    embs = np.frombuffer(b"".join(behalten), dtype="<f4").reshape(len(behalten), dim)
    return chunks, embs.astype(np.float32, copy=False)


def spiele_im_index(con):
    """[{spiel_id, name, aliase, sprache, quelle_pdf}] aus der Tabelle spiele; ein markiertes Spiel traegt
    zusaetzlich "im_freitext": True (REQ-SPF-2). Ein fehlender Schluessel heisst nicht markiert -- auch bei
    NULL und bei einem Index ohne die Spalte (Stand davor, read-only, REQ-SPF-3)."""
    markierung = "im_freitext" if _hat_spalte(con, "spiele", "im_freitext") else "NULL"
    spiele = []
    for r in con.execute(f"SELECT spiel_id, name, aliase, sprache, quelle_pdf, {markierung} FROM spiele "
                         "ORDER BY spiel_id"):
        s = {"spiel_id": r[0], "name": r[1], "aliase": json.loads(r[2]), "sprache": r[3], "quelle_pdf": r[4]}
        if r[5]:
            s["im_freitext"] = True
        spiele.append(s)
    return spiele


# ---------- Reranker (lazy geladen) ----------
_reranker = None
def get_reranker():
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder(RERANK_MODEL, trust_remote_code=True)
    return _reranker


def fts_abfrage(query):
    """Frage -> FTS5-Ausdruck: jedes Wort als Phrase, ODER-verknuepft.

    Die Frage direkt als MATCH-Ausdruck zu geben, bricht an Anfuehrungszeichen,
    Klammern, AND/OR/NOT und '*' -- Nutzertext ist keine Abfragesprache.
    """
    # lower, NICHT casefold: casefold macht aus "Straße" "strasse", der FTS5-Tokenizer
    # unicode61 behaelt ß -- "Straße", "Maß", "groß" faenden sonst nichts.
    woerter = re.findall(r"\w+", query.lower())
    return " OR ".join('"' + w.replace('"', '""') + '"' for w in dict.fromkeys(woerter))


def bm25_rangfolge(con, query, chunks, n):
    """Positionen in `chunks` nach BM25, beste zuerst -- nur unter DIESEN Chunks.

    Der Spielfilter steht im MATCH-Ausdruck selbst (tag-Token des Stands), also
    vor ORDER BY/LIMIT: ein Nachfilter liesse Treffer anderer Spiele die eigenen
    aus den ersten n verdraengen. Per DROP_TYPES ausgelassene Chunks desselben
    Spiels koennen noch darunter sein; deshalb wird um genau deren Anzahl mehr
    geholt und danach auf die geladenen Chunks beschraenkt -- das ist exakt das
    Top-n der geladenen. Die tag-Spalte hat BM25-Gewicht 0. Die IDF-Statistik von
    FTS5 bleibt tabellenweit (alle Spiele, alle Staende): sie gewichtet Woerter,
    waehlt aber keine fremden Chunks aus.
    """
    ausdruck = fts_abfrage(query)
    if not ausdruck or not chunks:
        return []
    if not _hat_fts(con):
        raise KonfigFehler("HYBRID=1, aber der Index hat keine FTS5-Tabelle (SQLite ohne FTS5?).")
    pos = {c["chunk_id"]: i for i, c in enumerate(chunks)}
    spiel_id, konfig = con.execute("SELECT spiel_id, konfig FROM chunks WHERE id=?",
                                   (chunks[0]["chunk_id"],)).fetchone()
    gesamt = con.execute("SELECT chunks FROM staende WHERE spiel_id=? AND konfig=?", (spiel_id, konfig)).fetchone()[0]
    ausgelassen = gesamt - len(chunks)
    zeilen = con.execute(
        "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? "
        "ORDER BY bm25(chunks_fts, 1.0, 0.0), rowid LIMIT ?",
        (f'tag : "{fts_tag(spiel_id, konfig)}" AND text : ({ausdruck})', n + ausgelassen)).fetchall()
    return [pos[r[0]] for r in zeilen if r[0] in pos][:n]


def rrf(rangfolgen, k=None):
    """Reciprocal Rank Fusion: [(position, score)], beste zuerst.

    Gleichstand faellt auf die Reihenfolge der ersten Rangfolge (Vektor) zurueck,
    damit das Ergebnis deterministisch ist.
    """
    k = RRF_K if k is None else k
    score, erster = {}, {}
    for folge in rangfolgen:
        for rang, i in enumerate(folge, 1):
            score[i] = score.get(i, 0.0) + 1.0 / (k + rang)
            erster.setdefault(i, (len(erster), rang))
    return sorted(score.items(), key=lambda x: (-x[1], erster[x[0]]))


def drop_fuer_index(env=None):
    """DROP_TYPES fuer den Index-Weg: dort ist die Quelle immer die Wissensbasis."""
    env = dict(os.environ if env is None else env)
    env["SOURCE"] = "knowledge"
    return lies_drop_types(env)


def rangfolge(sims):
    """Positionen nach absteigendem Score; bei exaktem Gleichstand die niedrigere zuerst.

    Die eine Stelle, an der beide Wege (Einzeldatei, Index) ranken. Frueher
    np.argsort(-sims) -- quicksort, nicht stabil: bei Gleichstand (Duplikat-Chunks)
    hing die Reihenfolge und an der top_k-Grenze die Menge von der Plattform ab
    (gemessen: numpy 2.5.3 auf macOS/arm64 weicht ab n=17 in 200/200 Faellen von
    stabil ab; Linux/x86_64 mit anderem SIMD-Sort lieferte andere Top-k als macOS).
    """
    return np.argsort(-sims, kind="stable")


def ohne_doppel(positionen, chunks, k):
    """Die ersten k Positionen, wortgleiche Haeppchen eines Buchs (und einer Fassung) nur einmal.

    Beim Einlesen von Karten entstehen Schnipsel wie "Effekt: ..." vielfach; ohne das belegen sie mehrere der
    k Plaetze, und das Antwortmodell bekommt nichts anderes zu sehen (Mitschrift 2026-12-26: viermal derselbe
    Satz). Es bleibt das bestplatzierte. Leerraum zaehlt nicht. Verschiedene Buecher oder Fassungen bleiben
    beide, sonst verschwaende ein Widerspruch zwischen ihnen. Ohne OHNE_DOPPEL einfach die ersten k: dann
    gilt "zahlengleich zu ed36f99" (test_regression.py)."""
    if not OHNE_DOPPEL:
        return list(itertools.islice(positionen, k))
    aus, gesehen = [], set()
    for i in positionen:
        c = chunks[i]
        key = (" ".join(c["text"].split()), c.get("buch_id"), c.get("fassung"))
        if key in gesehen:
            continue
        gesehen.add(key)
        aus.append(i)
        if len(aus) == k:
            break
    return aus


def filter_auswahl(chunks, filter):
    """Positionen der Chunks, die zum Filter {buch_id|fassung|sprache|inhaltsart: Wert} passen.

    Ein Wert, den der Bestand nicht hat, ist ein Fehler, keine stille leere Suche (REQ-MB-4)."""
    unbekannt = sorted(set(filter) - set(FILTER_FELDER))
    if unbekannt:
        raise KonfigFehler(f"Filter auf {unbekannt} nicht moeglich; erlaubt: {', '.join(FILTER_FELDER)}.")
    for feld, wert in filter.items():
        vorhanden = {c.get(feld) for c in chunks}
        if wert not in vorhanden:
            raise KonfigFehler(f"Filter {feld}={wert!r}: diesen Wert hat der Bestand nicht "
                               f"(vorhanden: {', '.join(sorted(str(v) for v in vorhanden))}).")
    paare = list(filter.items())
    auswahl = [i for i, c in enumerate(chunks) if all(c.get(f) == w for f, w in paare)]
    if not auswahl:
        raise KonfigFehler(f"Filter {filter} passt auf kein Haeppchen des Bestands.")
    return np.asarray(auswahl, dtype=np.intp)


ZWEIG_ERSTER, ZWEIG_WEITERE, LIEFERUNG_MAX = 4000, 2500, 7000     # Zeichen, gemessen 2026-12-26
# Ist der eigene Abschnitt des besten Treffers laenger, wird er hinterher vervollstaendigt (vervollstaendige): sonst
# fehlen mitten in einem Ablauf Schritte, und die Antwort klingt trotzdem vollstaendig.
EIGENER_MAX, GESAMT_MAX = 8000, 11000


def _zweig(i, chunks, grenze):
    """Positionen des groessten Oberabschnitts um chunks[i], der noch in `grenze` Zeichen passt.

    Von aussen nach innen gesucht: "Charakter erstellen" kommt mit allen Schritten darunter. Ist schon der eigene
    Abschnitt zu lang, das Stueck mit seinen Nachbarn im selben Abschnitt."""
    pfad, heft = chunks[i]["abschnittspfad"], _heft(i, chunks)
    for tiefe in range(1, len(pfad) + 1):
        zweig = [j for j in heft if chunks[j]["abschnittspfad"][:tiefe] == pfad[:tiefe]]
        if sum(len(_ohne_pfad(chunks[j])) for j in zweig) <= grenze:
            return zweig
    eigene = [j for j in heft if chunks[j]["abschnittspfad"] == pfad]
    p = eigene.index(i)
    return eigene[max(0, p - 1):p + 2]


def _heftseite(c):
    """Gedruckte Seite; Seiten ohne arabische Zahl (Umschlag, Vorspann) nach PDF-Seite davor."""
    s = c.get("seite")
    return (1, s) if isinstance(s, int) else (0, c.get("seite_pdf") or 0)


def _ohne_pfad(c):
    return c["text"][len(titelvorsatz(c["abschnittspfad"])):]


def _bloecke(positionen, chunks):
    """[(Stueck fuer den Quellenkopf, Text)] je Seite; der Pfad steht nur da, wo er wechselt."""
    aus, vor = [], None
    for j in positionen:
        c = chunks[j]
        ort = (c.get("seite"), c.get("seite_pdf"))
        neu = not aus or aus[-1][2] != ort
        text = c["text"] if neu or c["abschnittspfad"] != vor else _ohne_pfad(c)
        vor = c["abschnittspfad"]
        if neu:
            aus.append([c, text, ort])
        else:
            aus[-1][1] += "\n" + text
    return [(c, t) for c, t, _ in aus]


def _heft(i, chunks):
    """Positionen aller gegliederten Stuecke desselben Buchs und derselben Fassung, in Heftfolge.

    Nach Seite, nicht nach Dateifolge: nachgetragene Seiten stehen am Dateiende (stabil: je Seite bleibt die Folge)."""
    buch = chunks[i].get("buch_id"), chunks[i].get("fassung")
    heft = [j for j, d in enumerate(chunks) if d.get("gegliedert") and (d.get("buch_id"), d.get("fassung")) == buch]
    heft.sort(key=lambda j: _heftseite(chunks[j]))
    return heft


def vervollstaendige(lieferungen, chunks):
    """Den eigenen Abschnitt des besten gegliederten Treffers ganz machen, wenn Platz ist.

    lieferungen: [(Position des Treffers, gelieferte Positionen oder None)]. Es kommt nur Text dazu, kein Treffer
    verliert etwas; Teile des Abschnitts, die ein spaeterer Treffer brachte, wandern nach vorn (Heftfolge)."""
    erster = next((n for n, (_, p) in enumerate(lieferungen) if p), None)
    if erster is None:
        return lieferungen
    i, da = lieferungen[erster]
    pfad, heft = chunks[i]["abschnittspfad"], _heft(i, chunks)
    abschnitt = {j for j in heft if chunks[j]["abschnittspfad"][:len(pfad)] == pfad}
    alle = {j for _, p in lieferungen for j in p or ()}
    laenge = {j: len(_ohne_pfad(chunks[j])) for j in abschnitt}
    summe = sum(len(chunks[t]["text"]) if p is None else sum(len(_ohne_pfad(chunks[j])) for j in p) for t, p in lieferungen)
    if abschnitt <= alle or sum(laenge.values()) > EIGENER_MAX \
            or summe + sum(laenge[j] for j in abschnitt - alle) > GESAMT_MAX:
        return lieferungen
    ganz = abschnitt | set(da)
    return [(t, [j for j in heft if j in ganz] if n == erster else p if p is None else [j for j in p if j not in abschnitt])
            for n, (t, p) in enumerate(lieferungen)]


_REIHENTITEL = re.compile(r"^(\D{3,}?\d+)\s*[:–-]")        # "Phase 5: Zahltag" heisst in der Frage "Phase 5"
_ZAHLWORT = {w: str(i) for i, w in enumerate("eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split(), 1)}


def _nennform(text):
    """Kleine Woerter mit Leerzeichen drumherum, Zahlwoerter als Ziffern: "Phase fünf?" -> " phase 5 "."""
    return " " + " ".join(_ZAHLWORT.get(w.lower(), w.lower()) for w in _WORT.findall(text)) + " "


def nummerierte_ueberschrift(query, chunks):
    """Positionen des Abschnitts, dessen nummerierte Ueberschrift die Frage nennt ("Was passiert in Phase 5?"), sonst [].

    Die Suche nach Bedeutung unterscheidet Nummern kaum (gemessen: "Phase 5" fand Phase 7). Nur bei genau einem
    solchen Abschnitt; "Schritt 1" gibt es in einem Heft oft mehrfach. Ueberschriften ohne Nummer bleiben der Suche
    ueberlassen: Fehlte dort ein genannter Abschnitt, war er meist der falsche (16 von 21).
    Ist der Abschnitt zu lang, kommt eine Uebersicht: sein eigener Text und der Anfang jedes Unterpunkts."""
    frage, ziele = _nennform(query), {}
    if not re.search(r"\d", frage):
        return []
    for j, c in enumerate(chunks):
        for tiefe, titel in enumerate(c["abschnittspfad"] if c.get("gegliedert") else (), 1):
            m = _REIHENTITEL.match(titel)
            if m and _nennform(m.group(1)) in frage:
                ziele.setdefault((c.get("buch_id"), c.get("fassung"), tuple(c["abschnittspfad"][:tiefe])), j)
    if len(ziele) != 1:
        return []
    ((_, _, pfad), j), = ziele.items()
    pfad = list(pfad)
    alle = [i for i in _heft(j, chunks) if chunks[i]["abschnittspfad"][:len(pfad)] == pfad]
    if sum(len(_ohne_pfad(chunks[i])) for i in alle) <= EIGENER_MAX:
        return alle
    aus, summe, gesehen = [], 0, set()
    eigene = [i for i in alle if chunks[i]["abschnittspfad"] == pfad]
    for i in eigene + [i for i in alle if i not in eigene]:
        unter = tuple(chunks[i]["abschnittspfad"][len(pfad):len(pfad) + 1])
        laenge = len(_ohne_pfad(chunks[i]))
        if unter in gesehen or summe + laenge > ZWEIG_ERSTER:
            continue
        if unter:
            gesehen.add(unter)
        summe += laenge
        aus.append(i)
    return [i for i in alle if i in aus]


def liefere_zweige(treffer, chunks, genannt=()):
    """Suche findet kleine Stuecke, geliefert wird ihr Oberabschnitt: [(Position, Wert)] -> [(chunk, Wert)].

    Gegliederte Treffer tragen "lieferung" = [(Stueck, Text)] fuer baue_kontext(); [] heisst: steht schon in der
    Lieferung eines besseren Treffers. Was nicht mehr in LIEFERUNG_MAX passt, faellt aus den Treffern -- sonst
    nennte die Fusszeile eine Stelle, die das Modell nie gesehen hat. Ohne gegliederte Treffer unveraendert.
    genannt: Positionen eines Abschnitts, den die Frage beim Namen nennt; er wird vor allen Treffern geliefert."""
    if not any(chunks[i].get("gegliedert") for i, _ in treffer):
        return [(chunks[i], w) for i, w in treffer]
    lieferungen, werte, geliefert, summe = [], [], set(), 0
    for i, wert in treffer:
        c, neu, laenge = chunks[i], None, 0
        if i in geliefert:
            neu = []
        elif genannt and i == genannt[0] and not geliefert:
            neu = list(genannt)
            laenge = sum(len(t) for _, t in _bloecke(neu, chunks))
        elif c.get("gegliedert"):
            neu = [j for j in _zweig(i, chunks, ZWEIG_WEITERE if geliefert else ZWEIG_ERSTER) if j not in geliefert]
            laenge = sum(len(t) for _, t in _bloecke(neu, chunks))
        else:
            laenge = len(c["text"])
        if lieferungen and laenge and summe + laenge > LIEFERUNG_MAX:
            continue
        summe += laenge
        geliefert.update(neu or ())
        lieferungen.append((i, neu))
        werte.append(wert)
    return [(chunks[i] if p is None else {**chunks[i], "lieferung": _bloecke(p, chunks)}, w)
            for (i, p), w in zip(vervollstaendige(lieferungen, chunks), werte)]


def retrieve(query, chunks=None, embs=None, k=TOP_K, spiel_id=None, index=None, filter=None):
    """Top-k (chunk, score) zur Frage.

    Ohne spiel_id der alte In-Memory-Weg ueber (chunks, embs). Mit spiel_id kommen
    Kandidaten ausschliesslich aus diesem Spiel -- der Filter wirkt VOR dem
    Ranking, weil lade_spiel nur dessen Zeilen liefert. chunks/embs duerfen dann
    vorab mit lade_spiel geladen sein (eval: einmal pro Spiel statt pro Frage).
    Die Rangfolge-Rechnung ist fuer beide Wege dieselbe Zeile Code.
    filter (Mehr-Buecher-Bestand): {buch_id|fassung|sprache|inhaltsart: Wert}; auch er wirkt vor
    dem Ranking -- Vektor, BM25 und Reranker sehen nur passende Haeppchen (REQ-MB-4).
    """
    con = None
    if spiel_id is not None:
        pruefe_spiel_id(spiel_id)
        con = index if index is not None else oeffne_index()
        if chunks is None:
            chunks, embs = lade_spiel(con, spiel_id, drop_fuer_index())
        fremd = {c.get("spiel_id") for c in chunks} - {spiel_id}
        if fremd:
            raise KonfigFehler(f"retrieve(spiel_id={spiel_id!r}) mit Chunks von {sorted(fremd)}.")
    elif HYBRID:
        raise KonfigFehler("HYBRID=1 braucht den Index (spiel_id); der Einzeldatei-Weg hat kein BM25.")
    if embs is None or getattr(embs, "ndim", 0) != 2 or len(embs) == 0 or len(embs) != len(chunks):
        raise KonfigFehler(f"Keine durchsuchbaren Chunks: {len(chunks or [])} Chunks, Embeddings "
                           f"{getattr(embs, 'shape', None)}. Quelle leer oder nach DROP_TYPES leer?")
    auswahl = filter_auswahl(chunks, filter) if filter else None
    q = l2norm(embed([query]))[0]
    if embs.shape[1] != q.shape[0]:
        raise KonfigFehler(f"Embedding-Dimension passt nicht: Chunks {embs.shape[1]}, Frage {q.shape[0]} "
                           f"({EMBED_MODEL}). Index mit anderem Modell gebaut?")
    sims = embs @ q
    if auswahl is not None:
        # Ab hier gibt es fuer Vektor, BM25 und Reranker nur noch die passenden Haeppchen
        chunks = [chunks[i] for i in auswahl]
        sims = sims[auswahl]
    if HYBRID:
        vektor = [int(i) for i in rangfolge(sims)[:CANDIDATES]]
        fusion = rrf([vektor, bm25_rangfolge(con, query, chunks, CANDIDATES)])
        if not RERANK:
            punkte = dict(fusion)
            return liefere_zweige([(i, float(punkte[i])) for i in ohne_doppel(punkte, chunks, k)], chunks)
        cand = ohne_doppel([i for i, _ in fusion], chunks, CANDIDATES)
        scores = get_reranker().predict([[query, chunks[i]["text"]] for i in cand])
        ranked = sorted(zip(cand, scores), key=lambda x: -x[1])[:k]
        return liefere_zweige([(i, float(s)) for i, s in ranked], chunks)
    if RERANK:
        # 1. Stufe: grob CANDIDATES per Embedding holen
        cand = ohne_doppel((int(i) for i in rangfolge(sims)), chunks, CANDIDATES)
        # 2. Stufe: Cross-Encoder bewertet jedes Frage-Chunk-Paar einzeln
        scores = get_reranker().predict([[query, chunks[i]["text"]] for i in cand])
        ranked = sorted(zip(cand, scores), key=lambda x: -x[1])[:k]
        return liefere_zweige([(i, float(s)) for i, s in ranked], chunks)
    order = ohne_doppel(rangfolge(sims), chunks, k)
    genannt = nummerierte_ueberschrift(query, chunks)
    if genannt:                                          # zusaetzlich zu den k Treffern, nicht statt des letzten
        order = [genannt[0]] + [i for i in order if i != genannt[0]]
    return liefere_zweige([(i, float(sims[i])) for i in order], chunks, genannt)


# ---------- Antwort vom LLM ----------
def baue_nachrichten(query, hits, verlauf=None, sprache=False):
    """Systemprompt + Quellen + Frage -- die eine Stelle, an der der Prompt entsteht.

    Die CLI (answer) und die Open-WebUI-Pipe (openwebui_pipe.py) bauen ihn beide
    hier, damit das Golden Set auch das misst, was im Chat ankommt. Mit verlauf
    (fruehere Wortwechsel) steht er zwischen Systemprompt und Quellen-Frage.
    sprache=True: die Antwort wird vorgelesen (SPRACH_PROMPT), die Quellen bleiben dieselben.
    """
    nachrichten = [
        {"role": "system", "content": SPRACH_PROMPT if sprache else system_prompt()},
        {"role": "user", "content": f"Quellen:\n{baue_kontext(hits)}\n\nFrage: {query}"},
    ]
    return setze_verlauf_ein(nachrichten, verlauf) if verlauf else nachrichten


def setze_verlauf_ein(nachrichten, verlauf):
    """Verlauf zwischen Systemprompt und die Quellen-Frage schieben.

    Die eine Stelle fuer Pipe UND Eval (Ketten): openwebui_pipe.py ruft diese Funktion des
    geladenen rag.py, es gibt keine zweite Kopie.
    """
    return nachrichten[:1] + verlauf + nachrichten[1:]


def ist_buecher_treffer(hits):
    """Stammen die Treffer aus einem Mehr-Buecher-Bestand? (Altbestand-Chunks haben keine buch_id.)"""
    return any("buch_id" in h for h, _ in hits)


def fassungs_hinweis(chunk):
    """Hinweistext einer gekennzeichneten Fassung (REQ-MB-21), sonst "". Der Text ist Datum
    (fassungsregeln in spiel.json), lade_spiel haengt ihn an."""
    return chunk.get("hinweis") or ""


def fundstelle(chunk, sprache=False):
    """Fundstelle eines Haeppchens aus einem Mehr-Buecher-Bestand: Buch, Fassung, gedruckte Seite
    (REQ-MB-6, -22), dazu der Hinweis einer gekennzeichneten Fassung (REQ-MB-21). Dieselbe
    Funktion fuer Quellenkopf, CLI, Pipe-Fusszeile und Entscheidungsschritt.
    Ohne arabische Seitenzahl: "PDF-S. n" (physische Seite). sprache=True: ohne Abkuerzung."""
    if chunk.get("seite") is None:
        ort = f"{'PDF-Seite' if sprache else 'PDF-S.'} {chunk.get('seite_pdf')}"
    else:
        ort = f"{'Seite' if sprache else 'S.'} {chunk['seite']}"
    text = f"{chunk.get('titel') or chunk.get('buch_id')} ({chunk.get('fassung')}), {ort}"
    hinweis = fassungs_hinweis(chunk)
    return f"{text} ({hinweis})" if hinweis else text


def quellenkopf(h):
    """Kopf eines Quellenblocks. Altbestand: "doc, Seite N" wie vor dem Mehr-Buecher-Bestand."""
    if "buch_id" in h:
        return fundstelle(h)
    return f"{h['doc']}, Seite {h['seite']}"


def baue_kontext(hits):
    """Quellenbloecke mit Kopf "[doc, Seite N]" -- fuer Antwort UND Entscheidungsschritt dieselben.
    Mehr-Buecher-Bestand: Kopf "[Buch (Fassung), S. N]" aus fundstelle(). Gegliederte Treffer bringen ihren
    Oberabschnitt mit (liefere_zweige), je Seite ein Block."""
    bloecke = [b for h, _ in hits for b in (h["lieferung"] if "lieferung" in h else [(h, h["text"])])]
    return "\n\n".join(f"[{quellenkopf(h)}]\n{text}" for h, text in bloecke)


def abgerufene_seiten(hits):
    """Was die Wertung als abgerufen zaehlt. Altbestand: die Seiten der Treffer. Mehr-Buecher-Bestand:
    {"buch_id", "seite"} fuer JEDE gedruckte Seite eines Treffers (REQ-MB-7, -16)."""
    if not ist_buecher_treffer(hits):
        return [h["seite"] for h, _ in hits]
    return [{"buch_id": h["buch_id"], "seite": s} for h, _ in hits for s in h.get("seiten") or []]


# (option, probs) des letzten answer()-Aufrufs mit ENTSCHEIDUNG=1, sonst None. Ueber answer()
# statt eines zweiten Wegs, damit Mess-Skripte, die rag.answer umhaengen, alles weiter sehen.
LETZTER_ENTSCHEID = None


def answer(query, hits, verlauf=None):
    """Antwort auf die Frage. Mit ENTSCHEIDUNG=1 zuerst der Entscheidungsschritt (siehe beantworte,
    Option danach in LETZTER_ENTSCHEID); ohne ist das genau ein LLM-Aufruf wie bisher.
    verlauf: fruehere Wortwechsel (Nutzer-/Assistant-Nachrichten) fuer Ketten, sonst None."""
    global LETZTER_ENTSCHEID
    LETZTER_ENTSCHEID = None
    if entscheidung_an():
        text, LETZTER_ENTSCHEID = beantworte(query, hits, verlauf)
        return text
    return _llm_antwort(query, hits, verlauf)


def _llm_antwort(query, hits, verlauf=None):
    r = requests.post(f"{OLLAMA}/api/chat", json={
        "model": LLM_MODEL,
        "messages": baue_nachrichten(query, hits, verlauf),
        "think": THINK,
        "stream": False,
    }, timeout=600)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


# ---------- Entscheidungsschritt vor der Antwort (ENTSCHEIDUNG=1) ----------
# Gemessen 2026-09-30 (66 Golden-Set-Fragen ueber 6 Spiele, qwen3:14b): Die Optionswahl
# trennt Stellen ohne Antwort gut -- C bei 14/19 "nicht enthalten", nur 3/47 Treffer
# faelschlich C. Die Konfidenz dagegen ist nutzlos (54/66 ueber 0,99). Deshalb zaehlt allein
# die gewaehlte Option (argmax), es gibt KEINE Schwelle. System- und Fragetext sind
# woertlich die gemessenen -- wer sie aendert, misst neu.
ENTSCHEID_SYSTEM = "Du pruefst nuechtern, ob bereitgestellte Regelheft-Auszuege eine Frage zu einem Brettspiel beantworten."
ENTSCHEID_FRAGE = ("Enthalten die Quellen die Antwort auf die Frage?\n"
                   "A) ja, vollstaendig  B) nur teilweise  C) nein, die Antwort steht nicht in den Quellen\n"
                   "Antworte nur mit dem Buchstaben.")
ENTSCHEID_OPTIONEN = ("A", "B", "C")
# Feste Texte. Schreibweise ae/oe/ue wie die uebrigen Ausgaben von rag.py und der Pipe.
# Der Satz ist einer der VERWEIGERUNGS_SAETZE (Signalwort der Eval, Regel im judge-kern-Prompt).
ENTSCHEID_NICHTS = "In den gefundenen Stellen steht dazu nichts."
ENTSCHEID_NAECHSTE = "Naechste Fundstellen:"
ENTSCHEID_TEILWEISE = "Hinweis: nur teilweise belegt"


def entscheidung_an(wert=None):
    """ENTSCHEIDUNG "0" (Default) oder "1". Alles andere bricht laut ab -- ein Tippfehler
    ("ja", "true") wuerde sonst still ohne Entscheidungsschritt messen."""
    wert = ENTSCHEIDUNG if wert is None else wert
    if wert not in ("0", "1"):
        raise KonfigFehler(f"ENTSCHEIDUNG {wert!r} unbekannt; erlaubt: 0 (aus, Default) oder 1 (an).")
    return wert == "1"


def entscheid_nachrichten(query, hits):
    """Prompt der Optionswahl: dieselben Quellenkoepfe wie baue_nachrichten, eigener Systemtext."""
    return [
        {"role": "system", "content": ENTSCHEID_SYSTEM},
        {"role": "user", "content": f"Quellen:\n{baue_kontext(hits)}\n\nFrage: {query}\n\n{ENTSCHEID_FRAGE}"},
    ]


def entscheid_payload(query, hits, modell=None):
    """Ein Token, deterministisch, ohne Reasoning, mit Token-Wahrscheinlichkeiten -- wie gemessen."""
    return {"model": modell or LLM_MODEL, "messages": entscheid_nachrichten(query, hits),
            "stream": False, "think": False, "logprobs": True, "top_logprobs": 20,
            "options": {"num_predict": 1, "temperature": 0}}


def _entscheid_option(token):
    """Token -> "A"/"B"/"C" oder None. Varianten wie in judge.py: " A", "A)", "a.", "B:"."""
    t = token.strip().rstrip(").:").strip().upper()
    return t if t in ENTSCHEID_OPTIONEN else None


def werte_entscheid(antwort_json):
    """(option, probs) aus der Ollama-Antwort der Optionswahl.

    option ist die wahrscheinlichste der drei (argmax, keine Schwelle; bei exaktem Gleichstand
    die fruehere, also eher A). probs ist auf A+B+C normiert. Steht KEINE der drei unter den
    top_logprobs, ist die Rueckgabe ("A", None): normal antworten, und None zeigt, dass das
    geraten ist. Fehlt logprobs ganz, bricht es ab -- nie still "A".
    """
    lp = antwort_json.get("logprobs")
    if not lp:
        raise KonfigFehler(
            "Entscheidungsschritt: die Ollama-Antwort enthaelt kein 'logprobs' -- dieses Modell/diese "
            "Ollama-Version liefert keine Token-Wahrscheinlichkeiten. Ollama aktualisieren oder "
            "ENTSCHEIDUNG=0 setzen (kein stilles 'A').")
    erstes = lp[0]
    kandidaten = erstes.get("top_logprobs") or [erstes]
    roh = {o: 0.0 for o in ENTSCHEID_OPTIONEN}
    for eintrag in kandidaten:
        o = _entscheid_option(eintrag.get("token", ""))
        if o:
            roh[o] += math.exp(eintrag["logprob"])
    summe = sum(roh.values())
    if summe <= 0:
        return "A", None
    probs = {o: v / summe for o, v in roh.items()}
    return max(ENTSCHEID_OPTIONEN, key=lambda o: probs[o]), probs


def entscheide(query, hits, modell=None, ollama=None):
    """Optionswahl: stehen die Antworten in den abgerufenen Stellen? -> ("A"|"B"|"C", probs).

    A = ja, vollstaendig; B = nur teilweise; C = nein. Ein Ollama-Aufruf. modell/ollama
    uebersteuern LLM_MODEL/OLLAMA (die Pipe reicht ihre Valves durch).
    """
    r = requests.post(f"{ollama or OLLAMA}/api/chat", json=entscheid_payload(query, hits, modell), timeout=120)
    r.raise_for_status()
    return werte_entscheid(r.json())


def entscheid_seiten(hits):
    """Abgerufene Seiten in Rangfolge, ohne Duplikate."""
    return list(dict.fromkeys(h["seite"] for h, _ in hits))


def _seiten_liste(seiten, sprache):
    if not sprache:
        return ", ".join(f"S. {s}" for s in seiten)
    # Zum Vorlesen: ohne Abkuerzung, "Seite 14 und Seite 12"
    teile = [f"Seite {s}" for s in seiten]
    return teile[0] if len(teile) == 1 else ", ".join(teile[:-1]) + " und " + teile[-1]


def _fundstellen_liste(hits, sprache):
    """Mehr-Buecher-Bestand: Fundstellen (Buch, Fassung, Seite) in Rangfolge, ohne Duplikate."""
    teile = list(dict.fromkeys(fundstelle(h, sprache=sprache) for h, _ in hits))
    if not sprache or len(teile) == 1:
        return "; ".join(teile)
    return "; ".join(teile[:-1]) + " und " + teile[-1]


def entscheid_text_nichts(hits, sprache=False):
    """Fester Text bei C -- statt einer LLM-Antwort. sprache=True: ohne "S."-Abkuerzung."""
    if ist_buecher_treffer(hits):
        return f"{ENTSCHEID_NICHTS} {ENTSCHEID_NAECHSTE} {_fundstellen_liste(hits, sprache)}."
    seiten = entscheid_seiten(hits)
    if not seiten:
        return ENTSCHEID_NICHTS
    return f"{ENTSCHEID_NICHTS} {ENTSCHEID_NAECHSTE} {_seiten_liste(seiten, sprache)}."


def entscheid_hinweis(hits, sprache=False):
    """Anhang bei B, hinter die normale Antwort. sprache=True: ohne "--" und ohne "S."."""
    if ist_buecher_treffer(hits):
        trenner = ", pruef" if sprache else " -- pruef"
        return f"\n\n{ENTSCHEID_TEILWEISE}{trenner} {_fundstellen_liste(hits, sprache)}."
    seiten = entscheid_seiten(hits)
    if not seiten:
        return f"\n\n{ENTSCHEID_TEILWEISE}."
    if sprache:
        return f"\n\n{ENTSCHEID_TEILWEISE}, pruef {_seiten_liste(seiten, True)}."
    return f"\n\n{ENTSCHEID_TEILWEISE} -- pruef {_seiten_liste(seiten, False)}."


def beantworte(query, hits, verlauf=None):
    """(antwort, (option, probs)) mit Entscheidungsschritt -- unabhaengig von ENTSCHEIDUNG.

    C: KEIN Antwort-Aufruf, fester Text mit den abgerufenen Seiten. B: normale Antwort plus
    Hinweis. A (auch "keine Option erkannt"): normale Antwort, unveraendert.
    """
    option, probs = entscheide(query, hits)
    if option == "C":
        return entscheid_text_nichts(hits), (option, probs)
    text = _llm_antwort(query, hits, verlauf)
    if option == "B":
        text += entscheid_hinweis(hits)
    return text, (option, probs)


def entscheid_zeile(option, probs):
    """Kontrollzeile fuer die Eval: gewaehlte Option und (nur zur Einsicht) die Verteilung."""
    if probs is None:
        return f"{option} (keine Option unter den top_logprobs -- normal geantwortet)"
    return f"{option} (" + " ".join(f"{o}={probs[o]:.3f}" for o in ENTSCHEID_OPTIONEN) + ")"


# ---------- Wertung ----------
KAT_GETROFFEN    = "getroffen"
KAT_VERFEHLT     = "verfehlt"
KAT_VERWEIGERUNG = "verweigerung"


def _keyword_muster(kw):
    r"""Regex fuer ein Keyword mit Wortgrenzen, soweit die Randzeichen Wortzeichen sind.

    Reines Substring-Matching hat gemessen Falsch-Positive erzeugt: "nicht" steckt
    in "nichts". \b laesst sich aber nicht blind anhaengen -- Keywords wie "50 %"
    oder "#12" beginnen bzw. enden mit Nicht-Wortzeichen, dort wuerde \b nie passen.
    Deshalb Lookarounds nur an den Seiten, an denen ein Wortzeichen steht.
    """
    links  = r"(?<!\w)" if kw[:1].isalnum() or kw[:1] == "_" else ""
    rechts = r"(?!\w)"  if kw[-1:].isalnum() or kw[-1:] == "_" else ""
    # Deutsche Flexion: bei MEHRWORTIGEN Keywords darf das letzte Wort eine Endung
    # tragen ("keine Angabe" trifft auch "keine Angaben"). Gemessen aufgefallen:
    # das Modell verweigert mit "keine Angaben", das Golden Set nennt "keine Angabe",
    # und die reine Wortgrenze erzeugte dadurch ein Falsch-NEGATIV.
    # Bei EINWORTIGEN Keywords bleibt es strikt -- sonst traefe "nicht" wieder
    # "nichts", genau das Falsch-Positiv, das die Wortgrenze beseitigen sollte.
    # Endet das Keyword auf einer Ziffer, bleibt es ebenfalls strikt: Zahlen
    # flektieren nicht, und "2 bis 5" darf nicht "2 bis 555" treffen.
    if rechts and len(kw.split()) > 1 and kw[-1:].isalpha():
        rechts = r"\w{0,3}(?!\w)"
    return links + re.escape(kw) + rechts


def keyword_treffer(keywords, antwort):
    """Welche erwarteten Stichwoerter stehen woertlich (auf Wortgrenze) in der Antwort?

    ACHTUNG, Grundsatz: Das ist ein REGRESSIONSWARNER, kein Korrektheitsmass.
    Der Warner sagt, ob ein erwartetes Stichwort vorkommt. Er kann nicht sagen,
    ob eine Antwort richtig ist -- und schon gar nicht, ob eine falsch ist. Eine
    faktenfreie Antwort kann Stichwoerter treffen, eine korrekt umformulierte
    Antwort kann sie verfehlen. Wer aus dieser Zahl "keine einzige falsch" liest,
    liest etwas, das dieses Skript nicht erhebt.
    """
    return [k for k in (keywords or []) if k and re.search(_keyword_muster(k), antwort, re.IGNORECASE)]


def bewerte_retrieval(frage, abgerufene_seiten):
    """Dreiteilung: getroffen / verfehlt / Verweigerungsfrage.

    Die Zuordnung haengt AUSSCHLIESSLICH an der Frage selbst -- nie an DROP_TYPES,
    SOURCE, CHUNK_SIZE oder irgendeiner anderen Stellschraube des Laufs. Vorher
    hing sie am Frage-Typ gegen DROP_TYPES; gemessen hat DROP_TYPES=falle damit
    die Quote von 5/9 auf 5/7 gehoben, ohne einen einzigen Chunk aus dem Index zu
    nehmen, und DROP_TYPES=fakt,falle,flavor,tabelle meldete 0/0 ohne Warnung.

    Verweigerungsfragen (erwartet_verweigerung: true im Golden Set) sind eine
    eigene Kategorie, kein stiller Abzug vom Nenner: bei ihnen ist Verweigern die
    richtige Antwort, eine Retrieval-Quote ist auf sie nicht anwendbar.
    """
    if frage.get("erwartet_verweigerung"):
        return KAT_VERWEIGERUNG
    erwartete = frage.get("seiten") or []
    if not erwartete:
        raise KonfigFehler(
            f"Frage {frage.get('id', '?')} hat weder 'seiten' noch "
            "'erwartet_verweigerung': true. Damit ist unklar, was sie messen soll, "
            "und sie wuerde still aus dem Nenner fallen. Golden Set ergaenzen."
        )
    return KAT_GETROFFEN if any(s in abgerufene_seiten for s in erwartete) else KAT_VERFEHLT


# Verweigerungs-Saetze des Prompts v2 (Regel 6); der zweite ist auch der feste Text des
# Entscheidungsschritts bei C (ENTSCHEID_NICHTS). Bei Verweigerungsfragen zaehlen sie als
# Signalwort, auch wenn das Golden Set sie nicht als Keyword nennt -- sonst wuerde v2 im
# Verweigerungs-Indiz schlechter aussehen, nur weil es anders verweigert. Weiter ein Indiz,
# kein Urteil. Nur fuer Verweigerungsfragen: bei allen anderen ist Verweigern keine Antwort.
VERWEIGERUNGS_SAETZE = ("In den gefundenen Stellen steht das nicht eindeutig",
                        "In den gefundenen Stellen steht dazu nichts")


def bewerte_frage(frage, abgerufene_seiten, antwort):
    """Ein Wertungssatz pro Frage. Liest keine Umgebungsvariablen."""
    kategorie = bewerte_retrieval(frage, abgerufene_seiten)
    treffer = keyword_treffer(frage.get("keywords"), antwort)
    if kategorie == KAT_VERWEIGERUNG:
        treffer += [k for k in keyword_treffer(VERWEIGERUNGS_SAETZE, " ".join(antwort.split())) if k not in treffer]
    return {
        "id": frage.get("id"),
        "typ": frage.get("typ"),
        "kategorie": kategorie,
        "erwartete_seiten": list(frage.get("seiten") or []),
        "abgerufene_seiten": list(abgerufene_seiten),
        "keywords_getroffen": treffer,
    }


def fasse_zusammen(saetze):
    """Aggregat mit ausgeschriebenen Nennern -- keine Quote ohne Bezugsgroesse."""
    verweigerung = [s for s in saetze if s["kategorie"] == KAT_VERWEIGERUNG]
    getroffen    = [s for s in saetze if s["kategorie"] == KAT_GETROFFEN]
    verfehlt     = [s for s in saetze if s["kategorie"] == KAT_VERFEHLT]
    return {
        "fragen": len(saetze),
        "retrieval_nenner": len(getroffen) + len(verfehlt),
        "getroffen": len(getroffen),
        "verfehlt": len(verfehlt),
        "verweigerungsfragen": len(verweigerung),
        "verweigerung_signal": sum(1 for s in verweigerung if s["keywords_getroffen"]),
        "kw_nenner": len(saetze),
        "kw_treffer": sum(1 for s in saetze if s["keywords_getroffen"]),
    }


def formatiere_zusammenfassung(z):
    """Beide Metriken mit explizitem Nenner und ehrlichem Etikett."""
    return [
        "== Zusammenfassung ==",
        f"Fragen im Golden Set: {z['fragen']}",
        f"  davon in der Retrieval-Wertung (erwartete Fundstelle vorhanden): {z['retrieval_nenner']}",
        f"  davon Verweigerungsfragen (Verweigern IST die richtige Antwort):  {z['verweigerungsfragen']}",
        "",
        f"Retrieval, erwartete Seite unter top_k={TOP_K}:",
        f"  getroffen : {z['getroffen']}/{z['retrieval_nenner']}",
        f"  verfehlt  : {z['verfehlt']}/{z['retrieval_nenner']}",
        f"  Nenner {z['retrieval_nenner']} haengt allein am Golden Set und aendert sich mit keiner Stellschraube.",
        "",
        f"Verweigerungsfragen: {z['verweigerungsfragen']}/{z['fragen']} -- nicht Teil der Retrieval-Quote.",
        f"  mit Verweigerungs-Signalwort in der Antwort: {z['verweigerung_signal']}/{z['verweigerungsfragen']}",
        "  Das ist ein Indiz, kein Urteil: ob tatsaechlich korrekt verweigert wurde,",
        "  entscheidet nur der Mensch beim Lesen der Antworten.",
        "",
        f"Keyword-Regressionswarner: {z['kw_treffer']}/{z['kw_nenner']} Fragen mit mindestens einem Stichworttreffer.",
        "  KEIN Korrektheitsmass. Der Warner prueft nur, ob ein erwartetes Stichwort",
        "  woertlich vorkommt. Er erkennt keine falsche Antwort und belegt kein",
        "  'keine einzige falsch' -- diese Kategorie erhebt das Skript nicht.",
    ]


PRAXIS_TYPEN = ("ablauf", "kette")


def fasse_je_typ(saetze):
    """{typ: fasse_zusammen(saetze dieses Typs)} in der Reihenfolge des ersten Auftretens."""
    je_typ = {}
    for s in saetze:
        je_typ.setdefault(s.get("typ") or "?", []).append(s)
    return {t: fasse_zusammen(v) for t, v in je_typ.items()}


def formatiere_je_typ(saetze):
    """Aufschluesselung der Retrieval-Wertung je Typ -- nur, wenn Praxis-Typen (ablauf/kette)
    vorkommen; ein reines Faktenset behaelt genau seine bisherige Ausgabe."""
    if not any(s.get("typ") in PRAXIS_TYPEN for s in saetze):
        return []
    z = ["", "== je Typ (Retrieval) =="]
    for t, k in fasse_je_typ(saetze).items():
        z.append(f"  {t:<12} Fragen {k['fragen']:>3}  getroffen {k['getroffen']}/{k['retrieval_nenner']}"
                 f"  verfehlt {k['verfehlt']}/{k['retrieval_nenner']}  Verweigerungsfragen {k['verweigerungsfragen']}")
    return z


# ---------- Migration: alte Einzeldatei -> data/<spiel_id>/ ----------
def _schreibe_oder_pruefe(pfad, inhalt):
    """Neu schreiben oder -- falls schon da -- nur bestaetigen, dass es dasselbe ist.

    Nie ueberschreiben: eine abweichende Datei im Spielverzeichnis ist ein
    neuerer Stand (z.B. nach classify.py) und kein Migrationsrest.
    """
    if os.path.exists(pfad):
        with open(pfad, encoding="utf-8") as f:
            if f.read() == inhalt:
                return "unveraendert"
        raise KonfigFehler(f"{pfad} existiert schon mit anderem Inhalt -- nicht ueberschrieben. "
                           "Zum erneuten Migrieren die Datei vorher selbst entfernen.")
    with open(pruefe_schreibziel(pfad), "w", encoding="utf-8") as f:
        f.write(inhalt)
    return "geschrieben"


def migriere(quelle, name, spiel_id=None, sprache="de", aliase=None, quelle_pdf=None,
             golden=None, data_dir=None):
    """Einzeldatei knowledge.jsonl (+ golden_set.json) in data/<spiel_id>/ ueberfuehren.

    Kopiert, verschiebt nicht: die alte Datei bleibt liegen, der alte Weg (und eine
    Pipe, die sie noch gemountet hat) funktioniert weiter. Inhalt und Reihenfolge
    jedes Eintrags bleiben, dazu kommen nur 'spiel' und 'spiel_id' -- deshalb
    liefert der Index danach dieselben Chunks in derselben Folge.
    """
    roh = lies_jsonl(quelle)
    if not roh:
        raise KonfigFehler(f"{quelle} ist leer.")
    for c in roh:
        chunk_seite(c)   # ohne 'seite' keine zitierfaehige Fundstelle -> erst neu einlesen
    spiel_id = pruefe_spiel_id(spiel_id or spiel_slug(name))
    fremd = sorted({c["spiel_id"] for c in roh if c.get("spiel_id") not in (None, spiel_id)})
    if fremd:
        raise KonfigFehler(f"{quelle} enthaelt Chunks anderer Spiele: {fremd}.")
    meta = lege_spiel_an(name, spiel_id, sprache, aliase, quelle_pdf, data_dir)
    felder = spiel_felder(meta)
    zeilen = "".join(json.dumps({**c, **felder}, ensure_ascii=False) + "\n" for c in roh)
    ergebnis = {"knowledge.jsonl": _schreibe_oder_pruefe(knowledge_pfad(spiel_id, data_dir), zeilen)}
    if golden:
        with open(golden, encoding="utf-8") as f:
            gs = json.load(f)
        if gs.get("spiel_id") not in (None, spiel_id):
            raise KonfigFehler(f"{golden} gehoert zu {gs['spiel_id']!r}, nicht zu {spiel_id!r}.")
        gs = {"spiel_id": spiel_id, **{k: v for k, v in gs.items() if k != "spiel_id"}}
        ergebnis["golden_set.json"] = _schreibe_oder_pruefe(
            os.path.join(spiel_verzeichnis(spiel_id, data_dir), "golden_set.json"),
            json.dumps(gs, ensure_ascii=False, indent=2) + "\n")
    return spiel_id, len(roh), ergebnis


def cmd_migriere(args):
    """python rag.py migriere --spiel NAME [--spiel-id ID] [--sprache de] [--aliase "a,b"]
                             [--quelle knowledge.jsonl] [--golden golden_set.json] [--pdf heft.pdf]"""
    basis = os.path.dirname(os.path.abspath(__file__))
    rest, opt = spiel_argumente(args)
    extra = {"--quelle": os.environ.get("KNOWLEDGE_JSONL") or os.path.join(basis, "knowledge.jsonl"), "--pdf": None,
             "--golden": os.environ.get("GOLDEN_SET") or os.path.join(basis, "golden_set.json")}
    i = 0
    while i < len(rest):
        if rest[i] in extra and i + 1 < len(rest):
            extra[rest[i]] = rest[i + 1]
            i += 2
        else:
            raise KonfigFehler(f"Unbekanntes Argument {rest[i]!r}. {cmd_migriere.__doc__}")
    if not opt or not opt.get("name"):
        raise KonfigFehler(f"--spiel NAME fehlt. {cmd_migriere.__doc__}")
    golden = extra["--golden"] if os.path.exists(extra["--golden"]) else None
    sid, n, erg = migriere(extra["--quelle"], opt["name"], opt.get("spiel_id"), opt.get("sprache") or "de",
                           opt.get("aliase"), extra["--pdf"], golden)
    print(f"{n} Eintraege aus {extra['--quelle']} -> data/{sid}/  ({erg})")
    if golden is None:
        print(f"Kein Golden Set unter {extra['--golden']} -- data/{sid}/golden_set.json von Hand anlegen.")
    print(f"Die alte Datei bleibt liegen. Weiter mit:\n  python rag.py index {sid}\n"
          f"  python rag.py vergleiche {sid}     # alter gegen neuen Weg, ohne LLM")


def cmd_vergleiche(args):
    """python rag.py vergleiche <spiel_id> [--quelle knowledge.jsonl]

    Regressionspruefung mit ECHTEN Embeddings, ohne LLM: fuer jede Frage des
    Golden Sets Top-k ueber den alten In-Memory-Weg (Einzeldatei) und ueber den
    Index. Misst mit, ob Ollama batch-unabhaengig einbettet -- der Index bettet in
    Stuecken von EMBED_BATCH und inklusive gefilterter Typen ein, der alte Weg in
    einem Aufruf ohne sie. Exit-Code 1 bei jeder Abweichung in der Rangfolge.
    """
    if not args:
        raise KonfigFehler(cmd_vergleiche.__doc__)
    sid = loese_spiel(args[0])
    quelle = os.environ.get("KNOWLEDGE_JSONL") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge.jsonl")
    if "--quelle" in args[1:-1]:
        quelle = args[args.index("--quelle") + 1]
    drop = drop_fuer_index()
    gs = lade_golden_set(sid)
    if not os.path.exists(quelle):
        raise KonfigFehler(f"Quelle des alten Wegs {quelle} fehlt (Symlink kaputt?). --quelle angeben.")
    roh = lies_jsonl(quelle)
    alt_chunks = baue_knowledge_chunks(roh, drop) if roh else []
    if not alt_chunks:
        raise KonfigFehler(f"Alter Weg ohne Chunks: {quelle} (-> {os.path.realpath(quelle)}) hat {len(roh)} "
                           f"Eintraege, nach DROP_TYPES={','.join(sorted(drop)) or '-'} bleibt keiner.")
    alt_embs = l2norm(embed([c["text"] for c in alt_chunks]))
    aktualisiere_index([sid], ausgabe=lambda *_: None)
    con = oeffne_index()
    try:
        neu_chunks, neu_embs = lade_spiel(con, sid, drop)
        print(f"{_konfig_zeile('vergleich')}  hybrid={HYBRID}{'  ohne_doppel=True' if OHNE_DOPPEL else ''}")
        print(f"alt: {len(alt_chunks)} Chunks aus {quelle} (-> {os.path.realpath(quelle)})   "
              f"neu: {len(neu_chunks)} Chunks aus dem Index\n")
        abweichend, max_diff = [], 0.0
        for f in gs["fragen"]:
            alt = retrieve(f["frage"], alt_chunks, alt_embs)
            neu = retrieve(f["frage"], neu_chunks, neu_embs, spiel_id=sid, index=con)
            gleich = [(h["seite"], h["text"]) for h, _ in alt] == [(h["seite"], h["text"]) for h, _ in neu]
            diff = max((abs(a - b) for (_, a), (_, b) in zip(alt, neu)), default=0.0)
            max_diff = max(max_diff, diff)
            if not gleich:
                abweichend.append(f["id"])
            print(f"[{f['id']}] {'gleich    ' if gleich else 'ABWEICHEND'} max|dScore|={diff:.2e}  "
                  f"alt={[h['seite'] for h, _ in alt]} neu={[h['seite'] for h, _ in neu]}")
    finally:
        con.close()
    print(f"\n{len(gs['fragen']) - len(abweichend)}/{len(gs['fragen'])} Fragen mit identischer Top-{TOP_K}-Folge, "
          f"max|dScore| ueber alle {max_diff:.2e}")
    if abweichend:
        print(f"ABWEICHEND: Fragen {abweichend}")
        sys.exit(1)


# ---------- Modi ----------
def cmd_index(args):
    """python rag.py index [spiel_id ...|--alle] -- nur Geaendertes wird neu eingebettet."""
    ids = [loese_spiel(a) for a in args if a != "--alle"]
    print(f"Index {INDEX_PATH}  Konfiguration {index_konfig()}")
    aktualisiere_index(ids or None)


def ask_argumente(args):
    """(spiel oder None, Frage) aus `ask [--spiel X | --spiel=X] Frage...` -- --spiel an beliebiger Stelle."""
    spiel, rest, i = None, [], 0
    while i < len(args):
        a = args[i]
        if a == "--spiel":
            if i + 1 >= len(args):
                raise KonfigFehler("--spiel braucht einen Wert (Name oder spiel_id).")
            spiel, i = args[i + 1], i + 2
            continue
        if a.startswith("--spiel="):
            spiel = a.split("=", 1)[1]
        else:
            rest.append(a)
        i += 1
    if not " ".join(rest).strip():
        raise KonfigFehler("Keine Frage angegeben.")
    return spiel, " ".join(rest)


def cmd_ask(query, spiel=None):
    """spiel: Name, Alias oder spiel_id -- dieselbe Zuordnung wie in der Pipe."""
    spiel_id = None if spiel is None else loese_spiel(spiel)
    if spiel_id is None:
        chunks, embs = build_index()
        hits = retrieve(query, chunks, embs)
    else:
        aktualisiere_index([spiel_id], ausgabe=lambda *_: None)   # nur Geaendertes wird eingebettet
        con = oeffne_index()
        try:
            hits = retrieve(query, spiel_id=spiel_id, index=con)
        finally:
            con.close()
    print(answer(query, hits))
    if ist_buecher_treffer(hits):
        # Ergaenzungs-Haeppchen: "<Fundstelle> Ergänzung (<score>)", alle anderen wie bisher (REQ-ERGMB-10)
        print("\nAbgerufen: " + "; ".join(f"{fundstelle(h)}{ergaenzungs_zusatz(h)} ({s:.3f})" for h, s in hits))
        return
    # Ergaenzungs-Haeppchen tragen "Ergänzung" an der Seite, alle anderen Eintraege wie bisher (REQ-ERG-9)
    print("\nAbgerufen:", [(h["doc"], f"S.{h['seite']}" + (f" {ERGAENZUNG_KENNZEICHEN}" if ist_ergaenzung(h) else ""),
                            round(s, 3)) for h, s in hits])


def _konfig_zeile(quelle):
    system_prompt()   # unbekannte PROMPT_VERSION bricht ab, bevor die Zeile etwas anderes behauptet
    return (f"Config: chunk={CHUNK_SIZE}/{CHUNK_OVERLAP}  top_k={TOP_K}  rerank={RERANK}"
            f"{'(' + RERANK_MODEL + ', cand=' + str(CANDIDATES) + ')' if RERANK else ''}"
            f"  embed={EMBED_MODEL}  llm={LLM_MODEL}  think={THINK}"
            f"{'  prompt=' + PROMPT_VERSION if PROMPT_VERSION != 'v1' else ''}"
            f"{'  entscheidung=1' if entscheidung_an() else ''}"
            f"  source={quelle}  drop_types={os.environ.get('DROP_TYPES', '') or '-'}")


# ---------- Ketten (Praxisfragen, typ "kette") ----------
# Wie die Open-WebUI-Pipe: Retrieval nur auf der jeweils letzten Nachricht, das Antwortmodell
# bekommt den Verlauf (fruehere Fragen und die eigenen Antworten OHNE Hinweis/Fusszeile) zwischen
# Systemprompt und Quellen-Frage (setze_verlauf_ein).
_HINWEIS_IM_VERLAUF = re.compile(r"(?:\n\n)?" + re.escape(ENTSCHEID_TEILWEISE) + r"[^\n]*\s*\Z")


def verlauf_antwort(text):
    """Eigene Antwort, wie sie in den Verlauf kommt: ohne den Hinweis des Entscheidungsschritts (B).

    Die Pipe entfernt ihn (openwebui_pipe.ohne_fusszeile) samt Fusszeile; der Eval erzeugt keine
    Fusszeile. test_ketten.py haelt beide Wege gegeneinander.
    """
    return _HINWEIS_IM_VERLAUF.sub("", text)


def fruehere_fragen(frage):
    """Nutzerfragen VOR der letzten Nachricht einer Golden-Set-Frage (leer ohne "verlauf").

    Das Golden Set fuehrt die letzte Frage auch als letztes Element von "verlauf"; sie ist die
    Frage selbst, kein frueherer Wortwechsel.
    """
    verlauf = list(frage.get("verlauf") or [])
    if verlauf and verlauf[-1] == frage.get("frage"):
        verlauf.pop()
    return verlauf


_PRAEP = frozenset({"in", "im", "bei", "beim", "fuer", "zu", "zum", "von", "vom", "aus"})   # nach chat_norm


_STRICH = "-\u2010\u2013"


def _naht(links, rechts):
    """Setzt zwei Textstuecke an der Stelle einer entfernten Nennung zusammen (REQ-SON-3 (b) bis (d)); nur die
    Naht wird bereinigt, jedes Zeichen weiter weg bleibt, wie es war."""
    rechts = re.sub(r"^['\u2019]s\b", "", rechts)                  # (c) Apostroph-s der Nennung
    if links and links[-1] in _STRICH:                              # (b) Bindestrich, der die Nennung bindet
        links = links[:-1]
    if rechts and rechts[0] in _STRICH:
        rechts = rechts[1:]
    links, rechts = links.rstrip(), rechts.lstrip()                 # (d) Leerraum an der Naht
    if not links:                                                   # haengende Trenner vorn
        return rechts.lstrip(",;:" + _STRICH + " \t\r\n")
    abschluss = re.fullmatch(r"[,;:]*([?!.]?)", rechts)
    if abschluss:                                                   # haengendes , ; : am Ende (links wie rechts)
        rechts = abschluss.group(1)
        if links[-1] in ",;:":
            links = links[:-1].rstrip()
    if rechts and rechts[0] in ",;:" and links[-1] == rechts[0]:    # zwei gleiche Trenner -> einer
        rechts = rechts.lstrip(rechts[0]).lstrip()
        return links + (" " + rechts if rechts and rechts[0] not in ",.;:?!" else rechts)
    if not rechts or rechts[0] in ",.;:?!":                         # kein Leerraum vor Satzzeichen
        return links + rechts
    return links + " " + rechts


# Einleitung, die ohne den Spielnamen nichts mehr sagt (REQ-SON-15). Ganze Teilsaetze, keine Wortliste:
# "Wir spielen zu dritt Stonesaga." traegt Inhalt und bleibt.
_EINLEITUNG = re.compile(
    r"(?:(?:und )?(?:jetzt |nun |diesmal )?(?:geht es|geht's|gehts) (?:jetzt |nun )?um|es geht (?:jetzt |nun |diesmal |hier )?um"
    r"|(?:ich )?hab(?:e)? (?:mal |noch |da )?(?:eine|ne|'ne) (?:kurze )?frage|(?:eine |kurze |ne )?frage"
    r"|(?:wir|ich) spielen? ?(?:gerade|grade|heute|jetzt|nun)?|thema)", re.I)


def _mit_einleitung(frage, a, b):
    """(a, b) der Nennung, erweitert um den Teilsatz darum, wenn er nur einleitet ("Es geht um <Spiel>.")."""
    start = max((m.end() for m in re.finditer(r"[.!?\n]", frage[:a])), default=0)
    if not _EINLEITUNG.fullmatch(" ".join(frage[start:a].split())):
        return a, b
    ende = re.match(r"[ \t]*(?:[.,:;!]+|\s[-\u2010\u2013]\s|\n|\Z)", frage[b:])
    return (start, b + ende.end()) if ende else (a, b)


def suchanfrage(frage, verlauf, spiel=None, wb=None):
    """Die Suchanfrage aus letzter Frage und bisherigem Verlauf (Nachrichten-Liste) -- so sucht die Pipe, so
    sucht der Eval (REQ-SON-1 bis -6).

    Ist `spiel` gewaehlt und `wb` mit Markierung, fallen alle Nennungen dieses Spiels weg (dieselbe Regel wie
    chat_nennungen, REQ-SON-2), samt einer Praeposition direkt davor, einem Bindestrich an der Nahtstelle,
    einem Apostroph-s danach und haengenden Trennern (REQ-SON-3). Leitet der Teilsatz um die Nennung nur ein
    ("Es geht um <Spiel>."), faellt er ganz weg (REQ-SON-15). Sonst bleibt jedes Zeichen. Bleibt kein Wort
    uebrig, ist die Suchanfrage die unveraenderte Frage (REQ-SON-5). Ohne Nennung, ohne Spiel oder ohne
    Markierung ist sie byte-gleich zur Frage (REQ-SON-1, -6). `verlauf` ist die Stelle fuer das spaetere
    Umformulieren ("condense question"); hier noch nicht ausgewertet.
    """
    if spiel is None or not getattr(wb, "markiert", None):
        return frage
    ws, treffer = _nennstellen(frage, wb)
    spannen = []
    for i, j, bleiben in treffer:
        if spiel not in bleiben:
            continue
        a, b = ws[i][0], ws[j][1]
        if i > 0 and ws[i - 1][2] in _PRAEP and frage[ws[i - 1][1]:a].strip() == "":
            a = ws[i - 1][0]
        spannen.append(_mit_einleitung(frage, a, b))
    if not spannen:
        return frage
    spannen.sort()
    teile, pos = [], 0
    for a, b in spannen:
        if a < pos:                            # ueberlappend (gleiche Wortfolge doppelt) -> zusammenfassen
            pos = max(pos, b)
            continue
        teile.append(frage[pos:a])
        pos = b
    teile.append(frage[pos:])
    rest = teile[0]
    for teil in teile[1:]:
        rest = _naht(rest, teil)
    if not _WORT.search(rest):
        return frage
    return rest


# ---------- Hoerfehler der Spracherkennung ("Fision" statt "Fischen") ----------
_HAUPTWORT = re.compile(r"[^\W\d_]{4,}")


def lautcode(wort):
    """Koelner Phonetik: gleich klingende deutsche Woerter bekommen denselben Zifferncode ("Fision", "Fischen": 386)."""
    w = wort.lower().replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "s").replace("ph", "f")
    w = re.sub(r"[^a-z]", "", w)
    fest = {**dict.fromkeys("aeijouy", "0"), **dict.fromkeys("bp", "1"), **dict.fromkeys("fvw", "3"),
            **dict.fromkeys("gkq", "4"), "l": "5", **dict.fromkeys("mn", "6"), "r": "7", **dict.fromkeys("sz", "8")}
    code = []
    for i, c in enumerate(w):
        vor, nach = w[i - 1:i], w[i + 1:i + 2]
        if c == "h":
            continue
        if c in "dt":
            code.append("8" if nach and nach in "csz" else "2")
        elif c == "x":
            code.append("8" if vor and vor in "ckq" else "48")
        elif c == "c":
            hart = nach and nach in ("ahkloqrux" if i == 0 else "ahkoqux")
            code.append("4" if hart and not (vor and vor in "sz") else "8")
        else:
            code.append(fest[c])
    code = re.sub(r"(.)\1+", r"\1", "".join(code))
    return code[:1] + code[1:].replace("0", "")


def wortschatz(con, konfig=None):
    """Alle Woerter (klein, ab 4 Buchstaben) aller Hefte im Index: was hier steht, ist kein Hoerfehler."""
    konfig = konfig or index_konfig()
    return {w.lower() for (t,) in con.execute("SELECT text FROM chunks WHERE konfig=?", (konfig,))
            for w in _HAUPTWORT.findall(t)}


def hoerfehler(frage, chunks, schatz):
    """[(gehoert, gemeint)]: Hauptwoerter der Frage, die in keinem Heft stehen, aber genau wie EIN Wort aus den
    Ueberschriften dieses Hefts klingen. Nur fuer deutsche Hefte und gesprochene Fragen.

    Im Zweifel nichts: mehrere gleich klingende Ueberschriftwoerter, ein kurzer Code oder das erste Wort des Satzes
    (immer gross geschrieben) werden nicht ersetzt. Gemessen an 534 echten und erdachten Fragen: eine Ersetzung,
    "Fision" -> "Fischen", keine falsche."""
    verdacht = [m.group() for m in _HAUPTWORT.finditer(frage)
                if m.group()[0].isupper() and frage[:m.start()].strip() and m.group().lower() not in schatz]
    if not verdacht:
        return []
    klang = {}
    for titel in {t for c in chunks for t in c.get("abschnittspfad") or ()}:
        for w in _HAUPTWORT.findall(titel):
            klang.setdefault(lautcode(w), set()).add(w.capitalize())
    aus = []
    for wort in dict.fromkeys(verdacht):
        code = lautcode(wort)
        gemeint = klang.get(code, ())
        if len(code) >= 3 and len(gemeint) == 1:
            aus.append((wort, next(iter(gemeint))))
    return aus


def antworte_frage(f, suche, spiel=None, wb=None):
    """Eine Golden-Set-Frage beantworten: {"hits", "antwort", "entscheid", "verlauf"}.

    Ohne "verlauf" genau ein Retrieval und ein answer() wie bisher. Bei einer Kette werden die
    frueheren Nutzerfragen der Reihe nach vom System selbst beantwortet (Retrieval auf der jeweils
    letzten Nachricht, Antwort mit dem bis dahin aufgebauten Verlauf); "verlauf" im Ergebnis
    protokolliert diese Zwischenschritte. Bewertet wird allein die letzte Antwort.

    spiel/wb (REQ-SON-10): das gewaehlte Spiel und das Woerterbuch mit Markierung aus dem Index; jede Suche
    laeuft ueber suchanfrage(q, nachrichten, spiel, wb). answer und der Entscheidungsschritt bekommen die
    Frage unveraendert.
    """
    global LETZTER_ENTSCHEID
    nachrichten, zwischen = [], []
    for q in fruehere_fragen(f):
        hits = suche(suchanfrage(q, nachrichten, spiel, wb))
        LETZTER_ENTSCHEID = None
        ans = answer(q, hits, nachrichten) if nachrichten else answer(q, hits)
        zwischen.append({"frage": q, "antwort": ans, "abgerufen": [h["seite"] for h, _ in hits],
                         "scores": [round(float(s), 4) for _, s in hits],
                         "entscheid": LETZTER_ENTSCHEID if entscheidung_an() else None})
        nachrichten = nachrichten + [{"role": "user", "content": q},
                                     {"role": "assistant", "content": verlauf_antwort(ans)}]
    hits = suche(suchanfrage(f["frage"], nachrichten, spiel, wb))
    LETZTER_ENTSCHEID = None
    ans = answer(f["frage"], hits, nachrichten) if nachrichten else answer(f["frage"], hits)
    return {"hits": hits, "antwort": ans, "verlauf": zwischen,
            "entscheid": LETZTER_ENTSCHEID if entscheidung_an() else None}


GOLDEN_STANDARD = "golden_set.json"


def golden_datei():
    """Name der Golden-Set-Datei im Spielordner: Umgebungsvariable GOLDEN_DATEI, sonst golden_set.json.

    Nur ein Dateiname -- kein Pfad, damit der Eval nie ausserhalb des Spielordners liest.
    """
    name = os.environ.get("GOLDEN_DATEI") or GOLDEN_STANDARD
    if os.path.basename(name) != name or name in (".", ".."):
        raise KonfigFehler(f"GOLDEN_DATEI={name!r} muss ein reiner Dateiname im Spielordner sein.")
    return name


def cmd_eval(golden_set_pfad=None):
    # Pfad als Parameter, damit der komplette Wertungsdurchlauf mit einem
    # Beispiel-Golden-Set testbar ist (siehe test_wertung.py, TestCmdEval).
    gs = json.load(open(golden_set_pfad
                        or os.environ.get("GOLDEN_SET")
                        or os.path.join(os.path.dirname(__file__), "golden_set.json")))
    chunks, embs = build_index()
    print(_konfig_zeile(os.environ.get('SOURCE', 'pdf')))
    print(f"Index: {len(chunks)} Chunks aus {len(set(c['doc'] for c in chunks))} PDF(s)\n")
    saetze = werte_fragen(gs["fragen"], lambda frage: retrieve(frage, chunks, embs))
    for zeile in formatiere_zusammenfassung(fasse_zusammen(saetze)):
        print(zeile)


def lade_golden_set(spiel_id, data_dir=None):
    """data/<spiel_id>/golden_set.json -- muss sich ausdruecklich zu diesem Spiel bekennen.

    Ein Golden Set ohne oder mit fremder spiel_id ist ein Kopierfehler: seine
    Seitenzahlen wuerden gegen ein anderes Heft gewertet.
    """
    pfad = os.path.join(spiel_verzeichnis(spiel_id, data_dir), golden_datei())
    if not os.path.exists(pfad):
        raise KonfigFehler(f"{pfad} fehlt -- ohne Golden Set keine Eval fuer {spiel_id!r}.")
    with open(pfad, encoding="utf-8") as f:
        gs = json.load(f)
    if gs.get("spiel_id") != spiel_id:
        raise KonfigFehler(f"{pfad}: Feld 'spiel_id' ist {gs.get('spiel_id')!r}, erwartet {spiel_id!r}.")
    if os.path.exists(os.path.join(spiel_verzeichnis(spiel_id, data_dir), "spiel.json")):
        meta = lies_spiel(spiel_id, data_dir)
        if ist_mehrbuch(meta):
            pruefe_golden_buecher(gs, meta, pfad)
    return gs


def pruefe_golden_buecher(gs, meta, pfad):
    """Golden Set eines Mehr-Buecher-Bestands: jede erwartete Fundstelle ist {"buch_id", "seite"} mit
    deklariertem Buch -- eine Seite ohne Buch wuerde gegen ein beliebiges Buch gewertet (REQ-MB-7)."""
    ids = {b["buch_id"] for b in pruefe_buecher(meta)}
    for f in gs.get("fragen") or []:
        for s in f.get("seiten") or []:
            fremd = sorted(set(s) - {"buch_id", "seite"}) if isinstance(s, dict) else []
            if fremd:
                raise KonfigFehler(
                    f"{pfad}: Frage {f.get('id', '?')}: Fundstelle {s!r} hat unbekannte Schluessel {fremd} -- erlaubt "
                    "sind nur buch_id und seite (ein Zusatzschluessel wuerde nie treffen).")
            if not (isinstance(s, dict) and s.get("buch_id") in ids and isinstance(s.get("seite"), int)
                    and not isinstance(s.get("seite"), bool)):
                raise KonfigFehler(
                    f"{pfad}: Frage {f.get('id', '?')} nennt die Fundstelle {s!r}. In einem Mehr-Buecher-Bestand "
                    "ist jede erwartete Fundstelle {\"buch_id\": <deklariertes Buch>, \"seite\": <gedruckte Seite>}.")


def _woerterbuch_aus_index(con):
    """(Woerterbuch mit Markierung "im_freitext", {spiel_id: Name}) aus dem Index -- derselbe Weg wie die Pipe
    (spiele_im_index -> katalog_aus_index -> chat_woerterbuch); der Name ist der des Index (REQ-SON-10, A7)."""
    spiele = spiele_im_index(con)
    katalog, _ = katalog_aus_index(spiele)
    wb = chat_woerterbuch(katalog, {s["name"] for s in spiele if s.get("im_freitext")})
    return wb, {s["spiel_id"]: s["name"] for s in spiele}


def cmd_eval_spiel(spiel_id, data_dir=None):
    """Golden Set eines Spiels gegen den Index -- dieselbe Wertung wie cmd_eval."""
    gs = lade_golden_set(spiel_id, data_dir)
    aktualisiere_index([spiel_id], data_dir=data_dir, ausgabe=lambda *_: None)
    con = oeffne_index()
    try:
        chunks, embs = lade_spiel(con, spiel_id, drop_fuer_index())
        name = lies_spiel(spiel_id, data_dir)["name"]
        wb, namen = _woerterbuch_aus_index(con)    # mit Markierung und Index-Name, wie die Pipe (REQ-SON-10)
        name = namen.get(spiel_id, name)
        print(_konfig_zeile("index") + f"  hybrid={HYBRID}{'  ohne_doppel=True' if OHNE_DOPPEL else ''}"
              + (f"  golden={golden_datei()}" if golden_datei() != GOLDEN_STANDARD else ""))
        print(f"Spiel: {name} ({spiel_id})  Index: {len(chunks)} Chunks\n")
        saetze = werte_fragen(gs["fragen"],
                              lambda frage: retrieve(frage, chunks, embs, spiel_id=spiel_id, index=con),
                              spiel=name, wb=wb)
    finally:
        con.close()
    for zeile in formatiere_zusammenfassung(fasse_zusammen(saetze)) + formatiere_je_typ(saetze):
        print(zeile)
    return saetze


def cmd_eval_spiele(args, data_dir=None):
    """rag.py eval <spiel_id ...> | --alle. Bei mehreren Spielen zusaetzlich ein Gesamtblock.

    --alle nimmt nur Spiele mit golden_set.json und NENNT die uebrigen -- ein
    stilles Auslassen saehe aus wie Abdeckung, die es nicht gibt.
    """
    if "--alle" in args:
        alle = liste_spiele(data_dir)
        ids = [s for s in alle
               if os.path.exists(os.path.join(spiel_verzeichnis(s, data_dir), golden_datei()))]
        ohne = [s for s in alle if s not in ids]
        if ohne:
            print(f"Ohne Golden Set, nicht gewertet: {', '.join(ohne)}\n")
        if not ids:
            raise KonfigFehler(f"Kein Spiel unter data/ hat ein {golden_datei()}.")
    else:
        ids = [loese_spiel(a, data_dir) for a in args]
    alle_saetze = []
    for sid in ids:
        print(f"==================== {sid} ====================")
        alle_saetze += cmd_eval_spiel(sid, data_dir)
        print()
    if len(ids) > 1:
        print(f"==================== Gesamt ueber {len(ids)} Spiele ====================")
        for zeile in formatiere_zusammenfassung(fasse_zusammen(alle_saetze)) + formatiere_je_typ(alle_saetze):
            print(zeile)
    return alle_saetze


def werte_fragen(fragen, suche, spiel=None, wb=None):
    """Frage fuer Frage: suchen, antworten, werten, ausgeben. suche(frage) -> hits. spiel/wb wie antworte_frage."""
    saetze = []
    for f in fragen:
        erg = antworte_frage(f, suche, spiel, wb)
        hits, ans, entscheid = erg["hits"], erg["antwort"], erg["entscheid"]
        satz = bewerte_frage(f, abgerufene_seiten(hits), ans)
        saetze.append(satz)
        print(f"[{f['id']}] ({f['typ']}) {f['frage']}")
        for z in erg["verlauf"]:
            print(f"    Verlauf  : {z['frage']} -> abgerufen={z['abgerufen']}")
        print(f"    erwartet : {f['erwartet']}")
        if satz["kategorie"] == KAT_VERWEIGERUNG:
            print(f"    Wertung  : Verweigerungsfrage -- Retrieval-Quote nicht anwendbar "
                  f"(abgerufen={satz['abgerufene_seiten']})")
        else:
            print(f"    Wertung  : {satz['kategorie']} (erwartet={satz['erwartete_seiten']} "
                  f"abgerufen={satz['abgerufene_seiten']})")
        print(f"    Keywords : {satz['keywords_getroffen'] or 'KEINE getroffen'}   (Regressionswarner)")
        if entscheid is not None:
            print(f"    Entscheid: {entscheid_zeile(*entscheid)}")
        print(f"    Antwort  : {ans[:280]}")
        print()
    return saetze


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "eval"
    try:
        if mode == "ask" and len(sys.argv) > 2:
            spiel, frage = ask_argumente(sys.argv[2:])
            cmd_ask(frage, spiel)
        elif mode == "index":
            cmd_index(sys.argv[2:])
        elif mode == "eval" and len(sys.argv) > 2:
            cmd_eval_spiele(sys.argv[2:])
        elif mode == "migriere":
            cmd_migriere(sys.argv[2:])
        elif mode == "vergleiche":
            cmd_vergleiche(sys.argv[2:])
        else:
            cmd_eval()
    except KonfigFehler as e:
        print(f"ABBRUCH (Konfiguration): {e}", file=sys.stderr)
        sys.exit(2)
