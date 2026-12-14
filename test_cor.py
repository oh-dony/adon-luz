import unittest

from adon_luz import oklab
from adon_luz.cor import RGB, extrair_cores, mudou_cor, pacote_luz, pacote_preto, pode_enviar, quadro_preto, rgb_to_hsv


def pixels(cor: RGB, n: int) -> list[RGB]:
    return [cor] * n


class Pacote(unittest.TestCase):
    def test_sala_clara_abajur_escuro(self):
        pacote = pacote_luz(pixels(RGB(220, 20, 20), 70) + pixels(RGB(20, 40, 220), 30))
        self.assertIsNotNone(pacote)
        assert pacote is not None
        self.assertLess(pacote.sala.h, 15)
        self.assertGreater(pacote.abajur.h, 220)
        self.assertLess(pacote.abajur.h, 260)

    def test_cinza_nao_manda(self):
        self.assertIsNone(pacote_luz(pixels(RGB(140, 140, 140), 40)))

    def test_preto_de_video_vira_azul_escuro(self):
        self.assertTrue(quadro_preto(pixels(RGB(0, 0, 0), 20)))
        self.assertTrue(quadro_preto(pixels(RGB(16, 16, 16), 20)))
        self.assertFalse(quadro_preto(pixels(RGB(40, 40, 40), 20)))
        self.assertFalse(quadro_preto(pixels(RGB(220, 20, 20), 20)))
        escuro = pacote_preto()
        self.assertGreater(escuro.sala.h, 210)
        self.assertLess(escuro.sala.h, 250)
        self.assertEqual(escuro.sala.h, escuro.abajur.h)
        self.assertGreater(escuro.sala.s, 0.8)

    def test_azul_e_roxo_nao_viram_verde(self):
        pacote = pacote_luz(pixels(RGB(140, 40, 220), 70) + pixels(RGB(20, 40, 220), 30))
        self.assertIsNotNone(pacote)
        assert pacote is not None
        for tom in (pacote.sala.h, pacote.abajur.h):
            self.assertGreater(tom, 200)
            self.assertLess(tom, 330)

    def test_uma_cor_so_nas_duas_lampadas(self):
        pacote = pacote_luz(pixels(RGB(220, 20, 20), 40))
        self.assertIsNotNone(pacote)
        assert pacote is not None
        self.assertLess(pacote.sala.h, 15)
        self.assertLess(pacote.abajur.h, 15)

    def test_azul_vivo_ganha_de_area_lavada(self):
        cores = extrair_cores(pixels(RGB(230, 165, 165), 20) + pixels(RGB(20, 40, 220), 3))
        self.assertIsNotNone(cores)
        assert cores is not None
        self.assertGreater(rgb_to_hsv(cores[0]).h, 220)

    def test_nao_reenvia_tom_igual(self):
        agora = pacote_luz(pixels(RGB(220, 20, 20), 40))
        assert agora is not None
        agora.sala.h = 10
        agora.abajur.h = 200
        self.assertTrue(mudou_cor(None, agora))
        self.assertFalse(mudou_cor((14, 206), agora))
        agora.sala.h = 80
        self.assertTrue(mudou_cor((10, 200), agora))

    def test_oklab_nao_deixa_o_ceu_engolir_a_grama(self):
        pacote = oklab.pacote_luz(pixels(RGB(70, 150, 40), 50) + pixels(RGB(90, 180, 235), 50))
        self.assertIsNotNone(pacote)
        assert pacote is not None
        tons = sorted((pacote.sala.h, pacote.abajur.h))
        self.assertLess(tons[0], 140)
        self.assertGreater(tons[1], 180)

    def test_oklab_preto_e_cinza_nao_mandam(self):
        self.assertIsNone(oklab.pacote_luz(pixels(RGB(140, 140, 140), 40)))
        self.assertIsNone(oklab.pacote_luz(pixels(RGB(16, 16, 16), 40)))

    def test_chamada_presa_nao_trava_para_sempre(self):
        self.assertFalse(pode_enviar(1.0, 2.0))
        self.assertTrue(pode_enviar(1.0, 5.0))
        self.assertFalse(pode_enviar(None, 5.0, 9.0))


if __name__ == "__main__":
    unittest.main()
