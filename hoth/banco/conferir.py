"""Conferência planilha × banco: os mesmos dados (tabela por tabela, campo a campo, sem tolerância) e os mesmos números
(DRE, DFC, resultados, geração de caixa, mês a mês, tolerância de 0,005). Nada aqui calcula diferente: os indicadores
saem das mesmas funções que o app usa, rodadas sobre os dois `Conteudo`.
"""
from dataclasses import asdict

from .. import caixa, dre
from ..resultados import calcular, dfc, realizado_por_conta

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
TOL = 0.005
LIMITE = 20


def mesmo(x, y) -> bool:
    """Igualdade estrita: mesmo valor E mesmo tipo (1 ≠ 1.0 ≠ True ≠ "1"), recursiva em listas e dicts."""
    if type(x) is not type(y):
        return False
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(mesmo(x[k], y[k]) for k in x)
    if isinstance(x, (list, tuple)):
        return len(x) == len(y) and all(mesmo(a, b) for a, b in zip(x, y))
    return x == y


def _r(v) -> str:
    return f"{v!r} ({type(v).__name__})"


def _item(grupo, nome, diferencas, esperado, obtido):
    return {"grupo": grupo, "nome": nome, "ok": not diferencas, "esperado": esperado, "obtido": obtido,
            "diferencas": diferencas[:LIMITE] + ([f"… e mais {len(diferencas) - LIMITE}"] if len(diferencas) > LIMITE else [])}


def _contagem(a: list, b: list) -> str:
    d = len(b) - len(a)
    return f"{len(b)} linhas" + (f" ({d} linha{'s' if abs(d) > 1 else ''} a {'mais' if d > 0 else 'menos'})" if d else "")


def _lista(grupo, nome, a: list, b: list, rotulo=lambda x, i: f"linha {i + 1}"):
    """Compara duas listas na mesma ordem, campo a campo e exato."""
    difs = []
    for i, (x, y) in enumerate(zip(a, b)):
        if not mesmo(x, y):
            if isinstance(x, dict) and isinstance(y, dict):
                campos = [k for k in x.keys() | y.keys() if k not in x or k not in y or not mesmo(x[k], y[k])]
                difs.append(f"{rotulo(x, i)}: " + "; ".join(f"{k} {_r(x.get(k))} → {_r(y.get(k))}" for k in sorted(campos)))
            else:
                difs.append(f"{rotulo(x, i)}: {_r(x)} → {_r(y)}")
    if len(a) != len(b):
        difs.insert(0, f"quantidade: planilha {len(a)}, banco {len(b)}")
    return _item(grupo, nome, difs, f"{len(a)} linhas", _contagem(a, b))


def _lancamentos(a: list, b: list):
    """Posição a posição (o ID não é único na planilha), estrito no tipo, e com a quantidade."""
    it = _lista("dados", "Lançamentos", a, b, lambda x, i: f"linha {i + 1} (ID {x.get('id') or 'vazio'})")
    it["esperado"] = f"{len(a)} lançamentos"
    it["obtido"] = _contagem(a, b).replace("linhas", "lançamentos")
    return it


def _num(difs, rotulo, x, y):
    x, y = float(x or 0), float(y or 0)
    if abs(x - y) > TOL:
        difs.append(f"{rotulo}: {x:,.2f} → {y:,.2f} (dif. {y - x:,.2f})".replace(",", "X").replace(".", ",").replace("X", "."))


def _indicadores_mes(m, ra, rb):
    """ra/rb = dict de indicadores já calculados para planilha e banco."""
    difs = []
    i = m - 1
    for conta in sorted(ra["rpc"].keys() | rb["rpc"].keys()):
        _num(difs, f"DRE conta {conta}", ra["rpc"].get(conta, [0] * 12)[i], rb["rpc"].get(conta, [0] * 12)[i])
    for la, lb in zip(ra["dre"]["linhas"], rb["dre"]["linhas"]):
        nome = la.get("nome")
        _num(difs, f"DRE {nome} (realizado)", la["valores"][i], lb["valores"][i])
        _num(difs, f"DRE {nome} (orçado)", la.get("orcado", [0] * 12)[i], lb.get("orcado", [0] * 12)[i])
    if len(ra["dre"]["linhas"]) != len(rb["dre"]["linhas"]):
        difs.append("DRE: número de linhas diferente")
    ga = {g["codigo"]: g for g in ra["dfc"]["grupos"]}
    gb = {g["codigo"]: g for g in rb["dfc"]["grupos"]}
    for cod in sorted(ga.keys() | gb.keys()):
        _num(difs, f"DFC grupo {cod}", (ga.get(cod) or {"valores": [0] * 12})["valores"][i], (gb.get(cod) or {"valores": [0] * 12})["valores"][i])
        ca = {c["conta"]: c["valores"][i] for c in (ga.get(cod) or {"contas": []})["contas"]}
        cb = {c["conta"]: c["valores"][i] for c in (gb.get(cod) or {"contas": []})["contas"]}
        for c in sorted(ca.keys() | cb.keys()):
            _num(difs, f"DFC conta {c}", ca.get(c), cb.get(c))
    _num(difs, "DFC variação do caixa", ra["dfc"]["total"][i], rb["dfc"]["total"][i])
    ba = {b["banco"]: b for b in ra["dfc"]["bancos"]}
    bb = {b["banco"]: b for b in rb["dfc"]["bancos"]}
    for nome in sorted(ba.keys() | bb.keys()):
        _num(difs, f"Saldo final {nome}", (ba.get(nome) or {"final": [0] * 12})["final"][i], (bb.get(nome) or {"final": [0] * 12})["final"][i])
    ma = {x["mes"]: x for x in ra["res"]["meses"]}
    mb = {x["mes"]: x for x in rb["res"]["meses"]}
    for k in ("faturamento", "cmv", "impostos", "margem", "despesas", "ebitda", "lucro"):
        _num(difs, k.capitalize(), (ma.get(m) or {}).get(k), (mb.get(m) or {}).get(k))
    for k in ("recebimentos", "geracao_operacional", "geracao_caixa", "variacao"):
        _num(difs, f"Caixa {k.replace('_', ' ')}", ra["cx"][k][i], rb["cx"][k][i])
    return difs


def _indicadores(cont):
    return {"rpc": realizado_por_conta(cont), "dre": dre.completa(cont), "dfc": dfc(cont), "res": calcular(cont),
            "cx": caixa.realizado(cont)}


def conferir(cont_planilha, regras_planilha: dict, cont_banco, regras_banco: dict) -> dict:
    a, b = cont_planilha, cont_banco
    ea, eb = a.estrutura, b.estrutura
    itens = []
    cab = [f"{k}: {x!r} → {y!r}" for k, x, y in (("empresa", ea.empresa, eb.empresa), ("ano", ea.ano, eb.ano),
                                                  ("meses fechados", a.meses_fechados, b.meses_fechados)) if not mesmo(x, y)]
    itens.append(_item("dados", "Capa (empresa, ano, meses fechados)", cab, f"{ea.empresa} · {ea.ano} · {a.meses_fechados}",
                       f"{eb.empresa} · {eb.ano} · {b.meses_fechados}"))
    itens.append(_lista("dados", "Grupos", [asdict(g) for g in ea.grupos], [asdict(g) for g in eb.grupos], lambda x, i: f"grupo {x['codigo']}"))
    itens.append(_lista("dados", "Plano de contas", [asdict(c) for c in ea.contas], [asdict(c) for c in eb.contas], lambda x, i: f"conta {x['codigo']}"))
    itens.append(_lista("dados", "Bancos", [asdict(c) for c in ea.bancos], [asdict(c) for c in eb.bancos], lambda x, i: f"banco {x['nome']}"))
    itens.append(_lancamentos(a.lancamentos, b.lancamentos))
    itens.append(_lista("dados", "Saldos informados", a.saldos, b.saldos))
    itens.append(_lista("dados", "Ajustes DRE", a.ajustes, b.ajustes))
    itens.append(_lista("dados", "Orçamento", a.orcamento, b.orcamento))
    itens.append(_lista("dados", "DRE Manual", a.dre_manual, b.dre_manual))
    itens.append(_lista("dados", "Auditoria (histórico da planilha)", a.auditoria, b.auditoria))
    difr = [f"{k}: {_r(regras_planilha.get(k))} → {_r(regras_banco.get(k))}" for k in sorted(regras_planilha.keys() | regras_banco.keys())
            if not mesmo(regras_planilha.get(k), regras_banco.get(k))]
    itens.append(_item("regras", "Regras fixas de classificação", difr, f"{len(regras_planilha)} regras", f"{len(regras_banco)} regras"))
    ia, ib = _indicadores(a), _indicadores(b)
    for m in range(1, 13):
        difs = _indicadores_mes(m, ia, ib)
        itens.append(_item("indicadores", f"Indicadores · {MESES[m - 1]}", difs, "DRE, DFC, resultados e caixa do mês",
                           "iguais" if not difs else f"{len(difs)} diferença(s)"))
    return {"ok": all(i["ok"] for i in itens), "itens": itens}
