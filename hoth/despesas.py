"""Contas e Despesas: o que foi pago (pela data do pagamento, como na DFC) e o que ainda falta pagar.

Pagamentos = lançamentos de saída do ano, menos o grupo 12 (transferências entre contas próprias e aplicações não são
despesa). Cada saída cai em UMA categoria, pela regra de `categoria_da_conta` (uma conta nunca entra em duas). Contas a
pagar = títulos do RET em aberto (situações "vencido" e "a vencer" da conciliação), por faixa de vencimento; as demais
situações (no malote, aguardando fatura, baixado sem prova) aparecem à parte, sem misturar.
"""
import datetime as dt
import re
from collections import defaultdict

from .texto import chave

CATEGORIAS = ["Fornecedores", "Pessoal", "Tributos", "Despesas operacionais", "Despesas financeiras",
              "Retiradas dos sócios", "Investimentos", "Repasses", "Outros desembolsos"]
REGRAS = {
    "Fornecedores": "grupo 03 (CPV e fornecedores de mercadoria)",
    "Pessoal": "grupo 07 (salários, encargos, pró-labore, benefícios)",
    "Tributos": "grupo 02 (impostos sobre a receita)",
    "Despesas operacionais": "grupos 04, 05 e 06 (custos indiretos, comerciais, administrativas)",
    "Despesas financeiras": "contas com TARIFA, BANCÁRIA, IOF ou JUROS no nome",
    "Retiradas dos sócios": "contas de RETIRADA e DESPESAS PESSOAIS DE SÓCIOS, e o grupo 11",
    "Investimentos": "grupo 10 (bens e aquisições)",
    "Repasses": "contas do grupo 09 que só entram no caixa: troca de cartão, devolução de valor/para cliente, troco (não são despesa da loja)",
    "Outros desembolsos": "o restante: não operacionais e saídas sem classificação",
}
FINANCEIRAS = ("TARIFA", "BANCARIA", "IOF", "JUROS")
RETIRADAS = ("RETIRADA", "DESPESAS PESSOAIS DE SOCIOS")
EXCLUIDO = None   # grupo 12: movimentação entre contas próprias


def categoria_da_conta(conta) -> str | None:
    """Categoria de pagamento de uma conta do plano (None = não é pagamento: grupo 12)."""
    if conta is None:
        return "Outros desembolsos"
    g, nome = conta.grupo, chave(conta.nome)
    if g == "12":
        return EXCLUIDO
    if any(p in nome for p in FINANCEIRAS):
        return "Despesas financeiras"
    if g == "09" and not conta.entra_dre:   # troca de cartão, devolução, troco: dinheiro que só passa pelo caixa
        return "Repasses"
    if any(p in nome for p in RETIRADAS) or g == "11":
        return "Retiradas dos sócios"
    return {"03": "Fornecedores", "02": "Tributos", "07": "Pessoal", "04": "Despesas operacionais",
            "05": "Despesas operacionais", "06": "Despesas operacionais", "10": "Investimentos"}.get(g, "Outros desembolsos")


_CODIGO_NOME = re.compile(r"^\d{3,6}\s*-\s*(.+)$")
_RUIDO = re.compile(r"^(PAGAMENTO DE BOLETO OUTROS BANCOS|PAGAMENTO DE BOLETO|PAGAMENTO DE TITULO|PGTO FORNEC TIT PROPRIOS|PGTO FORNEC\w*|"
                    r"PGTO QR CODE PIX|PGTO|PAGAMENTO|PIX ENVIADO|PIX AGENDADO|TRANSF PIX ENVIADA|BOLETO)\s*", re.I)
_SO_NUMERO = re.compile(r"^[\d.\s/-]*$")
SEM_FAVORECIDO = "TÍTULOS SANTANDER SEM FAVORECIDO (sem comprovante)"


def nome_fornecedor(l: dict, favorecidos: dict) -> str:
    """Quem recebeu o pagamento, do jeito mais confiável disponível."""
    fav = (favorecidos or {}).get(l.get("id"))
    if fav:
        return str(fav).strip().upper()
    desc = str(l.get("descricao") or "").strip()
    m = _CODIGO_NOME.match(desc)
    if m:
        return m.group(1).strip().upper()
    resto = _RUIDO.sub("", desc).strip(" -")
    if _SO_NUMERO.match(resto):   # "PAGAMENTO DE TITULO 4204.49…": só o número da conta, sem quem recebeu
        return SEM_FAVORECIDO
    return resto.upper()[:60]


def calcular(cont, carteira, resultado, de: int, ate: int, hoje: dt.date | None = None, favorecidos: dict | None = None) -> dict:
    hoje = hoje or dt.date.today()
    ano = cont.estrutura.ano
    por_nome = {chave(c.nome): c for c in cont.estrutura.contas}
    meses = list(range(de, ate + 1))
    anteriores = list(range(de - len(meses), de)) if de - len(meses) >= 1 else []
    por_cat = {"atual": defaultdict(float), "anterior": defaultdict(float)}
    por_mes = defaultdict(lambda: defaultdict(float))
    por_conta, maiores = defaultdict(float), []
    excluido = 0.0
    for l in cont.lancamentos:
        d = l.get("data")
        v = float(l.get("valor") or 0)
        if not d or d.year != ano or v >= 0:
            continue
        conta = por_nome.get(chave(l.get("conta") or "")) if l.get("conta") else None
        cat = categoria_da_conta(conta)
        m = d.month
        if cat is EXCLUIDO:
            if m in meses:
                excluido += -v
            continue
        por_mes[m][cat] += -v
        if m in meses:
            por_cat["atual"][cat] += -v
            por_conta[(conta.nome if conta else "SEM CLASSIFICAÇÃO", cat)] += -v
            maiores.append({"data": d.isoformat(), "descricao": l.get("descricao") or "", "banco": l.get("banco") or "",
                            "conta": conta.nome if conta else "", "categoria": cat, "valor": round(-v, 2)})
        elif m in anteriores:
            por_cat["anterior"][cat] += -v
    total = sum(por_cat["atual"].values())
    maiores.sort(key=lambda x: -x["valor"])

    # fornecedores: as saídas da categoria Fornecedores, pelo nome de quem recebeu — favorecido do comprovante
    # (Santander), "código - nome" da descrição (Caixa Loja, lotérica) ou a própria descrição
    fornec = defaultdict(lambda: {"valor": 0.0, "boletos": 0})
    for l in cont.lancamentos:
        d, v = l.get("data"), float(l.get("valor") or 0)
        if not d or d.year != ano or d.month not in meses or v >= 0:
            continue
        conta = por_nome.get(chave(l.get("conta") or "")) if l.get("conta") else None
        if categoria_da_conta(conta) != "Fornecedores":
            continue
        f = fornec[nome_fornecedor(l, favorecidos)]
        f["valor"] += -v
        f["boletos"] += 1

    # contas a pagar: em aberto, por vencimento
    faixas = {"vencidas": 0.0, "7 dias": 0.0, "15 dias": 0.0, "30 dias": 0.0, "depois": 0.0}
    qtd = defaultdict(int)
    outras = defaultdict(lambda: {"quantidade": 0, "valor": 0.0})
    proximos = []
    for t in carteira.titulos:
        s = resultado.get(t["id"], {}).get("situacao", "")
        valor = float(t.get("valor") or 0)
        if s in ("vencido", "a_vencer"):
            venc = t.get("vencimento")
            dias = (venc - hoje).days if venc else -1
            f = "vencidas" if s == "vencido" or dias < 0 else "7 dias" if dias <= 7 else "15 dias" if dias <= 15 else "30 dias" if dias <= 30 else "depois"
            faixas[f] += valor
            qtd[f] += 1
            proximos.append({"fornecedor": t.get("fornecedor") or "", "vencimento": venc.isoformat() if venc else "", "valor": round(valor, 2),
                             "dias": dias, "situacao": s, "documento": t.get("documento") or ""})
        elif s in ("no_malote", "aguardando_fatura", "baixado_sem_prova"):
            outras[s]["quantidade"] += 1
            outras[s]["valor"] += valor
    proximos.sort(key=lambda x: (x["vencimento"] or "9999", -x["valor"]))

    r2 = lambda x: round(x, 2)
    return {
        "ano": ano, "meses": meses, "anteriores": anteriores, "hoje": hoje.isoformat(), "regras": REGRAS,
        "total_pago": r2(total), "total_anterior": r2(sum(por_cat["anterior"].values())), "transferencias_fora": r2(excluido),
        "categorias": [{"categoria": c, "valor": r2(por_cat["atual"][c]), "anterior": r2(por_cat["anterior"][c])} for c in CATEGORIAS],
        "por_mes": [{"mes": m, **{c: r2(por_mes[m][c]) for c in CATEGORIAS}} for m in range(1, 13)],
        "contas": [{"conta": k[0], "categoria": k[1], "valor": r2(v)} for k, v in sorted(por_conta.items(), key=lambda x: -x[1])[:30]],
        "maiores": maiores[:30],
        "fornecedores": [{"fornecedor": k, "valor": r2(v["valor"]), "boletos": v["boletos"]}
                         for k, v in sorted(fornec.items(), key=lambda x: -x[1]["valor"])[:30]],
        "fornecedores_total": r2(sum(v["valor"] for v in fornec.values())),
        "a_pagar": {"faixas": [{"faixa": f, "valor": r2(v), "quantidade": qtd[f]} for f, v in faixas.items()],
                    "total": r2(sum(faixas.values())), "proximos": proximos[:60],
                    "fora": [{"situacao": s, **{k: r2(v) if k == "valor" else v for k, v in o.items()}} for s, o in outras.items()]},
    }
