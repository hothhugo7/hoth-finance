import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from hoth import acesso  # noqa: E402
from hoth.banco.importar import importar  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402

LIVRES = {("POST", "/api/sessao/entrar"), ("POST", "/api/sessao/sair"), ("POST", "/api/sessao/primeiro-admin"),
          ("POST", "/api/preferencias"), ("POST", "/api/preferencias/favorito")}


def _config(tmp_path, monkeypatch, fonte="banco"):
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    arq = tmp_path / "hoth.json"
    arq.write_text(json.dumps({"planilha": str(tmp_path / "p.xlsx"), "pasta_bkp": str(tmp_path / "BKP"), "fonte": fonte}), encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(arq))
    acesso.limpar_sessoes()
    from hoth.web import api
    api._cache["chave"] = None
    monkeypatch.setattr(api, "DADOS", tmp_path / "Dados")     # nunca a pasta Dados de verdade
    return api, tmp_path / "Hoth.db"


def _usuarios(banco):
    acesso.criar_usuario(banco, "Hugo", "admin123", "admin", por=None)
    acesso.criar_usuario(banco, "Chefe", "consulta1", "consulta", por="Hugo")


def _cliente(api, nome=None, senha=None):
    c = TestClient(api.app)
    if nome:
        r = c.post("/api/sessao/entrar", json={"nome": nome, "senha": senha})
        assert r.status_code == 200, r.text
    return c


def test_sem_sessao_401(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api)
    assert c.get("/api/dre").status_code == 401
    s = c.get("/api/sessao").json()
    assert s == {"ativo": True, "precisa_criar_admin": False, "usuario": None, "ultimo_usuario": "",
                 "usuarios": [{"nome": "Hugo", "perfil": "admin", "foto": False}, {"nome": "Chefe", "perfil": "consulta", "foto": False}], "favorito": ""}


def test_cookie_forjado_401(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api)
    c.cookies.set("hoth_sessao", "forjado")
    assert c.get("/api/dre").status_code == 401


def test_entrar_errado_e_sair(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api)
    assert c.post("/api/sessao/entrar", json={"nome": "Hugo", "senha": "x"}).status_code == 401
    c = _cliente(api, "Hugo", "admin123")
    assert c.get("/api/sessao").json()["usuario"] == {"nome": "Hugo", "perfil": "admin", "foto": False}
    c.post("/api/sessao/sair")
    assert c.get("/api/dre").status_code == 401


def _rotas_de_gravacao(api):
    for r in api.app.routes:
        for m in sorted(getattr(r, "methods", None) or ()):
            if m not in ("GET", "HEAD") and r.path.startswith("/api/") and (m, r.path) not in LIVRES:
                yield m, re.sub(r"\{[^}]+\}", "x", r.path)


def test_consulta_403_em_todas_as_rotas_de_gravacao(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    antes = hashlib.sha256(banco.read_bytes()).hexdigest()
    c = _cliente(api, "Chefe", "consulta1")
    rotas = list(_rotas_de_gravacao(api))
    assert len(rotas) > 30
    for m, p in rotas:
        r = c.request(m, p, json={})
        assert r.status_code == 403, (m, p, r.status_code)
        assert "somente leitura" in r.json()["detail"]
    assert hashlib.sha256(banco.read_bytes()).hexdigest() == antes


def test_consulta_le(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api, "Chefe", "consulta1")
    for rota in ("/api/dre", "/api/dfc", "/api/lancamentos", "/api/historico"):
        assert c.get(rota).status_code == 200, rota
    assert c.get("/api/usuarios").status_code == 403


def test_admin_grava_e_historico_tem_o_nome(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api, "Hugo", "admin123")
    r = c.post("/api/lancamentos/comentar", json={"id": "L1", "observacao": "limpeza do açougue"})
    assert r.status_code == 200, r.text
    con = sqlite3.connect(banco)
    ult = con.execute("select usuario, perfil from historico order by id desc limit 1").fetchone()
    con.close()
    assert ult == ("Hugo", "admin")


def test_admin_gerencia_usuarios(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api, "Hugo", "admin123")
    assert c.post("/api/usuarios/criar", json={"nome": "Contador", "senha": "abc12345", "perfil": "consulta"}).status_code == 200
    assert c.post("/api/usuarios/senha", json={"nome": "Chefe", "nova": "outra123"}).status_code == 200
    assert c.post("/api/usuarios/ativo", json={"nome": "Contador", "ativo": False}).status_code == 200
    assert {u["nome"]: u["ativo"] for u in c.get("/api/usuarios").json()} == {"Hugo": True, "Chefe": True, "Contador": False}
    assert c.post("/api/usuarios/ativo", json={"nome": "Hugo", "ativo": False}).status_code == 400
    # a própria senha: precisa da atual
    assert c.post("/api/usuarios/minha-senha", json={"atual": "errada", "nova": "nova12345"}).status_code == 400
    assert c.post("/api/usuarios/minha-senha", json={"atual": "admin123", "nova": "nova12345"}).status_code == 200


def test_fonte_planilha_sem_login(tmp_path, monkeypatch):
    api, _ = _config(tmp_path, monkeypatch, fonte="planilha")
    c = _cliente(api)
    assert c.get("/api/sessao").json() == {"ativo": False, "precisa_criar_admin": False, "usuario": None, "ultimo_usuario": "", "usuarios": [], "favorito": ""}
    assert c.get("/api/preferencias").status_code == 200


def test_primeiro_admin_so_uma_vez(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    c = _cliente(api)
    assert c.get("/api/sessao").json()["precisa_criar_admin"] is True
    assert c.get("/api/dre").status_code == 401
    r = c.post("/api/sessao/primeiro-admin", json={"nome": "Hugo", "senha": "admin123"})
    assert r.status_code == 200 and c.get("/api/sessao").json()["usuario"]["perfil"] == "admin"   # já entra
    assert c.get("/api/dre").status_code == 200
    r = _cliente(api).post("/api/sessao/primeiro-admin", json={"nome": "Intruso", "senha": "admin123"})
    assert r.status_code == 403


def test_lembra_o_ultimo_usuario_do_computador(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api)
    assert c.get("/api/sessao").json()["ultimo_usuario"] == ""
    _cliente(api, "Chefe", "consulta1")
    assert _cliente(api).get("/api/sessao").json()["ultimo_usuario"] == "Chefe"
    assert "consulta1" not in (tmp_path / "Dados" / "ultimo_usuario.txt").read_text(encoding="utf-8")
    assert c.post("/api/sessao/entrar", json={"nome": "Hugo", "senha": "errada"}).status_code == 401
    assert _cliente(api).get("/api/sessao").json()["ultimo_usuario"] == "Chefe"      # erro não troca o lembrado


def test_entrada_mostra_os_usuarios_e_o_favorito(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    acesso.criar_usuario(banco, "Antigo", "antigo123", "consulta", por="Hugo")
    acesso.definir_ativo(banco, "Antigo", False, por="Hugo")
    s = _cliente(api).get("/api/sessao").json()
    assert [u["nome"] for u in s["usuarios"]] == ["Hugo", "Chefe"] and s["favorito"] == ""     # só ativos, admin primeiro
    c = _cliente(api, "Hugo", "admin123")
    assert c.get("/api/sessao").json()["usuarios"] == []                                       # com sessão, não lista
    assert c.post("/api/preferencias/favorito", json={"nome": "Chefe"}).status_code == 200
    assert _cliente(api).get("/api/sessao").json()["favorito"] == "Chefe"
    assert c.post("/api/preferencias/favorito", json={"nome": "Ninguém"}).status_code == 400
    assert c.post("/api/preferencias/favorito", json={"nome": ""}).status_code == 200           # tira o favorito
    assert _cliente(api).get("/api/sessao").json()["favorito"] == ""


def test_favorito_pede_sessao(tmp_path, monkeypatch):
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    assert _cliente(api).post("/api/preferencias/favorito", json={"nome": "Hugo"}).status_code == 401
    assert _cliente(api, "Chefe", "consulta1").post("/api/preferencias/favorito", json={"nome": "Chefe"}).status_code == 200


def test_rotas_foto_e_renomear(tmp_path, monkeypatch):
    import base64
    api, banco = _config(tmp_path, monkeypatch)
    _usuarios(banco)
    c = _cliente(api, "Hugo", "admin123")
    img = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 50).decode()
    assert c.post("/api/usuarios/foto", json={"nome": "Hugo", "imagem": img}).status_code == 200
    livre = _cliente(api).get("/api/usuarios/foto/Hugo")                       # a entrada mostra sem sessão
    assert livre.status_code == 200 and livre.headers["content-type"] == "image/jpeg"
    assert _cliente(api).get("/api/sessao").json()["usuarios"][0]["foto"] is True
    assert _cliente(api).get("/api/usuarios/foto/Chefe").status_code == 404
    assert c.post("/api/usuarios/renomear", json={"nome": "Hugo", "novo": "H. Hoth"}).status_code == 200
    assert c.get("/api/sessao").json()["usuario"]["nome"] == "H. Hoth"
    cc = _cliente(api, "Chefe", "consulta1")
    assert cc.post("/api/usuarios/renomear", json={"nome": "Chefe", "novo": "x"}).status_code == 403
