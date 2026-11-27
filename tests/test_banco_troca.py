import json
import os
import sqlite3
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import config  # noqa: E402
from hoth.banco import relatorio, troca  # noqa: E402
from hoth.banco.importar import importar  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


@pytest.fixture
def amb(tmp_path, monkeypatch):
    pasta = tmp_path / "Hoth"
    pasta.mkdir()
    pl = pasta / "Hoth - Fechamento.xlsx"
    pl.write_bytes(b"planilha oficial")
    cfg = tmp_path / "hoth.json"
    cfg.write_text(json.dumps({"planilha": str(pl), "senha_fatura": "x"}), encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(cfg))
    rel = tmp_path / "relatorios"

    def gerar(planilha, banco):        # o banco gerado da planilha (aqui, do fixture)
        importar(_fixture(), REGRAS, banco, origem=str(planilha), hash_planilha="h")

    return {"pl": pl, "banco": pasta / "Hoth.db", "espelho": pasta / "Hoth.bkp.db", "rel": rel, "cfg": cfg, "gerar": gerar,
            "ok": lambda planilha, banco: {"ok": True, "itens": [{"ok": True}]}}


def _relatorio(a, ok=True):
    return relatorio.gerar_relatorio(a["pl"], a["rel"].parent / "trab", a["rel"],
                                     conferir=lambda p, t: {"ok": ok, "itens": [{"grupo": "dados", "nome": "x", "ok": ok, "obtido": "", "esperado": "", "diferencas": []}]},
                                     cenarios=lambda p, t: [{"nome": "c", "ok": True, "diferencas": []}])


def _trocar(a, conferir=None):
    return troca.trocar(a["pl"], a["banco"], a["espelho"], a["rel"], gerar=a["gerar"], conferir=conferir or a["ok"])


def test_nao_troca_sem_relatorio_ok(amb):
    assert not troca.pode_trocar(amb["pl"], amb["rel"])["ok"]
    _relatorio(amb, ok=False)
    p = troca.pode_trocar(amb["pl"], amb["rel"])
    assert not p["ok"] and any("relatório" in m for m in p["motivos"])
    with pytest.raises(ValueError):
        _trocar(amb)
    assert not amb["banco"].exists() and config.carregar().get("fonte", "planilha") == "planilha"


def test_nao_troca_se_planilha_mudou(amb):
    _relatorio(amb)
    amb["pl"].write_bytes(b"mudou depois do relatorio")
    p = troca.pode_trocar(amb["pl"], amb["rel"])
    assert not p["ok"] and any("mudou" in m for m in p["motivos"])


def test_troca_congela_gera_confere_e_liga(amb):
    _relatorio(amb)
    assert troca.pode_trocar(amb["pl"], amb["rel"])["ok"]
    r = _trocar(amb)
    congelada = Path(r["planilha_congelada"])
    assert congelada.exists() and congelada.read_bytes() == b"planilha oficial" and not os.stat(congelada).st_mode & stat.S_IWRITE
    assert amb["pl"].read_bytes() == b"planilha oficial"                      # a oficial fica onde está, intocada
    assert amb["banco"].exists() and amb["espelho"].exists()
    cfg = json.loads(amb["cfg"].read_text(encoding="utf-8"))
    assert cfg["fonte"] == "banco" and cfg["senha_fatura"] == "x"            # o resto do hoth.json fica
    con = sqlite3.connect(amb["banco"])
    assert con.execute("select acao from historico order by id desc limit 1").fetchone()[0] == "Troca para o banco de dados"
    con.close()


def test_banco_existente_guardado(amb):
    amb["gerar"](amb["pl"], amb["banco"])
    con = sqlite3.connect(amb["banco"])
    con.execute("insert into usuario (nome, perfil, senha_hash, criado_em, ativo) values ('Hugo','admin','h','x',1)")
    con.commit(); con.close()
    _relatorio(amb)
    _trocar(amb)
    assert len(list(amb["banco"].parent.glob("Hoth.antes-da-troca *.db"))) == 1
    con = sqlite3.connect(amb["banco"])
    assert con.execute("select nome from usuario").fetchall() == [("Hugo",)]   # usuários mantidos
    con.close()


def test_conferencia_falha_desfaz(amb):
    _relatorio(amb)
    with pytest.raises(ValueError, match="conferência"):
        _trocar(amb, conferir=lambda p, b: {"ok": False, "itens": [{"ok": False}]})
    assert not amb["banco"].exists() and config.carregar().get("fonte", "planilha") == "planilha"


def test_voltar_para_planilha(amb):
    _relatorio(amb)
    _trocar(amb)
    troca.voltar_para_planilha(amb["banco"])
    assert config.carregar()["fonte"] == "planilha" and amb["banco"].exists()
    con = sqlite3.connect(amb["banco"])
    assert con.execute("select acao from historico order by id desc limit 1").fetchone()[0] == "Volta para a planilha"
    con.close()


def test_rotas_da_troca(amb, monkeypatch):
    from fastapi.testclient import TestClient
    from hoth.web import api
    monkeypatch.setattr(api, "PASTA_RELATORIOS", amb["rel"])
    c = TestClient(api.app)
    e = c.get("/api/banco/troca").json()
    assert e["fonte"] == "planilha" and not e["ok"]
    assert c.post("/api/banco/trocar", json={"confirmacao": "sim"}).status_code == 400
    assert c.post("/api/banco/trocar", json={"confirmacao": "TROCAR"}).status_code == 400     # sem relatório ✓
    assert config.carregar().get("fonte", "planilha") == "planilha"


def test_banco_vem_da_copia_congelada(amb):
    _relatorio(amb)
    lidas = []
    def gerar(planilha, banco):
        lidas.append(Path(planilha)); amb["gerar"](planilha, banco)
    troca.trocar(amb["pl"], amb["banco"], amb["espelho"], amb["rel"], gerar=gerar,
                 conferir=lambda p, b: lidas.append(Path(p)) or {"ok": True})
    assert lidas and all(p.name.startswith("Planilha congelada") for p in lidas)


def test_planilha_salva_durante_a_troca_recusa(amb, monkeypatch):
    _relatorio(amb)
    p = troca.pode_trocar(amb["pl"], amb["rel"])
    amb["pl"].write_bytes(b"alguem salvou agora")
    monkeypatch.setattr(troca, "pode_trocar", lambda *a: p)          # a checagem passou antes de salvarem
    with pytest.raises(ValueError, match="mudou"):
        _trocar(amb)
    assert not amb["banco"].exists() and config.carregar().get("fonte", "planilha") == "planilha"


def test_duas_trocas_no_dia_guardam_as_duas_copias(amb):
    _relatorio(amb)
    _trocar(amb)
    troca.voltar_para_planilha(amb["banco"])
    _trocar(amb)
    assert len(list(amb["pl"].parent.glob("Planilha congelada *.xlsx"))) == 2
    assert len(list(amb["pl"].parent.glob("Hoth.antes-da-troca *.db"))) == 1


def test_falha_depois_da_conferencia_desfaz(amb, monkeypatch):
    amb["gerar"](amb["pl"], amb["banco"])
    antes = amb["banco"].read_bytes()
    _relatorio(amb)
    monkeypatch.setattr(config, "salvar", lambda m: (_ for _ in ()).throw(OSError("hoth.json sem permissão")))
    with pytest.raises(OSError):
        _trocar(amb)
    assert amb["banco"].read_bytes() == antes and config.carregar().get("fonte", "planilha") == "planilha"


def test_configuracao_sem_permissao_recusa_antes(amb, monkeypatch):
    _relatorio(amb)
    monkeypatch.setattr(troca, "_config_gravavel", lambda: False)
    p = troca.pode_trocar(amb["pl"], amb["rel"])
    assert not p["ok"] and any("configuração" in m for m in p["motivos"])


def test_salvar_nao_deixa_temporario(tmp_path, monkeypatch):
    arq = tmp_path / "hoth.json"; arq.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(arq))
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("travado")))
    with pytest.raises(OSError):
        config.salvar({"fonte": "banco"})
    assert not (tmp_path / "hoth.json.tmp").exists()
