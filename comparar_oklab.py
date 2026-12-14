"""Passa os mesmos quadros pelo algoritmo atual e pelo Oklab e monta uma folha.

Uso: python3 comparar_oklab.py PASTA_DE_QUADROS SAIDA.png
Os quadros são PNG. Cada um é reduzido como a captura faz (96x54, ponto a ponto).
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

from adon_luz import cor, oklab
from adon_luz.captura import ALTURA, LARGURA, _indices
from adon_luz.cor import HSV, RGB, distancia_matiz, hsv_to_rgb, quadro_preto

MINIATURA = (256, 144)
AMOSTRA = 64
DIFERENTE = cor.MUDANCA_MIN


def pixels_do_quadro(caminho: Path) -> list[RGB]:
    img = Image.open(caminho).convert("RGB")
    xs = _indices(img.width, LARGURA)
    ys = _indices(img.height, ALTURA)
    px = img.load()
    return [RGB(*px[x, y]) for y in ys for x in xs]


def amostra(cor_lampada: HSV | None) -> tuple[int, int, int]:
    if cor_lampada is None:
        return (40, 40, 40)
    c = hsv_to_rgb(HSV(cor_lampada.h, cor_lampada.s, 1.0))
    return (c.r, c.g, c.b)


def main() -> None:
    pasta = Path(sys.argv[1])
    saida = Path(sys.argv[2])
    linhas = []
    for caminho in sorted(pasta.glob("*.png")):
        px = pixels_do_quadro(caminho)
        if quadro_preto(px):
            linhas.append((caminho, "preto", None, None, 0.0))
            continue
        atual = cor.pacote_luz(px)
        novo = oklab.pacote_luz(px)
        if atual is None and novo is None:
            linhas.append((caminho, "sem cor", None, None, 0.0))
            continue
        if atual is None or novo is None:
            linhas.append((caminho, "só oklab achou cor" if atual is None else "só o atual achou cor", atual, novo, 999.0))
            continue
        d = max(distancia_matiz(atual.sala.h, novo.sala.h), distancia_matiz(atual.abajur.h, novo.abajur.h))
        linhas.append((caminho, "", atual, novo, d))

    for caminho, nota, atual, novo, d in linhas:
        if atual and novo:
            print(
                f"{caminho.stem:16} atual {atual.sala.h:5.0f}/{atual.abajur.h:5.0f}  "
                f"oklab {novo.sala.h:5.0f}/{novo.abajur.h:5.0f}  dif {d:4.0f}"
            )
        else:
            print(f"{caminho.stem:16} {nota}")
    contagem = {
        "iguais": sum(1 for l in linhas if l[1] == "" and l[4] < DIFERENTE),
        "diferentes": sum(1 for l in linhas if l[1] == "" and l[4] >= DIFERENTE),
        "só atual": sum(1 for l in linhas if l[1] == "só o atual achou cor"),
        "só oklab": sum(1 for l in linhas if l[1] == "só oklab achou cor"),
        "preto": sum(1 for l in linhas if l[1] == "preto"),
        "sem cor": sum(1 for l in linhas if l[1] == "sem cor"),
    }
    linhas = sorted((l for l in linhas if l[1] not in ("preto", "sem cor")), key=lambda l: -l[4])
    if len(sys.argv) > 3:
        linhas = linhas[: int(sys.argv[3])]

    alt = MINIATURA[1] + 8
    folha = Image.new("RGB", (MINIATURA[0] + 4 * AMOSTRA + 3 * 12 + 230, 40 + alt * len(linhas)), (18, 18, 22))
    desenho = ImageDraw.Draw(folha)
    x0 = MINIATURA[0] + 12
    desenho.text((x0, 12), "ATUAL  sala / abajur", fill=(230, 230, 230))
    desenho.text((x0 + 2 * AMOSTRA + 24, 12), "OKLAB  sala / abajur", fill=(230, 230, 230))
    for i, (caminho, nota, atual, novo, d) in enumerate(linhas):
        y = 40 + i * alt
        folha.paste(Image.open(caminho).convert("RGB").resize(MINIATURA), (0, y))
        for j, c in enumerate(
            [
                atual.sala if atual else None,
                atual.abajur if atual else None,
                novo.sala if novo else None,
                novo.abajur if novo else None,
            ]
        ):
            xx = x0 + j * AMOSTRA + (24 if j >= 2 else 0)
            desenho.rectangle([xx, y + 30, xx + AMOSTRA - 4, y + 30 + AMOSTRA], fill=amostra(c))
        texto = nota or f"diferença {d:.0f}°"
        destaque = d >= DIFERENTE
        desenho.text(
            (x0 + 4 * AMOSTRA + 40, y + 55),
            f"{caminho.stem}\n{texto}",
            fill=(255, 200, 60) if destaque else (150, 150, 150),
        )
    folha.save(saida)
    print("\n" + "  ".join(f"{k} {v}" for k, v in contagem.items()) + f"  folha {saida}")


if __name__ == "__main__":
    main()
