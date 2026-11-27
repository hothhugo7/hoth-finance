import datetime as dt
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import despesas  # noqa: E402
from hoth.estrutura import Conta, Estrutura  # noqa: E402
from hoth.planilha_atual import Conteudo  # noqa: E402

C = [Conta("03.01", "FORNECEDOR EM GERAL", "03", entra_dre=False), Conta("07.01", "SALARIOS", "07"),
     Conta("06.22", "DESPESAS BANCÁRIAS", "06"), Conta("09.11", "RETIRADA MÔNICA", "09"),
     Conta("09.03", "PAGAMENTO DA TROCA DE CARTÃO", "09", entra_dre=False), Conta("12.01", "TRANSFERÊNCIA ENTRE CONTAS", "12"),
     Conta("09.04", "OUTRAS SAÍDAS", "09"), Conta("01.03", "VENDAS", "01")]


def _cont():
    c = Conteudo(Estrutura([], C, [], ano=2026), meses_fechados=2)
    l = lambda i, mes, conta, valor, desc="x": {"id": i, "data": dt.date(2026, mes, 5), "conta": conta, "valor": valor, "descricao": desc, "banco": "Santander"}
    c.lancamentos = [l("a", 2, "FORNECEDOR EM GERAL", -100.0, "PAGAMENTO DE BOLETO OUTROS BANCOS BRF SA"),
                     l("b", 2, "FORNECEDOR EM GERAL", -50.0, "00040 - SOUZA CRUZ LTDA"),
                     l("c", 2, "FORNECEDOR EM GERAL", -30.0, "PAGAMENTO DE TITULO 4204.4907055541"),
                     l("d", 2, "SALARIOS", -200.0), l("e", 2, "DESPESAS BANCÁRIAS", -5.0), l("f", 2, "RETIRADA MÔNICA", -60.0),
                     l("g", 2, "PAGAMENTO DA TROCA DE CARTÃO", -40.0), l("h", 2, "TRANSFERÊNCIA ENTRE CONTAS", -999.0),
                     l("i", 2, "", -7.0), l("j", 2, "VENDAS", 1000.0), l("k", 1, "SALARIOS", -180.0)]
    return c


def test_cada_saida_em_uma_categoria_e_transferencia_fora():
    r = despesas.calcular(_cont(), SimpleNamespace(titulos=[]), {}, 2, 2, hoje=dt.date(2026, 3, 1))
    cat = {x["categoria"]: x for x in r["categorias"]}
    assert cat["Fornecedores"]["valor"] == 180 and cat["Pessoal"]["valor"] == 200 and cat["Pessoal"]["anterior"] == 180
    assert cat["Despesas financeiras"]["valor"] == 5 and cat["Retiradas dos sócios"]["valor"] == 60
    assert cat["Repasses"]["valor"] == 40 and cat["Outros desembolsos"]["valor"] == 7    # sem conta vai para outros
    assert r["transferencias_fora"] == 999 and r["total_pago"] == 180 + 200 + 5 + 60 + 40 + 7   # entrada não conta
    nomes = {f["fornecedor"] for f in r["fornecedores"]}
    assert nomes == {"BRF SA", "SOUZA CRUZ LTDA", despesas.SEM_FAVORECIDO}


def test_contas_a_pagar_por_vencimento():
    hoje = dt.date(2026, 3, 1)
    t = lambda i, dias, v: {"id": i, "fornecedor": "F", "vencimento": hoje + dt.timedelta(days=dias), "valor": v}
    carteira = SimpleNamespace(titulos=[t(1, -2, 10.0), t(2, 3, 20.0), t(3, 12, 30.0), t(4, 25, 40.0), t(5, 90, 50.0), t(6, 1, 99.0)])
    res = {1: {"situacao": "vencido"}, 2: {"situacao": "a_vencer"}, 3: {"situacao": "a_vencer"}, 4: {"situacao": "a_vencer"},
           5: {"situacao": "a_vencer"}, 6: {"situacao": "no_malote"}}
    r = despesas.calcular(_cont(), carteira, res, 2, 2, hoje=hoje)["a_pagar"]
    assert [f["valor"] for f in r["faixas"]] == [10, 20, 30, 40, 50] and r["total"] == 150
    assert r["fora"] == [{"situacao": "no_malote", "quantidade": 1, "valor": 99.0}]    # malote não entra no a pagar
