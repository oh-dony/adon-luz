"""Cores da tela para as duas lâmpadas.

As duas cores saem da imagem. Se a tela tem um tom só, as duas lâmpadas ficam nele.
O brilho das duas vai sempre no máximo. Não inventa a cor oposta.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

FAIXAS = 24
FATIA_MIN_DESTAQUE = 0.03
SATURACAO_SAIDA = 0.88
VALOR_SAIDA = 0.95
BRILHO_SALA = 1.0
BRILHO_ABAJUR = 1.0
SATURACAO_MIN = 0.88
MUDANCA_MIN = 12
ESPERA_MAX = 4.0
PACOTE_INTERVALO = 0.2
# Preto de vídeo fica em torno de 16 por canal, não no zero.
LIMIAR_PRETO = 54


@dataclass
class RGB:
    r: int
    g: int
    b: int


@dataclass
class HSV:
    h: float
    s: float
    v: float


@dataclass
class PacoteLuz:
    sala: HSV
    abajur: HSV


# Azul escuro, lâmpada acesa. Desligar atrasava a volta da cor.
AZUL_ESCURO = HSV(230, 1.0, 0.2)


def rgb_to_hsv(cor: RGB) -> HSV:
    rr, gg, bb = cor.r / 255, cor.g / 255, cor.b / 255
    maior = max(rr, gg, bb)
    menor = min(rr, gg, bb)
    d = maior - menor
    h = 0.0
    if d != 0:
        if maior == rr:
            h = ((gg - bb) / d) % 6
        elif maior == gg:
            h = (bb - rr) / d + 2
        else:
            h = (rr - gg) / d + 4
        h *= 60
        if h < 0:
            h += 360
    s = 0 if maior == 0 else d / maior
    return HSV(h, s, maior)


def hsv_to_rgb(cor: HSV) -> RGB:
    c = cor.v * cor.s
    hh = ((cor.h % 360) + 360) % 360 / 60
    x = c * (1 - abs((hh % 2) - 1))
    if hh < 1:
        r, g, b = c, x, 0
    elif hh < 2:
        r, g, b = x, c, 0
    elif hh < 3:
        r, g, b = 0, c, x
    elif hh < 4:
        r, g, b = 0, x, c
    elif hh < 5:
        r, g, b = x, 0, c
    else:
        r, g, b = c, 0, x
    m = cor.v - c
    return RGB(round((r + m) * 255), round((g + m) * 255), round((b + m) * 255))


def distancia_matiz(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return 360 - d if d > 180 else d


def luminancia(cor: RGB) -> float:
    return 0.2126 * cor.r + 0.7152 * cor.g + 0.0722 * cor.b


def pode_enviar(ocupado_desde: float | None, agora: float, bloqueado_ate: float = 0) -> bool:
    if agora < bloqueado_ate:
        return False
    if ocupado_desde is not None and agora - ocupado_desde < ESPERA_MAX:
        return False
    return True


@dataclass
class _Faixa:
    peso: float = 0
    pixels: int = 0
    sin: float = 0
    cos: float = 0
    sat: float = 0


def _cor_da_faixa(faixa: _Faixa) -> RGB:
    h = math.atan2(faixa.sin, faixa.cos) * 180 / math.pi
    if h < 0:
        h += 360
    s = faixa.sat / faixa.peso if faixa.peso else 1
    return hsv_to_rgb(HSV(h, max(s, SATURACAO_SAIDA), VALOR_SAIDA))


def extrair_cores(pixels: list[RGB]) -> tuple[RGB, RGB] | None:
    faixas = [_Faixa() for _ in range(FAIXAS)]
    coloridos = 0
    for rgb in pixels:
        hsv = rgb_to_hsv(rgb)
        if hsv.s < 0.25 or hsv.v < 0.18:
            continue
        faixa = faixas[int(hsv.h / (360 / FAIXAS)) % FAIXAS]
        w = hsv.s * hsv.s
        rad = hsv.h * math.pi / 180
        faixa.peso += w
        faixa.pixels += 1
        faixa.sin += math.sin(rad) * w
        faixa.cos += math.cos(rad) * w
        faixa.sat += hsv.s * w
        coloridos += 1
    if coloridos == 0:
        return None

    ordenadas = sorted((f for f in faixas if f.pixels), key=lambda f: f.peso, reverse=True)
    principal = _cor_da_faixa(ordenadas[0])
    for faixa in ordenadas[1:]:
        if faixa.pixels / coloridos < FATIA_MIN_DESTAQUE:
            break
        return principal, _cor_da_faixa(faixa)
    return principal, principal


def _para_lampada(cor: RGB, brilho: float) -> HSV:
    hsv = rgb_to_hsv(cor)
    return HSV(hsv.h, max(hsv.s, SATURACAO_MIN), brilho)


def quadro_preto(pixels: list[RGB]) -> bool:
    if not pixels:
        return True
    return sum(p.r + p.g + p.b for p in pixels) / len(pixels) < LIMIAR_PRETO


def pacote_preto() -> PacoteLuz:
    return PacoteLuz(AZUL_ESCURO, AZUL_ESCURO)


def pacote_luz(pixels: list[RGB]) -> PacoteLuz | None:
    cores = extrair_cores(pixels)
    if cores is None:
        return None
    sala, abajur = cores
    if luminancia(sala) < luminancia(abajur):
        sala, abajur = abajur, sala
    return PacoteLuz(_para_lampada(sala, BRILHO_SALA), _para_lampada(abajur, BRILHO_ABAJUR))


def mudou_cor(antes: tuple[float, float] | None, agora: PacoteLuz) -> bool:
    if antes is None:
        return True
    return (
        distancia_matiz(antes[0], agora.sala.h) >= MUDANCA_MIN
        or distancia_matiz(antes[1], agora.abajur.h) >= MUDANCA_MIN
    )


def montar_comandos(codigos: list[str], cor: HSV) -> list[dict] | None:
    v2 = "colour_data_v2" in codigos
    v1 = "colour_data" in codigos
    if not v2 and not v1:
        return None
    escala = 1000 if v2 else 255
    commands: list[dict] = []
    if "switch_led" in codigos:
        commands.append({"code": "switch_led", "value": True})
    if "work_mode" in codigos:
        commands.append({"code": "work_mode", "value": "colour"})
    commands.append(
        {
            "code": "colour_data_v2" if v2 else "colour_data",
            "value": {
                "h": round(cor.h) % 360,
                "s": round(cor.s * escala),
                "v": round(cor.v * escala),
            },
        }
    )
    return commands
