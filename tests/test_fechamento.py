import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import fechamento  # noqa: E402
from hoth.estrutura import Conta, Estrutura  # noqa: E402
from hoth.planilha_atual import Conteudo  # noqa: E402

C = [Conta("01.03", "VENDAS", "01", dre_manual=True), Conta("06.15", "ACIL", "06")]


def _cont(sem_conta=False, manual=True):
    c = Conteudo(Estrutura([], C, [], ano=2026), meses_fechados=9)
    c.lancamentos = [{"id": "a", "data": dt.date(2026, 10, 5), "conta": "" if sem_conta else "ACIL", "valor": -102.0, "banco": "Cora"}]
    c.dre_manual = [{"ano": 2026, "mes": 10, "conta": "VENDAS", "valor": 900.0}] if manual else []
    return c


DFC_OK = {"bancos": [{"banco": "Cora", "final": [0.0] * 12, "informado": [None] * 12}]}


def test_checar_vazio_quando_tudo_certo():
    assert fechamento.checar(_cont(), DFC_OK, 10) == []


def test_checar_aponta_sem_classificacao_e_manual_vazia():
    tipos = {p["tipo"]: p for p in fechamento.checar(_cont(sem_conta=True, manual=False), DFC_OK, 10)}
    assert set(tipos) == {"sem_classificacao", "manual_vazia"}
    assert tipos["sem_classificacao"]["quantidade"] == 1 and tipos["sem_classificacao"]["valor"] == -102.0
    assert tipos["manual_vazia"]["quantidade"] == 1


def test_saldo_divergente():
    dfc = {"bancos": [{"banco": "Cora", "final": [0.0] * 9 + [500.0, 0, 0], "informado": [None] * 10 + [480.0, None]}]}
    p = fechamento.checar(_cont(), dfc, 10)
    assert [x["tipo"] for x in p] == ["saldo_divergente"] and p[0]["valor"] == -20.0
