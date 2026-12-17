"""O site do GitHub Pages (docs/): apresentação do produto, sem recurso de terceiros, legível sem JavaScript."""
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DOCS = RAIZ / "docs"


def ler(rel: str) -> str:
    return (RAIZ / rel).read_text(encoding="utf-8")


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    handle_startendtag = handle_starttag


def tags(rel: str) -> list[tuple[str, dict]]:
    p = _Tags()
    p.feed(ler(rel))
    return p.tags


def imgs(rel: str) -> list[dict]:
    return [a for t, a in tags(rel) if t == "img"]


def refs_locais(rel: str) -> list[str]:
    """src, href e srcset que apontam para arquivos do próprio site (sem links externos, âncoras e e-mail)."""
    refs = []
    for _t, a in tags(rel):
        for chave in ("src", "href"):
            if a.get(chave):
                refs.append(a[chave])
        if a.get("srcset"):
            refs += [parte.strip().split()[0] for parte in a["srcset"].split(",")]
    return [r for r in refs if not re.match(r"^(https?:|mailto:|#|data:)", r)]


def test_imagens_acessiveis_e_dimensionadas():
    for img in imgs("docs/index.html"):
        assert img.get("alt") and img.get("width") and img.get("height"), img
    assert imgs("docs/index.html")[1].get("fetchpriority") == "high"     # o print do topo (0 é o logo)
    for img in imgs("docs/index.html")[2:]:                               # o resto só carrega quando aparece
        assert img.get("loading") == "lazy", img


def test_caminhos_relativos_que_existem():
    for ref in refs_locais("docs/index.html") + refs_locais("docs/demo.html"):
        assert not ref.startswith("/") and (DOCS / ref.split("?")[0].split("#")[0]).exists(), ref


def test_sem_terceiros_e_sem_venda():
    html = ler("docs/index.html")
    assert "fonts.googleapis" not in html and "<script src=\"http" not in html
    assert "fonts.googleapis" not in ler("docs/demo.html")
    for proibido in ("data-ate", "cursor-luz", "caret", "Testar aplicativo agora", "80%"):
        assert proibido not in html


KPIS = ["visao-executiva", "evolucao", "orcado", "despesas", "caixa", "forecast", "setores"]
AREAS = ["visao", "controladoria", "rotina", "dados"]


def _paineis(html: str) -> dict[str, str]:
    """Trecho do HTML de cada role="tabpanel" (do início dele até o próximo painel ou o fim da seção)."""
    trechos = {}
    for m in re.finditer(r'<div\b[^>]*role="tabpanel"[^>]*>', html):
        ident = re.search(r'\bid="([^"]+)"', m.group(0)).group(1)
        resto = html[m.start():]
        abre = m.end() - m.start()
        fim = min((i for i in (resto.find('role="tabpanel"', abre), resto.find("</section>")) if i > 0), default=len(resto))
        trechos[ident] = resto[:fim]
    return trechos


def test_secoes_da_nova_ordem():
    html = ler("docs/index.html")
    ordem = ["produto", "kpis", "experimente", "fluxo", "engenharia"]
    assert [i for i in re.findall(r'<section\b[^>]*\bid="([^"]+)"', html) if i in ordem] == ordem
    assert "galeria" not in html
    assert 'property="og:image"' in html and 'rel="canonical"' in html and '"SoftwareApplication"' in html
    assert html.count("<h1") == 1


def test_kpis_tem_as_sete_abas_com_print():
    abas = [a for _t, a in tags("docs/index.html") if a.get("role") == "tab" and a.get("id", "").startswith("kpi-")]
    assert [a["id"] for a in abas] == [f"kpi-{k}" for k in KPIS]
    paineis = _paineis(ler("docs/index.html"))
    for k in KPIS:
        trecho = paineis[f"painel-kpi-{k}"]
        assert f'src="prints/{k}-960.webp"' in trecho and f"prints/{k}-1920.webp" in trecho, k
        assert (DOCS / "prints" / f"{k}-960.webp").exists() and (DOCS / "prints" / f"{k}-1920.webp").exists(), k


def test_abas_acessiveis():
    t = tags("docs/index.html")
    paineis = {a["id"]: a for _t, a in t if a.get("role") == "tabpanel"}
    abas = [a for _t, a in t if a.get("role") == "tab"]
    assert sum(1 for _t, a in t if a.get("role") == "tablist") == 2
    assert sum(1 for _t, a in t if "data-explorador" in a) == 2
    assert [a["id"] for a in abas if a["id"].startswith("aba-")] == [f"aba-{x}" for x in AREAS]
    assert len(abas) == len(AREAS) + len(KPIS)
    for a in abas:
        assert a.get("aria-selected") in ("true", "false"), a
        assert a.get("aria-controls") in paineis, a
        assert paineis[a["aria-controls"]].get("aria-labelledby") == a["id"], a
    assert sum(a["aria-selected"] == "true" for a in abas) == 2          # uma aba ativa em cada explorador
    for k, p in _paineis(ler("docs/index.html")).items():               # lista de telas: botões com aria-pressed
        for botao in re.findall(r"<button\b[^>]*data-tela=[^>]*>", p):
            assert 'aria-pressed="' in botao, (k, botao)


def test_demonstracao_aponta_para_app():
    html = ler("docs/index.html")
    abrir = [attrs for attrs, texto in re.findall(r"<a\b([^>]*)>(.*?)</a>", html, re.S)
             if "abrir a demonstração" in re.sub(r"<[^>]+>", "", texto).lower()]
    assert len(abrir) >= 2, "abertura e Experimente"
    for attrs in abrir:
        assert re.search(r'\bhref="app/"', attrs), attrs
    assert "demo.html" not in html


def test_explorador_visivel_sem_js():
    """Sem JavaScript as áreas e as telas aparecem empilhadas; só os controles que precisam de JS (abas, lista) somem."""
    for _t, a in tags("docs/index.html"):
        if a.get("role") == "tabpanel" or "tela" in (a.get("class") or "").split():
            assert "hidden" not in a, a
    css = ler("docs/site/apresentacao.css")
    for seletor, corpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(r"display:\s*none|visibility:\s*hidden", corpo) and re.search(r"tabpanel|\.painel(?![\w-])|\.telas?(?![\w-])", seletor):
            assert all(s.strip().startswith(".js") for s in seletor.split(",")), seletor


def test_sem_contagem_de_numeros():
    js = ler("docs/site/apresentacao.js")
    assert "requestAnimationFrame" not in js and "setInterval" not in js


def test_conteudo_visivel_sem_js():
    css = ler("docs/site/apresentacao.css")
    assert re.search(r"\.js\s+\.revelar\s*\{[^}]*opacity:\s*0", css)       # esconder só com JS ativo
    assert "prefers-reduced-motion" in css


def test_readme_imagens_existem_e_tem_arquitetura():
    md = ler("README.md")
    for ref in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md):
        if not ref.startswith("http"):
            assert (RAIZ / ref).exists(), ref
    assert "```mermaid" in md and "hothhugo7.github.io/hoth-finance" in md
    assert "visao-executiva-1920.webp" in md


def test_logo_do_topo_nao_usa_a_classe_dos_marcadores():
    """Os marcadores numerados dos prints são absolutos e não clicáveis; o logo do topo não pode herdar isso."""
    html = ler("docs/index.html")
    logo = set(re.search(r'<a class="([^"]+)"[^>]*>\s*<img src="site/logo_hoth_horizontal.png"', html).group(1).split())
    marcadores = {c for cls in re.findall(r'<span class="([^"]+)" style="left:', html) for c in cls.split()}
    assert marcadores and not logo & marcadores


def test_afirmacoes_batem_com_o_codigo():
    texto = re.sub(r"\s+", " ", ler("docs/index.html") + " " + ler("README.md"))
    if "Pago junto" in ler("hoth/conciliacao.py"):          # regra 5b: um lançamento quita vários títulos
        assert "no máximo um título" not in texto
    assert "com todas as telas" not in texto                # o site mostra as principais, não as 37
    assert "nenhuma com erro" not in texto                  # os testes da demonstração não abrem todas as telas


def test_numeros_batem_com_o_projeto():
    """Só números conferíveis: os testes que o pytest coleta e as telas de frontend/src/pages, no site e no README."""
    coleta = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                            cwd=RAIZ, capture_output=True, text=True, timeout=300).stdout
    testes = int(re.search(r"(\d+) tests? collected", coleta).group(1))
    telas = len(list((RAIZ / "frontend" / "src" / "pages").glob("*.tsx")))
    site = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ler("docs/index.html")))
    readme = ler("README.md")
    no_site = [int(n) for n in re.findall(r"(\d+) testes", site)]
    no_readme = [int(n) for n in re.findall(r"(\d+) testes", readme)] + [int(n) for n in re.findall(r"pytest-(\d+)%20testes", readme)]
    assert len(no_site) >= 2 and len(no_readme) >= 2
    assert set(no_site) == {testes} and set(no_readme) == {testes}
    telas_site = [int(n) for n in re.findall(r"(\d+) telas e abas", site + " " + readme)]
    assert len(telas_site) >= 3 and set(telas_site) == {telas}
