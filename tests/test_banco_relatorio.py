import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco import relatorio  # noqa: E402

ITENS = [{"grupo": "dados", "nome": "Lançamentos", "ok": True, "esperado": "37997", "obtido": "37997", "diferencas": []}]
CEN = [{"nome": "Fechar o mês", "ok": True, "diferencas": []}]


def _planilha(tmp_path, conteudo=b"planilha"):
    p = tmp_path / "Hoth - Fechamento.xlsx"
    p.write_bytes(conteudo)
    return p


def _rodar(tmp_path, planilha, conf=None, cen=None, mexer=False):
    def conferir(pl, trabalho):
        if mexer:
            pl.write_bytes(b"mudou")
        return {"ok": all(i["ok"] for i in (conf or ITENS)), "itens": conf or ITENS}
    return relatorio.gerar_relatorio(planilha, tmp_path / "trabalho", tmp_path / "relatorios",
                                     conferir=conferir, cenarios=lambda pl, trabalho: cen or CEN)


def test_relatorio_ok_arquivado(tmp_path):
    pl = _planilha(tmp_path)
    r = _rodar(tmp_path, pl)
    assert r["ok"] and r["hash_igual_depois"] and r["planilha"] == str(pl)
    (arq,) = (tmp_path / "relatorios").glob("validacao *.json")
    assert json.loads(arq.read_text(encoding="utf-8"))["hash_planilha"] == r["hash_planilha"]
    assert r["arquivo"] == arq.name


def test_relatorio_com_falha_nao_ok(tmp_path):
    r = _rodar(tmp_path, _planilha(tmp_path), cen=[{"nome": "Reabrir o mês", "ok": False, "diferencas": ["x"]}])
    assert not r["ok"]


def test_planilha_mudou_durante_nao_ok(tmp_path):
    r = _rodar(tmp_path, _planilha(tmp_path), mexer=True)
    assert not r["ok"] and not r["hash_igual_depois"]


def test_listar_mais_novo_primeiro(tmp_path, monkeypatch):
    pl = _planilha(tmp_path)
    horas = iter(["2026-11-27T09:00:00", "2026-11-27T10:30:00"])
    monkeypatch.setattr(relatorio, "_agora", lambda: next(horas))
    _rodar(tmp_path, pl)
    _rodar(tmp_path, pl, cen=[{"nome": "x", "ok": False, "diferencas": []}])
    lista = relatorio.listar_relatorios(tmp_path / "relatorios")
    assert [x["quando"] for x in lista] == ["2026-11-27T10:30:00", "2026-11-27T09:00:00"]
    assert [x["ok"] for x in lista] == [False, True] and lista[0]["cenarios"] == "0/1"
    assert relatorio.ler_relatorio(tmp_path / "relatorios", lista[1]["arquivo"])["ok"] is True


def test_rotas_de_relatorio(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from hoth.web import api
    monkeypatch.setattr(api, "PASTA_RELATORIOS", tmp_path / "relatorios")
    _rodar(tmp_path, _planilha(tmp_path))
    c = TestClient(api.app)
    lista = c.get("/api/banco/relatorios").json()
    assert len(lista) == 1 and c.get(f"/api/banco/relatorios/{lista[0]['arquivo']}").json()["ok"] is True
    assert c.get("/api/banco/relatorios/hoth.json").status_code == 404                      # só "validacao ….json"
    r = c.get("/api/banco/relatorios/..%2Fhoth.json")
    assert r.status_code == 404 or "text/html" in r.headers["content-type"]                  # nunca o arquivo
