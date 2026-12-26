#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests fuer classify.auswerten() -- laeuft ohne Ollama und ohne Modell.

    python test_classify.py

Der Fall-Katalog FAELLE ist die Messgrundlage aus der Fix-Liste (A4):
17 realistische Modellantworten. Er reproduziert beide dort veroeffentlichten
Zahlen (8 von 17 falsch mit der alten Code-Reihenfolge, 1 von 17 mit der
umgedrehten Reihenfolge) -- test_reihenfolge_* pinnt das fest, damit niemand
den Katalog spaeter unbemerkt entschaerft.
"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis
import classify

# (Modellantwort, korrekte Kategorie)
FAELLE = [
    # --- die acht Faelle, die die alte Substring-Auswertung falsch loeste ---
    ("Das ist eine regel, kein flavor.", "regel"),
    ("Das ist kein flavor, sondern eine regel.", "regel"),
    ("Eindeutig eine Regel - kein Flavor-Text, keine Meta-Angabe.", "regel"),
    ("Es handelt sich um eine Spielregel und nicht um Flavor.", "regel"),
    ("Antwort: regel (der Abschnitt beschreibt eine Mechanik, nicht nur Flavor)", "regel"),
    ("Weder flavor noch meta: regel.", "regel"),
    ("regel, kein meta", "regel"),
    ("<think>Ist das flavor oder regel? ...</think>\nregel", "regel"),
    # --- einwortige und kurze Antworten (der vom Prompt verlangte Normalfall) ---
    ("regel", "regel"),
    ("flavor", "flavor"),
    ("meta", "meta"),
    ("Kategorie: flavor", "flavor"),
    ("Ich wuerde sagen: Spielregel.", "regel"),
    # --- der Fall, an dem die bloss umgedrehte Reihenfolge scheitert ---
    ("Kein Regelinhalt, sondern flavor.", "flavor"),
    # --- weitere Antworten, die schon vorher richtig liefen ---
    ("Inhaltsverzeichnis der Anleitung, also meta.", "meta"),
    ("Das ist reine Werbung: flavor.", "flavor"),
    ("meta (Impressum)", "meta"),
]


def alte_auswertung(antwort, reihenfolge):
    """Die Substring-Auswertung aus classify.py vor dem Fix (HEAD 703e782:31-35)."""
    a = antwort.strip().lower()
    for t in reihenfolge:
        if t in a:
            return t
    return "regel"


def falschzahl(funktion):
    return sum(1 for antwort, soll in FAELLE if funktion(antwort) != soll)


class TestKatalog(unittest.TestCase):
    def test_katalog_hat_17_faelle(self):
        self.assertEqual(len(FAELLE), 17)

    def test_reihenfolge_code_loest_8_von_17_falsch(self):
        # Referenzmessung, keine Anforderung an den neuen Code.
        self.assertEqual(
            falschzahl(lambda a: alte_auswertung(a, ("flavor", "meta", "regel"))), 8)

    def test_reihenfolge_umgedreht_loest_1_von_17_falsch(self):
        # Belegt: blosses Umdrehen der Reihenfolge reicht nicht.
        self.assertEqual(
            falschzahl(lambda a: alte_auswertung(a, ("regel", "meta", "flavor"))), 1)


class TestAuswerten(unittest.TestCase):
    def test_alle_17_faelle(self):
        falsch = [(a, classify.auswerten(a), soll)
                  for a, soll in FAELLE if classify.auswerten(a) != soll]
        self.assertEqual(falsch, [], f"{len(falsch)} von {len(FAELLE)} falsch: {falsch}")

    def test_einwortig_greift_zuerst(self):
        # Der Prompt verlangt EIN Wort; dieser Weg darf nicht an Heuristik haengen.
        for kat in ("regel", "flavor", "meta"):
            self.assertEqual(classify.auswerten(kat), kat)
            self.assertEqual(classify.auswerten(f"  {kat.upper()}\n"), kat)

    def test_think_block_wird_entfernt(self):
        self.assertEqual(
            classify.auswerten("<think>flavor? meta? nein.</think>\nregel"), "regel")
        self.assertEqual(
            classify.auswerten("<think>regel oder meta?</think>\nflavor"), "flavor")
        # unabgeschlossener think-Block (abgeschnittene Antwort)
        self.assertEqual(classify.auswerten("<think>vielleicht flavor"), "regel")

    def test_letzte_zeile_entscheidet(self):
        self.assertEqual(
            classify.auswerten("Ueberlegung: flavor waere denkbar.\nmeta"), "meta")

    def test_wortgrenzen_statt_substring(self):
        # "Spielregel"/"Regelinhalt" sind keine eigenstaendige Nennung von "regel",
        # "Flavor-Text" dagegen schon.
        self.assertEqual(classify.auswerten("Das ist reiner Flavor-Text."), "flavor")
        self.assertEqual(classify.auswerten("Enthaelt Regelinhalt."), "regel")

    def test_kompositum_allein_verwirft_nicht(self):
        # Nur ein Kompositum ("Flavortext", "Metatext") ist keine eigenstaendige
        # Nennung. Es zum Verwerfen zu genuegen zu lassen, waere die
        # Substring-Logik durch die Hintertuer -- lieber regel (Rauschen bleibt
        # im Index) als eine Regel wegen eines Wortteils loeschen.
        for antwort in ("flavortext", "Metatext", "Spielflavor", "Deko-Flavortext"):
            self.assertEqual(classify.auswerten(antwort), "regel", antwort)
        # Als eigenes Wort (auch am Bindestrich) zaehlt es dagegen.
        self.assertEqual(classify.auswerten("Das ist Flavor-Text."), "flavor")

    def test_mehrere_kategorien_verwerfen_nicht(self):
        # Zweifelsfall: darf NIE flavor/meta liefern, sonst fliegt der Chunk
        # bei DROP_TYPES=flavor,meta aus dem Index.
        for antwort in ("flavor oder regel, schwer zu sagen",
                        "regel, flavor und meta kommen alle vor",
                        "Ist das flavor oder meta?"):
            self.assertEqual(classify.auswerten(antwort), "regel", antwort)

    def test_negierte_kategorie_zaehlt_nicht(self):
        self.assertEqual(classify.auswerten("kein flavor"), "regel")
        self.assertEqual(classify.auswerten("Das ist flavor, keine regel."), "flavor")

    def test_fallback_bei_unbrauchbarer_antwort(self):
        for antwort in ("", "   ", "Weiss ich nicht.", "Kategorie: unklar",
                        "Der Ausschnitt beschreibt den Spielaufbau."):
            self.assertEqual(classify.auswerten(antwort), "regel", repr(antwort))

    def test_nie_etwas_anderes_als_die_drei_kategorien(self):
        for antwort, _ in FAELLE:
            self.assertIn(classify.auswerten(antwort), ("regel", "flavor", "meta"))


class TestDocstringZusage(unittest.TestCase):
    """Die Zusage des Modul-Docstrings muss die Wirkung sein, nicht nur der Text."""

    def test_fallback_ist_regel(self):
        self.assertEqual(classify.FALLBACK, "regel")

    def test_keine_fehlklassifikation_in_richtung_verwerfen(self):
        # Die Richtung ist der eigentliche Schaden: eine Regel als flavor/meta
        # zu taggen loescht sie aus dem Index. Umgekehrt bleibt nur Rauschen drin.
        verworfen = [(a, classify.auswerten(a)) for a, soll in FAELLE
                     if soll == "regel" and classify.auswerten(a) != "regel"]
        self.assertEqual(verworfen, [])


class TestNachvollziehbarkeit(unittest.TestCase):
    """Am fertigen Lauf muss ablesbar sein, WER entschieden hat: Modell oder Code."""

    def _lauf(self, antworten):
        import contextlib, io as _io, json, os, tempfile, types
        alt = (classify.KNOW, classify.requests)
        with tempfile.TemporaryDirectory() as tmp:
            know = os.path.join(tmp, "knowledge.jsonl")
            with open(know, "w") as f:
                for i, _ in enumerate(antworten, 1):
                    f.write(json.dumps({"id": i, "seite": i, "text": f"Chunk {i}"}) + "\n")
            folge = iter(antworten)

            class FakeRequests:
                @staticmethod
                def post(*_a, **_k):
                    inhalt = next(folge)
                    return types.SimpleNamespace(
                        raise_for_status=lambda: None,
                        json=lambda: {"message": {"content": inhalt}})

            try:
                classify.KNOW = know
                classify.requests = FakeRequests
                with contextlib.redirect_stdout(_io.StringIO()) as ausgabe:
                    classify.main()
                with open(know) as f:
                    return [json.loads(l) for l in f], ausgabe.getvalue()
            finally:
                classify.KNOW, classify.requests = alt

    def test_rohantwort_wird_mitgeschrieben(self):
        saetze, _ = self._lauf(["flavor", "Das ist eine regel, kein flavor.", "meta"])
        self.assertEqual([e["typ"] for e in saetze], ["flavor", "regel", "meta"])
        self.assertEqual([e["typ_antwort"] for e in saetze],
                         ["flavor", "Das ist eine regel, kein flavor.", "meta"])

    def test_seite_bleibt_erhalten(self):
        # classify.py schreibt knowledge.jsonl neu -- das 'seite'-Feld aus der
        # Ingestion darf dabei nicht verloren gehen.
        saetze, _ = self._lauf(["regel", "flavor"])
        self.assertEqual([e["seite"] for e in saetze], [1, 2])

    def test_verworfene_chunks_nennen_die_modellantwort(self):
        _, ausgabe = self._lauf(["Kategorie: flavor", "regel"])
        self.assertIn("Modell sagte: 'Kategorie: flavor'", ausgabe)

    def test_gedeutete_antworten_werden_gezaehlt(self):
        _, ausgabe = self._lauf(["regel", "Antwort: flavor", "meta"])
        self.assertIn("1 von 3 Modellantworten waren nicht einwortig", ausgabe)



class TestGemischteSeiten(unittest.TestCase):
    """Eine Regel unter viel Erzaehlung darf die Seite nicht mitreissen (Fall: Spielerzahl auf der Einleitungsseite)."""
    ERZAEHLUNG = "Der Wind heult durch die leeren Gassen, und niemand wagt sich mehr hinaus.\n" * 12
    REGEL = "2.1 Spielerzahl: Das Spiel eignet sich fuer 3 bis 5 Personen.\n"

    def lauf(self, text, ganz="flavor"):
        """Attrappe: der ganze Text bekommt `ganz`, ein Stueck ist genau dann regel, wenn "Spielerzahl" darin steht."""
        gefragt = []

        def classify_(t, fest=False):
            gefragt.append(t)
            self.assertEqual(fest, t != text)       # Stuecke mit Temperatur 0, sonst schwankt das Urteil
            k = ganz if t == text else "regel" if "Spielerzahl" in t else "flavor"
            return k, k
        with mock.patch.object(classify, "classify", classify_):
            return classify.klassifiziere_eintrag(text), gefragt

    def test_eine_regel_behaelt_die_seite(self):
        for ganz in ("flavor", "meta"):
            for text in (self.ERZAEHLUNG + self.REGEL, self.REGEL + self.ERZAEHLUNG):
                e, gefragt = self.lauf(text, ganz)
                self.assertEqual((e["typ"], e["typ_antwort"], e["typ_stuecke"].count("regel")), ("regel", ganz, 1))
                self.assertEqual(len(gefragt), 1 + len(e["typ_stuecke"]))

    def test_reine_erzaehlung_und_verzeichnis_fallen_weiter_weg(self):
        for ganz in ("flavor", "meta"):
            e, _ = self.lauf(self.ERZAEHLUNG, ganz)
            self.assertEqual((e["typ"], set(e["typ_stuecke"])), (ganz, {"flavor"}))

    def test_regel_und_kurze_eintraege_kosten_genau_einen_aufruf(self):
        e, gefragt = self.lauf(self.ERZAEHLUNG, "regel")
        self.assertEqual((e, len(gefragt)), ({"typ": "regel", "typ_antwort": "regel"}, 1))
        kurz = "x" * (classify.STUECK_AB - 1)
        e, gefragt = self.lauf(kurz)
        self.assertEqual((e, len(gefragt)), ({"typ": "flavor", "typ_antwort": "flavor"}, 1))

    def test_temperatur_0_nur_fuer_stuecke(self):
        bekam = []

        class Antwort:
            raise_for_status = staticmethod(lambda: None)
            json = staticmethod(lambda: {"message": {"content": "flavor"}})
        with mock.patch.object(classify.requests, "post", lambda url, json, timeout: bekam.append(json) or Antwort):
            classify.klassifiziere_eintrag(self.ERZAEHLUNG)
        self.assertNotIn("options", bekam[0])
        self.assertGreater(len(bekam), 1)
        self.assertEqual([b.get("options") for b in bekam[1:]], [{"temperature": 0}] * (len(bekam) - 1))

    def test_stuecke_verlieren_nichts_und_sind_nicht_zu_lang(self):
        lang = "wort " * 300
        for text in (self.ERZAEHLUNG + self.REGEL, lang, "a\n\n\nb", "x" * 1300, lang + "\n" + self.REGEL):
            s = classify.stuecke(text)
            self.assertEqual("".join("".join(s).split()), "".join(text.split()))
            self.assertLessEqual(max(map(len, s)), classify.STUECK_ZEICHEN + 1)
        self.assertEqual(classify.stuecke("\n \n"), [])

    def test_main_schreibt_die_stuecke_nennt_die_seite_und_raeumt_alte_auf(self):
        text = self.ERZAEHLUNG + self.REGEL
        with tempfile.TemporaryDirectory() as tmp:
            know = os.path.join(tmp, "knowledge.jsonl")
            with open(know, "w") as f:
                f.write(json.dumps({"id": 1, "seite": 8, "text": text}) + "\n")
                f.write(json.dumps({"id": 2, "seite": 9, "text": "Kurz.", "typ_stuecke": ["alt"]}) + "\n")

            def classify_(t, fest=False):
                k = "flavor" if t == text else "regel" if "Spielerzahl" in t or t == "Kurz." else "flavor"
                return k, k
            with mock.patch.object(classify, "KNOW", know), mock.patch.object(classify, "classify", classify_), \
                    contextlib.redirect_stdout(io.StringIO()) as aus:
                classify.main()
            with open(know) as f:
                a, b = [json.loads(z) for z in f]
        self.assertEqual((a["typ"], a["typ_antwort"]), ("regel", "flavor"))
        self.assertNotIn("typ_stuecke", b)
        self.assertRegex(aus.getvalue(), r"S\. 8: Modell sagte 'flavor', aber 1 von \d+ Stuecken sind regel")


if __name__ == "__main__":
    unittest.main(verbosity=2)
