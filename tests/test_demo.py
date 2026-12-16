"""O gerador de demonstração deixa todas as telas dos prints com dado (e nenhuma com erro)."""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from fastapi.testclient import TestClient  # noqa: E402

import gerar_demo  # noqa: E402
import gerar_demo_banco  # noqa: E402
from hoth.web import api  # noqa: E402

SENHA = "demo-1234"


def _entrar(c: TestClient) -> None:
    r = c.post("/api/sessao/entrar", json={"nome": gerar_demo_banco.ADMIN, "senha": SENHA})
    assert r.status_code == 200, r.text


def test_demo_preenche_as_telas_novas(tmp_path, monkeypatch):
    hoje = dt.date.today()          # a rota do dia usa a data do computador
    monkeypatch.setenv("HOTH_CONFIG", str(tmp_path / "nada.json"))
    cfg = gerar_demo_banco.main(SENHA, pasta=tmp_path, hoje=hoje)
    monkeypatch.setenv("HOTH_CONFIG", str(cfg))
    c = TestClient(api.app)
    _entrar(c)

    dia = c.get("/api/cp/dia").json()
    assert len(dia["faltam"]) >= 3 and len(dia["pagos"]) >= 1 and len(dia["atrasados"]) >= 1 and dia["importado_hoje"]
    assert sum(1 for p in dia["proximos"] if p["quantidade"]) >= 3

    orc = c.get("/api/orcamento").json()
    assert len({o["conta"] for o in orc["orcamento"]}) >= 6

    assert len(c.get("/api/setores").json()["periodos"]) >= 2

    central = c.get("/api/central").json()
    recebidos = [k for k in central["cartoes"] if k["importado"]]
    assert len(recebidos) >= 3

    malotes = c.get("/api/cp/malotes")
    assert malotes.status_code == 200 and malotes.json()
    # um malote com boletos que já voltaram e outro esperando; nenhum enviado ontem ("1 dias" no print)
    assert any(m["quantidade"] > m["pendentes"] for m in malotes.json())
    assert any(m["pendentes"] for m in malotes.json())
    assert all(m["dias"] >= 2 for m in malotes.json())

    # Relatórios do mês: a Curva ABC confirma o faturamento já digitado (diferença pequena, não um buraco)
    fat = next(p for p in central["propostas"] if p["conta"].upper().startswith("FATURAMENTO"))
    assert abs(fat["diferenca"]) <= 0.03 * fat["atual"]
    cmv = next(p for p in central["propostas"] if "CUSTO" in p["conta"].upper())
    assert 0.74 <= -cmv["proposto"] / fat["proposto"] <= 0.84

    # caixa coerente: compras de fornecedores perto do CMV e saldo dos bancos sempre positivo
    real = c.get("/api/caixa/painel").json()["realizado"]
    assert real["saldo_inicial"] > 0
    assert all(s > 0 for s in real["saldo_final"][:gerar_demo.MESES])
    rec = sum(real["recebimentos"][:gerar_demo.MESES])
    assert -sum(real["saidas_operacionais"][:gerar_demo.MESES]) >= 0.85 * rec


def test_curva_abc_com_unidades_inteiras_e_cfop_proporcional():
    import io
    from openpyxl import load_workbook
    curvas = gerar_demo.curva_abc(11)
    ws = load_workbook(io.BytesIO(curvas["curva_geral"][1])).active
    linhas = [r for r in ws.iter_rows(min_row=3, values_only=True) if r[1]]
    assert linhas and all(float(r[4]).is_integer() for r in linhas if r[3] == "UN")
    venda = sum(r[5] for r in linhas)
    ws = load_workbook(io.BytesIO(gerar_demo.cfop_entradas(11)[1])).active
    revenda, cfop = 0.0, None
    for r in ws.iter_rows(min_row=3, values_only=True):
        if r[0] == "C.F.O.P.:":
            cfop = r[2]
        elif cfop in (1102, 1403, 2102) and isinstance(r[3], (int, float)):
            revenda += r[3]
    assert 0.74 <= revenda / venda <= 0.84
