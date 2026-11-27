import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import caixa  # noqa: E402
from hoth.estrutura import Banco, Conta, Estrutura, Grupo  # noqa: E402
from hoth.planilha_atual import Conteudo  # noqa: E402

G = [Grupo("01", "FATURAMENTO", "Entrada", True, True), Grupo("03", "CPV", "Saída", True, True),
     Grupo("07", "PESSOAL", "Saída", True, True), Grupo("09", "NAO OP", "Saída", True, True),
     Grupo("12", "MOV", "Movimentação", False, True)]
C = [Conta("01.01", "VENDAS", "01"), Conta("03.01", "FORNECEDOR EM GERAL", "03"), Conta("07.01", "SALARIOS", "07"),
     Conta("09.03", "PAGAMENTO DA TROCA DE CARTÃO", "09", entra_dre=False), Conta("09.11", "RETIRADA MÔNICA", "09"),
     Conta("12.02", "APLICAÇÃO", "12")]


def _cont():
    c = Conteudo(Estrutura(G, C, [Banco("Santander", "Conta corrente", 1000.0)], ano=2026), meses_fechados=3)
    lanc = []
    for m in (1, 2, 3, 4):
        for conta, v in (("VENDAS", 1000.0), ("FORNECEDOR EM GERAL", -600.0), ("SALARIOS", -100.0 * m),
                         ("PAGAMENTO DA TROCA DE CARTÃO", -150.0), ("RETIRADA MÔNICA", -20.0), ("APLICAÇÃO", -50.0)):
            lanc.append({"data": dt.date(2026, m, 10), "conta": conta, "valor": v, "banco": "Santander", "id": f"{m}{conta}"})
    lanc.append({"data": dt.date(2026, 2, 11), "conta": "", "valor": -7.0, "banco": "Santander", "id": "x"})
    c.lancamentos = lanc
    return c


def test_cascata_fecha_com_a_dfc():
    r = caixa.realizado(_cont())
    assert r["recebimentos"][0] == 1000 and r["saidas_operacionais"][0] == -700
    assert r["geracao_operacional"][0] == 300 and r["repasses"][0] == -150 and r["retiradas"][0] == -20
    assert r["geracao_caixa"][0] == 130 and r["movimentacoes"][0] == -50 and r["outros"][1] == -7
    assert r["variacao"] == r["total_dfc"]                                     # fecha, inclusive com o lançamento sem conta
    assert r["saldo_final"][0] == 1000 + 80


def test_projecao_usa_media_dos_meses_fechados_e_desconta_o_ja_pago():
    c = _cont()
    r = caixa.realizado(c)
    hoje = dt.date(2026, 4, 15)
    movs = [{"data": dt.date(2026, 4, 20), "valor": 100.0, "categoria": "MERCADORIA", "tipo": "projetado", "situacao": "a_vencer"},
            {"data": hoje, "valor": 30.0, "categoria": "DESPESA", "tipo": "projetado", "situacao": "vencido"},
            {"data": dt.date(2026, 4, 1), "valor": 999.0, "categoria": "DESPESA", "tipo": "realizado", "situacao": "pago"},
            {"data": dt.date(2026, 5, 5), "valor": 200.0, "categoria": "MERCADORIA", "tipo": "projetado", "situacao": "a_vencer"}]
    p = caixa.projetado(c, r, movs, [], hoje)
    assert p["meses_base"] == [1, 2, 3] and p["media"]["saidas_operacionais"] == -800    # 600 + (100+200+300)/3
    abr, mai = p["meses"][0], p["meses"][1]
    assert abr["corrente"] and abr["ja_pago"] == 1000 and abr["programado"] == 130      # pago no realizado não entra de novo
    assert abr["a_provisionar"] == 0                                                   # 800 de média já foi passado
    assert mai["programado"] == 200 and mai["a_provisionar"] == 600
    assert p["vencidos"] == {"quantidade": 1, "valor": 30.0}
