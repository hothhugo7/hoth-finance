import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco import esquema  # noqa: E402
from hoth.banco.historico import diferencas, foto, registrar  # noqa: E402


def _l(i, valor=-10.0, **k):
    return {"id": str(i), "banco": "Cora", "data": "2026-03-01", "descricao": f"D{i}", "documento": "", "valor": valor,
            "conta": "ALUGUEL", "codigo": "4.1", "grupo": "Despesas", "origem": "", "referencia": "", "observacao": "",
            "importado_em": None, **k}


def test_alteracao_so_campos_mudados():
    r = diferencas("lancamento", [_l(1), _l(2)], [_l(1), _l(2, valor=-12.0, observacao="açougue")])
    assert r == [{"tabela": "lancamento", "chave": "ID 2", "antes": {"valor": -10.0, "observacao": ""},
                  "depois": {"valor": -12.0, "observacao": "açougue"}}]


def test_inclusao_e_exclusao():
    r = diferencas("lancamento", [_l(1), _l(2)], [_l(1), _l(3)])
    assert {(x["chave"], x["antes"] is None, x["depois"] is None) for x in r} == {("ID 2", False, True), ("ID 3", True, False)}
    exc = next(x for x in r if x["depois"] is None)
    assert exc["antes"]["descricao"] == "D2"


def test_reordenar_nao_gera_linha():
    assert diferencas("lancamento", [_l(1), _l(2), _l(3)], [_l(3), _l(1), _l(2)]) == []


def test_substituir_fatura():
    base = [_l(i) for i in range(1000)]
    depois = [x for x in base if x["id"] != "500"] + [_l("F1", valor=-4.0), _l("F2", valor=-6.0)]
    r = diferencas("lancamento", base, depois)
    assert sorted(x["chave"] for x in r) == ["ID 500", "ID F1", "ID F2"]


def test_chaves_legiveis_de_outras_tabelas():
    r = diferencas("orcamento", [{"ano": 2026, "mes": 3, "conta": "ALUGUEL", "valor": 100}],
                   [{"ano": 2026, "mes": 3, "conta": "ALUGUEL", "valor": 150}])
    assert r[0]["chave"] == "2026-03 · ALUGUEL" and r[0]["antes"] == {"valor": 100}
    r = diferencas("empresa", [{"nome": "M", "ano_base": 2026, "meses_fechados": 4}],
                   [{"nome": "M", "ano_base": 2026, "meses_fechados": 5}])
    assert r[0]["chave"] == "Empresa" and r[0]["depois"] == {"meses_fechados": 5}


def test_registrar_e_foto_com_acentos(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    con.execute("insert into orcamento values (0, 2026, 3, 'ALUGUEL', 100)")
    assert foto(con, "orcamento") == [{"_ordem": 0, "ano": 2026, "mes": 3, "conta": "ALUGUEL", "valor": 100}]
    itens = [{"tabela": "lancamento", "chave": "ID 1", "antes": {"observacao": ""}, "depois": {"observacao": 'açougue "x"'}}]
    registrar(con, itens, quando="2026-11-27T10:00:00", usuario="u", perfil="admin", acao="Comentário", tela="Lançamentos",
              motivo="m", lote=3)
    q = con.execute("select usuario, perfil, acao, tela, tabela, chave, antes, depois, motivo, lote from historico").fetchone()
    assert q[:6] == ("u", "admin", "Comentário", "Lançamentos", "lancamento", "ID 1") and q[8:] == ("m", 3)
    assert json.loads(q[7]) == {"observacao": 'açougue "x"'} and json.loads(q[6]) == {"observacao": ""}


def _base(tmp_path, n=60):
    con = esquema.criar(tmp_path / "h.db")
    con.execute("insert into auditoria_planilha values (0, '2026-10-01T09:30:00', 'Importação', 'extrato Cora', 3, 'a', 'b')")
    for i in range(n):
        registrar(con, [{"tabela": "lancamento", "chave": f"ID {i}", "antes": {"conta": "ALUGUEL"}, "depois": {"conta": "DAS"}}],
                  quando=f"2026-11-{1 + i % 27:02d}T10:{i % 60:02d}:00", usuario="ana" if i % 2 else "bia", perfil="admin",
                  acao="Reclassificação" if i < 40 else "Comentário", tela="Lançamentos", motivo=f"m{i}", lote=i)
    con.commit(); con.close()
    return tmp_path / "h.db"


def test_listar_filtros_e_paginacao(tmp_path):
    from hoth.banco.historico import listar
    f = _base(tmp_path)
    r = listar(f, por_pagina=50, pagina=2)
    assert r["total"] == 61 and len(r["itens"]) == 11
    assert listar(f)["itens"][0]["quando"] >= listar(f)["itens"][1]["quando"]          # mais novos primeiro
    assert listar(f, acao="Comentário")["total"] == 20 and listar(f, usuario="ana")["total"] == 30
    assert listar(f, busca="das")["total"] == 60 and listar(f, busca="ID 7")["itens"][0]["chave"].startswith("ID 7")
    assert listar(f, de="2026-11-27", ate="2026-11-27")["total"] == 2
    assert {"Reclassificação", "Comentário", "Importação"} <= set(listar(f)["acoes"]) and set(listar(f)["usuarios"]) >= {"ana", "bia"}
    assert listar(f, busca="ID 3")["itens"][0]["antes"] == {"conta": "ALUGUEL"}


def test_listar_inclui_planilha_marcada(tmp_path):
    from hoth.banco.historico import listar
    r = listar(_base(tmp_path), busca="extrato")
    assert r["total"] == 1 and r["itens"][0]["origem"] == "planilha" and r["itens"][0]["chave"] == "extrato Cora"
    assert r["itens"][0]["antes"] is None and r["itens"][0]["acao"] == "Importação"


def test_listar_da_planilha():
    import datetime as dt
    from hoth.banco.historico import listar_auditoria
    aud = [[dt.datetime(2026, 10, 1, 9, 30), "Importação", "extrato", 3, "a", "b"],
           [dt.datetime(2026, 11, 2, 8, 0), "Reclassificação", "2 lançamentos", 2, "", ""]]
    r = listar_auditoria(aud, acao="Reclassificação")
    assert r["total"] == 1 and r["itens"][0]["origem"] == "planilha" and r["itens"][0]["quando"] == "2026-11-02T08:00:00"


def test_listar_por_conta(tmp_path):
    from hoth.banco.historico import listar
    f = _base(tmp_path)
    assert listar(f, conta="ALUGUEL")["total"] == 60 and listar(f, conta="VENDAS")["total"] == 0


def test_int_e_float_iguais_nao_geram_linha():
    assert diferencas("lancamento", [_l(1, valor=1)], [_l(1, valor=1.0)]) == []


def test_id_repetido_pareia_pela_posicao():
    a = [{**_l("X", descricao="A"), "_ordem": 0}, {**_l("X", descricao="B"), "_ordem": 1}]
    d = [{**a[1], "observacao": "nota B"}, {**a[0], "observacao": "nota A"}]     # as duas mudaram; ordem da lista trocada
    r = diferencas("lancamento", a, d)
    assert len(r) == 2 and all(x["antes"] == {"observacao": ""} and set(x["depois"]) == {"observacao"} for x in r)


def test_id_vazio_tem_rotulo_legivel():
    r = diferencas("lancamento", [], [_l("", descricao="TARIFA", valor=-5.0)])
    assert r[0]["chave"].startswith("sem ID") and "TARIFA" in r[0]["chave"]
