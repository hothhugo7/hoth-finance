"""O gerador de demonstração deixa todas as telas dos prints com dado (e nenhuma com erro)."""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from fastapi.testclient import TestClient  # noqa: E402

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
