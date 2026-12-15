"""Ritmo da luz de ambiente: quanto a cor espera antes de trocar.

A cor não sai do quadro atual. Os votos das 24 faixas se acumulam numa janela, e a
cor só troca se a nova liderou a maior parte dela, se já passou o intervalo mínimo
e se o tom andou mais que a histerese. Corte de câmera rápido não vence a janela.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from adon_luz.cor import FAIXAS, HSV, PacoteLuz, distancia_matiz, pacote_preto
from adon_luz.oklab import Placar, cor_da_faixa, lider, somar

# A cor nova precisa ter liderado essa fração das amostras da janela.
CONSISTENCIA = 0.6


@dataclass(frozen=True)
class Ritmo:
    nome: str
    janela: float
    intervalo: float
    histerese: float
    fade: float
    saturacao: float


CINEMA = Ritmo("Cinema", janela=8.0, intervalo=10.0, histerese=28, fade=3.5, saturacao=0.75)
SERIE = Ritmo("Série", janela=4.0, intervalo=5.0, histerese=20, fade=2.0, saturacao=0.85)
SHOW = Ritmo("Show/Vídeo", janela=1.0, intervalo=1.5, histerese=12, fade=0.6, saturacao=1.0)
PRESETS = {"cinema": CINEMA, "serie": SERIE, "show": SHOW}
JANELA_MAX = max(r.janela for r in PRESETS.values())


def _log(a: float, b: float, p: float) -> float:
    return math.exp(math.log(a) + (math.log(b) - math.log(a)) * p)


def misturar(posicao: float) -> Ritmo:
    """0 é o Cinema, 1 é o Show/Vídeo. Tempos em escala logarítmica, o resto em linha reta."""
    p = min(max(posicao, 0.0), 1.0)
    return Ritmo(
        f"Manual {round(p * 100)}%",
        janela=_log(CINEMA.janela, SHOW.janela, p),
        intervalo=_log(CINEMA.intervalo, SHOW.intervalo, p),
        histerese=CINEMA.histerese + (SHOW.histerese - CINEMA.histerese) * p,
        fade=_log(CINEMA.fade, SHOW.fade, p),
        saturacao=CINEMA.saturacao + (SHOW.saturacao - CINEMA.saturacao) * p,
    )


def posicao_de(ritmo: Ritmo) -> float:
    """Onde um preset cai no controle deslizante, pelo intervalo entre trocas."""
    return math.log(CINEMA.intervalo / ritmo.intervalo) / math.log(CINEMA.intervalo / SHOW.intervalo)


@dataclass
class _Amostra:
    t: float
    preto: bool
    sala: Placar | None
    abajur: Placar | None
    lider_sala: int | None
    lider_abajur: int | None


def _vizinhas(a: int, b: int) -> bool:
    # Tom na divisa de duas faixas pula entre elas de um quadro para outro.
    d = abs(a - b) % FAIXAS
    return min(d, FAIXAS - d) <= 1


class Ambiente:
    def __init__(self) -> None:
        self._amostras: deque[_Amostra] = deque()
        self.recomecar()

    def recomecar(self) -> None:
        self._amostras.clear()
        self.ultimo: PacoteLuz | None = None
        self.no_preto = False
        self._envio = -math.inf
        self._ritmo: Ritmo | None = None
        self._forcar = False

    def votar(self, t: float, preto: bool, sala: Placar | None, abajur: Placar | None) -> None:
        if preto:
            sala = abajur = None
        self._amostras.append(
            _Amostra(
                t,
                preto,
                sala,
                abajur,
                lider(sala) if sala else None,
                lider(abajur) if abajur else None,
            )
        )
        while self._amostras and self._amostras[0].t <= t - JANELA_MAX:
            self._amostras.popleft()

    def decidir(self, t: float, ritmo: Ritmo) -> PacoteLuz | None:
        """Pacote para mandar às lâmpadas agora, ou None para deixar como está."""
        if ritmo != self._ritmo:
            # Preset novo vale na hora, inclusive a saturação dele.
            self._forcar = self._ritmo is not None and self.ultimo is not None
            self._ritmo = ritmo
        janela = [a for a in self._amostras if a.t > t - ritmo.janela]
        if not janela:
            return None
        if self.ultimo is not None and not self._forcar and t - self._envio < ritmo.intervalo:
            return None

        if sum(a.preto for a in janela) >= CONSISTENCIA * len(janela):
            if self.no_preto:
                return None
            return self._enviar(t, pacote_preto(), preto=True)

        sala, sala_ok = _lado([(a.sala, a.lider_sala) for a in janela if a.sala], ritmo)
        abajur, abajur_ok = _lado([(a.abajur, a.lider_abajur) for a in janela if a.abajur], ritmo)
        if sala is None and abajur is None:
            return None
        if sala is None:
            sala, sala_ok = abajur, abajur_ok
        if abajur is None:
            abajur, abajur_ok = sala, sala_ok

        antes = self.ultimo
        if antes is None or self._forcar:
            return self._enviar(t, PacoteLuz(sala, abajur))
        if self.no_preto:
            if not (sala_ok or abajur_ok):
                return None
            return self._enviar(t, PacoteLuz(sala, abajur))
        if not sala_ok:
            sala = antes.sala
        if not abajur_ok:
            abajur = antes.abajur
        giro = max(distancia_matiz(sala.h, antes.sala.h), distancia_matiz(abajur.h, antes.abajur.h))
        if giro < ritmo.histerese:
            return None
        return self._enviar(t, PacoteLuz(sala, abajur))

    def _enviar(self, t: float, pacote: PacoteLuz, preto: bool = False) -> PacoteLuz:
        self.ultimo = pacote
        self.no_preto = preto
        self._envio = t
        self._forcar = False
        return pacote


def _lado(votos: list[tuple[Placar, int]], ritmo: Ritmo) -> tuple[HSV | None, bool]:
    if not votos:
        return None, False
    soma = somar([placar for placar, _ in votos])
    vence = lider(soma)
    seguidos = sum(1 for _, i in votos if _vizinhas(i, vence))
    cor = cor_da_faixa(soma, vence)
    return HSV(cor.h, cor.s * ritmo.saturacao, cor.v), seguidos >= CONSISTENCIA * len(votos)
