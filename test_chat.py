#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Spiel im Chat (rag.spiel_im_chat) -- abgenommene Spec D' (Tobias):

  Das Spiel wird NUR explizit gewaehlt:
    ueberall: "Spiel: X" (auch "Spiel:X") oder "Wechsel zu X" -- optional ":<Frage>";
        "Spiel X" ohne Doppelpunkt ist dort KEINE Wahl ("Spiel solo", "Spiel nochmal")
    direkt nach unserer Rueckfrage (RUECKFRAGE oder "Kein Regelheft zu „...") -- Runde 7:
      (a) auch "X", "fuer X", "bei X", "Spiel X", "Das Spiel heisst X" (+ bitte/danke)
      (b) kein exakter Name, aber ein Vorschlag -> "Kein Regelheft ... Meintest du X?",
          die urspruengliche Frage bleibt gemerkt
      (c) kein Vorschlag -> die Nachricht ist eine NEUE Frage
      (d) beantwortet wird die letzte Nutzer-Nachricht vor der ERSTEN Rueckfrage der
          Kette -- nie eine Antwort auf eine Rueckfrage
  Unbekannte Wahl ("Spiel: Azull") -> Meldung, nie still im alten Spiel.
  X exakt (Name oder Alias, chat_norm). Die Wahl gilt fuer den ganzen Chat bis zur
  naechsten Wahl, ohne Fenster. KEINE Erkennung von Spielnamen im Freitext -- auch
  nicht in der ersten Nachricht. Eine reine Namensnachricht ohne Rueckfrage ist eine
  gewoehnliche Frage im aktuellen Spiel.
  Seit Spec spiel-freitext (.specify/specs/spiel-freitext/spec.md) gilt das nur noch fuer
  NICHT markierte Spiele: Ein Spiel mit "im_freitext": true in spiel.json (im Index) wird
  auch aus dem Freitext gewaehlt (REQ-SPF-4 bis -11), ein anderes markiertes Spiel im
  laufenden Chat wechselt mit Ansage (REQ-SPF-9), seine Namensnachricht ist eine Wahl ohne
  Frage (REQ-SPF-10). Ohne Markierung bleibt alles wie oben (REQ-SPF-14, chat_referenz.json).

    python test_chat.py

Katalog (52 Titel) und die 100 Folgefragen stammen vom dritten Kritiker
(kritik-index-3/exp: katalog.py, fragen.py); gemessen hatte er beim vorigen Stand
59/100 Festlegungen aus der ersten Frage, ~43 davon falsch.
"""
import time
import unittest

import testumgebung  # noqa: F401,E402  -- zuerst: alle Standardpfade der Skripte ins Temp-Verzeichnis
import rag  # noqa: E402

SPIELE = [
 ("Food Chain Magnate", ["FCM", "Food Chain"]), ("Die Crew", ["The Crew", "Crew"]), ("Root", []), ("Go", []),
 ("Die Siedler von Catan", ["Siedler", "Catan"]), ("Hive", []), ("Azul", []), ("Everdell", []),
 ("Flügelschlag", ["Wingspan"]), ("Brass: Birmingham", ["Brass"]), ("Brass: Lancashire", []),
 ("7 Wonders", []), ("7 Wonders: Duel", ["Duel"]), ("Café International", []), ("Die Burgen von Burgund", ["Burgen von Burgund"]),
 ("Burgund", []), ("Carcassonne", []), ("Agricola", []), ("Dominion", []), ("Spirit Island", []),
 ("Scythe", []), ("Terraforming Mars", ["Terraforming"]), ("Arche Nova", ["Ark Nova"]), ("Cascadia", []),
 ("Heat", []), ("Kingdomino", []), ("Patchwork", []), ("Concordia", []), ("Hanabi", []), ("Istanbul", []),
 ("Paleo", []), ("Mysterium", []), ("Codenames", []), ("Just One", []), ("Wizard", []), ("Skat", []),
 ("Schach", []), ("Tichu", []), ("Qwixx", []), ("Kniffel", []), ("Mensch ärgere Dich nicht", []),
 ("Die Quacksalber von Quedlinburg", ["Quacksalber"]), ("Zug um Zug", ["Ticket to Ride"]), ("Fuji", []),
 ("Mars", []), ("Everdell: Pearlbrook", ["Pearlbrook"]), ("Uno", []), ("Das Spiel", []), ("Nova Luna", []),
 ("Village", []), ("Ganz schön clever", []), ("Die Macher", []),
]
KATALOG, IDS = rag.katalog_aus_index([{"spiel_id": rag.spiel_slug(n), "name": n, "aliase": a} for n, a in SPIELE])
WB = rag.chat_woerterbuch(KATALOG)
R = rag.RUECKFRAGE + " Schreib zum Beispiel „Spiel: Azul“. Im Index: 52 Spiele."

FRAGEN = [
    'Wie endet das Spiel?',
    'Wer gewinnt das Spiel bei Gleichstand?',
    'Wann ist das Spiel vorbei?',
    'Wie viele Runden dauert das Spiel?',
    'Darf ich die Crew austauschen?',
    'Was ist die Wurzel des Problems, wenn niemand bauen kann?',
    'Wann darf ich go sagen?',
    'Muss ich bei Go warten?',
    'Wie viele Siedler bekomme ich?',
    'Was macht der Mars-Marker?',
    'Wie funktioniert das Duel am Ende?',
    'Gibt es ein Duel zwischen zwei Spielern?',
    'Ist das wie beim Skat?',
    'Spielt man das ähnlich wie Schach?',
    'Das ist ja wie Uno, oder?',
    'Wie bei Kniffel?',
    'Kann ich wie bei Tichu passen?',
    'Wer ist der Wizard?',
    'Welche Karte ist die Heat-Karte?',
    'Wie viel Heat bekomme ich?',
    'Was ist ein Village?',
    'Kann ich mein Village erweitern?',
    'Brass oder Holz, was ist wertvoller?',
    'Wann darf ich Brass einsetzen?',
    'Wieviele Punkte bringt Burgund?',
    'Liegt die Provinz Burgund am Rand?',
    'Was ist Fuji auf der Karte?',
    'Wie funktioniert die Go-Phase?',
    'Die Macher der Erweiterung sagen was?',
    'Was sagen die Macher dazu?',
    'Ist Patchwork erlaubt beim Legen?',
    'Darf ich eine Patchwork-Decke bauen?',
    'Was bedeutet Paleo als Symbol?',
    'Welche Rolle spielt Istanbul?',
    'Was passiert in Istanbul?',
    'Ich spiele sonst Catan, ist das ähnlich?',
    'Wie in Carcassonne, oder?',
    'Kann ich wie in Dominion Karten kaufen?',
    'Und bei zwei Spielern?',
    'Und zu dritt?',
    'Wie viele Karten auf der Hand?',
    'Was kostet ein Haus?',
    'Wann bekomme ich Geld?',
    'Wie viel Geld gibt es?',
    'Darf ich tauschen?',
    'Was ist das Spielziel?',
    'Wie baue ich?',
    'Wer fängt an?',
    'Wie wird gewertet?',
    'Was ist mit dem Bonus?',
    'Darf ich Karten abwerfen?',
    'Wie viele Aktionen habe ich?',
    'Kann ich passen?',
    'Was passiert am Rundenende?',
    'Was mache ich mit Uno-Karten?',
    'Wie gewinnt man Hanabi-mäßig ohne Hinweise?',
    'Was ist die Mysterium-Karte?',
    'Hat das was mit Codenames zu tun?',
    'Ist das Just One-artig?',
    'Gibt es hier eine Everdell-Variante?',
    'Ist Azul ein anderes Spiel?',
    'Wie im Spiel Azul?',
    'Das Spiel ist neu für mich, wie fange ich an?',
    'Erklär mir das Spiel kurz.',
    'Was ist der beste Zug im Spiel?',
    'Wie schnell ist das Spiel?',
    'Gibt es eine Solo-Variante für das Spiel?',
    'Die Crew hat gewonnen, oder?',
    'Wie viele Hive-Steine gibt es?',
    'Wie viele Wonders darf ich bauen?',
    'Wie funktionieren die 7 Wonders?',
    'Zug um Zug: wie ziehe ich eine Karte?',
    'Wie viel kostet Zug um Zug eine Route?',
    'Zug um Zug gebaut, dann?',
    'Was mache ich im Zug um Zug-Modus?',
    'Qwixx-Regel: wann kreuze ich?',
    'Darf ich Root spielen?',
    'Was ist Root?',
    'Wo ist mein Root-Marker?',
    'Heat?',
    'Go?',
    'Mars?',
    'Burgund?',
    'Die Crew?',
    'Das Spiel?',
    'Village?',
    'Uno!',
    'Skat.',
    'Wie funktioniert Heat im Detail?',
    'Zu zweit, wie läuft das?',
    'Bei vier Spielern?',
    'Für Anfänger?',
    'Spiel: wie viele Karten?',
    'Zu Beginn: wie viel Geld?',
    'Bei Gleichstand: wer gewinnt?',
    'Zu Mars: wie viele Punkte?',
    'Bei Mars: wie viele Punkte?',
    'Zu dem Café: was kostet der Kaffee?',
    'Bitte',
    'Danke',
]


def U(t):
    return {"role": "user", "content": t}


def A(t):
    return {"role": "assistant", "content": t}


def chat(*wechsel):
    return [U(t) if i % 2 == 0 else A(t) for i, t in enumerate(wechsel)]


def wahl(*wechsel):
    return rag.spiel_im_chat(chat(*wechsel), WB)


class TestKeineErkennungImFreitext(unittest.TestCase):
    def test_erste_frage_legt_nie_ein_spiel_fest(self):
        # Eine der 100 Fragen beginnt mit "Spiel:" ("Spiel: wie viele Karten?") -- das ist
        # nach Spec eine explizite Wahl eines unbekannten Spiels: Meldung, kein Spiel gesetzt.
        soll = lambda q: (("unbekannt", q.split(":", 1)[1].strip(), None, []) if q.lower().startswith("spiel:")
                          else ("frage", None, 0, None))
        falsch = [(q, wahl(q)) for q in FRAGEN if wahl(q) != soll(q)]
        self.assertEqual(falsch, [])
        self.assertEqual(sum(1 for q in FRAGEN if q.lower().startswith("spiel:")), 1)
        for q in ("Wie punktet man in Food Chain Magnate?", "Wie endet Das Spiel?", "Azul: wer beginnt?",
                  "Wie funktioniert bei 7 Wonders die Wertung?", "Azul"):
            with self.subTest(q=q):
                self.assertEqual(wahl(q), ("frage", None, 0, None))

    def test_laufender_chat_wechselt_nie_ueber_freitext(self):
        for start in ("Spiel: Food Chain Magnate", "Spiel: Azul", "Wechsel zu Everdell"):
            soll = rag.explizite_wahl(start, WB)[0][0]
            falsch = [(q, r) for q in FRAGEN if not q.lower().startswith("spiel:")
                      and (r := wahl(start, "Ok.", q)) != ("frage", soll, 2, None)]
            with self.subTest(start=start):
                self.assertEqual(falsch, [])

    def test_natuerliche_wechselformen_sind_keine_wahl(self):
        # Kritiker exp_w.py: alles ausser den drei Formen bleibt beim alten Spiel -- sichtbar
        # in der Fusszeile ("Quelle: Food Chain Magnate ...")
        for w in ("Und jetzt eine Frage zu Azul: wie viele Fliesen?", "Bei Root: wer beginnt?", "Wechseln wir zu Hive",
                  "Jetzt Azul", "Nun zu Azul: wer beginnt?", "Neues Spiel: Azul", "Zu Azul", "Bei Azul", "Für Azul",
                  "Wechsle zu Azul", "Wechsel auf Azul", "Azul: wer beginnt?", "Zu Azul: wer beginnt?", "OK, Azul",
                  "Und Azul?", "Azul", "Azul bitte", "Spiel Azul", "Spiel Azul: wer beginnt?", "Spiel solo",
                  "Spiel nochmal", "Spiel Leben"):
            with self.subTest(w=w):
                self.assertEqual(wahl("Spiel: Food Chain Magnate", "Ok.", w), ("frage", "Food Chain Magnate", 2, None))


class TestExpliziteWahl(unittest.TestCase):
    def test_die_formen(self):
        for w in ("Spiel: Azul", "Wechsel zu Azul", "spiel:Azul", "spiel: azul", "SPIEL : azul", "Spiel: Azul!",
                  "Spiel: AZUL", "Spiel: Azul bitte", "Wechsel zu Azul danke"):
            with self.subTest(w=w):
                self.assertEqual(wahl(w), ("gewechselt", "Azul", None, None))
                self.assertEqual(wahl("Spiel: Root", "Ok.", w), ("gewechselt", "Azul", None, None))

    def test_mit_frage(self):
        for w in ("Spiel: Azul: wer beginnt?", "Spiel: Azul:wer beginnt?", "Spiel:Azul:wer beginnt?",
                  "Wechsel zu Azul: wer beginnt?"):
            with self.subTest(w=w):
                self.assertEqual(wahl(w), ("frage", "Azul", 0, "wer beginnt?"))
        self.assertEqual(wahl("Spiel: 7 Wonders: Duel"), ("gewechselt", "7 Wonders: Duel", None, None))
        self.assertEqual(wahl("Spiel: 7 Wonders: Duel: wer beginnt?"), ("frage", "7 Wonders: Duel", 0, "wer beginnt?"))
        self.assertEqual(wahl("Spiel: 7 Wonders: wer beginnt?"), ("frage", "7 Wonders", 0, "wer beginnt?"))
        self.assertEqual(wahl("Spiel: Fluegelschlag: wie fliegt man?"), ("frage", "Flügelschlag", 0, "wie fliegt man?"))

    def test_spiel_x_ohne_doppelpunkt_ist_keine_wahl(self):
        for w in ("Spiel Azul", "Spiel solo", "Spiel nochmal", "Spiel Azul: wer beginnt?"):
            with self.subTest(w=w):
                self.assertEqual(wahl(w), ("frage", None, 0, None))

    def test_unbekannte_wahl_wird_gemeldet(self):
        for w, genannt, vorschlag in (("Spiel: Azull", "Azull", ["Azul"]), ("Spiel: Nichtda: Geld?", "Nichtda", []),
                                      ("Wechsel zu Muhle", "Muhle", []),
                                      ("Spiel: Azul wer beginnt?", "Azul wer beginnt?", []), ("Spiel:", "", [])):
            with self.subTest(w=w):
                self.assertEqual(wahl(w), ("unbekannt", genannt, None, vorschlag))
                # das bisherige Spiel bleibt gewaehlt, die Frage wird NICHT beantwortet
                self.assertEqual(wahl("Spiel: Root", "Ok.", w), ("unbekannt", genannt, None, vorschlag))
                meldung = f"{rag.KEIN_REGELHEFT}{genannt}“ im Index. Schreib zum Beispiel „Spiel: Azul“."
                self.assertEqual(wahl("Spiel: Root", "Ok.", w, meldung, "Wer beginnt?"), ("frage", "Root", 4, None))

    def test_hoeflichkeit_vor_dem_doppelpunkt(self):
        # Runde 7 SOLLTE-5 (Kritiker S24): "bitte"/"danke" auch vor ":<Frage>"
        for w in ("Spiel: FCM bitte: Wer beginnt?", "Spiel: Azul bitte: Wer beginnt?", "Wechsel zu Azul danke: Wer beginnt?",
                  "Spiel: Azul bitte danke:Wer beginnt?"):
            with self.subTest(w=w):
                erg = wahl(w)
                self.assertEqual(erg[0::2], ("frage", 0), erg)
                self.assertEqual(erg[3], "Wer beginnt?")
        self.assertEqual(wahl("Spiel: FCM bitte: Wer beginnt?")[1], "Food Chain Magnate")

    def test_namensnachricht_im_verlauf_ohne_rueckfrage_setzt_nichts(self):
        # K25: nur Antworten auf UNSERE Rueckfrage zaehlen als Wahl
        self.assertEqual(wahl("Spiel: Azul", "Ok.", "Root", "A.", "Wer beginnt?"), ("frage", "Azul", 4, None))
        self.assertEqual(wahl("Root", "A.", "Wer beginnt?"), ("frage", None, 2, None))
        self.assertEqual(wahl("Frage?", "A.", "Root", "A.", "Hive", "A.", "Wer beginnt?"), ("frage", None, 6, None))
        self.assertEqual(wahl("Spiel: Azul", "Ok.", "Root", "A.", "Hive", "A.", "Wer?"), ("frage", "Azul", 6, None))

    def test_wahl_gilt_ohne_fenster(self):
        v = ["Spiel: Azul", "Ok, ab jetzt Azul."]
        v += ["Ist das wie bei Root?", "A.", "Wie bei Brass Birmingham?", "A."]
        for i in range(250):
            v += [f"Folgefrage {i}?", "A."]
        v.append("Und noch eine?")
        self.assertEqual(wahl(*v)[1], "Azul")

    def test_umlaut_im_alias(self):
        # K15: Umlaut-Schreibung auch fuer Aliase
        k, _ = rag.katalog_aus_index([{"spiel_id": "wingspan", "name": "Wingspan", "aliase": ["Flügelschlag"]}])
        wb = rag.chat_woerterbuch(k)
        for w in ("Spiel: Fluegelschlag", "Spiel: FLÜGELSCHLAG", "Spiel: flügel-schlag"):
            with self.subTest(w=w):
                self.assertEqual(rag.spiel_im_chat(chat(w), wb), ("gewechselt", "Wingspan", None, None))

    def test_letzte_wahl_gilt(self):
        self.assertEqual(wahl("Spiel: Azul", "Ok.", "Spiel: Root", "Ok.", "Wer beginnt?"), ("frage", "Root", 4, None))

    def test_mehrdeutige_wahl(self):
        k, _ = rag.katalog_aus_index([{"spiel_id": "brass-birmingham", "name": "Brass: Birmingham", "aliase": ["Brass"]},
                                      {"spiel_id": "brass-lancashire", "name": "Brass: Lancashire", "aliase": ["Brass"]},
                                      {"spiel_id": "azul", "name": "Azul", "aliase": []}])
        wb = rag.chat_woerterbuch(k)
        self.assertEqual(rag.spiel_im_chat(chat("Spiel: Brass"), wb)[0], "mehrdeutig")
        # im Verlauf setzt eine mehrdeutige Wahl kein Spiel -- das alte bleibt (D5)
        self.assertEqual(rag.spiel_im_chat(chat("Spiel: Azul", "Ok.", "Spiel: Brass", "Meintest du ...?",
                                                "Wer beginnt?"), wb), ("frage", "Azul", 4, None))
        self.assertEqual(rag.spiel_im_chat(chat("Spiel: Brass", "Meintest du ...?", "Wer beginnt?"), wb),
                         ("frage", None, 2, None))


class TestRueckfrage(unittest.TestCase):
    def test_name_auf_rueckfrage_beantwortet_die_frage(self):
        # SOLLTE-4: auch jede explizite Wahl nach der Rueckfrage -- so passt die Anleitung
        for antwort in ("Azul", "Azul bitte", "Azul danke", "azul!", "Spiel: Azul", "Wechsel zu Azul",
                        "Spiel: Azul bitte"):
            with self.subTest(antwort=antwort):
                self.assertEqual(wahl("Wer beginnt?", R, antwort), ("frage", "Azul", 0, None))
        # mit eigener Frage gilt die neue Frage
        self.assertEqual(wahl("Wer beginnt?", R, "Spiel: Azul: Wie viele Fliesen?"),
                         ("frage", "Azul", 2, "Wie viele Fliesen?"))

    def test_kette_ueber_mehrere_rueckfragen(self):
        # SOLLTE-5: F1, R, "Brass", R(mehrdeutig), "Brass: Birmingham" -> F1
        k, _ = rag.katalog_aus_index([{"spiel_id": "brass-birmingham", "name": "Brass: Birmingham", "aliase": ["Brass"]},
                                      {"spiel_id": "brass-lancashire", "name": "Brass: Lancashire", "aliase": ["Brass"]}])
        wb = rag.chat_woerterbuch(k)
        rm = rag.RUECKFRAGE + " Meintest du Brass: Birmingham oder Brass: Lancashire?"
        self.assertEqual(rag.spiel_im_chat(chat("Wie viel Geld?", R, "Brass", rm, "Brass: Birmingham"), wb),
                         ("frage", "Brass: Birmingham", 0, None))
        self.assertEqual(rag.spiel_im_chat(chat("Wie viel Geld?", R, "Spiel: Brass", rm, "Spiel: Brass Lancashire"), wb),
                         ("frage", "Brass: Lancashire", 0, None))
        # Namensnachricht ohne vorige Rueckfrage ist keine Frage -> nur Bestaetigung
        self.assertEqual(wahl("Azul", R, "Azul"), ("gewechselt", "Azul", None, None))

    def test_rueckfrage_nur_von_uns_und_am_anfang(self):
        # K1: nur Assistant-Rolle; K2: nur Textanfang
        self.assertEqual(rag.spiel_im_chat([U("Wer beginnt?"), U(rag.RUECKFRAGE + " weiss ich nicht"), U("Azul")], WB),
                         ("frage", None, 2, None))
        self.assertEqual(wahl("Wer beginnt?", "Gute Frage. " + rag.RUECKFRAGE, "Azul"), ("frage", None, 2, None))
        self.assertEqual(rag.spiel_im_chat([U("Wer beginnt?"), {"role": "system", "content": R}, U("Azul")], WB),
                         ("frage", None, 2, None))

    def test_zweite_rueckfrage_beantwortet_die_juengste_frage(self):
        # Runde 7 (c)+(d): was gilt -- "Frage zwei?" nach der Rueckfrage ist kein Spielname und
        # ergibt keinen Vorschlag, also eine NEUE Frage; mit ihr beginnt eine neue Kette, und
        # die Wahl beantwortet sie (die letzte Frage vor der ersten Rueckfrage DIESER Kette).
        self.assertEqual(wahl("Frage eins?", R, "Frage zwei?", R, "Azul"), ("frage", "Azul", 2, None))
        # Ergibt die Antwort einen Vorschlag (b), bleibt die Kette -- beantwortet wird F1,
        # nie die Antwort auf die Rueckfrage
        self.assertEqual(wahl("Frage eins?", R, "Azull", R, "Azul"), ("frage", "Azul", 0, None))
        meldung = rag.KEIN_REGELHEFT + "Azull“ im Index. Meintest du Azul? Schreib zum Beispiel „Spiel: Azul“."
        self.assertEqual(wahl("Frage eins?", R, "Azull", meldung, "Azul"), ("frage", "Azul", 0, None))

    def test_andere_antwort_ist_keine_wahl(self):
        # Runde 7: was gilt -- (a) exakte Formen waehlen direkt und beantworten die Frage;
        # ungenaue Namen ergeben einen Vorschlag (b), gewaehlt wird dabei NIE; ohne
        # Vorschlag ist die Antwort eine neue Frage (c).
        for antwort in ("Bei Azul", "Spiel Azul", "für Azul", "Fuer Azul", "Das Spiel heißt Azul", "Für Azul bitte"):
            with self.subTest(antwort=antwort):
                self.assertEqual(wahl("Wer beginnt?", R, antwort), ("frage", "Azul", 0, None))
        for antwort, vorschlag in (("Zu Azul", ["Azul"]), ("Fudschein Magnat", ["Food Chain Magnate"]),
                                   ("Azulx", ["Azul"]), ("Azul natürlich", ["Azul"]), ("Wechsle zu Azul", ["Azul"]),
                                   ("Neues Spiel: Azul", ["Azul"])):
            with self.subTest(antwort=antwort):
                self.assertEqual(wahl("Wer beginnt?", R, antwort), ("unbekannt", antwort, None, vorschlag))
        # (c) auch mit Spielnamen darin: eine Frage ("?") oder mehr als 3 Woerter neben dem
        # Namen sind eine neue Frage -- sonst beantwortete die Wahl danach die alte Frage
        for antwort in ("Wie endet es?", "Und wer zieht als Zweiter?", "Keine Ahnung, wie viele Karten?",
                        "Wer beginnt bei Azul?", "Ich meinte eigentlich etwas ganz anderes als Azul"):
            with self.subTest(antwort=antwort):
                self.assertEqual(wahl("Wer beginnt?", R, antwort), ("frage", None, 2, None))
        # ohne Rueckfrage bleiben die Formen (a) gewoehnliche Fragen (Imperativ-Kollision)
        for antwort in ("Bei Azul", "Spiel Azul", "Für Azul"):
            with self.subTest(ohne_rueckfrage=antwort):
                self.assertEqual(wahl("Wer beginnt?", "Antwort.", antwort), ("frage", None, 2, None))

    def test_ketten_des_fuenften_kritikers(self):
        # d_ketten.py: 20 Antworten auf die Rueckfrage -- jede waehlt direkt und beantwortet
        # die urspruengliche Frage, oder sie ergibt einen Vorschlag und die Frage bleibt
        # gemerkt. 0 vertauschte Fragen.
        k, _ = rag.katalog_aus_index([{"name": "Azul", "spiel_id": "azul", "aliase": []},
                                      {"name": "Food Chain Magnate", "spiel_id": "food-chain-magnate", "aliase": ["FCM"]},
                                      {"name": "Brass: Birmingham", "spiel_id": "brass-birmingham", "aliase": ["Brass"]}])
        wb = rag.chat_woerterbuch(k)
        direkt = {"azul!": "Azul", "Azul?": "Azul", "Azul.": "Azul", "für Azul": "Azul", "Das Spiel heißt Azul": "Azul",
                  "Spiel Azul": "Azul", "Azul bitte danke": "Azul", "Azul, bitte": "Azul", "bei Azul": "Azul",
                  "FCM bitte": "Food Chain Magnate", "fcm": "Food Chain Magnate", "Brass Birmingham": "Brass: Birmingham",
                  "Azul :)": "Azul"}
        vorschlag = {"Azull": "Azul", "Asul": "Azul", "Azul natürlich": "Azul", "Food Chain": "Food Chain Magnate",
                     "Fod Chain Magnate": "Food Chain Magnate", "Wechsle zu Azul": "Azul", "Neues Spiel: Azul": "Azul"}
        self.assertEqual(len(direkt) + len(vorschlag), 20)
        for antwort, name in direkt.items():
            with self.subTest(direkt=antwort):
                self.assertEqual(rag.spiel_im_chat(chat("Wer beginnt?", R, antwort), wb), ("frage", name, 0, None))
        for antwort, name in vorschlag.items():
            with self.subTest(vorschlag=antwort):
                self.assertEqual(rag.spiel_im_chat(chat("Wer beginnt?", R, antwort), wb),
                                 ("unbekannt", antwort, None, [name]))
                meldung = f"{rag.KEIN_REGELHEFT}{antwort}“ im Index. Meintest du {name}? Schreib zum Beispiel „Spiel: {name}“."
                for wahl2 in (name, f"Spiel: {name}", R):
                    if wahl2 == R:      # d_ketten: zweite Runde nach einer (erneuten) Rueckfrage
                        v = chat("Wer beginnt?", R, antwort, R, f"Spiel: {name}")
                    else:
                        v = chat("Wer beginnt?", R, antwort, meldung, wahl2)
                    self.assertEqual(rag.spiel_im_chat(v, wb), ("frage", name, 0, None))

    def test_e2e_kritiker_fod_chain(self):
        # (d): "Wann verdient man Geld?" -> R -> "Fod Chain" -> Vorschlag -> "FCM" -> die Frage
        m = rag.KEIN_REGELHEFT + "Fod Chain“ im Index. Meintest du Food Chain Magnate? ..."
        for w in ("FCM", "Spiel: Food Chain Magnate"):
            with self.subTest(w=w):
                self.assertEqual(wahl("Wann verdient man Geld?", R, "Fod Chain", m, w),
                                 ("frage", "Food Chain Magnate", 0, None))
        # beliebig viele Runden
        self.assertEqual(wahl("Wann verdient man Geld?", R, "Fod Chain", m, "Food Chan", m, "Food Chaim", m, "Spiel: FCM"),
                         ("frage", "Food Chain Magnate", 0, None))
        # nach (c) beginnt eine neue Kette mit der neuen Frage
        self.assertEqual(wahl("Wann verdient man Geld?", R, "Fod Chain", m, "Wie baue ich die Kette?", R, "FCM"),
                         ("frage", "Food Chain Magnate", 4, None))
        # eine Wahl mit eigener Frage beantwortet diese
        self.assertEqual(wahl("Wann verdient man Geld?", R, "Fod Chain", m, "Spiel: FCM: Wer beginnt?"),
                         ("frage", "Food Chain Magnate", 4, "Wer beginnt?"))

    def test_name_ohne_rueckfrage_ist_eine_frage(self):
        self.assertEqual(wahl("Spiel: Azul", "Ok, ab jetzt Azul.", "Root"), ("frage", "Azul", 2, None))
        self.assertEqual(wahl("Azul"), ("frage", None, 0, None))

    def test_rueckfrage_nach_mehrdeutiger_wahl_mit_frage(self):
        k, _ = rag.katalog_aus_index([{"spiel_id": "brass-birmingham", "name": "Brass: Birmingham", "aliase": ["Brass"]},
                                      {"spiel_id": "brass-lancashire", "name": "Brass: Lancashire", "aliase": ["Brass"]}])
        wb = rag.chat_woerterbuch(k)
        r = rag.RUECKFRAGE + " Meintest du Brass: Birmingham oder Brass: Lancashire?"
        self.assertEqual(rag.spiel_im_chat(chat("Spiel: Brass: wieviel Geld?", r, "Brass: Birmingham"), wb),
                         ("frage", "Brass: Birmingham", 0, "wieviel Geld?"))
        # nach der Rueckfrage: die mehrdeutige Wahl war keine Frage -> nur Bestaetigung
        self.assertEqual(rag.spiel_im_chat(chat("Spiel: Brass", r, "Brass: Lancashire"), wb),
                         ("gewechselt", "Brass: Lancashire", None, None))

    def test_gewaehltes_spiel_bleibt_nach_rueckfrage(self):
        self.assertEqual(wahl("Wer beginnt?", R, "Azul", "Spieler 1.", "Und dann?"), ("frage", "Azul", 4, None))


class TestLaufzeit(unittest.TestCase):
    def test_250_spiele_500_nachrichten(self):
        spiele = [{"spiel_id": f"s{i}", "name": f"Spiel Nummer {i} Deluxe Edition", "aliase": [f"SN{i}"]}
                  for i in range(250)]
        wb = rag.chat_woerterbuch(rag.katalog_aus_index(spiele)[0])
        satz = ("Wie viel Geld bekomme ich eigentlich in der dritten Runde wenn ich vorher zwei Karten "
                "gespielt habe und der Marker auf dem Feld neben der Stadt liegt oder nicht")
        verlauf = chat(*(["Spiel: SN7", "Ok."] + [satz, "Antwort."] * 249 + [satz]))
        zeiten = []
        for _ in range(5):
            t = time.perf_counter()
            erg = rag.spiel_im_chat(verlauf, wb)
            zeiten.append(time.perf_counter() - t)
        self.assertEqual(erg[1], "Spiel Nummer 7 Deluxe Edition")
        self.assertLess(max(zeiten), 0.05, f"max {max(zeiten)*1000:.1f} ms")


# ===================================================================================
# Spec spiel-freitext (REQ-SPF-4 bis -16): Spiel aus dem Freitext, nur fuer markierte Spiele
# ===================================================================================
# Spec-PR: jeder Test ist einzeln mit @unittest.skip("devloop: REQ-SPF-<n> ...") markiert und traegt
# [REQ-SPF-<n>] in der ersten Docstring-Zeile. implement entfernt NUR das skip.
#
# Vom Test erwartete Schnittstellen (aus der Spec abgeleitet, Namen hier festgelegt):
#   rag.spiele_im_index(con): je Spiel zusaetzlich "im_freitext" (bool); ein fehlender Schluessel
#       zaehlt wie False (REQ-SPF-3; test_index.test_metadaten vergleicht die Eintraege exakt)
#   rag.katalog_aus_index(eintraege): nimmt Eintraege mit "im_freitext" an (unveraenderte Rueckgabe)
#   rag.chat_woerterbuch(katalog, markiert=None): markiert = Menge der kanonischen Namen der
#       markierten Spiele; None oder leer = keine Markierung (D', REQ-SPF-14)
#   rag.spiel_im_chat(nachrichten, wb): Signatur und 4-Tupel wie D'; dazu
#       Freitext-Wahl -> ("frage", Name, bis, None); zwei oder mehr markierte Nennungen
#       -> ("mehrdeutig", [Namen], None, None); Namensnachricht eines markierten Spiels ohne
#       Rueckfrage -> ("gewechselt", Name, None, None)
#   Ansage (REQ-SPF-9, A19): erste Zeile der Pipe-Antwort, siehe ansage()
M = {"Food Chain Magnate", "Spirit Island", "Terraforming Mars", "Carcassonne", "Codenames", "Flügelschlag",
     "Arche Nova", "Die Quacksalber von Quedlinburg", "Kingdomino", "Concordia"}


def wb_aus(eintraege):
    """Woerterbuch wie in der Pipe: Eintraege wie rag.spiele_im_index (mit im_freitext)."""
    katalog, _ = rag.katalog_aus_index(eintraege)
    return rag.chat_woerterbuch(katalog, markiert={e["name"] for e in eintraege if e.get("im_freitext")})


def wb_markiert(spiele, markiert):
    """spiele: [(Name, [Aliase])] wie SPIELE; markiert: Namen mit "im_freitext": true."""
    return wb_aus([{"spiel_id": rag.spiel_slug(n), "name": n, "aliase": a, "im_freitext": n in markiert}
                   for n, a in spiele])


def wahl_in(wb, *wechsel):
    return rag.spiel_im_chat(chat(*wechsel), wb)


def gewaehlt(erg):
    """Das Spiel, in dem beantwortet bzw. das bestaetigt wird -- sonst None (Rueckfrage/Meldung)."""
    return erg[1] if erg[0] in ("frage", "gewechselt") else None


def ansage(neu, alt):
    """Ansage-Zeile aus REQ-SPF-9 / A19 (<deine Frage> steht woertlich da)."""
    return f"*Gewechselt zu {neu}, vorher {alt}. Falls {alt} gemeint war: „Spiel: {alt}: <deine Frage>“.*"


def r_mehrdeutig(namen):
    """Rueckfrage der Pipe bei mehreren Namen (openwebui_pipe._spiel_aus_verlauf, "mehrdeutig")."""
    return f"{rag.RUECKFRAGE} Meintest du {' oder '.join(namen[:3])}? Schreib zum Beispiel „Spiel: {namen[0]}“."


# ---------- Eigenschaftstest (REQ-SPF-13 (b)) und D'-Referenz (REQ-SPF-14 (a)) ----------
EIGENSCHAFT_SEED = 20261223
EIGENSCHAFT_CHATS = 500
EIGENSCHAFT_MAX_NUTZER = 12
VORRAT = {
    "ohne_nennung": ["Wer beginnt?", "Wie viel Geld gibt es?", "Und zu dritt?", "Wie wird gewertet?", "Kann ich passen?",
                     "Was passiert am Rundenende?"],
    "eine_markierte": ["Wie wertet man Wiesen in Carcassonne?", "Wer beginnt bei FCM?", "Wie geht Kingdomio?",
                       "Wie in Carcasonne?", "Wie endet Concordia?", "Was ist Wingspan im Deutschen?",
                       "Wie baut man Gehege in Arche Nova?"],
    "eine_unmarkierte": ["Wie im Spiel Azul?", "Darf ich Root spielen?", "Ist das wie beim Skat?", "Wie endet das Spiel?",
                         "Wie viel Geld bei Brass?"],
    "zwei_nennungen": ["Ist Carcassonne wie Concordia?", "Spielt man Codenames wie Arche Nova?", "Ist Concordia wie Azul?",
                       "Kann ich wie in Dominion Karten kaufen?", "Ist Azul wie Root?"],
    "namensnachricht": ["Carcassonne", "Azul", "FCM bitte", "Concordia danke", "Root", "Kingdomino"],
    "ausdruecklich": ["Spiel: Azul", "Spiel: Concordia: Wer beginnt?", "Wechsel zu Everdell", "Spiel: Azull",
                      "Spiel: Kingdomino", "Spiel: Brass", "Spiel: Carcassonne: Ist das wie Concordia?"],
    "form_a": ["für Azul", "bei Carcassonne", "Das Spiel heißt Kingdomino", "Spiel Azul", "Concordia bitte"],
    "vorschlag": ["Azull", "Azul natürlich", "Fod Chain", "Carcassonne natürlich", "Wechsle zu Concordia"],
    "form_c": ["Und wer zieht als Zweiter?", "Wer beginnt bei Concordia?", "Wie baue ich die Kette in Arche Nova?",
               "Keine Ahnung, wie viele Karten?"],
}


def eigenschafts_chats(modul, wb, anzahl=EIGENSCHAFT_CHATS, seed=EIGENSCHAFT_SEED):
    """Chats fuer REQ-SPF-13 (b) / REQ-SPF-14 (a): [{"chat": [Texte, abwechselnd Nutzer/Assistent],
    "ergebnisse": [[Index der Nutzer-Nachricht, Ergebnis von spiel_im_chat bis dorthin], ...]}].

    Die Nutzer-Nachrichten haengen nur vom Seed ab, nicht von den Ergebnissen; jede Assistant-
    Nachricht entsteht aus dem Ergebnis wie in der Pipe: Antwort mit Marker [Spiel=<Name>] (bei
    einem Wechsel nach REQ-SPF-9 mit der Ansage-Zeile davor), "Ok, ab jetzt X.", die Rueckfrage
    ohne Wahl (R), die Rueckfrage bei mehreren Namen oder die KEIN_REGELHEFT-Meldung.
    modul: rag (oder das rag.py eines frueheren Stands, chat_referenz.py --erzeuge)."""
    import random
    rnd = random.Random(seed)
    arten = sorted(VORRAT)
    chats = []
    for _ in range(anzahl):
        nutzer = [rnd.choice(VORRAT[rnd.choice(arten)]) for _ in range(rnd.randint(1, EIGENSCHAFT_MAX_NUTZER))]
        texte, ergebnisse, aktuell = [], [], None
        for n in nutzer:
            texte.append(n)
            i = len(texte) - 1
            erg = modul.spiel_im_chat(chat(*texte), wb)
            erg = json_wert(erg)
            ergebnisse.append([i, erg])
            art = erg[0]
            if art == "frage" and erg[1]:
                antwort = f"Antwort [Spiel={erg[1]}]"
                if (aktuell and erg[1] != aktuell and erg[2] == i and modul.explizite_wahl(n, wb) is None):
                    antwort = ansage(erg[1], aktuell) + "\n\n" + antwort
            elif art == "frage":
                antwort = modul.RUECKFRAGE + " Schreib zum Beispiel „Spiel: Azul“. Im Index: 52 Spiele."
            elif art == "gewechselt":
                antwort = f"Ok, ab jetzt {erg[1]}."
            elif art == "mehrdeutig":
                antwort = (f"{modul.RUECKFRAGE} Meintest du {' oder '.join(erg[1][:3])}? "
                           f"Schreib zum Beispiel „Spiel: {erg[1][0]}“.")
            else:
                vorschlaege = erg[3] or []
                meintest = f" Meintest du {' oder '.join(vorschlaege[:3])}?" if vorschlaege else ""
                antwort = (f"{modul.KEIN_REGELHEFT}{erg[1]}“ im Index.{meintest} "
                           f"Schreib zum Beispiel „Spiel: {vorschlaege[0] if vorschlaege else 'Azul'}“.")
            if art in ("frage", "gewechselt") and erg[1]:
                aktuell = erg[1]
            texte.append(antwort)
        chats.append({"chat": texte, "ergebnisse": ergebnisse})
    return chats


def json_wert(erg):
    """Ergebnis so, wie es in chat_referenz.json steht (Tupel -> Liste)."""
    import json
    return json.loads(json.dumps(list(erg), ensure_ascii=False))


class TestFreitextNennung(unittest.TestCase):
    """REQ-SPF-4: was als Nennung zaehlt -- nur exakt (E7), am Ergebnis von spiel_im_chat als erste Nachricht.
    REQ-SPF-5 ist in Fassung 5 gestrichen (die Sperre hatte ohne unscharfe Nennungen keinen Gegenstand)."""

    @unittest.skip("devloop: REQ-SPF-4 (1) nur exakte Nennung, Wortgrenzen; Tippfehler und Beugung nennen nichts")
    def test_req_spf_4_nennung_nur_exakt_und_wortgrenzen(self):
        """[REQ-SPF-4] (1) Felsensaga (markiert, erfunden) wird exakt, mit Bindestrich, getrennt geschrieben und in
        Grossbuchstaben genannt; Tippfehler ("Felsensage") und Beugung ("Felsensagas") nennen nichts (E7), ebenso
        das nicht markierte "Das Spiel" und das Teilwort "Felsen"."""
        wb = wb_markiert([("Felsensaga", []), ("Das Spiel", [])], {"Felsensaga"})
        for q in ("Wie funktioniert Angeln in Felsensaga?", "Felsensaga-Regeln zum Angeln?", "Wie geht Angeln bei felsen saga?",
                  "Wie geht Angeln bei FELSENSAGA?"):
            with self.subTest(q=q):
                self.assertEqual(wahl_in(wb, q), ("frage", "Felsensaga", 0, None))
        for q in ("Wie funktioniert Angeln in Felsensage?", "Felsensagas Angelregel?", "Wie endet das Spiel?",
                  "Was ist ein Felsen?"):
            with self.subTest(q=q):
                self.assertEqual(wahl_in(wb, q), ("frage", None, 0, None))

    @unittest.skip("devloop: REQ-SPF-4 (2) Tippfehler und fremde Titel ergeben keine Nennung")
    def test_req_spf_4_tippfehler_und_fremde_titel_keine_nennung(self):
        """[REQ-SPF-4] (2) Tippfehler und fremde Titel, je als erste Nachricht -> ("frage", None, 0, None):
        "Domiinon" mit Markierung M (Fassung 4a: Kingdomino), "Stone Age" (nicht im Index) und "Stonesage" bei
        markiertem Stonesago, "Kingdom" (nur Kingdomino markiert), "Stones" (nur Stonesago markiert). Gegenprobe:
        die exakten Namen treffen."""
        self.assertEqual(wahl_in(wb_markiert(SPIELE, M), "Kann ich wie in Domiinon Karten kaufen?"), ("frage", None, 0, None))
        wb = wb_markiert(SPIELE, {"Kingdomino"})
        self.assertEqual(wahl_in(wb, "Wie groß ist mein Kingdom?"), ("frage", None, 0, None))
        self.assertEqual(wahl_in(wb, "Wie geht Kingdomino?"), ("frage", "Kingdomino", 0, None))
        for spiele in ([("Stonesago", [])], [("Stonesago", []), ("Das Spiel", [])], SPIELE + [("Stonesago", [])]):
            with self.subTest(spiele=len(spiele)):
                wb = wb_markiert(spiele, {"Stonesago"})
                for q in ("Wie geht Angeln bei Stone Age?", "Wie geht Angeln in Stonesage?", "Wie viele Stones?"):
                    with self.subTest(q=q):
                        self.assertEqual(wahl_in(wb, q), ("frage", None, 0, None))
                self.assertEqual(wahl_in(wb, "Wie viele Steine in Stonesago?"), ("frage", "Stonesago", 0, None))

    def test_req_spf_4_gemeinsamer_alias_nennt_beide(self):
        """[REQ-SPF-4] "Brass" ist Alias von zwei markierten Spielen -> beide genannt, kein Spiel gewaehlt
        (Rueckfrage nach REQ-SPF-7)."""
        eintraege = [{"spiel_id": "brass-birmingham", "name": "Brass: Birmingham", "aliase": ["Brass"], "im_freitext": True},
                     {"spiel_id": "brass-lancashire", "name": "Brass: Lancashire", "aliase": ["Brass"], "im_freitext": True},
                     {"spiel_id": "azul", "name": "Azul", "aliase": [], "im_freitext": False}]
        erg = wahl_in(wb_aus(eintraege), "Wie viel Geld bei Brass?")
        self.assertEqual(erg[0], "mehrdeutig", erg)
        self.assertEqual(sorted(erg[1]), ["Brass: Birmingham", "Brass: Lancashire"])
        self.assertIsNone(gewaehlt(erg))


class TestFreitextImChat(unittest.TestCase):
    """REQ-SPF-7 bis -11 am Ergebnis von spiel_im_chat."""

    def test_req_spf_7_zwei_nennungen_rueckfrage_und_altes_spiel_bleibt(self):
        """[REQ-SPF-7] Zwei markierte Spiele genannt -> Rueckfrage (mehrdeutig); im Verlauf bleibt das alte Spiel,
        eine Antwort der Form (a) beantwortet die Frage mit beiden Namen."""
        wb = wb_markiert(SPIELE, M)
        q = "Ist Carcassonne wie Concordia?"
        erg = wahl_in(wb, "Spiel: Azul", "Ok, ab jetzt Azul.", q)
        self.assertEqual(erg[0], "mehrdeutig", erg)
        self.assertEqual(sorted(erg[1]), ["Carcassonne", "Concordia"])
        rm = r_mehrdeutig(sorted(erg[1]))
        self.assertEqual(wahl_in(wb, "Spiel: Azul", "Ok, ab jetzt Azul.", q, rm, "Und dann?"), ("frage", "Azul", 4, None))
        self.assertEqual(wahl_in(wb, "Spiel: Azul", "Ok, ab jetzt Azul.", q, rm, "Concordia"),
                         ("frage", "Concordia", 2, None))
        self.assertEqual(wahl_in(wb, q, rm, "Spiel: Carcassonne"), ("frage", "Carcassonne", 0, None))
        erste = wahl_in(wb, q)
        self.assertEqual((erste[0], sorted(erste[1])), ("mehrdeutig", ["Carcassonne", "Concordia"]))

    def test_req_spf_8_freitext_wahl_gilt_ohne_fenster(self):
        """[REQ-SPF-8] Nach einer Freitext-Wahl bleiben 250 Folgefragen ohne Nennung (und Nennungen nicht
        markierter Spiele) im gewaehlten Spiel."""
        wb = wb_markiert(SPIELE, M)
        v = ["Wie wertet man Wiesen in Carcassonne?", "A."]
        v += ["Ist das wie bei Root?", "A.", "Wie bei Brass Birmingham?", "A.", "Wie endet das Spiel?", "A."]
        for i in range(250):
            v += [f"Folgefrage {i}?", "A."]
        v.append("Und noch eine?")
        self.assertEqual(wahl_in(wb, *v), ("frage", "Carcassonne", len(v) - 1, None))
        # nur das gewaehlte Spiel genannt: bleibt, keine Rueckfrage
        self.assertEqual(wahl_in(wb, "Wie wertet man Wiesen in Carcassonne?", "A.", "Wie endet Carcassonne?"),
                         ("frage", "Carcassonne", 2, None))

    @unittest.skip("devloop: REQ-SPF-9 Wechsel nur bei exakter Nennung, Tippfehler bleibt im Spiel")
    def test_req_spf_9_wechsel_auf_anderes_markiertes_spiel(self):
        """[REQ-SPF-9] Ein anderes markiertes Spiel in einer Frage wechselt (auch von einem ausdruecklich
        gewaehlten, nicht markierten Spiel), nur bei exakter Nennung: ein Tippfehler bleibt im bisherigen Spiel
        (E7); die Ansage-Zeile im Verlauf aendert nichts und ist keine Rueckfrage."""
        wb = wb_markiert(SPIELE, M)
        start = ("Spiel: Azul", "Ok, ab jetzt Azul.")
        self.assertEqual(wahl_in(wb, *start, "Wie wertet man Wiesen in Carcassonne?"), ("frage", "Carcassonne", 2, None))
        self.assertEqual(wahl_in(wb, *start, "Wie in Carcasonne?"), ("frage", "Azul", 2, None))
        self.assertEqual(wahl_in(wb, "Wer beginnt bei FCM?", "A.", "Wie endet Concordia?"), ("frage", "Concordia", 2, None))
        # nicht markiertes Spiel genannt: kein Wechsel (D')
        self.assertEqual(wahl_in(wb, "Wer beginnt bei FCM?", "A.", "Ist das wie bei Azul?"),
                         ("frage", "Food Chain Magnate", 2, None))
        # Verlauf mit Ansage == Verlauf ohne Ansage-Zeile (A21)
        mit = ansage("Carcassonne", "Azul") + "\n\nAntwort."
        for weiter in ("Und dann?", "Azul", "Root", "Concordia", "Spiel: Azul"):
            with self.subTest(weiter=weiter):
                a = wahl_in(wb, *start, "Wie wertet man Wiesen in Carcassonne?", mit, weiter)
                b = wahl_in(wb, *start, "Wie wertet man Wiesen in Carcassonne?", "Antwort.", weiter)
                self.assertEqual(a, b)
        # die Ansage ist keine Rueckfrage: "Azul" danach ist kein Wahl-Versuch (D' (a)), "Und dann?" keine (c)
        self.assertEqual(wahl_in(wb, *start, "Wie wertet man Wiesen in Carcassonne?", mit, "Und dann?"),
                         ("frage", "Carcassonne", 4, None))
        self.assertEqual(wahl_in(wb, *start, "Wie wertet man Wiesen in Carcassonne?", mit, "Azul"),
                         ("frage", "Carcassonne", 4, None))

    def test_req_spf_10_namensnachricht_markiert(self):
        """[REQ-SPF-10] Namensnachricht eines markierten Spiels ohne Rueckfrage -> nur Bestaetigung, auch im
        laufenden Chat; im Verlauf setzt sie das Spiel; nach einer Rueckfrage gilt D' (a) unveraendert."""
        wb = wb_markiert(SPIELE, {"Brass: Birmingham", "Food Chain Magnate"})
        self.assertEqual(wahl_in(wb, "Brass"), ("gewechselt", "Brass: Birmingham", None, None))
        self.assertEqual(wahl_in(wb, "Brass bitte"), ("gewechselt", "Brass: Birmingham", None, None))
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.", "Brass bitte"),
                         ("gewechselt", "Brass: Birmingham", None, None))
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.", "Brass bitte",
                                 "Ok, ab jetzt Brass: Birmingham.", "Wie viel Geld?"),
                         ("frage", "Brass: Birmingham", 4, None))
        self.assertEqual(wahl_in(wb, "Wer beginnt?", R, "Brass"), ("frage", "Brass: Birmingham", 0, None))
        # nicht markiert: wie D' (gewoehnliche Frage)
        self.assertEqual(wahl_in(wb, "Azul"), ("frage", None, 0, None))
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Magnate", "Ok.", "Azul"), ("frage", "Food Chain Magnate", 2, None))

    def test_req_spf_11_rueckfragen_kette(self):
        """[REQ-SPF-11] Nach einer Rueckfrage gelten D' (a) bis (d) zuerst; nur eine neue Frage (c) mit Nennung
        waehlt per Freitext und wird selbst beantwortet."""
        wb = wb_markiert(SPIELE, {"Brass: Birmingham", "Food Chain Magnate"})
        self.assertEqual(wahl_in(wb, "Wer beginnt?", R, "Wer beginnt bei Brass?"), ("frage", "Brass: Birmingham", 2, None))
        self.assertEqual(wahl_in(wb, "Wer beginnt?", R, "Brass natürlich"),
                         ("unbekannt", "Brass natürlich", None, ["Brass: Birmingham"]))
        self.assertEqual(wahl_in(wb, "Wer beginnt?", R, "Brass"), ("frage", "Brass: Birmingham", 0, None))
        m = rag.KEIN_REGELHEFT + "Fod Chain“ im Index. Meintest du Food Chain Magnate? Schreib zum Beispiel „Spiel: Food Chain Magnate“."
        self.assertEqual(wahl_in(wb, "Wer beginnt?", R, "Fod Chain"), ("unbekannt", "Fod Chain", None, ["Food Chain Magnate"]))
        self.assertEqual(wahl_in(wb, "Wer beginnt?", R, "Fod Chain", m, "FCM"), ("frage", "Food Chain Magnate", 0, None))
        self.assertEqual(wahl_in(wb, "Wann verdient man Geld?", R, "Fod Chain", m, "Wie baue ich die Kette in Brass?"),
                         ("frage", "Brass: Birmingham", 4, None))
        # (c) mit Nennung, waehrend schon ein anderes Spiel gewaehlt ist: Wechsel (die Pipe sagt ihn an)
        self.assertEqual(wahl_in(wb, "Spiel: Azul", "Ok.", "Spiel: Azull", rag.KEIN_REGELHEFT + "Azull“ im Index. Meintest du Azul?",
                                 "Wie baue ich die Kette in Brass?"), ("frage", "Brass: Birmingham", 4, None))


class TestFreitextEigenschaft(unittest.TestCase):
    def test_req_spf_13_jede_antwort_bleibt_im_verlauf_gueltig(self):
        """[REQ-SPF-13] 500 Chats (fester Seed): Nach jeder Antwort mit Marker G (und jeder Bestaetigung
        "Ok, ab jetzt G.") ergibt "Und wie endet es?" wieder G."""
        wb = wb_markiert(SPIELE, M)
        chats = eigenschafts_chats(rag, wb)
        paare, gegen, wechsel = 0, [], 0
        for c in chats:
            texte = c["chat"]
            for i, erg in c["ergebnisse"]:
                g = gewaehlt(erg)
                if g is None:
                    continue
                wechsel += texte[i + 1].startswith("*Gewechselt zu ")
                probe = chat(*texte[:i + 2], "Und wie endet es?")
                r = rag.spiel_im_chat(probe, wb)
                paare += 1
                if (r[0], r[1]) != ("frage", g):
                    gegen.append((texte[:i + 2], g, r))
        print(f"\n  REQ-SPF-13: {len(chats)} Chats, {paare} Paare (Antwort, Folgefrage) geprueft, "
              f"davon {wechsel} nach einem Wechsel mit Ansage, {len(gegen)} Gegenbeispiele")
        # der Vorrat erreicht die Faelle, um die es geht (sonst prueft der Test nichts)
        self.assertGreater(paare, 1000)
        self.assertGreater(wechsel, 50)
        self.assertEqual(gegen[:3], [])


class TestDStrichReferenz(unittest.TestCase):
    def test_req_spf_14_ohne_markierung_wie_d_strich(self):
        """[REQ-SPF-14] Jeder Eintrag aus chat_referenz.json (erzeugt mit rag.py von 1e3a5c0) ergibt mit dem
        heutigen Code und unmarkiertem Katalog denselben Wert -- mit chat_woerterbuch ohne und mit leerer
        Markierung."""
        import json
        import os
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat_referenz.json"), encoding="utf-8") as f:
            ref = json.load(f)
        self.assertIn("1e3a5c0", ref["_erzeugt_mit"])
        eintraege = [{"spiel_id": rag.spiel_slug(n), "name": n, "aliase": a} for n, a in ref["spiele"]]
        katalog, _ = rag.katalog_aus_index(eintraege)
        for name, wb in (("ohne markiert", rag.chat_woerterbuch(katalog)),
                         ("markiert leer", rag.chat_woerterbuch(katalog, markiert=set())),
                         ("im_freitext False", wb_aus([dict(e, im_freitext=False) for e in eintraege]))):
            verglichen, falsch = 0, []
            for verlauf, soll in ref["einzeln"]:
                verglichen += 1
                ist = json_wert(rag.spiel_im_chat(chat(*verlauf), wb))
                if ist != soll:
                    falsch.append((verlauf, soll, ist))
            for c in ref["chats"]:
                for i, soll in c["ergebnisse"]:
                    verglichen += 1
                    ist = json_wert(rag.spiel_im_chat(chat(*c["chat"][:i + 1]), wb))
                    if ist != soll:
                        falsch.append((c["chat"][:i + 1], soll, ist))
            print(f"\n  REQ-SPF-14 ({name}): {verglichen} Eintraege verglichen, {len(falsch)} abweichend")
            with self.subTest(wb=name):
                self.assertGreater(verglichen, 3000)
                self.assertEqual(falsch[:3], [])


class TestTestkatalogMitMarkierung(unittest.TestCase):
    """REQ-SPF-15: Katalog aus test_chat.py (52 Titel) mit Markierung M, die 100 Fragen und die Listen."""

    LISTE_A = [("Wie punktet man in Food Chain Magnate?", "Food Chain Magnate"), ("Wer beginnt bei FCM?", "Food Chain Magnate"),
               ("Wie geht der Marketingteil in Food Chain?", "Food Chain Magnate"),
               ("Spirit-Island-Regeln zur Angst?", "Spirit Island"),
               ("Wie viele Karten in Terraforming Mars?", "Terraforming Mars"),
               ("Was kostet ein Projekt bei Terraforming?", "Terraforming Mars"),
               ("Wie wertet man Wiesen in Carcassonne?", "Carcassonne"), ("Wer gibt in Codenames die Hinweise?", "Codenames"),
               ("Wie viele Eier legt man in Flügelschlag?", "Flügelschlag"),
               ("Wie viele Eier bei Fluegelschlag?", "Flügelschlag"), ("Was ist Wingspan im Deutschen?", "Flügelschlag"),
               ("Wie baut man Gehege in Arche Nova?", "Arche Nova"), ("Wie funktioniert Ark Nova solo?", "Arche Nova"),
               ("Was macht die Kreuzspinne bei Quacksalber?", "Die Quacksalber von Quedlinburg"),
               ("Kingdomino: wer beginnt?", "Kingdomino"), ("Wie endet Concordia?", "Concordia"),
               ("Was kostet Werbung bei Food-Chain-Magnate?", "Food Chain Magnate"),
               ("Wie funktioniert Angeln in Food Chain Magnat?", "Food Chain Magnate")]
    LISTE_B = ["Wie in Carcasonne?", "Wie viele Karten in Terraformin Mars?", "Was ist Spirit Iland?", "Gehege in Arche Nowa?",
               "Wie geht Kingdomio?", "Concordias Ende?", "Wer gewinnt in Codename?", "Fluegelschlags Eier?",
               "Wann explodiert der Kessel bei den Quacksalbern von Quedlinburg?"]
    GEGENFAELLE = ["Carcassonneregeln?", "Kann ich wie in Dominion Karten kaufen?", "Wie viel Mars-Geld?",
                   "Ist das Konkordanz?", "Welche Nova?", "Code?"]
    TREFFER_ERSTE = {"Wie in Carcassonne, oder?": "Carcassonne", "Hat das was mit Codenames zu tun?": "Codenames"}

    @property
    def wb(self):
        if not hasattr(self, "_wb"):
            self._wb = wb_markiert(SPIELE, M)
        return self._wb

    def test_req_spf_15_listen_wie_in_der_spec(self):
        """[REQ-SPF-15] Die Listen stehen woertlich in der Spec (A18, Fassung 5): Liste A 18, Liste B 9 (ohne
        Soll-Spiel), 6 Gegenfaelle; Markierung M gegen den Katalog."""
        self.assertEqual((len(self.LISTE_A), len(self.LISTE_B), len(self.GEGENFAELLE)), (18, 9, 6))
        self.assertEqual(len(M), 10)
        self.assertTrue(M <= set(KATALOG))
        self.assertTrue({s for _, s in self.LISTE_A} <= M)
        self.assertTrue(set(self.TREFFER_ERSTE) <= set(FRAGEN))
        self.assertIn("Kann ich wie in Dominion Karten kaufen?", FRAGEN)

    def test_req_spf_15_erste_nachricht(self):
        """[REQ-SPF-15] Punkt 1: genau Carcassonne- und Codenames-Frage waehlen ihr Spiel, die Dominion-Frage
        keines, die uebrigen 97 wie test_erste_frage_legt_nie_ein_spiel_fest."""
        soll = lambda q: (("unbekannt", q.split(":", 1)[1].strip(), None, []) if q.lower().startswith("spiel:")
                          else ("frage", self.TREFFER_ERSTE.get(q), 0, None))
        falsch = [(q, r) for q in FRAGEN if (r := wahl_in(self.wb, q)) != soll(q)]
        self.assertEqual(falsch, [])
        self.assertEqual(wahl_in(self.wb, "Kann ich wie in Dominion Karten kaufen?"), ("frage", None, 0, None))
        self.assertEqual(sum(1 for q in FRAGEN if gewaehlt(wahl_in(self.wb, q))), 2)

    def test_req_spf_15_laufender_chat(self):
        """[REQ-SPF-15] Punkt 2: nach den drei Starts wechseln nur die Carcassonne- und die Codenames-Frage
        (REQ-SPF-9), alle uebrigen wie test_laufender_chat_wechselt_nie_ueber_freitext."""
        for start in ("Spiel: Food Chain Magnate", "Spiel: Azul", "Wechsel zu Everdell"):
            vorher = rag.explizite_wahl(start, WB)[0][0]
            falsch = [(q, r) for q in FRAGEN if not q.lower().startswith("spiel:")
                      and (r := wahl_in(self.wb, start, "Ok.", q)) != ("frage", self.TREFFER_ERSTE.get(q, vorher), 2, None)]
            with self.subTest(start=start):
                self.assertEqual(falsch, [])

    @unittest.skip("devloop: REQ-SPF-15 Punkt 3 Liste A 18/18 Treffer, Liste B 9/9 ohne Nennung, Gegenfaelle")
    def test_req_spf_15_trefferlisten(self):
        """[REQ-SPF-15] Punkt 3: Liste A trifft vollstaendig (18), Liste B ergibt je ("frage", None, 0, None)
        (Tippfehler und Beugungen, E7; Ausgabe "ohne Nennung x/9"), Gegenfaelle waehlen kein Spiel, keine Frage
        waehlt ein anderes als das genannte Spiel."""
        fehl = []
        for q, s in self.LISTE_A:
            g = gewaehlt(wahl_in(self.wb, q))
            if g is not None and g != s:
                fehl.append((q, s, g))
        for q in self.LISTE_B + self.GEGENFAELLE:
            g = gewaehlt(wahl_in(self.wb, q))
            if g is not None:
                fehl.append((q, None, g))
        self.assertEqual(fehl, [], "Fehlzuordnung")
        a = [(q, wahl_in(self.wb, q)) for q, s in self.LISTE_A]
        self.assertEqual([(q, r) for (q, r), (_, s) in zip(a, self.LISTE_A) if r != ("frage", s, 0, None)], [])
        for q in self.GEGENFAELLE:
            with self.subTest(gegen=q):
                self.assertEqual(wahl_in(self.wb, q), ("frage", None, 0, None))
        b = [(q, wahl_in(self.wb, q)) for q in self.LISTE_B]
        genannt = [(q, r) for q, r in b if r != ("frage", None, 0, None)]
        print(f"\n  REQ-SPF-15 Liste B: ohne Nennung {len(b) - len(genannt)}/{len(b)}"
              + "".join(f"\n    genannt: {q} -> {r}" for q, r in genannt))
        self.assertEqual(genannt, [])


class TestLaufzeitMitMarkierung(unittest.TestCase):
    """REQ-SPF-16: spiel_im_chat ohne Netz, Maximum ueber 5 Laeufe; Ausgabe typisch (Median) und max."""

    SATZ = ("Wie viel Geld bekomme ich eigentlich in der dritten Runde wenn ich vorher zwei Karten "
            "gespielt habe und der Marker auf dem Feld neben der Stadt liegt oder nicht")

    def messe(self, markiert, paare):
        import statistics
        spiele = [{"spiel_id": f"s{i}", "name": f"Spiel Nummer {i} Deluxe Edition", "aliase": [f"SN{i}"],
                   "im_freitext": i < markiert} for i in range(250)]
        wb = wb_aus(spiele)
        verlauf = chat(*(["Spiel: SN7", "Ok."] + [self.SATZ, "Antwort."] * paare + [self.SATZ]))
        zeiten = []
        for _ in range(5):
            t = time.perf_counter()
            erg = rag.spiel_im_chat(verlauf, wb)
            zeiten.append(time.perf_counter() - t)
        self.assertEqual(erg, ("frage", "Spiel Nummer 7 Deluxe Edition", len(verlauf) - 1, None))
        n_nutzer = sum(1 for m in verlauf if m["role"] == "user")
        print(f"\n  REQ-SPF-16 ({markiert} markiert, {len(verlauf)} Nachrichten, {n_nutzer} Nutzer): "
              f"typisch {statistics.median(zeiten) * 1000:.0f} ms, max {max(zeiten) * 1000:.0f} ms")
        return n_nutzer, zeiten

    def test_req_spf_16_zehn_markiert_100_nachrichten(self):
        """[REQ-SPF-16] Fall 2: 250 Spiele, 10 markiert, 50 Nutzer-Nachrichten (die erste eine ausdrueckliche
        Wahl), max ueber 5 Laeufe unter 50 ms (Fassung 5; bis Fassung 4a 100 ms)."""
        n, zeiten = self.messe(10, 48)
        self.assertEqual(n, 50)
        self.assertLess(max(zeiten), 0.050, f"max {max(zeiten) * 1000:.1f} ms")

    @unittest.skip("devloop: REQ-SPF-16 Fall 3 Budget 100 ms (Fassung 5)")
    def test_req_spf_16_zwanzig_markiert_500_nachrichten(self):
        """[REQ-SPF-16] Fall 3: 250 Spiele, 20 markiert, "500 Nachrichten" genau wie TestLaufzeit (501 Nachrichten,
        251 Nutzer-Nachrichten), max unter 100 ms (Fassung 5; bis Fassung 4a 1000 ms)."""
        n, zeiten = self.messe(20, 249)
        self.assertEqual(n, 251)
        self.assertLess(max(zeiten), 0.100, f"max {max(zeiten) * 1000:.1f} ms")


# ---------- Fassung 4a: laengster Titel gewinnt (E5, REQ-SPF-18), gemeinsame Schreibweise (E6) ----------
BB, BL = "Brass: Birmingham", "Brass: Lancashire"


def wb_e5(spiele, markiert):
    """Kleiner Katalog [(Name, [Aliase])] mit Markierung, wie vorabmessung.e5()."""
    return wb_markiert(spiele, set(markiert))


class TestLaengsterTitel(unittest.TestCase):
    """REQ-SPF-18 Detektoren (2) bis (5) am Ergebnis von spiel_im_chat."""

    def test_req_spf_18_unmarkierter_laengerer_titel_verdraengt(self):
        """[REQ-SPF-18] (2) "Food Chain Island" (nicht markiert) enthaelt den Alias "Food Chain" des markierten
        FCM: keine Nennung; im Chat nach "Spiel: Food Chain Island" kein Wechsel. Gegenprobe ohne Food Chain
        Island im Katalog -> FCM."""
        fcm = [("Food Chain Magnate", ["FCM", "Food Chain"]), ("Food Chain Island", [])]
        wb = wb_e5(fcm, ["Food Chain Magnate"])
        q = "Wie endet Food Chain Island?"
        self.assertEqual(wahl_in(wb, q), ("frage", None, 0, None))
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Island", "Ok, ab jetzt Food Chain Island.", q),
                         ("frage", "Food Chain Island", 2, None))
        self.assertEqual(wahl_in(wb_e5(fcm[:1], ["Food Chain Magnate"]), q), ("frage", "Food Chain Magnate", 0, None))
        # im FCM-Chat: kein Wechsel, kein Verbleib ueber die Nennung -- FCM bleibt als gewaehltes Spiel (D')
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Magnate", "Ok.", q), ("frage", "Food Chain Magnate", 2, None))

    def test_req_spf_18_erweiterung_gewinnt(self):
        """[REQ-SPF-18] (3) Everdell und Everdell: Pearlbrook beide markiert: "Everdell: Pearlbrook" waehlt die
        Erweiterung ohne Rueckfrage (G8 aufgeloest) -- im kleinen Katalog und im Katalog aus test_chat.py."""
        for spiele in ([("Everdell", []), ("Everdell: Pearlbrook", ["Pearlbrook"])], SPIELE):
            with self.subTest(spiele=len(spiele)):
                wb = wb_e5(spiele, ["Everdell", "Everdell: Pearlbrook"])
                self.assertEqual(wahl_in(wb, "Wie geht Everdell: Pearlbrook?"), ("frage", "Everdell: Pearlbrook", 0, None))
                self.assertEqual(wahl_in(wb, "Wie geht Everdell?"), ("frage", "Everdell", 0, None))
                self.assertEqual(wahl_in(wb, "Spiel: Everdell", "Ok.", "Wie geht Everdell: Pearlbrook?"),
                                 ("frage", "Everdell: Pearlbrook", 2, None))

    def test_req_spf_18_unmarkierte_erweiterung(self):
        """[REQ-SPF-18] (4) 7 Wonders markiert, 7 Wonders: Duel nicht: "Wer beginnt bei 7 Wonders Duel?" nennt
        nichts; "Wer beginnt bei 7 Wonders?" nennt 7 Wonders (Gegenprobe)."""
        for spiele in ([("7 Wonders", []), ("7 Wonders: Duel", ["Duel"])], SPIELE):
            with self.subTest(spiele=len(spiele)):
                wb = wb_e5(spiele, ["7 Wonders"])
                self.assertEqual(wahl_in(wb, "Wer beginnt bei 7 Wonders Duel?"), ("frage", None, 0, None))
                self.assertEqual(wahl_in(wb, "Wer beginnt bei 7 Wonders?"), ("frage", "7 Wonders", 0, None))

    def test_req_spf_18_teilweise_ueberlappung(self):
        """[REQ-SPF-18] (5) "Food Chain Magnate" markiert, erfundenes "Magnate Island" nicht: "Ist Food Chain
        Magnate Island ein Spiel?" nennt Food Chain Magnate (keiner der Titel liegt ganz im anderen)."""
        wb = wb_e5([("Food Chain Magnate", []), ("Magnate Island", [])], ["Food Chain Magnate"])
        self.assertEqual(wahl_in(wb, "Ist Food Chain Magnate Island ein Spiel?"), ("frage", "Food Chain Magnate", 0, None))

    def test_req_spf_18_brass_lancashire(self):
        """[REQ-SPF-18] (1) als spiel_im_chat, vorabmessung.e5(): "Brass: Lancashire" (nicht markiert) verdraengt
        "Brass" (Birmingham, markiert) -- mit und ohne gemeinsamen Alias; ohne Lancashire im Katalog trifft
        Birmingham. Die Nachricht "Brass: Lancashire" allein ist keine Namensnachricht von Birmingham (REQ-SPF-10)."""
        q = "Wie viel Geld gibt es bei Brass: Lancashire?"
        for alias_l in ([], ["Brass"]):
            with self.subTest(alias_lancashire=alias_l):
                wb = wb_e5([(BB, ["Brass"]), (BL, alias_l)], [BB])
                self.assertEqual(wahl_in(wb, q), ("frage", None, 0, None))
                self.assertEqual(wahl_in(wb, "Brass: Lancashire"), ("frage", None, 0, None))
                self.assertEqual(wahl_in(wb, "Spiel: Brass: Lancashire", "Ok.", q), ("frage", BL, 2, None))
                self.assertEqual(wahl_in(wb, "Spiel: Brass: Lancashire", "Ok.", "Brass: Lancashire"), ("frage", BL, 2, None))
                self.assertEqual(wahl_in(wb, "Spiel: Brass: Birmingham", "Ok.", q), ("frage", BB, 2, None))
        self.assertEqual(wahl_in(wb_e5([(BB, ["Brass"])], [BB]), q), ("frage", BB, 0, None))


class TestTippfehlerImLaengerenTitel(unittest.TestCase):
    def test_req_spf_18_tippfehler_im_laengeren_titel_verdraengt_nicht(self):
        """[REQ-SPF-18] (7) Tippfehler im laengeren Titel verdraengt nicht (A29, G12): nur Brass: Birmingham (Alias
        "Brass") markiert, Lancashire ohne den Alias: "Brass Lancashir" -> Brass: Birmingham (exakte Nennung
        "Brass"); mit gemeinsamem Alias "Brass" -> beide genannt, Rueckfrage (E6)."""
        q = "Wie viel Geld gibt es bei Brass Lancashir?"
        self.assertEqual(wahl_in(wb_e5([(BB, ["Brass"]), (BL, [])], [BB]), q), ("frage", BB, 0, None))
        erg = wahl_in(wb_e5([(BB, ["Brass"]), (BL, ["Brass"])], [BB]), q)
        self.assertEqual((erg[0], sorted(erg[1]), erg[2:]), ("mehrdeutig", [BB, BL], (None, None)))


class TestLaengsterTitelOhneMarkierung(unittest.TestCase):
    def test_req_spf_18_ohne_markierung_wie_d_strich(self):
        """[REQ-SPF-18] (6) Ohne Markierung aendert die Verdraengung nichts: jeder Eintrag aus chat_referenz.json
        und die Faelle mit einem Titel ganz in einem laengeren ergeben mit im_freitext False den Wert nach D'."""
        import json
        import os
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat_referenz.json"), encoding="utf-8") as f:
            ref = json.load(f)
        eintraege = [{"spiel_id": rag.spiel_slug(n), "name": n, "aliase": a, "im_freitext": False} for n, a in ref["spiele"]]
        wb = wb_aus(eintraege)
        # Die Referenz enthaelt keine Nachricht mit geschachteltem Titel; diese Faelle stehen deshalb hier,
        # Sollwerte nachgerechnet mit rag.py von 1e3a5c0 (D') und dem Katalog der Referenz.
        geschachtelt = [
            (("Wer beginnt bei 7 Wonders Duel?",), ["frage", None, 0, None]),
            (("Spiel: 7 Wonders", "Ok, ab jetzt 7 Wonders.", "Wer beginnt bei 7 Wonders Duel?"), ["frage", "7 Wonders", 2, None]),
            (("Wie viel Geld gibt es bei Brass: Lancashire?",), ["frage", None, 0, None]),
            (("Brass: Lancashire",), ["frage", None, 0, None]),
            (("Spiel: Brass: Birmingham", "Ok, ab jetzt Brass: Birmingham.", "Brass: Lancashire"),
             ["frage", "Brass: Birmingham", 2, None]),
            (("Wie geht Everdell: Pearlbrook?",), ["frage", None, 0, None]),
            (("Spiel: Everdell", "Ok, ab jetzt Everdell.", "Wie geht Everdell: Pearlbrook?"), ["frage", "Everdell", 2, None])]
        for verlauf, soll in geschachtelt:
            with self.subTest(verlauf=verlauf):
                self.assertEqual(json_wert(rag.spiel_im_chat(chat(*verlauf), wb)), soll)
        falsch, verglichen = [], 0
        for verlauf, soll in ref["einzeln"]:
            verglichen += 1
            ist = json_wert(rag.spiel_im_chat(chat(*verlauf), wb))
            if ist != soll:
                falsch.append((verlauf, soll, ist))
        for c in ref["chats"]:
            for i, soll in c["ergebnisse"]:
                verglichen += 1
                ist = json_wert(rag.spiel_im_chat(chat(*c["chat"][:i + 1]), wb))
                if ist != soll:
                    falsch.append((c["chat"][:i + 1], soll, ist))
        print(f"\n  REQ-SPF-18 (6): {verglichen} Eintraege verglichen, {len(falsch)} abweichend")
        self.assertGreater(verglichen, 3000)
        self.assertEqual(falsch[:3], [])


class TestGemeinsameSchreibweise(unittest.TestCase):
    """E6 (REQ-SPF-4, -7, -10, A27, A28): Schreibweise eines markierten und eines nicht markierten Spiels."""

    def wb(self, alias_l=("Brass",)):
        return wb_e5([(BB, ["Brass"]), (BL, list(alias_l)), ("Food Chain Magnate", ["FCM"])],
                     [BB, "Food Chain Magnate"])

    def test_req_spf_4_gemeinsame_schreibweise_zaehlt_mit(self):
        """[REQ-SPF-4] Gehoert "Brass" auch dem nicht markierten Lancashire, zaehlt Lancashire mit (mehrdeutig);
        eine Schreibweise, die nur Lancashire gehoert, nennt nichts."""
        erg = wahl_in(self.wb(), "Wie viel Geld gibt es bei Brass?")
        self.assertEqual((erg[0], sorted(erg[1])), ("mehrdeutig", [BB, BL]))
        wb = self.wb(alias_l=("Lanca",))
        self.assertEqual(wahl_in(wb, "Wie viel Geld gibt es bei Lanca?"), ("frage", None, 0, None))
        self.assertEqual(wahl_in(wb, "Wie viel Geld gibt es bei Brass?"), ("frage", BB, 0, None))

    @unittest.skip("devloop: REQ-SPF-7 E6 gemeinsame Schreibweise -> Rueckfrage; Tippfehler Bras keine Nennung (E7)")
    def test_req_spf_7_e6_gemeinsamer_alias(self):
        """[REQ-SPF-7] E6: "Brass" (Birmingham markiert, Lancashire nicht, beide Alias "Brass") -> mehrdeutig, auch
        im laufenden Chat (kein Wechsel, das alte Spiel bleibt); "Brass Birmingham" bleibt eindeutig (A28); ohne
        gemeinsamen Alias -> Birmingham; die Antwort auf die Rueckfrage beantwortet die Frage (D' (d)). Der
        Tippfehler "Bras" ist keine Nennung (E7): neuer Chat ohne Wahl, im FCM-Chat FCM -- mit und ohne
        gemeinsamen Alias."""
        wb = self.wb()
        q = "Wie viel Geld gibt es bei Brass?"
        erg = wahl_in(wb, q)
        self.assertEqual((erg[0], sorted(erg[1]), erg[2:]), ("mehrdeutig", [BB, BL], (None, None)))
        erg = wahl_in(wb, "Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.", q)
        self.assertEqual((erg[0], sorted(erg[1])), ("mehrdeutig", [BB, BL]))
        bras = "Wie viel Geld gibt es bei Bras?"
        for w in (wb, self.wb(alias_l=())):
            with self.subTest(bras=sorted(w)):
                self.assertEqual(wahl_in(w, bras), ("frage", None, 0, None))
                self.assertEqual(wahl_in(w, "Spiel: Food Chain Magnate", "Ok, ab jetzt Food Chain Magnate.", bras),
                                 ("frage", "Food Chain Magnate", 2, None))
        rm = r_mehrdeutig([BB, BL])
        self.assertEqual(wahl_in(wb, q, rm, "Brass: Lancashire"), ("frage", BL, 0, None))
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Magnate", "Ok.", q, rm, "Und die Kette?"),
                         ("frage", "Food Chain Magnate", 4, None))
        self.assertEqual(wahl_in(wb, "Wie viel Geld gibt es bei Brass Birmingham?"), ("frage", BB, 0, None))
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Magnate", "Ok.", "Wie viel Geld gibt es bei Brass Birmingham?"),
                         ("frage", BB, 2, None))
        self.assertEqual(wahl_in(self.wb(alias_l=()), q), ("frage", BB, 0, None))

    @unittest.skip("devloop: REQ-SPF-10 Tippfehler Bras ist keine Namensnachricht (E7)")
    def test_req_spf_10_tippfehler_keine_namensnachricht(self):
        """[REQ-SPF-10] Namensnachricht nur exakt (E7): "Bras" allein als erste Nachricht (nur Birmingham markiert,
        ohne Lancashire) ist wie nach D' eine Frage ohne Wahl; im FCM-Chat eine Frage in FCM. Gegenprobe: "Brass"
        ist die Namensnachricht."""
        wb = wb_e5([(BB, ["Brass"]), ("Food Chain Magnate", ["FCM"])], [BB, "Food Chain Magnate"])
        self.assertEqual(wahl_in(wb, "Bras"), ("frage", None, 0, None))
        self.assertEqual(wahl_in(wb, "Spiel: Food Chain Magnate", "Ok.", "Bras"), ("frage", "Food Chain Magnate", 2, None))
        self.assertEqual(wahl_in(wb, "Brass"), ("gewechselt", BB, None, None))

    def test_req_spf_10_e6_namensnachricht_mehrdeutig(self):
        """[REQ-SPF-10] E6: "Brass" ergibt dasselbe wie "Spiel: Brass" in diesem Index (mehrdeutig); danach
        "Brass: Lancashire" -> nur Bestaetigung (die Namensnachricht war keine Frage)."""
        wb = self.wb()
        self.assertEqual(wahl_in(wb, "Brass"), wahl_in(wb, "Spiel: Brass"))
        erg = wahl_in(wb, "Brass")
        self.assertEqual((erg[0], sorted(erg[1])), ("mehrdeutig", [BB, BL]))
        self.assertEqual(wahl_in(wb, "Brass", r_mehrdeutig([BB, BL]), "Brass: Lancashire"), ("gewechselt", BL, None, None))
        self.assertEqual(wahl_in(wb, "Brass bitte", r_mehrdeutig([BB, BL]), "Brass: Lancashire"),
                         ("gewechselt", BL, None, None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
