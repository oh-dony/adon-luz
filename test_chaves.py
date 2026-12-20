"""A lâmpada recusa a chave salva: o programa busca a nova e só salva a que funcionou."""

import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from adon_luz.chaves import Renovador
from adon_luz.tuya import Conta, Tuya

ENV = "# minhas chaves\nTUYA_ACCESS_ID=id\nTUYA_LOCAL_SALA=velha\nTUYA_LOCAL_ABAJUR=boa\n"


class Chaves(unittest.TestCase):
    def setUp(self):
        self.aceita = {"S": "nova", "A": "boa"}
        self.ips = {"S": "1", "A": "2"}
        self.nuvem = {"S": "nova", "A": "boa"}
        self.perguntas = []
        self.achados = {}
        teste = self

        class Lampada:
            def __init__(self, did, ip, chave, **_):
                self.did, self.certa = did, teste.ips[did] == ip and teste.aceita[did] == chave

            def set_socketTimeout(self, _): pass
            def close(self): pass
            def set_value(self, *_, **__): pass

            def status(self):
                if not self.certa:
                    return {"Error": "Check device key or version", "Err": "914"}
                return {"dps": {"20": True, "21": "colour", "24": "000003e803e8"}}

        falso = types.SimpleNamespace(BulbDevice=Lampada, deviceScan=lambda **_: self.achados)
        with mock.patch.dict(sys.modules, {"tinytuya": falso}):
            sys.modules.pop("adon_luz.local", None)
            self.local = importlib.import_module("adon_luz.local")
        for alvo in (
            mock.patch.object(self.local.time, "sleep", lambda _: None),
            mock.patch.object(Tuya, "chave_local", self.perguntar),
        ):
            alvo.start()
            self.addCleanup(alvo.stop)
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.env = Path(pasta.name) / ".env.local"
        self.env.write_text(ENV, encoding="utf-8")
        self.conta = Conta("us", "id", "s", "S", "A", "velha", "boa", "1", "2")
        self.renovador = Renovador(self.conta, self.env)

    def perguntar(self, did):
        self.perguntas.append(did)
        if isinstance(self.nuvem, Exception):
            raise self.nuvem
        return self.nuvem[did]

    def abrir(self):
        luz = self.local.LuzLocal(self.conta, None, self.renovador)
        self.addCleanup(luz.fechar)
        return luz

    def test_busca_e_salva_so_a_recusada(self):
        self.assertIsNone(self.abrir().problema)
        self.assertEqual(self.perguntas, ["S"])
        self.assertEqual(self.env.read_text(encoding="utf-8"), ENV.replace("velha", "nova"))

    def test_ip_e_chave_mudaram_juntos(self):
        # O caso real: os IPs andaram uma casa e a chave da sala venceu.
        self.ips = {"S": "2", "A": "3"}
        self.achados = {"2": {"gwId": "S"}, "3": {"gwId": "A"}}
        self.assertIsNone(self.abrir().problema)
        self.assertIn("TUYA_LOCAL_SALA=nova", self.env.read_text(encoding="utf-8"))

    def test_chave_que_nao_funciona_nao_e_salva(self):
        self.nuvem["S"] = "outra"
        self.assertEqual(self.abrir().problema, "sem resposta: sala")
        self.assertEqual(self.env.read_text(encoding="utf-8"), ENV)

    def test_nuvem_fora_nao_derruba_nem_insiste(self):
        self.nuvem = RuntimeError("fora do ar")
        for _ in range(3):
            self.assertEqual(self.abrir().problema, "sem resposta: sala")
        self.assertEqual(self.perguntas, ["S"])
        self.assertEqual(self.env.read_text(encoding="utf-8"), ENV)

    def test_chave_muda_com_o_programa_aberto(self):
        self.aceita["S"] = "velha"
        luz = self.abrir()
        self.aceita["S"] = "nova"
        luz._perder("sala", "teste")
        luz._completar()
        self.assertIsNone(luz.problema)
        self.assertIn("TUYA_LOCAL_SALA=nova", self.env.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
