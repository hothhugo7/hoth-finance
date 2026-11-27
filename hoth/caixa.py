"""Painel do Fluxo de Caixa: geração de caixa (realizado) e tendência / provisões (projetado).

REALIZADO — sai inteiro de `resultados.dfc` (mesma regra da aba DFC: lançamentos pela data do pagamento). Cada conta do
plano cai em UMA linha da cascata, pela categoria de `despesas.categoria_da_conta` (a mesma de Contas e Despesas):

    Recebimentos (grupos de natureza Entrada: 01, 08)
  − Saídas operacionais (Fornecedores, Pessoal, Tributos, Despesas operacionais e financeiras)
  = Geração operacional
  − Repasses (troca de cartão, devolução, troco)   − Retiradas dos sócios   − Investimentos   − Outros não operacionais
  = Geração de caixa
  ± Movimentações bancárias (grupo 12)   ± lançamentos sem conta
  = Variação do saldo  (== total da DFC no mês, por construção)

PROJETADO — nada aqui é dado novo: "programado" são os títulos do RET em aberto e as entradas lançadas (firmes);
"tendência" é a média dos últimos 3 meses FECHADOS da cascata acima; "a provisionar" = quanto a média de saídas
operacionais passa do que já está programado (o que ainda deve aparecer: folha, impostos, contas sem boleto). Tudo o
que é estimativa vem marcado como tal.
"""
import datetime as dt
from collections import defaultdict

from . import resultados
from .despesas import EXCLUIDO, categoria_da_conta
from .texto import chave

OPERACIONAIS = ("Fornecedores", "Pessoal", "Tributos", "Despesas operacionais", "Despesas financeiras")
LINHAS = ["recebimentos", "saidas_operacionais", "repasses", "retiradas", "investimentos", "outros", "movimentacoes"]
MESES_BASE = 3


def _linha(conta, grupo_natureza: str, valor: float) -> str:
    if conta is None:
        return "outros"
    cat = categoria_da_conta(conta)
    if cat is EXCLUIDO:
        return "movimentacoes"
    if grupo_natureza == "Entrada" or (valor > 0 and cat not in OPERACIONAIS and cat != "Repasses"):
        return "recebimentos"
    if cat in OPERACIONAIS:
        return "saidas_operacionais"
    return {"Repasses": "repasses", "Retiradas dos sócios": "retiradas", "Investimentos": "investimentos"}.get(cat, "outros")


def realizado(cont, d: dict | None = None) -> dict:
    """Cascata mensal da geração de caixa a partir da DFC. Valores com sinal (saídas negativas)."""
    d = d or resultados.dfc(cont)
    por_nome = {chave(c.nome): c for c in cont.estrutura.contas}
    linhas = {k: [0.0] * 12 for k in LINHAS}
    for g in d["grupos"]:
        for c in g["contas"]:
            conta = por_nome.get(chave(c["conta"]))
            for m, v in enumerate(c["valores"]):
                if v:
                    linhas[_linha(conta, g["natureza"], v)][m] += v
    for m in range(12):   # sem conta / conta inválida: não somem, ficam em "outros"
        linhas["outros"][m] += d["sem_classificacao"][m] + d["conta_invalida"][m]
    r2 = lambda xs: [round(x, 2) for x in xs]
    op = [linhas["recebimentos"][m] + linhas["saidas_operacionais"][m] for m in range(12)]
    ger = [op[m] + linhas["repasses"][m] + linhas["retiradas"][m] + linhas["investimentos"][m] + linhas["outros"][m] for m in range(12)]
    var = [ger[m] + linhas["movimentacoes"][m] for m in range(12)]
    saldo = [round(sum(b["final"][m] for b in d["bancos"]), 2) for m in range(12)]
    inicial = round(sum(b["inicial"][0] for b in d["bancos"]), 2)
    # composição das entradas e saídas (por grupo da DFC, sem o 12), para as roscas
    grupos = [{"codigo": g["codigo"], "nome": g["nome"], "natureza": g["natureza"], "valores": g["valores"]}
              for g in d["grupos"] if g["codigo"] != "12" and any(g["valores"])]
    return {"ano": d["ano"], "ultimo_mes": d["ultimo_mes"], "meses_fechados": cont.meses_fechados,
            **{k: r2(v) for k, v in linhas.items()}, "geracao_operacional": r2(op), "geracao_caixa": r2(ger),
            "variacao": r2(var), "total_dfc": d["total"], "saldo_inicial": inicial, "saldo_final": saldo,
            "bancos": [{"banco": b["banco"], "tipo": b["tipo"], "inicial": b["inicial"], "final": b["final"]} for b in d["bancos"]],
            "grupos": grupos}


def _media(xs: list[float], meses: list[int]) -> float:
    return sum(xs[m - 1] for m in meses) / len(meses) if meses else 0.0


def projetado(cont, real: dict, movimentos: list[dict], entradas: list[dict], hoje: dt.date, sugestao: dict | None = None,
              meses_a_frente: int = 3) -> dict:
    """Tendência dos próximos meses e o que ainda falta provisionar. `movimentos` = títulos do RET em aberto
    (data, valor, categoria), como no Fluxo projetado; `entradas` = entradas lançadas por você."""
    mf = cont.meses_fechados
    base = list(range(max(1, mf - MESES_BASE + 1), mf + 1)) if mf else []
    media = {k: _media(real[k], base) for k in LINHAS + ["geracao_operacional", "geracao_caixa"]}
    pessoal_trib = _media_contas(cont, real, base)

    abertos = [m for m in movimentos if m.get("tipo", "projetado") == "projetado"]
    vencidos = [m for m in abertos if m.get("situacao") == "vencido" or m["data"] < hoje]
    futuros = [m for m in abertos if m not in vencidos]
    meses = []
    ano, mes = hoje.year, hoje.month
    for _ in range(meses_a_frente):
        prog = [m for m in futuros if (m["data"].year, m["data"].month) == (ano, mes)]
        ent = sum(float(e["valor"]) for e in entradas if isinstance(e.get("data"), dt.date) and e["data"] >= hoje
                  and (e["data"].year, e["data"].month) == (ano, mes))
        programado = sum(float(m["valor"]) for m in prog)
        if (ano, mes) == (hoje.year, hoje.month):
            programado += sum(float(m["valor"]) for m in vencidos)   # vencidos em aberto caem no mês corrente
        saida_media = -media["saidas_operacionais"]
        corrente = (ano, mes) == (hoje.year, hoje.month) and ano == real["ano"]
        ja_pago = -real["saidas_operacionais"][mes - 1] if corrente else 0.0       # o mês corrente já tem parte paga
        ja_recebido = real["recebimentos"][mes - 1] if corrente else 0.0
        meses.append({"ano": ano, "mes": mes, "corrente": corrente, "ja_pago": round(ja_pago, 2), "ja_recebido": round(ja_recebido, 2),
                      "programado": round(programado, 2), "entradas_lancadas": round(ent, 2),
                      "por_categoria": {c: round(sum(float(m["valor"]) for m in prog if m["categoria"] == c), 2)
                                        for c in sorted({m["categoria"] for m in prog})},
                      "saida_media": round(saida_media, 2), "a_provisionar": round(max(0.0, saida_media - ja_pago - programado), 2),
                      "recebimento_tendencia": round(media["recebimentos"], 2),
                      "geracao_tendencia": round(media["geracao_caixa"], 2)})
        mes += 1
        if mes > 12:
            ano, mes = ano + 1, 1

    # saldo: o último saldo conhecido nos bancos e a tendência (média da geração de caixa dos meses-base) daí em diante
    ultimo = real["ultimo_mes"] or mf
    saldo_atual = real["saldo_final"][ultimo - 1] if ultimo else real["saldo_inicial"]
    tendencia_saldo, s = [], saldo_atual
    for x in meses:
        s += media["geracao_caixa"]
        tendencia_saldo.append(round(s, 2))

    # próximas 5 semanas: o que está programado (firme) e o recebimento médio por dia da semana (estimado)
    semanas = []
    dias_sem = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    por_dia = (sugestao or {}).get("por_dia_semana", {})
    for w in range(5):
        ini = hoje + dt.timedelta(days=7 * w)
        fim = ini + dt.timedelta(days=6)
        noper = [m for m in futuros if ini <= m["data"] <= fim]
        sai = sum(float(m["valor"]) for m in noper) + (sum(float(m["valor"]) for m in vencidos) if w == 0 else 0.0)
        est = sum(por_dia.get(dias_sem[(ini + dt.timedelta(days=i)).weekday()], 0.0) for i in range(7))
        ent = sum(float(e["valor"]) for e in entradas if isinstance(e.get("data"), dt.date) and ini <= e["data"] <= fim)
        semanas.append({"inicio": ini.isoformat(), "fim": fim.isoformat(), "programado": round(sai, 2),
                        "titulos": len(noper) + (len(vencidos) if w == 0 else 0),
                        "entradas_lancadas": round(ent, 2), "recebimento_estimado": round(est, 2)})

    return {"hoje": hoje.isoformat(), "meses_base": base, "media": {k: round(v, 2) for k, v in media.items()},
            "provisoes": pessoal_trib, "meses": meses, "saldo_atual": round(saldo_atual, 2), "mes_saldo": ultimo,
            "tendencia_saldo": tendencia_saldo, "semanas": semanas,
            "vencidos": {"quantidade": len(vencidos), "valor": round(sum(float(m["valor"]) for m in vencidos), 2)}}


def _media_contas(cont, real: dict, base: list[int]) -> list[dict]:
    """Obrigações recorrentes que normalmente não vêm como boleto do RET (folha e impostos): média mensal por conta."""
    d = resultados.dfc(cont)
    por_nome = {chave(c.nome): c for c in cont.estrutura.contas}
    itens = []
    for g in d["grupos"]:
        for c in g["contas"]:
            conta = por_nome.get(chave(c["conta"]))
            cat = categoria_da_conta(conta) if conta else None
            if cat in ("Pessoal", "Tributos"):
                v = -_media(c["valores"], base)
                if v > 0.005:
                    itens.append({"conta": c["conta"], "categoria": cat, "media": round(v, 2)})
    return sorted(itens, key=lambda x: -x["media"])
