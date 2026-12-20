"""Manda a cor direto para as lâmpadas na rede de casa. A nuvem não entra aqui.

O brilho é de quem mexe na lâmpada: cada cor vai com o brilho que ela já está.

A cor vai pelo DP 28 (ajuste temporário, o mesmo do modo música): não espera resposta
e não grava na lâmpada. O DP 24 continua sendo o que o app guardou, com o brilho de lá.
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import tinytuya

from adon_luz.cor import HSV, distancia_matiz
from adon_luz.chaves import Renovador
from adon_luz.tuya import Conta

VERSAO = 3.5
# Erro do tinytuya quando a lâmpada não aceita a chave local.
CHAVE_RECUSADA = "914"
# O DP 28 só sabe pular ou esmaecer no tempo da lâmpada: a duração do esmaecimento
# vem daqui, um passo a cada PASSO segundos.
PASSO = 0.11
FADE = 2.0
# Relê o brilho mudado no app ou no controle. Também confere se a conexão segue viva,
# porque o DP 28 não espera resposta.
RELER_BRILHO = 2.0
RETENTAR = 10.0
# Primeira tentativa depois de uma queda: a lâmpada leva um instante para soltar a conexão.
RETENTAR_JA = 1.0
# O padrão do tinytuya (5 tentativas com 5 s entre elas) parava as duas lâmpadas por meio minuto.
TENTATIVAS = 2
ESPERA_TENTATIVA = 0.5
# Leituras seguidas sem resposta até dar a conexão por perdida.
MUDAS_MAX = 3
FALHAS_PARA_VARRER = 6
# Tela preta: desce a quase nada devagar e volta rápido quando a imagem volta.
ESCURECER = 1.2
CLAREAR = 0.4
LEITURAS = 40


class LuzLocal:
    def __init__(self, conta: Conta, memoria: Path | None = None, renovador: Renovador | None = None):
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
        self._memoria = memoria
        self._renovador = renovador
        self._recusadas: set[str] = set()
        self._falhas: dict[str, int] = {}
        self._ips: dict[str, str] = self._lembrados()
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
        self.escuro = False
        self._fator = 1.0
        self._apagadas: set[str] = set()
        self._mudas: dict[str, int] = {}
        self._tentar_em = 0.0
        self._volta: threading.Thread | None = None
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self.abrir()
        self._fio = threading.Thread(target=self._suavizar, daemon=True)
        self._fio.start()

    def abrir(self) -> None:
        self._conectar()
        if set(self._pedidos) <= set(self._dev):
            return
        if self._renovar():
            self._conectar()
            if set(self._pedidos) <= set(self._dev):
                return
        por_id = self._varrer()
        for nome in self._pedidos:
            ip = por_id.get(self._ids[nome])
            if ip:
                self._ips[nome] = ip
        self._conectar()
        if set(self._pedidos) > set(self._dev) and self._renovar():
            self._conectar()
        if not self._dev:
            if self._recusadas:
                raise RuntimeError("chave recusada: " + ", ".join(sorted(self._recusadas)))
            raise RuntimeError("nenhuma lâmpada respondeu na rede")

    def _renovar(self) -> bool:
        """Troca a chave das lâmpadas que recusaram a salva. Diz se alguma mudou."""
        mudou = False
        for nome in list(self._recusadas):
            nova = self._renovador.buscar(nome) if self._renovador else None
            if nova:
                self._chaves[nome] = nova
                mudou = True
        return mudou

    def _conectar(self) -> None:
        faltou = []
        novos: dict[str, tinytuya.BulbDevice] = {}
        self._soltar()
        for nome in self._pedidos:
            lampada = self._ligar(nome)
            if lampada is None:
                faltou.append(nome)
            else:
                novos[nome] = lampada
        self._dev = novos
        self._guardar_ips()
        if faltou and novos:
            print("sem resposta: " + ", ".join(faltou))

    def _ligar(self, nome: str) -> tinytuya.BulbDevice | None:
        ip = self._ips.get(nome)
        if not ip:
            return None
        lampada = tinytuya.BulbDevice(
            self._ids[nome],
            ip,
            self._chaves[nome],
            version=VERSAO,
            persist=True,
            connection_retry_limit=TENTATIVAS,
            connection_retry_delay=ESPERA_TENTATIVA,
        )
        lampada.set_socketTimeout(3)
        estado = lampada.status()
        if not isinstance(estado, dict) or "dps" not in estado or estado.get("Error"):
            if isinstance(estado, dict) and str(estado.get("Err")) == CHAVE_RECUSADA:
                self._recusadas.add(nome)
            else:
                self._recusadas.discard(nome)
            lampada.close()
            return None
        self._recusadas.discard(nome)
        if self._renovador:
            self._renovador.confirmar(nome)
        self._guardar_brilho(nome, lampada, estado)
        return lampada

    def _completar(self) -> None:
        # A lâmpada só aceita uma conexão local: logo depois de outro programa soltar a
        # dele, ela ainda recusa. Tenta de novo de tempos em tempos.
        if any(nome not in self._dev and nome not in self._ips for nome in self._pedidos):
            por_id = self._varrer()
            for nome in self._pedidos:
                ip = por_id.get(self._ids[nome])
                if ip:
                    self._ips[nome] = ip
        for nome in self._pedidos:
            if nome in self._dev:
                continue
            lampada = self._ligar(nome)
            if lampada is None and nome in self._recusadas and self._renovar():
                lampada = self._ligar(nome)
            if lampada is None:
                self._falhas[nome] = self._falhas.get(nome, 0) + 1
                if self._falhas[nome] % FALHAS_PARA_VARRER == 0:
                    # O IP lembrado pode ter mudado: na próxima, procura na rede.
                    self._ips.pop(nome, None)
                continue
            self._falhas.pop(nome, None)
            with self._trava:
                if self._parar.is_set():
                    lampada.close()
                    return
                self._dev[nome] = lampada
                # Manda a cor de agora, mesmo que ela não tenha mudado durante a queda.
                self._atual.pop(nome, None)
            self._guardar_ips()
            print(f"{nome} voltou")

    def _perder(self, nome: str, motivo: object) -> None:
        """Solta só a lâmpada que falhou. A outra continua pintando."""
        with self._trava:
            lampada = self._dev.pop(nome, None)
            self._atual.pop(nome, None)
            self._mudas.pop(nome, None)
            self._tentar_em = time.monotonic() + RETENTAR_JA
        if lampada is None:
            return
        print(f"{time.strftime('%H:%M:%S')} {nome} caiu: {motivo}")
        try:
            lampada.close()
        except Exception:
            pass

    def _chamar_de_volta(self) -> None:
        # Em outro fio: procurar uma lâmpada na rede demora e não pode parar a que está boa.
        if set(self._pedidos) <= set(self._dev) or time.monotonic() < self._tentar_em:
            return
        if self._volta and self._volta.is_alive():
            return
        self._tentar_em = time.monotonic() + RETENTAR

        def tentar() -> None:
            try:
                self._completar()
            except Exception as err:
                print(f"não reconectou: {err}")

        self._volta = threading.Thread(target=tentar, daemon=True)
        self._volta.start()

    @property
    def problema(self) -> str | None:
        """O que impede a cor de chegar a alguma lâmpada, para mostrar no aplicativo."""
        fora = [n for n in self._pedidos if n not in self._dev]
        if fora:
            return "sem resposta: " + ", ".join(fora)
        apagadas = [n for n in self._pedidos if n in self._apagadas]
        return "desligada no app: " + ", ".join(apagadas) if apagadas else None

    def _lembrados(self) -> dict[str, str]:
        # A lâmpada ocupada não se anuncia na rede: sem o IP de antes, não dá para voltar a ela.
        if not self._memoria:
            return {}
        try:
            salvos = json.loads(self._memoria.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(salvos, dict):
            return {}
        return {n: ip for n, ip in salvos.items() if n in self._pedidos and isinstance(ip, str)}

    def _guardar_ips(self) -> None:
        if not self._memoria:
            return
        ips = {n: self._ips[n] for n in self._dev if n in self._ips}
        try:
            antes = json.loads(self._memoria.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            antes = {}
        if isinstance(antes, dict):
            ips = {**{n: ip for n, ip in antes.items() if isinstance(ip, str)}, **ips}
        try:
            self._memoria.write_text(json.dumps(ips), encoding="utf-8")
        except OSError:
            pass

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
                if nome in self._pedidos and self._alvo.get(nome) != cor:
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
                self._mudas[nome] = self._mudas.get(nome, 0) + 1
                if self._mudas[nome] >= MUDAS_MAX:
                    raise RuntimeError("não devolve o estado")
                return
            self._mudas.pop(nome, None)
        if not isinstance(estado, dict) or estado.get("Error"):
            raise RuntimeError("não respondeu")
        dps = estado.get("dps") or {}
        if dps.get("20") is False:
            self._apagadas.add(nome)
        elif nome in self._apagadas:
            self._apagadas.discard(nome)
            self._reenviar(nome)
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
                fator = _aproximar(self._fator, 0.0 if self.escuro else 1.0)
                mudou_fator = fator != self._fator
                self._fator = fator
                for nome, alvo in self._alvo.items():
                    if nome not in self._dev:
                        continue
                    atual = self._atual.get(nome)
                    if atual is not None and _perto(atual, alvo):
                        if not mudou_fator:
                            continue
                        prox = atual
                    else:
                        origem = self._origem.get(nome)
                        andou = (agora - self._inicio.get(nome, 0.0)) / max(self.fade, PASSO)
                        if atual is None or origem is None or andou >= 1:
                            prox = alvo
                        else:
                            prox = _interpolar(origem, alvo, _suave(andou))
                    self._atual[nome] = prox
                    brilho = self._brilho.get(nome, 1.0) * _suave(fator)
                    envios.append((nome, HSV(prox.h, prox.s, brilho)))
            self._chamar_de_volta()
            if time.monotonic() - lido >= RELER_BRILHO:
                lido = time.monotonic()
                for nome, lampada in list(self._dev.items()):
                    try:
                        self._guardar_brilho(nome, lampada)
                    except Exception as err:
                        self._perder(nome, err)
            self._enviar(envios)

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
        with self._trava:
            soltas, self._dev = self._dev, {}
        for lampada in soltas.values():
            try:
                lampada.close()
            except Exception:
                pass

    def _pintar(self, nome: str, cor: HSV) -> None:
        lampada = self._dev.get(nome)
        if lampada is None:
            return
        try:
            resposta = lampada.set_value(28, controle(cor), nowait=True)
        except Exception as err:
            self._perder(nome, err)
            return
        # Sem espera não há confirmação, mas a falha de conexão volta como dicionário.
        if isinstance(resposta, dict) and resposta.get("Error"):
            self._perder(nome, resposta["Error"])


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


def _aproximar(fator: float, alvo: float) -> float:
    passo = PASSO / (ESCURECER if alvo < fator else CLAREAR)
    if abs(alvo - fator) <= passo:
        return alvo
    return fator + passo if alvo > fator else fator - passo


def _suave(x: float) -> float:
    return x * x * (3 - 2 * x)


def _perto(atual: HSV, alvo: HSV) -> bool:
    return distancia_matiz(atual.h, alvo.h) < 2 and abs(atual.s - alvo.s) < 0.02
