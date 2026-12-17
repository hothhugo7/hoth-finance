"""Tira os prints do app (docs/prints) a partir da demonstração, com o Edge sem janela.

    .venv\\Scripts\\python.exe scripts\\gerar_demo_banco.py <senha>
    .venv\\Scripts\\python.exe -m hoth.web.servidor --sem-navegador --porta 8799 --config Demo\\hoth_demo_banco.json
    .venv\\Scripts\\python.exe scripts\\capturar_prints.py --url http://127.0.0.1:8799 --senha <senha>

Fala com o Edge pelo Chrome DevTools Protocol com um cliente WebSocket mínimo (só biblioteca padrão): entra com o
usuário da demonstração, abre cada tela em 1600×1000 (densidade 1,25), espera o conteúdo parar de mudar e recusa a
tela se ela mostrar erro. Cada print sai em WebP com 960 e 1920 px de largura; a Visão Executiva também vira o cartão
de compartilhamento do site (docs/site/og.png, 1200×630).
"""
import argparse
import base64
import io
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
LARGURA, ALTURA, DENSIDADE = 1600, 1000, 1.25
VARIANTES = (960, 1920)
EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
MARCAS_DE_ERRO = ("aviso-erro", "central-erro", "entrada-erro")
# A pasta do mês da demonstração aparece na tela de Relatórios do mês: no print vira a pasta de rede que a loja usa
# (como na instalação real), sem o caminho do computador que gerou a demonstração.
PASTA_DEMO = r"[A-Za-z]:\\[^<>\n\"]*?\\Fechamento Financeiro"
PASTA_REDE = r"\\servidor\financeiro"
CAMINHO_LOCAL = r"[A-Za-z]:\\Users\\"


@dataclass(frozen=True)
class Tela:
    nome: str
    rota: str
    seletor: str = "main.conteudo"
    tema: str = "escuro"


TELAS = [
    Tela("entrada", "#/", "#entrada-titulo"),
    Tela("painel", "#/painel"),
    Tela("visao-executiva", "#/dashboard"),
    Tela("visao-executiva-claro", "#/dashboard", tema="claro"),
    Tela("kpis", "#/kpis"),
    Tela("orcado", "#/kpis/orcado"),
    Tela("setores", "#/kpis/setores"),
    Tela("orcamento", "#/projecoes/orcamento"),
    Tela("dre-manual", "#/projecoes/manual"),
    Tela("dre", "#/dre"),
    Tela("dfc", "#/dfc"),
    Tela("central", "#/central", ".central-meta"),                 # só aparece com relatório importado
    Tela("pagar", "#/pagar", ".cp-hoje .cp-lista li"),             # o erro do CP é um cartão comum
    Tela("malote", "#/malote"),
    Tela("historico", "#/config/historico"),
    Tela("usuarios", "#/config/usuarios", ".tabela-usuarios tbody tr"),  # idem
    Tela("importar", "#/importar"),
]


# ---------------------------------------------------------------- WebSocket mínimo (RFC 6455)

def quadro(texto: str) -> bytes:
    """Quadro de texto, final e mascarado (todo quadro do cliente vai mascarado)."""
    dados = texto.encode("utf-8")
    n = len(dados)
    cab = bytes([0x81])
    if n < 126:
        cab += bytes([0x80 | n])
    elif n < 1 << 16:
        cab += bytes([0x80 | 126]) + struct.pack(">H", n)
    else:
        cab += bytes([0x80 | 127]) + struct.pack(">Q", n)
    mascara = os.urandom(4)
    return cab + mascara + bytes(b ^ mascara[i % 4] for i, b in enumerate(dados))


def ler_quadro(dados: bytes) -> tuple[str, int] | None:
    """Uma mensagem do servidor (sem máscara; junta os fragmentos até o quadro final): (texto, bytes usados), ou None
    se ainda faltam bytes."""
    pos, partes = 0, []
    while True:
        if len(dados) < pos + 2:
            return None
        b0, b1 = dados[pos], dados[pos + 1]
        n, p = b1 & 0x7F, pos + 2
        if n == 126:
            if len(dados) < p + 2:
                return None
            n, p = struct.unpack(">H", dados[p:p + 2])[0], p + 2
        elif n == 127:
            if len(dados) < p + 8:
                return None
            n, p = struct.unpack(">Q", dados[p:p + 8])[0], p + 8
        if b1 & 0x80:
            p += 4          # servidor não mascara; se mascarar, a máscara é pulada (não acontece com o Edge)
        if len(dados) < p + n:
            return None
        if b0 & 0x0F in (0x0, 0x1):
            partes.append(dados[p:p + n])
        pos = p + n
        if b0 & 0x80:
            return b"".join(partes).decode("utf-8"), pos


class Cdp:
    def __init__(self, url_ws: str):
        u = urlparse(url_ws)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=60)
        chave = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {chave}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            resp += self.sock.recv(4096)
        cab, _, self.buf = resp.partition(b"\r\n\r\n")
        if b" 101 " not in cab.split(b"\r\n")[0]:
            raise RuntimeError(f"o Edge recusou a conexão: {cab[:80]!r}")
        self.n = 0

    def _receber(self) -> dict:
        while True:
            r = ler_quadro(self.buf)
            if r:
                texto, usados = r
                self.buf = self.buf[usados:]
                return json.loads(texto)
            pedaco = self.sock.recv(1 << 20)
            if not pedaco:
                raise RuntimeError("o Edge fechou a conexão")
            self.buf += pedaco

    def chamar(self, metodo: str, **params) -> dict:
        self.n += 1
        self.sock.sendall(quadro(json.dumps({"id": self.n, "method": metodo, "params": params})))
        while True:
            msg = self._receber()
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(f"{metodo}: {msg['error']}")
                return msg.get("result", {})

    def avaliar(self, js: str):
        r = self.chamar("Runtime.evaluate", expression=js, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"erro no script da página: {r['result'].get('description', r['exceptionDetails'])}")
        return r.get("result", {}).get("value")


# ---------------------------------------------------------------- imagens

def salvar_variantes(png: bytes, nome: str, pasta: Path) -> list[Path]:
    pasta.mkdir(parents=True, exist_ok=True)
    img = Image.open(io.BytesIO(png)).convert("RGB")
    saida = []
    for largura in VARIANTES:
        altura = round(img.height * largura / img.width)
        destino = pasta / f"{nome}-{largura}.webp"
        img.resize((largura, altura), Image.LANCZOS).save(destino, "WEBP", quality=82, method=6)
        saida.append(destino)
    return saida


def cartao_compartilhamento(png: bytes, destino: Path) -> Path:
    """1200×630: o topo do print na largura toda (é onde estão os indicadores)."""
    img = Image.open(io.BytesIO(png)).convert("RGB")
    img = img.resize((1200, round(img.height * 1200 / img.width)), Image.LANCZOS).crop((0, 0, 1200, 630))
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "PNG", optimize=True)
    return destino


def mascarar_caminho(texto: str) -> str:
    return re.sub(PASTA_DEMO, lambda _m: PASTA_REDE, texto)


def caminho_local(texto: str) -> bool:
    """Sobrou na tela um caminho com a pasta do usuário do Windows (o nome dele)?"""
    return re.search(CAMINHO_LOCAL, texto, re.IGNORECASE) is not None


def tela_com_erro(html: str) -> bool:
    """Há uma mensagem de erro à vista: elemento com a marca de erro e texto dentro (o lugar vazio não conta)."""
    marcas = "|".join(MARCAS_DE_ERRO)
    return re.search(rf'class="[^"]*\b(?:{marcas})\b[^"]*"[^>]*>\s*(?:<[^/][^>]*>\s*)*[^<\s]', html) is not None


# ---------------------------------------------------------------- app e navegador

def _post(url: str, corpo: dict, cookie: str = "") -> urllib.request.addinfourl:
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})})
    return urllib.request.urlopen(req, timeout=30)


def entrar(base: str, nome: str, senha: str) -> str:
    resp = _post(f"{base}/api/sessao/entrar", {"nome": nome, "senha": senha})
    for valor in resp.headers.get_all("Set-Cookie") or []:
        if valor.startswith("hoth_sessao="):
            return valor.split(";")[0].split("=", 1)[1]
    raise RuntimeError("o app não devolveu o cookie de sessão")


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _alvo_pagina(porta: int) -> str:
    fim = time.time() + 20
    while time.time() < fim:
        try:
            alvos = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{porta}/json/list", timeout=2).read())
            for a in alvos:
                if a.get("type") == "page":
                    return a["webSocketDebuggerUrl"]
        except OSError:
            pass
        time.sleep(0.3)
    raise RuntimeError("o Edge não abriu a porta de depuração")


def esperar_tela(cdp: Cdp, tela: Tela, limite: float = 30.0) -> None:
    """Espera o dado da tela (seletor), o tema e o conteúdo inteiro parar de mudar (três leituras iguais seguidas)."""
    js = (f"(() => {{ const d = document.querySelector({json.dumps(tela.seletor)});"
          " const m = document.querySelector('main.conteudo') || d;"
          " if (!d || document.querySelector('.carregando')) return '';"
          " return m.innerText.length + '|' + (document.documentElement.dataset.tema || 'escuro'); })()")
    fim, anterior, iguais = time.time() + limite, None, 0
    while time.time() < fim:
        v = cdp.avaliar(js)
        if v and v.endswith("|" + tela.tema) and v == anterior:
            iguais += 1
            if iguais >= 3:
                time.sleep(0.9)       # fim das transições suaves
                return
        else:
            iguais = 0
        anterior = v
        time.sleep(0.25)
    raise RuntimeError(f"{tela.nome}: a tela não terminou de carregar em {limite:.0f} s")


def capturar(base: str, nome: str, senha: str, saida: Path, so: set[str] | None = None, edge: str | None = None) -> list[Path]:
    edge = edge or next((e for e in EDGE if Path(e).exists()), None)
    if not edge:
        raise SystemExit("Edge não encontrado; informe --edge")
    telas = [t for t in TELAS if not so or t.nome in so]
    porta = _porta_livre()
    gerados: list[Path] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as perfil:
        proc = subprocess.Popen([edge, "--headless=new", f"--remote-debugging-port={porta}", f"--user-data-dir={perfil}",
                                 "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                                 "--hide-scrollbars", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            cdp = Cdp(_alvo_pagina(porta))
            cdp.chamar("Page.enable")
            cdp.chamar("Emulation.setDeviceMetricsOverride", width=LARGURA, height=ALTURA,
                       deviceScaleFactor=DENSIDADE, mobile=False)
            token, tema_atual = "", None
            for tela in telas:
                if tela.nome != "entrada" and not token:
                    token = entrar(base, nome, senha)
                    cdp.chamar("Network.setCookie", name="hoth_sessao", value=token, url=base + "/",
                               httpOnly=True, sameSite="Strict")
                if tela.tema != tema_atual:
                    _post(f"{base}/api/preferencias", {"tema": tela.tema}, f"hoth_sessao={token}" if token else "")
                    tema_atual = tela.tema
                cdp.chamar("Page.navigate", url="about:blank")   # recarga completa a cada tela (não só troca de hash)
                fim = time.time() + 10
                while cdp.avaliar("location.href") != "about:blank" and time.time() < fim:
                    time.sleep(0.1)
                cdp.chamar("Page.navigate", url=f"{base}/{tela.rota}")
                esperar_tela(cdp, tela)
                if tela_com_erro(cdp.avaliar("document.documentElement.outerHTML")):
                    raise RuntimeError(f"{tela.nome}: a tela mostra erro; confira a demonstração antes do print")
                cdp.avaliar(f"""(() => {{ const re = new RegExp({json.dumps(PASTA_DEMO)}, 'g');
                    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                    while (w.nextNode()) w.currentNode.nodeValue = w.currentNode.nodeValue.replace(re, {json.dumps(PASTA_REDE)}); }})()""")
                if caminho_local(cdp.avaliar("document.body.innerText")):
                    raise RuntimeError(f"{tela.nome}: a tela mostra um caminho do computador; o print sairia com o nome do usuário")
                png = base64.b64decode(cdp.chamar("Page.captureScreenshot", format="png")["data"])
                gerados += salvar_variantes(png, tela.nome, saida)
                if tela.nome == "visao-executiva":
                    gerados.append(cartao_compartilhamento(png, RAIZ / "docs" / "site" / "og.png"))
                print("ok:", tela.nome)
            if tema_atual != "escuro":
                _post(f"{base}/api/preferencias", {"tema": "escuro"}, f"hoth_sessao={token}")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    return gerados


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8799")
    ap.add_argument("--usuario", default="Hugo Hoth")
    ap.add_argument("--senha", required=True)
    ap.add_argument("--saida", type=Path, default=RAIZ / "docs" / "prints")
    ap.add_argument("--so", help="só estas telas, separadas por vírgula")
    ap.add_argument("--edge")
    a = ap.parse_args(argv)
    so = {s.strip() for s in a.so.split(",")} if a.so else None
    arqs = capturar(a.url.rstrip("/"), a.usuario, a.senha, a.saida, so, a.edge)
    print(f"{len(arqs)} arquivos em {a.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
