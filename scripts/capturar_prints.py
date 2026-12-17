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
# largura, altura, densidade, móvel (toque e layout de celular)
TAMANHOS = {"computador": (LARGURA, ALTURA, DENSIDADE, False), "tablet": (768, 1024, 2.0, True), "celular": (375, 812, 2.0, True)}
VARIANTES = (960, 1920)
TELA_CHEIA = 1920                  # monitor Full HD: a DRE e a DFC mês a mês inteiras, sem rolar para o lado
EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
MARCAS_DE_ERRO = ("aviso-erro", "central-erro", "entrada-erro")
# A pasta do mês da demonstração aparece na tela de Relatórios do mês: no print vira a pasta de rede que a loja usa
# (como na instalação real), sem o caminho do computador que gerou a demonstração.
PASTA_DEMO = r"[A-Za-z]:\\[^<>\n\"]*?\\Fechamento Financeiro"
PASTA_DEMO_RAIZ = r"[A-Za-z]:\\[^<>\n\"]*?\\Demo(?=\\)"     # planilhas e banco na raiz da demonstração
PASTAS_DEMO = (PASTA_DEMO, PASTA_DEMO_RAIZ)                         # nesta ordem: a mais funda primeiro
PASTA_REDE = r"\\servidor\financeiro"
CAMINHO_LOCAL = r"[A-Za-z]:\\Users\\"


@dataclass(frozen=True)
class Tela:
    nome: str
    rota: str
    seletor: str = "main.conteudo"
    tema: str = "escuro"
    largura: int | None = None      # janela mais larga só para esta tela (no computador), quando o conteúdo não cabe


def janela_do_print(tela: Tela) -> tuple[int, int]:
    """Largura e altura da janela no print do computador; a altura acompanha a largura (mesma proporção dos outros)."""
    largura = tela.largura or LARGURA
    return largura, round(largura * ALTURA / LARGURA)


TELAS = [
    Tela("entrada", "#/", "#entrada-titulo"),
    Tela("painel", "#/painel"),
    Tela("visao-executiva", "#/dashboard"),
    Tela("visao-executiva-claro", "#/dashboard", tema="claro"),
    Tela("kpis", "#/kpis"),
    Tela("orcado", "#/kpis/orcado"),
    Tela("setores", "#/kpis/setores"),
    Tela("orcamento", "#/projecoes/orcamento"),
    Tela("dre-manual", "#/projecoes/manual", largura=TELA_CHEIA),   # os 12 meses e o total não cabem em 1600 px
    Tela("dre", "#/dre", largura=TELA_CHEIA),
    Tela("dfc", "#/dfc", largura=TELA_CHEIA),
    Tela("central", "#/central", ".central-meta"),                 # só aparece com relatório importado
    Tela("pagar", "#/pagar", ".cp-hoje .cp-lista li"),             # o erro do CP é um cartão comum
    Tela("malote", "#/malote"),
    Tela("historico", "#/config/historico"),
    Tela("usuarios", "#/config/usuarios", ".tabela-usuarios tbody tr"),  # idem
    Tela("importar", "#/importar"),
    Tela("evolucao", "#/kpis/evolucao", "main .bloco-grafico"),
    Tela("despesas", "#/kpis/despesas", "main .bloco .num"),
    Tela("caixa", "#/kpis/caixa", "main .bloco-grafico"),
    Tela("forecast", "#/kpis/forecast", "main .bloco-grafico"),
]

# Todas as telas do app, uma vez cada (nome = arquivo de frontend/src/pages que é o conteúdo principal), para conferir
# celular, tablet e computador. As abas sem arquivo próprio entram com nome da aba.
ROTAS_TODAS = [
    Tela("Entrada", "#/", "#entrada-titulo"),
    Tela("Painel", "#/painel"),
    Tela("Dashboard", "#/dashboard"),
    Tela("DreGerencial", "#/dre"),
    Tela("Dfc", "#/dfc"),
    Tela("FluxoCaixa", "#/forecast"),
    Tela("Kpis", "#/kpis"),
    Tela("EvolucaoFinanceira", "#/kpis/evolucao", "main .bloco-grafico"),
    Tela("OrcamentoPainel", "#/kpis/orcado"),
    Tela("ContasDespesas", "#/kpis/despesas", "main .bloco .num"),
    Tela("PainelCaixa", "#/kpis/caixa", "main .bloco-grafico"),
    Tela("kpi-forecast", "#/kpis/forecast", "main .bloco-grafico"),
    Tela("Setores", "#/kpis/setores"),
    Tela("Orcamento", "#/projecoes/orcamento"),
    Tela("DreManual", "#/projecoes/manual"),
    Tela("AjustesDre", "#/projecoes/ajustes"),
    Tela("Importar", "#/importar"),
    Tela("ColarCaixa", "#/caixa"),
    Tela("CentralRelatorios", "#/central", ".central-meta"),
    Tela("ContasPagar", "#/pagar", ".cp-hoje .cp-lista li"),
    Tela("Malote", "#/malote"),
    Tela("FaturaCartao", "#/cartao"),
    Tela("Lancamentos", "#/lancamentos"),
    Tela("Categorias", "#/config/categorias-fluxo"),
    Tela("PlanoContas", "#/config/categorias-lancamentos"),
    Tela("Aprendizado", "#/config/aprendizado"),
    Tela("Versoes", "#/config/versoes"),
    Tela("Historico", "#/config/historico"),
    Tela("Usuarios", "#/config/usuarios", ".tabela-usuarios tbody tr"),
    Tela("ConferenciaBanco", "#/config/banco"),
]
SEM_ROTA = {
    "Planejamento": "moldura das abas de Controladoria (#/projecoes/...)",
    "Configuracoes": "moldura das abas de Configurações (#/config/...)",
    "ComposicaoDespesas": "parte da Evolução Financeira (#/kpis/evolucao)",
    "FluxoRealizado": "parte do Cash Flow Forecasting (#/forecast)",
    "TrocaBanco": "parte de Banco de dados (#/config/banco)",
    "RelatorioValidacao": "relatório aberto dentro de Banco de dados (#/config/banco)",
    "RelatorioDre": "folha de impressão da DRE (Imprimir / PDF)",
    "RelatorioDfc": "folha de impressão da DFC (Imprimir / PDF)",
}

# Quadros que rolam para o lado com algo escondido (a DRE com meses atrás do Total): o print sairia cortado.
JS_ESCONDIDO = r"""(() => {
  const m = document.querySelector('main.conteudo'); if (!m) return 'sem a área de conteúdo';
  const rola = (e) => { const o = getComputedStyle(e).overflowX; return o === 'auto' || o === 'scroll'; };
  return [m, ...m.querySelectorAll('*')].filter((e) => rola(e) && e.scrollWidth > e.clientWidth + 1).slice(0, 4)
    .map((e) => e.tagName.toLowerCase() + [...e.classList].map((c) => '.' + c).join('') + ` (${e.scrollWidth} > ${e.clientWidth} px)`).join(', ');
})()"""

# Quanto a página (ou a área de conteúdo, que rola sozinha) passa da largura da tela; e quem passa, para corrigir.
JS_LATERAL = r"""(() => {
  const m = document.querySelector('main.conteudo'), d = document.documentElement;
  const sobra = Math.max(d.scrollWidth - innerWidth, m ? m.scrollWidth - m.clientWidth : 0, document.body.scrollWidth - innerWidth);
  if (sobra <= 1) return '';
  const rola = (e) => { for (let p = e.parentElement; p && p !== m && p !== document.body; p = p.parentElement) {
    const o = getComputedStyle(p).overflowX; if (o === 'auto' || o === 'scroll' || o === 'hidden') return true; } return false; };
  const fora = [...document.querySelectorAll('main.conteudo *')]
    .filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && !rola(e));
  const quem = fora.filter((e) => !fora.some((f) => f !== e && e.contains(f)))      // os mais internos
    .slice(0, 6).map((e) => e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : ''));
  return sobra + 'px: ' + quem.join(', ');
})()"""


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
    for padrao in PASTAS_DEMO:
        texto = re.sub(padrao, lambda _m: PASTA_REDE, texto)
    return texto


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


def iguais(a: Path, b: Path) -> bool:
    """Duas imagens idênticas pixel a pixel (tamanho diferente conta como diferente)."""
    with Image.open(a) as x, Image.open(b) as y:
        if x.size != y.size:
            return False
        return x.convert("RGBA").tobytes() == y.convert("RGBA").tobytes()


def comparar(pasta_a: Path, pasta_b: Path) -> list[str]:
    """Nomes que mudaram (ou faltam de um lado) entre duas capturas brutas."""
    a = {p.name for p in pasta_a.glob("*.png")}
    b = {p.name for p in pasta_b.glob("*.png")}
    return sorted((a ^ b) | {n for n in a & b if not iguais(pasta_a / n, pasta_b / n)})


def _tela_inteira(cdp: Cdp, largura: int, altura: int, densidade: float, movel: bool) -> None:
    """Estica a janela até caber o conteúdo inteiro (a área de conteúdo rola sozinha; o print pega tudo)."""
    falta = cdp.avaliar("(() => { const m = document.querySelector('main.conteudo');"
                        " return m ? Math.max(0, m.scrollHeight - m.clientHeight) : 0; })()") or 0
    if falta > 0:
        cdp.chamar("Emulation.setDeviceMetricsOverride", width=largura, height=altura + int(falta),
                   deviceScaleFactor=densidade, mobile=movel)
        time.sleep(0.6)


def capturar(base: str, nome: str, senha: str, saida: Path, so: set[str] | None = None, edge: str | None = None,
             tamanho: str = "computador", bruto: bool = False, telas: list[Tela] | None = None) -> list[Path]:
    """Prints das telas. `bruto`: só <nome>.png, sem animação e com o conteúdo inteiro (para comparar e conferir);
    em tablet e celular, para no fim se alguma tela rolar para o lado."""
    edge = edge or next((e for e in EDGE if Path(e).exists()), None)
    if not edge:
        raise SystemExit("Edge não encontrado; informe --edge")
    largura, altura, densidade, movel = TAMANHOS[tamanho]
    telas = [t for t in (telas or TELAS) if not so or t.nome in so]
    problemas: list[str] = []
    porta = _porta_livre()
    gerados: list[Path] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as perfil:
        proc = subprocess.Popen([edge, "--headless=new", f"--remote-debugging-port={porta}", f"--user-data-dir={perfil}",
                                 "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                                 "--hide-scrollbars", *(["--disable-gpu"] if bruto else []),   # sem GPU: o mesmo pixel sempre
                                 "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            cdp = Cdp(_alvo_pagina(porta))
            cdp.chamar("Page.enable")
            cdp.chamar("Emulation.setDeviceMetricsOverride", width=largura, height=altura,
                       deviceScaleFactor=densidade, mobile=movel)
            if movel:
                cdp.chamar("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
            if bruto:
                cdp.chamar("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
            token, tema_atual = "", None
            for tela in telas:
                if tela.rota != "#/" and not token:          # a entrada é a única tela sem sessão
                    token = entrar(base, nome, senha)
                    cdp.chamar("Network.setCookie", name="hoth_sessao", value=token, url=base + "/",
                               httpOnly=True, sameSite="Strict")
                if tela.tema != tema_atual:
                    _post(f"{base}/api/preferencias", {"tema": tela.tema}, f"hoth_sessao={token}" if token else "")
                    tema_atual = tela.tema
                larg, alt = janela_do_print(tela) if tamanho == "computador" and not bruto else (largura, altura)
                cdp.chamar("Emulation.setDeviceMetricsOverride", width=larg, height=alt,
                           deviceScaleFactor=densidade, mobile=movel)
                cdp.chamar("Page.navigate", url="about:blank")   # recarga completa a cada tela (não só troca de hash)
                fim = time.time() + 10
                while cdp.avaliar("location.href") != "about:blank" and time.time() < fim:
                    time.sleep(0.1)
                cdp.chamar("Page.navigate", url=f"{base}/{tela.rota}")
                esperar_tela(cdp, tela)
                if tela_com_erro(cdp.avaliar("document.documentElement.outerHTML")):
                    raise RuntimeError(f"{tela.nome}: a tela mostra erro; confira a demonstração antes do print")
                cdp.avaliar(f"""(() => {{ const re = {json.dumps(list(PASTAS_DEMO))}.map((p) => new RegExp(p, 'g'));
                    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                    while (w.nextNode()) w.currentNode.nodeValue = re.reduce((v, r) => v.replace(r, {json.dumps(PASTA_REDE)}), w.currentNode.nodeValue); }})()""")
                if caminho_local(cdp.avaliar("document.body.innerText")):
                    raise RuntimeError(f"{tela.nome}: a tela mostra um caminho do computador; o print sairia com o nome do usuário")
                if tamanho == "computador" and not bruto and (escondido := cdp.avaliar(JS_ESCONDIDO)):
                    raise RuntimeError(f"{tela.nome}: em {larg} px algo fica escondido do lado ({escondido}); "
                                       "o print sairia cortado — dê mais largura a esta tela em TELAS")
                if movel and (lateral := cdp.avaliar(JS_LATERAL)):
                    problemas.append(f"{tela.nome}: a página rola para o lado em {largura} px ({lateral})")
                if bruto:
                    _tela_inteira(cdp, largura, altura, densidade, movel)
                    time.sleep(0.3)
                png = base64.b64decode(cdp.chamar("Page.captureScreenshot", format="png")["data"])
                if bruto:
                    saida.mkdir(parents=True, exist_ok=True)
                    (saida / f"{tela.nome}.png").write_bytes(png)
                    gerados.append(saida / f"{tela.nome}.png")
                    print("ok:", tela.nome)
                    continue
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
    if problemas:
        raise RuntimeError("\n".join(problemas))
    return gerados


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8799")
    ap.add_argument("--usuario", default="Hugo Hoth")
    ap.add_argument("--senha", help="obrigatória para capturar")
    ap.add_argument("--saida", type=Path, default=RAIZ / "docs" / "prints")
    ap.add_argument("--so", help="só estas telas, separadas por vírgula")
    ap.add_argument("--edge")
    ap.add_argument("--tamanho", choices=sorted(TAMANHOS), default="computador")
    ap.add_argument("--bruto", action="store_true", help="só <nome>.png, sem animação, conteúdo inteiro")
    ap.add_argument("--todas", action="store_true", help="todas as telas do app (ROTAS_TODAS), não só as do site")
    ap.add_argument("--comparar", nargs=2, type=Path, metavar=("PASTA_A", "PASTA_B"),
                    help="compara duas capturas brutas pixel a pixel e sai")
    a = ap.parse_args(argv)
    if a.comparar:
        diferentes = comparar(*a.comparar)
        print("\n".join(diferentes) if diferentes else "nenhuma diferença")
        return 1 if diferentes else 0
    if not a.senha:
        ap.error("--senha é obrigatória para capturar")
    so = {s.strip() for s in a.so.split(",")} if a.so else None
    arqs = capturar(a.url.rstrip("/"), a.usuario, a.senha, a.saida, so, a.edge, a.tamanho, a.bruto,
                    ROTAS_TODAS if a.todas else None)
    print(f"{len(arqs)} arquivos em {a.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
