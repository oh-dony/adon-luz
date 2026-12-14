import unittest

from adon_luz.cor import RGB
from adon_luz.oklab import pacote_lados
from adon_luz.quadro import Quadro, corte_de_cena, lados, sem_faixas

PRETO = RGB(16, 16, 16)
VERMELHO = RGB(220, 30, 30)
AZUL = RGB(30, 60, 230)
AMARELO = RGB(240, 220, 40)


def montar(largura: int, altura: int, cor) -> Quadro:
    return Quadro([cor(x, y) for y in range(altura) for x in range(largura)], largura, altura)


class Recorte(unittest.TestCase):
    def test_tira_faixas_de_filme_largo(self):
        q = montar(96, 54, lambda x, y: PRETO if y < 7 or y >= 47 else VERMELHO)
        util = sem_faixas(q)
        self.assertEqual(util.altura, 40)
        self.assertEqual(util.largura, 96)
        self.assertTrue(all(p == VERMELHO for p in util.pixels))

    def test_cena_escura_nao_some(self):
        q = montar(96, 54, lambda x, y: PRETO)
        self.assertGreaterEqual(sem_faixas(q).altura, 54 - 2 * 16)


class Lados(unittest.TestCase):
    def test_sala_esquerda_abajur_direita(self):
        q = montar(96, 54, lambda x, y: VERMELHO if x < 64 else AZUL)
        pacote = pacote_lados(*lados(q))
        assert pacote is not None
        self.assertLess(min(pacote.sala.h, 360 - pacote.sala.h), 20)
        self.assertGreater(pacote.abajur.h, 200)
        self.assertLess(pacote.abajur.h, 260)

    def test_legenda_amarela_nao_pinta(self):
        q = montar(96, 54, lambda x, y: AMARELO if y >= 47 and 20 < x < 76 else AZUL)
        pacote = pacote_lados(*lados(q))
        assert pacote is not None
        for tom in (pacote.sala.h, pacote.abajur.h):
            self.assertGreater(tom, 200)

    def test_lado_sem_cor_copia_o_outro(self):
        q = montar(96, 54, lambda x, y: VERMELHO if x < 64 else RGB(120, 120, 120))
        pacote = pacote_lados(*lados(q))
        assert pacote is not None
        self.assertAlmostEqual(pacote.sala.h, pacote.abajur.h)


class Corte(unittest.TestCase):
    def test_troca_de_cena_e_corte(self):
        a = montar(96, 54, lambda x, y: VERMELHO).pixels
        b = montar(96, 54, lambda x, y: AZUL).pixels
        self.assertTrue(corte_de_cena(a, b))

    def test_mesma_cena_nao_e_corte(self):
        a = montar(96, 54, lambda x, y: VERMELHO).pixels
        b = montar(96, 54, lambda x, y: RGB(210, 40, 35)).pixels
        self.assertFalse(corte_de_cena(a, b))
        self.assertFalse(corte_de_cena(None, b))


if __name__ == "__main__":
    unittest.main()
