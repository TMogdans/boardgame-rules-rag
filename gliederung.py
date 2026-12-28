"""Gliederung eines Regelhefts: welche Ueberschrift steht unter welcher?

Die feste Zerlegung nach Zeichen trennt, was zusammengehoert ("Charakter erstellen" ohne die sechs Schritte
darunter). Dieses Modul liest die Ebenen aus dem PDF und schreibt sie als Feld "abschnitte" an die
text-roh-Eintraege der Wissensbasis. Der Text bleibt, wie er ist; geschnitten wird erst beim Indexbau
(rag.gliederung_stuecke), geliefert wird der ganze Oberabschnitt (rag.liefere_zweige).

    "abschnitte": [[zeile, [pfad], kopf], ...]
        ab Zeile `zeile` des Textes gilt `pfad` (von aussen nach innen); kopf = 1: diese Zeile IST die Ueberschrift

Quellen der Ebenen, in dieser Reihenfolge: PDF-Lesezeichen, Nummern wie "5.1.2", sonst Schriftgroesse, GROSS und
fett; dazu Kapitelnamen am Seitenrand. Keine Angaben je Heft. Ohne Textschicht gibt es keine Gliederung, das Heft
wird dann wie bisher nach Zeichen geschnitten.

auto_ingest.py ruft trage_ein() beim Einlesen auf. Fuer schon eingelesene Hefte (liest das PDF neu, aber keine
Bildbeschreibung und kein Sprachmodell):

    python gliederung.py <spiel_id> [<buch_id>] --pdf <heft.pdf>
"""
import json
import re
import sys
from collections import Counter, defaultdict

MIN_UEBERSCHRIFTEN = 3        # darunter keine Gliederung
RAND_OBEN, RAND_UNTEN = .05, .92
_FETT = re.compile(r"bold|heavy|demi|black|semi", re.I)
_NUMMER = re.compile(r"^\W*(\d+)[.:)]\s+\S")              # "2. Rolle waehlen"
_DEZIMAL = re.compile(r"^\W*(\d+(?:\.\d+)+)\.?\s")        # "5.1.2 Size of ..."
_REIHE = re.compile(r"^(\D{3,}?)\s*(\d+)\s*[:–-]")        # "Phase 3: ...", "Player turn: 2 - ..."


def norm(text):
    """Vergleichsform: nur Buchstaben und Ziffern, klein, Ligaturen aufgeloest."""
    return re.sub(r"[\W_]+", "", text.lower().replace("ﬁ", "fi").replace("ﬂ", "fl"))


def _groesse(punkt, bbox):
    """Schriftgroesse; skaliert gesetzte Schrift meldet winzige Werte, dann aus der Zeilenhoehe."""
    return round(punkt if punkt > 4 else (bbox[3] - bbox[1]) / 1.25)


def pdf_zeilen(pdf):
    """({pdf_seite: [Zeile]}, Lesezeichen [(ebene, titel)], Seitenzahl). Zeile: n, t, groesse, fett, x, y (Anteile)."""
    import pymupdf
    zeilen = defaultdict(list)
    with pymupdf.open(pdf) as doc:
        for nr, seite in enumerate(doc, 1):
            for block in seite.get_text("dict")["blocks"]:
                for l in block.get("lines", []):
                    spans = [s for s in l["spans"] if s["text"].strip()]
                    if not spans:
                        continue
                    s = max(spans, key=lambda s: len(s["text"]))
                    text = " ".join("".join(q["text"] for q in l["spans"]).split())
                    zeilen[nr].append({"n": norm(text), "t": text, "groesse": _groesse(s["size"], l["bbox"]),
                                       "fett": bool(_FETT.search(s["font"].split("+")[-1])),
                                       "x": l["bbox"][0] / seite.rect.width, "y": l["bbox"][1] / seite.rect.height})
        return dict(zeilen), [(e, t) for e, t, *_ in doc.get_toc()], len(doc)


def kapitelnamen(zeilen, seiten):
    """{pdf_seite: Kapitelname} aus Text, der am Rand von mindestens 3 Seiten (und unter 80 %) steht."""
    zahl, wo = Counter(), {}
    for s, zz in zeilen.items():
        for n in {z["n"] for z in zz if (z["y"] > RAND_UNTEN or z["y"] < RAND_OBEN)
                  and len(re.sub(r"\d", "", z["n"])) >= 4}:
            zahl[n] += 1
            wo[(s, n)] = True
    # gesperrt gesetzt ("G R U N D ...") steht der Name oft an anderer Stelle normal: die kuerzeste Schreibweise
    name = {n: min((z["t"] for zz in zeilen.values() for z in zz if z["n"] == n), key=len)
            for n, k in zahl.items() if 3 <= k < seiten * .8}
    return {s: name[n] for s, n in wo if n in name}


def _stil(zeile, text):
    b = re.sub(r"[^A-Za-zÄÖÜäöüß]", "", text)
    return zeile["groesse"], b.upper() == b, zeile["fett"]


def _ueberschriften(elemente, zeilen):
    """{Index: (stil, y, x)} der Elemente, die Docling Ueberschrift nennt und die im PDF als Zeile stehen."""
    aus = {}
    for j, (ort, label, text) in enumerate(elemente):
        text = text.strip()
        if label != "section_header" or len(text) > 90 or not re.search(r"[A-Za-zÄÖÜäöü]{3}", text):
            continue
        if text.endswith((".", "!")) and len(text.split()) >= 7:
            continue                                     # ein ganzer Satz
        n = norm(text)
        z = next((z for z in zeilen.get(ort[0], ()) if len(z["n"]) > 2
                  and (n.startswith(z["n"]) or z["n"].startswith(n))), None)
        if z:
            aus[j] = (_stil(z, text), z["y"], z["x"])
    return aus


def _raenge(stile, grund):
    """{stil: Ebene} (1 = oben). Groesser vor kleiner, GROSS vor gemischt, fett vor mager.

    Seltene Stile bekommen keine eigene Ebene (ein einzelner Schmucktitel wuerde sonst das Kapitel verschlucken):
    fast gleich gross wie der naechstgroessere haeufige -> dessen Ebene, sonst die des naechstkleineren."""
    def folge(k):
        return -k[0], not k[1], not k[2]
    gut = [k for k in stile if k[0] >= grund or (k[0] >= grund * .7 and (k[1] or k[2]))]
    oben = max((k[0] for k in gut if stile[k] >= 2), default=0)
    fest = sorted([k for k in gut if stile[k] >= 3 or (stile[k] == 2 and k[0] == oben)] or gut, key=folge)
    rang = {k: r for r, k in enumerate(fest, 1)}
    for k in gut:
        if k in rang:
            continue
        groesser = [f for f in fest if f[0] >= k[0]]
        kleiner = [f for f in fest if folge(f) > folge(k)]
        if groesser and k[0] >= groesser[-1][0] * .7 and not (kleiner and kleiner[0][0] == k[0]):
            rang[k] = rang[groesser[-1]]
        elif kleiner:
            rang[k] = rang[kleiner[0]]
        else:                                            # deutlich kleiner als alle haeufigen: eigene, unterste Ebene
            rang[k] = len(fest) + (k[0] < fest[-1][0] * .7)
    return rang


def _ebenen_nach_schrift(elemente, koepfe, zeilen):
    text = Counter()
    for zz in zeilen.values():
        for z in zz:
            text[z["groesse"]] += len(z["n"])
    rang = _raenge(Counter(k[0] for k in koepfe.values()), text.most_common(1)[0][0] if text else 0)
    ebene = {j: rang[k[0]] for j, k in koepfe.items() if k[0] in rang}
    # "Phase 1:", "Phase 2:" ... gehoeren auf dieselbe Ebene, auch wenn eine davon anders gesetzt ist oder ihre
    # Schriftgroesse im PDF nicht stimmt (skaliert; gemessen: 2 pt fuer einen Kapiteltitel)
    reihen = defaultdict(list)
    for j in koepfe:
        if m := _REIHE.match(elemente[j][2]):
            reihen[norm(m.group(1))].append(j)
    for mitglieder in reihen.values():
        bekannt = [ebene[j] for j in mitglieder if j in ebene]
        if len(mitglieder) >= 2 and bekannt:
            ebene.update(dict.fromkeys(mitglieder, min(bekannt)))
    return ebene


def _ebenen_nach_lesezeichen(elemente, koepfe, lesezeichen):
    """Ebene aus den Lesezeichen; "5.1.2" zaehlt selbst; None = nicht verzeichnet, eine Ebene unter der letzten."""
    toc = {}
    for e, titel in lesezeichen:
        toc.setdefault(norm(titel), e)
    ebene = {}
    for j in koepfe:
        text = elemente[j][2]
        m = _DEZIMAL.match(text)
        ebene[j] = len(m.group(1).split(".")) if m else toc.get(norm(text))
    return ebene


def _lesefolge(elemente, ebene, koepfe):
    """Ein Kapiteltitel links oben auf der Seite kommt aus Docling manchmal erst nach seinen Unterpunkten: nach vorn."""
    folge = list(range(len(elemente)))
    for j in sorted(ebene):
        _, y, x = koepfe[j]
        if ebene[j] != 1 or y >= .2 or x >= .5:
            continue
        erste = next(i for i in folge if elemente[i][0] == elemente[j][0])
        davor = folge[folge.index(erste):folge.index(j)]
        if davor and all(ebene[i] != 1 for i in davor if i in ebene):
            folge.remove(j)
            folge.insert(folge.index(erste), j)
    return folge


def gliedere(elemente, zeilen, lesezeichen=(), seiten=None):
    """[(ort, text, pfad, kopf)] in Lesefolge; [] ohne brauchbare Ueberschriften.

    elemente: [(ort, Docling-Label, Text)], ort = (pdf_seite, haelfte)."""
    seiten = seiten or max(zeilen, default=0)
    koepfe = _ueberschriften(elemente, zeilen)
    if len(koepfe) < MIN_UEBERSCHRIFTEN:
        return []
    mit_toc = len(lesezeichen) >= max(15, seiten // 3)
    if mit_toc:
        ebene, kapitel = _ebenen_nach_lesezeichen(elemente, koepfe, lesezeichen), {}
    else:
        ebene, kapitel = _ebenen_nach_schrift(elemente, koepfe, zeilen), kapitelnamen(zeilen, seiten)
    folge = _lesefolge(elemente, ebene, koepfe)
    namen = {norm(k) for k in kapitel.values()}
    ebene.update({j: 0 for j in koepfe if norm(elemente[j][2]) in namen})      # Kapitelname im Text: ganz oben
    aus, stapel, letzte, kap = [], [], {}, None                     # stapel: [(ebene, titel)] von aussen nach innen
    for j in folge:
        ort, _, text = elemente[j]
        kopf = j in ebene
        if kapitel.get(ort[0], kap) != kap:               # neues Kapitel am Seitenrand: der alte Pfad gilt nicht mehr
            kap = kapitel[ort[0]]
            if stapel and norm(stapel[0][1]) != norm(kap):
                stapel = []
        if kopf:
            titel = " ".join(text.replace("▶︎", "").split())
            e = ebene[j]
            if e is None:
                e = min((stapel[-1][0] if stapel else 0) + 1, 7)
            m, reihe = _NUMMER.match(titel), (e, koepfe[j][0])
            if (e, titel) in stapel:                     # auf der Folgeseite wiederholt
                stapel = stapel[:stapel.index((e, titel)) + 1]
            else:
                if m and int(m.group(1)) > 1 and letzte.get(reihe, (0,))[0] == int(m.group(1)) - 1:
                    stapel = letzte[reihe][1][:]         # "2." setzt "1." fort, auch ueber einen Kasten hinweg
                else:
                    while stapel and stapel[-1][0] >= e:
                        stapel.pop()
                if m:
                    letzte[reihe] = int(m.group(1)), stapel[:]
                stapel = stapel + [(e, titel)]
        pfad = [t for _, t in stapel]
        # Steht das Kapitel schon als Titel im Text, gilt das -- auch wenn am Rand der Seite noch das vorige steht
        name = kapitel.get(ort[0])
        if name and not (pfad and norm(pfad[0]) in namen):
            pfad = [name] + pfad
        aus.append((ort, text, pfad, kopf))
    return aus


def _passt(zeile, element):
    return zeile == element or (len(zeile) > 25 and len(element) > 25
                                and (element.startswith(zeile[:25]) or zeile.startswith(element[:25])))


def heftfolge(e):
    """Sortierschluessel eines Eintrags nach Seite: nachgetragene Seiten stehen am Dateiende. Halbe Druckbogen
    zaehlen nach Heftseite, alles andere nach PDF-Seite."""
    seite = e["seite"] if e.get("haelfte") else e.get("seite_pdf") or e["seite"]
    return (0, 0) if seite is None else (1, seite)


def trage_ein(eintraege, gegliedert):
    """Feld "abschnitte" an jeden text-roh-Eintrag schreiben (vorhandene ersetzen). Rueckgabe: Protokoll.

    Text wird nie geaendert. Eine Zeile ohne Gegenstueck behaelt den Pfad der Zeile davor."""
    je_ort = defaultdict(list)
    for ort, text, pfad, kopf in gegliedert:
        je_ort[ort].append([norm(text), pfad, kopf, False])
    zahl = {"zeilen": 0, "ohne": 0, "eintraege": 0}
    pfad = []
    for e in sorted(eintraege, key=heftfolge):
        e.pop("abschnitte", None)
        if e.get("route") != "text-roh" or not gegliedert:
            continue
        kandidaten = je_ort[(e.get("seite_pdf") or e["seite"], e.get("haelfte"))]
        marken = [[0, pfad, 0]]
        for i, zeile in enumerate(e["text"].split("\n")):
            n = norm(zeile)
            if not n:
                continue
            zahl["zeilen"] += 1
            k = next((k for k in kandidaten if not k[3] and _passt(n, k[0])), None)
            if k is None:
                zahl["ohne"] += 1
                continue
            k[3] = True
            if k[1] != pfad or k[2]:
                pfad = k[1]
                marken.append([i, pfad, int(k[2])])
        if len(marken) > 1 and marken[1][0] == 0:
            marken.pop(0)
        e["abschnitte"] = marken
        zahl["eintraege"] += 1
    return zahl


def inhaltsverzeichnis(gegliedert):
    """Erkannte Gliederung als eingerueckte Zeilen mit PDF-Seite, zum Gegenlesen."""
    aus, gesehen = [], set()
    for ort, _, pfad, _ in gegliedert:
        for i in range(1, len(pfad) + 1):
            if tuple(pfad[:i]) not in gesehen:
                gesehen.add(tuple(pfad[:i]))
                aus.append(f"{ort[0]:>4} {'    ' * (i - 1)}{pfad[i - 1]}")
    return aus


def gliedere_heft(eintraege, pdf, elemente, ausgabe=print):
    """Beim Einlesen: Gliederung erkennen, eintragen und zum Gegenlesen ausgeben."""
    gegliedert = []
    if sum(label == "section_header" for _, label, _ in elemente) >= MIN_UEBERSCHRIFTEN:
        gegliedert = gliedere(elemente, *pdf_zeilen(pdf))
    zahl = trage_ein(eintraege, gegliedert)
    if not gegliedert:
        ausgabe("Gliederung: keine erkannt (keine Textschicht oder keine Ueberschriften) -- Zuschnitt nach Zeichen")
        return zahl
    ausgabe("Gliederung (bitte gegenlesen):")
    for z in inhaltsverzeichnis(gegliedert):
        ausgabe("  " + z)
    ausgabe(f"Gliederung: {zahl['eintraege']} Seiten, {zahl['ohne']} von {zahl['zeilen']} Zeilen ohne Zuordnung")
    return zahl


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--pdf" not in argv or argv.index("--pdf") + 1 >= len(argv):
        raise SystemExit(__doc__)
    i = argv.index("--pdf")
    pdf = argv[i + 1]
    rest = argv[:i] + argv[i + 2:]
    if len(rest) not in (1, 2) or any(a.startswith("-") for a in rest):
        raise SystemExit(__doc__)
    import classify                    # dieselbe Zielbestimmung (Altbestand, Buch, Symlink-Schutz)
    import rag
    pfad = classify.ziel(rest)
    rag.pruefe_schreibziel(pfad)
    eintraege = rag.lies_jsonl(pfad)
    import auto_ingest
    import einlesen
    doc = auto_ingest.DocumentConverter().convert(pdf).document
    halb = {e["seite_pdf"] for e in eintraege if e.get("haelfte")}
    inhalt = auto_ingest.ordne_elemente(doc, auto_ingest.seitengroessen(pdf), halb)
    einheiten = dict.fromkeys((e.get("seite_pdf") or e["seite"], e.get("haelfte"))
                              for e in sorted(eintraege, key=heftfolge))
    zahl = gliedere_heft(eintraege, pdf, auto_ingest.gliederungs_elemente(inhalt, einheiten))
    if zahl["zeilen"] and zahl["ohne"] > zahl["zeilen"] * .2:
        raise SystemExit(f"ABBRUCH: {zahl['ohne']} von {zahl['zeilen']} Zeilen passen nicht zu {pdf} -- falsches PDF? "
                         "Nichts geschrieben.")
    einlesen._schreibe_atomar(pfad, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in eintraege))
    print(f"{pfad} geschrieben. Danach: rag.py index")


if __name__ == "__main__":
    main()
