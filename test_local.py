"""Lâmpadas simuladas: uma queda não pode parar a outra nem deixar a cor velha."""

import importlib
import sys
import time
import types
import unittest
from unittest import mock

from adon_luz.cor import HSV
from adon_luz.tuya import Conta

FORA = {"Error": "Network Error", "Err": "905"}


class Rede:
    def __init__(self):
        self.fora, self.apagadas = set(), set()
        self.abertas = {"S": 0, "A": 0}
        self.cores = {"S": [], "A": []}

    def lampada(self, did, ip, chave, **_):
        self.abertas[did] += 1
        return Lampada(self, did)


class Lampada:
    def __init__(self, rede, did):
        self.rede, self.did = rede, did

    def set_socketTimeout(self, _):
        pass

    def close(self):
        pass

    def status(self):
        if self.did in self.rede.fora:
            return dict(FORA)
        return {"dps": {"20": self.did not in self.rede.apagadas, "21": "colour", "24": "000003e803e8"}}

    def set_value(self, dp, valor, nowait=False):
        if self.did in self.rede.fora:
            return dict(FORA)
        if dp == 28:
            self.rede.cores[self.did].append(int(valor[1:5], 16))


def cor(h):
    return HSV(h, 1.0, 1.0)


class Quedas(unittest.TestCase):
    def setUp(self):
        self.rede = Rede()
        falso = types.SimpleNamespace(BulbDevice=self.rede.lampada, deviceScan=lambda **_: {})
        # Sem o tinytuya instalado o teste roda igual.
        with mock.patch.dict(sys.modules, {"tinytuya": falso}):
            sys.modules.pop("adon_luz.local", None)
            local = importlib.import_module("adon_luz.local")
        tempos = {"PASSO": 0.01, "RELER_BRILHO": 0.05, "RETENTAR": 0.1, "RETENTAR_JA": 0.02}
        for nome, valor in tempos.items():
            if hasattr(local, nome):
                p = mock.patch.object(local, nome, valor)
                p.start()
                self.addCleanup(p.stop)
        conta = Conta("us", "", "", "S", "A", "k", "k", "1", "2")
        self.luz = local.LuzLocal(conta)
        self.addCleanup(self.luz.fechar)
        self.luz.fade = 0.3

    def ate(self, condicao, limite=3.0):
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            if condicao():
                return
            time.sleep(0.005)
        self.fail("não aconteceu a tempo")

    def chegou(self, did, h):
        # O esmaecimento para a menos de 2° do alvo.
        return bool(self.rede.cores[did]) and abs(self.rede.cores[did][-1] - h) <= 2

    def derrubar_no_meio_da_troca(self):
        self.luz.definir(cor(0), cor(0))
        self.ate(lambda: self.chegou("S", 0) and self.chegou("A", 0))
        self.luz.definir(cor(120), cor(120))
        self.ate(lambda: self.rede.cores["A"][-1] > 0)
        self.rede.fora.add("A")

    def test_a_outra_continua_sem_reconectar(self):
        self.derrubar_no_meio_da_troca()
        self.ate(lambda: self.rede.abertas["A"] >= 3)
        self.luz.definir(cor(240), cor(240))
        self.ate(lambda: self.chegou("S", 240))
        self.assertEqual(self.rede.abertas["S"], 1)
        self.assertEqual(self.luz.problema, "sem resposta: abajur")

    def test_quem_volta_recebe_a_cor_de_agora(self):
        self.derrubar_no_meio_da_troca()
        self.ate(lambda: self.luz.problema is not None)
        self.luz.definir(cor(240), cor(240))
        self.rede.fora.clear()
        self.ate(lambda: self.chegou("A", 240))
        self.ate(lambda: self.luz.problema is None)

    def test_as_duas_caem_e_voltam(self):
        self.derrubar_no_meio_da_troca()
        self.rede.fora.add("S")
        self.ate(lambda: self.luz.problema == "sem resposta: sala, abajur")
        self.luz.definir(cor(60), cor(60))
        self.rede.fora.clear()
        self.ate(lambda: self.chegou("S", 60) and self.chegou("A", 60))

    def test_desligada_no_app_aparece(self):
        self.rede.apagadas.add("S")
        self.ate(lambda: self.luz.problema == "desligada no app: sala")
        self.rede.apagadas.clear()
        self.ate(lambda: self.luz.problema is None)


if __name__ == "__main__":
    unittest.main()
