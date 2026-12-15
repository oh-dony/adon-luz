"""Ícone perto do relógio: ritmo, PIN do celular, pausar, só com tela cheia, abrir com o Windows, sair."""

from __future__ import annotations

import sys
from pathlib import Path

from adon_luz.ajustes import Estado
from adon_luz.cor import HSV, hsv_to_rgb

NOME = "AdonLuz"
CHAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"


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

    from adon_luz.ritmo import PRESETS
    from adon_luz.servidor import endereco

    def pausar(icone, item) -> None:
        estado.pausar(not estado.pausado)

    def preset(nome: str):
        def escolher(icone, item) -> None:
            estado.escolher_preset(nome)

        return escolher

    def tela_cheia(icone, item) -> None:
        estado.trocar_tela_cheia()
        icone.update_menu()

    def inicio(icone, item) -> None:
        definir_inicio(not abre_com_windows(), estado.pasta)
        icone.update_menu()

    def sair(icone, item) -> None:
        estado.parar.set()
        icone.stop()

    ritmos = pystray.Menu(
        *(
            pystray.MenuItem(r.nome, preset(nome), checked=lambda item, n=nome: estado.preset == n, radio=True)
            for nome, r in PRESETS.items()
        )
    )
    menu = pystray.Menu(
        pystray.MenuItem(lambda item: f"Adon Luz: {estado.texto}", None, enabled=False),
        pystray.MenuItem(
            lambda item: f"PIN do celular: {estado.pin}", None, enabled=False, visible=lambda item: bool(estado.pin)
        ),
        pystray.MenuItem(lambda item: f"No celular: {endereco()}", None, enabled=False),
        pystray.MenuItem(lambda item: f"Ritmo: {estado.ritmo.nome}", ritmos),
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

    def mostrar_pin(pin: str) -> None:
        try:
            icone.notify(f"Digite no celular: {pin}", "Adon Luz: PIN do celular")
        except Exception as err:
            print(f"sem aviso do PIN: {err}")

    estado.ao_mudar.append(atualizar)
    estado.ao_parear.append(mostrar_pin)
    icone.run()
