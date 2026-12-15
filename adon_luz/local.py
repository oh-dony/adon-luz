"""Manda a cor direto para as lâmpadas na rede de casa. A nuvem não entra aqui.

O brilho é de quem mexe na lâmpada: cada cor vai com o brilho que ela já está.

A cor vai pelo DP 28 (ajuste temporário, o mesmo do modo música): não espera resposta
e não grava na lâmpada. O DP 24 continua sendo o que o app guardou, com o brilho de lá.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import tinytuya

from adon_luz.cor import HSV, distancia_matiz
from adon_luz.tuya import Conta

VERSAO = 3.5
# O DP 28 só sabe pular ou esmaecer no tempo da lâmpada: a duração do esmaecimento
# vem daqui, um passo a cada PASSO segundos.
PASSO = 0.11
FADE = 2.0
# Relê o brilho mudado no app ou no controle. Também confere se a conexão segue viva,
# porque o DP 28 não espera resposta.
RELER_BRILHO = 2.0
LEITURAS = 40


class LuzLocal:
    def __init__(self, conta: Conta):
        self._pedidos = [
            nome
            for nome, did, chave in (
                ("sala", conta.sala, conta.local_sala),
                ("abajur", conta.abajur, conta.local_abajur),
            )
            if did and chave
        ]
        self._ids = {"sala": conta.sala, "abajur": conta.abajur}
        self._chaves = {"sala": conta.local_sala, "abajur": conta.local_abajur}
        self._ips: dict[str, str] = {}
        if conta.ip_sala:
            self._ips["sala"] = conta.ip_sala
        if conta.ip_abajur:
            self._ips["abajur"] = conta.ip_abajur
        self._dev: dict[str, tinytuya.BulbDevice] = {}
        self._alvo: dict[str, HSV] = {}
        self._atual: dict[str, HSV] = {}
        self._origem: dict[str, HSV] = {}
        self._inicio: dict[str, float] = {}
        self._brilho: dict[str, float] = {}
        self.fade = FADE
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self.abrir()
        self._fio = threading.Thread(target=self._suavizar, daemon=True)
        self._fio.start()

    def abrir(self) -> None:
        self._conectar()
        if set(self._pedidos) <= set(self._dev):
            return
        por_id = self._varrer()
        for nome in self._pedidos:
            ip = por_id.get(self._ids[nome])
            if ip:
                self._ips[nome] = ip
        self._conectar()
        if not self._dev:
            raise RuntimeError("nenhuma lâmpada respondeu na rede")

    def _conectar(self) -> None:
        faltou = []
        novos: dict[str, tinytuya.BulbDevice] = {}
        for nome in self._pedidos:
            ip = self._ips.get(nome)
            if not ip:
                faltou.append(nome)
                continue
            lampada = tinytuya.BulbDevice(
                self._ids[nome],
                ip,
                self._chaves[nome],
                version=VERSAO,
                persist=True,
            )
            lampada.set_socketTimeout(3)
            estado = lampada.status()
            if not isinstance(estado, dict) or "dps" not in estado or estado.get("Error"):
                lampada.close()
                faltou.append(nome)
                continue
            self._guardar_brilho(nome, lampada, estado)
            novos[nome] = lampada
            self._ips[nome] = ip
        self._soltar()
        self._dev = novos
        if faltou and novos:
            print("sem resposta: " + ", ".join(faltou))

    def _varrer(self) -> dict[str, str]:
        por_id: dict[str, str] = {}
        for tentativa in range(3):
            achados = tinytuya.deviceScan(verbose=False, maxretry=2)
            for ip, info in achados.items():
                gid = info.get("gwId")
                if gid and ip:
                    por_id[gid] = ip
            if all(self._ids[nome] in por_id for nome in self._pedidos):
                break
            if tentativa < 2:
                time.sleep(0.4)
        return por_id

    def definir(self, sala: HSV, abajur: HSV) -> None:
        with self._trava:
            agora = time.monotonic()
            for nome, cor in (("sala", sala), ("abajur", abajur)):
                if nome in self._dev and self._alvo.get(nome) != cor:
                    self._alvo[nome] = cor
                    atual = self._atual.get(nome)
                    if atual is not None:
                        self._origem[nome] = atual
                    self._inicio[nome] = agora

    @property
    def brilhos(self) -> dict[str, float]:
        return dict(self._brilho)

    def _guardar_brilho(self, nome: str, lampada: tinytuya.BulbDevice, estado=None) -> None:
        if estado is None:
            estado = _ler_estado(lampada)
            if estado is None:
                return
        if not isinstance(estado, dict) or estado.get("Error"):
            raise RuntimeError(f"{nome} não respondeu")
        dps = estado.get("dps") or {}
        if dps.get("21") not in (None, "colour"):
            lampada.set_value(21, "colour")
            self._reenviar(nome)
        brilho = brilho_do_estado(estado)
        if brilho is None:
            return
        antes = self._brilho.get(nome)
        self._brilho[nome] = brilho
        if antes is not None and abs(antes - brilho) > 0.005:
            # Mexer no brilho pelo app mostra a cor que o app guardou: põe a da tela de volta.
            self._reenviar(nome)

    def _reenviar(self, nome: str) -> None:
        with self._trava:
            self._atual.pop(nome, None)

    def _suavizar(self) -> None:
        lido = time.monotonic()
        while not self._parar.wait(PASSO):
            envios: list[tuple[str, HSV]] = []
            with self._trava:
                agora = time.monotonic()
                for nome, alvo in self._alvo.items():
                    atual = self._atual.get(nome)
                    if atual is not None and _perto(atual, alvo):
                        continue
                    origem = self._origem.get(nome)
                    andou = (agora - self._inicio.get(nome, 0.0)) / max(self.fade, PASSO)
                    if atual is None or origem is None or andou >= 1:
                        prox = alvo
                    else:
                        prox = _interpolar(origem, alvo, _suave(andou))
                    self._atual[nome] = prox
                    envios.append((nome, HSV(prox.h, prox.s, self._brilho.get(nome, 1.0))))
            try:
                if time.monotonic() - lido >= RELER_BRILHO:
                    lido = time.monotonic()
                    for nome, lampada in list(self._dev.items()):
                        self._guardar_brilho(nome, lampada)
                if envios:
                    self._enviar(envios)
            except Exception as err:
                print(f"não enviou: {err}")
                time.sleep(1)
                try:
                    self.abrir()
                except Exception as novo:
                    print(f"não enviou: {novo}")

    def _enviar(self, envios: list[tuple[str, HSV]]) -> None:
        if len(envios) < 2:
            for nome, cor in envios:
                self._pintar(nome, cor)
            return
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda item: self._pintar(item[0], item[1]), envios))

    def fechar(self) -> None:
        self._parar.set()
        fio = getattr(self, "_fio", None)
        if fio and fio.is_alive() and threading.current_thread() is not fio:
            fio.join(timeout=1)
        self._soltar()

    def _soltar(self) -> None:
        for lampada in self._dev.values():
            try:
                lampada.close()
            except Exception:
                pass
        self._dev = {}

    def _pintar(self, nome: str, cor: HSV) -> None:
        self._dev[nome].set_value(28, controle(cor), nowait=True)


def _ler_estado(lampada: tinytuya.BulbDevice):
    # Os envios sem espera deixam respostas na fila: cada leitura tira uma, vazia e rápida.
    for _ in range(LEITURAS):
        estado = lampada.status()
        if isinstance(estado, dict) and (estado.get("Error") or "24" in (estado.get("dps") or {})):
            return estado
    return None


def controle(cor: HSV) -> str:
    # DP 28: modo (0 pula, o esmaecimento é nosso) + HHHH SSSS VVVV + brilho e temperatura do branco.
    h = round(cor.h) % 360
    s = round(min(max(cor.s, 0.0), 1.0) * 1000)
    v = round(min(max(cor.v, 0.01), 1.0) * 1000)
    return f"0{h:04x}{s:04x}{v:04x}00000000"


def brilho_do_estado(estado) -> float | None:
    # A lâmpada guarda a cor no DP 24 como HHHHSSSSVVVV em hexa, cada um de 0 a 1000.
    if not isinstance(estado, dict):
        return None
    cor = (estado.get("dps") or {}).get("24")
    if not isinstance(cor, str) or len(cor) != 12:
        return None
    try:
        brilho = int(cor[8:12], 16) / 1000
    except ValueError:
        return None
    return brilho if 0.01 < brilho <= 1.0 else None


def _interpolar(atual: HSV, alvo: HSV, avanco: float) -> HSV:
    giro = (alvo.h - atual.h + 180) % 360 - 180
    return HSV(
        (atual.h + giro * avanco) % 360,
        atual.s + (alvo.s - atual.s) * avanco,
        atual.v + (alvo.v - atual.v) * avanco,
    )


def _suave(x: float) -> float:
    return x * x * (3 - 2 * x)


def _perto(atual: HSV, alvo: HSV) -> bool:
    return distancia_matiz(atual.h, alvo.h) < 2 and abs(atual.s - alvo.s) < 0.02
