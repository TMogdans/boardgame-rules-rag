#!/usr/bin/env python3
"""
Taggt jeden Chunk in knowledge.jsonl per LLM als regel/flavor/meta.

So laesst sich Flavor-/Meta-Rauschen beim Retrieval ausfiltern
(rag.py: DROP_TYPES="flavor,meta"). Im Zweifel wird "regel" vergeben --
lieber eine Regel behalten als faelschlich verwerfen.

    python classify.py food-chain-magnate     # data/food-chain-magnate/knowledge.jsonl
    python classify.py stonesaga grundspiel   # Buch eines Mehr-Buecher-Bestands:
                                              # data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl
    python classify.py                        # alte Einzeldatei knowledge.jsonl

Ein Mehr-Buecher-Bestand wird je Buch getaggt; ohne <buch_id> bricht der Aufruf dort ab
(die knowledge.jsonl daneben liest der Index nicht).

Neben dem Tag 'typ' wird die rohe Modellantwort als 'typ_antwort' mitgeschrieben.
Erst damit ist am fertigen Lauf pruefbar, ob das MODELL einen Chunk als flavor
bezeichnet hat oder die AUSWERTUNG ihn dazu gemacht hat.

Die Modellantwort wird von auswerten() geprueft, nicht per Substring-Suche.
Lange Eintraege sind oft ganze Heftseiten und gemischt: vorn Erzaehlung, unten Regeln. EIN Wort fuer die ganze
Seite verwarf solche Regeln (Spielerzahl, Spielziel, Regeln fuers erste Spiel). Sagt das Modell zu einem langen
Eintrag nicht "regel", wird er deshalb in Stuecken nachgefragt; ein einziges Regelstueck behaelt ihn.

Substring-Suche hat die Zusage der Zeile darueber ins Gegenteil verkehrt:
"Das ist eine regel, kein flavor." wurde zu flavor, und bei
DROP_TYPES=flavor,meta fiel die Regel damit aus dem Index.
"""
import os, re, sys, json, requests

BASE   = os.path.dirname(os.path.abspath(__file__))
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
LLM    = os.environ.get("LLM_MODEL", "qwen3:14b")
KNOW   = os.path.join(BASE, "knowledge.jsonl")

KATEGORIEN = ("regel", "flavor", "meta")
FALLBACK   = "regel"

# Ab dieser Laenge wird ein nicht als regel eingestufter Eintrag in Stuecken von hoechstens etwa
# STUECK_ZEICHEN nachgefragt. Gemessen 2026-12-26 (qwen3:14b, je 3 Laeufe, 12 lange Eintraege aus 5 Heften):
# alle 5 gemischten Seiten haben mindestens 2 Regelstuecke, Impressum und Verzeichnisse 0 oder 1.
STUECK_AB = 600
STUECK_ZEICHEN = 500

# Negiert das Modell eine Kategorie ("kein flavor", "nicht um Flavor"), zaehlt sie
# nicht als Kandidat. Fenster: die zwei Woerter davor -- deckt "nicht nur flavor"
# und "nicht um Flavor" ab, ohne ein "nicht" am Satzanfang auf alles zu beziehen.
NEGATIONEN = frozenset((
    "kein", "keine", "keinen", "keinem", "keiner", "keins",
    "nicht", "weder", "noch", "statt", "anstatt", "ohne",
))
NEG_FENSTER = 2

PROMPT = """Klassifiziere den folgenden Ausschnitt aus einem Brettspiel-Regelheft in GENAU EINE Kategorie:
- regel: Spielregel, Mechanik, Karteneffekt, Wert, Ablauf, Aufbau.
- flavor: Werbetext, Erzaehlung, woertliche Rede, thematische Ausschmueckung ohne Regelinhalt.
- meta: Inhaltsverzeichnis, Impressum, Credits, Danksagung, reine Seitenzahlen.
Antworte NUR mit einem Wort: regel, flavor oder meta."""


def _nennungen(text):
    """(kategorie, exakt) je nicht-negierter Nennung in text (klein geschrieben).

    exakt=True heisst: die Kategorie ist ein eigenes Wort ("flavor-Text"),
    exakt=False heisst: sie steckt in einem Kompositum ("Spielregel").
    """
    woerter = [(m.group(0), m.start()) for m in re.finditer(r"[a-zäöüß]+", text)]
    treffer = []
    for i, (wort, _) in enumerate(woerter):
        for kat in KATEGORIEN:
            if kat not in wort:
                continue
            davor = {w for w, _ in woerter[max(0, i - NEG_FENSTER):i]}
            if davor & NEGATIONEN:
                continue
            treffer.append((kat, wort == kat))
    return treffer


def _entscheide(text):
    """Genau eine nicht-negierte Kategorie als eigenes Wort -> die. Sonst None.

    Mehrere genannte Kategorien sind ein Zweifelsfall und werden bewusst NICHT
    entschieden -- der Aufrufer faellt dann auf FALLBACK zurueck.
    """
    treffer = _nennungen(text)
    kandidaten = {kat for kat, exakt in treffer if exakt}
    genannt = {kat for kat, _ in treffer}
    if len(kandidaten) == 1 and len(genannt) == 1:
        return next(iter(kandidaten))
    return None


def auswerten(antwort):
    """Modellantwort -> regel/flavor/meta. Im Zweifel FALLBACK ("regel").

    1. Getrimmte, kleingeschriebene Antwort exakt gegen die Kategorien
       (der Prompt verlangt EIN Wort, und darauf antwortet das Modell oft brav).
    2. Sonst <think>-Block entfernen und die letzte nichtleere Zeile pruefen --
       Reasoning-Modelle haengen die Antwort hinten an.
    3. Sonst auf Wortgrenzen (nicht Substrings) und ohne negierte Nennungen.
    4. Sonst FALLBACK: lieber eine Regel behalten als faelschlich verwerfen.
    """
    a = antwort.strip().lower()
    if a in KATEGORIEN:
        return a

    rest = re.sub(r"<think>.*?(?:</think>|\Z)", " ", a, flags=re.DOTALL)

    zeilen = [z.strip() for z in rest.splitlines() if z.strip()]
    if zeilen:
        letzte = zeilen[-1]
        if letzte in KATEGORIEN:
            return letzte
        kat = _entscheide(letzte)
        if kat:
            return kat

    kat = _entscheide(rest)
    if kat:
        return kat

    return FALLBACK


def classify(text, fest=False):
    """(kategorie, rohe Modellantwort) -- die Rohantwort wird mitgeschrieben.

    Ohne sie ist am fertigen Lauf nicht mehr zu unterscheiden, ob das MODELL
    einen Chunk als flavor bezeichnet hat oder die AUSWERTUNG ihn dazu gemacht
    hat. Genau diese Frage liess sich beim letzten Messlauf nicht beantworten.
    fest: Temperatur 0. Fuer Stuecke noetig: mit der Vorgabe des Modells bekam ein reines Inhaltsverzeichnis
    in 3 von 5 Laeufen ein Regelstueck, mit 0 nie; die gemischten Seiten blieben in allen Laeufen erhalten.
    """
    r = requests.post(f"{OLLAMA}/api/chat", json={
        "model": LLM,
        "messages": [{"role": "system", "content": PROMPT},
                     {"role": "user", "content": text}],
        "think": False, "stream": False,
        **({"options": {"temperature": 0}} if fest else {}),
    }, timeout=300)
    r.raise_for_status()
    roh = r.json()["message"]["content"]
    return auswerten(roh), roh.strip()


def stuecke(text, laenge=STUECK_ZEICHEN):
    """Text an Zeilenenden in Stuecke von hoechstens `laenge` Zeichen teilen; ueberlange Zeilen an Leerstellen."""
    aus, akt = [], ""
    for zeile in text.split("\n"):
        while len(zeile) > laenge:
            schnitt = zeile.rfind(" ", 1, laenge)
            schnitt = schnitt if schnitt > 0 else laenge
            zeile, rest = zeile[:schnitt], zeile[schnitt:].lstrip()
            if akt.strip():
                aus.append(akt)
            aus.append(zeile)
            akt, zeile = "", rest
        if akt and len(akt) + len(zeile) + 1 > laenge:
            aus.append(akt)
            akt = ""
        akt += zeile + "\n"
    if akt.strip():
        aus.append(akt)
    return [s for s in aus if s.strip()]


def klassifiziere_eintrag(text):
    """{"typ", "typ_antwort"} und, wenn in Stuecken nachgefragt wurde, "typ_stuecke" (Kategorie je Stueck)."""
    typ, roh = classify(text)
    if typ == "regel" or len(text) < STUECK_AB:
        return {"typ": typ, "typ_antwort": roh}
    teile = [classify(s, fest=True)[0] for s in stuecke(text)]
    return {"typ": "regel" if "regel" in teile else typ, "typ_antwort": roh, "typ_stuecke": teile}


def _buch_ziel(rag, spiel_id, buch_id):
    """Buchdatei eines deklarierten Buchs (REQ-INGB-11); jeder Fehler vor dem ersten Modellaufruf."""
    meta = rag.lies_spiel(spiel_id)
    if not rag.ist_mehrbuch(meta):
        raise SystemExit(f"{spiel_id}: spiel.json deklariert keine 'buecher' (Altbestand) -- ohne <buch_id> "
                         f"aufrufen: classify.py {spiel_id}")
    ids = [b["buch_id"] for b in rag.pruefe_buecher(meta)]
    if buch_id not in ids:
        raise SystemExit(f"{spiel_id}: Buch {buch_id!r} ist in spiel.json nicht deklariert; deklariert: "
                         f"{', '.join(ids)}.")
    pfad = rag.buch_pfad(spiel_id, buch_id)
    if not os.path.exists(pfad):
        raise SystemExit(f"{pfad} fehlt -- erst einlesen (auto_ingest.py --spiel-id {spiel_id} --buch-id {buch_id}).")
    rag.pruefe_schreibziel(pfad)           # Symlink: abbrechen, bevor das Modell laeuft
    return pfad


def _kein_mehrbuch(pfad, spiel_id):
    """Mehr-Buecher-Bestand ohne <buch_id>: Abbruch mit den buch_ids, auch wenn eine liegen gebliebene
    knowledge.jsonl daneben liegt (sie wirkt im Index nicht, REQ-INGB-11/A19)."""
    meta_pfad = os.path.join(os.path.dirname(pfad), "spiel.json")
    if not os.path.exists(meta_pfad):
        return
    try:
        with open(meta_pfad, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return
    if isinstance(meta, dict) and isinstance(meta.get("buecher"), list):
        ids = [str(b.get("buch_id")) for b in meta["buecher"] if isinstance(b, dict)]
        raise SystemExit(f"{spiel_id} ist ein Mehr-Buecher-Bestand -- je Buch taggen: classify.py {spiel_id} "
                         f"<buch_id> (deklariert: {', '.join(ids)}).")


def ziel(argv):
    """Pfad der zu taggenden Wissensbasis: data/<spiel_id>/knowledge.jsonl, die Buchdatei
    data/<spiel_id>/buecher/<buch_id>/knowledge.jsonl oder KNOW."""
    rest = [a for a in argv if a.strip()]
    if not rest:
        return KNOW
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import rag
    if len(rest) >= 2:
        return _buch_ziel(rag, rest[0], rest[1])
    pfad = rag.knowledge_pfad(rest[0])
    _kein_mehrbuch(pfad, rest[0])
    if not os.path.exists(pfad):
        raise SystemExit(f"{pfad} fehlt -- erst einlesen (auto_ingest.py --spiel ...).")
    return pfad


def main(argv=()):
    KNOW = ziel(argv)  # lokal: das Modul-KNOW bleibt der Default fuer den alten Weg
    with open(KNOW, encoding="utf-8") as f:
        entries = [json.loads(l) for l in f if l.strip()]
    counts = {}
    for e in entries:
        e.pop("typ_stuecke", None)         # nicht aus einem frueheren Lauf stehen lassen
        e.update(klassifiziere_eintrag(e["text"]))
        counts[e["typ"]] = counts.get(e["typ"], 0) + 1

    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import rag
    rag.pruefe_schreibziel(KNOW)           # nie durch einen Symlink (Live-Wissensbasis)
    with open(KNOW, "w") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")

    print("Klassifiziert:", counts)
    gedeutet = [e for e in entries
                if e["typ_antwort"].strip().lower() not in KATEGORIEN]
    print(f"{len(gedeutet)} von {len(entries)} Modellantworten waren nicht einwortig "
          f"-- dort hat die Auswertung gedeutet, nicht das Modell diktiert.")
    gerettet = [e for e in entries if e["typ"] == "regel" and "typ_stuecke" in e]
    if gerettet:
        print(f"--- {len(gerettet)} gemischte Eintraege behalten (ganze Seite waere weggefallen) ---")
        for e in gerettet:
            print(f"  S. {e.get('seite')}: Modell sagte {e['typ_antwort'][:20]!r}, aber "
                  f"{e['typ_stuecke'].count('regel')} von {len(e['typ_stuecke'])} Stuecken sind regel")
    print("--- als flavor/meta markiert (zur Kontrolle) ---")
    for e in entries:
        if e["typ"] != "regel":
            print(f"  [{e['typ']}] Modell sagte: {e['typ_antwort'][:70]!r}")
            print(f"             {e['text'][:90]}")


if __name__ == "__main__":
    main(sys.argv[1:])
