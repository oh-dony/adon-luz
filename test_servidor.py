import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from adon_luz import servidor
from adon_luz.ajustes import Estado
from adon_luz.cor import HSV

PORTA = 18787


class Servidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = Path(tempfile.mkdtemp())
        cls.estado = Estado(cls.pasta)
        cls.estado.cores = (HSV(0, 1, 1), HSV(240, 1, 1))
        cls.estado.brilhos = {"sala": 1.0, "abajur": 0.5}
        cls.pins = []
        cls.estado.ao_parear.append(cls.pins.append)
        cls.http = servidor.criar(cls.estado, PORTA)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.token = cls.parear()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()

    @classmethod
    def pedir(cls, caminho, corpo=None, token=None):
        dados = json.dumps(corpo).encode() if corpo is not None else None
        pedido = urllib.request.Request(f"http://127.0.0.1:{PORTA}{caminho}", data=dados)
        if token:
            pedido.add_header("X-Token", token)
        try:
            with urllib.request.urlopen(pedido, timeout=3) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    @classmethod
    def parear(cls):
        cls.pedir("/parear", {})
        _, corpo = cls.pedir("/parear", {"pin": cls.pins[-1]})
        return json.loads(corpo)["token"]

    def test_pagina_abre_sem_token(self):
        codigo, corpo = self.pedir("/")
        self.assertEqual(codigo, 200)
        self.assertIn(b"Adon Luz", corpo)

    def test_sem_token_nao_mexe(self):
        self.assertEqual(self.pedir("/estado")[0], 401)
        self.assertEqual(self.pedir("/preset", {"preset": "show"})[0], 401)
        self.assertEqual(self.pedir("/estado", token="inventado")[0], 401)

    def test_pin_errado_nao_pareia(self):
        self.pedir("/parear", {})
        certo = self.pins[-1]
        errado = "0000" if certo != "0000" else "1111"
        self.assertEqual(self.pedir("/parear", {"pin": errado})[0], 403)
        self.assertEqual(self.pedir("/parear", {"pin": certo})[0], 200)
        self.assertEqual(self.pedir("/parear", {"pin": certo})[0], 403)

    def test_estado_mostra_cores_brilho_e_ritmo(self):
        codigo, corpo = self.pedir("/estado", token=self.token)
        e = json.loads(corpo)
        self.assertEqual(codigo, 200)
        self.assertEqual((e["sala"], e["abajur"]), ("#ff0000", "#0000ff"))
        self.assertEqual(e["brilho"], {"sala": 100, "abajur": 50})
        self.assertIn("intervalo", e["ritmo"])

    def test_preset_e_velocidade_ficam_salvos(self):
        e = json.loads(self.pedir("/preset", {"preset": "show"}, self.token)[1])
        self.assertEqual(e["ritmo"]["nome"], "Show/Vídeo")
        self.assertEqual(Estado(self.pasta).preset, "show")
        e = json.loads(self.pedir("/velocidade", {"posicao": 0.5}, self.token)[1])
        self.assertEqual(e["preset"], "manual")
        self.assertEqual(Estado(self.pasta).ritmo.nome, "Manual 50%")
        self.assertEqual(self.pedir("/preset", {"preset": "nada"}, self.token)[0], 400)

    def test_token_continua_valendo_depois_de_reabrir(self):
        self.assertTrue(Estado(self.pasta).token_valido(self.token))
        self.assertNotIn(self.token, (self.pasta / "ajustes.json").read_text())

    def test_pausar(self):
        self.assertTrue(json.loads(self.pedir("/pausar", {"pausado": True}, self.token)[1])["pausado"])
        self.assertFalse(json.loads(self.pedir("/pausar", {"pausado": False}, self.token)[1])["pausado"])

    def test_fora_da_rede_local(self):
        self.assertFalse(servidor._da_rede_local("8.8.8.8"))
        self.assertTrue(servidor._da_rede_local("192.168.0.20"))


if __name__ == "__main__":
    unittest.main()
