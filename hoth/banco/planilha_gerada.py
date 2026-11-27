"""A "Hoth – Fechamento Financeiro" gerada do banco: relatório de VALORES (sem fórmulas), para reunião e contador.
Não é fonte de nada — o banco é. Abas: Capa, DRE (12 meses + total), DFC (idem) e Lançamentos (com filtro)."""
import datetime as dt
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .. import dre
from ..resultados import dfc as calcular_dfc

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MOEDA = '#,##0.00;[Red]-#,##0.00;"–"'
ESCURO = PatternFill("solid", fgColor="1F2329")
CINZA = PatternFill("solid", fgColor="E9EBEE")
LINHA = Side(style="thin", color="9AA0A6")


def _titulo(ws, texto, sub):
    ws["A1"] = texto
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = sub
    ws["A2"].font = Font(color="5F6368", size=9)


def _cabecalho(ws, linha, nomes):
    for i, n in enumerate(nomes, 1):
        c = ws.cell(linha, i, n)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), ESCURO
        c.alignment = Alignment(horizontal="left" if i == 1 else "right")


def _linha_valores(ws, r, nome, valores, *, negrito=False, fundo=None, recuo=0):
    c = ws.cell(r, 1, nome)
    c.alignment = Alignment(indent=recuo)
    for m, v in enumerate(list(valores) + [sum(valores)], 2):
        x = ws.cell(r, m, round(float(v or 0), 2))
        x.number_format = MOEDA
    for col in range(1, 15):
        x = ws.cell(r, col)
        if negrito:
            x.font = Font(bold=True)
        if fundo:
            x.fill = fundo
            x.border = Border(top=LINHA, bottom=LINHA)


def _tabela_mensal(ws, titulo, sub, blocos):
    _titulo(ws, titulo, sub)
    _cabecalho(ws, 3, ["Conta", *MESES, "Total"])
    r = 4
    for tipo, nome, valores, contas in blocos:
        _linha_valores(ws, r, nome, valores, negrito=True, fundo=CINZA if tipo == "resultado" else None)
        r += 1
        for c_nome, c_val in contas:
            _linha_valores(ws, r, c_nome, c_val, recuo=2)
            r += 1
    ws.column_dimensions["A"].width = 42
    for col in range(2, 15):
        ws.column_dimensions[get_column_letter(col)].width = 13
    ws.freeze_panes = "B4"


def gerar_xlsx(cont, destino) -> Path:
    destino = Path(destino)
    est = cont.estrutura
    wb = Workbook()
    capa = wb.active
    capa.title = "Capa"
    _titulo(capa, f"Hoth – Fechamento Financeiro {est.empresa}", "Gerada do banco de dados · somente valores (não é fonte)")
    for i, (k, v) in enumerate([("Empresa", est.empresa), ("Ano", est.ano), ("Meses fechados", cont.meses_fechados),
                                ("Gerada em", dt.datetime.now().strftime("%d/%m/%Y %H:%M")),
                                ("Lançamentos", len(cont.lancamentos))], 4):
        capa.cell(i, 1, k).font = Font(bold=True)
        capa.cell(i, 2, v)
    capa.column_dimensions["A"].width = 20
    capa.column_dimensions["B"].width = 40

    d = dre.completa(cont)
    _tabela_mensal(wb.create_sheet("DRE"), "DRE Gerencial", f"{est.empresa} · {est.ano} · realizado",
                   [(l["tipo"], l["nome"], l["valores"], [(c["conta"], c["valores"]) for c in l.get("contas", [])])
                    for l in d["linhas"]])
    f = calcular_dfc(cont)
    _tabela_mensal(wb.create_sheet("DFC"), "DFC – Fluxo de Caixa Realizado", f"{est.empresa} · {est.ano}",
                   [("grupo", g["nome"], g["valores"], [(c["conta"], c["valores"]) for c in g["contas"]]) for g in f["grupos"]]
                   + [("resultado", "Geração de caixa do período", f["total"], [])])

    ws = wb.create_sheet("Lançamentos")
    cols = ["ID", "Banco", "Data", "Descrição", "Documento", "Valor", "Conta", "Código", "Grupo", "Origem", "Referência", "Observação"]
    _cabecalho(ws, 1, cols)
    for r, l in enumerate(cont.lancamentos, 2):
        valores = [l.get("id"), l.get("banco"), l.get("data"), l.get("descricao"), l.get("documento"), l.get("valor"),
                   l.get("conta"), l.get("codigo"), l.get("grupo"), l.get("origem"), l.get("referencia"), l.get("observacao")]
        for c, v in enumerate(valores, 1):
            x = ws.cell(r, c, v)
            if isinstance(v, str) and v.startswith("="):
                x.data_type = "s"   # texto que começa com "=" fica texto, nunca fórmula
            if c == 3 and v:
                x.number_format = "dd/mm/yyyy"
            if c == 6:
                x.number_format = MOEDA
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(2, len(cont.lancamentos) + 1)}"
    ws.freeze_panes = "A2"
    for c, w in enumerate([12, 14, 11, 44, 14, 14, 30, 9, 22, 22, 14, 36], 1):
        ws.column_dimensions[get_column_letter(c)].width = w

    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino
