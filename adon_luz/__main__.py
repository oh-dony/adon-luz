"""Olha a tela do Windows e manda a cor do jogo para as lâmpadas."""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from adon_luz.bandeja import Estado
from adon_luz.captura import Captura
from adon_luz.cor import PACOTE_INTERVALO, mudou_cor, pacote_preto, quadro_preto
from adon_luz.janela import ja_aberto, tela_cheia
from adon_luz.local import LuzLocal
from adon_luz.oklab import pacote_lados
from adon_luz.quadro import corte_de_cena, lados
from adon_luz.tuya import Conta

PAUSA_ERRO = 10.0


def raiz() -> Path:
    # No executável, o .env.local fica ao lado do .exe, não dentro do pacote.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def main() -> None:
    janela_oculta = getattr(sys, "frozen", False) and sys.stdout is None
    if janela_oculta:
        # Sem console no .exe: o que seria impresso vai para um arquivo ao lado dele.
        log = open(raiz() / "adon-luz.log", "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    if "--teste" in sys.argv:
        _teste()
        return
    if ja_aberto():
        print("já tem um Adon Luz aberto.")
        return
    conta = ler_conta(raiz() / ".env.local")
    if not (conta.sala and conta.local_sala) and not (conta.abajur and conta.local_abajur):
        print("Falta a chave local no .env.local (TUYA_LOCAL_SALA ou TUYA_LOCAL_ABAJUR).")
        return

    estado = Estado(raiz())
    try:
        import pystray  # noqa: F401
    except ImportError:
        print("sem ícone perto do relógio (falta o pystray). Ctrl+C para parar.")
        try:
            _motor(conta, estado)
        except KeyboardInterrupt:
            print("\nparei.")
        return

    from adon_luz import bandeja

    if sys.platform == "win32" and getattr(sys, "frozen", False):
        bandeja.registrar_inicio(raiz())
    threading.Thread(target=_motor, args=(conta, estado), daemon=True).start()
    try:
        bandeja.rodar(estado)
    finally:
        estado.parar.set()


def _motor(conta: Conta, estado: Estado) -> None:
    while not estado.parar.is_set():
        try:
            _pintar(conta, estado)
        except Exception as err:
            estado.avisar(f"parou: {err}"[:60])
            estado.parar.wait(PAUSA_ERRO)


def _pintar(conta: Conta, estado: Estado) -> None:
    estado.avisar("procurando as lâmpadas")
    luz = LuzLocal(conta)
    captura = Captura()
    ultimo: tuple[float, float] | None = None
    anterior = None
    ultimo_envio = 0.0
    no_preto = False
    ativo_antes: bool | None = None
    try:
        while not estado.parar.is_set():
            ativo = not estado.pausado and (not estado.so_tela_cheia or tela_cheia())
            if ativo != ativo_antes:
                ativo_antes = ativo
                ultimo = None
                anterior = None
                no_preto = False
                if estado.pausado:
                    estado.avisar("pausado")
                elif not ativo:
                    estado.avisar("esperando vídeo ou jogo em tela cheia")
                else:
                    estado.avisar("pintando")
            if not ativo:
                estado.parar.wait(0.5)
                continue
            if time.monotonic() - ultimo_envio < PACOTE_INTERVALO:
                time.sleep(0.05)
                continue
            quadro = captura.quadro()
            if quadro is None or not quadro.pixels:
                time.sleep(0.05)
                continue
            corte = corte_de_cena(anterior, quadro.pixels)
            anterior = quadro.pixels
            if quadro_preto(quadro.pixels):
                if not no_preto:
                    escuro = pacote_preto()
                    ultimo_envio = time.monotonic()
                    luz.definir(escuro.sala, escuro.abajur, imediato=True)
                    no_preto = True
                    ultimo = None
                    estado.avisar(cores=(escuro.sala, escuro.abajur))
                    print("tela preta, azul escuro")
                time.sleep(0.2)
                continue
            no_preto = False
            pacote = pacote_lados(*lados(quadro))
            if pacote is None or not mudou_cor(ultimo, pacote):
                time.sleep(0.2)
                continue
            # Voltando da pausa ou de um corte de cena, a cor entra de uma vez.
            imediato = corte or ultimo is None
            ultimo_envio = time.monotonic()
            luz.definir(pacote.sala, pacote.abajur, imediato=imediato)
            ultimo = (pacote.sala.h, pacote.abajur.h)
            estado.avisar(cores=(pacote.sala, pacote.abajur))
            print(f"sala {pacote.sala.h:.0f}°  abajur {pacote.abajur.h:.0f}°" + ("  corte" if corte else ""))
    finally:
        captura.fechar()
        luz.fechar()


def _teste() -> None:
    captura = Captura()
    pixels = None
    try:
        for _ in range(30):
            quadro = captura.quadro()
            pixels = quadro.pixels if quadro else None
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
