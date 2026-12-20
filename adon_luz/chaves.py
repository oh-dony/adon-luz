"""Busca a chave local nova na conta Tuya quando a lâmpada recusa a que está salva.

A chave muda quando a lâmpada é pareada de novo no app.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from adon_luz.tuya import Conta, Tuya

# Com a nuvem fora do ar ou a chave igual, não adianta perguntar a cada tentativa.
PERGUNTAR_DE_NOVO = 300.0


class Renovador:
    def __init__(self, conta: Conta, env: Path):
        self._conta = conta
        self._env = env
        self._proxima: dict[str, float] = {}
        self._a_salvar: set[str] = set()

    def buscar(self, nome: str) -> str | None:
        """A chave nova, ou None se não há outra além da que já foi recusada."""
        agora = time.monotonic()
        if agora < self._proxima.get(nome, 0.0) or not self._conta.access_id:
            return None
        self._proxima[nome] = agora + PERGUNTAR_DE_NOVO
        try:
            nova = Tuya(self._conta).chave_local(getattr(self._conta, nome))
        except Exception as err:
            print(f"{nome}: não busquei a chave na conta Tuya: {err}")
            return None
        if not nova or nova == getattr(self._conta, f"local_{nome}"):
            return None
        setattr(self._conta, f"local_{nome}", nova)
        self._a_salvar.add(nome)
        print(f"{nome}: chave nova da conta Tuya")
        return nova

    def confirmar(self, nome: str) -> None:
        """A lâmpada aceitou a chave: só agora ela vai para o .env.local."""
        if nome not in self._a_salvar:
            return
        self._a_salvar.discard(nome)
        try:
            _gravar(self._env, f"TUYA_LOCAL_{nome.upper()}", getattr(self._conta, f"local_{nome}"))
        except (OSError, ValueError) as err:
            print(f"{nome}: não salvei a chave nova: {err}")


def _gravar(env: Path, variavel: str, valor: str) -> None:
    linhas = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    nova = f"{variavel}={valor}"
    achou = False
    for i, linha in enumerate(linhas):
        if linha.split("=", 1)[0].strip() == variavel:
            linhas[i] = nova
            achou = True
    if not achou:
        linhas.append(nova)
    # Troca o arquivo de uma vez: cair a luz no meio não pode apagar as credenciais.
    provisorio = env.with_name(env.name + ".novo")
    provisorio.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    os.replace(provisorio, env)
