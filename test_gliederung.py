"""Gliederung (gliederung.py, rag.gliederung_stuecke, rag.liefere_zweige): Ebenen erkennen, an Ueberschriften
schneiden, den ganzen Oberabschnitt liefern. Alle Hefte hier sind erfunden."""
import contextlib
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

import numpy as np

import gliederung
import openwebui_pipe as op
import rag

try:
    import pymupdf
except ImportError:
    pymupdf = None

KAPITEL, SCHRITT, UNTER, TEXT = (30, False), (14, True), (11, True), (10, False)


class Heft:
    """Baut Docling-Elemente und PDF-Zeilen nebeneinander auf."""
    def __init__(self):
        self.elemente, self.zeilen, self.y = [], {}, {}

    def kopf(self, seite, text, stil, y=None, x=.1, groesse=None):
        return self.dazu(seite, "section_header", text, stil, y, x)

    def text(self, seite, text):
        return self.dazu(seite, "text", text, TEXT)

    def dazu(self, seite, label, text, stil, y=None, x=.1):
        self.y[seite] = self.y.get(seite, .1) + .04
        self.elemente.append(((seite, None), label, text))
        self.zeilen.setdefault(seite, []).append(
            {"n": gliederung.norm(text), "t": text, "groesse": stil[0], "fett": stil[1], "x": x,
             "y": self.y[seite] if y is None else y})
        return self

    def rand(self, seite, text):
        self.zeilen.setdefault(seite, []).append(
            {"n": gliederung.norm(text), "t": text, "groesse": 7, "fett": False, "x": .4, "y": .97})
        return self

    def pfade(self, lesezeichen=(), seiten=None):
        return {t: p for _, t, p, _ in gliederung.gliedere(self.elemente, self.zeilen, lesezeichen, seiten)}


def grundheft():
    h = Heft()
    h.kopf(1, "Aufbau", KAPITEL).text(1, "So wird das Spiel vorbereitet und alles bereitgelegt.")
    h.kopf(1, "1. Figur bauen", SCHRITT).text(1, "Jede Person baut eine Figur nach den Schritten.")
    h.kopf(1, "Werte wuerfeln", UNTER).text(1, "Wirf vier Wuerfel und streiche den kleinsten.")
    h.kopf(1, "2. Karten legen", SCHRITT).text(1, "Lege alle Karten offen aus, eine Reihe je Sorte.")
    h.kopf(2, "Ablauf", KAPITEL).text(2, "Eine Runde hat zwei Teile, die nacheinander folgen.")
    h.kopf(2, "Ziehen", SCHRITT).text(2, "Ziehe zwei Karten vom Stapel auf die Hand.")
    h.kopf(2, "Nachziehen", UNTER).text(2, "Ist der Stapel leer, wird die Ablage gemischt.")
    h.kopf(2, "Zaehlen", UNTER).text(2, "Zaehle am Ende die Punkte aller Karten zusammen.")
    return h


class TestEbenen(unittest.TestCase):
    def test_schriftgroesse_bestimmt_die_ebene(self):
        p = grundheft().pfade()
        self.assertEqual(p["Wirf vier Wuerfel und streiche den kleinsten."], ["Aufbau", "1. Figur bauen", "Werte wuerfeln"])
        self.assertEqual(p["Lege alle Karten offen aus, eine Reihe je Sorte."], ["Aufbau", "2. Karten legen"])
        self.assertEqual(p["Zaehle am Ende die Punkte aller Karten zusammen."], ["Ablauf", "Ziehen", "Zaehlen"])

    def test_seltener_stil_verschluckt_das_kapitel_nicht(self):
        """Ein einzelner Schmucktitel, groesser als alle Schritte, darf die folgenden Schritte nicht unter sich ziehen."""
        h = grundheft()
        h.kopf(3, "Beispielwelt", (18, True)).text(3, "Hier steht nur ein Beispiel zur Veranschaulichung.")
        h.kopf(3, "Werten", SCHRITT).text(3, "Die Wertung folgt nach der letzten Runde des Spiels.")
        self.assertEqual(h.pfade()["Die Wertung folgt nach der letzten Runde des Spiels."], ["Ablauf", "Werten"])

    def test_kurzes_heft_mit_wenigen_ueberschriften(self):
        """Erweiterungsblatt: zwei Kapitel, zwei Unterpunkte; die Unterpunkte bleiben Unterpunkte."""
        h = Heft().kopf(1, "Aufbau", KAPITEL).kopf(1, "Figur", SCHRITT).text(1, "Lege die Figur bereit.")
        h.kopf(2, "Ablauf", KAPITEL).kopf(2, "Zug", SCHRITT).text(2, "Ziehe eine Karte.")
        self.assertEqual(h.pfade()["Ziehe eine Karte."], ["Ablauf", "Zug"])

    def test_nummer_setzt_ueber_einen_kasten_hinweg_fort(self):
        h = grundheft()
        h.kopf(3, "Figur entwickeln", SCHRITT)
        h.kopf(3, "Entwicklung", UNTER)
        h.kopf(3, "1. Punkte", (10, True)).text(3, "Verteile die Punkte frei auf alle Werte.")
        h.kopf(3, "Kasten zum Lernen", SCHRITT).text(3, "Wer das Spiel lernt, liest zuerst Seite neun.")
        h.kopf(4, "2. Namen", (10, True)).text(4, "Schreibe den Namen auf die Karte der Figur.")
        h.kopf(4, "3. Alter", (10, True)).text(4, "Kreuze das Alter der Figur auf der Karte an.")
        self.assertEqual(h.pfade()["Schreibe den Namen auf die Karte der Figur."],
                         ["Ablauf", "Figur entwickeln", "Entwicklung", "2. Namen"])

    def test_reihe_liegt_auf_einer_ebene_auch_bei_falscher_schriftgroesse(self):
        """Gemessener Fall: der Titel des zweiten Zugteils steht mit 2 pt im PDF, seine Aktionen hingen am ersten."""
        h = grundheft()
        h.kopf(3, "Zug: 1 - Wirken", SCHRITT).text(3, "Wirke alle Sprueche, die vorbereitet sind.")
        h.kopf(3, "Zug: 2 - Kaufen", (2, True))
        h.kopf(3, "Karte kaufen", UNTER).text(3, "Bezahle die Kosten der Karte mit deinen Muenzen.")
        self.assertEqual(h.pfade()["Bezahle die Kosten der Karte mit deinen Muenzen."],
                         ["Ablauf", "Zug: 2 - Kaufen", "Karte kaufen"])

    def test_kapiteltitel_oben_gilt_auch_wenn_er_spaeter_gelesen_wird(self):
        h = grundheft()
        h.kopf(3, "Wertung", SCHRITT, y=.5).text(3, "Gewertet wird nach der letzten Runde genau einmal.")
        h.kopf(3, "Spielende", KAPITEL, y=.06)
        self.assertEqual(h.pfade()["Gewertet wird nach der letzten Runde genau einmal."], ["Spielende", "Wertung"])

    def test_kapiteltitel_in_der_rechten_spalte_bleibt_stehen(self):
        h = grundheft()
        h.kopf(3, "Wertung", SCHRITT, y=.5).text(3, "Gewertet wird nach der letzten Runde genau einmal.")
        h.kopf(3, "Spielende", KAPITEL, y=.06, x=.6)
        self.assertEqual(h.pfade()["Gewertet wird nach der letzten Runde genau einmal."], ["Ablauf", "Wertung"])

    def test_skalierte_schrift_zaehlt_nach_zeilenhoehe(self):
        self.assertEqual(gliederung._groesse(1.0, (0, 0, 100, 15)), 12)
        self.assertEqual(gliederung._groesse(9.6, (0, 0, 100, 40)), 10)

    def test_ganzer_satz_ist_keine_ueberschrift(self):
        h = grundheft()
        h.kopf(3, "Hier findet ihr alles ueber den Ablauf im Spiel.", KAPITEL).text(3, "Danach geht es mit dem Zaehlen weiter im Text.")
        self.assertEqual(h.pfade()["Danach geht es mit dem Zaehlen weiter im Text."][0], "Ablauf")

    def test_kapitelname_am_rand_wird_oberste_ebene(self):
        h = grundheft()
        for s in (5, 6, 7):
            h.kopf(s, f"Thema {'abc'[s - 5]}", SCHRITT).text(s, f"Regeltext auf der Seite {s} zu diesem Thema.")
            h.rand(s, "W E I T E R E   R E G E L N" if s == 5 else "Weitere Regeln")
        self.assertEqual(h.pfade(seiten=20)["Regeltext auf der Seite 5 zu diesem Thema."], ["Weitere Regeln", "Thema a"])

    def test_kapitel_beginnt_mitten_auf_der_seite(self):
        """Am Rand steht noch das vorige Kapitel: der Titel im Text gilt, und der Indexbau kommt durch."""
        h = Heft()
        for s in range(1, 9):
            h.kopf(s, f"Thema {'abcdefgh'[s - 1]}", SCHRITT).text(s, f"Regeltext auf der Seite {s} zum Thema.")
            if s == 4:
                h.kopf(4, "Wertung", KAPITEL, y=.6).text(4, "Gewertet wird genau einmal am Ende.")
            h.rand(s, "Spielablauf" if s < 5 else "Wertung")
        p = h.pfade(seiten=20)
        self.assertEqual(p["Regeltext auf der Seite 4 zum Thema."], ["Spielablauf", "Thema d"])
        self.assertEqual(p["Gewertet wird genau einmal am Ende."], ["Wertung"])
        self.assertEqual(p["Regeltext auf der Seite 5 zum Thema."], ["Wertung", "Thema e"])
        e = eintraege_aus(h)
        gliederung.trage_ein(e, gliederung.gliedere(h.elemente, h.zeilen, (), 20))
        self.assertEqual(sum(len(rag.gliederung_stuecke(x)) for x in e), 9)

    def test_wiederkehrende_randzeile_des_ganzen_hefts_ist_kein_kapitel(self):
        h = grundheft()
        for s in range(1, 6):
            h.rand(s, "Mein Spiel Anleitung")
        self.assertEqual(h.pfade(seiten=5)["Ziehe zwei Karten vom Stapel auf die Hand."], ["Ablauf", "Ziehen"])

    def test_lesezeichen_schlagen_die_schrift(self):
        h = Heft()
        toc = []
        for i in range(1, 9):
            h.kopf(i, f"{i}. Kapitel {'abcdefgh'[i - 1]}", TEXT)
            h.kopf(i, f"{i}.1 Teil {'abcdefgh'[i - 1]}", TEXT).text(i, f"Regeltext Nummer {i} steht in diesem Teil.")
            toc += [(1, f"{i}. Kapitel {'abcdefgh'[i - 1]}"), (2, f"{i}.1 Teil {'abcdefgh'[i - 1]}")]
        h.kopf(8, "8.1.1 Feinheiten", TEXT).text(8, "Eine Feinheit, die nicht im Verzeichnis steht.")
        p = h.pfade(toc)
        self.assertEqual(p["Regeltext Nummer 3 steht in diesem Teil."], ["3. Kapitel c", "3.1 Teil c"])
        self.assertEqual(p["Eine Feinheit, die nicht im Verzeichnis steht."], ["8. Kapitel h", "8.1 Teil h", "8.1.1 Feinheiten"])

    def test_ohne_ueberschriften_keine_gliederung(self):
        h = Heft().text(1, "Nur Text.").kopf(1, "Eins", KAPITEL).kopf(1, "Zwei", KAPITEL)
        self.assertEqual(gliederung.gliedere(h.elemente, h.zeilen), [])


def eintraege_aus(h, **felder):
    aus = []
    for s in sorted({o[0] for o, _, _ in h.elemente}):
        aus.append({"id": len(aus) + 1, "seite": s, "route": "text-roh", "typ": "regel", **felder,
                    "text": "\n".join(t for o, _, t in h.elemente if o[0] == s)})
    return aus


def gegliedert(h, **felder):
    e = eintraege_aus(h, **felder)
    gliederung.trage_ein(e, gliederung.gliedere(h.elemente, h.zeilen))
    return e


class TestEintragenUndSchneiden(unittest.TestCase):
    def test_text_bleibt_unveraendert(self):
        h = grundheft()
        self.assertEqual([e["text"] for e in gegliedert(h)], [e["text"] for e in eintraege_aus(h)])

    def test_jede_zeile_genau_einmal_ueberschrift_nur_im_pfad(self):
        h = grundheft()
        stuecke = [s for e in gegliedert(h) for s in rag.gliederung_stuecke(e)]
        texte = [t for o, l, t in h.elemente if l == "text"]
        self.assertEqual([z for _, t in stuecke for z in t.split("\n")], texte)

    def test_pfad_gilt_auf_der_naechsten_seite_weiter(self):
        h = grundheft().text(3, "Diese Seite setzt den Abschnitt ohne eigene Ueberschrift fort.")
        self.assertEqual(rag.gliederung_stuecke(gegliedert(h)[2])[0][0], ["Ablauf", "Ziehen", "Zaehlen"])

    def test_nachgetragene_seite_am_dateiende(self):
        h = grundheft().text(3, "Diese Seite setzt den Abschnitt ohne eigene Ueberschrift fort.")
        e = eintraege_aus(h)
        e = [e[0], e[2], e[1]]
        g = [x for x in gliederung.gliedere(h.elemente, h.zeilen) if not x[1].startswith("Diese Seite")]
        gliederung.trage_ein(e, g)                       # die Zeile ohne Gegenstueck erbt den Pfad von Seite 2, nicht 1
        self.assertEqual(rag.gliederung_stuecke(e[1])[0][0], ["Ablauf", "Ziehen", "Zaehlen"])

    def test_gleiche_zeile_zweimal_auf_einer_seite(self):
        """Derselbe Satz unter zwei Schritten: jeder gehoert zu seinem Schritt."""
        h = grundheft()
        h.kopf(3, "3. Kauf", SCHRITT).text(3, "Kosten: eine Muenze.").kopf(3, "4. Bau", SCHRITT).text(3, "Kosten: eine Muenze.")
        self.assertEqual([p[-1] for p, _ in rag.gliederung_stuecke(gegliedert(h)[2])], ["3. Kauf", "4. Bau"])

    def test_lange_absaetze_werden_nur_an_satzenden_geteilt(self):
        satz = "Dieser Satz beschreibt eine Regel, die man beim Spielen immer beachten muss. "
        h = grundheft().text(3, (satz * 20).strip())
        stuecke = [t for _, t in rag.gliederung_stuecke(gegliedert(h)[2])]
        self.assertGreater(len(stuecke), 2)
        self.assertTrue(all(t.endswith("muss.") and len(t) <= rag.STUECK_MAX for t in stuecke), stuecke)
        self.assertEqual(" ".join(stuecke), (satz * 20).strip())

    def test_geaenderter_text_bricht_ab(self):
        e = gegliedert(grundheft())[0]
        e["text"] = "Von Hand ergaenzte Zeile\n" + e["text"]
        with self.assertRaisesRegex(rag.KonfigFehler, "gliederung.py"):
            rag.gliederung_stuecke(e)

    def test_nur_text_roh_bekommt_abschnitte(self):
        h = grundheft()
        e = eintraege_aus(h) + [{"id": 9, "seite": 1, "route": "vision", "text": "Name: Aufbau"}]
        gliederung.trage_ein(e, gliederung.gliedere(h.elemente, h.zeilen))
        self.assertNotIn("abschnitte", e[-1])

    def test_ohne_gliederung_verschwindet_ein_altes_feld(self):
        e = gegliedert(grundheft())
        gliederung.trage_ein(e, [])
        self.assertFalse(any("abschnitte" in x for x in e))

    def test_falsches_pdf_faellt_auf(self):
        fremd = [((1, None), f"Zeile {i} aus einem anderen Heft", ["Fremd"], False) for i in range(20)]
        zahl = gliederung.trage_ein(eintraege_aus(grundheft()), fremd)
        self.assertEqual(zahl["ohne"], zahl["zeilen"])


def stueck(i, pfad, text, seite=1, **mehr):
    return {"doc": "knowledge", "seite": seite, "text": rag.titelvorsatz(pfad) + text, "spiel_id": "x", "chunk_id": i,
            "abschnittspfad": pfad, "gegliedert": True, **mehr}


class TestLiefern(unittest.TestCase):
    def setUp(self):
        self.c = [stueck(0, ["Aufbau"], "a" * 4500),
                  stueck(1, ["Aufbau", "Figur"], "Anfang der Figur.", 1),
                  stueck(2, ["Aufbau", "Figur", "1. Wuerfeln"], "Wirf vier.", 1),
                  stueck(3, ["Aufbau", "Figur", "2. Name"], "Nimm einen Namen.", 2),
                  stueck(4, ["Ablauf", "Lang"], "L1" + "x" * 1600, 3), stueck(5, ["Ablauf", "Lang"], "L2" + "x" * 1600, 3),
                  stueck(6, ["Ablauf", "Lang"], "L3" + "x" * 1600, 4), stueck(7, ["Ablauf", "Lang"], "L4" + "x" * 1600, 4)]

    def kontext(self, *pos):
        self.hits = rag.liefere_zweige([(i, 1.0) for i in pos], self.c)
        return rag.baue_kontext(self.hits)

    def test_treffer_im_unterpunkt_bringt_alle_schritte(self):
        k = self.kontext(1)
        self.assertEqual(k, "[knowledge, Seite 1]\nAufbau › Figur\nAnfang der Figur.\nAufbau › Figur › 1. Wuerfeln\nWirf vier.\n\n"
                            "[knowledge, Seite 2]\nAufbau › Figur › 2. Name\nNimm einen Namen.")

    def test_oberabschnitt_so_gross_wie_moeglich_aber_nicht_groesser(self):
        self.assertNotIn("aaa", self.kontext(2))          # "Aufbau" ganz waere ueber 4.000
        self.c[0]["text"] = rag.titelvorsatz(["Aufbau"]) + "a" * 3000
        self.assertIn("aaa", self.kontext(2))

    def test_weitere_treffer_bekommen_die_kleinere_grenze(self):
        self.c[0]["text"] = rag.titelvorsatz(["Aufbau"]) + "a" * 3000
        self.c.append(stueck(8, ["Ende"], "Schluss."))
        self.assertNotIn("aaa", self.kontext(8, 2))

    def test_langer_abschnitt_des_besten_treffers_wird_vervollstaendigt(self):
        """6.400 Zeichen: ueber der Grenze eines Zweigs, aber der Ablauf kommt ganz und in Heftfolge."""
        k = self.kontext(5)
        self.assertEqual([k.index(x) for x in ("L1", "L2", "L3", "L4")], sorted(k.index(x) for x in ("L1", "L2", "L3", "L4")))

    def test_zu_langer_abschnitt_nur_mit_nachbarn(self):
        self.c.append(stueck(8, ["Ablauf", "Lang"], "L5" + "x" * 1700, 5))        # zusammen ueber 8.000
        k = self.kontext(5)
        self.assertTrue(all(x in k for x in ("L1", "L2", "L3")))
        self.assertNotIn("L4", k)

    def test_vervollstaendigen_verdraengt_nichts(self):
        """Alle Treffer bleiben; was vom Abschnitt ein spaeterer Treffer brachte, wandert nach vorn in die Heftfolge."""
        self.c += [stueck(8, ["Ablauf", "Lang"], "L5" + "x" * 1400, 5), stueck(9, ["Ende"], "Schluss.", 9)]
        k = self.kontext(4, 8, 9)                         # ohne Vervollstaendigen: L1, L2 | L4, L5
        self.assertEqual([k.count(x) for x in ("L1", "L2", "L3", "L4", "L5", "Schluss.")], [1] * 6)
        self.assertEqual([k.index(x) for x in ("L1", "L2", "L3", "L4", "L5", "Schluss.")],
                         sorted(k.index(x) for x in ("L1", "L2", "L3", "L4", "L5", "Schluss.")))
        self.assertEqual([(h["chunk_id"], bool(h["lieferung"])) for h, _ in self.hits], [(4, True), (8, False), (9, True)])

    def test_kein_platz_dann_bleibt_es_wie_es_war(self):
        self.c += [stueck(8, ["Neben"], "n" * 2100, 8)]
        with mock.patch.object(rag, "GESAMT_MAX", 8000):
            k = self.kontext(5, 8)
        self.assertNotIn("L4", k)
        self.assertIn("nnn", k)

    def test_nur_der_abschnitt_des_besten_treffers(self):
        self.c.append(stueck(8, ["Ende"], "Schluss.", 9))
        self.assertNotIn("L4", self.kontext(8, 4))

    def test_nichts_doppelt(self):
        k = self.kontext(1, 3, 2)
        self.assertEqual(k.count("Nimm einen Namen."), 1)
        self.assertEqual([h["chunk_id"] for h, _ in self.hits], [1, 3, 2])

    def test_ueberlappende_nachbarn_nur_einmal(self):
        self.c = [stueck(i, ["Ablauf", "Lang"], f"N{i}" + "x" * 1000, i) for i in range(5)]
        k = self.kontext(1, 3)
        self.assertEqual([k.count(f"N{i}") for i in range(5)], [1] * 5)

    def test_was_nicht_mehr_passt_ist_kein_treffer(self):
        self.c.append(stueck(8, ["Ende"], "Schluss.", 9))
        self.c.append(stueck(9, ["Noch"], "n" * 2400, 10))
        k = self.kontext(5, 9, 8)
        self.assertNotIn("nnn", k)
        self.assertEqual([h["chunk_id"] for h, _ in self.hits], [5, 8])       # kleiner Treffer danach passt noch
        self.assertIn("Schluss.", k)

    def test_erster_treffer_immer_geliefert(self):
        self.c.append(stueck(8, ["Riese"], "r" * 9000))
        self.assertIn("rrr", self.kontext(8))

    def test_andere_buecher_und_fassungen_bleiben_draussen(self):
        for c in self.c:
            c.update(buch_id="a", titel="A", fassung="1", seite_pdf=c["seite"])
        self.c.append(stueck(8, ["Aufbau", "Figur"], "Fremdes Buch.", buch_id="b", titel="B", fassung="1"))
        self.c.append(stueck(9, ["Aufbau", "Figur"], "Alte Fassung.", buch_id="a", titel="A", fassung="0"))
        k = self.kontext(1)
        self.assertNotIn("Fremdes", k)
        self.assertNotIn("Alte", k)

    def test_heftfolge_statt_dateifolge(self):
        """Seite 2 wurde nachgetragen und steht am Dateiende: geliefert wird trotzdem 1, 2, 3."""
        self.c = [stueck(0, ["Omen"], "erst", 1), stueck(1, ["Omen"], "dritt", 3), stueck(2, ["Omen"], "zweit", 2)]
        k = self.kontext(1)
        self.assertEqual([k.index(x) for x in ("erst", "zweit", "dritt")], sorted(k.index(x) for x in ("erst", "zweit", "dritt")))

    def test_fusszeile_und_mitschrift_nennen_das_gelieferte(self):
        self.kontext(1, 3)
        self.assertIn("S. 1 mit S. 2 (1.000), S. 2 (1.000)", op.fundstellen_spiel(self.hits, "Probe"))
        m = op.treffer_fuer_mitschrift(self.hits)
        self.assertEqual([x["seite"] for x in m[0]["lieferung"]], [1, 2])
        self.assertIn("Nimm einen Namen.", m[0]["lieferung"][1]["text"])
        self.assertEqual(m[1]["lieferung"], [])
        self.assertNotIn("lieferung", op.treffer_fuer_mitschrift([({"seite": 1, "text": "x"}, .5)])[0])

    def test_ungegliederte_treffer_unveraendert(self):
        alt = {"doc": "knowledge", "seite": 5, "text": "Effekt: ziehe 1 Karte", "spiel_id": "x", "chunk_id": 20}
        self.assertIs(rag.liefere_zweige([(0, .5)], [alt])[0][0], alt)
        self.c.append(alt)
        self.assertIn("[knowledge, Seite 5]\nEffekt: ziehe 1 Karte", self.kontext(1, 8))


class TestNummerierteUeberschrift(unittest.TestCase):
    """"Was passiert in Phase 2?" liefert den Abschnitt "Phase 2: ..." direkt, ohne die Suche."""
    def setUp(self):
        self.c = [stueck(0, ["Phase 1: Planen"], "Waehle Karten.", 1), stueck(1, ["Phase 2: Zahltag"], "Zahle Gehalt.", 2),
                  stueck(2, ["Phase 2: Zahltag", "Ausnahmen"], "Lehrlinge sind frei.", 2),
                  stueck(3, ["Phase 12: Ende"], "Zaehle Punkte.", 9), stueck(4, ["Energie"], "Energie ist blau.", 3)]

    def n(self, frage):
        return rag.nummerierte_ueberschrift(frage, self.c)

    def test_ganzer_abschnitt_mit_unterpunkten(self):
        self.assertEqual(self.n("Was passiert in Phase 2?"), [1, 2])
        self.assertEqual(self.n("erklär mir phase 2"), [1, 2])

    def test_ausgeschriebene_zahl(self):
        self.assertEqual(self.n("Was muss ich in Phase zwei machen?"), [1, 2])
        self.assertEqual(self.n("Was ist Phase zwölf?"), [3])

    def test_andere_nummer_ist_nicht_gemeint(self):
        self.assertEqual(self.n("Was passiert in Phase 1?"), [0])           # nicht auch Phase 12
        self.assertEqual(self.n("Was passiert in Phase 3?"), [])
        self.assertEqual(self.n("Ich habe 2 Karten in dieser Phase"), [])

    def test_ohne_nummer_bleibt_es_bei_der_suche(self):
        self.assertEqual(self.n("Wie viel Energie kostet das?"), [])

    def test_mehrfach_vergebene_nummer_bleibt_offen(self):
        self.c.append(stueck(5, ["Bauen", "Phase 2: Mauern"], "Setze Steine.", 7))
        self.assertEqual(self.n("Was passiert in Phase 2?"), [])

    def test_zu_langer_abschnitt_als_uebersicht(self):
        """Eigener Text ganz, dazu der Anfang jedes Unterpunkts, in Heftfolge und hoechstens ZWEIG_ERSTER."""
        self.c = [stueck(0, ["Phase 3: Arbeit"], "Einleitung.", 1)]
        for u in range(3):
            self.c += [stueck(1 + 3 * u + i, ["Phase 3: Arbeit", f"Punkt {'abc'[u]}"], f"{'abc'[u]}{i}" + "x" * 1100, 2 + u) for i in range(3)]
        self.assertEqual(self.n("Phase 3?"), [0, 1, 4, 7])
        self.c[0]["text"] += "y" * 2500
        self.assertEqual(self.n("Phase 3?"), [0, 1])

    def test_kommt_vor_die_treffer_und_verdraengt_keinen(self):
        embs = np.eye(5, dtype=np.float32)
        for c in self.c:
            c["spiel_id"] = "x"
        frage = np.array([[.1, 0, 0, .9, .5]], dtype=np.float32)
        with mock.patch.object(rag, "embed", lambda t: frage), mock.patch.object(rag, "pruefe_spiel_id", lambda s: s):
            ohne = [h["chunk_id"] for h, _ in rag.retrieve("Was gilt?", self.c, embs, k=2)]
            mit = rag.retrieve("Was gilt in Phase 2?", self.c, embs, k=2)
        self.assertEqual(ohne, [3, 4])
        self.assertEqual([h["chunk_id"] for h, _ in mit], [1, 3, 4])
        self.assertIn("Lehrlinge sind frei.", rag.baue_kontext(mit).split("Phase 12")[0])

    def test_treffer_der_schon_gefunden_war_kommt_nicht_doppelt(self):
        embs = np.eye(5, dtype=np.float32)
        with mock.patch.object(rag, "embed", lambda t: np.array([[0, .9, .8, 0, .1]], dtype=np.float32)):
            mit = rag.retrieve("Phase 2?", self.c, embs, k=2)
        self.assertEqual([h["chunk_id"] for h, _ in mit], [1, 2])
        self.assertEqual(rag.baue_kontext(mit).count("Zahle Gehalt."), 1)


def vektor(texte):
    aus = np.zeros((len(texte), 64), dtype=np.float32)
    for i, t in enumerate(texte):
        for w in t.lower().split():
            aus[i, sum(map(ord, w)) % 64] += 1
    return aus


class TestIndex(unittest.TestCase):
    """Vom Eintrag bis zum Kontext ueber den echten Index, Altbestand und Buch."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.data, self.idx = os.path.join(self.tmp, "data"), os.path.join(self.tmp, "i.sqlite")
        for ziel, wert in (("embed", vektor), ("DATA_DIR", self.data), ("INDEX_PATH", self.idx)):
            p = mock.patch.object(rag, ziel, wert)
            p.start()
            self.addCleanup(p.stop)

    def schreibe(self, pfad, daten):
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(daten if isinstance(daten, str) else "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in daten))

    def frage(self, spiel):
        rag.aktualisiere_index([spiel], pfad=self.idx, data_dir=self.data, ausgabe=lambda *_: None)
        con = rag.oeffne_index(self.idx)
        self.addCleanup(con.close)
        return rag.baue_kontext(rag.retrieve("Wirf vier Wuerfel und streiche den kleinsten.", spiel_id=spiel, index=con, k=1))

    def test_altbestand(self):
        self.schreibe(f"{self.data}/probe/spiel.json", json.dumps({"spiel_id": "probe", "name": "Probe", "sprache": "de"}))
        self.schreibe(f"{self.data}/probe/knowledge.jsonl", gegliedert(grundheft(), spiel_id="probe", spiel="Probe"))
        k = self.frage("probe")
        self.assertIn("[knowledge, Seite 1]\nAufbau\n", k)
        self.assertIn("Lege alle Karten offen aus", k)
        self.assertNotIn("Ziehe zwei Karten", k)

    def test_buch(self):
        buch = {"buch_id": "grund", "titel": "Grundspiel", "fassung": "1.0", "sprache": "de", "inhaltsart": "regeltext", "quelle": "h.pdf",
                "seitenzahlen": {"quelle": "versatz", "versatz": 0}}
        self.schreibe(f"{self.data}/probe/spiel.json", json.dumps(
            {"spiel_id": "probe", "name": "Probe", "sprache": "de", "buecher": [buch]}))
        e = gegliedert(grundheft(), spiel_id="probe", spiel="Probe", buch_id="grund")
        self.schreibe(f"{self.data}/probe/buecher/grund/knowledge.jsonl", e)
        k = self.frage("probe")
        self.assertIn("[Grundspiel (1.0), S. 1]\nAufbau\n", k)
        self.assertIn("Lege alle Karten offen aus", k)

    def test_buchstuecke_tragen_typ_und_inhaltsart_ihres_abschnitts(self):
        buch = {"buch_id": "grund", "inhaltsart": "regeltext", "inhaltsarten": [{"praefix": ["Ablauf"], "inhaltsart": "beispiel"}]}
        s = rag.buch_stuecke(gegliedert(grundheft(), typ="meta"), buch)
        self.assertEqual({(x["abschnittspfad"][0], x["inhaltsart"], x["typ"]) for x in s},
                         {("Aufbau", "regeltext", "meta"), ("Ablauf", "beispiel", "meta")})

    def test_stand_unterscheidet_code_mit_und_ohne_gliederung(self):
        """Rueckweg: alter Code (reiner Datei-Hash) darf den gegliederten Index nicht fuer aktuell halten."""
        import hashlib
        def alt(p):
            with open(p, "rb") as f:
                return hashlib.sha256(f.read() + b"\0k").hexdigest()
        p = os.path.join(self.tmp, "k.jsonl")
        self.schreibe(p, eintraege_aus(grundheft()))
        self.assertEqual(rag.fingerprint(p, "k"), alt(p))
        self.schreibe(p, gegliedert(grundheft()))
        self.assertNotEqual(rag.fingerprint(p, "k"), alt(p))

    def test_ohne_feld_wie_bisher(self):
        e = eintraege_aus(grundheft())
        self.assertEqual(rag.indexiere_stuecke(e, 100, 20),
                         [(x["seite"], "regel", s) for x in e for s in rag.zerteile(x["text"], 100, 20)])


class TestNachtragen(unittest.TestCase):
    def lauf(self, texte):
        """main() ohne Docling: die Elemente kommen vorgegeben, das Ziel ist eine echte Datei."""
        h = grundheft()
        with tempfile.TemporaryDirectory() as d:
            ziel = os.path.join(d, "knowledge.jsonl")
            vorher = "".join(json.dumps(e) + "\n" for e in eintraege_aus(h))
            with open(ziel, "w") as f:
                f.write(vorher)
            auto = mock.MagicMock()
            auto.gliederungs_elemente.return_value = [(o, l, t if texte else "Fremd " + t) for o, l, t in h.elemente]
            zeilen = {s: [dict(z, n=z["n"] if texte else "fremd" + z["n"]) for z in zz] for s, zz in h.zeilen.items()}
            einlesen = mock.MagicMock()
            einlesen._schreibe_atomar = lambda p, inhalt: pathlib.Path(p).write_text(inhalt)
            classify = mock.MagicMock()
            classify.ziel.return_value = ziel
            with mock.patch.dict("sys.modules", auto_ingest=auto, einlesen=einlesen, classify=classify), \
                    mock.patch.object(gliederung, "pdf_zeilen", lambda pdf: (zeilen, [], 2)), \
                    contextlib.redirect_stdout(io.StringIO()):
                try:
                    gliederung.main(["probe", "--pdf", "h.pdf"])
                    fehler = None
                except SystemExit as e:
                    fehler = str(e)
            with open(ziel) as f:
                return fehler, f.read() == vorher

    def test_traegt_nach(self):
        self.assertEqual(self.lauf(True), (None, False))

    def test_falsches_pdf_schreibt_nichts(self):
        fehler, gleich = self.lauf(False)
        self.assertIn("falsches PDF", fehler)
        self.assertTrue(gleich)


@unittest.skipUnless(pymupdf, "braucht pymupdf")
class TestPdf(unittest.TestCase):
    def test_zeilen_mit_groesse_und_lage(self):
        with tempfile.TemporaryDirectory() as d:
            pfad = os.path.join(d, "h.pdf")
            doc = pymupdf.open()
            seite = doc.new_page(width=400, height=600)
            seite.insert_text((40, 60), "Aufbau", fontsize=30, fontname="hebo")
            seite.insert_text((40, 580), "Fusszeile", fontsize=8)
            doc.set_toc([[1, "Aufbau", 1]])
            doc.save(pfad)
            zeilen, toc, n = gliederung.pdf_zeilen(pfad)
        self.assertEqual((toc, n), ([(1, "Aufbau")], 1))
        a, f = zeilen[1]
        self.assertEqual((a["n"], a["groesse"], a["fett"], f["fett"]), ("aufbau", 30, True, False))
        self.assertGreater(f["y"], gliederung.RAND_UNTEN)
        self.assertLess(a["x"], .2)


if __name__ == "__main__":
    unittest.main()
