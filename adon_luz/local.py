"""Manda a cor direto para as lâmpadas na rede de casa. A nuvem não entra aqui."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import tinytuya

from adon_luz.cor import HSV, distancia_matiz
from adon_luz.tuya import Conta

VERSAO = 3.5
PASSO = 0.07
AVANCO = 0.45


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
        self._apagadas = False
        self._geracao = 0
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
            try:
                _exigir(lampada.set_brightness_percentage(100))
            except Exception:
                pass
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
            voltou = self._apagadas
            self._apagadas = False
            self._geracao += 1
            if "sala" in self._dev:
                self._alvo["sala"] = sala
            if "abajur" in self._dev:
                self._alvo["abajur"] = abajur
        if voltou:
            self._chamar("turn_on")

    def desligar(self) -> None:
        with self._trava:
            self._geracao += 1
            self._apagadas = True
            self._alvo.clear()
            self._atual.clear()
        self._chamar("turn_off")

    def _suavizar(self) -> None:
        while not self._parar.wait(PASSO):
            with self._trava:
                if self._apagadas:
                    continue
                geracao = self._geracao
                alvos = dict(self._alvo)
            calculados: list[tuple[str, HSV]] = []
            for nome, alvo in alvos.items():
                atual = self._atual.get(nome)
                if atual is not None and _perto(atual, alvo):
                    continue
                prox = alvo if atual is None else _interpolar(atual, alvo, AVANCO)
                calculados.append((nome, prox))
            if not calculados:
                continue
            with self._trava:
                if self._apagadas or self._geracao != geracao:
                    continue
                for nome, prox in calculados:
                    self._atual[nome] = prox
            try:
                self._enviar(calculados)
            except Exception as err:
                print(f"não enviou: {err}")
                time.sleep(1)
                try:
                    self.abrir()
                except Exception as novo:
                    print(f"não enviou: {novo}")

    def _chamar(self, metodo: str) -> None:
        nomes = list(self._dev)
        if not nomes:
            return

        def um(nome: str) -> None:
            _exigir(getattr(self._dev[nome], metodo)())

        try:
            if len(nomes) < 2:
                um(nomes[0])
                return
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(um, nomes))
        except Exception as err:
            print(f"não enviou: {err}")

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
        resposta = self._dev[nome].set_hsv(cor.h / 360.0, min(cor.s, 1.0), min(cor.v, 1.0))
        _exigir(resposta)


def _interpolar(atual: HSV, alvo: HSV, avanco: float) -> HSV:
    giro = (alvo.h - atual.h + 180) % 360 - 180
    return HSV(
        (atual.h + giro * avanco) % 360,
        atual.s + (alvo.s - atual.s) * avanco,
        atual.v + (alvo.v - atual.v) * avanco,
    )


def _perto(atual: HSV, alvo: HSV) -> bool:
    return (
        distancia_matiz(atual.h, alvo.h) < 2
        and abs(atual.s - alvo.s) < 0.02
        and abs(atual.v - alvo.v) < 0.02
    )


def _exigir(resposta) -> None:
    if isinstance(resposta, dict) and (resposta.get("Error") or resposta.get("Err")):
        raise RuntimeError(str(resposta.get("Error") or resposta.get("Err")))
