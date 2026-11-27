"""Fechamento do mês: o que conferir antes de passar "Meses fechados" adiante.

A checagem avisa, não bloqueia: com pendência, o usuário pode fechar mesmo assim, escrevendo o motivo.
"""
from .texto import chave


def checar(cont, dfc: dict, mes: int) -> list[dict]:
    """Pendências do mês `mes` do ano base. Cada item: {tipo, texto, quantidade, valor}. Vazio = pronto para fechar.

    - sem_classificacao: lançamentos do mês sem conta (ficariam fora da DRE).
    - manual_vazia: contas de DRE Manual sem valor no mês (faturamento da Curva ABC, CPV, pró-labore…).
    - saldo_divergente: banco cujo saldo calculado no fim do mês difere do saldo informado do extrato
      (o informado do mês seguinte = saldo de abertura, como na DFC).
    """
    ano = cont.estrutura.ano
    saida = []
    sem = [l for l in cont.lancamentos if l.get("data") and l["data"].year == ano and l["data"].month == mes and not l.get("conta")]
    if sem:
        saida.append({"tipo": "sem_classificacao", "texto": f"{len(sem)} lançamento(s) sem classificação no mês",
                      "quantidade": len(sem), "valor": round(sum(float(l["valor"] or 0) for l in sem), 2)})
    com_valor = {chave(d["conta"]) for d in cont.dre_manual if d["ano"] == ano and int(d["mes"]) == mes and d["valor"] not in (None, "")}
    vazias = [c for c in cont.estrutura.contas if c.dre_manual and getattr(c, "ativa", True) and chave(c.nome) not in com_valor]
    if vazias:
        saida.append({"tipo": "manual_vazia", "texto": "DRE Manual sem valor: " + ", ".join(c.nome for c in vazias),
                      "quantidade": len(vazias), "valor": 0.0})
    for b in dfc.get("bancos", []):
        info = b["informado"][mes] if mes < 12 else None
        if info is None:
            continue
        dif = round(float(info) - float(b["final"][mes - 1]), 2)
        if abs(dif) > 0.005:
            saida.append({"tipo": "saldo_divergente", "texto": f"{b['banco']}: saldo calculado difere do extrato",
                          "quantidade": 1, "valor": dif})
    return saida
