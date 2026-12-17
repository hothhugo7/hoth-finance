"""O site do GitHub Pages (docs/): apresentação do produto, sem recurso de terceiros, legível sem JavaScript."""
import re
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


def test_caminhos_relativos_que_existem():
    for ref in refs_locais("docs/index.html") + refs_locais("docs/demo.html"):
        assert not ref.startswith("/") and (DOCS / ref.split("?")[0].split("#")[0]).exists(), ref


def test_sem_terceiros_e_sem_venda():
    html = ler("docs/index.html")
    assert "fonts.googleapis" not in html and "<script src=\"http" not in html
    assert "fonts.googleapis" not in ler("docs/demo.html")
    for proibido in ("data-ate", "cursor-luz", "caret", "Testar aplicativo agora", "80%"):
        assert proibido not in html


def test_secoes_e_metadados():
    html = ler("docs/index.html")
    for s in ("produto", "executiva", "controladoria", "rotina", "dados", "fluxo", "engenharia", "telas"):
        assert f'id="{s}"' in html
    assert 'property="og:image"' in html and 'rel="canonical"' in html and '"SoftwareApplication"' in html
    assert html.count("<h1") == 1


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
