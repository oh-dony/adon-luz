"""Passa um filme pelo mesmo caminho do programa e conta as trocas de cor de cada ritmo.

Uso: python3 simular_filme.py FILME.mp4 [MINUTOS]
Precisa do ffmpeg. Lê 5 quadros por segundo, do tamanho que a captura usa.
"""

from __future__ import annotations

import statistics
import subprocess
import sys

from adon_luz.captura import ALTURA, LARGURA
from adon_luz.cor import RGB, distancia_matiz, quadro_preto
from adon_luz.oklab import pacote_lados, votar
from adon_luz.quadro import Quadro, lados
from adon_luz.ritmo import CINEMA, SERIE, SHOW, Ambiente

FPS = 5


def quadros(filme: str, minutos: float):
    cmd = [
        "ffmpeg", "-v", "error", "-i", filme, "-t", str(minutos * 60),
        "-vf", f"fps={FPS},scale={LARGURA}:{ALTURA}:flags=neighbor",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    tamanho = LARGURA * ALTURA * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while True:
            dados = proc.stdout.read(tamanho)
            if len(dados) < tamanho:
                return
            pixels = [RGB(dados[i], dados[i + 1], dados[i + 2]) for i in range(0, tamanho, 3)]
            yield Quadro(pixels, LARGURA, ALTURA)


def cortes(filme: str, minutos: float) -> int:
    saida = subprocess.run(
        ["ffmpeg", "-v", "info", "-t", str(minutos * 60), "-i", filme,
         "-vf", "select='gt(scene,0.3)',showinfo", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stderr
    return saida.count("pts_time")


def main() -> None:
    filme = sys.argv[1]
    minutos = float(sys.argv[2]) if len(sys.argv) > 2 else 5
    ritmos = (CINEMA, SERIE, SHOW)
    ambientes = {r.nome: Ambiente() for r in ritmos}
    envios: dict[str, list[float]] = {r.nome: [] for r in ritmos}
    envios["antes (quadro a quadro)"] = []
    envios["ontem (segura 4 s)"] = []
    ultimo_antes = ultimo_ontem = None

    for n, quadro in enumerate(quadros(filme, minutos)):
        t = n / FPS
        preto = quadro_preto(quadro.pixels)
        sala, abajur = lados(quadro)
        placar_sala = None if preto else votar(sala)
        placar_abajur = None if preto else votar(abajur)
        for r in ritmos:
            amb = ambientes[r.nome]
            amb.votar(t, preto, placar_sala, placar_abajur)
            if amb.decidir(t, r):
                envios[r.nome].append(t)
        if preto:
            continue
        pacote = pacote_lados(sala, abajur)
        if pacote is None:
            continue
        for nome, ultimo, espera in (
            ("antes (quadro a quadro)", ultimo_antes, 0.2),
            ("ontem (segura 4 s)", ultimo_ontem, 4.0),
        ):
            lista = envios[nome]
            if lista and t - lista[-1] < espera:
                continue
            if ultimo and max(distancia_matiz(ultimo[0], pacote.sala.h), distancia_matiz(ultimo[1], pacote.abajur.h)) < 12:
                continue
            lista.append(t)
            if nome.startswith("antes"):
                ultimo_antes = (pacote.sala.h, pacote.abajur.h)
            else:
                ultimo_ontem = (pacote.sala.h, pacote.abajur.h)

    duracao = (n + 1) / FPS
    print(f"{filme}: {duracao / 60:.1f} min, {cortes(filme, minutos)} cortes de cena")
    for nome, lista in envios.items():
        vaos = [b - a for a, b in zip(lista, lista[1:])]
        menor = f"{min(vaos):.1f}s" if vaos else "-"
        mediana = f"{statistics.median(vaos):.1f}s" if vaos else "-"
        print(f"  {nome:24} {len(lista):4} trocas  {len(lista) / (duracao / 60):5.1f}/min  menor vão {menor:>6}  mediana {mediana:>6}")


if __name__ == "__main__":
    main()
