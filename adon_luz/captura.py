"""Captura a tela pela DXGI, que enxerga jogo em janela sem borda.

O print comum do Windows (GDI) devolve preto em jogo com aceleração de vídeo,
o mesmo problema da TV. A DXGI lê o quadro que a placa manda para o monitor.
"""

from __future__ import annotations

from adon_luz.cor import RGB
from adon_luz.quadro import Quadro

LARGURA = 96
ALTURA = 54


class Captura:
    def __init__(self) -> None:
        try:
            import dxcam
        except ImportError as err:
            raise RuntimeError("falta o dxcam. No Windows: py -3 -m pip install -r requirements.txt") from err
        # RGB de verdade, e o processador numpy: o padrão novo pede o OpenCV.
        self._camera = dxcam.create(output_color="RGB", processor_backend="numpy")
        if self._camera is None:
            raise RuntimeError("não achei um monitor para capturar")

    def quadro(self) -> Quadro | None:
        frame = self._camera.grab(new_frame_only=False)
        if frame is None:
            return None
        altura, largura = frame.shape[:2]
        if altura < 2 or largura < 2:
            return None
        ys = _indices(altura, ALTURA)
        xs = _indices(largura, LARGURA)
        miolo = frame[ys][:, xs]
        pixels = [RGB(int(p[0]), int(p[1]), int(p[2])) for linha in miolo for p in linha]
        return Quadro(pixels, len(xs), len(ys))

    def fechar(self) -> None:
        soltar = getattr(self._camera, "release", None)
        if soltar:
            soltar()


def _indices(total: int, destino: int) -> list[int]:
    if destino >= total:
        return list(range(total))
    return [round(i * (total - 1) / (destino - 1)) for i in range(destino)]
