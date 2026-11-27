"""DRE Gerencial completa (grupos, contas, linhas de resultado) e o detalhamento do que forma cada valor.

Não há regra nova aqui: os valores de cada conta e mês vêm de `resultados.realizado_por_conta`, a mesma regra das
fórmulas da aba DRE (DRE Manual, SUBSTITUI ou lançamentos; mais SOMA). As linhas de resultado seguem a aba Grupos
(`resultado_apos`), como em `resultados.calcular`, para o EBITDA ser igual no Painel, no Dashboard e aqui.
"""
from collections import defaultdict
from pathlib import Path

from .resultados import realizado_por_conta
from .texto import chave


def completa(cont) -> dict:
    est = cont.estrutura
    ano = est.ano
    real = realizado_por_conta(cont)
    orcado = defaultdict(lambda: [0.0] * 12)
    for o in cont.orcamento:
        if o["ano"] == ano and o["conta"]:
            orcado[chave(o["conta"])][int(o["mes"]) - 1] += float(o["valor"] or 0)
    ajustes = defaultdict(set)
    for a in cont.ajustes:
        if a["ano"] == ano:
            ajustes[chave(a["conta"])].add(int(a["mes"]))

    linhas, acumulado, acum_orc = [], [0.0] * 12, [0.0] * 12
    for g in est.grupos:
        if not g.entra_dre:
            continue
        contas = []
        for c in est.contas_do_grupo(g.codigo, dre=True):
            v = real.get(c.nome, [0.0] * 12)
            o = [round(x, 2) for x in orcado[chave(c.nome)]]
            if not any(v) and not any(o):   # conta sem valor nem orçamento no ano não polui a DRE
                continue
            contas.append({"conta": c.nome, "codigo": c.codigo, "valores": v, "orcado": o,
                           "origem": "manual" if c.dre_manual else "lancamentos",
                           "meses_com_ajuste": sorted(ajustes[chave(c.nome)])})
        total = [round(sum(c["valores"][m] for c in contas), 2) for m in range(12)]
        orc_total = [round(sum(c["orcado"][m] for c in contas), 2) for m in range(12)]
        acumulado = [acumulado[m] + total[m] for m in range(12)]
        acum_orc = [acum_orc[m] + orc_total[m] for m in range(12)]   # o PREV do resultado: mesma soma, sobre o orçado
        linhas.append({"tipo": "grupo", "codigo": g.codigo, "nome": g.nome, "natureza": g.natureza,
                       "base": g.base_percentual, "valores": total, "orcado": orc_total, "contas": contas})
        if g.resultado_apos:
            linhas.append({"tipo": "resultado", "nome": g.resultado_apos, "valores": [round(x, 2) for x in acumulado],
                           "orcado": [round(x, 2) for x in acum_orc]})
    return {"ano": ano, "empresa": est.empresa, "meses_fechados": cont.meses_fechados, "linhas": linhas}


def detalhe(cont, conta: str, meses: list[int]) -> dict:
    """O que forma o valor da conta em cada mês: lançamentos, DRE Manual e Ajustes (com motivo).
    `total` é o valor que a DRE mostra; `itens` somados (os que contam) dão exatamente esse total."""
    est = cont.estrutura
    ano = est.ano
    c = next((x for x in est.contas if chave(x.nome) == chave(conta)), None)
    if not c:
        raise ValueError(f"Conta não existe: {conta}")
    k = chave(c.nome)
    real = realizado_por_conta(cont).get(c.nome, [0.0] * 12)
    lancs = [l for l in cont.lancamentos if l.get("data") and l["data"].year == ano and l["data"].month in meses
             and chave(l.get("conta") or "") == k]
    ajustes = [a for a in cont.ajustes if a["ano"] == ano and int(a["mes"]) in meses and chave(a["conta"]) == k]
    manual = [d for d in cont.dre_manual if d["ano"] == ano and int(d["mes"]) in meses and chave(d["conta"]) == k]
    # Na conta manual vale o digitado + SOMA; SUBSTITUI só troca os lançamentos das contas que não são manuais.
    substituidos = set() if c.dre_manual else {int(a["mes"]) for a in ajustes if a["tipo"] == "SUBSTITUI"}
    itens = []
    for l in sorted(lancs, key=lambda l: (l["data"], l.get("descricao") or "")):
        conta_no_mes = not c.dre_manual and l["data"].month not in substituidos
        itens.append({"tipo": "lancamento", "mes": l["data"].month, "data": l["data"].isoformat(), "descricao": l.get("descricao") or "",
                      "valor": round(float(l["valor"] or 0), 2), "banco": l.get("banco") or "", "origem": l.get("origem") or "",
                      "documento": l.get("documento") or "", "observacao": l.get("observacao") or "", "id": l.get("id") or "",
                      "conta": conta_no_mes,
                      "motivo_fora": "" if conta_no_mes else ("conta da DRE Manual: vale o valor digitado" if c.dre_manual
                                                              else "mês substituído por ajuste")})
    for d in manual:
        itens.append({"tipo": "manual", "mes": int(d["mes"]), "descricao": "Valor digitado na aba DRE Manual",
                      "valor": round(float(d["valor"] or 0), 2), "conta": int(d["mes"]) not in substituidos,
                      "motivo_fora": "" if int(d["mes"]) not in substituidos else "mês substituído por ajuste"})
    for a in ajustes:
        itens.append({"tipo": "ajuste", "mes": int(a["mes"]), "descricao": f"Ajuste DRE ({'soma' if a['tipo'] == 'SOMA' else 'substitui'})",
                      "motivo": a.get("motivo") or "", "valor": round(float(a["valor"] or 0), 2),
                      "conta": not (c.dre_manual and a["tipo"] == "SUBSTITUI"),
                      "motivo_fora": "conta da DRE Manual: substituir não vale, só somar" if c.dre_manual and a["tipo"] == "SUBSTITUI" else ""})
    itens.sort(key=lambda i: (i["mes"], {"ajuste": 0, "manual": 1, "lancamento": 2}[i["tipo"]], i.get("data", "")))
    total = round(sum(real[m - 1] for m in meses), 2)
    soma_itens = round(sum(i["valor"] for i in itens if i["conta"]), 2)
    return {"conta": c.nome, "codigo": c.codigo, "manual": c.dre_manual, "meses": meses, "total": total,
            "por_mes": {m: real[m - 1] for m in meses}, "itens": itens, "fecha": abs(total - soma_itens) < 0.005,
            "soma_itens": soma_itens}


MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
LOGO = Path(__file__).resolve().parent / "assets" / "logo_hoth_horizontal.png"


def exportar(cont, de: int, ate: int) -> bytes:
    """DRE do período em .xlsx, no mesmo visual dos relatórios da planilha Hoth (modelo.py): faixa escura com o logo,
    grupos em cinza, resultados em faixa escura (negativo em vermelho), contas agrupadas com +/−. Só valores."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter as L
    from . import modelo as m

    d = completa(cont)
    meses = list(range(de, ate + 1))
    base = next((l for l in d["linhas"] if l["tipo"] == "grupo" and l["base"]), None)
    fat = sum(base["valores"][x - 1] for x in meses) if base else 0
    cab = ["CONTA", "CÓDIGO", *[m.MESES_CURTOS[x - 1] for x in meses], "TOTAL", "% FAT.", "ORÇADO", "Δ ORÇADO"]
    ultima = len(cab)
    c_total, c_pct = 3 + len(meses), 4 + len(meses)
    wb = Workbook()
    ws = wb.active
    ws.title = "DRE Gerencial"
    periodo = f"{MESES[de - 1]} a {MESES[ate - 1]} de {d['ano']}" if de != ate else f"{MESES[de - 1]} de {d['ano']}"
    m._faixa_titulo(ws, "DRE GERENCIAL", f"{cont.estrutura.empresa} · {periodo} · meses fechados: {d['meses_fechados']}"
                    " · valores do Hoth Finance (mesma regra da aba DRE)", ultima)
    if LOGO.exists():
        try:
            from openpyxl.drawing.image import Image as Imagem
            img = Imagem(str(LOGO))
            img.height, img.width = 34, round(34 * 693 / 200)
            ws.add_image(img, "A1")
        except ImportError:   # sem Pillow: fica só o título
            pass
    r = 4
    for c, t in enumerate(cab, 1):
        cel = ws.cell(r, c, t)
        cel.font, cel.fill = m.F_REL_CAB, m.P_REL_CAB
        cel.alignment = Alignment(horizontal="left" if c <= 2 else "right", vertical="center")
    ws.row_dimensions[r].height = 20

    def escrever(nome, codigo, valores, orcado, tipo):
        nonlocal r
        r += 1
        total = sum(valores[x - 1] for x in meses)
        orc = sum(orcado[x - 1] for x in meses) if orcado else None
        linha = [nome, codigo, *[valores[x - 1] for x in meses], total, (total / fat) if fat else None,
                 orc if orc else None, (total - orc) if orc else None]
        for c, v in enumerate(linha, 1):
            ws.cell(r, c, v)
        m._estilo_relatorio(ws, r, 1, ultima, tipo, cols_pct=(c_pct,), cols_acum=(c_total,), col_codigo=2)
        ws.cell(r, 2).font = m.F_REL_PREV if tipo == "conta" else m.F_REL_GRUPO if tipo == "grupo" else m.F_REL_TOTAL
        if tipo == "conta":
            ws.cell(r, 1).alignment = Alignment(indent=2)
        return r

    for l in d["linhas"]:
        if l["tipo"] == "grupo":
            escrever(l["nome"], l["codigo"], l["valores"], l["orcado"], "grupo")
            filhas = [escrever(c["conta"] + (" (manual)" if c["origem"] == "manual" else ""), c["codigo"], c["valores"], c["orcado"], "conta")
                      for c in l["contas"]]
            m._agrupar(ws, filhas, recolhido=False)
        else:
            escrever(l["nome"], "", l["valores"], None, "resultado")
    r += 2
    ws.cell(r, 1, "Despesas negativas. % FAT. = sobre o faturamento bruto do período. Gerado em "
                  f"{__import__('datetime').datetime.now():%d/%m/%Y %H:%M}.").font = m.F_REL_AUX
    ws.column_dimensions["A"].width = 54
    ws.column_dimensions["B"].width = 9
    for c in range(3, ultima + 1):
        ws.column_dimensions[L(c)].width = 13.5
    ws.freeze_panes = "C5"
    ws.sheet_properties.outlinePr.summaryBelow = False   # o +/− fica no grupo, acima das contas
    # impressão: paisagem, uma página de largura, cabeçalho repetido
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "4:4"
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()


def diff_dre_manual(atual: dict, novas: list[dict]) -> list[dict]:
    """Só o que mudou na DRE Manual: `atual` = {(código, mês): valor ou None}; `novas` = [{codigo, mes, valor}].
    Cada mudança volta com `antes`, para a Auditoria e a confirmação."""
    saida = []
    for n in novas:
        antes = atual.get((n["codigo"], int(n["mes"])))
        v = None if n.get("valor") is None else round(float(n["valor"]), 2)
        a = None if antes is None else round(float(antes), 2)
        if v != a:
            saida.append({"codigo": n["codigo"], "mes": int(n["mes"]), "valor": v, "antes": antes})
    return saida


def assinatura_dre_manual(itens: list[dict]) -> str:
    """Muda quando alguém altera a aba DRE Manual: a tela não grava por cima do que não viu."""
    import hashlib
    texto = "\n".join(sorted(f'{d["ano"]}|{d["mes"]}|{d["conta"]}|{round(float(d["valor"] or 0), 2)}' for d in itens))
    return hashlib.sha256(texto.encode()).hexdigest()[:16]
