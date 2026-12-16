"""Contas a Pagar — o dia: o que vence hoje, o que ficou para trás, os próximos dias e os alertas.

Usa o resultado da conciliação (situação de cada título).
"""
import datetime as dt
from collections import defaultdict

from .conciliacao import SITUACOES, tolerancia

ABERTOS = {"a_vencer", "vencido"}
from .conciliacao import PAGOS


def _data(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def dias_uteis_entre(a: dt.date, b: dt.date) -> int:
    """Dias úteis (seg–sex) de a até b, sem contar a."""
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        n += d.weekday() < 5
    return n


def _item(t, r):
    return {"id": t["id"], "fornecedor": t["fornecedor"], "documento": t.get("documento", ""), "valor": float(t["valor"] or 0),
            "vencimento": t["vencimento"].isoformat(), "situacao": r.get("situacao", ""),
            "situacao_texto": SITUACOES.get(r.get("situacao", ""), ""), "prova": r.get("prova", ""), "marca": t.get("marca") or "",
            "malote": r.get("malote", ""), "banco_ret": t.get("banco_ret", ""),
            "data_pagamento": _data(r.get("data_pagamento")).isoformat() if _data(r.get("data_pagamento")) else None,
            "valor_pago": r.get("valor_pago"), "banco_pagamento": r.get("banco_pagamento", "")}


def montar(titulos: list[dict], resultado: dict, *, hoje: dt.date, ultima_importacao=None,
           dias_sem_prova: int = 5, malotes_envio: dict | None = None, dias_malote: int = 10) -> dict:
    validos = [t for t in titulos if isinstance(t.get("vencimento"), dt.date)]
    sit = lambda t: resultado.get(t["id"], {}).get("situacao", "")
    vivos = [t for t in validos if sit(t) not in ("cancelado", "substituido")]

    vencem_hoje = [_item(t, resultado.get(t["id"], {})) for t in vivos if t["vencimento"] == hoje]
    vencidos = [_item(t, resultado.get(t["id"], {})) for t in vivos if sit(t) == "vencido"]
    ontem_util = hoje - dt.timedelta(days=1)
    while ontem_util.weekday() >= 5:
        ontem_util -= dt.timedelta(days=1)
    conferidos = [_item(t, resultado.get(t["id"], {})) for t in vivos if sit(t) in PAGOS
                  and _data(resultado.get(t["id"], {}).get("data_pagamento")) and _data(resultado[t["id"]]["data_pagamento"]) >= ontem_util]

    # próximos 7 dias: títulos ainda sem pagamento
    proximos = []
    for i in range(1, 8):
        d = hoje + dt.timedelta(days=i)
        ts = [t for t in vivos if t["vencimento"] == d and sit(t) not in PAGOS]
        proximos.append({"data": d.isoformat(), "titulos": len(ts), "valor": round(sum(float(t["valor"] or 0) for t in ts), 2),
                         "no_malote": sum(1 for t in ts if sit(t) == "no_malote")})

    alertas = []

    def alerta(tipo, titulo, detalhe, valor=None, id_=None, nivel="alerta"):
        alertas.append({"tipo": tipo, "titulo": titulo, "detalhe": detalhe, "valor": valor, "id": id_, "nivel": nivel})

    for t in vivos:
        s = sit(t)
        r = resultado.get(t["id"], {})
        v = float(t["valor"] or 0)
        if t["vencimento"] == hoje and s in ABERTOS:
            alerta("vence_hoje", f"Vence hoje: {t['fornecedor']}", "sem malote e sem pagamento encontrado", v, t["id"], "erro")
        elif s == "vencido":
            atraso = (hoje - t["vencimento"]).days
            alerta("vencido", f"Vencido há {atraso} dia{'s' if atraso > 1 else ''}: {t['fornecedor']}",
                   f"venceu em {t['vencimento']:%d/%m}", v, t["id"], "erro")
        prim = _data(t.get("primeira_importacao"))
        if prim and prim >= hoje - dt.timedelta(days=1) and s in ABERTOS and dias_uteis_entre(hoje, t["vencimento"]) <= 2 \
                and t["vencimento"] >= hoje:
            alerta("em_cima", f"Entrou em cima da hora: {t['fornecedor']}",
                   f"novo no RET, vence {t['vencimento']:%d/%m}", v, t["id"])
        # "Baixado no RET sem prova" é pendência antiga (vai para a lista própria), não alerta do dia
        env = (malotes_envio or {}).get(r.get("malote", ""))
        if s == "no_malote" and isinstance(env, dt.date) and (hoje - env).days > dias_malote:
            alerta("malote", f"Malote sem retorno: {t['fornecedor']}",
                   f"malote {r['malote']} enviado em {env:%d/%m} ({(hoje - env).days} dias) · sem baixa no RET nem pagamento", v, t["id"])
        if s == "pago_diferenca" and r.get("valor_pago") is not None and abs(r["valor_pago"] - v) > tolerancia(v) + 0.005:
            alerta("diferenca", f"Pago com diferença: {t['fornecedor']}",
                   f"título {v:.2f} · pago {r['valor_pago']:.2f}", v, t["id"])

    grupos = defaultdict(list)
    for t in vivos:
        if sit(t) in ABERTOS | {"no_malote"}:
            grupos[(t.get("codigo"), round(float(t["valor"] or 0), 2), t["vencimento"])].append(t)
    for (_, v, venc), ts in grupos.items():
        if len(ts) > 1 and len({str(t.get("documento")) for t in ts}) > 1:
            alerta("duplicado", f"Possível duplicado: {ts[0]['fornecedor']}",
                   f"{len(ts)} títulos de {v:.2f} vencendo {venc:%d/%m} (docs {', '.join(str(t.get('documento')) for t in ts)})",
                   v, ts[0]["id"])

    ordem = {"vence_hoje": 0, "vencido": 1, "em_cima": 2, "malote": 3, "duplicado": 4, "diferenca": 5, "sem_prova": 6}
    alertas.sort(key=lambda a: (ordem[a["tipo"]], -(a["valor"] or 0)))
    ult = _data(ultima_importacao)
    # O que ficou de fora: vence hoje ou venceu, sem pagamento, sem malote, fora do cartão e da lotérica.
    de_fora = sorted((_item(t, resultado.get(t["id"], {})) for t in vivos
                      if t["vencimento"] <= hoje and sit(t) in ABERTOS), key=lambda x: (x["vencimento"], x["fornecedor"]))
    # O DIA, em três grupos, sem o usuário classificar nada. Na segunda-feira, sábado e domingo contam como hoje.
    inicio = hoje
    while (inicio - dt.timedelta(days=1)).weekday() >= 5:
        inicio -= dt.timedelta(days=1)
    do_dia = [t for t in vivos if inicio <= t["vencimento"] <= hoje]
    item = lambda t: _item(t, resultado.get(t["id"], {}))
    pagos_dia = [item(t) for t in do_dia if sit(t) in PAGOS]
    encaminhados = [item(t) for t in do_dia if sit(t) in ("no_malote", "aguardando_fatura", "baixado_sem_prova")]
    faltam = [item(t) for t in do_dia if sit(t) in ABERTOS]
    atrasados = [item(t) for t in vivos if t["vencimento"] < inicio and sit(t) in ABERTOS]
    soma = lambda ls: round(sum(x["valor"] for x in ls), 2)
    dia = {"de": inicio.isoformat(), "ate": hoje.isoformat(), "quantidade": len(do_dia), "total": soma(map(item, do_dia)),
           "pagos": sorted(pagos_dia, key=lambda x: -x["valor"]), "valor_pagos": soma(pagos_dia),
           "encaminhados": sorted(encaminhados, key=lambda x: -x["valor"]), "valor_encaminhados": soma(encaminhados),
           "faltam": sorted(faltam, key=lambda x: -x["valor"]), "valor_faltam": soma(faltam),
           "atrasados": sorted(atrasados, key=lambda x: x["vencimento"]), "valor_atrasados": soma(atrasados)}

    sem_prova = [t for t in vivos if sit(t) == "baixado_sem_prova"]
    pendencias = {"sem_prova": len(sem_prova), "valor_sem_prova": round(sum(float(t["valor"] or 0) for t in sem_prova), 2)}
    return {"dia": dia, "pendencias_antigas": pendencias, "de_fora": de_fora, "total_de_fora": round(sum(x["valor"] for x in de_fora), 2),
            "hoje": hoje.isoformat(), "importado_hoje": ult == hoje,
            "ultima_importacao": ultima_importacao.isoformat() if hasattr(ultima_importacao, "isoformat") else ultima_importacao,
            "vencem_hoje": sorted(vencem_hoje, key=lambda x: -x["valor"]),
            "total_hoje": round(sum(x["valor"] for x in vencem_hoje), 2),
            "vencidos": sorted(vencidos, key=lambda x: x["vencimento"]), "total_vencidos": round(sum(x["valor"] for x in vencidos), 2),
            "conferidos_recentes": sorted(conferidos, key=lambda x: x["data_pagamento"] or "", reverse=True),
            "proximos": proximos, "alertas": alertas,
            "resumo_alertas": {k: sum(1 for a in alertas if a["tipo"] == k) for k in ordem if any(a["tipo"] == k for a in alertas)}}
