import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco import esquema  # noqa: E402

TABELAS = {"empresa", "grupo", "conta", "banco", "lancamento", "saldo_informado", "ajuste_dre", "orcamento",
           "dre_manual", "regra_fixa", "auditoria_planilha", "metadados"}


def test_criar_tem_todas_as_tabelas(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    nomes = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    assert TABELAS <= nomes


def test_versao_e_modo_do_diario(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    assert con.execute("select valor from metadados where chave='versao_esquema'").fetchone()[0] == str(esquema.VERSAO_ESQUEMA)
    assert con.execute("pragma journal_mode").fetchone()[0] == "delete"


def test_somente_leitura_recusa_escrita(tmp_path):
    esquema.criar(tmp_path / "h.db").close()
    con = esquema.conectar(tmp_path / "h.db", somente_leitura=True)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("insert into metadados values ('x', 'y')")


def _linha_hist(con):
    con.execute("insert into historico (quando, usuario, perfil, acao, tela, tabela, chave, antes, depois, motivo, lote)"
                " values ('2026-11-27T10:00:00','u','admin','a','t','lancamento','ID 1','{}','{}','m',0)")
    con.commit()


def test_historico_nao_aceita_update_nem_delete(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    _linha_hist(con)
    for sql in ("update historico set motivo = 'x'", "delete from historico"):
        with pytest.raises(sqlite3.IntegrityError, match="histórico não pode ser alterado"):
            con.execute(sql)
    assert con.execute("select motivo from historico").fetchall() == [("m",)]


def test_migrar_v2_para_v3(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    con.execute("drop trigger historico_sem_update"); con.execute("drop trigger historico_sem_delete")
    con.execute("drop table historico")
    con.execute("update metadados set valor = '2' where chave = 'versao_esquema'")
    con.execute("insert into auditoria values (0,'q','a','d',1,'',''))".replace("))", ")"))
    con.commit()
    esquema.migrar(con)
    assert con.execute("select valor from metadados where chave='versao_esquema'").fetchone()[0] == str(esquema.VERSAO_ESQUEMA)
    assert con.execute("select count(*) from auditoria").fetchone()[0] == 1
    _linha_hist(con)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("delete from historico")


def test_migrar_para_v4_cria_usuario(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    con.execute("drop table usuario")
    con.execute("update metadados set valor = '3' where chave = 'versao_esquema'"); con.commit()
    esquema.migrar(con)
    assert con.execute("select valor from metadados where chave='versao_esquema'").fetchone()[0] == str(esquema.VERSAO_ESQUEMA)
    con.execute("insert into usuario (nome, perfil, senha_hash, criado_em) values ('Ana','admin','h','2026')")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("insert into usuario (nome, perfil, senha_hash, criado_em) values ('ANA','consulta','h','2026')")


def test_perfil_invalido_recusado(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("insert into usuario (nome, perfil, senha_hash, criado_em) values ('x','dono','h','2026')")


def test_somente_leitura_por_endereco_de_rede(tmp_path):
    import os
    pasta = os.environ.get("HOTH_TESTE_UNC")          # uma pasta \servidor\... onde o teste pode gravar
    if not pasta or not Path(pasta).exists():
        pytest.skip("defina HOTH_TESTE_UNC com uma pasta de rede")
    unc = Path(pasta) / f"teste-{os.getpid()}.db"
    esquema.criar(unc).close()
    try:
        _conferir_leitura(unc)
    finally:
        unc.unlink(missing_ok=True)


def _conferir_leitura(unc):
    con = esquema.conectar(unc, somente_leitura=True)
    assert con.execute("select count(*) from empresa").fetchone()[0] == 0
    with pytest.raises(sqlite3.OperationalError):
        con.execute("insert into metadados values ('x','y')")
    con.close()


def test_cadastro_loja_pela_rede():
    import os
    from hoth.titulos import cadastro_loja
    pasta = os.environ.get("HOTH_TESTE_UNC")
    if not pasta or not Path(pasta).exists():
        pytest.skip("defina HOTH_TESTE_UNC com uma pasta de rede")
    f = Path(pasta) / f"cad-{os.getpid()}.sqlite3"
    con = sqlite3.connect(f)
    con.execute("create table fornecedores (codigo, categoria)")
    con.execute("insert into fornecedores values (123, 'limpeza')")
    con.commit(); con.close()
    try:
        assert cadastro_loja(f) == {"123": "LIMPEZA"}
    finally:
        f.unlink(missing_ok=True)


def test_migrar_v4_para_v5_mantem_usuarios(tmp_path):
    con = esquema.criar(tmp_path / "h.db")
    con.execute("drop table usuario")
    con.execute("create table usuario (nome text primary key collate nocase, perfil text not null check (perfil in ('admin','consulta')),"
                " senha_hash text not null, criado_em, ativo integer not null default 1)")
    con.execute("insert into usuario values ('Hugo','admin','h','x',1)")
    con.execute("update metadados set valor = '4' where chave = 'versao_esquema'"); con.commit()
    esquema.migrar(con)
    assert con.execute("select nome, foto from usuario").fetchall() == [("Hugo", None)]
