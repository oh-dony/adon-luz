"""Prepara o quadro antes de escolher a cor: tira faixas pretas e legenda, e separa os lados.

A sala é a lâmpada do teto, em cima e à esquerda da TV. O abajur fica à direita.
"""

from __future__ import annotations

from dataclasses import dataclass

from adon_luz.cor import RGB

# Pixel de faixa preta: preto de vídeo fica perto de 16 por canal.
ESCURO_FAIXA = 60
FAIXA_MIN = 0.97
RECORTE_MAX = 0.3
LEGENDA = 0.15
LADO_ABAJUR = 2 / 3
# Média da diferença por pixel (r+g+b) entre quadros a 0,2 s. Medido no Big Buck Bunny:
# corte de verdade passa de 150, movimento rápido chega a uns 145.
CORTE_MIN = 140


@dataclass
class Quadro:
    pixels: list[RGB]
    largura: int
    altura: int

    def linha(self, y: int) -> list[RGB]:
        return self.pixels[y * self.largura : (y + 1) * self.largura]

    def coluna(self, x: int) -> list[RGB]:
        return self.pixels[x :: self.largura]

    def recorte(self, x0: int, x1: int, y0: int, y1: int) -> Quadro:
        pixels = [p for y in range(y0, y1) for p in self.linha(y)[x0:x1]]
        return Quadro(pixels, x1 - x0, y1 - y0)


def _faixa(px: list[RGB]) -> bool:
    escuros = sum(1 for p in px if p.r + p.g + p.b <= ESCURO_FAIXA)
    return escuros >= len(px) * FAIXA_MIN


def sem_faixas(q: Quadro) -> Quadro:
    max_y = int(q.altura * RECORTE_MAX)
    max_x = int(q.largura * RECORTE_MAX)
    y0 = 0
    while y0 < max_y and _faixa(q.linha(y0)):
        y0 += 1
    y1 = q.altura
    while q.altura - y1 < max_y and _faixa(q.linha(y1 - 1)):
        y1 -= 1
    x0 = 0
    while x0 < max_x and _faixa(q.coluna(x0)):
        x0 += 1
    x1 = q.largura
    while q.largura - x1 < max_x and _faixa(q.coluna(x1 - 1)):
        x1 -= 1
    return q.recorte(x0, x1, y0, y1)


def sem_legenda(q: Quadro) -> Quadro:
    corte = round(q.altura * LEGENDA)
    if corte < 1 or q.altura - corte < 2:
        return q
    return q.recorte(0, q.largura, 0, q.altura - corte)


def lados(q: Quadro) -> tuple[list[RGB], list[RGB]]:
    """Sala com a parte esquerda e de cima, abajur com o terço direito."""
    util = sem_legenda(sem_faixas(q))
    meio = round(util.largura * LADO_ABAJUR)
    sala = util.recorte(0, meio, 0, util.altura).pixels
    abajur = util.recorte(meio, util.largura, 0, util.altura).pixels
    return sala, abajur


def corte_de_cena(antes: list[RGB] | None, agora: list[RGB]) -> bool:
    if antes is None or len(antes) != len(agora) or not agora:
        return False
    soma = 0
    for a, b in zip(antes, agora):
        soma += abs(a.r - b.r) + abs(a.g - b.g) + abs(a.b - b.b)
    return soma / len(agora) >= CORTE_MIN
