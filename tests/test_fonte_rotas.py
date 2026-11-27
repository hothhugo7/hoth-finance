import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from hoth.banco.importar import importar  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


def test_rotas_de_leitura_funcionam_com_o_banco(tmp_path, monkeypatch):
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    arq = tmp_path / "hoth.json"
    arq.write_text(json.dumps({"planilha": str(tmp_path / "p.xlsx"), "pasta_bkp": str(tmp_path / "BKP"), "fonte": "banco"}), encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(arq))
    from hoth.web import api
    api._cache["chave"] = None
    from hoth import acesso
    acesso.limpar_sessoes()
    acesso.criar_usuario(tmp_path / "Hoth.db", "Hugo", "admin123", "admin", por=None)
    c = TestClient(api.app)
    assert c.post("/api/sessao/entrar", json={"nome": "Hugo", "senha": "admin123"}).status_code == 200
    for rota in ("/api/dre", "/api/dfc", "/api/resultados", "/api/lancamentos", "/api/aprendizado", "/api/versoes", "/api/dre-manual", "/api/fechamento"):
        assert c.get(rota).status_code == 200, rota


def test_chave_do_cache_ve_o_wal(tmp_path):
    from hoth.web.api import _chave_cache
    f = tmp_path / "Hoth.db"; f.write_bytes(b"x")
    k1 = _chave_cache(f)
    (tmp_path / "Hoth.db-wal").write_bytes(b"y")
    assert _chave_cache(f) != k1


def test_rota_historico_responde(monkeypatch):
    from fastapi.testclient import TestClient
    from hoth.web import api
    import datetime as dt
    class C: auditoria = [[dt.datetime(2026, 10, 1, 9, 30), "Importação", "extrato", 3, "a", "b"]]
    monkeypatch.setattr(api, "_conteudo", lambda: C)
    monkeypatch.setattr(api.fonte_dados, "e_banco", lambda f=None: False)
    r = TestClient(api.app).get("/api/historico?busca=extrato").json()
    assert r["total"] == 1 and r["itens"][0]["origem"] == "planilha"
