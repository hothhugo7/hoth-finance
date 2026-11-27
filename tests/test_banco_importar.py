import datetime as dt
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco.importar import importar  # noqa: E402
from test_resultados import _conteudo  # noqa: E402

REGRAS = {"00487": {"nome": "FORNECEDOR X", "conta": "DAS"}}


def _fixture():
    c = _conteudo()
    for i, l in enumerate(c.lancamentos):
        l.update({"id": f"L{i}", "banco": "Santander", "descricao": f"d{i}", "documento": "", "codigo": "", "grupo": "",
                  "origem": "o", "referencia": "", "observacao": "", "importado_em": dt.datetime(2026, 11, 1, 10, 0)})
    c.saldos = [{"banco": "Santander", "ano": 2026, "mes": 2, "saldo": 338.0}]
    c.auditoria = [[dt.datetime(2026, 10, 1, 9, 30), "Importação", "x", 3, "a.xlsx", "b.xlsx"]]
    return c


def _n(caminho, tabela):
    return sqlite3.connect(caminho).execute(f"select count(*) from {tabela}").fetchone()[0]


def test_importa_quantidades_iguais(tmp_path):
    c = _fixture()
    q = importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    assert q["lancamento"] == len(c.lancamentos) == _n(tmp_path / "h.db", "lancamento")
    assert q["ajuste_dre"] == 2 and q["orcamento"] == 2 and q["dre_manual"] == 4 and q["regra_fixa"] == 1
    assert q["conta"] == len(c.estrutura.contas) and q["grupo"] == len(c.estrutura.grupos) and q["auditoria_planilha"] == 1


def test_valor_com_muitas_casas_fica_identico(tmp_path):
    c = _fixture()
    c.lancamentos[0]["valor"] = 939958.1999999999
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    v = sqlite3.connect(tmp_path / "h.db").execute("select valor from lancamento where id='L0'").fetchone()[0]
    assert v == 939958.1999999999


def test_lancamento_estranho_entra_igual(tmp_path):
    c = _fixture()
    c.lancamentos.append({"id": "1234E567", "banco": "Cora", "data": None, "descricao": "x", "documento": "", "valor": -1.0,
                          "conta": "CONTA?", "codigo": "CONTA?", "grupo": "", "origem": "", "referencia": "", "observacao": "",
                          "importado_em": None})
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    r = sqlite3.connect(tmp_path / "h.db").execute("select id, data, conta from lancamento where id='1234E567'").fetchone()
    assert r == ("1234E567", None, "CONTA?")


def test_linhas_repetidas_de_orcamento_ficam_todas(tmp_path):
    c = _fixture()
    c.orcamento.append(dict(c.orcamento[0]))
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    assert _n(tmp_path / "h.db", "orcamento") == 3


def test_reimportar_recria_do_zero(tmp_path):
    c = _fixture()
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    assert _n(tmp_path / "h.db", "lancamento") == len(c.lancamentos)


def test_importar_de_novo_mantem_usuarios(tmp_path):
    import sqlite3
    f = tmp_path / "Hoth.db"
    importar(_fixture(), REGRAS, f, origem="t", hash_planilha="x")
    con = sqlite3.connect(f)
    con.execute("insert into usuario (nome, perfil, senha_hash, criado_em, ativo) values ('Ana','admin','h1','2026-11-27',1)")
    con.commit(); con.close()
    importar(_fixture(), REGRAS, f, origem="t", hash_planilha="y")
    con = sqlite3.connect(f)
    assert con.execute("select nome, perfil, senha_hash, ativo from usuario").fetchall() == [("Ana", "admin", "h1", 1)]
    con.close()
