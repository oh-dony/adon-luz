"""Controle pelo celular: uma página servida na rede de casa.

O celular pede um PIN, o PC mostra no aviso do Windows (e no menu do ícone), e a
partir daí o celular guarda um token. Só responde a endereços da rede local.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from adon_luz.cor import HSV, hsv_to_rgb
from adon_luz.ritmo import PRESETS, posicao_de

PORTA = 8787
CORPO_MAX = 1024


def endereco() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.0.1", 9))
            ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    return f"http://{ip}:{PORTA}"


def _hex(cor: HSV) -> str:
    c = hsv_to_rgb(HSV(cor.h, max(cor.s, 0.0), 1.0))
    return f"#{c.r:02x}{c.g:02x}{c.b:02x}"


def _da_rede_local(ip: str) -> bool:
    try:
        endereco_ip = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return endereco_ip.is_private or endereco_ip.is_loopback


def retrato(estado) -> dict:
    ritmo = estado.ritmo
    return {
        "texto": estado.texto,
        "pausado": estado.pausado,
        "preset": estado.preset,
        "posicao": round(estado.posicao, 3),
        "ritmo": {
            "nome": ritmo.nome,
            "janela": round(ritmo.janela, 1),
            "intervalo": round(ritmo.intervalo, 1),
            "histerese": round(ritmo.histerese),
            "fade": round(ritmo.fade, 1),
            "saturacao": round(ritmo.saturacao, 2),
        },
        "presets": {nome: {"nome": r.nome, "posicao": round(posicao_de(r), 3)} for nome, r in PRESETS.items()},
        "sala": _hex(estado.cores[0]) if estado.cores else None,
        "abajur": _hex(estado.cores[1]) if estado.cores else None,
        "brilho": {nome: round(b * 100) for nome, b in estado.brilhos.items()},
    }


def criar(estado, porta: int = PORTA) -> ThreadingHTTPServer:
    class Pedido(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def _responder(self, corpo: bytes, tipo: str, codigo: int = 200) -> None:
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def _json(self, dados, codigo: int = 200) -> None:
            self._responder(json.dumps(dados).encode(), "application/json", codigo)

        def _liberado(self) -> bool:
            if not _da_rede_local(self.client_address[0]):
                self._json({"erro": "fora da rede de casa"}, 403)
                return False
            return True

        def _autorizado(self) -> bool:
            if estado.token_valido(self.headers.get("X-Token")):
                return True
            self._json({"erro": "precisa parear"}, 401)
            return False

        def do_GET(self) -> None:
            if not self._liberado():
                return
            if self.path == "/estado":
                if self._autorizado():
                    self._json(retrato(estado))
            elif self.path == "/manifest.json":
                self._responder(MANIFESTO.encode(), "application/manifest+json")
            elif self.path == "/icone.svg":
                self._responder(ICONE.encode(), "image/svg+xml")
            elif self.path in ("/", "/index.html"):
                self._responder(PAGINA.encode(), "text/html; charset=utf-8")
            else:
                self._json({"erro": "não existe"}, 404)

        def do_POST(self) -> None:
            if not self._liberado():
                return
            try:
                tamanho = int(self.headers.get("Content-Length") or 0)
                if tamanho > CORPO_MAX:
                    raise ValueError("grande demais")
                pedido = json.loads(self.rfile.read(tamanho) or b"{}")
                if not isinstance(pedido, dict):
                    raise ValueError("esperava um objeto")
            except ValueError:
                self._json({"erro": "pedido inválido"}, 400)
                return

            if self.path == "/parear":
                if "pin" not in pedido:
                    estado.pedir_pin()
                    self._json({"pin": "mostrado no PC"})
                    return
                token = estado.parear(str(pedido["pin"]))
                if token is None:
                    self._json({"erro": "PIN errado ou vencido"}, 403)
                else:
                    self._json({"token": token})
                return

            if not self._autorizado():
                return
            try:
                if self.path == "/preset":
                    estado.escolher_preset(str(pedido["preset"]))
                elif self.path == "/velocidade":
                    estado.ajustar_velocidade(float(pedido["posicao"]))
                elif self.path == "/pausar":
                    estado.pausar(bool(pedido["pausado"]))
                else:
                    self._json({"erro": "não existe"}, 404)
                    return
            except (KeyError, ValueError, TypeError):
                self._json({"erro": "pedido inválido"}, 400)
                return
            self._json(retrato(estado))

    servidor = ThreadingHTTPServer(("0.0.0.0", porta), Pedido)
    servidor.daemon_threads = True
    return servidor


def iniciar(estado, porta: int = PORTA) -> ThreadingHTTPServer:
    servidor = criar(estado, porta)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    print(f"no celular: {endereco()}")
    return servidor


ICONE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="14" fill="#111"/>
<path d="M32 10a22 22 0 0 0 0 44z" fill="#ff7a29"/>
<path d="M32 10a22 22 0 0 1 0 44z" fill="#2a6bff"/>
</svg>"""

MANIFESTO = json.dumps(
    {
        "name": "Adon Luz",
        "short_name": "Adon Luz",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0e0e12",
        "theme_color": "#0e0e12",
        "icons": [{"src": "/icone.svg", "sizes": "any", "type": "image/svg+xml"}],
    }
)

PAGINA = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0e0e12">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<link rel="manifest" href="/manifest.json">
<link rel="icon" href="/icone.svg">
<title>Adon Luz</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body { margin: 0; min-height: 100vh; font-family: system-ui, -apple-system, sans-serif;
         background: #0e0e12; color: #eee; padding: max(20px, env(safe-area-inset-top)) 20px 28px; }
  main, #parear { display: flex; flex-direction: column; gap: 22px; max-width: 480px; margin: 0 auto; }
  [hidden] { display: none !important; }
  header { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  h1 { font-size: 20px; margin: 0; font-weight: 650; }
  #conexao { font-size: 13px; color: #9a9aa8; display: flex; align-items: center; gap: 6px; }
  #conexao::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: #555; }
  #conexao.ok::before { background: #3ecf6e; }
  #conexao.erro::before { background: #ff5a5a; }
  .lampadas { display: flex; gap: 12px; }
  .lampada { flex: 1; height: 100px; border-radius: 18px; background: #26262e; padding: 10px 12px;
             display: flex; flex-direction: column; justify-content: flex-end; transition: background 1.5s ease; }
  .lampada b { font-size: 14px; color: #ddd; }
  .lampada span { font-size: 12px; color: #9a9aa8; }
  .lampada.acesa b { color: rgba(0,0,0,.72); }
  .lampada.acesa span { color: rgba(0,0,0,.6); }
  #situacao { font-size: 14px; color: #9a9aa8; text-align: center; margin-top: -10px; }
  .presets { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  button { font: inherit; font-size: 16px; font-weight: 600; border: 0; border-radius: 16px;
           padding: 16px 8px; background: #1d1d24; color: #eee; }
  button.ativo { background: #ff7a29; color: #111; }
  .rotulo { display: flex; justify-content: space-between; align-items: baseline; }
  .rotulo b { font-size: 16px; }
  .rotulo span { font-size: 14px; color: #ff9a5a; font-weight: 600; }
  input[type=range] { width: 100%; height: 44px; accent-color: #ff7a29; margin: 4px 0 0; }
  .extremos { display: flex; justify-content: space-between; font-size: 13px; color: #9a9aa8; margin-top: -6px; }
  .detalhes { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 16px; font-size: 14px;
              color: #9a9aa8; background: #16161c; border-radius: 16px; padding: 14px 16px; }
  .detalhes b { color: #eee; font-weight: 600; }
  #pausar { padding: 18px; font-size: 17px; }
  #pausar.pausado { background: #2a6bff; color: #fff; }
  #parear p { color: #9a9aa8; line-height: 1.5; margin: 0; }
  #pin { font: inherit; font-size: 40px; letter-spacing: 12px; text-align: center; padding: 14px;
         border-radius: 16px; border: 1px solid #333; background: #16161c; color: #eee; width: 100%; }
  #aviso { color: #ff8a8a; font-size: 14px; min-height: 20px; text-align: center; }
</style>
</head>
<body>

<section id="parear" hidden>
  <header><h1>Adon Luz</h1></header>
  <p>Para controlar as luzes daqui, digite o PIN que apareceu no PC (aviso do Windows ou no ícone perto do relógio).</p>
  <button id="pedirPin">Mostrar PIN no PC</button>
  <input id="pin" inputmode="numeric" maxlength="4" placeholder="0000" autocomplete="one-time-code">
  <button id="enviarPin">Parear</button>
  <div id="aviso"></div>
</section>

<main id="painel" hidden>
  <header><h1>Adon Luz</h1><span id="conexao">conectando</span></header>

  <div class="lampadas">
    <div class="lampada" id="sala"><b>Sala</b><span id="brilhoSala"></span></div>
    <div class="lampada" id="abajur"><b>Abajur</b><span id="brilhoAbajur"></span></div>
  </div>
  <div id="situacao"></div>

  <div class="presets" id="presets"></div>

  <div>
    <div class="rotulo"><b>Velocidade</b><span id="nome"></span></div>
    <input type="range" id="velocidade" min="0" max="1000" step="1">
    <div class="extremos"><span>calmo</span><span>rápido</span></div>
  </div>

  <div class="detalhes">
    <div>troca no mínimo a cada <b id="intervalo"></b></div>
    <div>esmaece em <b id="fade"></b></div>
    <div>decide olhando <b id="janela"></b></div>
    <div>só troca acima de <b id="histerese"></b></div>
  </div>

  <button id="pausar">Pausar</button>
</main>

<script>
const $ = id => document.getElementById(id);
const num = (x, u) => String(x).replace(".", ",") + u;
let token = localStorage.getItem("adonLuzToken");
let mexendo = false, envio = null, pausado = false, falhas = 0;

function mostrarTela() {
  $("parear").hidden = !!token;
  $("painel").hidden = !token;
}

async function api(caminho, corpo) {
  const opcoes = { headers: { "X-Token": token || "" } };
  if (corpo !== undefined) { opcoes.method = "POST"; opcoes.body = JSON.stringify(corpo); }
  const r = await fetch(caminho, opcoes);
  if (r.status === 401) { token = null; localStorage.removeItem("adonLuzToken"); mostrarTela(); throw new Error("parear"); }
  return r.json();
}

function conexao(ok) {
  falhas = ok ? 0 : falhas + 1;
  const el = $("conexao");
  el.className = ok ? "ok" : (falhas > 1 ? "erro" : "");
  el.textContent = ok ? "conectado" : (falhas > 1 ? "sem resposta do PC" : "conectando");
}

function montarPresets(presets) {
  if ($("presets").childElementCount) return;
  for (const [id, p] of Object.entries(presets)) {
    const b = document.createElement("button");
    b.textContent = p.nome; b.dataset.preset = id;
    b.onclick = () => mandar("/preset", { preset: id });
    $("presets").appendChild(b);
  }
}

function aplicar(e) {
  conexao(true);
  montarPresets(e.presets);
  $("sala").style.background = e.sala || "#26262e";
  $("abajur").style.background = e.abajur || "#26262e";
  $("sala").classList.toggle("acesa", !!e.sala);
  $("abajur").classList.toggle("acesa", !!e.abajur);
  $("situacao").textContent = e.texto;
  $("brilhoSala").textContent = e.brilho.sala != null ? "brilho " + e.brilho.sala + "%" : "";
  $("brilhoAbajur").textContent = e.brilho.abajur != null ? "brilho " + e.brilho.abajur + "%" : "";
  document.querySelectorAll("[data-preset]").forEach(b => b.classList.toggle("ativo", b.dataset.preset === e.preset));
  $("nome").textContent = e.ritmo.nome;
  $("intervalo").textContent = num(e.ritmo.intervalo, " s");
  $("fade").textContent = num(e.ritmo.fade, " s");
  $("janela").textContent = num(e.ritmo.janela, " s");
  $("histerese").textContent = e.ritmo.histerese + "°";
  if (!mexendo) $("velocidade").value = Math.round(e.posicao * 1000);
  pausado = e.pausado;
  $("pausar").textContent = pausado ? "Voltar a pintar" : "Pausar";
  $("pausar").classList.toggle("pausado", pausado);
}

async function mandar(caminho, corpo) {
  try { aplicar(await api(caminho, corpo)); } catch (e) { if (e.message !== "parear") conexao(false); }
}

async function atualizar() {
  if (!token) return;
  try { aplicar(await api("/estado")); } catch (e) { if (e.message !== "parear") conexao(false); }
}

$("velocidade").addEventListener("input", () => {
  mexendo = true;
  clearTimeout(envio);
  envio = setTimeout(() => mandar("/velocidade", { posicao: $("velocidade").value / 1000 }), 200);
});
$("velocidade").addEventListener("change", () => {
  clearTimeout(envio);
  mandar("/velocidade", { posicao: $("velocidade").value / 1000 }).then(() => { mexendo = false; });
});
$("pausar").onclick = () => mandar("/pausar", { pausado: !pausado });

$("pedirPin").onclick = async () => {
  try { await api("/parear", {}); $("aviso").textContent = "PIN mostrado no PC. Vale por 2 minutos."; $("pin").focus(); }
  catch { $("aviso").textContent = "Sem resposta do PC."; }
};
$("enviarPin").onclick = async () => {
  try {
    const r = await api("/parear", { pin: $("pin").value.trim() });
    if (r.token) { token = r.token; localStorage.setItem("adonLuzToken", token); $("aviso").textContent = ""; mostrarTela(); atualizar(); }
    else { $("aviso").textContent = "PIN errado ou vencido. Peça outro."; }
  } catch { $("aviso").textContent = "Sem resposta do PC."; }
};

mostrarTela();
atualizar();
setInterval(atualizar, 1000);
</script>
</body>
</html>
"""
