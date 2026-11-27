"""Resultados por mês para o Painel e o Dashboard, com a mesma regra das fórmulas da aba DRE da planilha.

Valor de uma conta no mês: a da DRE Manual, se a conta for manual; senão o SUBSTITUI de Ajustes DRE ou a soma dos
lançamentos. Nos dois casos soma-se o SOMA de Ajustes DRE. Saídas ficam negativas, como na planilha.
"""
from collections import defaultdict

from .texto import chave


def calcular(cont) -> dict:
    """Resultados dos meses fechados: linhas principais da DRE, orçamento do faturamento e despesas por conta."""
    est = cont.estrutura
    ano = est.ano
    lancado, manual, soma, substitui, orcado = (defaultdict(float) for _ in range(5))
    tem_substitui = set()
    for l in cont.lancamentos:
        if l.get("data") and l["data"].year == ano and l.get("conta"):
            lancado[(chave(l["conta"]), l["data"].month)] += float(l["valor"] or 0)
    for d in cont.dre_manual:
        if d["ano"] == ano:
            manual[(chave(d["conta"]), int(d["mes"]))] += float(d["valor"] or 0)
    for a in cont.ajustes:
        if a["ano"] != ano:
            continue
        k = (chave(a["conta"]), int(a["mes"]))
        if a["tipo"] == "SOMA":
            soma[k] += float(a["valor"] or 0)
        elif a["tipo"] == "SUBSTITUI":
            substitui[k] += float(a["valor"] or 0)
            tem_substitui.add(k)
    for o in cont.orcamento:
        if o["ano"] == ano:
            orcado[(chave(o["conta"]), int(o["mes"]))] += float(o["valor"] or 0)

    def real(conta, mes) -> float:
        k = (chave(conta.nome), mes)
        base = manual[k] if conta.dre_manual else substitui[k] if k in tem_substitui else lancado[k]
        return base + soma[k]

    meses = list(range(1, max(1, min(12, int(cont.meses_fechados or 1))) + 1))
    grupos = [g for g in est.grupos if g.entra_dre]
    por_grupo = {g.codigo: {m: sum(real(c, m) for c in est.contas_do_grupo(g.codigo, dre=True)) for m in meses} for g in grupos}
    acumulado_ate = lambda fim: {m: sum(por_grupo[g.codigo][m] for g in grupos[:fim + 1]) for m in meses}
    posicao = lambda texto: next((i for i, g in enumerate(grupos) if texto in chave(g.resultado_apos)), None)
    i_ebitda, i_lucro = posicao("EBITDA"), posicao("LUCRO LIQUIDO")
    if i_ebitda is None or i_lucro is None:
        raise ValueError("A aba Grupos não tem as linhas de resultado EBITDA e LUCRO LÍQUIDO.")
    ebitda, lucro = acumulado_ate(i_ebitda), acumulado_ate(i_lucro)
    base = next(g for g in grupos if g.base_percentual)
    # Na ordem da DRE: faturamento, impostos e CPV vêm antes das despesas operacionais
    i_cpv = next(i for i, g in enumerate(grupos) if g.codigo == "03")
    linhas = []
    for m in meses:
        fat, imp, cmv = por_grupo[base.codigo][m], por_grupo["02"][m], por_grupo["03"][m]
        linhas.append({"mes": m, "faturamento": round(fat, 2), "impostos": round(imp, 2), "cmv": round(cmv, 2),
                       "margem": round(fat + imp + cmv, 2), "despesas": round(ebitda[m] - fat - imp - cmv, 2),
                       "ebitda": round(ebitda[m], 2), "lucro": round(lucro[m], 2),
                       "orcado": round(sum(orcado[(chave(c.nome), m)] for c in est.contas_do_grupo(base.codigo, dre=True)), 2)})
    despesas = []
    for g in grupos[i_cpv + 1:i_ebitda + 1]:
        for c in est.contas_do_grupo(g.codigo, dre=True):
            valores = [round(real(c, m), 2) for m in meses]
            if any(valores):
                despesas.append({"conta": c.nome, "valores": valores})
    return {"ano": ano, "meses": linhas, "despesas_contas": despesas}


def bases(cont) -> dict:
    """{conta: [12 valores]} sem os Ajustes DRE: o que a DRE mostraria em cada mês só com lançamentos ou DRE Manual.
    A tela de ajustes mostra "antes → depois" a partir disso."""
    ano = cont.estrutura.ano
    lancado, manual = defaultdict(float), defaultdict(float)
    for l in cont.lancamentos:
        if l.get("data") and l["data"].year == ano and l.get("conta"):
            lancado[(chave(l["conta"]), l["data"].month)] += float(l["valor"] or 0)
    for d in cont.dre_manual:
        if d["ano"] == ano:
            manual[(chave(d["conta"]), int(d["mes"]))] += float(d["valor"] or 0)
    return {c.nome: [round((manual if c.dre_manual else lancado)[(chave(c.nome), m)], 2) for m in range(1, 13)]
            for c in cont.estrutura.contas if c.entra_dre}


def realizado_por_conta(cont) -> dict:
    """{conta: [12 valores]} da DRE já com os Ajustes DRE (mesma regra de `calcular`): o "realizado" que o orçamento
    compara com o previsto."""
    est = cont.estrutura
    ano = est.ano
    lancado, manual, soma, substitui = (defaultdict(float) for _ in range(4))
    tem_substitui = set()
    for l in cont.lancamentos:
        if l.get("data") and l["data"].year == ano and l.get("conta"):
            lancado[(chave(l["conta"]), l["data"].month)] += float(l["valor"] or 0)
    for d in cont.dre_manual:
        if d["ano"] == ano:
            manual[(chave(d["conta"]), int(d["mes"]))] += float(d["valor"] or 0)
    for a in cont.ajustes:
        if a["ano"] != ano:
            continue
        k = (chave(a["conta"]), int(a["mes"]))
        if a["tipo"] == "SOMA":
            soma[k] += float(a["valor"] or 0)
        elif a["tipo"] == "SUBSTITUI":
            substitui[k] += float(a["valor"] or 0)
            tem_substitui.add(k)

    def real(c, m):
        k = (chave(c.nome), m)
        return (manual[k] if c.dre_manual else substitui[k] if k in tem_substitui else lancado[k]) + soma[k]

    return {c.nome: [round(real(c, m), 2) for m in range(1, 13)] for c in est.contas if c.entra_dre}


def dfc(cont) -> dict:
    """Fluxo de caixa realizado (DFC), com a mesma regra da aba DFC: lançamentos por conta do plano (grupo da DFC),
    pela data do pagamento. Também devolve as linhas de controle e o saldo por banco."""
    est = cont.estrutura
    ano = est.ano
    por_conta = {chave(c.nome): c for c in est.contas}
    valores = defaultdict(lambda: [0.0] * 12)
    sem_conta, invalida = [0.0] * 12, [0.0] * 12
    movimento = defaultdict(lambda: [0.0] * 12)
    ultimo = 0
    for l in cont.lancamentos:
        d = l.get("data")
        if not d or d.year != ano:
            continue
        m, v = d.month - 1, float(l["valor"] or 0)
        ultimo = max(ultimo, d.month)
        movimento[l["banco"]][m] += v
        if not l.get("conta"):
            sem_conta[m] += v
        elif chave(l["conta"]) not in por_conta:
            invalida[m] += v
        else:
            valores[por_conta[chave(l["conta"])].nome][m] += v
    grupos = []
    for g in est.grupos:
        if not g.entra_dfc:
            continue
        contas = [{"conta": c.nome, "codigo": c.codigo, "valores": [round(x, 2) for x in valores[c.nome]]}
                  for c in est.contas_do_grupo(g.codigo, dre=False)]
        contas = [c for c in contas if any(c["valores"])]
        grupos.append({"codigo": g.codigo, "nome": g.nome, "natureza": g.natureza,
                       "valores": [round(sum(c["valores"][m] for c in contas), 2) for m in range(12)], "contas": contas})
    informados = {(chave(s["banco"]), int(s["ano"] or 0), int(s["mes"] or 0)): s["saldo"] for s in cont.saldos}
    bancos = []
    for b in est.bancos:
        saldo, finais, iniciais = b.saldo_inicial, [], []
        for m in range(12):
            iniciais.append(round(saldo, 2))
            saldo += movimento[b.nome][m]
            finais.append(round(saldo, 2))
        info = [informados.get((chave(b.nome), ano, m + 1)) for m in range(12)]
        if any(movimento[b.nome]) or b.saldo_inicial or any(i is not None for i in info):
            bancos.append({"banco": b.nome, "tipo": b.tipo, "inicial": iniciais, "final": finais,
                           "movimento": [round(x, 2) for x in movimento[b.nome]], "informado": info})
    total = [round(sum(movimento[b][m] for b in movimento), 2) for m in range(12)]
    return {"ano": ano, "ultimo_mes": ultimo, "grupos": grupos, "total": total, "bancos": bancos,
            "sem_classificacao": [round(x, 2) for x in sem_conta], "conta_invalida": [round(x, 2) for x in invalida]}
