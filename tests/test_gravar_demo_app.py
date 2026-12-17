"""Demonstração no navegador: as respostas do app gravadas de um banco fictício (scripts/gravar_demo_app.py) e o app
publicado em docs/app/ (build vitrine)."""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import gravar_demo_app as g  # noqa: E402

APP = RAIZ / "docs" / "app"
USUARIO = Path.home().name.lower()


def test_chave_igual_ao_frontend():
    exemplos = json.loads((RAIZ / "frontend" / "src" / "vitrine" / "chaves.exemplo.json").read_text(encoding="utf-8"))
    assert exemplos
    for caminho, chave in exemplos:
        assert g.chave_de(caminho) == chave, caminho


def test_gets_sem_parametro_do_api_ts():
    gets = g.gets_sem_parametro((RAIZ / "frontend" / "src" / "api.ts").read_text(encoding="utf-8"))
    for c in ("/api/estado", "/api/dre", "/api/cp/dia"):
        assert c in gets
    assert "/api/importacao/gravar" not in gets          # POST
    assert not any("${" in c or "?" in c for c in gets)   # só caminhos fixos


def test_trava_pega_caminho_local_em_qualquer_valor():
    """A trava olha cada texto da resposta (no JSON as barras viram \\\\ e a busca no texto cru não casa)."""
    assert g.sobra_caminho({"a": [r"C:\Users\fulano\x.xlsx"]}, [])
    assert g.sobra_caminho({"pasta": r"D:\tmp\hoth-vitrine-abc\Hoth.db"}, [r"D:\tmp\hoth-vitrine-abc"])
    assert g.sobra_caminho({r"c:\users\fulano": 1}, [])                 # chave também conta
    assert not g.sobra_caminho({"pasta": "\\\\servidor\\financeiro\\2026", "n": 3, "x": None}, [r"D:\tmp\x"])


def test_gravar_para_se_sobrar_caminho_local(monkeypatch, tmp_path):
    """Uma resposta com a pasta do usuário que a máscara não conhece: a gravação para em vez de publicar."""
    monkeypatch.setattr(g, "_mascarar", lambda valor, pastas: {"arquivo": r"C:\Users\fulano\Planilha.xlsx"})
    with pytest.raises(SystemExit, match="sobrou caminho local"):
        g.gravar(tmp_path / "dados", hoje=dt.date(2026, 12, 17))


@pytest.fixture(scope="module")
def gravacao(tmp_path_factory):
    saida = tmp_path_factory.mktemp("vitrine") / "dados"
    return saida, g.gravar(saida, hoje=dt.date(2026, 12, 17))


def test_gravacao_completa(gravacao):
    saida, m = gravacao
    gets = g.gets_sem_parametro((RAIZ / "frontend" / "src" / "api.ts").read_text(encoding="utf-8"))
    for c in gets:
        if c not in g.LOCAIS:
            assert c in m["respostas"], c
    for rota in ("/api/importacao/gravar", "/api/cp/malote", "/api/sessao/entrar", "/api/usuarios/criar"):
        assert rota not in m["respostas"]
    assert "/api/sessao" not in m["respostas"]           # a sessão é local na vitrine
    assert m["gerado_em"].startswith("2026-12-17T")
    assert json.loads((saida / "manifesto.json").read_text(encoding="utf-8")) == m
    pasta_tmp = str(saida.parent).lower()
    for chave, arquivo in m["respostas"].items():
        assert re.fullmatch(r"[0-9a-f]{16}\.json", arquivo), arquivo
        texto = (saida / arquivo).read_text(encoding="utf-8")
        json.loads(texto)
        baixo = texto.lower()
        assert ":\\\\users\\\\" not in baixo and ":/users/" not in baixo, chave
        assert len(USUARIO) < 4 or USUARIO not in baixo, chave     # nome da pasta do usuário desta máquina
        assert pasta_tmp not in baixo and pasta_tmp.replace("\\", "\\\\") not in baixo, chave
    usuarios = json.loads((saida / m["respostas"]["/api/usuarios"]).read_text(encoding="utf-8"))
    assert "Visitante" in [u["nome"] for u in usuarios]


def test_variacoes_cobrem_as_consultas_das_telas(gravacao):
    _, m = gravacao
    r = m["respostas"]
    assert "/api/despesas?ate=1&de=1" in r                                   # primeira carga de Contas e Despesas
    assert "/api/despesas?ate=10&de=1" in r and "/api/despesas?ate=3&de=1" in r
    assert "/api/central" in r                                                # Relatórios do mês: primeira carga, sem mês
    assert "/api/central?mes=11" in r and "/api/central?mes=1" in r
    assert "/api/fluxo?ate=2027-01-15&de=2026-12-17" in r                     # Cash Flow Forecasting: hoje + 29
    assert "/api/lancamentos?desc=true&ordem=data&pagina=1&por_pagina=100" in r
    assert "/api/lancamentos?desc=true&ordem=data&pagina=2&por_pagina=100" in r
    assert "/api/lancamentos?desc=true&ordem=data&pagina=1&por_pagina=100&tipo=saida" in r
    assert "/api/historico?pagina=1" in r
    assert "/api/aprendizado?sentido=sa%C3%ADda" in r
    assert any(k.startswith("/api/dre/detalhe?conta=") and k.endswith("&meses=1%2C2%2C3%2C4%2C5%2C6%2C7%2C8%2C9%2C10") for k in r)
    assert any(k.startswith("/api/dre/detalhe?conta=") and k.endswith("&meses=4") for k in r)
    assert any(k.startswith("/api/lancamentos?ate=2026-10-31&conta=") for k in r)   # DFC → conferir a conta no ano
    assert any(re.fullmatch(r"/api/setores/\d{4}-\d{2}", k) for k in r)
    assert any(k.startswith("/api/setores/produto/") for k in r)


def test_docs_app_publicado():
    indice = APP / "index.html"
    assert indice.exists()
    html = indice.read_text(encoding="utf-8")
    assert not re.search(r'(src|href)="/', html)            # só caminhos relativos (GitHub Pages em subpasta)
    assert not re.search(r"https?://", html)                # nada de terceiros
    assert (APP / "dados" / "manifesto.json").exists()
    total = sum(p.stat().st_size for p in APP.rglob("*") if p.is_file())
    assert total <= 15 * 1024 * 1024, total


def test_demo_html_redireciona():
    html = (RAIZ / "docs" / "demo.html").read_text(encoding="utf-8")
    assert re.search(r'<meta http-equiv="refresh" content="0; url=app/"', html)
    assert 'href="app/"' in html
