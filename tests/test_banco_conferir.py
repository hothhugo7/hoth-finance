import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco.conferir import conferir  # noqa: E402
from hoth.estrutura import Banco  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


def _par():
    a = _fixture()
    a.estrutura.bancos = [Banco("Santander", "Conta corrente", 500.0)]
    return a, copy.deepcopy(a)


def test_iguais_da_ok():
    a, b = _par()
    r = conferir(a, REGRAS, b, dict(REGRAS))
    assert r["ok"] and all(i["ok"] for i in r["itens"])
    assert {i["grupo"] for i in r["itens"]} == {"dados", "regras", "indicadores"}


def test_um_centavo_aparece():
    a, b = _par()
    b.lancamentos[0]["valor"] += 0.01          # L0: DAS, janeiro
    r = conferir(a, REGRAS, b, REGRAS)
    assert not r["ok"]
    lanc = next(i for i in r["itens"] if i["nome"] == "Lançamentos")
    assert not lanc["ok"] and any("L0" in d for d in lanc["diferencas"])
    assert any(not i["ok"] and i["grupo"] == "indicadores" and "jan" in i["nome"].lower() for i in r["itens"])


def test_linha_a_mais_aparece():
    a, b = _par()
    b.ajustes.append(dict(b.ajustes[0]))
    r = conferir(a, REGRAS, b, REGRAS)
    aj = next(i for i in r["itens"] if i["nome"] == "Ajustes DRE")
    assert not aj["ok"] and "1 linha a mais" in aj["obtido"]


def test_id_repetido_nao_esconde_diferenca():
    a, b = _par()
    for x in (a, b):
        x.lancamentos[1]["id"] = x.lancamentos[0]["id"]          # dois lançamentos com o mesmo ID
    b.lancamentos[0]["valor"] += 5                              # muda só o primeiro
    lanc = next(i for i in conferir(a, REGRAS, b, REGRAS)["itens"] if i["nome"] == "Lançamentos")
    assert not lanc["ok"]


def test_tipo_diferente_e_diferenca():
    a, b = _par()
    a.orcamento[0]["valor"] = 900          # int na planilha
    b.orcamento[0]["valor"] = 900.0        # float no banco
    orc = next(i for i in conferir(a, REGRAS, b, REGRAS)["itens"] if i["nome"] == "Orçamento")
    assert not orc["ok"]
