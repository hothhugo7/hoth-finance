import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import load_workbook  # noqa: E402

from hoth import dre  # noqa: E402
from hoth.resultados import calcular  # noqa: E402
from test_resultados import _conteudo  # noqa: E402


def test_dre_completa_tem_os_mesmos_resultados_do_calculo_oficial():
    c = _conteudo()
    d = dre.completa(c)
    resultados = {l["nome"]: l["valores"] for l in d["linhas"] if l["tipo"] == "resultado"}
    for m in calcular(c)["meses"]:
        assert resultados["EBITDA - LUCRO OPERACIONAL ( = )"][m["mes"] - 1] == m["ebitda"]
        assert resultados["EBIT - LUCRO LÍQUIDO ( = )"][m["mes"] - 1] == m["lucro"]
    fat = next(l for l in d["linhas"] if l["tipo"] == "grupo" and l["base"])
    assert fat["valores"][0] == 1010.0 and fat["orcado"][0] == 900.0
    das = next(c for l in d["linhas"] if l["tipo"] == "grupo" for c in l["contas"] if c["conta"] == "DAS")
    assert das["orcado"][0] == -40.0 and das["origem"] == "lancamentos"
    # o PREV de cada resultado é a soma acumulada do orçado dos grupos, como o realizado
    acum = [0.0] * 12
    for l in d["linhas"]:
        if l["tipo"] == "grupo":
            acum = [acum[m] + l["orcado"][m] for m in range(12)]
        else:
            assert l["orcado"] == [round(x, 2) for x in acum]


def test_detalhe_fecha_com_o_valor_da_dre():
    c = _conteudo()
    # SUBSTITUI em fevereiro: os lançamentos de salários de fevereiro aparecem, mas não contam
    s = dre.detalhe(c, "SALARIOS", [1, 2])
    assert s["total"] == -220.0 and s["fecha"]
    fev = [i for i in s["itens"] if i["mes"] == 2]
    assert {i["tipo"] for i in fev} == {"ajuste", "lancamento"}
    assert not next(i for i in fev if i["tipo"] == "lancamento")["conta"]
    # conta manual: vale o digitado + SOMA
    v = dre.detalhe(c, "VENDAS", [1])
    assert v["total"] == 1010.0 and v["fecha"] and {i["tipo"] for i in v["itens"]} == {"manual", "ajuste"}
    # lançamento de 2025 não entra
    assert dre.detalhe(c, "DAS", [1])["total"] == -50.0


def test_exportar_excel():
    wb = load_workbook(io.BytesIO(dre.exportar(_conteudo(), 1, 2)))
    ws = wb.active
    assert ws["A1"].value == "DRE GERENCIAL" and ws.freeze_panes == "C5"
    assert [c.value for c in ws[4]][:5] == ["CONTA", "CÓDIGO", "JAN", "FEV", "TOTAL"]
    linhas = [r for r in ws.iter_rows(min_row=5, values_only=True) if r and r[0]]
    ebitda = next(r for r in linhas if r[0].startswith("EBITDA"))
    assert ebitda[2:5] == (160.0, 800 - 60 - 500 - 120, 160.0 + 120.0)
    vendas = next(r for r in linhas if r[0].startswith("VENDAS"))
    assert vendas[0] == "VENDAS (manual)" and vendas[1] == "01.01"
