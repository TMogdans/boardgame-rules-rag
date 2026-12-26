#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kontextfenster der Pipe (Valve NUM_CTX): lange Chats duerfen die Antwort nicht abschneiden.

    python test_kontextfenster.py
"""
import json
import os
import sys
import unittest

import httpx

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testumgebung  # noqa: F401,E402
import openwebui_pipe as op  # noqa: E402
from test_openwebui_pipe import sammle  # noqa: E402
from test_mitschrift import MitschriftBasis  # noqa: E402

Q = "Wie verdiene ich Geld in Food Chain Magnate?"


def ollama(text, grund="stop"):
    return httpx.Response(200, text=json.dumps({"message": {"content": text}, "done": False}) + "\n" + json.dumps(
        {"message": {"content": ""}, "done": True, "done_reason": grund, "prompt_eval_count": 4038, "eval_count": 57},
        separators=(",", ":")) + "\n")


def gespraech(n, laenge=400):
    """n Wortwechsel mit erkennbarer Nummer, danach die eigentliche Frage."""
    m = [{"role": r, "content": f"{r[0]}{i} " + "x" * laenge} for i in range(n) for r in ("user", "assistant")]
    return m + [{"role": "user", "content": Q}]


class TestKontextfenster(MitschriftBasis):
    def stelle(self, messages, **rf):
        body = {"messages": messages, **({"regelfrage": rf} if rf else {})}
        return "".join(sammle(self.pipe.pipe(body)))

    def verlauf_beim_modell(self):
        return self.llm_bekam[-1]["messages"][1:-1]

    def test_ab_werk_unveraendert(self):
        self.assertEqual(op.Pipe.Valves().NUM_CTX, 0)
        self.stelle(gespraech(60))
        self.assertNotIn("options", self.llm_bekam[-1])
        self.assertEqual(len(self.verlauf_beim_modell()), 120)

    def test_num_ctx_geht_an_ollama_auch_fuer_titel(self):
        self.pipe.valves.NUM_CTX = 16384
        self.stelle(gespraech(1))
        sammle(self.pipe.pipe({"messages": [{"role": "user", "content": "Titel?"}]}, "title_generation"))
        self.assertEqual([p["options"] for p in self.llm_bekam], [{"num_ctx": 16384}] * 2)   # sonst laedt Ollama neu

    def test_ein_chat_wie_am_26_12_passt_ganz(self):
        self.pipe.valves.NUM_CTX = 16384
        self.stelle(gespraech(25))
        self.assertEqual(len(self.verlauf_beim_modell()), 50)

    def test_zu_langer_chat_verliert_die_aeltesten_wortwechsel_und_laesst_platz(self):
        self.pipe.valves.NUM_CTX = 4096
        self.stelle(gespraech(60))
        v, alle = self.verlauf_beim_modell(), self.llm_bekam[-1]["messages"]
        self.assertTrue(0 < len(v) < 120)
        self.assertEqual((v[0]["role"], v[-1]["content"][:4]), ("user", "a59 "))
        self.assertEqual([m["content"] for m in v], [m["content"] for m in gespraech(60)[120 - len(v):-1]])
        self.assertLessEqual(sum(len(m["content"]) for m in alle), (4096 - 2048) * 2.5)
        self.assertGreater(sum(len(m["content"]) for m in alle), (4096 - 2048) * 2.5 - 900)   # nicht unnoetig viel
        self.assertEqual(alle[0]["role"], "system")
        self.assertTrue(alle[-1]["content"].endswith(f"Frage: {Q}"))

    def test_quellen_groesser_als_das_fenster_dann_ganz_ohne_verlauf(self):
        self.assertEqual(op.kuerze_verlauf(gespraech(3)[:-1], [{"content": "y" * 20000}], 4096), [])

    def test_abgeschnittene_antwort_traegt_hinweis_vor_der_fusszeile(self):
        self.llm_antwort = lambda req: ollama("1. **Material", "length")
        text = self.stelle(gespraech(0))
        self.assertTrue(text.startswith("1. **Material" + op.ABGESCHNITTEN + "\n\n---\n*Quelle: Food Chain Magnate"), text)
        z, = self.zeilen()
        self.assertEqual((z["antwort"], z["token"]), ("1. **Material", {"grund": "length", "ein": 4038, "aus": 57}))

    def test_vollstaendige_antwort_und_sprache_ohne_hinweis(self):
        self.llm_antwort = lambda req: ollama("Fertig.")
        self.assertNotIn("unvollständig", self.stelle(gespraech(0)))
        self.llm_antwort = lambda req: ollama("Halb", "length")
        self.assertEqual(self.stelle(gespraech(0), spiel="FCM", sprache=True), "Halb")

    def test_hinweis_geht_nicht_in_den_verlauf(self):
        self.llm_antwort = lambda req: ollama("1. **Material", "length")
        erste = self.stelle(gespraech(0))
        self.stelle([{"role": "user", "content": Q}, {"role": "assistant", "content": erste}, {"role": "user", "content": "weiter?"}])
        self.assertEqual(self.verlauf_beim_modell()[-1]["content"], "1. **Material")


if __name__ == "__main__":
    unittest.main()
