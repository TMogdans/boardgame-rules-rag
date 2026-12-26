#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Suchanfrage ohne den Spielnamen (rag.suchanfrage) -- Spec suchanfrage-ohne-name, Fassung 1a
(.specify/specs/suchanfrage-ohne-name/spec.md): REQ-SON-1 bis -6, -8 (1), -12 (c), -13.

    python test_suchanfrage.py

Ohne Netz, ohne Ollama, ohne echte Daten. Katalog (52 Titel), Markierung M und die 100 Fragen stammen
aus test_chat.py, die Pipe-Fixtures aus test_pipe_index.py (hier als Literale nachgebaut). Die Sollwerte
stehen als Literale da -- der Prototyp der Spec (vorabmessung.py) wird NICHT importiert.

Spec-PR: jeder Test ist einzeln mit @unittest.skip("devloop: REQ-SON-<n> ...") markiert und traegt
[REQ-SON-<n>] in der ersten Docstring-Zeile. implement entfernt NUR das skip.

Vom Test erwartete Schnittstelle (aus der Spec abgeleitet, Namen hier festgelegt):
    rag.suchanfrage(frage, verlauf, spiel=None, wb=None) -> str
        spiel: Anzeigename des gewaehlten Spiels (wie rag.spiel_im_chat ihn liefert);
        wb:    rag.chat_woerterbuch(katalog, markiert) -- mit Markierung wirkt das Entfernen.
Verwendet werden sonst nur Teile des bestehenden Codes: rag.chat_woerterbuch, rag.chat_nennungen,
rag.chat_norm, rag.katalog_aus_index und die Felder wb.get / wb.markiert / wb.maxkey.
"""
import hashlib
import inspect
import os
import random
import re
import statistics
import sys
import time
import unittest

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis
import rag  # noqa: E402
import test_chat as T  # noqa: E402  -- nur Testdaten: KATALOG, M, FRAGEN, SPIELE, LISTE_A

PRAEPOSITIONEN = {"in", "im", "bei", "beim", "fuer", "zu", "zum", "von", "vom", "aus"}   # REQ-SON-3 (a), nach chat_norm
_WORT = re.compile(r"[^\W_]+")

FCM = "Food Chain Magnate"
BIRMINGHAM, LANCASHIRE = "Brass: Birmingham", "Brass: Lancashire"


def wb_m():
    """Woerterbuch des Katalogs aus test_chat.py mit Markierung M (REQ-SPF-15)."""
    return rag.chat_woerterbuch(T.KATALOG, T.M)


def wb_pipe(mit_lancashire):
    """Katalog der Pipe-Fixtures (test_pipe_index.py): FCM (FCM, Food Chain) und Brass: Birmingham (Brass)
    markiert; optional Brass: Lancashire (Alias Brass, nicht markiert) wie test_mehrdeutig_fragt_nach."""
    spiele = [{"spiel_id": "food-chain-magnate", "name": FCM, "aliase": ["FCM", "Food Chain"]},
              {"spiel_id": "brass-birmingham", "name": BIRMINGHAM, "aliase": ["Brass"]}]
    if mit_lancashire:
        spiele.append({"spiel_id": "brass-lancashire", "name": LANCASHIRE, "aliase": ["Brass"]})
    return rag.chat_woerterbuch(rag.katalog_aus_index(spiele)[0], {FCM, BIRMINGHAM})


# (Text, gewaehltes Spiel, Soll) -- Katalog aus test_chat.py mit M. Sollwerte als Literale (aus Spec, REQ-SON-2/-3/-5).
FAELLE_2 = [
    ("Wie punktet man in Food Chain Magnate?", FCM, "Wie punktet man?"),
    ("Wer beginnt bei FCM?", FCM, "Wer beginnt?"),
    ("Wie geht der Marketingteil in Food Chain?", FCM, "Wie geht der Marketingteil?"),
    ("Was kostet ein Projekt bei Terraforming?", "Terraforming Mars", "Was kostet ein Projekt?"),
    ("Wie viele Eier bei Fluegelschlag?", "Flügelschlag", "Wie viele Eier?"),
    ("Ist Carcassonne wie Codenames?", "Codenames", "Ist Carcassonne wie?"),     # O2 A: anderes Spiel bleibt
    ("Ist Carcassonne wie Codenames?", "Carcassonne", "Ist wie Codenames?"),
    ("Ist Food Chain Magnate wie Food Chain Magnate?", FCM, "Ist wie?"),          # jedes Vorkommen
    ("Was kostet Werbung in Food Chain Magnat?", FCM, "Was kostet Werbung Magnat?"),   # nur der Alias "Food Chain" (G3)
    # unveraendert: keine Nennung des gewaehlten Spiels nach Spec 6
    ("Concordias Ende?", "Concordia", "Concordias Ende?"),                       # Beugung (E7, G3)
    ("Wie in Carcasonne?", "Carcassonne", "Wie in Carcasonne?"),                 # Tippfehler
    ("Kann ich wie in Dominion Karten kaufen?", "Kingdomino", "Kann ich wie in Dominion Karten kaufen?"),
    ("Wie viel Mars-Geld?", "Terraforming Mars", "Wie viel Mars-Geld?"),         # "Mars" ist keine Schreibweise
    ("Wie endet das Spiel?", "Concordia", "Wie endet das Spiel?"),               # "Das Spiel" nicht markiert
]
FAELLE_3 = [
    ("Spirit-Island-Regeln zur Angst?", "Spirit Island", "Regeln zur Angst?"),                    # (b) Bindestrich
    ("Was macht Carcassonne's Abt?", "Carcassonne", "Was macht Abt?"),                            # (c) Apostroph-s
    ("Welche Aktionen kann ich bei Concordia auf dem Meer machen?", "Concordia",
     "Welche Aktionen kann ich auf dem Meer machen?"),                                            # (a) Praeposition
    ("Woher weiß ich bei Carcassonne, was eine Wiese zählt?", "Carcassonne",
     "Woher weiß ich, was eine Wiese zählt?"),                                                    # (d) kein Leerraum vor ,
    ("Kingdomino: wer beginnt?", "Kingdomino", "wer beginnt?"),                                   # (d) Trenner vorn
    ("Wer beginnt, FCM?", FCM, "Wer beginnt?"),                                                   # (d) Trenner am Ende
    ("Wer, FCM, beginnt?", FCM, "Wer, beginnt?"),                                                 # (d) doppelte Trenner
    ("Wie in Food Chain Magnate punkten?", FCM, "Wie punkten?"),                                  # "in" steht direkt davor
    ("Was steht in der Regel zu FCM?", FCM, "Was steht in der Regel?"),                           # nur "zu" faellt
    ("Was steht aus dem Spiel bei FCM?", FCM, "Was steht aus dem Spiel?"),                        # nur EINE Praeposition
]
FAELLE_5 = [
    ("Und in Concordia?", "Concordia", "Und?"),                    # ein Wort bleibt: gesucht wird mit dem Rest (G2)
    ("Concordia", "Concordia", "Concordia"),                       # nichts uebrig -> unveraendert
    ("In Concordia?", "Concordia", "In Concordia?"),
    ("bei FCM!", FCM, "bei FCM!"),
]
# Katalog der Pipe-Fixtures (REQ-SON-2 (3), REQ-SON-9): (Text, gewaehltes Spiel, mit Lancashire, Soll)
PIPE_FAELLE = [
    ("Wie verdiene ich Geld in Food Chain Magnate?", FCM, False, "Wie verdiene ich Geld?"),
    ("Wie verdiene ich Geld in Food Chain Magnet?", FCM, False, "Wie verdiene ich Geld Magnet?"),
    ("Ist Food Chain Magnate wie Brass?", BIRMINGHAM, False, "Ist Food Chain Magnate wie?"),
    ("Wie viel Geld gibt es bei Brass Birmingham?", BIRMINGHAM, False, "Wie viel Geld gibt es?"),
    ("Wie baue ich die Kette bei Brass?", BIRMINGHAM, False, "Wie baue ich die Kette?"),
    ("Ist das wie Food Chain Magnate?", BIRMINGHAM, False, "Ist das wie Food Chain Magnate?"),
    ("Wie viel Geld gibt es bei Bras?", FCM, False, "Wie viel Geld gibt es bei Bras?"),
    ("Wie viel Geld gibt es bei Brass?", LANCASHIRE, True, "Wie viel Geld gibt es?"),               # E6: Mitbesitzer
    ("Wie viel Geld gibt es bei Brass: Lancashire?", LANCASHIRE, True,
     "Wie viel Geld gibt es bei Brass: Lancashire?"),                                                # "Brass" verdraengt
]


def woerter(text):
    return _WORT.findall(text)


def nur_nennung_fehlt(frage, rest, spiel, wb):
    """REQ-SON-4: Die Woerter von `rest` sind die Woerter von `frage` ohne die Woerter der entfernten Spannen,
    in derselben Reihenfolge und Schreibung. Eine Spanne ist: die Nennung des gewaehlten Spiels (eine
    Wortfolge, die wb unter dem Spiel fuehrt), davor hoechstens EINE Praeposition, danach hoechstens ein
    Apostroph-s. Kein Stoppwort, Artikel oder Fragewort faellt weg; es kommt nichts hinzu.
    (Unabhaengig vom Code der Entfernung: nur das Woerterbuch wb wird gelesen.)"""
    if rest == frage:
        return True
    fw, rw = woerter(frage), woerter(rest)
    # rest muss eine Teilfolge von frage sein; die ausgelassenen Woerter bilden zusammenhaengende Laeufe
    laeufe, lauf, j = [], [], 0
    for w in fw:
        if j < len(rw) and w == rw[j]:
            if lauf:
                laeufe.append(lauf)
                lauf = []
            j += 1
        else:
            lauf.append(w)
    if lauf:
        laeufe.append(lauf)
    if j != len(rw) or not laeufe:
        return False
    for lauf in laeufe:
        teil = list(lauf)
        if len(teil) > 1 and rag.chat_norm(teil[0]) in PRAEPOSITIONEN:
            teil = teil[1:]
        if len(teil) > 1 and teil[-1].lower() == "s" and rag.chat_norm("".join(teil[:-1])) in wb_schluessel(teil[:-1], wb, spiel):
            teil = teil[:-1]
        if rag.chat_norm("".join(teil)) not in wb_schluessel(teil, wb, spiel):
            return False
    return True


def wb_schluessel(teil, wb, spiel):
    """{normierte Schreibweise}, wenn sie im Woerterbuch dem Spiel gehoert, sonst leer."""
    s = "".join(rag.chat_norm(w) for w in teil)
    namen = wb.get(s)
    return {s} if namen and spiel in namen else set()


def gleichlauf_paare(wb):
    """(Frage, Spiel, genannt) fuer die 100 FRAGEN x 52 Spiele: genannt = das Spiel steht in chat_nennungen."""
    for q in T.FRAGEN:
        genannt = rag.chat_nennungen(q, wb)[0]
        for spiel in T.KATALOG:
            yield q, spiel, spiel in genannt


class TestSignaturUndRuhezustand(unittest.TestCase):
    def test_req_son_1_signatur(self):
        """[REQ-SON-1] rag.suchanfrage(frage, verlauf, spiel=None, wb=None); der Zwei-Argument-Aufruf bleibt gueltig."""
        p = inspect.signature(rag.suchanfrage).parameters
        self.assertEqual(list(p), ["frage", "verlauf", "spiel", "wb"])
        self.assertIsNone(p["spiel"].default)
        self.assertIsNone(p["wb"].default)
        self.assertIs(p["frage"].default, inspect.Parameter.empty)
        self.assertIs(p["verlauf"].default, inspect.Parameter.empty)
        self.assertEqual(rag.suchanfrage("Wie endet Concordia?", []), "Wie endet Concordia?")

    def test_req_son_1_ruhezustand_ohne_spiel_ohne_wb_ohne_markierung(self):
        """[REQ-SON-1] spiel None, wb None oder wb ohne markiertes Spiel -> Stringgleichheit; verlauf wird nicht
        ausgewertet. Gilt fuer "Wie endet Concordia?" und die 100 FRAGEN."""
        wb_m_ = wb_m()
        wb_unmarkiert = rag.chat_woerterbuch(T.KATALOG)
        verlauf = [{"role": "user", "content": "Spiel: Concordia"}, {"role": "assistant", "content": "Ok."}]
        for q in ["Wie endet Concordia?"] + T.FRAGEN:
            with self.subTest(q=q):
                self.assertEqual(rag.suchanfrage(q, []), q)
                self.assertEqual(rag.suchanfrage(q, verlauf), q)
                self.assertEqual(rag.suchanfrage(q, verlauf, None, wb_m_), q)
                self.assertEqual(rag.suchanfrage(q, verlauf, "Concordia", None), q)
                self.assertEqual(rag.suchanfrage(q, verlauf, "Concordia", wb_unmarkiert), q)
                self.assertEqual(rag.suchanfrage(q, [], "Concordia", wb_unmarkiert), q)

    def test_req_son_1_verlauf_wird_nicht_ausgewertet(self):
        """[REQ-SON-1] Dasselbe Ergebnis mit und ohne Verlauf, auch wenn das Entfernen wirkt."""
        wb = wb_m()
        q = "Wie punktet man in Food Chain Magnate?"
        verlauf = [{"role": "user", "content": "Und die Kette in Food Chain Magnate?"},
                   {"role": "assistant", "content": "Antwort."}]
        self.assertEqual(rag.suchanfrage(q, verlauf, FCM, wb), "Wie punktet man?")
        self.assertEqual(rag.suchanfrage(q, [], FCM, wb), "Wie punktet man?")


class TestWasWegfaellt(unittest.TestCase):
    def test_req_son_2_faelle_katalog_mit_markierung(self):
        """[REQ-SON-2] Katalog aus test_chat.py mit M: Nennungen des gewaehlten Spiels fallen weg (jedes
        Vorkommen), Nennungen anderer Spiele und Nicht-Nennungen (Beugung, Tippfehler, unmarkiert) bleiben."""
        wb = wb_m()
        for text, spiel, soll in FAELLE_2:
            with self.subTest(text=text, spiel=spiel):
                self.assertEqual(rag.suchanfrage(text, [], spiel, wb), soll)

    def test_req_son_2_pipe_fixture_katalog_mit_brass_lancashire(self):
        """[REQ-SON-2] (3) Pipe-Fixture-Katalog: "Brass" bei Brass: Lancashire (E6, Mitbesitzer) faellt weg, die
        laengere Schreibweise "Brass: Lancashire" gehoert nur dem nicht markierten Lancashire -> unveraendert;
        dieselben Sollwerte wie die geaenderten Detektoren der Spec 6 (REQ-SON-9)."""
        wbs = {False: wb_pipe(False), True: wb_pipe(True)}
        for text, spiel, mit_l, soll in PIPE_FAELLE:
            with self.subTest(text=text, spiel=spiel):
                self.assertEqual(rag.suchanfrage(text, [], spiel, wbs[mit_l]), soll)

    def test_req_son_2_gleichlauf_mit_chat_nennungen(self):
        """[REQ-SON-2] (4) 100 FRAGEN x 52 Spiele mit M: ein Paar ist geaendert genau dann, wenn das Spiel in
        chat_nennungen steht. Ausgabe: Zahl der geaenderten Paare (Vorabwert 2 von 5200)."""
        wb = wb_m()
        paare = geaendert = 0
        abweichung = []
        for q, spiel, genannt in gleichlauf_paare(wb):
            paare += 1
            neu = rag.suchanfrage(q, [], spiel, wb)
            geaendert += neu != q
            if (neu != q) != genannt:
                abweichung.append((q, spiel, neu))
        print(f"\n  REQ-SON-2 Gleichlauf: {paare} Paare, geaendert {geaendert}, Abweichung {len(abweichung)}")
        self.assertEqual(paare, 5200)
        self.assertEqual(abweichung, [])
        self.assertEqual(geaendert, 2)      # genau die beiden Paare, deren Frage das gewaehlte Spiel nennt

    def test_req_son_2_gleich_wie_das_spiel_gewaehlt_wurde(self):
        """[REQ-SON-2] Das Ergebnis haengt nur von Text, Spiel und Woerterbuch ab (E1): derselbe Aufruf mit
        beliebigem Verlauf ergibt dasselbe -- es gibt keinen Parameter "wie gewaehlt"."""
        wb = wb_m()
        q = "Wer beginnt bei FCM?"
        verlaeufe = ([], [{"role": "user", "content": "Spiel: Food Chain Magnate"}, {"role": "assistant", "content": "Ok."}],
                     [{"role": "user", "content": "Wechsel zu Concordia"}, {"role": "assistant", "content": "Ok."}])
        self.assertEqual({rag.suchanfrage(q, v, FCM, wb) for v in verlaeufe}, {"Wer beginnt?"})

    def test_req_son_2_nur_die_wirkung_nichts_anderes_wird_beruehrt(self):
        """[REQ-SON-2] chat_nennungen/spiel_im_chat bleiben in Signatur und Ergebnis (REQ-SON-8 (1)); die
        Entfernung aendert den Text, nie das Woerterbuch (zweimal derselbe Aufruf, gleiches Ergebnis)."""
        wb = wb_m()
        vorher = rag.chat_nennungen("Wie punktet man in Food Chain Magnate?", wb)
        a = rag.suchanfrage("Wie punktet man in Food Chain Magnate?", [], FCM, wb)
        b = rag.suchanfrage("Wie punktet man in Food Chain Magnate?", [], FCM, wb)
        self.assertEqual((a, b), ("Wie punktet man?", "Wie punktet man?"))
        self.assertEqual(rag.chat_nennungen("Wie punktet man in Food Chain Magnate?", wb), vorher)


class TestZeichenFernDerNaht(unittest.TestCase):
    """Runde 1 der Code-Kritik (Defektsignale): Schlusssatz von REQ-SON-3 -- "Sonst bleibt jedes Zeichen der Frage,
    wie es war". Nur die Naht der entfernten Spanne wird bereinigt (REQ-SON-3 (a) bis (d)); alles andere bleibt
    byte-gleich. Sollwerte aus dem Wortlaut der Spec, nicht aus dem Code. Aktiv, ohne Skip."""

    def test_req_son_3_leerraum_fern_der_naht_bleibt(self):
        """[REQ-SON-3] Zeilenumbrueche, Tabs und doppelte Leerzeichen fern der Nennung bleiben Zeichen fuer Zeichen
        stehen (Nennung am Ende, am Anfang, in der Mitte)."""
        wb = wb_m()
        faelle = [
            ("Hallo!\n\nWie verdiene ich Geld in Food Chain Magnate?", "Hallo!\n\nWie verdiene ich Geld?"),
            ("Hallo!\n\nWie  verdiene\tich viel Geld in Food Chain Magnate?", "Hallo!\n\nWie  verdiene\tich viel Geld?"),
            ("Food Chain Magnate: Wie  verdiene\tich viel Geld?\n\nDanke", "Wie  verdiene\tich viel Geld?\n\nDanke"),
            ("Wie  viel Geld\n\ngibt es bei FCM und  noch\tmehr", "Wie  viel Geld\n\ngibt es und  noch\tmehr"),
        ]
        for text, soll in faelle:
            with self.subTest(text=text):
                self.assertEqual(rag.suchanfrage(text, [], FCM, wb), soll)

    def test_req_son_3_satzzeichen_und_trenner_fern_der_naht_bleiben(self):
        """[REQ-SON-3] Auch ` ,`, ` ?` und `,,` an Stellen fern der Nennung bleiben, wie sie waren (Lesart des
        Schlusssatzes: bereinigt wird nur an der Naht, siehe Bericht zur Unklarheit von (d))."""
        wb = wb_m()
        faelle = [
            ("Wie ,, verdiene ich Geld , bitte in Food Chain Magnate?", "Wie ,, verdiene ich Geld , bitte?"),
            ("Geht das , ja ? Und wie in Food Chain Magnate?", "Geht das , ja ? Und wie?"),
            ("Hallo !! Wie verdiene ich Geld in Food Chain Magnate?", "Hallo !! Wie verdiene ich Geld?"),
        ]
        for text, soll in faelle:
            with self.subTest(text=text):
                self.assertEqual(rag.suchanfrage(text, [], FCM, wb), soll)

    def test_req_son_3_eigenschaft_alles_ausserhalb_der_naht_ist_byte_gleich(self):
        """[REQ-SON-3] Eigenschaftstest (Seed 20261224, 300 Faelle): ein zufaelliger Rest mit beliebigem Leerraum und
        Satzzeichen, davor/danach je ein einfaches Leerzeichen und die eingesetzte Nennung mit Praeposition. Nach
        dem Entfernen steht Praefix und Suffix byte-gleich da, nur die Naht ist ein einzelnes Leerzeichen."""
        wb = wb_m()
        zufall = random.Random(20261224)
        vorrat = ["Wie", "viel", "Geld", "gibt", "es", "wer", "beginnt", "und", "die", "Kette", "dritt", "Runde",
                  "Karte", "Spieler", "darf", "ich", "passen", "ä", "ß", "42"]
        zwischen = [" ", "  ", "   ", "\t", "\n", "\n\n", " ,", ",,", " ?", " , ", " ; ", "! ", ": "]

        def kern():
            teile = [zufall.choice(vorrat)]
            for _ in range(zufall.randint(0, 6)):
                teile += [zufall.choice(zwischen), zufall.choice(vorrat)]
            return "".join(teile)
        for i in range(300):
            vor, nach = kern(), kern()
            nennung = zufall.choice(["Food Chain Magnate", "FCM", "bei FCM", "in Food Chain", "zum FCM"])
            enden = zufall.choice(["", "?", "!", "."])
            text = f"{vor} {nennung} {nach}{enden}"
            soll = f"{vor} {nach}{enden}"
            with self.subTest(i=i, text=text):
                self.assertEqual(rag.suchanfrage(text, [], FCM, wb), soll)

    def test_req_son_3_bindestrich_mitten_im_satz(self):
        """[REQ-SON-3] (b) Der Bindestrich, der die Nennung an ein anderes Wort bindet, faellt weg: mitten im Satz
        "Wie gelten die Spirit-Island-Regeln?" -> "Wie gelten die Regeln?"; auch nur auf einer Seite."""
        wb = wb_m()
        si = "Spirit Island"
        self.assertEqual(rag.suchanfrage("Wie gelten die Spirit-Island-Regeln?", [], si, wb), "Wie gelten die Regeln?")
        self.assertEqual(rag.suchanfrage("Wie gelten die Spirit Island-Regeln?", [], si, wb), "Wie gelten die Regeln?")
        self.assertEqual(rag.suchanfrage("Wie gelten die Spirit-Island Regeln?", [], si, wb), "Wie gelten die Regeln?")
        vor = rag.suchanfrage("Wie gelten die Basis-Spirit Island Regeln?", [], si, wb)    # Bindestrich nur davor
        self.assertEqual(woerter(vor), ["Wie", "gelten", "die", "Basis", "Regeln"])
        self.assertNotIn("-", vor)

    def test_req_son_3_praeposition_nur_bei_direkt_davor(self):
        """[REQ-SON-3] (a) Die Praeposition faellt nur weg, wenn dazwischen nur Leerraum steht: "bei/FCM" und
        "bei-FCM" lassen "bei" stehen, "bei  FCM" und "bei\\nFCM" (Leerraum) nehmen sie mit."""
        wb = wb_m()
        for text in ("Wie viel Geld bei/FCM?", "Wie viel Geld bei-FCM?"):
            with self.subTest(text=text):
                rest = rag.suchanfrage(text, [], FCM, wb)
                self.assertEqual(woerter(rest), ["Wie", "viel", "Geld", "bei"])
                self.assertNotIn("FCM", rest)
        for text in ("Wie viel Geld bei  FCM?", "Wie viel Geld bei\nFCM?", "Wie viel Geld bei\tFCM?"):
            with self.subTest(text=text):
                self.assertEqual(rag.suchanfrage(text, [], FCM, wb), "Wie viel Geld?")


class TestCodeKritikRunde2(unittest.TestCase):
    """Runde 2 der Code-Kritik (Defektsignale), aktiv ohne Skip. Sollwerte aus REQ-SON-2/-3 (Wortlaut), nicht aus
    dem Code. Nicht festgelegte Faelle (siehe Bericht) haben bewusst keinen Test."""

    def test_req_son_3_haengender_trenner_rechts_der_nennung_am_ende(self):
        """[REQ-SON-3] (d) Ein haengendes `,`, `;` oder `:` am Ende des Rests faellt weg, auch wenn es RECHTS der
        entfernten Nennung stand und am Textende haengt."""
        wb = wb_m()
        for text, soll in (("Wer beginnt bei FCM:", "Wer beginnt"), ("Wer beginnt bei FCM;", "Wer beginnt"),
                           ("Wer beginnt bei FCM,", "Wer beginnt")):
            with self.subTest(text=text):
                self.assertEqual(rag.suchanfrage(text, [], FCM, wb), soll)

    def test_req_son_3_haengendes_komma_vor_jedem_abschlusszeichen(self):
        """[REQ-SON-3] (d) Das haengende `,` faellt vor einem abschliessenden `?`, `!` und `.` weg
        ("Wer beginnt, FCM?" -> "Wer beginnt?"), nicht nur vor `?`."""
        wb = wb_m()
        for abschluss in ("?", "!", "."):
            with self.subTest(abschluss=abschluss):
                self.assertEqual(rag.suchanfrage(f"Wer beginnt, FCM{abschluss}", [], FCM, wb), f"Wer beginnt{abschluss}")
                self.assertEqual(rag.suchanfrage(f"Wer beginnt; bei FCM{abschluss}", [], FCM, wb),
                                 f"Wer beginnt{abschluss}")

    def test_req_son_3_typografisches_apostroph_s(self):
        """[REQ-SON-3] (c) Ein direkt folgendes Apostroph-s faellt mit weg, auch das typografische (U+2019, iPhone):
        "Was macht Food Chain Magnate’s Bank?" -> "Was macht Bank?"."""
        wb = wb_m()
        self.assertEqual(rag.suchanfrage("Was macht Food Chain Magnate\u2019s Bank?", [], FCM, wb), "Was macht Bank?")
        self.assertEqual(rag.suchanfrage("Was macht Carcassonne\u2019s Abt?", [], "Carcassonne", wb), "Was macht Abt?")
        self.assertEqual(rag.suchanfrage("Was macht Carcassonne's Abt?", [], "Carcassonne", wb), "Was macht Abt?")

    def test_req_son_3_apostroph_s_ohne_wortgrenze_bleibt(self):
        """[REQ-SON-3] (c) "'s" ist nur ein Apostroph-s, wenn es ein eigenes Wort ist: "FCM'sDarf" laesst "'sDarf"
        stehen (sonst bleibt jedes Zeichen)."""
        wb = wb_m()
        rest = rag.suchanfrage("Wer beginnt bei FCM'sDarf ich?", [], FCM, wb)
        self.assertEqual(woerter(rest), ["Wer", "beginnt", "sDarf", "ich"])
        self.assertIn("'sDarf", rest)
        rest = rag.suchanfrage("Wer beginnt bei FCM\u2019sDarf ich?", [], FCM, wb)
        self.assertIn("\u2019sDarf", rest)

    def test_req_son_3_tab_und_zeilenumbruch_direkt_an_der_naht(self):
        """[REQ-SON-3] (a)/(d) Leerraum zwischen Praeposition und Nennung ist jeder Leerraum (Tab, Zeilenumbruch):
        "Wie geht das in\\tFCM\\t?" -> "Wie geht das?" (Praeposition faellt mit, kein Leerraum vor dem `?`)."""
        wb = wb_m()
        for text in ("Wie geht das in\tFCM\t?", "Wie geht das in\nFCM\n?", "Wie geht das in \t FCM \n ?"):
            with self.subTest(text=text):
                self.assertEqual(rag.suchanfrage(text, [], FCM, wb), "Wie geht das?")

    def test_req_son_3_praeposition_bei_mehreren_nennungen(self):
        """[REQ-SON-3] (a)/(d) Jede Nennung nimmt ihre eigene Praeposition mit: "Bei FCM: wer beginnt in FCM?" ->
        "wer beginnt?" (haengender Trenner vorn faellt, kein Leerraum vor `?`)."""
        wb = wb_m()
        self.assertEqual(rag.suchanfrage("Bei FCM: wer beginnt in FCM?", [], FCM, wb), "wer beginnt?")
        self.assertEqual(rag.suchanfrage("Wer beginnt bei FCM und wer endet in FCM?", [], FCM, wb),
                         "Wer beginnt und wer endet?")

    def test_req_son_2_alias_strikt_innen_im_namen_laesst_keinen_namensrest(self):
        """[REQ-SON-2] Liegt ein Alias strikt innerhalb des vollen Namens (beide Schreibweisen gehoeren dem
        gewaehlten Spiel), werden die Treffer zusammengefuehrt: es bleibt kein Rest des Namens stehen."""
        spiele = [{"spiel_id": "q", "name": "Die Quacksalber von Quedlinburg", "aliase": ["Quacksalber"],
                   "im_freitext": True},
                  {"spiel_id": "s", "name": "Die Siedler von Catan", "aliase": ["Siedler", "Catan"],
                   "im_freitext": True},
                  {"spiel_id": "e", "name": "Everdell: Pearlbrook", "aliase": ["Pearlbrook"], "im_freitext": True}]
        wb = rag.chat_woerterbuch(rag.katalog_aus_index(spiele)[0], {x["name"] for x in spiele})
        q, si, ev = "Die Quacksalber von Quedlinburg", "Die Siedler von Catan", "Everdell: Pearlbrook"
        faelle = [
            (f"Wie viele Zutaten bei {q}?", q, "Wie viele Zutaten?"),
            (f"Wie viele Zutaten bei Quacksalber?", q, "Wie viele Zutaten?"),
            (f"Wie viel Holz gibt es in {si}?", si, "Wie viel Holz gibt es?"),
            (f"{si}: wie viel Holz?", si, "wie viel Holz?"),
            (f"Wie viel Holz bei Siedler und bei Catan?", si, "Wie viel Holz und?"),
            (f"Was zaehlt bei {ev} als Punkt?", ev, "Was zaehlt als Punkt?"),
        ]
        for text, spiel, soll in faelle:
            with self.subTest(text=text):
                rest = rag.suchanfrage(text, [], spiel, wb)
                self.assertEqual(rest, soll)
                self.assertTrue(nur_nennung_fehlt(text, rest, spiel, wb), (text, rest))


class TestRaender(unittest.TestCase):
    def test_req_son_3_faelle(self):
        """[REQ-SON-3] (a) Praeposition direkt davor (nur eine, feste Liste), (b) Bindestrich, (c) Apostroph-s,
        (d) kein doppelter Leerraum, kein Leerraum vor Satzzeichen, haengende Trenner vorn und am Ende weg,
        doppelte Trenner werden einer."""
        wb = wb_m()
        for text, spiel, soll in FAELLE_3:
            with self.subTest(text=text, spiel=spiel):
                self.assertEqual(rag.suchanfrage(text, [], spiel, wb), soll)

    def test_req_son_3_praeposition_liste(self):
        """[REQ-SON-3] (a) Jede Praeposition der Liste (in, im, bei, beim, fuer/für, zu, zum, von, vom, aus) fallt
        direkt vor der Nennung mit weg; "mit" und "wie" fallen nicht (A3)."""
        wb = wb_m()
        for p in ("in", "im", "bei", "beim", "fuer", "für", "zu", "zum", "von", "vom", "aus", "In", "BEI"):
            with self.subTest(praeposition=p):
                self.assertEqual(rag.suchanfrage(f"Was gilt {p} Concordia fuer Waren?", [], "Concordia", wb),
                                 "Was gilt fuer Waren?")
        for p in ("mit", "wie", "ohne"):
            with self.subTest(bleibt=p):
                self.assertEqual(rag.suchanfrage(f"Was gilt {p} Concordia fuer Waren?", [], "Concordia", wb),
                                 f"Was gilt {p} fuer Waren?")

    def test_req_son_3_sonst_bleibt_jedes_zeichen(self):
        """[REQ-SON-3] Sonst bleibt jedes Zeichen, wie es war; Gross-/Kleinschreibung und Umlaute werden nicht
        geaendert (auch die Schreibung im Rest: "ÄrGeR", "Nüsse")."""
        wb = wb_m()
        self.assertEqual(rag.suchanfrage("ÄrGeR mit Nüsse bei Carcassonne ZÄHLEN?", [], "Carcassonne", wb),
                         "ÄrGeR mit Nüsse ZÄHLEN?")
        self.assertEqual(rag.suchanfrage("Zählt die Wiese (3 Felder) bei Carcassonne!", [], "Carcassonne", wb),
                         "Zählt die Wiese (3 Felder)!")


class TestNatuerlicherSatz(unittest.TestCase):
    def test_req_son_4_fixture_faelle(self):
        """[REQ-SON-4] Die Fixture-Faelle aus REQ-SON-2 (1)-(3), REQ-SON-3 und -5: nur die Nennung (mit
        Praeposition davor, Apostroph-s danach) fehlt, alle anderen Woerter stehen in Reihenfolge und Schreibung da."""
        wb = wb_m()
        faelle = [(t, s) for t, s, _ in FAELLE_2 + FAELLE_3 + FAELLE_5]
        for text, spiel in faelle:
            with self.subTest(text=text, spiel=spiel):
                rest = rag.suchanfrage(text, [], spiel, wb)
                self.assertTrue(nur_nennung_fehlt(text, rest, spiel, wb), (text, rest))
        wbs = {False: wb_pipe(False), True: wb_pipe(True)}
        for text, spiel, mit_l, _ in PIPE_FAELLE:
            with self.subTest(text=text, spiel=spiel):
                rest = rag.suchanfrage(text, [], spiel, wbs[mit_l])
                self.assertTrue(nur_nennung_fehlt(text, rest, spiel, wbs[mit_l]), (text, rest))

    def test_req_son_4_checker_erkennt_stoppwort_verlust(self):
        """[REQ-SON-4] Eigenprobe der Pruefung: ein Rest, dem ein Stoppwort fehlt, ein erfundenes Wort enthaelt
        oder dem zwei Praepositionen genommen wurden, besteht sie nicht."""
        wb = wb_m()
        q = "Wie punktet man in Food Chain Magnate?"
        self.assertTrue(nur_nennung_fehlt(q, "Wie punktet man?", FCM, wb))
        self.assertFalse(nur_nennung_fehlt(q, "punktet man?", FCM, wb))               # Fragewort fehlt
        self.assertFalse(nur_nennung_fehlt(q, "Wie punktet?", FCM, wb))               # "man" fehlt
        self.assertFalse(nur_nennung_fehlt(q, "Wie punktet man Spielregeln?", FCM, wb))   # Wort hinzugefuegt
        self.assertFalse(nur_nennung_fehlt("Was steht aus dem Spiel bei FCM?", "Was steht Spiel?", FCM, wb))

    def test_req_son_4_liste_a_aus_req_spf_15(self):
        """[REQ-SON-4] Liste A aus REQ-SPF-15 (18 Fragen, je mit ihrem Spiel): der Rest ist ein natuerlicher Satz."""
        wb = wb_m()
        liste_a = T.TestTestkatalogMitMarkierung.LISTE_A
        self.assertEqual(len(liste_a), 18)
        for text, spiel in liste_a:
            with self.subTest(text=text, spiel=spiel):
                rest = rag.suchanfrage(text, [], spiel, wb)
                self.assertTrue(nur_nennung_fehlt(text, rest, spiel, wb), (text, rest))

    def test_req_son_4_100_fragen_mal_52_spiele(self):
        """[REQ-SON-4] 100 FRAGEN x 52 Spiele mit M: kein Paar verletzt die Bedingung (Vorabwert 5222/5222 mit
        den Fixture-Faellen)."""
        wb = wb_m()
        verletzt = []
        for q in T.FRAGEN:
            for spiel in T.KATALOG:
                rest = rag.suchanfrage(q, [], spiel, wb)
                if not nur_nennung_fehlt(q, rest, spiel, wb):
                    verletzt.append((q, spiel, rest))
        self.assertEqual(verletzt, [])


class TestNichtsUebrig(unittest.TestCase):
    def test_req_son_5_nichts_sinnvolles_uebrig_bleibt_unveraendert(self):
        """[REQ-SON-5] Bleibt nach dem Entfernen kein Wort (Buchstabe oder Ziffer) uebrig, ist die Suchanfrage der
        unveraenderte Suchtext ("Concordia", "In Concordia?"); bleibt ein Wort ("Und in Concordia?" -> "Und?"),
        wird mit dem Rest gesucht (G2)."""
        wb = wb_m()
        for text, spiel, soll in FAELLE_5:
            with self.subTest(text=text):
                self.assertEqual(rag.suchanfrage(text, [], spiel, wb), soll)
        self.assertEqual(rag.suchanfrage("Concordia", [], "Concordia", wb), "Concordia")
        self.assertEqual(rag.suchanfrage("In Concordia?", [], "Concordia", wb), "In Concordia?")
        self.assertEqual(rag.suchanfrage("Und in Concordia?", [], "Concordia", wb), "Und?")
        self.assertEqual(rag.suchanfrage("Concordia, Concordia", [], "Concordia", wb), "Concordia, Concordia")


class TestOhneNennungByteGleich(unittest.TestCase):
    REFERENZEN = {   # Stand main a6aeda4 (REQ-SON-6, -8 (1)): Inhalt unveraendert
        "chat_referenz.json": "c17a0b72d925821b32092c33ff520a81479aeebfce08af363de36fb40a3c6f87",
        "pipe_referenz.json": "a48b195df912523df5d0ff3e64aded4a525ece8fe240251d9c2d008692b2d82b",
        "pipe_verlauf_referenz.json": "3453de7f2373a37740e8c6ec30c65f6e5d6716d02d36d6cced8ab1bfe23eaf1e",
        "regression_referenz.json": "140959f536fa00350577c32bf1771237dfd02e314e5b9cf604f53773ef9ea7b7",
    }

    def test_req_son_6_gleichheits_detektor_100_fragen_mal_52_spiele(self):
        """[REQ-SON-6] Ohne Nennung des gewaehlten Spiels ist die Suchanfrage byte-gleich zum Suchtext; ohne
        Markierung immer. 100 FRAGEN x 52 Spiele: ohne Markierung 0 geaenderte Paare, mit M nur die Paare mit
        Nennung (2 von 5200)."""
        wb0, wb = rag.chat_woerterbuch(T.KATALOG), wb_m()
        ohne_markierung_geaendert = 0
        mit_m_ohne_nennung_geaendert = []
        mit_m_geaendert = 0
        for q, spiel, genannt in gleichlauf_paare(wb):
            ohne_markierung_geaendert += rag.suchanfrage(q, [], spiel, wb0) != q
            neu = rag.suchanfrage(q, [], spiel, wb)
            mit_m_geaendert += neu != q
            if not genannt and neu != q:
                mit_m_ohne_nennung_geaendert.append((q, spiel, neu))
        print(f"\n  REQ-SON-6: ohne Markierung geaendert {ohne_markierung_geaendert}, mit M geaendert {mit_m_geaendert}")
        self.assertEqual(ohne_markierung_geaendert, 0)
        self.assertEqual(mit_m_ohne_nennung_geaendert, [])
        self.assertEqual(mit_m_geaendert, 2)

    def test_req_son_6_leerraum_wird_nicht_normalisiert(self):
        """[REQ-SON-6] Ohne Nennung bleibt jedes Byte stehen: doppelte Leerzeichen, Tabulator, Zeilenumbruch,
        Leerraum an den Raendern (Mutation: Leerraum immer normalisieren)."""
        wb = wb_m()
        for q in ("Wie  endet es?", "  Wie endet es?  ", "Wie\tendet\nes ?", "Wer  beginnt , wirklich ?", "Wie endet es ?"):
            for spiel in ("Concordia", FCM, "Carcassonne"):
                with self.subTest(q=q, spiel=spiel):
                    self.assertEqual(rag.suchanfrage(q, [], spiel, wb), q)

    def test_req_son_6_eigenschaft_zufallstexte_ohne_nennung(self):
        """[REQ-SON-6] Eigenschaftstest (Seed 20261224): 500 Zufallstexte aus Woertern ohne Spielnamen, mit
        zufaelligem Leerraum und Satzzeichen, je mit allen Spielen des Katalogs als gewaehltem -> byte-gleich."""
        wb = wb_m()
        zufall = random.Random(20261224)
        woerter_vorrat = ["Wie", "viel", "Geld", "gibt", "es", "wer", "beginnt", "und", "die", "Kette", "zu", "dritt",
                          "bei", "in", "von", "Runde", "Karte", "Spieler", "darf", "ich", "passen", "ä", "ß", "42"]
        trenner = [" ", "  ", " ", "\t", " ", ", ", " : ", "; "]
        for i in range(500):
            text = "".join(zufall.choice(woerter_vorrat) + zufall.choice(trenner)
                           for _ in range(zufall.randint(1, 10))) + zufall.choice(["?", "", " ?", "!", ","])
            spiele = zufall.sample(list(T.KATALOG), 5)
            for spiel in spiele:
                if spiel in rag.chat_nennungen(text, wb)[0]:
                    continue                     # Zufall hat doch eine Nennung gebaut ("Go", "Heat", ...)
                self.assertEqual(rag.suchanfrage(text, [], spiel, wb), text, (i, text, spiel))

    def test_req_son_6_referenzdateien_unveraendert(self):
        """[REQ-SON-6] chat_referenz.json, pipe_referenz.json, pipe_verlauf_referenz.json und
        regression_referenz.json sind byte-gleich zum Stand main a6aeda4 (REQ-SON-6, -8 (1)); der alte Weg und
        die Spielwahl aendern sich durch diese Spec nicht."""
        for datei, summe in self.REFERENZEN.items():
            with open(os.path.join(BASE, datei), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), summe, datei)


class TestSpielwahlUnveraendert(unittest.TestCase):
    def test_req_son_8_spielwahl_in_signatur_und_ergebnis_unveraendert(self):
        """[REQ-SON-8] (1) rag.spiel_im_chat, chat_nennungen, chat_wechsel, chat_woerterbuch: Signatur und
        Ergebnisart wie vor der Spec; chat_nennungen liefert Spiele, keine Textstellen."""
        self.assertEqual(list(inspect.signature(rag.spiel_im_chat).parameters), ["nachrichten", "wb"])
        self.assertEqual(list(inspect.signature(rag.chat_nennungen).parameters), ["text", "wb"])
        self.assertEqual(list(inspect.signature(rag.chat_woerterbuch).parameters), ["katalog", "markiert"])
        self.assertEqual(list(inspect.signature(rag.chat_wechsel).parameters), ["nachrichten", "wb", "ergebnis"])
        wb = wb_m()
        erg = rag.chat_nennungen("Wie punktet man in Food Chain Magnate?", wb)
        self.assertEqual(len(erg), 2)
        self.assertEqual(erg[0], {FCM})
        self.assertEqual(rag.spiel_im_chat(T.chat("Wie punktet man in Food Chain Magnate?"), wb),
                         ("frage", FCM, 0, None))


class TestPerformance(unittest.TestCase):
    SATZ = ("Wie viel Geld bekomme ich eigentlich in der dritten Runde wenn ich vorher zwei Karten "
            "gespielt habe und der Marker auf dem Feld neben der Stadt liegt oder nicht")

    def test_req_son_13_laufzeit_ein_aufruf_und_500_aufrufe(self):
        """[REQ-SON-13] 250 Spiele (Namen und Aliase wie TestLaufzeit), 20 markiert, der 25-Wort-Satz mit
        angehaengter Nennung, Maximum ueber 5 Laeufe: ein Aufruf <= 1 ms, 500 Aufrufe <= 150 ms. Ausgabe
        typisch (Median) und max."""
        spiele = [{"spiel_id": f"s{i}", "name": f"Spiel Nummer {i} Deluxe Edition", "aliase": [f"SN{i}"]}
                  for i in range(250)]
        katalog = rag.katalog_aus_index(spiele)[0]
        wb = rag.chat_woerterbuch(katalog, {f"Spiel Nummer {i} Deluxe Edition" for i in range(20)})
        text = self.SATZ + " bei Spiel Nummer 7 Deluxe Edition und SN7?"
        spiel = "Spiel Nummer 7 Deluxe Edition"
        ein, viele = [], []
        for _ in range(5):
            t = time.perf_counter()
            erg = rag.suchanfrage(text, [], spiel, wb)
            ein.append(time.perf_counter() - t)
            t = time.perf_counter()
            for _ in range(500):
                rag.suchanfrage(text, [], spiel, wb)
            viele.append(time.perf_counter() - t)
        # die Messung misst echte Arbeit: beide Nennungen sind weg, der Satz steht noch da
        self.assertEqual(erg, self.SATZ + " und?")
        print(f"\n  REQ-SON-13 ein Aufruf: typisch {statistics.median(ein) * 1000:.3f} ms, max {max(ein) * 1000:.3f} ms; "
              f"500 Aufrufe: typisch {statistics.median(viele) * 1000:.1f} ms, max {max(viele) * 1000:.1f} ms")
        self.assertLess(max(ein), 0.001, f"ein Aufruf max {max(ein) * 1000:.3f} ms")
        self.assertLess(max(viele), 0.150, f"500 Aufrufe max {max(viele) * 1000:.1f} ms")


class TestVorbedingungAbnahme(unittest.TestCase):
    """REQ-SON-12 (c), ohne Netz und ohne private Daten: Die Abnahmemessung selbst laeuft auf Drachenhort auf einer
    Datenkopie (Spec, Abschnitt Smoke) und ist kein Unit-Test. Hier derselbe Aufbau mit ERFUNDENEN Titeln und
    Fragen: alle sechs Spiele markiert, sechs Namens-Varianten und dreizehn Fragen ohne Namen (darunter Ketten mit
    Zwischenfragen). Geaendert werden genau die Varianten."""

    NAMEN = ["Nebelhafen", "Kupferstadt", "Sternenbund", "Moorwacht", "Glasmeer", "Eisenpfad"]
    VARIANTEN = [    # (Text, Spiel, Soll)
        ("Wie viele Karten ziehe ich bei Nebelhafen zu Rundenbeginn?", "Nebelhafen",
         "Wie viele Karten ziehe ich zu Rundenbeginn?"),
        ("Wann endet in Kupferstadt eine Runde?", "Kupferstadt", "Wann endet eine Runde?"),
        ("Was passiert bei Sternenbund wenn der Stapel leer ist?", "Sternenbund", "Was passiert wenn der Stapel leer ist?"),
        ("Darf ich in Moorwacht zwei Marker tauschen?", "Moorwacht", "Darf ich zwei Marker tauschen?"),
        ("Wer gewinnt bei Glasmeer im Gleichstand?", "Glasmeer", "Wer gewinnt im Gleichstand?"),
        ("Wie baue ich in Eisenpfad eine Brücke?", "Eisenpfad", "Wie baue ich eine Brücke?"),
    ]
    OHNE_NAMEN = [   # 13 Texte, darunter Zwischenfragen von Ketten; keine Nennung eines der sechs Spiele
        "Wie viele Karten ziehe ich zu Rundenbeginn?", "Wann endet eine Runde?", "Was passiert wenn der Stapel leer ist?",
        "Darf ich zwei Marker tauschen?", "Wer gewinnt bei Gleichstand?", "Wie baue ich eine Brücke?",
        "Und die Nebelschwaden dazu?", "Gilt das auch zu zweit?", "Wie viel kostet eine Kupfermünze?",
        "Was ist mit dem Sternenhimmel auf der Karte?", "Und im Moor?", "Zählt das Glas als Rohstoff?",
        "Was bedeutet das Eisen auf dem Pfad?",
    ]

    def wb(self):
        spiele = [{"spiel_id": rag.spiel_slug(n), "name": n, "aliase": [], "im_freitext": True} for n in self.NAMEN]
        katalog, _ = rag.katalog_aus_index(spiele)
        return rag.chat_woerterbuch(katalog, set(self.NAMEN))

    def test_req_son_12_vorbedingung_c_nur_die_varianten_aendern_sich(self):
        """[REQ-SON-12] (c) Vorbedingung ohne Netz (erfundene Daten): mit dem Katalog und derselben Markierung
        (alle sechs markiert) aendert suchanfrage den Suchtext genau fuer die 6 Varianten und fuer keinen der 13
        Texte ohne Namen -- auch nicht, wenn jedes der sechs Spiele als gewaehltes Spiel gilt. Die geaenderten
        Texte entsprechen dem Soll (nur Name und Praeposition fehlen). Die Abnahmemessung (a), (b), (d) ist die
        Messung auf Drachenhort, kein Unit-Test."""
        wb = self.wb()
        geaendert = []
        for text, spiel, soll in self.VARIANTEN:
            neu = rag.suchanfrage(text, [], spiel, wb)
            self.assertEqual(neu, soll)
            self.assertTrue(nur_nennung_fehlt(text, neu, spiel, wb), (text, neu))
            geaendert.append(text)
        for text in self.OHNE_NAMEN:
            for spiel in self.NAMEN:
                with self.subTest(text=text, spiel=spiel):
                    self.assertEqual(rag.suchanfrage(text, [], spiel, wb), text)
        alle = [t for t, _, _ in self.VARIANTEN] + self.OHNE_NAMEN
        self.assertEqual((len(geaendert), len(alle)), (6, 19))
        print(f"\n  REQ-SON-12 (c), erfundene Daten: {len(geaendert)} von {len(alle)} Texten geaendert (Soll 6, die Varianten)")



class TestEinleitung(unittest.TestCase):
    """[REQ-SON-15] "Es geht um <Spiel>. <Frage>": der Teilsatz faellt ganz weg, nicht nur der Name."""
    N = "Food Chain Magnate"
    F = "Wie wird aufgebaut?"

    def such(self, text, spiel=N):
        spiele = [{"spiel_id": rag.spiel_slug(n), "name": n, "aliase": a, "im_freitext": True}
                  for n, a in ((self.N, ["FCM"]), ("Carcassonne", []))]
        katalog, _ = rag.katalog_aus_index(spiele)
        return rag.suchanfrage(text, [], spiel, rag.chat_woerterbuch(katalog, {self.N, "Carcassonne"}))

    def test_einleitende_teilsaetze_fallen_weg(self):
        for vorn in ("Es geht um FCM.", "Es geht um Food chain magnate.", "es geht jetzt um FCM:", "Jetzt geht es um FCM,", "Und jetzt geht's um FCM!",
                     "Ich habe eine Frage zu FCM.", "Hab mal ne Frage zu FCM:", "Frage zu FCM:", "Kurze Frage zu FCM -", "Wir spielen gerade FCM.",
                     "Ich spiele FCM.", "Thema FCM:", "Es geht um FCM\n"):
            with self.subTest(vorn):
                self.assertEqual(self.such(f"{vorn} {self.F}"), self.F)

    def test_auch_am_ende_und_in_der_mitte(self):
        self.assertEqual(self.such(f"{self.F} Es geht um FCM."), self.F)
        self.assertEqual(self.such("Hallo! Es geht um FCM. Wie viel Geld gibt es?"), "Hallo! Wie viel Geld gibt es?")

    def test_teilsaetze_mit_inhalt_bleiben(self):
        for text, soll in (("Wir spielen FCM zu dritt. " + self.F, "Wir spielen zu dritt. " + self.F),
                           ("Wir spielen zu dritt FCM. " + self.F, "Wir spielen zu dritt. " + self.F),
                           ("Es geht um FCM mit fünf Spielern. " + self.F, "Es geht um mit fünf Spielern. " + self.F),
                           ("Es geht um den Kühlschrank in FCM. Was bringt der?", "Es geht um den Kühlschrank. Was bringt der?"),
                           ("Geht es um Geld in FCM?", "Geht es um Geld?")):
            with self.subTest(text):
                self.assertEqual(self.such(text), soll)

    def test_nur_die_einleitung_oder_ein_anderes_spiel_aendert_nichts(self):
        self.assertEqual(self.such("Es geht um FCM."), "Es geht um FCM.")
        for text in ("Es geht um Carcassonne. " + self.F, "Es geht um Geld. " + self.F, "Ich habe eine Frage. " + self.F):
            self.assertEqual(self.such(text), text)
        self.assertEqual(self.such("Es geht um FCM. " + self.F, spiel=None), "Es geht um FCM. " + self.F)


if __name__ == "__main__":
    unittest.main()
