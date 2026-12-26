#!/usr/bin/env python3
"""
Auto-Router-Ingestion: parst ein PDF mit Docling, klassifiziert jede Seite und
schickt sie automatisch zur passenden Methode:

  - Tabellen-Region        -> LLM-Verbalisierung
  - normaler Text          -> LLM-Verbalisierung
  - Fragment-Seite         -> Vision (Sicherheitsnetz fuer Infografiken, die
                              Docling faelschlich als viele kleine Text-Items labelt);
                              zusammenhaengende Saetze dieser Seite kommen zusaetzlich mit

Ergebnis -> data/<spiel_id>/knowledge.jsonl (jeder Chunk traegt 'spiel' und
'spiel_id'), dazu data/<spiel_id>/spiel.json. Andere Spiele werden nie angefasst.
Laeuft in der Ingest-venv (docling + pymupdf + requests).

    python auto_ingest.py pdfs/brass.pdf --spiel "Brass: Birmingham" --sprache en --aliase "Brass"
    python auto_ingest.py pdfs/fcm.pdf --spiel-id food-chain-magnate --ueberschreiben   # neu einlesen

Ohne --spiel gilt der alte Ein-Spiel-Weg (knowledge.jsonl neben dem Skript) --
dann aber nur, wenn die Datei noch nicht existiert: frueher hat ein zweites
Regelheft das erste still ueberschrieben.

Buch-Weg (Spec ingest-buch): ein Heft als Buch eines Mehr-Buecher-Bestands einlesen,
auch als Doppelseiten (Druckboegen). Bestand und Buchdeklaration stehen vorher von Hand
in spiel.json; das Skript prueft nur und schreibt spiel.json nie.

    python auto_ingest.py [<pdf>] --spiel-id <spiel_id> --buch-id <buch_id> [--ueberschreiben]

Ziel: data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl. Die Seitenzuordnung kommt aus
"seitenzahlen" der Buchdeklaration: labels/versatz (dieselbe Rechnung wie einlesen.py),
seitenfolge (je PDF-Seite [heftseite] oder [links, rechts]) oder faltung
(umschlag-vorn | fortlaufend | einzelseiten).
"""
import sys, os, re, json, base64
from collections import defaultdict
import requests
from docling.document_converter import DocumentConverter
import pymupdf

BASE   = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
import rag  # noqa: E402  (Spiel-Layout: rag.spiel_argumente, rag.bereite_spiel_vor)
import einlesen  # noqa: E402  (Buch-Weg: dieselbe Seitenrechnung _seitenzahlen, atomares Schreiben)
import gliederung  # noqa: E402  (Abschnitte: welche Ueberschrift steht unter welcher)

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
LLM    = os.environ.get("LLM_MODEL", "qwen3:14b")
VMODEL = os.environ.get("VISION_MODEL", "qwen2.5vl:7b")
KNOW   = os.path.join(BASE, "knowledge.jsonl")
DPI    = int(os.environ.get("DPI", 150))
# Seiten mit auffaellig vielen Text-Fragmenten sind wahrscheinlich Infografiken,
# die Docling als Text labelt -> ueber Vision behandeln.
FRAGMENT_THRESHOLD = int(os.environ.get("FRAGMENT_THRESHOLD", 50))
# Auf solchen Seiten steht oft trotzdem Regeltext neben den Bildern. Der Vision-Prompt liest nur Karten ab;
# ohne fliesstext() ging er verloren (gemessen 2026-12-26: 6 von 14 Vision-Seiten in 5 Heften, darunter ein
# ganzer Spielaufbau und alle Aktionen einer Hauptphase).
SATZ_ZEICHEN = 40       # ab hier gilt ein Element als Satz, darunter als Beschriftung
_FUEHRUNGSPUNKTE = re.compile(r"\.{5}|(?:\. ){5}")


def fliesstext(posten):
    """Regeltext einer Vision-Seite aus [(Docling-Label, Text)]: Saetze samt der Ueberschrift darueber.

    Beschriftungen, Werte und Kartentitel (kurz) bleiben weg, sie liest Vision; Verzeichniszeilen mit
    Fuehrungspunkten auch. "" = kein Regeltext."""
    aus, kopf = [], None
    for label, text in posten:
        text = text.strip()
        if _FUEHRUNGSPUNKTE.search(text):
            continue
        if label == "section_header":
            kopf = text                     # gilt bis zur naechsten Ueberschrift, auch ueber Beschriftungen hinweg
        elif len(text) >= SATZ_ZEICHEN:
            aus += [kopf, text] if kopf else [text]
            kopf = None
    return "\n".join(aus)


def verb_prompt(sprache="de"):
    satzsprache = rag.SPRACHEN[sprache][0]
    return ("Formuliere den folgenden Ausschnitt aus einem Brettspiel-Regelheft in "
            f"vollstaendige, eigenstaendige {satzsprache} Saetze um. Uebernimm ALLE Zahlen, "
            "Namen und Werte EXAKT. Erfinde nichts, lass nichts weg. Bei Tabellen: pro "
            "Zeile ein Satz mit Bezeichnung UND Wert. Antworte nur mit dem Text.")


vision_prompt = rag.vision_prompt   # eine Quelle fuer auto_ingest.py und vision_ingest.py


def verbalize(text, sprache="de"):
    r = requests.post(f"{OLLAMA}/api/chat", json={
        "model": LLM,
        "messages": [{"role": "system", "content": verb_prompt(sprache)},
                     {"role": "user", "content": text}],
        "think": False, "stream": False,
    }, timeout=600)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def vision(pdf, pageno, prompt=None, haelfte=None):
    pix = pymupdf.open(pdf)[pageno - 1].get_pixmap(dpi=DPI)
    if haelfte is not None:
        pix = halbes_bild(pix, haelfte)
    b64 = base64.b64encode(pix.tobytes("png")).decode()
    r = requests.post(f"{OLLAMA}/api/generate", json={
        "model": VMODEL, "prompt": prompt or vision_prompt(), "images": [b64], "stream": False,
    }, timeout=600)
    r.raise_for_status()
    return r.json()["response"].strip()


def halbes_bild(pix, haelfte):
    """Linke bzw. rechte Haelfte einer gerenderten Doppelseite, volle Hoehe (REQ-INGB-6).

    Aus dem Bild der ganzen Seite geschnitten, nicht per clip gerendert: ein clip-Rechteck auf der
    Seitenmitte liefert eine Pixelspalte zu viel, und die stammt aus der anderen Haelfte."""
    breite, n, zeile = pix.width, pix.n, pix.stride
    mitte = round(breite / 2)
    x0, x1 = (0, mitte) if haelfte == "links" else (mitte, breite)
    daten = b"".join(pix.samples[r * zeile + x0 * n: r * zeile + x1 * n] for r in range(pix.height))
    return pymupdf.Pixmap(pix.colorspace, x1 - x0, pix.height, daten, pix.alpha)


def _kein_mehrbuch(verz):
    """REQ-INGB-13 (b): ohne --buch-id auf einem Mehr-Buecher-Bestand abbrechen, bevor spiel.json
    angefasst wird -- die knowledge.jsonl daneben wirkt dort nicht (REQ-ERGMB-16)."""
    pfad = os.path.join(verz, "spiel.json")
    if not os.path.exists(pfad):
        return
    try:
        with open(pfad, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return                                   # wie bisher: bereite_spiel_vor meldet es
    if isinstance(meta, dict) and isinstance(meta.get("buecher"), list):
        ids = [str(b.get("buch_id")) for b in meta["buecher"] if isinstance(b, dict)]
        raise rag.KonfigFehler(
            f"{pfad} deklariert Buecher ({', '.join(ids)}) -- ein Mehr-Buecher-Bestand wird je Buch "
            f"eingelesen: --spiel-id {os.path.basename(verz)} --buch-id <buch_id> (ohne --spiel/--sprache/"
            "--aliase). Ohne --buch-id entstuende eine knowledge.jsonl, die der Index nicht liest.")


def ziel(argv):
    """(pdf, Zieldatei, Zusatzfelder je Chunk, meta) -- ein Spiel, ein Verzeichnis."""
    rest, opt = rag.spiel_argumente(argv)
    ueberschreiben = "--ueberschreiben" in rest
    rest = [a for a in rest if a != "--ueberschreiben"]
    pdf = rest[0] if rest else next(
        iter(sorted(__import__("glob").glob(os.path.join(BASE, "pdfs", "*.pdf")))), None)
    if not pdf:
        sys.exit("Kein PDF. Nutzung: python auto_ingest.py <pdf> --spiel NAME [--sprache de|en]")
    if opt is None:
        if os.path.exists(KNOW):
            raise rag.KonfigFehler(
                f"{KNOW} existiert schon. Ohne --spiel wuerde es ueberschrieben -- genau so "
                "ist frueher ein Regelheft durch das naechste ersetzt worden. Mit "
                "--spiel NAME (oder --spiel-id) einlesen; fuer die alte Einzeldatei "
                "`python rag.py migriere` benutzen.")
        return pdf, KNOW, {}, {"name": None, "sprache": "de"}
    ziel_pfad = rag.knowledge_pfad(opt.get("spiel_id") or rag.spiel_slug(opt["name"]))
    _kein_mehrbuch(os.path.dirname(ziel_pfad))
    if os.path.exists(ziel_pfad) and not ueberschreiben:
        # Gleicher Schutz wie auf dem Einzeldatei-Weg: dort stecken ggf. Vision-Chunks
        # und classify-Tags, die ein neuer Lauf verwerfen wuerde.
        raise rag.KonfigFehler(f"{ziel_pfad} existiert schon. Neu einlesen verwirft Vision-Chunks und "
                               "Typ-Tags -- mit --ueberschreiben bestaetigen.")
    meta, pfad = rag.bereite_spiel_vor(opt, quelle_pdf=pdf)
    return pdf, pfad, rag.spiel_felder(meta), meta


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if ist_buch_weg(argv):
        return buch_main(argv)
    pdf, know, felder, meta = ziel(argv)
    sprache = meta.get("sprache") or "de"
    vprompt = vision_prompt(meta.get("name"), sprache)

    print(f"Docling parst {pdf} ...")
    doc = DocumentConverter().convert(pdf).document

    pages = defaultdict(lambda: {"texts": [], "tables": [], "count": 0, "posten": []})
    for item, _ in doc.iterate_items():
        prov = getattr(item, "prov", None)
        if not prov:
            continue
        p = prov[0].page_no
        if type(item).__name__ == "TableItem":
            try:
                pages[p]["tables"].append(item.export_to_markdown())
            except Exception:
                pass
        else:
            t = getattr(item, "text", "") or ""
            if t:
                pages[p]["texts"].append(t)
                pages[p]["posten"].append((_klasse(item), t))
            pages[p]["count"] += 1

    chunks = []

    def neu(seite, route, text):
        chunks.append({"id": len(chunks) + 1, "seite": seite, "route": route, "text": text, **felder})

    for p in sorted(pages):
        info = pages[p]
        if info["count"] > FRAGMENT_THRESHOLD:
            route = "vision"
            out = vision(pdf, p, vprompt)
            for ln in out.splitlines():
                ln = ln.strip().lstrip("-*0123456789. ").strip()
                if ":" in ln and len(ln) > 5:
                    neu(p, route, ln)
            # Gemischte Seite: von Docling erkannte Tabellen ZUSAETZLICH verbalisieren.
            # Der Vision-Prompt listet Elemente und uebersieht Tabellen sonst leicht.
            for tbl in info["tables"]:
                neu(p, "table", verbalize("Tabelle:\n" + tbl, sprache))
            if txt := fliesstext(info["posten"]):
                neu(p, "text-roh", txt)
        else:
            route = "text/table"
            for tbl in info["tables"]:
                neu(p, "table", verbalize("Tabelle:\n" + tbl, sprache))
            # Reiner Fliesstext wird ROH uebernommen: Docling liefert bereits saubere
            # Saetze, und Verbalisierung wuerde hier nur Werte verwaessern
            # (aus "50 % Bonus" wird "ein bestimmter Prozentsatz"). Nur Tabellen und
            # Grafiken brauchen die Umwandlung.
            txt = "\n".join(info["texts"]).strip()
            if txt:
                neu(p, "text-roh", txt)
        print(f"  Seite {p:>2}: route={route:11s} (text-items={info['count']}, tabellen={len(info['tables'])})")

    if not chunks:
        # Typisch fuer ein Heft ohne Textlayer, wenn Docling kein OCR macht: lieber
        # laut als eine leere Wissensbasis, die spaeter zu allem "keine Angaben" sagt.
        raise rag.KonfigFehler(f"{pdf}: keine einzige Seite mit Inhalt erkannt (Scan ohne Textlayer?).")
    gliederung.gliedere_heft(chunks, pdf, gliederungs_elemente({(p, None): pages[p] for p in pages}))
    rag.schreibe_jsonl(know, chunks)
    print(f"{len(chunks)} Chunks -> {know}")
    routes = defaultdict(int)
    for c in chunks:
        routes[c["route"]] += 1
    print("Routen:", dict(routes))


# =====================================================================================
# Buch-Weg (Spec ingest-buch, REQ-INGB-1 bis -16): Heft als Buch eines Mehr-Buecher-Bestands
# =====================================================================================
SEITEN_QUELLEN = ("labels", "versatz", "seitenfolge", "faltung")
FALTUNGEN = ("umschlag-vorn", "fortlaufend", "einzelseiten")
QUERFORMAT = 1.2          # Breite >= 1,2 x Hoehe (A11)
HAELFTEN = ("links", "rechts")
KOPF_FUSS = ("page_header", "page_footer")
_ZIFFERN = re.compile(r"[0-9]+")


def ist_buch_weg(argv):
    return any(a == "--buch-id" or a.startswith("--buch-id=") for a in argv)


def buch_argumente(argv):
    """argv -> (pdf oder None, spiel_id, buch_id, ueberschreiben); Fall 6 und 8 von REQ-INGB-2."""
    rest, buch_id, i = [], None, 0
    argv = list(argv)
    while i < len(argv):
        a = argv[i]
        if a == "--buch-id":
            if i + 1 >= len(argv):
                raise rag.KonfigFehler("--buch-id braucht einen Wert.")
            buch_id, i = argv[i + 1], i + 2
            continue
        if a.startswith("--buch-id="):
            buch_id = a.split("=", 1)[1]
        else:
            rest.append(a)
        i += 1
    ueberschreiben = "--ueberschreiben" in rest
    rest = [a for a in rest if a != "--ueberschreiben"]
    rest, opt = rag.spiel_argumente(rest)
    if not opt or not opt.get("spiel_id"):
        raise rag.KonfigFehler("--buch-id braucht --spiel-id <spiel_id> (der Bestand steht schon in spiel.json).")
    zuviel = [n for n, da in (("--spiel", opt.get("name") is not None), ("--sprache", "sprache" in opt),
                              ("--aliase", "aliase" in opt)) if da]
    if zuviel:
        raise rag.KonfigFehler(f"{', '.join(zuviel)} zusammen mit --buch-id: auf dem Buch-Weg kommen Name, Sprache "
                               "und Aliase aus spiel.json bzw. der Buchdeklaration, und spiel.json wird nicht geaendert.")
    optionen = [a for a in rest if a.startswith("--")]
    if optionen or len(rest) > 1:
        raise rag.KonfigFehler(f"Unbekannte Argumente {rest!r} -- Nutzung: auto_ingest.py [<pdf>] --spiel-id <spiel_id> "
                               "--buch-id <buch_id> [--ueberschreiben]")
    return (rest[0] if rest else None), opt["spiel_id"], buch_id, ueberschreiben


def pruefe_seitenzahlen(buch):
    """REQ-INGB-2 Fall 5 (+ kontrollpunkte bei seitenfolge/faltung, REQ-INGB-7 Fall 7 / -15)."""
    bid, decl = buch["buch_id"], buch.get("seitenzahlen")
    if not isinstance(decl, dict):
        raise rag.KonfigFehler(f"Buch {bid!r}: 'seitenzahlen' fehlt in der Buchdeklaration (quelle: "
                               f"{', '.join(SEITEN_QUELLEN)}).")
    quelle = decl.get("quelle")
    if quelle not in SEITEN_QUELLEN:
        raise rag.KonfigFehler(f"Buch {bid!r}: seitenzahlen.quelle {quelle!r} unbekannt (erlaubt: "
                               f"{', '.join(SEITEN_QUELLEN)}).")
    if quelle == "faltung" and decl.get("faltung") not in FALTUNGEN:
        raise rag.KonfigFehler(f"Buch {bid!r}: faltung {decl.get('faltung')!r} unbekannt (erlaubt: "
                               f"{', '.join(FALTUNGEN)}).")
    if "zuordnung_beleg" in decl and not (isinstance(decl["zuordnung_beleg"], str) and decl["zuordnung_beleg"].strip()):
        raise rag.KonfigFehler(f"Buch {bid!r}: zuordnung_beleg muss ein nicht leerer Text sein (woher die "
                               f"Seitenzuordnung belegt ist), nicht {decl['zuordnung_beleg']!r}.")
    if not isinstance(decl.get("gedruckte_pruefen", True), bool):
        raise rag.KonfigFehler(f"Buch {bid!r}: gedruckte_pruefen muss true oder false sein.")
    if quelle in ("seitenfolge", "faltung") and "kontrollpunkte" in decl:
        raise rag.KonfigFehler(f"Buch {bid!r}: kontrollpunkte gibt es bei quelle {quelle!r} nicht -- die "
                               "Seitenfolge ist selbst die Zuordnung.")
    return decl


def seitengroessen(pdf):
    """[(Breite, Hoehe)] in pt je PDF-Seite."""
    with pymupdf.open(pdf) as d:
        return [(float(s.rect.width), float(s.rect.height)) for s in d]


def ist_quer(breite, hoehe):
    return breite >= QUERFORMAT * hoehe


def pruefe_querformat(buch, groessen):
    """REQ-INGB-8: labels/versatz lesen jede PDF-Seite als eine Heftseite -- Querformat faellt auf."""
    quer = [(p, w, h) for p, (w, h) in enumerate(groessen, 1) if ist_quer(w, h)]
    if quer:
        p, w, h = quer[0]
        raise rag.KonfigFehler(
            f"Buch {buch['buch_id']!r}: {len(quer)} PDF-Seite(n) im Querformat, erste: PDF-Seite {p} ({w:g} x {h:g} pt). "
            f"Mit seitenzahlen.quelle {buch['seitenzahlen'].get('quelle')!r} ist jede PDF-Seite eine Heftseite. "
            "Bei Doppelseiten (Druckboegen) 'faltung' ('umschlag-vorn' oder 'fortlaufend') oder eine 'seitenfolge' "
            "deklarieren, bei echten Querformat-Einzelseiten 'faltung': 'einzelseiten'.")


def errechne_faltung(wert, n):
    """REQ-INGB-15: Seitenfolge eines PDFs mit n Seiten aus der Faltung."""
    if wert == "umschlag-vorn":
        return [[2 * n, 1]] + [[2 * k - 2, 2 * k - 1] for k in range(2, n + 1)]
    if wert == "fortlaufend":
        return [[2 * k - 1, 2 * k] for k in range(1, n + 1)]
    return [[k] for k in range(1, n + 1)]


def _ist_heftseite(v):
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and v >= 1)


def pruefe_seitenfolge(buch, folge, groessen):
    """REQ-INGB-7: die Seitenfolge passt zum PDF, sonst Abbruch vor Docling."""
    bid, n = buch["buch_id"], len(groessen)
    if not isinstance(folge, list):
        raise rag.KonfigFehler(f"Buch {bid!r}: seitenfolge muss eine Liste mit einem Eintrag je PDF-Seite sein.")
    if len(folge) != n:
        raise rag.KonfigFehler(f"Buch {bid!r}: seitenfolge hat {len(folge)} Eintraege, das PDF hat {n} Seiten.")
    fundort = {}
    for k, e in enumerate(folge, 1):
        if not isinstance(e, list) or not 1 <= len(e) <= 2:
            raise rag.KonfigFehler(f"Buch {bid!r}: PDF-Seite {k}: Eintrag {e!r} ist keine Liste mit einem oder zwei "
                                   "Werten.")
        for v in e:
            if not _ist_heftseite(v):
                raise rag.KonfigFehler(f"Buch {bid!r}: PDF-Seite {k}: Wert {v!r} ist weder null noch eine Heftseite "
                                       "(ganze Zahl >= 1).")
        if len(e) == 2 and not ist_quer(*groessen[k - 1]):
            w, h = groessen[k - 1]
            raise rag.KonfigFehler(
                f"Buch {bid!r}: PDF-Seite {k} soll zwei Heftseiten {e} tragen, liegt aber nicht im Querformat "
                f"({w:g} x {h:g} pt). Hefte mit eingelegten Einzelseiten brauchen eine ausdrueckliche seitenfolge "
                "mit einem Wert fuer diese Seite.")
        for h, v in zip(HAELFTEN if len(e) == 2 else ("",), e):
            if v is None:
                continue
            ort = f"PDF-Seite {k}" + (f" {h}" if h else "")
            if v in fundort:
                raise rag.KonfigFehler(f"Buch {bid!r}: Heftseite {v} kommt doppelt vor: {fundort[v]} und {ort}.")
            fundort[v] = ort
    if not fundort:
        raise rag.KonfigFehler(f"Buch {bid!r}: seitenfolge nennt keine einzige Heftseite (alle Werte null).")


def zuordnung(buch, decl, pdf, groessen):
    """Einheiten vor Docling: ([{"pdf", "haelfte", "seite"}] in Heftreihenfolge, null-Einheiten,
    Seitenfolge oder None, Doppelseiten-Buch?)."""
    quelle = decl["quelle"]
    if quelle in ("labels", "versatz"):
        pruefe_querformat(buch, groessen)
        gedruckt, _ = einlesen._seitenzahlen(buch, None, pdf)
        return [{"pdf": p, "haelfte": None, "seite": gedruckt(p)} for p in range(1, len(groessen) + 1)], [], None, False
    if quelle == "faltung":
        folge = errechne_faltung(decl["faltung"], len(groessen))
    else:
        folge = decl.get("seitenfolge")
    pruefe_seitenfolge(buch, folge, groessen)
    einheiten = []
    for k, e in enumerate(folge, 1):
        haelften = HAELFTEN if len(e) == 2 else (None,)
        einheiten += [{"pdf": k, "haelfte": h, "seite": v} for h, v in zip(haelften, e)]
    aktiv = sorted((u for u in einheiten if u["seite"] is not None), key=lambda u: u["seite"])
    leer = [u for u in einheiten if u["seite"] is None]
    return aktiv, leer, folge, any(len(e) == 2 for e in folge)


def gliederungs_elemente(inhalt, einheiten=None):
    """{(pdf_seite, haelfte): {"posten"}} -> [((pdf_seite, haelfte), Label, Text)] in Heftreihenfolge."""
    ordnung = einheiten if einheiten is not None else sorted(inhalt, key=lambda o: (o[0], o[1] or ""))
    return [(ort, label, text) for ort in ordnung for label, text in inhalt.get(ort, {}).get("posten", ())]


def _klasse(item):
    label = getattr(item, "label", None)
    return str(getattr(label, "value", label))


def _anfang(item):
    t = getattr(item, "text", "") or ""
    if not t and type(item).__name__ == "TableItem":
        t = "(Tabelle)"
    return " ".join(t.split())[:40]


def _seitenbreite(doc, p, groessen):
    seite = (getattr(doc, "pages", None) or {}).get(p)
    breite = getattr(getattr(seite, "size", None), "width", None)
    return float(breite) if breite else groessen[p - 1][0]


def ordne_elemente(doc, groessen, doppelseiten):
    """REQ-INGB-6: jedes Element zu genau einer Einheit (PDF-Seite, Haelfte nach dem waagerechten Mittelpunkt).
    Rueckgabe {(pdf_seite, haelfte): {"texts", "tables", "count", "zahlen", "elemente", "posten"}}."""
    inhalt = {}
    for item, _ in doc.iterate_items():
        prov = getattr(item, "prov", None)
        if not prov:
            continue                                   # ohne Seite: wie auf dem Altbestand-Weg (A17)
        p, haelfte = prov[0].page_no, None
        if p in doppelseiten:
            bbox = getattr(prov[0], "bbox", None)
            if bbox is None:
                raise rag.KonfigFehler(f"PDF-Seite {p} ist eine Doppelseite, aber ein Element hat keine Lage (bbox): "
                                       f"{_anfang(item)!r}. Ohne Lage laesst es sich keiner Haelfte zuordnen.")
            haelfte = "links" if (bbox.l + bbox.r) / 2 < _seitenbreite(doc, p, groessen) / 2 else "rechts"
        info = inhalt.setdefault((p, haelfte), {"texts": [], "tables": [], "count": 0, "zahlen": [], "elemente": [],
                                                  "posten": []})
        info["elemente"].append(_anfang(item))
        if type(item).__name__ == "TableItem":
            try:
                info["tables"].append(item.export_to_markdown())
            except Exception:
                pass
            continue
        t = getattr(item, "text", "") or ""
        if t:
            info["texts"].append(t)
            info["posten"].append((_klasse(item), t))
        info["count"] += 1
        if _klasse(item) in KOPF_FUSS and _ZIFFERN.fullmatch(t.strip()):
            info["zahlen"].append(int(t.strip()))      # gedruckte Seitenzahl dieser Einheit (REQ-INGB-9)
    return inhalt


def _ort(u):
    return f"PDF-Seite {u['pdf']}" + (f" {u['haelfte']}" if u["haelfte"] else "")


def pruefe_gedruckt(buch, decl, aktiv, inhalt):
    """REQ-INGB-9: gedruckte Seitenzahlen gegen die Zuordnung; Rueckgabe {(pdf, haelfte): Status}."""
    pruefen = decl.get("gedruckte_pruefen", True)
    status = {}
    for u in aktiv:
        zahlen = inhalt.get((u["pdf"], u["haelfte"]), {}).get("zahlen", [])
        if not pruefen or not zahlen:
            status[(u["pdf"], u["haelfte"])] = "ungeprüft"
        elif u["seite"] in zahlen:
            status[(u["pdf"], u["haelfte"])] = "bestätigt"
        else:
            heft = "ohne Seitenzahl" if u["seite"] is None else f"Heftseite {u['seite']}"
            raise rag.KonfigFehler(
                f"Buch {buch['buch_id']!r}: {_ort(u)} ist {heft} zugeordnet, gedruckt steht dort "
                f"{', '.join(str(z) for z in zahlen)} (Kopf-/Fusszeile). Seitenzuordnung pruefen; bei einem Fehlalarm "
                "(etwa einer Kapitelnummer im Fuss) 'gedruckte_pruefen': false in seitenzahlen.")
    return status


def _luecken(aktiv):
    seiten = {u["seite"] for u in aktiv if u["seite"] is not None}
    return [s for s in range(1, max(seiten) + 1) if s not in seiten] if seiten else []


def buch_vorbereiten(argv):
    """Alle Vorbedingungen vor Docling (REQ-INGB-2, -3, -4, -7, -8, -15)."""
    pdf, spiel_id, buch_id, ueberschreiben = buch_argumente(argv)
    meta = rag.lies_spiel(rag.pruefe_spiel_id(spiel_id))
    if not rag.ist_mehrbuch(meta):
        raise rag.KonfigFehler(
            f"{spiel_id}: spiel.json deklariert keine 'buecher' (Altbestand). Der Buch-Weg (--buch-id) braucht einen "
            "Mehr-Bücher-Bestand; die Umstellung von spiel.json geschieht von Hand (Buchdeklaration unter 'buecher'). "
            "Fuer den Altbestand ohne --buch-id einlesen.")
    buecher = rag.pruefe_buecher(meta)
    ids = [b["buch_id"] for b in buecher]
    buch = next((b for b in buecher if b["buch_id"] == buch_id), None)
    if buch is None:
        grund = ("ist kein gueltiger Slug" if not rag.SPIEL_ID_MUSTER.fullmatch(str(buch_id))
                 else "ist in spiel.json nicht deklariert")
        raise rag.KonfigFehler(f"--buch-id {buch_id!r} {grund}; deklariert: {', '.join(ids)}.")
    decl = pruefe_seitenzahlen(buch)
    pdf = pdf or os.path.join(rag.PDF_DIR, buch["quelle"])
    if not os.path.isfile(pdf):
        raise rag.KonfigFehler(f"Quell-PDF {pdf} fehlt (Buch {buch_id!r}, quelle {buch['quelle']!r}).")
    ziel_pfad = rag.buch_pfad(spiel_id, buch_id)
    if os.path.lexists(ziel_pfad) and not ueberschreiben:
        raise rag.KonfigFehler(f"{ziel_pfad} existiert schon. Neu einlesen verwirft Vision-Eintraege und Typ-Tags "
                               f"-- mit --ueberschreiben bestaetigen (wirkt nur auf {buch_id!r}).")
    groessen = seitengroessen(pdf)
    aktiv, leer, folge, doppel = zuordnung(buch, decl, pdf, groessen)
    return {"meta": meta, "buch": buch, "decl": decl, "pdf": pdf, "ziel": ziel_pfad, "groessen": groessen,
            "aktiv": aktiv, "leer": leer, "folge": folge, "doppel": doppel}


def buch_main(argv):
    """Buch-Weg: Vorbedingungen, Docling, Pruefungen, dann erst Modelle; geschrieben wird zuletzt."""
    v = buch_vorbereiten(argv)
    meta, buch, decl, pdf, ziel_pfad = v["meta"], v["buch"], v["decl"], v["pdf"], v["ziel"]
    aktiv, folge = v["aktiv"], v["folge"]
    sprache = buch["sprache"]
    vprompt = vision_prompt(meta["name"], sprache)
    felder = {"spiel": meta["name"], "spiel_id": meta["spiel_id"], "buch_id": buch["buch_id"]}

    quelle = decl["quelle"]
    if quelle == "faltung":
        print(f"Zuordnung: faltung: {decl['faltung']} -> errechnete Seitenfolge {folge}")
    elif quelle == "seitenfolge":
        print(f"Zuordnung: seitenfolge {folge}")
    elif quelle == "versatz":
        print(f"Zuordnung: versatz {decl.get('versatz')}")
    else:
        print("Zuordnung: labels (Seitenlabels des PDFs)")
    if "zuordnung_beleg" in decl:
        print(f"zuordnung_beleg: {decl['zuordnung_beleg']}")

    print(f"Docling parst {pdf} ...")
    doc = DocumentConverter().convert(pdf).document
    doppelseiten = {k for k, e in enumerate(folge or [], 1) if len(e) == 2}
    inhalt = ordne_elemente(doc, v["groessen"], doppelseiten)
    status = pruefe_gedruckt(buch, decl, aktiv, inhalt)
    bestaetigt = sum(1 for s in status.values() if s == "bestätigt")
    if v["doppel"] and bestaetigt == 0 and "zuordnung_beleg" not in decl:
        raise rag.KonfigFehler(
            f"Buch {buch['buch_id']!r}: Doppelseiten mit Seitenfolge {folge}, aber keine Heftseite ist durch eine "
            "gedruckte Seitenzahl bestaetigt. Eine falsche Reihenfolge faellt so nicht auf -- woher die Zuordnung "
            "belegt ist, als 'zuordnung_beleg' in seitenzahlen deklarieren (Freitext, z. B. \"Verlags-FAQ nennt S. 4\").")
    for u in v["leer"]:
        elemente = inhalt.get((u["pdf"], u["haelfte"]), {}).get("elemente", [])
        rest = ", ..." if len(elemente) > 5 else ""
        print(f"  {_ort(u)}: null -> {len(elemente)} Element(e) verworfen"
              + (f": {', '.join(repr(t) for t in elemente[:5])}{rest}" if elemente else ""))

    eintraege = []

    def neu(u, route, text):
        e = {"id": len(eintraege) + 1, "seite": u["seite"], "seite_pdf": u["pdf"]}
        if u["haelfte"]:
            e["haelfte"] = u["haelfte"]
        e.update(route=route, text=text, **felder)
        eintraege.append(e)

    for u in aktiv:
        info = inhalt.get((u["pdf"], u["haelfte"]), {"texts": [], "tables": [], "count": 0, "posten": []})
        if info["count"] > FRAGMENT_THRESHOLD:
            route = "vision"
        else:
            route = "text/table"
        heft = "ohne Seitenzahl" if u["seite"] is None else f"Heftseite {u['seite']}"
        print(f"  {_ort(u)}: {heft} | {status[(u['pdf'], u['haelfte'])]} | route={route} "
              f"(text-items={info['count']}, tabellen={len(info['tables'])})")
        if route == "vision":
            for ln in vision(pdf, u["pdf"], vprompt, u["haelfte"]).splitlines():
                ln = ln.strip().lstrip("-*0123456789. ").strip()
                if ":" in ln and len(ln) > 5:
                    neu(u, route, ln)
            for tbl in info["tables"]:
                neu(u, "table", verbalize("Tabelle:\n" + tbl, sprache))
            if txt := fliesstext(info["posten"]):
                neu(u, "text-roh", txt)
            continue
        for tbl in info["tables"]:
            neu(u, "table", verbalize("Tabelle:\n" + tbl, sprache))
        txt = "\n".join(info["texts"]).strip()
        if txt:
            neu(u, "text-roh", txt)

    if not eintraege:
        raise rag.KonfigFehler(f"{pdf}: keine einzige Einheit mit Inhalt erkannt (Scan ohne Textlayer?).")
    gliederung.gliedere_heft(eintraege, pdf, gliederungs_elemente(inhalt, [(u["pdf"], u["haelfte"]) for u in aktiv]))
    luecken = _luecken(aktiv)
    print(f"Einheiten: {len(aktiv)} Einheiten, {bestaetigt} bestätigt, {len(aktiv) - bestaetigt} ungeprüft")
    print(f"Lücken der Heftseiten: {', '.join(map(str, luecken)) if luecken else 'keine'}")
    os.makedirs(os.path.dirname(ziel_pfad), exist_ok=True)
    einlesen._schreibe_atomar(ziel_pfad, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in eintraege))
    print(f"{len(eintraege)} Einträge -> {ziel_pfad}")
    routen = defaultdict(int)
    for e in eintraege:
        routen[e["route"]] += 1
    print("Routen:", dict(routen))


if __name__ == "__main__":
    try:
        main()
    except rag.KonfigFehler as e:
        sys.exit(f"ABBRUCH: {e}")
