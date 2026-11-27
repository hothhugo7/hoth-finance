import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import dre  # noqa: E402
from hoth.banco.planilha_gerada import gerar_xlsx  # noqa: E402
from test_banco_importar import _fixture  # noqa: E402


def _linhas_dre(cont):
    saida = []
    for l in dre.completa(cont)["linhas"]:
        saida.append((l["nome"], l["valores"]))
        for c in l.get("contas", []):
            saida.append((c["conta"], c["valores"]))
    return saida


def test_dre_gerada_bate_com_o_app(tmp_path):
    cont = _fixture()
    ws = load_workbook(gerar_xlsx(cont, tmp_path / "g.xlsx"))["DRE"]
    lidas = {}
    for r in ws.iter_rows(min_row=4, values_only=True):
        if r[0]:
            lidas.setdefault(str(r[0]).strip(), list(r[1:13]))
    for nome, valores in _linhas_dre(cont):
        assert nome in lidas, nome
        assert all(abs((a or 0) - b) < 0.005 for a, b in zip(lidas[nome], valores)), nome


def test_sem_formulas(tmp_path):
    wb = load_workbook(gerar_xlsx(_fixture(), tmp_path / "g.xlsx"))
    assert wb.sheetnames == ["Capa", "DRE", "DFC", "Lançamentos"]
    for ws in wb:
        for row in ws.iter_rows(values_only=True):
            assert not any(isinstance(v, str) and v.startswith("=") for v in row)


def test_lancamentos_completos(tmp_path):
    cont = _fixture()
    ws = load_workbook(gerar_xlsx(cont, tmp_path / "g.xlsx"))["Lançamentos"]
    linhas = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(linhas) == len(cont.lancamentos)
    assert sorted(round(r[5] or 0, 2) for r in linhas) == sorted(round(l["valor"] or 0, 2) for l in cont.lancamentos)
    assert ws.auto_filter.ref


def test_texto_com_igual_nao_vira_formula(tmp_path):
    cont = _fixture()
    cont.lancamentos[0]["descricao"] = "=SOMA(A1)"
    ws = load_workbook(gerar_xlsx(cont, tmp_path / "g.xlsx"))["Lançamentos"]
    c = next(c for c in ws["D"] if c.value == "=SOMA(A1)")
    assert c.data_type == "s"
