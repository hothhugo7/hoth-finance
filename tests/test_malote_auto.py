"""Malote: retorno automático pela baixa no RET e ligação automática das linhas sem título."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.conciliacao import conciliar  # noqa: E402
from hoth.titulos import Carteira, ligar_automatico  # noqa: E402

D = dt.date


def _cart(titulos, malote_valores, envio=D(2026, 11, 3)):
    c = Carteira()
    c.titulos = titulos
    c.malotes = [{"id": "M1", "envio": envio, "total_fita": None, "observacao": ""}]
    c.malote_valores = [{"malote": "M1", "ordem": i, "valor": v, "titulo": t, "observacao": ""}
                        for i, (v, t) in enumerate(malote_valores, start=1)]
    return c


def tit(id_, valor, venc, **extra):
    return {"id": id_, "codigo": "00001", "fornecedor": f"00001 - FORN {id_}", "documento": id_, "parcela": 1,
            "valor": valor, "vencimento": venc, **extra}


def test_malote_volta_sozinho_com_a_baixa_no_ret():
    ts = [tit("A", 429.07, D(2026, 11, 5), no_ret="Não", baixa_ret=D(2026, 11, 4), pago_ret=429.07),
          tit("B", 100.0, D(2026, 11, 5), no_ret="Não", baixa_ret=D(2026, 11, 4), pago_ret=103.0),     # juros
          tit("C", 200.0, D(2026, 11, 5))]                                                             # ainda no RET
    c = _cart(ts, [(429.07, "A"), (100.0, "B"), (200.0, "C")])
    r = conciliar(c.titulos, [], {}, c, hoje=D(2026, 11, 20))
    assert r["A"]["situacao"] == "pago_malote" and r["A"]["data_pagamento"] == D(2026, 11, 4) and r["A"]["valor_pago"] == 429.07
    assert "M1" in r["A"]["prova"] and r["A"]["malote"] == "M1"
    assert r["B"]["situacao"] == "pago_malote" and r["B"]["valor_pago"] == 103.0
    assert r["C"]["situacao"] == "no_malote"


def test_loterica_continua_sendo_a_prova_mais_forte():
    ts = [tit("A", 429.07, D(2026, 11, 5), no_ret="Não", baixa_ret=D(2026, 11, 4), pago_ret=429.07)]
    c = _cart(ts, [(429.07, "A")])
    lanc = [{"id": "L1", "banco": "Caixa Loja", "data": D(2026, 11, 4), "descricao": "00001 - FORN A", "documento": "A",
             "valor": -429.07}]
    assert conciliar(c.titulos, lanc, {}, c, hoje=D(2026, 11, 20))["A"]["situacao"] == "pago_conferido"


def test_baixa_antes_do_envio_nao_e_retorno():
    ts = [tit("A", 50.0, D(2026, 11, 5), no_ret="Não", baixa_ret=D(2026, 10, 20), pago_ret=50.0)]
    c = _cart(ts, [(50.0, "A")])
    assert conciliar(c.titulos, [], {}, c, hoje=D(2026, 11, 20))["A"]["situacao"] == "no_malote"


def test_alerta_de_malote_sem_retorno():
    from hoth.cp_hoje import montar
    ts = [tit("A", 50.0, D(2026, 11, 5)), tit("B", 60.0, D(2026, 11, 25))]
    res = {"A": {"situacao": "no_malote", "malote": "M1"}, "B": {"situacao": "no_malote", "malote": "M2"}}
    r = montar(ts, res, hoje=D(2026, 11, 20), malotes_envio={"M1": D(2026, 11, 3), "M2": D(2026, 11, 18)})
    assert [a["id"] for a in r["alertas"] if a["tipo"] == "malote"] == ["A"]


def test_liga_sozinho_so_quando_ha_uma_unica_opcao():
    ts = [tit("A", 300.0, D(2026, 11, 5), baixa_ret=D(2026, 11, 6)),
          tit("B", 80.0, D(2026, 11, 5), baixa_ret=D(2026, 11, 6)), tit("C", 80.0, D(2026, 11, 7), baixa_ret=D(2026, 11, 7))]
    c = _cart(ts, [(300.0, ""), (80.0, "")])
    ligados = ligar_automatico(c)
    assert [(m, o, t) for m, o, t in ligados] == [("M1", 1, "A")]          # 80,00 tem duas opções: fica para você
    assert c.malote_valores[0]["titulo"] == "A" and c.malote_valores[1]["titulo"] == ""
    assert ligar_automatico(c) == []                                       # segunda vez não muda nada


def test_boleto_ja_pago_no_banco_nao_e_ligado():
    ts = [tit("A", 300.0, D(2026, 11, 5), baixa_ret=D(2026, 11, 6))]
    c = _cart(ts, [(300.0, "")])
    assert ligar_automatico(c, excluir={"A"}) == []


def test_mesmo_boleto_candidato_de_duas_linhas_nao_liga():
    ts = [tit("A", 80.0, D(2026, 11, 5), baixa_ret=D(2026, 11, 6))]
    c = _cart(ts, [(80.0, ""), (80.0, "")])
    assert ligar_automatico(c) == []
