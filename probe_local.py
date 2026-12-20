import sys
from pathlib import Path

sys.path.insert(0, r"C:\Users\adona\adon-luz")
import tinytuya
from adon_luz.__main__ import ler_conta

conta = ler_conta(Path(r"C:\Users\adona\adon-luz\.env.local"))
pares = (
    ("sala", "192.168.0.3", conta.sala, conta.local_sala),
    ("abajur", "192.168.0.2", conta.abajur, conta.local_abajur),
)
for nome, ip, did, chave in pares:
    if not chave:
        print(nome, "sem chave")
        continue
    lampada = tinytuya.BulbDevice(did, ip, chave, version=3.5, persist=False)
    lampada.set_socketTimeout(4)
    estado = lampada.status()
    ok = isinstance(estado, dict) and "dps" in estado and not estado.get("Error")
    print(nome, ip, "ok" if ok else estado.get("Error", estado.get("Err", "falhou")))
    lampada.close()
