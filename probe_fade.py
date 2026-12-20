import sys
import time
from pathlib import Path

sys.path.insert(0, r"C:\Users\adona\adon-luz")
import tinytuya
from adon_luz.__main__ import ler_conta

conta = ler_conta(Path(r"C:\Users\adona\adon-luz\.env.local"))
lampada = tinytuya.BulbDevice(conta.sala, conta.ip_sala, conta.local_sala, version=3.5, persist=True)
lampada.set_socketTimeout(4)
lampada.status()

def ler(rotulo):
    estado = lampada.status() or {}
    dps = estado.get("dps") or {}
    print(rotulo, "modo", dps.get("21"), "cor", dps.get("24"), "extra", {k: dps[k] for k in dps if k not in ("20", "21", "22", "23", "24", "25", "26")})

ler("antes")
print("modo music", lampada.set_mode("music"))
time.sleep(0.4)
ler("depois do modo")
print("dp28", lampada.set_value(28, "1000003e803e8"))
time.sleep(0.8)
ler("depois do dp28")
print("dp27", lampada.set_value(27, "1000003e803e8"))
time.sleep(0.8)
ler("depois do dp27")
lampada.set_mode("colour")
lampada.set_hsv(0.66, 1, 1)
lampada.close()
