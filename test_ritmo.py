import math
import unittest

from adon_luz.cor import AZUL_ESCURO, RGB, distancia_matiz
from adon_luz.oklab import votar
from adon_luz.ritmo import CINEMA, SERIE, SHOW, Ambiente, misturar, posicao_de

VERMELHO = votar([RGB(220, 30, 30)] * 50)
AZUL = votar([RGB(30, 60, 220)] * 50)
VERDE = votar([RGB(40, 190, 60)] * 50)
LARANJA = votar([RGB(225, 70, 25)] * 50)
PRETO = "preto"


def simular(ritmo, cenas, amostra=0.2, decidir=0.25):
    """cenas: [(segundos, placar ou PRETO)]. Devolve [(t, pacote)] de cada envio."""
    amb = Ambiente()
    envios = []
    t = 0.0
    ultima_decisao = -math.inf
    for duracao, placar in cenas:
        fim = t + duracao
        while t < fim - 1e-9:
            if placar is PRETO:
                amb.votar(t, True, None, None)
            else:
                amb.votar(t, False, placar, placar)
            if t - ultima_decisao >= decidir - 1e-9:
                ultima_decisao = t
                pacote = amb.decidir(t, ritmo)
                if pacote:
                    envios.append((t, pacote))
            t = round(t + amostra, 6)
    return envios


def tom(placar):
    return simular(SHOW, [(0.2, placar)])[0][1].sala.h


class Presets(unittest.TestCase):
    def test_valores_pedidos(self):
        self.assertEqual((CINEMA.janela, CINEMA.intervalo, CINEMA.histerese, CINEMA.fade), (8, 10, 28, 3.5))
        self.assertEqual((SERIE.janela, SERIE.intervalo, SERIE.histerese, SERIE.fade), (4, 5, 20, 2))
        self.assertEqual((SHOW.janela, SHOW.intervalo, SHOW.histerese, SHOW.fade), (1, 1.5, 12, 0.6))
        self.assertEqual((CINEMA.saturacao, SERIE.saturacao, SHOW.saturacao), (0.75, 0.85, 1.0))

    def test_manual_vai_do_cinema_ao_show_em_escala_log(self):
        self.assertAlmostEqual(misturar(0).intervalo, CINEMA.intervalo)
        self.assertAlmostEqual(misturar(1).fade, SHOW.fade)
        self.assertAlmostEqual(misturar(0.5).intervalo, math.sqrt(10 * 1.5))
        self.assertAlmostEqual(misturar(0.5).histerese, 20)

    def test_serie_cai_no_meio_do_controle(self):
        self.assertAlmostEqual(posicao_de(CINEMA), 0)
        self.assertAlmostEqual(posicao_de(SHOW), 1)
        self.assertTrue(0.3 < posicao_de(SERIE) < 0.45)


class Ambiente_(unittest.TestCase):
    def test_cinema_nao_pisca_com_cortes_rapidos(self):
        cortes = [(1.6, VERMELHO if i % 2 == 0 else AZUL) for i in range(25)]
        envios = simular(CINEMA, [(10, VERMELHO)] + cortes)
        self.assertEqual(len(envios), 1)

    def test_cinema_troca_quando_a_cena_muda_de_verdade(self):
        envios = simular(CINEMA, [(20, VERMELHO), (20, AZUL)])
        self.assertEqual(len(envios), 2)
        t, pacote = envios[1]
        self.assertLess(distancia_matiz(pacote.sala.h, tom(AZUL)), 5)
        self.assertGreaterEqual(t - 20, CINEMA.janela * 0.6 - 0.3)
        self.assertLessEqual(t - 20, CINEMA.janela)

    def test_show_reage_rapido(self):
        envios = simular(SHOW, [(5, VERMELHO), (5, AZUL)])
        self.assertEqual(len(envios), 2)
        self.assertLessEqual(envios[1][0] - 5, 1.0)

    def test_respeita_o_intervalo_minimo(self):
        cenas = [(3, [VERMELHO, AZUL, VERDE][i % 3]) for i in range(12)]
        envios = simular(SERIE, cenas)
        for (a, _), (b, _) in zip(envios, envios[1:]):
            self.assertGreaterEqual(b - a, SERIE.intervalo - 1e-6)

    def test_histerese_segura_tom_parecido(self):
        self.assertLess(distancia_matiz(tom(VERMELHO), tom(LARANJA)), CINEMA.histerese)
        envios = simular(CINEMA, [(15, VERMELHO), (20, LARANJA)])
        self.assertEqual(len(envios), 1)

    def test_preto_curto_nao_vira_azul_no_cinema(self):
        envios = simular(CINEMA, [(12, VERMELHO), (1, PRETO), (12, VERMELHO)])
        self.assertEqual(len(envios), 1)

    def test_preto_longo_vira_azul_escuro(self):
        envios = simular(CINEMA, [(12, VERMELHO), (12, PRETO)])
        self.assertEqual(envios[-1][1].sala, AZUL_ESCURO)

    def test_saturacao_do_preset(self):
        cinema = simular(CINEMA, [(1, VERMELHO)])[0][1].sala
        show = simular(SHOW, [(1, VERMELHO)])[0][1].sala
        self.assertAlmostEqual(cinema.s / show.s, 0.75, places=2)

    def test_trocar_preset_vale_na_hora(self):
        amb = Ambiente()
        for i in range(10):
            amb.votar(i * 0.2, False, VERMELHO, VERMELHO)
        self.assertIsNotNone(amb.decidir(2.0, CINEMA))
        self.assertIsNone(amb.decidir(2.25, CINEMA))
        pacote = amb.decidir(2.5, SHOW)
        self.assertIsNotNone(pacote)
        self.assertAlmostEqual(pacote.sala.s, min(1.0, pacote.sala.s))


if __name__ == "__main__":
    unittest.main()
