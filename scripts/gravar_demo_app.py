"""Grava as respostas do app para a demonstração no navegador (docs/app/, build `vitrine`).

Gera o banco fictício numa pasta temporária (scripts/gerar_demo_banco.py), entra como "Visitante" e pede ao app,
pelo mesmo caminho que a tela usa, cada consulta que as telas fazem: as fixas (lidas de frontend/src/api.ts) e as
com parâmetro (períodos prontos, meses, contas, bancos, páginas). Cada resposta vira um JSON em `dados/`; o
`manifesto.json` liga a chave da consulta ao arquivo. A chave segue a regra de `chaveDe` (frontend/src/vitrine/
regras.ts) — os exemplos de `chaves.exemplo.json` são conferidos dos dois lados.

    python scripts/gravar_demo_app.py --saida docs/app/dados

Nada da máquina vai junto: a pasta temporária vira \\\\servidor\\financeiro e, se sobrar caminho local, para.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from capturar_prints import PASTA_REDE, caminho_local, mascarar_caminho  # noqa: E402

API_TS = RAIZ / "frontend" / "src" / "api.ts"
VISITANTE = "Visitante"
LOCAIS = {"/api/sessao", "/api/preferencias"}        # a vitrine responde sozinha (regras.ts)
ATALHOS = [(1, 3), (4, 6), (7, 9), (10, 12), (1, 6), (7, 12)]   # components/Periodo.tsx
POR_PAGINA = 100                                       # pages/Lancamentos.tsx
LANC_PADRAO = {"ordem": "data", "desc": "true"}        # pages/Lancamentos.tsx (VAZIO, sem os vazios)
PRODUTOS_POR_PERIODO = 30


def chave_de(caminho: str) -> str:
    """Mesma regra de `chaveDe`: sem origem, parâmetros vazios saem, ordem estável por nome, URLSearchParams."""
    u = urlsplit(caminho)
    pares = sorted(((k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if v != ""), key=lambda p: p[0])
    q = "&".join(f"{_form(k)}={_form(v)}" for k, v in pares)
    return f"{u.path}?{q}" if q else u.path


def _form(texto: str) -> str:
    """application/x-www-form-urlencoded do navegador: só letras, números e *-._ ficam; espaço vira +."""
    return quote_plus(texto, safe="*").replace("~", "%7E")


def gets_sem_parametro(api_ts: str) -> list[str]:
    """Caminhos `/api/...` chamados com uma string fixa e sem opções: as consultas GET sem parâmetro."""
    return sorted(set(re.findall(r'\(\s*"(/api/[^"$?]*)"\s*\)', api_ts)))


def _q(caminho: str, **params) -> str:
    return f"{caminho}?{urlencode(params)}" if params else caminho


def _periodos(fechados: int) -> list[tuple[int, int]]:
    """Os atalhos da barra de período (Último mês, trimestres e semestres já fechados, Ano)."""
    limite = min(12, fechados)
    lista = [(fechados, fechados), *[(a, b) for a, b in ATALHOS if b <= limite], (1, limite)]
    return list(dict.fromkeys(lista))


def _iso(d: dt.date) -> str:
    return d.isoformat()


def _ultimo_dia(ano: int, mes: int) -> dt.date:
    return (dt.date(ano + (mes == 12), mes % 12 + 1, 1) - dt.timedelta(days=1))


def _lanc(pagina: int = 1, **filtros) -> str:
    """Consulta de Lançamentos como a tela monta (filtros vazios saem)."""
    params = {k: v for k, v in filtros.items() if v not in ("", None)}
    return _q("/api/lancamentos", **params, **LANC_PADRAO, pagina=pagina, por_pagina=POR_PAGINA)


def variacoes(c, hoje: dt.date | None = None) -> list[str]:
    """Consultas com parâmetro que as telas fazem na primeira carga e nos atalhos de um clique."""
    hoje = hoje or dt.date.today()
    caminhos: list[str] = []
    add = caminhos.append

    # período global (Visão Executiva, DRE, DFC, KPIs): primeira carga de Contas e Despesas pede 1..1
    add(_q("/api/despesas", de=1, ate=1))
    fechados = c.get("/api/despesas?de=1&ate=1").json()["meses_fechados"]
    periodos = _periodos(fechados)
    for de, ate in periodos:
        add(_q("/api/despesas", de=de, ate=ate))

    # DRE Gerencial: o painel da conta (mês clicado ou o período inteiro)
    dre = c.get("/api/dre").json()
    ano = dre["ano"]
    contas_dre = [ct["conta"] for linha in dre["linhas"] if linha["tipo"] == "grupo" for ct in linha["contas"]]
    conjuntos = [[m] for m in range(1, fechados + 1)] + [list(range(a, b + 1)) for a, b in periodos]
    for conta in contas_dre:
        for meses in list(dict.fromkeys(tuple(x) for x in conjuntos)):
            add(_q("/api/dre/detalhe", conta=conta, meses=",".join(map(str, meses))))

    # DFC: "conferir" abre Lançamentos filtrado pela conta (período inteiro ou o mês clicado)
    dfc = c.get("/api/dfc").json()
    contas_dfc = [ct["conta"] for g in dfc["grupos"] for ct in g["contas"] if any(ct["valores"])]
    for conta in contas_dfc:
        for de, ate in [periodos[-1]] + [(m, m) for m in range(1, fechados + 1)]:
            add(_lanc(conta=conta, de=_iso(dt.date(ano, de, 1)), ate=_iso(_ultimo_dia(ano, ate))))

    # Lançamentos: consulta padrão (todas as páginas), entrada/saída, só sem classificação, cada banco, atalhos de data
    total = c.get(_lanc()).json()["total"]
    for pagina in range(1, max(1, math.ceil(total / POR_PAGINA)) + 1):
        add(_lanc(pagina=pagina))
    for tipo in ("entrada", "saida"):
        add(_lanc(tipo=tipo))
    add(_lanc(pendentes="true"))
    bancos = [b["banco"] for b in c.get("/api/estado").json()["bancos"]]
    for banco in bancos:
        add(_lanc(banco=banco))
    inicio_mes = hoje.replace(day=1)
    mes_passado_fim = inicio_mes - dt.timedelta(days=1)
    for de, ate in ((hoje, hoje), (hoje - dt.timedelta(days=6), hoje), (inicio_mes, hoje),
                    (mes_passado_fim.replace(day=1), mes_passado_fim)):
        add(_lanc(de=_iso(de), ate=_iso(ate)))

    # Cash Flow Forecasting: padrão (hoje + 29) e os atalhos
    proximo = _ultimo_dia(hoje.year, hoje.month) + dt.timedelta(days=1)
    for de, ate in ((hoje, hoje + dt.timedelta(days=29)), (hoje, hoje + dt.timedelta(days=6)),
                    (inicio_mes, _ultimo_dia(hoje.year, hoje.month)), (proximo, _ultimo_dia(proximo.year, proximo.month))):
        add(_q("/api/fluxo", de=_iso(de), ate=_iso(ate)))

    # Relatórios do mês: primeira carga sem mês (o servidor escolhe) e cada mês pelas setas
    add("/api/central")
    for mes in range(1, 13):
        add(_q("/api/central", mes=mes))

    # Desempenho por setor: cada período gravado e o histórico dos produtos que aparecem nele
    produtos: list[str] = []
    for p in c.get("/api/setores").json()["periodos"]:
        caminho = f"/api/setores/{p['periodo']}"
        add(caminho)
        r = c.get(caminho)
        if r.status_code == 200:
            achados = list(dict.fromkeys(re.findall(r'"codigo":\s*"([^"]+)"', r.text)))
            produtos += achados[:PRODUTOS_POR_PERIODO]
    for codigo in dict.fromkeys(produtos):
        add(f"/api/setores/produto/{quote_plus(codigo, safe='')}")

    # Histórico de alterações e Aprendizado das classificações
    add(_q("/api/historico", pagina=1))
    for sentido in ("saída", "entrada", ""):
        add(_q("/api/aprendizado", **({"sentido": sentido} if sentido else {})))
    for banco in bancos:
        add(_q("/api/aprendizado", banco=banco, sentido="saída"))

    # Banco de dados (validação): os relatórios guardados
    for rel in c.get("/api/banco/relatorios").json():
        arquivo = rel.get("arquivo") if isinstance(rel, dict) else None
        if arquivo:
            add(f"/api/banco/relatorios/{quote_plus(arquivo, safe='')}")
    return list(dict.fromkeys(caminhos))


def _mascarar(valor, pastas: list[str]):
    """Troca a pasta temporária e as pastas da demonstração por \\\\servidor\\financeiro, valor a valor (no JSON já
    lido: trocar no texto cru quebraria os escapes)."""
    if isinstance(valor, str):
        texto = mascarar_caminho(valor)
        for pasta in pastas:
            texto = re.sub(re.escape(pasta), lambda _m: PASTA_REDE, texto, flags=re.IGNORECASE)
        return texto
    if isinstance(valor, list):
        return [_mascarar(v, pastas) for v in valor]
    if isinstance(valor, dict):
        return {k: _mascarar(v, pastas) for k, v in valor.items()}
    return valor


def sobra_caminho(valor, pastas: list[str]) -> bool:
    """Algum texto da resposta (valor ou chave) ainda tem pasta do usuário (X:\\Users\\) ou a pasta temporária?
    Confere valor a valor: no JSON as barras saem dobradas e a busca no texto cru não casaria."""
    if isinstance(valor, str):
        return caminho_local(valor) or any(p.lower() in valor.lower() for p in pastas)
    if isinstance(valor, list):
        return any(sobra_caminho(v, pastas) for v in valor)
    if isinstance(valor, dict):
        return any(sobra_caminho(k, pastas) or sobra_caminho(v, pastas) for k, v in valor.items())
    return False


def gravar(saida: Path, hoje: dt.date | None = None) -> dict:
    """Gera o banco fictício, grava uma resposta por consulta em `saida` e devolve o manifesto."""
    import gerar_demo_banco

    hoje = hoje or dt.date.today()
    saida = Path(saida)
    antes = os.environ.get("HOTH_CONFIG")
    tmp = Path(tempfile.mkdtemp(prefix="hoth-vitrine-"))
    try:
        cfg = gerar_demo_banco.main(secrets.token_urlsafe(18), pasta=tmp, hoje=hoje)
        banco = json.loads(Path(cfg).read_text(encoding="utf-8"))["banco"]

        from fastapi.testclient import TestClient
        from hoth import acesso
        from hoth.web import api

        senha = secrets.token_urlsafe(18)
        acesso.criar_usuario(banco, VISITANTE, senha, "admin", por=gerar_demo_banco.ADMIN)
        c = TestClient(api.app)
        r = c.post("/api/sessao/entrar", json={"nome": VISITANTE, "senha": senha})
        if r.status_code != 200:
            raise SystemExit(f"entrar como {VISITANTE}: {r.status_code} {r.text[:200]}")

        gets = [x for x in gets_sem_parametro(API_TS.read_text(encoding="utf-8")) if x not in LOCAIS]
        pastas = sorted({str(tmp), str(tmp.resolve()), os.path.realpath(tmp), str(tmp).replace("\\", "/"),
                         str(tmp.resolve()).replace("\\", "/")}, key=len, reverse=True)

        if saida.exists():
            shutil.rmtree(saida)
        saida.mkdir(parents=True)
        respostas: dict[str, str] = {}
        falhas: list[str] = []
        for caminho in dict.fromkeys(gets + variacoes(c, hoje)):
            chave = chave_de(caminho)
            if chave in respostas:
                continue
            r = c.get(caminho)
            if r.status_code != 200:
                falhas.append(f"{r.status_code} {caminho}")
                continue
            dados = _mascarar(r.json(), pastas)
            if sobra_caminho(dados, pastas):
                raise SystemExit(f"sobrou caminho local em {caminho}")
            corpo = json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
            arquivo = hashlib.sha1(chave.encode("utf-8")).hexdigest()[:16] + ".json"
            (saida / arquivo).write_text(corpo, encoding="utf-8")
            respostas[chave] = arquivo
        faltam = [x for x in gets if chave_de(x) not in respostas]
        if faltam:
            raise SystemExit("consultas fixas sem resposta: " + "; ".join(f for f in falhas if f.split(" ", 1)[1] in faltam))
        for f in falhas:
            print("sem resposta (fica de fora):", f)

        agora = dt.datetime.now().time().replace(microsecond=0)
        manifesto = {"gerado_em": dt.datetime.combine(hoje, agora).isoformat(), "respostas": respostas}
        (saida / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=0), encoding="utf-8")
        return manifesto
    finally:
        if antes is None:
            os.environ.pop("HOTH_CONFIG", None)
        else:
            os.environ["HOTH_CONFIG"] = antes
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--saida", type=Path, default=RAIZ / "docs" / "app" / "dados")
    a = p.parse_args(argv)
    m = gravar(a.saida)
    tamanho = sum(f.stat().st_size for f in a.saida.iterdir())
    print(f"{len(m['respostas'])} respostas, {tamanho / 1024 / 1024:.1f} MB em {a.saida} (gravado em {m['gerado_em']})")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
