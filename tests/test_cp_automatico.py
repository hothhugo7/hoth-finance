"""Regras novas da conciliação do contas a pagar (mais automática) e a rotina do dia."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.conciliacao import conciliar  # noqa: E402

D = dt.date


def tit(id_, codigo, fornecedor, valor, venc, **extra):
    return {"id": id_, "codigo": codigo, "fornecedor": f"{codigo} - {fornecedor}", "valor": valor, "vencimento": venc,
            "documento": id_, **extra}


def lanc(id_, banco, data, descricao, valor):
    return {"id": id_, "banco": banco, "data": data, "descricao": descricao, "valor": valor, "documento": ""}


def sit(r, id_):
    return r[id_]["situacao"]


def test_nome_no_banco_e_valor_exato_confere_sozinho():
    t = [tit("T1", "01141", "AMBEV S.A. - CDD MOGI", 771.40, D(2026, 10, 20))]
    r = conciliar(t, [lanc("L1", "Cora", D(2026, 10, 23), "Pgto QR Code PixAMBEV S A", -771.40)], hoje=D(2026, 11, 2))
    assert sit(r, "T1") == "pago_conferido" and "AMBEV" in r["T1"]["prova"]


def test_juros_dentro_da_tolerancia_viram_diferenca():
    t = [tit("T1", "00015", "INDUSTRIA E COMERCIO DOCES BOM SABOR", 1260.30, D(2026, 10, 28)),
         tit("T2", "00016", "LATICINIOS BOM SABOR", 100.0, D(2026, 10, 28))]
    lancs = [lanc("L1", "Santander", D(2026, 10, 30), "PIX ENVIADO DOCES BOM SABOR", -1275.30),   # +15,00 (1,2%)
             lanc("L2", "Santander", D(2026, 10, 30), "PIX ENVIADO LATICINIOS", -140.0)]           # +40%: fora
    r = conciliar(t, lancs, hoje=D(2026, 11, 2))
    assert sit(r, "T1") == "pago_diferenca" and r["T1"]["valor_pago"] == 1275.30
    assert sit(r, "T2") == "vencido"


def test_tolerancia_maxima_de_30_reais():
    t = [tit("T1", "00020", "FRIGORIFICO BOM SABOR", 5000.0, D(2026, 10, 28))]
    r = conciliar(t, [lanc("L1", "Santander", D(2026, 10, 28), "PIX FRIGORIFICO BOM SABOR", -5040.0)], hoje=D(2026, 11, 2))
    assert sit(r, "T1") == "vencido"     # 40 reais acima: passa de R$ 30


def test_pagamento_agrupado_de_varios_titulos():
    v = D(2026, 10, 1)
    t = [tit(f"T{i}", "01141", "AMBEV S.A. - CDD MOGI", x, v) for i, x in enumerate([1000.0, 1000.27, 644.0])]
    r = conciliar(t, [lanc("L1", "Cora", D(2026, 10, 2), "Pgto QR Code PixAMBEV S A", -2644.27)], hoje=D(2026, 10, 20))
    assert all(sit(r, f"T{i}") == "pago_conferido" for i in range(3))
    assert all(r[f"T{i}"]["id_lancamento"] == "L1" for i in range(3)) and "3 títulos" in r["T0"]["prova"]


def test_apelido_aprendido_com_confirmacao_anterior():
    t = [tit("T1", "00974", "SENDAS DISTRIBUIDORA", 500.0, D(2026, 10, 10), marca="confirmado", lancamento_confirmado="L1"),
         tit("T2", "00974", "SENDAS DISTRIBUIDORA", 812.33, D(2026, 11, 10))]
    lancs = [lanc("L1", "Santander", D(2026, 10, 10), "ASSAI ATACADISTA LJ21", -500.0),
             lanc("L2", "Santander", D(2026, 11, 11), "ASSAI ATACADISTA LJ21", -812.33)]
    r = conciliar(t, lancs, hoje=D(2026, 11, 20))
    assert sit(r, "T2") == "pago_conferido" and "ASSAI" in r["T2"]["prova"]


def test_valor_exato_no_dia_da_baixa_do_ret():
    t = [tit("T1", "00700", "BELTRANO", 1234.56, D(2026, 10, 5), no_ret="Não", baixa_ret=D(2026, 10, 9))]
    lancs = [lanc("L1", "Santander", D(2026, 10, 9), "PAGAMENTO DE TITULO", -1234.56),
             lanc("L2", "Santander", D(2026, 10, 3), "PAGAMENTO DE TITULO", -1234.56)]
    r = conciliar(t, lancs, hoje=D(2026, 10, 20))
    assert sit(r, "T1") == "pago_conferido" and r["T1"]["id_lancamento"] == "L1"


def test_valor_redondo_com_varios_candidatos_nao_confere_sozinho():
    t = [tit("T1", "00600", "CICLANO", 100.0, D(2026, 10, 10))]
    lancs = [lanc(f"L{i}", "Santander", D(2026, 10, 10), "PIX ENVIADO X", -100.0) for i in range(3)]
    assert sit(conciliar(t, lancs, hoje=D(2026, 10, 20)), "T1") != "pago_conferido"


def test_o_dia_do_contas_a_pagar():
    from hoth.cp_hoje import montar
    hoje = D(2026, 12, 2)   # quarta
    t = [tit("H1", "001", "VENCE HOJE", 100.0, hoje), tit("H2", "002", "HOJE NO MALOTE", 50.0, hoje),
         tit("V1", "003", "VENCIDO", 70.0, D(2026, 11, 28)), tit("P1", "004", "PAGO ONTEM", 30.0, D(2026, 12, 1)),
         tit("N1", "005", "NOVO", 80.0, D(2026, 12, 3), primeira_importacao=dt.datetime(2026, 12, 2, 9)),
         tit("S1", "006", "SEM PROVA", 90.0, D(2026, 11, 10), baixa_ret=D(2026, 11, 20)),
         tit("D1", "007", "DUPLICADO", 40.0, D(2026, 12, 5), documento="A"), tit("D2", "007", "DUPLICADO", 40.0, D(2026, 12, 5), documento="B")]
    res = {"H1": {"situacao": "a_vencer"}, "H2": {"situacao": "no_malote"}, "V1": {"situacao": "vencido"},
           "P1": {"situacao": "pago_conferido", "data_pagamento": D(2026, 12, 1), "valor_pago": 30.0},
           "N1": {"situacao": "a_vencer"}, "S1": {"situacao": "baixado_sem_prova"},
           "D1": {"situacao": "a_vencer"}, "D2": {"situacao": "a_vencer"}}
    r = montar(t, res, hoje=hoje, ultima_importacao=dt.datetime(2026, 12, 2, 8, 30))
    assert r["importado_hoje"] and r["total_hoje"] == 150.0 and [x["id"] for x in r["vencidos"]] == ["V1"]
    assert [x["id"] for x in r["conferidos_recentes"]] == ["P1"]
    tipos = [a["tipo"] for a in r["alertas"]]
    assert tipos[0] == "vence_hoje" and r["alertas"][0]["id"] == "H1"          # o do malote não alerta
    assert {"vencido", "em_cima", "duplicado"} <= set(tipos) and "sem_prova" not in tipos
    assert r["pendencias_antigas"]["sem_prova"] == 1
    assert next(p for p in r["proximos"] if p["data"] == "2026-12-05")["titulos"] == 2
    assert not montar(t, res, hoje=hoje, ultima_importacao=dt.datetime(2026, 12, 1, 9))["importado_hoje"]


def test_busca_entende_valor_em_qualquer_formato():
    from hoth.web.api import _termos_busca, _texto_busca
    t = tit("T1", "00501", "KVX INDUSTRIA", 7880.48, D(2026, 12, 9), documento="527365")
    texto = _texto_busca(t, {"descricao_pagamento": "PIX ENVIADO KVX"})
    for busca in ("7.880,48", "7880,48", "7880.48", "kvx 09/12", "pix kvx", "00501", "527365"):
        assert all(x in texto for x in _termos_busca(busca)), busca


def test_comprovantes_lidos_uma_vez_e_cache_em_disco(tmp_path, monkeypatch):
    from hoth import comprovantes as cp
    pasta = tmp_path / "comp"
    pasta.mkdir()
    (pasta / "a.pdf").write_bytes(b"%PDF fake")
    lidos_pdf = []
    monkeypatch.setattr(cp, "texto_pdf", lambda p: lidos_pdf.append(p) or "texto")
    monkeypatch.setattr(cp, "extrair", lambda texto, nome: [cp.Comprovante(nome, "pix", D(2026, 11, 3), "FULANO", 10.0)])
    cache = {}
    c1, _ = cp.ler_pasta(pasta, cache)
    c2, _ = cp.ler_pasta(pasta, cache)
    assert len(lidos_pdf) == 1 and c1 == c2
    cp.salvar_cache(cache, tmp_path / "cache.json")
    c3, _ = cp.ler_pasta(pasta, cp.carregar_cache(tmp_path / "cache.json"))
    assert len(lidos_pdf) == 1 and c3 == c1          # nova abertura do app: não abre o PDF de novo
