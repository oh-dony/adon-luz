"""Ícone perto do relógio: pausar, só com tela cheia, abrir com o Windows, sair."""

from __future__ import annotations

import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

from adon_luz.cor import HSV, hsv_to_rgb

NOME = "AdonLuz"
CHAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"


@dataclass
class Estado:
    pasta: Path
    pausado: bool = False
    so_tela_cheia: bool = True
    texto: str = "começando"
    cores: tuple[HSV, HSV] | None = None
    parar: threading.Event = field(default_factory=threading.Event)
    ao_mudar: list = field(default_factory=list)

    def __post_init__(self) -> None:
        self.so_tela_cheia = not (self.pasta / "sempre-ligado").exists()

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
            for f in self.ao_mudar:
                f()

    def trocar_tela_cheia(self) -> None:
        self.so_tela_cheia = not self.so_tela_cheia
        marca = self.pasta / "sempre-ligado"
        if self.so_tela_cheia:
            marca.unlink(missing_ok=True)
        else:
            marca.write_text("", encoding="utf-8")


def abre_com_windows() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_INICIO) as chave:
            winreg.QueryValueEx(chave, NOME)
        return True
    except OSError:
        return False


def definir_inicio(ligar: bool, pasta: Path) -> None:
    import winreg

    marca = pasta / "nao-abrir-com-windows"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_INICIO, 0, winreg.KEY_SET_VALUE) as chave:
        if ligar:
            winreg.SetValueEx(chave, NOME, 0, winreg.REG_SZ, f'"{sys.executable}"')
            marca.unlink(missing_ok=True)
        else:
            try:
                winreg.DeleteValue(chave, NOME)
            except OSError:
                pass
            marca.write_text("", encoding="utf-8")


def registrar_inicio(pasta: Path) -> None:
    """Na primeira vez passa a abrir com o Windows, a não ser que tenham desligado no menu."""
    if not (pasta / "nao-abrir-com-windows").exists():
        definir_inicio(True, pasta)


def _desenho(cores: tuple[HSV, HSV] | None):
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if cores is None:
        esquerda = direita = (90, 90, 110)
    else:
        a = hsv_to_rgb(HSV(cores[0].h, cores[0].s, 1.0))
        b = hsv_to_rgb(HSV(cores[1].h, cores[1].s, 1.0))
        esquerda, direita = (a.r, a.g, a.b), (b.r, b.g, b.b)
    d.pieslice([4, 4, 60, 60], 90, 270, fill=esquerda)
    d.pieslice([4, 4, 60, 60], 270, 90, fill=direita)
    return img


def rodar(estado: Estado) -> None:
    import pystray

    def pausar(icone, item) -> None:
        estado.pausado = not estado.pausado
        estado.avisar("pausado" if estado.pausado else "voltando")

    def tela_cheia(icone, item) -> None:
        estado.trocar_tela_cheia()
        icone.update_menu()

    def inicio(icone, item) -> None:
        definir_inicio(not abre_com_windows(), estado.pasta)
        icone.update_menu()

    def sair(icone, item) -> None:
        estado.parar.set()
        icone.stop()

    menu = pystray.Menu(
        pystray.MenuItem(lambda item: f"Adon Luz: {estado.texto}", None, enabled=False),
        pystray.MenuItem("Pausar", pausar, checked=lambda item: estado.pausado),
        pystray.MenuItem(
            "Só com vídeo ou jogo em tela cheia", tela_cheia, checked=lambda item: estado.so_tela_cheia
        ),
        pystray.MenuItem("Abrir com o Windows", inicio, checked=lambda item: abre_com_windows()),
        pystray.MenuItem("Sair", sair),
    )
    icone = pystray.Icon(NOME, _desenho(None), "Adon Luz", menu)

    def atualizar() -> None:
        icone.title = f"Adon Luz: {estado.texto}"[:63]
        icone.icon = _desenho(estado.cores)
        icone.update_menu()

    estado.ao_mudar.append(atualizar)
    icone.run()
