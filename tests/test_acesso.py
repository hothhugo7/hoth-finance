import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import acesso  # noqa: E402
from hoth.banco import esquema  # noqa: E402


@pytest.fixture
def banco(tmp_path):
    f = tmp_path / "Hoth.db"
    esquema.criar(f).close()
    acesso.limpar_sessoes()
    return f


@pytest.fixture
def relogio(monkeypatch):
    t = {"agora": 1000.0}
    monkeypatch.setattr(acesso, "_agora", lambda: t["agora"])
    return t


def test_hash_nunca_igual_e_confere():
    a, b = acesso.hash_senha("segredo1"), acesso.hash_senha("segredo1")
    assert a != b and a.startswith("scrypt$16384$8$1$") and "segredo1" not in a
    assert acesso.confere("segredo1", a) and not acesso.confere("segredo2", a) and not acesso.confere("x", "lixo")


def test_primeiro_usuario_tem_de_ser_admin(banco):
    assert not acesso.ha_usuarios(banco)
    with pytest.raises(ValueError, match="administrador"):
        acesso.criar_usuario(banco, "Chefe", "123456", "consulta", por=None)
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    assert acesso.ha_usuarios(banco)
    assert acesso.listar_usuarios(banco) == [{"nome": "Hugo", "perfil": "admin", "ativo": True, "criado_em": acesso.listar_usuarios(banco)[0]["criado_em"], "foto": False}]


def test_nome_repetido_sem_maiusculas(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    with pytest.raises(ValueError, match="já existe"):
        acesso.criar_usuario(banco, "HUGO", "123456", "consulta", por="Hugo")


def test_senha_curta(banco):
    with pytest.raises(ValueError, match="4"):
        acesso.criar_usuario(banco, "Hugo", "123", "admin", por=None)
    acesso.criar_usuario(banco, "Hugo", "1234", "admin", por=None)          # 4 caracteres bastam


def test_entrar_e_sessao(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    s = acesso.entrar(banco, "hugo", "123456")
    assert (s.nome, s.perfil) == ("Hugo", "admin") and len(s.token) >= 32
    assert acesso.sessao(banco, s.token).nome == "Hugo"
    acesso.sair(s.token)
    assert acesso.sessao(banco, s.token) is None and acesso.sessao(banco, "forjado") is None


def test_senha_errada(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    with pytest.raises(acesso.SenhaInvalida):
        acesso.entrar(banco, "Hugo", "errada")
    with pytest.raises(acesso.SenhaInvalida):
        acesso.entrar(banco, "Ninguém", "123456")


def test_bloqueio_apos_5_erros(banco, relogio):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    for _ in range(5):
        with pytest.raises(acesso.SenhaInvalida):
            acesso.entrar(banco, "Hugo", "errada")
    with pytest.raises(acesso.Bloqueado, match="30 s"):
        acesso.entrar(banco, "Hugo", "123456")          # mesmo com a senha certa
    relogio["agora"] += 31
    assert acesso.entrar(banco, "Hugo", "123456").nome == "Hugo"


def test_usuario_desativado_perde_sessao(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    acesso.criar_usuario(banco, "Chefe", "abcdef", "consulta", por="Hugo")
    s = acesso.entrar(banco, "Chefe", "abcdef")
    acesso.definir_ativo(banco, "Chefe", False, por="Hugo")
    assert acesso.sessao(banco, s.token) is None
    with pytest.raises(acesso.SenhaInvalida):
        acesso.entrar(banco, "Chefe", "abcdef")


def test_trocar_senha(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    acesso.trocar_senha(banco, "Hugo", "novasenha", por="Hugo")
    assert acesso.entrar(banco, "Hugo", "novasenha")
    with pytest.raises(acesso.SenhaInvalida):
        acesso.entrar(banco, "Hugo", "123456")


def test_nao_fica_sem_admin(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    with pytest.raises(ValueError, match="administrador"):
        acesso.definir_ativo(banco, "Hugo", False, por="Hugo")


def test_historico_sem_senha(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    acesso.criar_usuario(banco, "Chefe", "abcdef", "consulta", por="Hugo")
    acesso.trocar_senha(banco, "Chefe", "zzz999", por="Hugo")
    con = sqlite3.connect(banco)
    linhas = con.execute("select usuario, acao, tabela, chave, coalesce(antes,''), coalesce(depois,'') from historico").fetchall()
    hashes = [r[0] for r in con.execute("select senha_hash from usuario")]
    con.close()
    texto = repr(linhas)
    assert len(linhas) == 3 and all(r[2] == "usuario" for r in linhas) and linhas[1][0] == "Hugo"
    assert not any(x in texto for x in ("123456", "abcdef", "zzz999", "scrypt", *hashes))


def test_banco_de_versao_anterior_ganha_a_tabela(tmp_path):
    f = tmp_path / "Hoth.db"
    con = esquema.criar(f)
    con.execute("drop table usuario")
    con.execute("update metadados set valor = '3' where chave = 'versao_esquema'"); con.commit(); con.close()
    acesso.limpar_sessoes()
    assert acesso.ha_usuarios(f) is False
    acesso.criar_usuario(f, "Hugo", "123456", "admin", por=None)
    assert acesso.entrar(f, "Hugo", "123456").perfil == "admin"


def test_trocar_a_propria_senha_derruba_as_outras_sessoes(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    roubada, atual = acesso.entrar(banco, "Hugo", "123456"), acesso.entrar(banco, "Hugo", "123456")
    acesso.trocar_minha_senha(banco, atual.token, "123456", "nova-senha")
    assert acesso.sessao(banco, roubada.token) is None and acesso.sessao(banco, atual.token) is not None
    assert len([s for s in acesso._sessoes.values() if s.nome == "Hugo"]) == 1     # conferir a atual não cria sessão
    with pytest.raises(ValueError, match="atual"):
        acesso.trocar_minha_senha(banco, atual.token, "errada", "outra-senha")


def test_primeiro_admin_dentro_da_transacao(banco, monkeypatch):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    monkeypatch.setattr(acesso, "ha_usuarios", lambda b: False)      # os dois pedidos passaram juntos pela checagem
    with pytest.raises(ValueError, match="já foi criado"):
        acesso.criar_usuario(banco, "Intruso", "123456", "admin", por=None)


JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100


def test_renomear_mantem_sessao_e_historico(banco):
    acesso.criar_usuario(banco, "Hugo Hoth - ADM", "123456", "admin", por=None)
    s = acesso.entrar(banco, "Hugo Hoth - ADM", "123456")
    acesso.renomear(banco, "Hugo Hoth - ADM", "H. Hoth - ADM", por="Hugo Hoth - ADM")
    assert [u["nome"] for u in acesso.listar_usuarios(banco)] == ["H. Hoth - ADM"]
    assert acesso.sessao(banco, s.token).nome == "H. Hoth - ADM"                 # continua logado com o nome novo
    assert acesso.entrar(banco, "H. Hoth - ADM", "123456")
    con = sqlite3.connect(banco)
    ult = con.execute("select acao, chave, antes, depois from historico order by id desc limit 1").fetchone()
    con.close()
    assert ult[0] == "Usuário renomeado" and "Hugo Hoth - ADM" in ult[2] and "H. Hoth - ADM" in ult[3]


def test_renomear_para_nome_existente(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    acesso.criar_usuario(banco, "Chefe", "abcdef", "consulta", por="Hugo")
    with pytest.raises(ValueError, match="já existe"):
        acesso.renomear(banco, "Chefe", "HUGO", por="Hugo")


def test_foto(banco):
    acesso.criar_usuario(banco, "Hugo", "123456", "admin", por=None)
    assert acesso.foto(banco, "Hugo") is None
    acesso.definir_foto(banco, "Hugo", JPEG, por="Hugo")
    assert acesso.foto(banco, "Hugo") == JPEG and acesso.listar_usuarios(banco)[0]["foto"] is True
    with pytest.raises(ValueError, match="imagem"):
        acesso.definir_foto(banco, "Hugo", b"nao e imagem", por="Hugo")
    with pytest.raises(ValueError, match="grande"):
        acesso.definir_foto(banco, "Hugo", JPEG + b"0" * 400_000, por="Hugo")
    acesso.definir_foto(banco, "Hugo", None, por="Hugo")
    assert acesso.foto(banco, "Hugo") is None
    con = sqlite3.connect(banco)
    assert all(len(r[0] or "") < 200 for r in con.execute("select depois from historico"))     # a imagem não vai para o histórico
    con.close()
