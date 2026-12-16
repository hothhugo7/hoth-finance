"""O RET corta o texto do documento de formas diferentes entre exportações ("MENSALIDADE" x "MENSALIDAD"): o mesmo
boleto vira dois registros. O antigo (fora do RET) é substituído pelo atual, que herda o malote."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.conciliacao import conciliar  # noqa: E402
from hoth.titulos import Carteira, gemeos, migrar_gemeos  # noqa: E402

D = dt.date


def tit(id_, doc, dup, no_ret, venc=D(2026, 12, 10), valor=143.66, parcela=12):
    return {"id": id_, "codigo": "01500", "fornecedor": "01500 - ESCRITORIO CENTRAL DE ARRECADACAO (ECAD)", "documento": doc,
            "duplicata": dup, "parcela": parcela, "compra": D(2025, 12, 26), "vencimento": venc, "valor": valor, "no_ret": no_ret}


def _cart():
    c = Carteira()
    c.titulos = [tit("VELHO", "MENSALIDADE", "/12", "Não"), tit("ATUAL", "MENSALIDAD", "/12", "Sim"),
                 tit("OUTRA", "MENSALIDAD", "/11", "Sim", venc=D(2026, 11, 10), parcela=11)]
    c.malotes = [{"id": "M1", "envio": D(2026, 12, 9)}]
    c.malote_valores = [{"malote": "M1", "ordem": 1, "valor": 143.66, "titulo": "VELHO", "observacao": ""}]
    return c


def test_reconhece_o_gemeo_pelo_texto_cortado():
    assert gemeos(_cart().titulos) == {"VELHO": "ATUAL"}


def test_texto_diferente_de_verdade_nao_e_gemeo():
    ts = [tit("A", "NOTA 123", "/12", "Não"), tit("B", "NOTA 999", "/12", "Sim")]
    assert gemeos(ts) == {}


def test_conciliacao_esconde_o_velho_e_o_atual_fica_no_malote():
    c = _cart()
    r = conciliar(c.titulos, [], {}, c, hoje=D(2026, 12, 10))
    assert r["VELHO"]["situacao"] == "substituido"
    assert r["ATUAL"]["situacao"] == "no_malote" and r["ATUAL"]["malote"] == "M1"


def test_migrar_passa_o_malote_e_a_marca_para_o_atual():
    c = _cart()
    c.titulos[0]["marca"] = "pago_fora"
    n = migrar_gemeos(c)
    assert n == 1 and c.malote_valores[0]["titulo"] == "ATUAL"
    assert c.titulos[1]["marca"] == "pago_fora" and c.titulos[0]["marca"] == "substituido"
    assert migrar_gemeos(c) == 0


def test_faturas_em_pasta_propria_sem_fatura_no_nome(tmp_path):
    from hoth.fatura import listar_pdfs
    pasta = tmp_path / "Faturas Santander"
    pasta.mkdir()
    (pasta / "12.pdf").write_bytes(b"%PDF")
    outra = tmp_path / "Escritorio"
    outra.mkdir()
    (outra / "12.pdf").write_bytes(b"%PDF")
    (outra / "Fatura nov.pdf").write_bytes(b"%PDF")
    assert [p.name for p in listar_pdfs(pasta)] == ["12.pdf"]
    assert [p.name for p in listar_pdfs(outra)] == ["Fatura nov.pdf"]


def test_baixados_sem_prova_nao_entram_na_lista_de_alertas():
    from hoth.cp_hoje import montar
    ts = [dict(tit("S", "X", "/1", "Não", venc=D(2026, 11, 1)), baixa_ret=D(2026, 11, 2)),
          tit("V", "Y", "/1", "Sim", venc=D(2026, 12, 1))]
    r = montar(ts, {"S": {"situacao": "baixado_sem_prova"}, "V": {"situacao": "vencido"}}, hoje=D(2026, 12, 10))
    assert [a["tipo"] for a in r["alertas"]] == ["vencido"]
    assert r["pendencias_antigas"] == {"sem_prova": 1, "valor_sem_prova": 143.66}
