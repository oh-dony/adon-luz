"""Olha a tela do Windows e manda a cor do jogo para as lâmpadas."""

from __future__ import annotations

import os

# Antes do numpy: com uma thread por núcleo, o OpenBLAS deixa todas girando entre um
# quadro e outro e o programa come metade da CPU.
for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import sys
import threading
import time
from pathlib import Path

from adon_luz import servidor
from adon_luz.ajustes import Estado
from adon_luz.captura import Captura
from adon_luz.chaves import Renovador
from adon_luz.cor import PacoteLuz, quadro_preto
from adon_luz.janela import ja_aberto, tela_cheia
from adon_luz.local import LuzLocal
from adon_luz.oklab import votar
from adon_luz.quadro import area
from adon_luz.ritmo import Ambiente, Ritmo
from adon_luz.tuya import Conta

PAUSA_ERRO = 10.0
AMOSTRA = 0.2
DECIDIR = 0.25
# Preto mais curto que isso é corte de cena: a luz não pisca.
PRETO_ESCURECE = 1.5


def raiz() -> Path:
    # No executável, o .env.local fica ao lado do .exe, não dentro do pacote.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def main() -> None:
    if "--teste" in sys.argv:
        _teste()
        return
    if ja_aberto():
        return
    if getattr(sys, "frozen", False) and sys.stdout is None:
        # Sem console no .exe: o que seria impresso vai para um arquivo ao lado dele.
        log = open(raiz() / "adon-luz.log", "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    conta = ler_conta(raiz() / ".env.local")
    if not (conta.sala and conta.local_sala) and not (conta.abajur and conta.local_abajur):
        print("Falta a chave local no .env.local (TUYA_LOCAL_SALA ou TUYA_LOCAL_ABAJUR).")
        return

    estado = Estado(raiz())
    try:
        servidor.iniciar(estado)
    except OSError as err:
        print(f"sem página para o celular: {err}")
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
    renovador = Renovador(conta, raiz() / ".env.local")
    while not estado.parar.is_set():
        try:
            _pintar(conta, estado, renovador)
        except Exception as err:
            estado.avisar(f"parou: {err}"[:60])
            estado.parar.wait(PAUSA_ERRO)


def _pintar(conta: Conta, estado: Estado, renovador: Renovador) -> None:
    estado.avisar("procurando as lâmpadas")
    luz = LuzLocal(conta, raiz() / "lampadas.json", renovador)
    captura = Captura()
    ambiente = Ambiente()
    amostra = decisao = 0.0
    preto_desde: float | None = None
    ativo_antes: bool | None = None
    try:
        while not estado.parar.is_set():
            ativo = not estado.pausado and (not estado.so_tela_cheia or tela_cheia())
            if ativo != ativo_antes:
                ativo_antes = ativo
                ambiente.recomecar()
                if estado.pausado:
                    estado.avisar("pausado")
                elif not ativo:
                    estado.avisar("esperando vídeo ou jogo em tela cheia")
            if ativo:
                estado.avisar(luz.problema or "pintando")
            estado.brilhos = luz.brilhos
            if not ativo:
                preto_desde = None
                luz.escuro = False
                estado.parar.wait(0.5)
                continue
            agora = time.monotonic()
            if agora - amostra < AMOSTRA:
                time.sleep(0.02)
                continue
            quadro = captura.quadro()
            if quadro is None or not quadro.pixels:
                time.sleep(0.05)
                continue
            amostra = agora
            if quadro_preto(quadro.pixels):
                ambiente.votar(agora, True, None, None)
                if preto_desde is None:
                    preto_desde = agora
                elif agora - preto_desde >= PRETO_ESCURECE and not luz.escuro:
                    luz.escuro = True
                    print(f"{time.strftime('%H:%M:%S')} tela preta: luz baixa")
            else:
                if luz.escuro:
                    print(f"{time.strftime('%H:%M:%S')} imagem voltou: luz de volta")
                preto_desde = None
                luz.escuro = False
                # Luz de ambiente, não Ambilight: as duas lâmpadas com a tela inteira.
                placar = votar(area(quadro))
                ambiente.votar(agora, False, placar, placar)
            if agora - decisao < DECIDIR:
                continue
            decisao = agora
            ritmo = estado.ritmo
            luz.fade = ritmo.fade
            antes = ambiente.ultimo
            pacote = ambiente.decidir(agora, ritmo)
            if pacote is None:
                continue
            luz.definir(pacote.sala, pacote.abajur)
            estado.avisar(cores=(pacote.sala, pacote.abajur))
            print(_registro(ritmo, antes, pacote))
    finally:
        captura.fechar()
        luz.fechar()


def _registro(ritmo: Ritmo, antes: PacoteLuz | None, agora: PacoteLuz) -> str:
    hora = time.strftime("%H:%M:%S")

    def cor(c) -> str:
        return f"{c.h:.0f}° {c.s * 100:.0f}%"

    def giro(a, b) -> str:
        return cor(b) if a is None else f"{cor(a)} → {cor(b)}"

    if agora.sala == agora.abajur and (antes is None or antes.sala == antes.abajur):
        return f"{hora} {ritmo.nome}: luz {giro(antes and antes.sala, agora.sala)}  fade {ritmo.fade:.1f}s"
    return (
        f"{hora} {ritmo.nome}: sala {giro(antes and antes.sala, agora.sala)}"
        f"  abajur {giro(antes and antes.abajur, agora.abajur)}  fade {ritmo.fade:.1f}s"
    )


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
