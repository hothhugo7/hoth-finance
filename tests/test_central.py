import io
import json
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import central  # noqa: E402


def _xlsx(abas: dict[str, list[list]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for nome, linhas in abas.items():
        ws = wb.create_sheet(nome)
        for l in linhas:
            ws.append(l)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


CAB_CFOP = ["Emissão", None, "Nota", "Fornecedor", "Base Icms", "Valor Icms", None, "B. Subst", "Icms Sub.", "Frete", "Seguro",
            "Outros", "IPI", "Tot Produto", "Descto", "Total Nota"]


def _nota(data, total):
    return [data, None, 1, "FORN", 0, None, 0, 0, 0, 0, 0, 0, 0, total, 0, total]


def _sub(total):
    return [None] * 15 + [total]


def cfop_xlsx():
    return _xlsx({"Entrada": [CAB_CFOP, [None] * 16,
                              ["C.F.O.P.:", None, 1102], _nota("01/10/2026", 100.5), _nota("02/10/2026", 200), _sub(300.5),
                              ["C.F.O.P.:", None, 1407], _nota("03/10/2026", 50), _sub(50),
                              ["C.F.O.P.:", None, 1403], _nota("03/10/2026", 10.25), _sub(10.25),
                              ["C.F.O.P.:", None, 2102], _nota("04/10/2026", 1), _sub(1),
                              [None] * 15 + [361.75],
                              ["Centro de custo", None, None, None, "Total R$"], [None, None, None, None, "9.999,00"]]})


def test_cfop_soma_so_os_de_revenda():
    r = central.ler("cfop", [("e.xlsx", cfop_xlsx())], {})
    assert r["por_cfop"] == {"1102": 300.5, "1407": 50.0, "1403": 10.25, "2102": 1.0}
    assert r["cfops_revenda"] == ["1102", "1403", "2102"]
    assert r["total"] == 311.75


def test_cfop_lista_editavel():
    r = central.ler("cfop", [("e.xlsx", cfop_xlsx())], {"central_cfops_revenda": ["1102"]})
    assert r["total"] == 300.5


def test_rede_soma_mdr_e_mostra_ajustes():
    cab = ["data do recebimento", "data original da venda", "data original de vencimento", "valor bruto da parcela original",
           "valor bruto da parcela atualizada", "taxa MDR", "valor MDR descontado", "valor líquido da parcela"]
    arq = _xlsx({"capa": [["PERÍODO"]],
                 "pagamentos": [["EXTRATO"], cab, ["2026-10-01", None, None, "46.16", "-", "0.0299", "1.38", "44.78"],
                                ["2026-10-02", None, None, 78.18, "-", 0.0299, 2.34, 75.84]],
                 "ajustes": [["EXTRATO"], ["data do ajuste", "data do lançamento", "ID ajuste", "tipo do ajuste",
                                           "forma de compensação", "motivo", "valor total original do ajuste"],
                             ["2026-10-02", None, "1", "cobrança", "x", "aluguel de maquininha", "187"]]})
    r = central.ler("rede", [("Extrato Rede.xlsx", arq)], {})
    assert r["tarifa"] == 3.72 and r["bruto"] == 124.34 and r["lancamentos"] == 2
    assert r["ajustes"] == [{"motivo": "aluguel de maquininha", "tipo": "cobrança", "valor": 187.0}]


def test_cielo_soma_taxas_e_confere_totalizador():
    cab = ["Data de pagamento", "Data do lançamento", "Estabelecimento", "Tipo de lançamento", "Forma de pagamento",
           "Bandeira", "Valor bruto", "Taxa/tarifa", "Valor líquido"]
    linhas = [["Recebíveis Detalhado - Lançamentos"], ["Totalizador"],
              ["Quantidade de lançamentos", "Valor bruto", "Taxa/tarifa", "Valor líquido"],
              ["3", "R$\xa01.033,50", "-R$\xa017,34", "R$\xa01.016,16"], cab,
              ["03/11/2026", "", "1", "Venda crédito", "", "Elo", 500.0, -10.4, 489.6],
              ["03/11/2026", "", "1", "Venda débito", "", "Elo", 533.5, -6.94, 526.56],
              ["03/11/2026", "", "1", "Aluguel de máquina", "", "", -120.6, 0, -120.6]]
    r = central.ler("cielo", [("c.xlsx", _xlsx({"Recebiveis": linhas}))], {})
    assert r["tarifa"] == 17.34 and r["bruto"] == 1033.5 and r["aluguel"] == 120.6
    assert r["por_tipo"]["Venda crédito"] == 10.4 and not r.get("alerta")


def test_cielo_avisa_se_nao_bate_com_totalizador():
    linhas = [["Totalizador"], ["Quantidade de lançamentos", "Valor bruto", "Taxa/tarifa"], ["1", "R$ 10,00", "-R$ 9,00"],
              ["Data de pagamento", "x", "x", "Tipo de lançamento", "x", "x", "Valor bruto", "Taxa/tarifa"],
              ["03/11/2026", "", "", "Venda crédito", "", "", 10.0, -1.0]]
    r = central.ler("cielo", [("c.xlsx", _xlsx({"R": linhas}))], {})
    assert r["tarifa"] == 1.0 and "Totalizador" in r["alerta"]


def test_cielo_vazio_recusa():
    with pytest.raises(central.ErroCentral):
        central.ler("cielo", [("c.xlsx", _xlsx({"R": [["nada"]]}))], {})


TEXTO_FICHA = """Fichas - Analítico
Periodo: 01/10/2026 a 31/10/2026   Fichas: 0006 a 0006
1) Não baixadas
30/10/2026 0006 1,000 26,99000225  CAFE
3 registro(s) listado(s) 3,000 33,970
2) Baixadas
30/10/2026 0006 0,122 0,853000040  CEBOLA
142 registro(s) listado(s) 175,586 1.705,472"""


def test_ficha_numero_e_total_baixadas():
    r = central.ler_ficha_texto(TEXTO_FICHA)
    assert r == {"ficha": 6, "baixadas": 1705.47, "nao_baixadas": 33.97}


def test_ficha_so_com_baixadas():
    t = "Fichas: 0004 a 0004\n2) Baixadas\n49 registro(s) listado(s) 42,508 288,208"
    assert central.ler_ficha_texto(t) == {"ficha": 4, "baixadas": 288.21, "nao_baixadas": 0.0}


def test_pasta_do_mes_reaproveita_a_existente(tmp_path):
    (tmp_path / "2026" / "03. março").mkdir(parents=True)
    assert central.pasta_mes(tmp_path, 2026, 3).name == "03. março"
    novo = central.pasta_mes(tmp_path, 2026, 11)
    assert novo == tmp_path / "2026" / "11. Novembro" and novo.is_dir()


def test_arquivar_nome_padrao_e_guarda_anterior(tmp_path):
    p = central.arquivar(tmp_path, 2026, 11, "cfop", [("qualquer nome.xlsx", b"v1")], {"total": 1}, usuario="Ana")
    alvo = tmp_path / "2026" / "11. Novembro" / "Vendas e estoque" / "Entrada por CFOP - Novembro 2026.xlsx"
    assert p == [str(alvo)] and alvo.read_bytes() == b"v1"
    central.arquivar(tmp_path, 2026, 11, "cfop", [("outro.xlsx", b"v2")], {"total": 2}, usuario="Ana")
    assert alvo.read_bytes() == b"v2"
    antigos = list((tmp_path / "2026" / "11. Novembro" / ".anteriores").iterdir())
    assert len(antigos) == 1 and antigos[0].read_bytes() == b"v1" and antigos[0].name.startswith("Entrada por CFOP - Novembro 2026 (")
    reg = central.registro(tmp_path, 2026, 11)
    assert reg["cfop"]["resumo"] == {"total": 2} and reg["cfop"]["usuario"] == "Ana"


def test_arquivar_fichas_numeradas(tmp_path):
    central.arquivar(tmp_path, 2026, 11, "fichas", [("a.pdf", b"x"), ("b.pdf", b"y")],
                     {"fichas": [{"ficha": 6}, {"ficha": 3}]}, usuario="Ana")
    pasta = tmp_path / "2026" / "11. Novembro" / "Fichas de consumo"
    assert sorted(f.name for f in pasta.iterdir()) == ["Ficha 03 - Novembro 2026.pdf", "Ficha 06 - Novembro 2026.pdf"]
    central.arquivar(tmp_path, 2026, 11, "fichas", [("c.pdf", b"z")], {"fichas": [{"ficha": 6}]}, usuario="Ana")
    assert sorted(f.name for f in pasta.iterdir()) == ["Ficha 06 - Novembro 2026.pdf"]   # reimportar troca o lote todo


def test_propostas_para_a_dre():
    reg = {"curva_geral": {"resumo": {"venda": 939958.21}}, "cfop": {"resumo": {"total": 652114.9}},
           "rede": {"resumo": {"tarifa": 5704.61}}, "cielo": {"resumo": {"tarifa": 389.48}},
           "fichas": {"resumo": {"fichas": [{"ficha": 4, "baixadas": 288.21}, {"ficha": 6, "baixadas": 1705.47}]}}}
    p = {x["conta"]: x for x in central.propostas(reg, {})}
    assert p["FATURAMENTO - VENDAS REALIZADAS"]["valor"] == 939958.21
    assert p["CUSTO DO PRODUTO VENDIDO (FORNECEDOR)"]["valor"] == -652114.9
    assert p["TARIFAS DE MÁQUININHAS REDE"]["valor"] == -5704.61
    assert p["TARIFAS DE MÁQUININHAS CIELO"]["valor"] == -389.48
    assert p["COPA E COZINHA"]["valor"] == -1705.47 and "Ficha 06" in p["COPA E COZINHA"]["origem"]
    assert central.propostas(reg, {"central_ficha_copa": 4})[-1]["valor"] == -288.21


def test_obrigatorios():
    assert central.faltando({}) == [t for t in central.OBRIGATORIOS]
    assert "cfop" not in central.faltando({"cfop": {}})


@pytest.mark.skipif(not Path(r"\\servidor\financeiro\2026\10. Outubro").exists(), reason="sem rede")
def test_arquivos_reais_de_outubro():
    F = Path(r"\\servidor\financeiro\2026\10. Outubro")
    ler = lambda t, n: central.ler(t, [(n, (F / n).read_bytes())], {})
    from openpyxl import load_workbook
    wb = load_workbook(F / "Curva ABC Geral - Outubro.xlsx")
    for ws in wb.worksheets[1:]:   # a cópia de outubro ganhou uma aba à mão; o RET exporta uma só
        wb.remove(ws)
    b = io.BytesIO()
    wb.save(b)
    assert central.ler("curva_geral", [("Curva ABC Geral.xlsx", b.getvalue())], {})["venda"] == 939958.21
    assert ler("cfop", "Entrada de Nota por C.F.O.P - Outubro.xlsx")["total"] == 652114.9
    assert ler("rede", "Extrato Rede.xlsx")["tarifa"] == 5704.61
    assert ler("fichas", "Ficha de Consumo - Mercado.pdf")["fichas"][0] == {"ficha": 6, "baixadas": 1705.47, "nao_baixadas": 33.97}


def test_rotas_da_central(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from hoth.banco.importar import importar
    from test_banco_importar import REGRAS, _fixture
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    cfg = tmp_path / "hoth.json"
    cfg.write_text(json.dumps({"planilha": str(tmp_path / "p.xlsx"), "pasta_bkp": str(tmp_path / "BKP"), "fonte": "planilha",
                               "pasta_fechamento": str(tmp_path / "FECH")}), encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(cfg))
    from hoth.web import api
    monkeypatch.setattr(api, "_conteudo", lambda: __import__("hoth.banco.ler", fromlist=["ler"]).ler(tmp_path / "Hoth.db")[0])
    c = TestClient(api.app)
    r = c.get("/api/central").json()
    mes = r["mes"]
    assert {x["id"] for x in r["cartoes"]} >= {"cfop", "rede", "cielo", "fichas"} and "Entrada por CFOP" in r["faltando"]
    assert r["setores"]["curvas"] is False and r["setores"]["gerado"] is False
    up = c.post("/api/central/importar", data={"mes": str(mes), "tipo": "cfop"},
                files=[("arquivos", ("x.xlsx", cfop_xlsx(), "application/octet-stream"))])
    assert up.status_code == 200, up.text and up.json()["resumo"]["total"] == 311.75
    r = c.get("/api/central").json()
    assert next(x for x in r["cartoes"] if x["id"] == "cfop")["importado"]["resumo"]["total"] == 311.75
    assert "Entrada por CFOP" not in r["faltando"]
    ruim = c.post("/api/central/importar", data={"mes": str(mes), "tipo": "cielo"},
                  files=[("arquivos", ("c.xlsx", _xlsx({"R": [["nada"]]}), "application/octet-stream"))])
    assert ruim.status_code == 400


def _santander(linhas):
    cab = [["Agência", "1234", "Conta", "13000387-2"], ["Data", "Histórico", "Documento", "Valor (R$)", "Saldo (R$)"]]
    return _xlsx({"Extrato": cab + linhas})


def test_santander_varias_partes_junta_e_tira_a_emenda():
    p1 = _santander([["03/11/2026", "PIX RECEBIDO A", "1", 100.0, 1100.0], ["04/11/2026", "TARIFA", "2", -10.0, 1090.0]])
    p2 = _santander([["04/11/2026", "TARIFA", "2", -10.0, 1090.0],   # repetida na emenda
                     ["05/11/2026", "PIX ENVIADO B", "3", -50.0, 1040.0], ["05/11/2026", "PIX ENVIADO B", "3", -50.0, 990.0]])
    arquivos = [("Santander 2.xlsx", p2), ("Santander 1.xlsx", p1)]
    r = central.ler("santander", arquivos, {})
    assert [p["nome"] for p in r["partes"]] == ["Santander 1.xlsx", "Santander 2.xlsx"]
    assert r["sobrepostas"] == 1 and len(r["_linhas"]) == 4
    assert r["total"] == -10.0
    assert len({l["id"] for l in r["_linhas"]}) == 4                       # duas "PIX ENVIADO B" iguais: ids diferentes


def test_santander_arquiva_sem_alterar_os_arquivos(tmp_path):
    p1, p2 = _santander([["03/11/2026", "A", "1", 1.0, 1.0]]), _santander([["04/11/2026", "B", "2", 2.0, 3.0]])
    arquivos = [("Santander 2.xlsx", p2), ("Santander 1.xlsx", p1)]
    resumo = central.ler("santander", arquivos, {})
    gravados = central.arquivar(tmp_path, 2026, 11, "santander", arquivos, resumo, usuario="x")
    nomes = sorted(Path(g).name for g in gravados)
    assert nomes == ["Santander 1 - Novembro 2026.xlsx", "Santander 2 - Novembro 2026.xlsx"]
    pasta = tmp_path / "2026" / "11. Novembro" / "Bancos"
    assert (pasta / nomes[0]).read_bytes() == p1 and (pasta / nomes[1]).read_bytes() == p2


def test_conciliacao_santander():
    from hoth.leitores import _com_ids
    ext = central.ler("santander", [("Santander 1.xlsx", _santander([
        ["31/10/2026", "FORA DO MES", "0", 5.0, 5.0],
        ["03/11/2026", "PIX RECEBIDO A", "1", 100.0, 105.0],
        ["04/11/2026", "TARIFA", "2", -10.0, 95.0]]))], {})["_linhas"]
    app = [dict(l, banco="Santander") for l in ext if l["data"] == "2026-11-03"]
    for l in app:
        l["data"] = __import__("datetime").date(2026, 11, 3)
    app.append({"id": "so-no-app", "banco": "Santander", "data": __import__("datetime").date(2026, 11, 20), "valor": -7.0,
                "descricao": "LANÇADO À MÃO"})
    app.append({"id": "outro", "banco": "Cora", "data": __import__("datetime").date(2026, 11, 3), "valor": 1.0, "descricao": "x"})
    c = central.conciliar_santander(ext, app, 2026, 11)
    assert c["extrato"] == {"quantidade": 2, "total": 90.0} and c["app"] == {"quantidade": 2, "total": 93.0}
    assert [l["descricao"] for l in c["faltam_no_app"]] == ["TARIFA"]
    assert [l["descricao"] for l in c["so_no_app"]] == ["LANÇADO À MÃO"]
    assert not c["bate"]


def test_conciliacao_casa_debito_da_fatura_com_os_itens():
    import datetime as dt
    ext = [{"id": "deb", "data": "2026-10-13", "descricao": "DEBITO AUT. FAT.CARTAO MASTER CARD FINAL 9999", "valor": -30.0},
           {"id": "pix", "data": "2026-10-13", "descricao": "PIX", "valor": 5.0}]
    d = dt.date(2026, 10, 13)
    app = [{"id": "pix", "banco": "Santander", "data": d, "valor": 5.0, "descricao": "PIX"},
           {"id": "i1", "banco": "Santander", "data": d, "valor": -10.0, "descricao": "ASSAI", "origem": "Fatura do cartão: revisão manual"},
           {"id": "i2", "banco": "Santander", "data": d, "valor": -20.0, "descricao": "POSTO", "origem": "Fatura do cartão: automática"}]
    c = central.conciliar_santander(ext, app, 2026, 10)
    assert c["bate"] and c["faturas"] == [{"data": "2026-10-13", "valor": -30.0, "itens": 2}]
