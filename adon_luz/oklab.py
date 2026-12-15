"""Mesma escolha de cores do cor.py, mas no espaço Oklab.

Em Oklab a distância entre tons segue o olho: as 24 faixas têm o mesmo tamanho
visual, e o verde não engole metade do círculo. A saída continua sendo o tom
que a lâmpada entende.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from adon_luz.cor import (
    FAIXAS,
    FATIA_MIN_DESTAQUE,
    HSV,
    RGB,
    SATURACAO_SAIDA,
    VALOR_SAIDA,
    PacoteLuz,
    _para_lampada,
    hsv_to_rgb,
    rgb_to_hsv,
)

# Perto dos cortes do cor.py (s < 0.25, v < 0.18). Acima de 0.03 o azul-petróleo
# escuro de filme vira cinza e um punhado de pixels decide a cor.
CROMA_MIN = 0.03
CLARO_MIN = 0.2


@dataclass
class Lab:
    L: float
    a: float
    b: float


def _linear(c: int) -> float:
    x = c / 255
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def _gama(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055


def rgb_to_oklab(cor: RGB) -> Lab:
    r, g, b = _linear(cor.r), _linear(cor.g), _linear(cor.b)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = l ** (1 / 3), m ** (1 / 3), s ** (1 / 3)
    return Lab(
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )


def oklab_to_rgb(cor: Lab) -> RGB:
    l = (cor.L + 0.3963377774 * cor.a + 0.2158037573 * cor.b) ** 3
    m = (cor.L - 0.1055613458 * cor.a - 0.0638541728 * cor.b) ** 3
    s = (cor.L - 0.0894841775 * cor.a - 1.2914855480 * cor.b) ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return RGB(round(_gama(r) * 255), round(_gama(g) * 255), round(_gama(b) * 255))


@dataclass
class Faixa:
    peso: float = 0
    pixels: int = 0
    a: float = 0
    b: float = 0


Placar = list[Faixa]


def _cor_da_faixa(faixa: Faixa) -> RGB:
    # Média de a/b em Oklab: o tom que sai é o que o olho vê na mistura.
    croma = math.hypot(faixa.a, faixa.b) / faixa.peso
    tom = Lab(0.7, faixa.a / faixa.peso, faixa.b / faixa.peso)
    if croma > 0:
        escala = 0.12 / croma
        tom = Lab(0.7, tom.a * escala, tom.b * escala)
    hsv = rgb_to_hsv(oklab_to_rgb(tom))
    return hsv_to_rgb(HSV(hsv.h, max(hsv.s, SATURACAO_SAIDA), VALOR_SAIDA))


def votar(pixels: list[RGB]) -> Placar | None:
    """Cada pixel colorido vota na faixa do seu tom, com peso croma². Sem cor, None."""
    faixas = [Faixa() for _ in range(FAIXAS)]
    coloridos = 0
    for rgb in pixels:
        lab = rgb_to_oklab(rgb)
        croma = math.hypot(lab.a, lab.b)
        if croma < CROMA_MIN or lab.L < CLARO_MIN:
            continue
        angulo = math.degrees(math.atan2(lab.b, lab.a)) % 360
        faixa = faixas[int(angulo / (360 / FAIXAS)) % FAIXAS]
        w = croma * croma
        faixa.peso += w
        faixa.pixels += 1
        faixa.a += lab.a * w
        faixa.b += lab.b * w
        coloridos += 1
    return faixas if coloridos else None


def somar(placares: list[Placar]) -> Placar:
    total = [Faixa() for _ in range(FAIXAS)]
    for placar in placares:
        for soma, faixa in zip(total, placar):
            soma.peso += faixa.peso
            soma.pixels += faixa.pixels
            soma.a += faixa.a
            soma.b += faixa.b
    return total


def lider(placar: Placar) -> int:
    return max(range(FAIXAS), key=lambda i: placar[i].peso)


def cor_da_faixa(placar: Placar, indice: int) -> HSV:
    return _para_lampada(_cor_da_faixa(placar[indice]))


def extrair_cores(pixels: list[RGB]) -> tuple[RGB, RGB] | None:
    faixas = votar(pixels)
    if faixas is None:
        return None
    coloridos = sum(f.pixels for f in faixas)

    ordenadas = sorted((f for f in faixas if f.pixels), key=lambda f: f.peso, reverse=True)
    principal = _cor_da_faixa(ordenadas[0])
    for faixa in ordenadas[1:]:
        if faixa.pixels / coloridos < FATIA_MIN_DESTAQUE:
            break
        return principal, _cor_da_faixa(faixa)
    return principal, principal


def pacote_lados(sala: list[RGB], abajur: list[RGB]) -> PacoteLuz | None:
    """Cada lâmpada com a cor principal do seu lado. Lado sem cor copia o outro."""
    cor_sala = extrair_cores(sala)
    cor_abajur = extrair_cores(abajur)
    if cor_sala is None and cor_abajur is None:
        return None
    a = (cor_sala or cor_abajur)[0]
    b = (cor_abajur or cor_sala)[0]
    return PacoteLuz(_para_lampada(a), _para_lampada(b))


def pacote_luz(pixels: list[RGB]) -> PacoteLuz | None:
    cores = extrair_cores(pixels)
    if cores is None:
        return None
    sala, abajur = cores
    if rgb_to_oklab(sala).L < rgb_to_oklab(abajur).L:
        sala, abajur = abajur, sala
    return PacoteLuz(_para_lampada(sala), _para_lampada(abajur))
