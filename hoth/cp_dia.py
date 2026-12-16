"""Contas a pagar — assistente do dia, só com o RET.

A única fonte é o relatório de contas a pagar em aberto do RET, importado de manhã. A regra é a do próprio RET:
quem continua em aberto falta pagar; quem saiu do RET (baixado) foi pago. Não lê extrato, comprovante, malote nem fatura.
"""
import datetime as dt

DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def _item(t: dict) -> dict:
    return {"id": t["id"], "fornecedor": t["fornecedor"], "documento": str(t.get("documento") or ""),
            "parcela": t.get("parcela"), "valor": round(float(t.get("valor") or 0), 2),
            "vencimento": t["vencimento"].isoformat(), "banco_ret": t.get("banco_ret") or "",
            "baixa_ret": t["baixa_ret"].isoformat() if isinstance(t.get("baixa_ret"), dt.date) else None}


def _soma(itens) -> float:
    return round(sum(x["valor"] for x in itens), 2)


def montar(titulos: list[dict], *, hoje: dt.date, ultima_importacao=None) -> dict:
    validos = [t for t in titulos if isinstance(t.get("vencimento"), dt.date) and t.get("marca") not in ("cancelado", "substituido")]
    aberto = lambda t: t.get("no_ret") != "Não"
    # na segunda-feira, sábado e domingo contam como hoje
    inicio = hoje
    while (inicio - dt.timedelta(days=1)).weekday() >= 5:
        inicio -= dt.timedelta(days=1)
    do_dia = [t for t in validos if inicio <= t["vencimento"] <= hoje]
    faltam = sorted((_item(t) for t in do_dia if aberto(t)), key=lambda x: -x["valor"])
    pagos = sorted((_item(t) for t in do_dia if not aberto(t)), key=lambda x: -x["valor"])
    atrasados = sorted((_item(t) for t in validos if t["vencimento"] < inicio and aberto(t)), key=lambda x: x["vencimento"])
    proximos = []
    for i in range(1, 8):
        d = hoje + dt.timedelta(days=i)
        ts = [t for t in validos if t["vencimento"] == d and aberto(t)]
        proximos.append({"data": d.isoformat(), "dia": DIAS[d.weekday()], "quantidade": len(ts),
                         "valor": round(sum(float(t.get("valor") or 0) for t in ts), 2)})
    ult = ultima_importacao.date() if isinstance(ultima_importacao, dt.datetime) else ultima_importacao
    return {"hoje": hoje.isoformat(), "de": inicio.isoformat(), "ate": hoje.isoformat(),
            "ultima_importacao": ultima_importacao.isoformat() if hasattr(ultima_importacao, "isoformat") else None,
            "importado_hoje": ult == hoje,
            "faltam": faltam, "valor_faltam": _soma(faltam), "pagos": pagos, "valor_pagos": _soma(pagos),
            "quantidade": len(do_dia), "total": round(sum(float(t.get("valor") or 0) for t in do_dia), 2),
            "atrasados": atrasados, "valor_atrasados": _soma(atrasados), "proximos": proximos}


def buscar(titulos: list[dict], termos: list[str], texto) -> list[dict]:
    """Títulos do RET que têm todos os termos (texto(t) devolve o que a busca enxerga), do vencimento mais novo."""
    achados = [t for t in titulos if isinstance(t.get("vencimento"), dt.date) and t.get("marca") != "substituido"
               and all(x in texto(t) for x in termos)]
    achados.sort(key=lambda t: t["vencimento"], reverse=True)
    return [{**_item(t), "situacao": "em aberto no RET" if t.get("no_ret") != "Não" else "pago (saiu do RET)"} for t in achados[:200]]
