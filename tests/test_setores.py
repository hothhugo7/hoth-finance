import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import setores  # noqa: E402


def _l(codigo, venda, cmv, lucro=None, un="UN", qtde=1.0, produto=None, classe="C"):
    return {"linha": 0, "codigo": codigo, "produto": produto if produto is not None else f"PRODUTO {codigo}", "un": un,
            "qtde": qtde, "venda": venda, "pct_venda": None, "pct_acumulada": None, "classe": classe, "cmv": cmv,
            "lucro": venda - (cmv or 0) if lucro is None else lucro, "margem": None}


def _fonte(nome, linhas):
    return {"nome": nome, "sha256": nome, "tamanho": 1, "aba": "x", "linha_cabecalho": 2, "linhas": linhas, "sem_codigo": []}


def _fontes():
    geral = [_l("1", 600, 300, classe="A", un="KG", qtde=2.5), _l("2", 200, 150, classe="B"), _l("3", 100, 120, classe="C"),
             _l("4", 60, 30, un="KG", qtde=1.25), _l("05", 40, 10)]
    return {"geral": _fonte("g", geral), "acougue": _fonte("a", [_l("1", 600, 300, un="KG", qtde=2.5, classe="A")]),
            "hortifruti": _fonte("h", [_l("4", 60, 30, un="KG", qtde=1.25)]), "padaria": _fonte("p", [_l("05", 40, 10)])}


def test_separa_pela_geral_concilia_e_marca_alertas_para_reuniao():
    r = setores.processar(_fontes(), "2026-10")
    assert r["estado"] == "FINAL" and not r["bloqueios"]
    ind = r["indicadores"]
    assert ind["Açougue"]["venda"] == 600 and ind["Hortifrúti"]["venda"] == 60 and ind["Padaria"]["venda"] == 40
    assert ind["Mercado"]["produtos"] == 2 and ind["Mercado"]["venda"] == 300              # o que sobra é Mercado
    assert r["total"]["venda"] == 1000 and all(c["ok"] for c in r["conciliacao"])         # nada somado duas vezes
    assert r["total"]["qtde"] == {"KG": 3.75, "UN": 3.0}                                   # KG e UN separados
    assert r["total"]["margem"] == round(r["total"]["lucro"] / 1000, 6)
    assert {a["tipo"] for a in r["alertas"]} == {"LUCRO_RET_NEGATIVO", "CMV_MAIOR_QUE_VENDA"}
    assert all(a["estado"] == "ALERTA_PARA_REUNIAO" and a["id"].startswith("2026-10|3|") for a in r["alertas"])
    assert next(p for p in r["produtos"] if p["codigo"] == "05")["setor"] == "Padaria"   # zero à esquerda preservado


def test_lucro_oficial_e_o_do_ret():
    f = _fontes()
    f["geral"]["linhas"][1]["lucro"] = 50.05   # venda - cmv = 50: o RET vale, a diferença só é apontada
    r = setores.processar(f, "2026-10")
    assert r["indicadores"]["Mercado"]["lucro"] == 30.05 and r["lucro_x_venda_menos_cmv"] == 1


@pytest.mark.parametrize("mexer, trecho", [
    (lambda f: f["padaria"]["linhas"].append(_l("1", 600, 300)), "dois setores"),
    (lambda f: f["acougue"]["linhas"].append(_l("99", 1, 1)), "não está na Geral"),
    (lambda f: f["geral"]["linhas"].append(_l("2", 1, 1)), "repetido"),
    (lambda f: f["hortifruti"]["linhas"][0].update(venda=61), "diferente"),
])
def test_bloqueios(mexer, trecho):
    f = _fontes()
    mexer(f)
    r = setores.processar(f, "2026-10")
    assert r["estado"] == "BLOQUEADO" and any(trecho in b for b in r["bloqueios"])


def test_gravar_reimportar_e_comparar(tmp_path):
    arq = setores.ArquivoSetores(tmp_path / "Setores")
    set_ = setores.processar(_fontes(), "2026-09")
    f = _fontes()
    f["geral"]["linhas"][0]["venda"] = f["acougue"]["linhas"][0]["venda"] = 660
    out = setores.processar(f, "2026-10")
    arquivos = {p: (f"{p}.xls", p.encode()) for p in setores.PAPEIS}
    arq.gravar(set_, arquivos, substituir=False)
    arq.gravar(out, arquivos, substituir=False)
    with pytest.raises(setores.ErroSetores):
        arq.gravar(out, arquivos, substituir=False)
    arq.gravar(out, arquivos, substituir=True)
    assert len(list((tmp_path / "Setores" / "BKP").iterdir())) == 1
    assert [p["periodo"] for p in arq.periodos()] == ["2026-09", "2026-10"]
    c = setores.comparar(arq.ler("2026-10"), arq.ler("2026-09"))
    assert c["setores"]["Açougue"]["variacao_venda"] == pytest.approx(0.1)
    assert c["produtos"]["1"]["venda_anterior"] == 600
    bloqueado = dict(out, estado="BLOQUEADO")
    with pytest.raises(setores.ErroSetores):
        arq.gravar(bloqueado, arquivos, substituir=True)


def test_papel_pelo_nome():
    assert setores.papel_pelo_nome("Curva ABC - Açougue.xls") == "acougue"
    assert setores.papel_pelo_nome("Curva ABC - Hortifruti.xls") == "hortifruti"
    assert setores.papel_pelo_nome("Curva ABC - Geral.xls") == "geral"
    assert setores.papel_pelo_nome("relatorio.xls") is None


def test_historico_do_produto_em_todos_os_meses(tmp_path):
    import json as _json
    from hoth.setores import ArquivoSetores, historico_produto

    def mes(periodo, venda_x, venda_y):
        d = tmp_path / periodo
        d.mkdir()
        prods = [{"codigo": "1", "produto": "X", "un": "UN", "setor": "Mercado", "qtde": 2, "venda": venda_x, "cmv": 1, "lucro": 1, "margem": 0.1, "classe": "A", "alertas": []},
                 {"codigo": "2", "produto": "Y", "un": "UN", "setor": "Mercado", "qtde": 1, "venda": venda_y, "cmv": 1, "lucro": 1, "margem": 0.1, "classe": "B", "alertas": []}]
        (d / "resultado.json").write_text(_json.dumps({"periodo": periodo, "estado": "FINAL", "processado_em": "", "produtos": prods,
            "total": {"venda": venda_x + venda_y}, "indicadores": {"Mercado": {"venda": venda_x + venda_y}},
            "alertas": [{"codigo": "1", "regra": "CMV maior que a venda"}] if periodo == "2026-10" else []}), encoding="utf-8")

    mes("2026-09", 30.0, 70.0)
    mes("2026-10", 80.0, 20.0)
    h = historico_produto(ArquivoSetores(tmp_path), "1")
    assert [x["periodo"] for x in h] == ["2026-09", "2026-10"]
    assert h[0]["posicao_setor"] == 2 and h[1]["posicao_setor"] == 1 and h[1]["part_setor"] == 0.8
    assert h[1]["regras"] == ["CMV maior que a venda"] and h[0]["regras"] == []


def _xlsx_curva(linhas):
    import io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Curva Abc - Geral"
    ws.append(["Curva ABC"])
    ws.append(["Pos.", "Código", "Produto", "Un.", "Qtde", "Venda R$", "%", "Acumulada", "*", "CMV R$", "Lucro R$", "%",
               "Margem", "Venda", "x", "y"])
    for l in linhas:
        ws.append(l)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _prod(pos, cod, venda, cmv):
    return [pos, cod, f"PRODUTO {cod}", "UN", 1, venda, "1%", "1%", "A", cmv, venda - cmv, "1%", "30%", venda, None, None]


def test_linha_de_total_no_fim_nao_e_produto_sem_codigo():
    linhas = [_prod(1, 10, 100.0, 60.0), _prod(2, 20, 50.5, 30.0),
              [None, None, None, None, None, 150.5, None, None, None, None, None, None, None, None, None, None],    # total (novembro)
              [None, None, None, None, "Venda", 150.5, None, None, "CMV", 90.0, None, None, None, None, None, None],  # total (outubro)
              [None] * 16]
    r = setores.ler_curva(_xlsx_curva(linhas), "Curva ABC Geral.xlsx")
    assert r["sem_codigo"] == [] and len(r["linhas"]) == 2


def test_produto_de_verdade_sem_codigo_continua_travando():
    linhas = [_prod(1, 10, 100.0, 60.0), [2, None, "PRODUTO SEM CODIGO", "UN", 1, 7.0, "1%", "1%", "C", 4.0, 3.0, "1%", "30%", 7.0, None, None]]
    assert setores.ler_curva(_xlsx_curva(linhas), "Curva ABC Geral.xlsx")["sem_codigo"] == [4]
