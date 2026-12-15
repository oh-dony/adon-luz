"""O que o Adon Luz está fazendo e o que foi escolhido, guardado em ajustes.json."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from adon_luz.cor import HSV
from adon_luz.ritmo import PRESETS, Ritmo, misturar, posicao_de

PRESET_PADRAO = "cinema"
PIN_VALIDO = 120.0
PIN_TENTATIVAS = 5


def _resumo(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class Estado:
    pasta: Path
    pausado: bool = False
    so_tela_cheia: bool = True
    preset: str = PRESET_PADRAO
    posicao: float = 0.0
    texto: str = "começando"
    cores: tuple[HSV, HSV] | None = None
    brilhos: dict[str, float] = field(default_factory=dict)
    pin: str | None = None
    parar: threading.Event = field(default_factory=threading.Event)
    ao_mudar: list = field(default_factory=list)
    ao_parear: list = field(default_factory=list)
    _tokens: list[str] = field(default_factory=list)
    _pin_ate: float = 0.0
    _erros_pin: int = 0
    _trava: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        self.so_tela_cheia = not (self.pasta / "sempre-ligado").exists()
        try:
            salvo = json.loads((self.pasta / "ajustes.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            salvo = {}
        if not isinstance(salvo, dict):
            salvo = {}
        if salvo.get("preset") in (*PRESETS, "manual"):
            self.preset = salvo["preset"]
        try:
            self.posicao = min(max(float(salvo.get("posicao", posicao_de(PRESETS[PRESET_PADRAO]))), 0.0), 1.0)
        except (TypeError, ValueError):
            pass
        self._tokens = [t for t in salvo.get("tokens", []) if isinstance(t, str)]

    @property
    def ritmo(self) -> Ritmo:
        return PRESETS[self.preset] if self.preset in PRESETS else misturar(self.posicao)

    def escolher_preset(self, nome: str) -> None:
        if nome not in PRESETS:
            raise ValueError(nome)
        self.preset = nome
        self.posicao = posicao_de(PRESETS[nome])
        self._salvar()
        print(f"ritmo: {self.ritmo.nome}")
        self._mudou()

    def ajustar_velocidade(self, posicao: float) -> None:
        self.preset = "manual"
        self.posicao = min(max(float(posicao), 0.0), 1.0)
        self._salvar()
        print(f"ritmo: {self.ritmo.nome}")
        self._mudou()

    def pausar(self, pausado: bool) -> None:
        self.pausado = pausado
        self.avisar("pausado" if pausado else "voltando")

    def pedir_pin(self) -> None:
        with self._trava:
            if self.pin and time.monotonic() < self._pin_ate:
                return
            self.pin = f"{secrets.randbelow(10000):04d}"
            self._pin_ate = time.monotonic() + PIN_VALIDO
            self._erros_pin = 0
        print(f"PIN para o celular: {self.pin}")
        for f in self.ao_parear:
            f(self.pin)
        self._mudou()

    def parear(self, pin: str) -> str | None:
        """Troca o PIN mostrado no PC por um token que fica no celular."""
        with self._trava:
            if not self.pin or time.monotonic() >= self._pin_ate:
                self.pin = None
                return None
            if not hmac.compare_digest(str(pin), self.pin):
                self._erros_pin += 1
                if self._erros_pin >= PIN_TENTATIVAS:
                    self.pin = None
                return None
            self.pin = None
            token = secrets.token_urlsafe(24)
            self._tokens.append(_resumo(token))
            self._tokens = self._tokens[-10:]
        self._salvar()
        print("celular pareado")
        self._mudou()
        return token

    def token_valido(self, token: str | None) -> bool:
        if not token:
            return False
        resumo = _resumo(token)
        return any(hmac.compare_digest(resumo, t) for t in self._tokens)

    def avisar(self, texto: str | None = None, cores: tuple[HSV, HSV] | None = None) -> None:
        if texto is not None:
            if texto == self.texto:
                texto = None
            else:
                self.texto = texto
                print(texto)
        if cores is not None:
            self.cores = cores
        if texto is not None or cores is not None:
            self._mudou()

    def trocar_tela_cheia(self) -> None:
        self.so_tela_cheia = not self.so_tela_cheia
        marca = self.pasta / "sempre-ligado"
        if self.so_tela_cheia:
            marca.unlink(missing_ok=True)
        else:
            marca.write_text("", encoding="utf-8")

    def _mudou(self) -> None:
        for f in self.ao_mudar:
            f()

    def _salvar(self) -> None:
        dados = {"preset": self.preset, "posicao": round(self.posicao, 3), "tokens": self._tokens}
        (self.pasta / "ajustes.json").write_text(json.dumps(dados), encoding="utf-8")
