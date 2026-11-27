import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco.importar import importar  # noqa: E402
from hoth.banco.ler import ler  # noqa: E402
from hoth.estrutura import Banco  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


def test_ida_e_volta_identica(tmp_path):
    c = _fixture()
    c.estrutura.bancos = [Banco("Santander", "Conta corrente", 500.0), Banco("Cora", "Conta corrente", 0.0, ativo=False)]
    c.lancamentos[0]["valor"] = 939958.1999999999
    c.lancamentos[1]["data"] = None
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    b, regras = ler(tmp_path / "h.db")
    assert regras == REGRAS
    assert b.meses_fechados == c.meses_fechados and b.estrutura.ano == c.estrutura.ano and b.estrutura.empresa == c.estrutura.empresa
    assert [asdict(g) for g in b.estrutura.grupos] == [asdict(g) for g in c.estrutura.grupos]
    assert [asdict(x) for x in b.estrutura.contas] == [asdict(x) for x in c.estrutura.contas]
    assert [asdict(x) for x in b.estrutura.bancos] == [asdict(x) for x in c.estrutura.bancos]
    for nome in ("lancamentos", "ajustes", "orcamento", "saldos", "auditoria", "dre_manual"):
        assert getattr(b, nome) == getattr(c, nome), nome


def test_data_hora_com_fracao_de_segundo_volta_igual(tmp_path):
    import datetime as dt
    c = _fixture()
    c.auditoria = [[dt.datetime(2026, 11, 17, 9, 9, 26, 99000), "Remoção", "x", 30, "a", "b"]]
    c.lancamentos[0]["importado_em"] = dt.datetime(2026, 11, 1, 10, 0, 5, 123456)
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    b, _ = ler(tmp_path / "h.db")
    assert b.auditoria == c.auditoria and b.lancamentos[0]["importado_em"] == c.lancamentos[0]["importado_em"]


def test_regra_fixa_volta_inteira_como_no_arquivo(tmp_path):
    regras = {"00051": {"fornecedor": "SPAL INDUSTRIA", "conta": "FORNECEDOR DE BEBIDAS"},
              "d:TARIFA PIX": {"descricao": "TARIFA PIX", "conta": "DESPESAS BANCÁRIAS", "criada": "2026-11-10"}}
    importar(_fixture(), regras, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    assert ler(tmp_path / "h.db")[1] == regras


def test_tipos_e_ids_vazios_voltam_identicos(tmp_path):
    c = _fixture()
    c.orcamento[0]["valor"] = 900                  # int
    c.dre_manual[0]["valor"] = "a conferir"        # texto numa célula de valor
    c.lancamentos[0]["documento"] = 123456         # documento numérico
    c.lancamentos[1]["id"] = c.lancamentos[2]["id"] = ""   # sem ID
    importar(c, REGRAS, tmp_path / "h.db", origem="teste", hash_planilha="abc")
    b, _ = ler(tmp_path / "h.db")
    assert b.orcamento[0]["valor"] == 900 and type(b.orcamento[0]["valor"]) is int
    assert b.dre_manual[0]["valor"] == "a conferir" and b.lancamentos[0]["documento"] == 123456
    assert [l["id"] for l in b.lancamentos] == [l["id"] for l in c.lancamentos]
