"""A demonstração no navegador (docs/app), no Edge sem janela: o que o visitante vê quando sai, busca ou filtra algo
que não foi gravado, e a faixa no celular. Serve docs/ numa porta livre; pula se não houver Edge ou dados gravados."""
import functools
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import capturar_prints as cp  # noqa: E402

EDGE = next((e for e in cp.EDGE if Path(e).exists()), None)
pytestmark = pytest.mark.skipif(EDGE is None or not (RAIZ / "docs" / "app" / "dados" / "manifesto.json").exists(),
                                reason="sem Edge neste computador ou sem a demonstração gravada")

NAO_GRAVADO = "não foi gravado"
GANCHO = r"""window.__erros = [];
addEventListener('error', (e) => window.__erros.push('js: ' + e.message));
addEventListener('unhandledrejection', (e) => window.__erros.push('promessa: ' + (e.reason && e.reason.message || e.reason)));"""


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Pagina:
    def __init__(self, cdp: cp.Cdp, base: str):
        self.cdp, self.base = cdp, base

    def abrir(self, rota: str, largura: int = 1440, altura: int = 900, pronto: str = "main .pagina h1"):
        self.cdp.chamar("Emulation.setDeviceMetricsOverride", width=largura, height=altura, deviceScaleFactor=1,
                        mobile=largura < 600)
        self.cdp.chamar("Page.navigate", url="about:blank")
        self.cdp.chamar("Page.navigate", url=f"{self.base}?t={time.time()}{rota}")
        assert self.esperar(f"!!document.querySelector({json.dumps(pronto)})"), f"a tela {rota} não abriu ({pronto})"

    def js(self, codigo: str):
        return self.cdp.avaliar(codigo)

    def esperar(self, condicao: str, segundos: float = 8) -> bool:
        fim = time.time() + segundos
        while time.time() < fim:
            if self.js(f"!!({condicao})"):
                return True
            time.sleep(0.15)
        return False

    def texto(self, seletor: str) -> str:
        return self.js(f"(document.querySelector({json.dumps(seletor)}) || {{innerText: ''}}).innerText") or ""

    def escolher(self, seletor: str, valor: str):
        """Muda um <select> controlado pelo React (o setter nativo e o evento change, como o navegador faz)."""
        self.js(f"""(() => {{ const s = document.querySelector({json.dumps(seletor)});
            Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(s, {json.dumps(valor)});
            s.dispatchEvent(new Event('change', {{ bubbles: true }})); return 1; }})()""")

    def digitar(self, seletor: str, texto: str):
        self.js(f"document.querySelector({json.dumps(seletor)}).focus(); 1")
        self.cdp.chamar("Input.insertText", text=texto)

    def erros(self) -> list:
        return self.js("window.__erros")

    def esquecer(self):
        """Apaga o que a demonstração guardou no navegador (período escolhido, tema), como num perfil novo."""
        origem = "/".join(self.base.split("/")[:3])
        self.cdp.chamar("Storage.clearDataForOrigin", origin=origem, storageTypes="local_storage")


@pytest.fixture(scope="module")
def pagina():
    porta = cp._porta_livre()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", porta), functools.partial(_Silencioso, directory=str(RAIZ / "docs")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta_cdp = cp._porta_livre()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as perfil:
        proc = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={porta_cdp}", f"--user-data-dir={perfil}",
                                 "--no-first-run", "--hide-scrollbars", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            cdp = cp.Cdp(cp._alvo_pagina(porta_cdp))
            cdp.chamar("Page.enable")
            cdp.chamar("Page.addScriptToEvaluateOnNewDocument", source=GANCHO)
            yield Pagina(cdp, f"http://127.0.0.1:{porta}/app/")
        finally:
            proc.terminate()
            srv.shutdown()


def test_sair_na_demonstracao_continua_no_app(pagina):
    pagina.abrir("#/painel")
    pagina.js("document.querySelector('button[aria-label=Sair]').click(); 1")
    assert pagina.esperar("[...document.querySelectorAll('.avisos .aviso')].some(a => /somente leitura/.test(a.innerText))")
    time.sleep(0.5)
    assert pagina.js("!document.querySelector('.entrada')"), "a demonstração caiu na tela de entrada"
    assert pagina.js("!!document.querySelector('main .pagina h1')")
    assert pagina.erros() == []


def test_busca_do_cp_sem_gravacao_avisa_no_lugar_da_lista(pagina):
    pagina.abrir("#/pagar")
    pagina.digitar("input[placeholder^='Procurar um boleto']", "PANIFICADORA")
    assert pagina.esperar(f"document.querySelector('main .pagina').innerText.includes({json.dumps(NAO_GRAVADO)})"), \
        pagina.texto("main .pagina")[:400]
    assert "Nenhum boleto encontrado" not in pagina.texto("main .pagina")
    assert pagina.erros() == []


def test_periodo_nao_gravado_nao_fica_carregando(pagina):
    pagina.abrir("#/kpis/despesas")
    assert pagina.esperar("!document.querySelector('main .pagina').innerText.includes('Somando os pagamentos')")
    pagina.escolher("main .barra-caixa select", "2")                     # De: fevereiro (não é um atalho gravado)
    assert pagina.esperar(f"document.querySelector('main .pagina').innerText.includes({json.dumps(NAO_GRAVADO)})"), \
        pagina.texto("main .pagina")[:400]
    assert "Somando os pagamentos" not in pagina.texto("main .pagina")
    assert pagina.erros() == []


def test_gaveta_da_dre_sem_gravacao_avisa_em_vez_de_buscar(pagina):
    pagina.abrir("#/dre")
    assert pagina.esperar("document.querySelector('main table tbody tr td[title]')")
    pagina.escolher("main .pagina select", "2")                          # período 2..último: gaveta do período não gravada
    time.sleep(0.6)
    pagina.js("document.querySelector('main button[title^=\"Abrir todos\"]').click(); 1")
    assert pagina.esperar("document.querySelector('main td[title^=\"01.\"]')")
    pagina.js("document.querySelector('main td[title^=\"01.\"]').click(); 1")         # nome da conta: o período inteiro
    assert pagina.esperar("document.querySelector('.gaveta')")
    assert pagina.esperar(f"document.querySelector('.gaveta').innerText.includes({json.dumps(NAO_GRAVADO)})"), \
        pagina.texto(".gaveta")[:300]
    assert "Buscando os lançamentos" not in pagina.texto(".gaveta")


def test_aviso_fica_enquanto_o_filtro_nao_foi_gravado(pagina):
    pagina.abrir("#/lancamentos")
    pagina.digitar("main input[placeholder^='Fornecedor, cliente']", "aluguel")
    assert pagina.esperar(f"document.getElementById('vitrine').innerText.includes({json.dumps(NAO_GRAVADO)})")
    # o aviso do app (toast) some sozinho; o da demonstração fica até o filtro voltar a algo gravado
    pagina.js("document.querySelectorAll('.avisos .aviso button').forEach(b => b.click()); 1")
    time.sleep(0.4)
    assert NAO_GRAVADO in pagina.texto("#vitrine")
    pagina.js("""(() => { const i = document.querySelector("main input[placeholder^='Fornecedor, cliente']");
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(i, '');
        i.dispatchEvent(new Event('input', { bubbles: true })); return 1; })()""")
    assert pagina.esperar(f"!document.getElementById('vitrine').innerText.includes({json.dumps(NAO_GRAVADO)})")


def test_faixa_no_celular_diz_dados_ficticios_e_somente_leitura(pagina):
    pagina.abrir("#/painel", largura=375, altura=812)
    faixa = pagina.texto(".vitrine-faixa")
    assert "dados fictícios" in faixa and "somente leitura" in faixa, faixa
    assert pagina.js("(() => { const t = document.querySelector('.vitrine-faixa-texto'); return t.scrollWidth <= t.clientWidth; })()"), \
        "o texto da faixa está cortado"


@pytest.mark.parametrize("tela", [t for t in cp.TELAS if t.rota != "#/" and t.tema == "escuro"], ids=lambda t: t.nome)
def test_print_do_site_mostra_a_tela_sem_esconder_nada_do_lado(pagina, tela):
    """Na largura do print, nada fica escondido do lado (tabela que rola, coluna pela metade atrás do Total)."""
    largura, altura = cp.janela_do_print(tela)
    pagina.esquecer()                   # o print sai de um perfil novo: período padrão, não o que outro teste escolheu
    pagina.abrir(tela.rota, largura, altura, pronto=tela.seletor)
    time.sleep(0.6)
    assert pagina.js(cp.JS_ESCONDIDO) == "", f"{tela.nome} em {largura} px"
