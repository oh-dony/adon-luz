"""Olha a tela do Windows e manda a cor do jogo para as lâmpadas."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from adon_luz.captura import Captura
from adon_luz.cor import PACOTE_INTERVALO, mudou_cor, pacote_luz, pacote_preto, pode_enviar, quadro_preto
from adon_luz.local import LuzLocal
from adon_luz.tuya import Conta

PAUSA_ERRO = 2.0


def raiz() -> Path:
    # No executável, o .env.local fica ao lado do .exe, não dentro do pacote.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def main() -> None:
    try:
        _rodar()
    except KeyboardInterrupt:
        print("\nparei.")
    except Exception as err:
        print(f"parou: {err}")
    if "--teste" not in sys.argv and getattr(sys, "frozen", False):
        input("Enter para fechar.")


def _rodar() -> None:
    if "--teste" in sys.argv:
        _teste()
        return
    conta = ler_conta(raiz() / ".env.local")
    if not (conta.sala and conta.local_sala) and not (conta.abajur and conta.local_abajur):
        print("Falta a chave local no .env.local (TUYA_LOCAL_SALA ou TUYA_LOCAL_ABAJUR).")
        return

    print("Procurando as lâmpadas na rede de casa...")
    luz = LuzLocal(conta)
    captura = Captura()
    ultimo: tuple[float, float] | None = None
    ocupado_desde: float | None = None
    bloqueado_ate = 0.0
    ultimo_envio = 0.0
    no_preto = False
    print("Olhando a tela, direto na rede. A nuvem não entra. Ctrl+C para parar.")
    print("Tela preta vira azul escuro. Jogo em tela cheia exclusiva também sai preto: usa janela sem borda.")
    try:
        while True:
            agora = time.monotonic()
            if not pode_enviar(ocupado_desde, agora, bloqueado_ate):
                time.sleep(0.2)
                continue
            if agora - ultimo_envio < PACOTE_INTERVALO:
                time.sleep(0.05)
                continue
            pixels = captura.quadro()
            if not pixels:
                time.sleep(0.05)
                continue
            if quadro_preto(pixels):
                if not no_preto:
                    escuro = pacote_preto()
                    ultimo_envio = time.monotonic()
                    luz.definir(escuro.sala, escuro.abajur)
                    no_preto = True
                    ultimo = None
                    print("tela preta, azul escuro")
                time.sleep(0.5)
                continue
            no_preto = False
            pacote = pacote_luz(pixels)
            if pacote is None or not mudou_cor(ultimo, pacote):
                time.sleep(0.2)
                continue
            ultimo_envio = time.monotonic()
            luz.definir(pacote.sala, pacote.abajur)
            ultimo = (pacote.sala.h, pacote.abajur.h)
            print(f"sala {pacote.sala.h:.0f}°  abajur {pacote.abajur.h:.0f}°")
    finally:
        captura.fechar()
        luz.fechar()


def _teste() -> None:
    captura = Captura()
    pixels = None
    try:
        for _ in range(30):
            pixels = captura.quadro()
            if pixels:
                break
            time.sleep(0.1)
    finally:
        captura.fechar()
    if not pixels:
        texto = "sem quadro"
    else:
        media = sum(p.r + p.g + p.b for p in pixels) / len(pixels)
        texto = f"quadro {len(pixels)} media {media:.1f}"
    print(texto)
    (raiz() / "teste.txt").write_text(texto + "\n", encoding="utf-8")


def ler_conta(caminho: Path) -> Conta:
    valores: dict[str, str] = {}
    if caminho.exists():
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, valor = linha.split("=", 1)
            valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return Conta(
        regiao=valores.get("TUYA_REGIAO") or "us",
        access_id=valores.get("TUYA_ACCESS_ID") or "",
        access_secret=valores.get("TUYA_ACCESS_SECRET") or "",
        sala=valores.get("TUYA_DEVICE_SALA") or "",
        abajur=valores.get("TUYA_DEVICE_ABAJUR") or "",
        local_sala=valores.get("TUYA_LOCAL_SALA") or "",
        local_abajur=valores.get("TUYA_LOCAL_ABAJUR") or "",
        ip_sala=valores.get("TUYA_IP_SALA") or "",
        ip_abajur=valores.get("TUYA_IP_ABAJUR") or "",
    )


if __name__ == "__main__":
    main()
