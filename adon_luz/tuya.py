"""Nuvem Tuya. A chave fica no .env.local desta pasta, não no código."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from adon_luz.cor import HSV, montar_comandos

REGIOES = {
    "us": "https://openapi.tuyaus.com",
    "ueaz": "https://openapi-ueaz.tuyaus.com",
    "eu": "https://openapi.tuyaeu.com",
    "weaz": "https://openapi-weaz.tuyaeu.com",
    "cn": "https://openapi.tuyacn.com",
    "in": "https://openapi.tuyain.com",
}


@dataclass
class Conta:
    regiao: str
    access_id: str
    access_secret: str
    sala: str
    abajur: str
    local_sala: str = ""
    local_abajur: str = ""
    ip_sala: str = ""
    ip_abajur: str = ""


class Tuya:
    def __init__(self, conta: Conta):
        self.conta = conta
        self._token = ""
        self._expira = 0.0
        self._funcoes: dict[str, list[str]] = {}

    def pintar(self, sala: HSV, abajur: HSV) -> None:
        access = self._token_valido()
        alvos: list[tuple[str, HSV]] = []
        if self.conta.sala:
            self._codigos(self.conta.sala, access)
            alvos.append((self.conta.sala, sala))
        if self.conta.abajur:
            self._codigos(self.conta.abajur, access)
            alvos.append((self.conta.abajur, abajur))
        if len(alvos) < 2:
            for device_id, cor in alvos:
                self._enviar(device_id, cor, access)
            return
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda alvo: self._enviar(alvo[0], alvo[1], access), alvos))

    def chave_local(self, device_id: str) -> str:
        r = self._chamar("GET", f"/v1.0/devices/{device_id}", None, self._token_valido())
        return (r or {}).get("local_key") or ""

    def _enviar(self, device_id: str, cor: HSV, access: str) -> None:
        commands = montar_comandos(self._codigos(device_id, access), cor)
        if not commands:
            raise RuntimeError("lâmpada sem comando de cor")
        self._chamar("POST", f"/v1.0/devices/{device_id}/commands", {"commands": commands}, access)

    def _codigos(self, device_id: str, access: str) -> list[str]:
        salvo = self._funcoes.get(device_id)
        if salvo is not None:
            return salvo
        r = self._chamar("GET", f"/v1.0/devices/{device_id}/functions", None, access)
        lista = [f["code"] for f in (r or {}).get("functions") or []]
        self._funcoes[device_id] = lista
        return lista

    def _token_valido(self) -> str:
        if self._token and self._expira > time.time() + 60:
            return self._token
        r = self._chamar("GET", "/v1.0/token?grant_type=1", None, "")
        self._token = r["access_token"]
        self._expira = time.time() + r["expire_time"]
        return self._token

    def _chamar(self, method: str, path: str, body: dict | None, access: str):
        texto = "" if body is None else json.dumps(body, separators=(",", ":"))
        t = str(int(time.time() * 1000))
        sign = _assinar(self.conta.access_secret, self.conta.access_id, access, t, method, path, texto)
        headers = {
            "client_id": self.conta.access_id,
            "t": t,
            "sign_method": "HMAC-SHA256",
            "sign": sign,
        }
        if access:
            headers["access_token"] = access
        if texto:
            headers["Content-Type"] = "application/json"
        base = REGIOES.get(self.conta.regiao, REGIOES["us"])
        req = urllib.request.Request(base + path, data=texto.encode() if texto else None, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=8) as res:
                payload = json.loads(res.read().decode())
        except urllib.error.HTTPError as err:
            detalhe = err.read().decode(errors="replace")
            raise RuntimeError(detalhe or f"Tuya {err.code}") from err
        if payload.get("success") is False:
            raise RuntimeError(payload.get("msg") or "Tuya recusou")
        return payload.get("result")


def _assinar(secret: str, access_id: str, access_token: str, t: str, method: str, path: str, body: str) -> str:
    string_to_sign = "\n".join([method, hashlib.sha256(body.encode()).hexdigest(), "", path])
    msg = (access_id + access_token + t + string_to_sign).encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest().upper()
