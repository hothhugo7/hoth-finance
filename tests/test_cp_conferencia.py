"""Contas a pagar: compras no cartão (fatura ainda não aberta), extrato só para conferência e o que ficou de fora."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.conciliacao import conciliar  # noqa: E402

D = dt.date


def tit(id_, fornecedor, valor, venc, compra=None, **extra):
    return {"id": id_, "codigo": "01473", "fornecedor": f"01473 - {fornecedor}", "documento": id_, "parcela": 1,
            "valor": valor, "vencimento": venc, "compra": compra, **extra}


def item(valor, compra, desc, venc=D(2026, 12, 10)):
    return {"vencimento": venc, "valor": valor, "data_compra": compra, "descricao": desc}


def test_compra_no_cartao_reconhecida_pela_fatura_nao_aberta():
    ts = [tit("A", "SENDAS DISTRIBUIDORA", 4309.20, D(2026, 12, 10), D(2026, 11, 26)),
          tit("B", "WMS SUPERMERCADOS", 937.89, D(2026, 12, 10), D(2026, 11, 27)),      # parcela 1/2 desta fatura
          tit("C", "WMS SUPERMERCADOS", 937.89, D(2027, 1, 10), D(2026, 11, 27)),       # parcela 2/2: próxima fatura
          tit("D", "OUTRO", 100.0, D(2026, 12, 10), D(2026, 11, 1))]                    # não está na fatura
    itens = [item(4309.20, D(2026, 11, 26), "ASSAI ATACADISTA LJ246"), item(937.89, D(2026, 11, 27), "ATACADAO 614 SA PARC 01/02")]
    r = conciliar(ts, [], hoje=D(2026, 12, 10), itens_cartao=itens)
    assert r["A"]["situacao"] == "aguardando_fatura" and "ASSAI" in r["A"]["prova"]
    assert r["B"]["situacao"] == "aguardando_fatura"
    assert r["C"]["situacao"] == "aguardando_fatura" and "aprendido" in r["C"]["prova"]   # parcela 2/2: próxima fatura
    assert r["D"]["situacao"] == "a_vencer"


def test_item_do_cartao_serve_um_titulo_so():
    ts = [tit("A", "SENDAS", 50.0, D(2026, 12, 10), D(2026, 11, 26)), tit("B", "SENDAS", 50.0, D(2026, 12, 10), D(2026, 11, 26))]
    r = conciliar(ts, [], hoje=D(2026, 12, 10), itens_cartao=[item(50.0, D(2026, 11, 26), "ASSAI")])
    assert sorted(x["situacao"] for x in r.values()) == ["a_vencer", "aguardando_fatura"]


def test_extrato_de_conferencia_nao_grava_e_some_quando_importado(tmp_path):
    from hoth.conferencia import Conferencia
    c = Conferencia(tmp_path / "conf.json")
    lanc = [{"id": "L1", "banco": "Santander", "data": D(2026, 12, 10), "descricao": "PAGAMENTO DE TITULO", "documento": "",
             "valor": -5997.75}, {"id": "L2", "banco": "Santander", "data": D(2026, 12, 9), "descricao": "PIX", "documento": "",
                                  "valor": -10.0}]
    assert c.adicionar(lanc, "extrato.xlsx", "Santander") == {"lidos": 2, "novos": 2}
    assert c.adicionar(lanc, "extrato.xlsx", "Santander")["novos"] == 0              # mesma importação: não duplica
    usados = c.lancamentos(ids_no_banco={"L2"}, hoje=D(2026, 12, 10))
    assert [l["id"] for l in usados] == ["L1"] and usados[0]["conferencia"] and usados[0]["data"] == D(2026, 12, 10)
    assert c.lancamentos(ids_no_banco=set(), hoje=D(2026, 12, 30)) == []             # passou de 15 dias: sai
    from hoth.conferencia import Conferencia as C2
    assert len(C2(tmp_path / "conf.json").lancamentos(set(), D(2026, 12, 10))) == 2   # ficou guardado em disco
    c.limpar()
    assert c.lancamentos(set(), D(2026, 12, 10)) == []


def test_ficaram_de_fora_so_o_que_nao_tem_caminho():
    from hoth.cp_hoje import montar
    hoje = D(2026, 12, 10)
    ts = [tit(i, f"F{i}", 10.0, hoje) for i in "ABCDE"] + [tit("V", "VENCIDO", 20.0, D(2026, 12, 1)), tit("F", "FUTURO", 30.0, D(2026, 12, 11))]
    res = {"A": {"situacao": "a_vencer"}, "B": {"situacao": "no_malote", "malote": "M1"}, "C": {"situacao": "aguardando_fatura"},
           "D": {"situacao": "pago_conferido"}, "E": {"situacao": "pago_malote"}, "V": {"situacao": "vencido"}, "F": {"situacao": "a_vencer"}}
    r = montar(ts, res, hoje=hoje)
    assert [x["id"] for x in r["de_fora"]] == ["V", "A"] and r["total_de_fora"] == 30.0


def test_boleto_agendado_pago_no_dia_do_vencimento_confere_sozinho():
    ts = [tit("A", "SAVEGNAGO", 5997.75, D(2026, 12, 10)), tit("B", "OUTRO", 100.0, D(2026, 12, 10))]
    lanc = [{"id": "L1", "banco": "Santander", "data": D(2026, 12, 10), "descricao": "PAGAMENTO DE TITULO", "documento": "",
             "valor": -5997.75},
            {"id": "L2", "banco": "Santander", "data": D(2026, 12, 10), "descricao": "PAGAMENTO DE BOLETO", "documento": "", "valor": -100.0},
            {"id": "L3", "banco": "Santander", "data": D(2026, 12, 10), "descricao": "PAGAMENTO DE TITULO", "documento": "", "valor": -100.0}]
    r = conciliar(ts, lanc, hoje=D(2026, 12, 10))
    assert r["A"]["situacao"] == "pago_conferido" and r["A"]["id_lancamento"] == "L1"
    assert r["B"]["situacao"] != "pago_conferido"          # dois boletos de 100,00 no dia: não escolhe sozinho


def test_rota_de_conferencia_nao_grava_lancamentos(tmp_path, monkeypatch):
    import io
    import json
    from fastapi.testclient import TestClient
    from openpyxl import Workbook
    from hoth.banco.importar import importar
    from test_banco_importar import REGRAS, _fixture
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    cfg = tmp_path / "hoth.json"
    cfg.write_text(json.dumps({"planilha": str(tmp_path / "p.xlsx"), "pasta_bkp": str(tmp_path / "BKP"), "fonte": "planilha"}),
                   encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(cfg))
    from hoth.web import api
    monkeypatch.setattr(api, "_conteudo", lambda: __import__("hoth.banco.ler", fromlist=["ler"]).ler(tmp_path / "Hoth.db")[0])
    antes = len(api._conteudo().lancamentos)
    wb = Workbook()
    ws = wb.active
    ws.append(["Agência", "1", "Conta", "2"])
    ws.append(["Data", "Histórico", "Documento", "Valor (R$)", "Saldo (R$)"])
    ws.append(["10/12/2026", "PAGAMENTO DE TITULO", "1", -5997.75, 0])
    b = io.BytesIO()
    wb.save(b)
    c = TestClient(api.app)
    r = c.post("/api/cp/conferencia", files=[("arquivo", ("Santander hoje.xlsx", b.getvalue(), "application/octet-stream"))])
    assert r.status_code == 200, r.text
    assert "Nada foi gravado" in r.json()["detalhe"]
    assert len(api._conteudo().lancamentos) == antes
    assert any(l.get("conferencia") for l in api._contas_pagar()[3])


def test_parcela_do_cartao_com_centavos_de_arredondamento():
    ts = [tit("A", "RODRIGO - ELETRICISTA", 1286.67, D(2026, 12, 10), D(2026, 10, 20)),
          tit("B", "WMS SUPERMERCADOS", 2420.36, D(2026, 12, 10), D(2026, 11, 27)),
          tit("C", "OUTRO", 99.97, D(2026, 12, 10), D(2026, 11, 27))]
    itens = [item(1286.68, D(2026, 10, 20), "RODRIGO ALVES SOUZA PARC 02/03"), item(2420.39, D(2026, 11, 27), "ATACADAO 614 SA PARC 01/02"),
             item(100.0, D(2026, 11, 27), "COMPRA A VISTA")]            # à vista: tem que ser o valor exato
    r = conciliar(ts, [], hoje=D(2026, 12, 10), itens_cartao=itens)
    assert r["A"]["situacao"] == "aguardando_fatura" and r["B"]["situacao"] == "aguardando_fatura"
    assert r["C"]["situacao"] == "a_vencer"


def test_fornecedor_pago_no_cartao_e_aprendido():
    ts = [tit("A", "SENDAS DISTRIBUIDORA", 500.0, D(2026, 11, 10), D(2026, 10, 20), marca="aguardando_fatura"),
          tit("B", "SENDAS DISTRIBUIDORA", 346.27, D(2026, 12, 10), D(2026, 11, 20)),      # vence no dia da fatura
          tit("C", "SENDAS DISTRIBUIDORA", 80.0, D(2026, 12, 15), D(2026, 11, 20))]        # outro dia: boleto comum
    r = conciliar(ts, [], hoje=D(2026, 12, 10))
    assert r["B"]["situacao"] == "aguardando_fatura" and "aprendido" in r["B"]["prova"]
    assert r["C"]["situacao"] == "a_vencer"
    outro = [dict(t, codigo="09999") for t in ts[1:2]]
    assert conciliar(outro, [], hoje=D(2026, 12, 10))["B"]["situacao"] == "a_vencer"      # fornecedor sem histórico


def test_o_dia_em_tres_grupos_sem_classificar_nada():
    from hoth.cp_hoje import montar
    hoje = D(2026, 12, 10)
    ts = [tit(i, f"F{i}", v, hoje) for i, v in (("P", 10.0), ("M", 20.0), ("C", 30.0), ("B", 40.0), ("F", 50.0))]
    ts.append(tit("V", "VENCIDO ONTEM", 60.0, D(2026, 12, 9)))
    res = {"P": {"situacao": "pago_conferido", "prova": "Comprovante"}, "M": {"situacao": "no_malote", "malote": "M1"},
           "C": {"situacao": "aguardando_fatura"}, "B": {"situacao": "baixado_sem_prova"}, "F": {"situacao": "a_vencer"},
           "V": {"situacao": "vencido"}}
    d = montar(ts, res, hoje=hoje)["dia"]
    assert [x["id"] for x in d["pagos"]] == ["P"]
    assert sorted(x["id"] for x in d["encaminhados"]) == ["B", "C", "M"]
    assert [x["id"] for x in d["faltam"]] == ["F"]
    assert d["total"] == 150.0 and d["valor_faltam"] == 50.0
    assert [x["id"] for x in d["atrasados"]] == ["V"]


def test_segunda_feira_inclui_o_fim_de_semana():
    from hoth.cp_hoje import montar
    seg = D(2026, 12, 14)
    ts = [tit("S", "SABADO", 10.0, D(2026, 12, 12)), tit("D", "DOMINGO", 20.0, D(2026, 12, 13)), tit("H", "HOJE", 30.0, seg)]
    d = montar(ts, {t["id"]: {"situacao": "vencido" if t["vencimento"] < seg else "a_vencer"} for t in ts}, hoje=seg)["dia"]
    assert sorted(x["id"] for x in d["faltam"]) == ["D", "H", "S"] and d["atrasados"] == []
