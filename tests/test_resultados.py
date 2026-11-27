import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.estrutura import ENTRADA, SAIDA, Conta, Estrutura, Grupo  # noqa: E402
from hoth.planilha_atual import Conteudo  # noqa: E402
from hoth.resultados import calcular, dfc, realizado_por_conta  # noqa: E402
from hoth.estrutura import Banco  # noqa: E402

G = [Grupo("01", "FAT", ENTRADA, True, True, base_percentual=True), Grupo("02", "IMP", SAIDA, True, True, "RECEITA"),
     Grupo("03", "CPV", SAIDA, True, True), Grupo("07", "PESSOAL", SAIDA, True, True, "EBITDA - LUCRO OPERACIONAL ( = )"),
     Grupo("09", "NAO OP", SAIDA, True, True, "EBIT - LUCRO LÍQUIDO ( = )")]
C = [Conta("01.01", "VENDAS", "01", dre_manual=True), Conta("02.01", "DAS", "02"), Conta("03.01", "CPV", "03", dre_manual=True),
     Conta("07.01", "SALARIOS", "07"), Conta("09.01", "JUROS", "09")]


def _conteudo():
    c = Conteudo(Estrutura(G, C, [], ano=2026), meses_fechados=2)
    lanc = lambda data, conta, valor: {"data": data, "conta": conta, "valor": valor}
    c.lancamentos = [lanc(dt.date(2026, 1, 5), "DAS", -50.0), lanc(dt.date(2026, 1, 9), "SALARIOS", -100.0),
                     lanc(dt.date(2026, 2, 5), "DAS", -60.0), lanc(dt.date(2026, 2, 9), "SALARIOS", -999.0),
                     lanc(dt.date(2026, 1, 20), "JUROS", -10.0), lanc(dt.date(2025, 1, 5), "DAS", -7.0),
                     lanc(dt.date(2026, 3, 5), "DAS", -70.0), lanc(dt.date(2026, 1, 8), "", -1.0)]
    c.dre_manual = [{"ano": 2026, "mes": 1, "conta": "VENDAS", "valor": 1000.0}, {"ano": 2026, "mes": 2, "conta": "VENDAS", "valor": 800.0},
                    {"ano": 2026, "mes": 1, "conta": "CPV", "valor": -700.0}, {"ano": 2026, "mes": 2, "conta": "CPV", "valor": -500.0}]
    c.ajustes = [{"ano": 2026, "mes": 2, "conta": "SALARIOS", "tipo": "SUBSTITUI", "valor": -120.0, "motivo": ""},
                 {"ano": 2026, "mes": 1, "conta": "VENDAS", "tipo": "SOMA", "valor": 10.0, "motivo": ""}]
    c.orcamento = [{"ano": 2026, "mes": 1, "conta": "VENDAS", "valor": 900.0}, {"ano": 2026, "mes": 1, "conta": "DAS", "valor": -40.0}]
    return c


def test_resultados_seguem_a_regra_da_dre():
    r = calcular(_conteudo())
    jan, fev = r["meses"]                    # só os meses fechados
    assert jan == {"mes": 1, "faturamento": 1010.0, "impostos": -50.0, "cmv": -700.0, "margem": 260.0, "despesas": -100.0,
                   "ebitda": 160.0, "lucro": 150.0, "orcado": 900.0}
    assert fev["despesas"] == -120.0 and fev["ebitda"] == 800 - 60 - 500 - 120      # SUBSTITUI troca os lançamentos
    assert r["despesas_contas"] == [{"conta": "SALARIOS", "valores": [-100.0, -120.0]}]   # sem juros (depois do EBITDA)


def test_realizado_por_conta_bate_com_a_dre():
    c = _conteudo()
    rp = realizado_por_conta(c)
    r = calcular(c)
    for m in r["meses"]:
        i = m["mes"] - 1
        assert rp["VENDAS"][i] == m["faturamento"] and rp["DAS"][i] == m["impostos"]
        assert sum(v[i] for v in rp.values()) == m["lucro"]
    assert rp["SALARIOS"][:3] == [-100.0, -120.0, 0.0] and rp["DAS"][2] == -70.0   # todos os 12 meses, não só os fechados


def test_dfc_por_grupo_controles_e_saldos():
    c = _conteudo()
    c.estrutura.bancos = [Banco("Santander", "Conta corrente", 500.0), Banco("Cora", "Conta corrente")]
    for l in c.lancamentos:
        l["banco"] = "Santander"
    c.lancamentos.append({"data": dt.date(2026, 1, 30), "conta": "INEXISTENTE", "valor": 3.0, "banco": "Cora"})
    c.saldos = [{"banco": "Santander", "ano": 2026, "mes": 2, "saldo": 338.0}]
    d = dfc(c)
    grupos = {g["codigo"]: g for g in d["grupos"]}
    assert grupos["02"]["valores"][:3] == [-50.0, -60.0, -70.0]               # caixa: DRE Manual e ajustes não entram
    assert grupos["07"]["valores"][1] == -999.0
    assert d["sem_classificacao"][0] == -1.0 and d["conta_invalida"][0] == 3.0
    jan = d["total"][0]
    assert jan == -50 - 100 - 10 - 1 + 3
    assert jan == round(sum(g["valores"][0] for g in d["grupos"]) + d["sem_classificacao"][0] + d["conta_invalida"][0], 2)
    sant = next(b for b in d["bancos"] if b["banco"] == "Santander")
    assert sant["inicial"][0] == 500.0 and sant["final"][0] == 500 - 161 and sant["informado"][1] == 338.0
    assert d["ultimo_mes"] == 3
