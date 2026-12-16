"""Contas a pagar só com o RET: em aberto = falta pagar; saiu do RET = pago."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.cp_dia import buscar, montar  # noqa: E402

D = dt.date


def tit(id_, venc, valor, no_ret="Sim", **extra):
    return {"id": id_, "codigo": "00001", "fornecedor": f"00001 - FORN {id_}", "documento": id_, "parcela": 1,
            "valor": valor, "vencimento": venc, "no_ret": no_ret, "banco_ret": "SANTA", **extra}


def test_o_dia_so_com_o_ret():
    hoje = D(2026, 12, 15)   # terça
    ts = [tit("A", hoje, 100.0), tit("B", hoje, 50.0, no_ret="Não"), tit("C", D(2026, 12, 10), 30.0),
          tit("D", D(2026, 12, 16), 20.0), tit("E", hoje, 999.0, marca="cancelado"), tit("F", D(2026, 12, 9), 5.0, no_ret="Não")]
    r = montar(ts, hoje=hoje, ultima_importacao=dt.datetime(2026, 12, 15, 8))
    assert [x["id"] for x in r["faltam"]] == ["A"] and r["valor_faltam"] == 100.0
    assert [x["id"] for x in r["pagos"]] == ["B"] and r["quantidade"] == 2 and r["total"] == 150.0
    assert [x["id"] for x in r["atrasados"]] == ["C"]
    assert r["proximos"][0] == {"data": "2026-12-16", "dia": "qua", "quantidade": 1, "valor": 20.0}
    assert r["importado_hoje"]


def test_segunda_inclui_sabado_e_domingo():
    seg = D(2026, 12, 14)
    ts = [tit("S", D(2026, 12, 12), 10.0), tit("D", D(2026, 12, 13), 20.0), tit("X", D(2026, 12, 11), 30.0)]
    r = montar(ts, hoje=seg)
    assert sorted(x["id"] for x in r["faltam"]) == ["D", "S"] and [x["id"] for x in r["atrasados"]] == ["X"]
    assert not r["importado_hoje"]


def test_busca():
    ts = [tit("A", D(2026, 12, 15), 100.0), tit("B", D(2026, 12, 1), 50.0, no_ret="Não")]
    r = buscar(ts, ["FORN"], lambda t: t["fornecedor"])
    assert [x["id"] for x in r] == ["A", "B"] and r[1]["situacao"] == "pago (saiu do RET)"
