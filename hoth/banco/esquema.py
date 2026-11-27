"""Esquema do banco SQLite do Hoth Finance (fase 1: tudo o que forma a DRE/DFC e as regras de classificação).

Espelha as abas/tabelas da planilha. Valores em REAL com o valor exato da célula (sem arredondar), datas em ISO,
vazio = NULL. `ordem` guarda a posição da linha na planilha para a releitura voltar igual.
Diário em modo DELETE: o WAL não funciona em pasta de rede (o banco vai para \\\\\\\\servidor\\\\financeiro).
"""
import sqlite3
from pathlib import Path

VERSAO_ESQUEMA = 5

DDL = """
-- colunas de dado SEM tipo declarado: o SQLite guarda exatamente o que veio da planilha (int, float, texto, NULL),
-- sem converter (ex.: 100 inteiro não vira 100.0; documento numérico não vira texto). Chaves: só onde a planilha garante.
create table empresa (nome, ano_base, meses_fechados);
create table grupo (codigo primary key, nome, natureza, entra_dre, entra_dfc, resultado_apos, base_percentual, ordem);
create table conta (codigo primary key, nome unique, grupo, grupo_dre, entra_dfc, entra_dre, fixo_variavel, ativa, ordem,
                    ordem_dre, dre_manual, observacao);
create table banco (nome primary key, tipo, saldo_inicial, ativo, ordem);
create table lancamento (ordem integer primary key, id, banco, data, descricao, documento, valor, conta, codigo, grupo,
                         origem, referencia, observacao, importado_em);   -- id não é único na planilha (pode vir vazio)
create index lancamento_id on lancamento (id);
create table saldo_informado (ordem integer primary key, banco, ano, mes, saldo);
create table ajuste_dre (ordem integer primary key, ano, mes, conta, tipo, valor, motivo);
create table orcamento (ordem integer primary key, ano, mes, conta, valor);
create table dre_manual (ordem integer primary key, ano, mes, conta, valor);
create table regra_fixa (chave primary key, conta, dados);   -- dados = a regra inteira (JSON), como no arquivo
create table auditoria_planilha (ordem integer primary key, quando, acao, detalhe, linhas, arquivo, backup);
create table auditoria (ordem integer primary key, quando, acao, detalhe, linhas, arquivo, backup);   -- gravações feitas no banco
create table metadados (chave primary key, valor);
"""

# histórico append-only (v3): uma linha por registro alterado; os gatilhos recusam qualquer edição ou exclusão
# usuários (v4): senha só como hash scrypt; nome único sem diferenciar maiúsculas
DDL_USUARIO = """
create table if not exists usuario (nome text primary key collate nocase,
                                    perfil text not null check (perfil in ('admin', 'consulta')),
                                    senha_hash text not null, criado_em, ativo integer not null default 1, foto blob);
"""

DDL_HISTORICO = """
create table if not exists historico (id integer primary key autoincrement, quando, usuario, perfil, acao, tela, tabela,
                                      chave, antes, depois, motivo, lote);
create index if not exists historico_quando on historico (quando);
create trigger if not exists historico_sem_update before update on historico
    begin select raise(abort, 'histórico não pode ser alterado'); end;
create trigger if not exists historico_sem_delete before delete on historico
    begin select raise(abort, 'histórico não pode ser alterado'); end;
"""


def _pragmas(con: sqlite3.Connection):
    con.execute("pragma foreign_keys = on")


def criar(caminho: Path) -> sqlite3.Connection:
    """Cria um banco vazio com todas as tabelas (apaga o arquivo se já existir)."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if caminho.exists():
        caminho.unlink()
    con = sqlite3.connect(caminho)
    con.execute("pragma journal_mode = delete")
    _pragmas(con)
    con.executescript(DDL + DDL_HISTORICO + DDL_USUARIO)
    con.execute("insert into metadados values ('versao_esquema', ?)", (str(VERSAO_ESQUEMA),))
    con.commit()
    return con


def migrar(con: sqlite3.Connection):
    """Atualiza um banco de versão anterior (v1 → v2: tabela auditoria; v2 → v3: histórico append-only; v3 → v4: usuários)."""
    v = int((con.execute("select valor from metadados where chave='versao_esquema'").fetchone() or ["1"])[0])
    if v < 2:
        con.execute("create table if not exists auditoria (ordem integer primary key, quando, acao, detalhe, linhas, arquivo, backup)")
    if v < 3:
        con.executescript(DDL_HISTORICO)
    if v < 4:
        con.executescript(DDL_USUARIO)
    elif v < 5:   # v4 → v5: foto de perfil
        con.execute("alter table usuario add column foto blob")
    if v < VERSAO_ESQUEMA:
        con.execute("insert or replace into metadados values ('versao_esquema', ?)", (str(VERSAO_ESQUEMA),))
        con.commit()


def _uri(caminho: Path) -> str:
    """URI de arquivo para o SQLite. Endereço de rede (//servidor/pasta) vira file:////servidor/pasta — o SQLite não
    aceita o servidor como "authority" (file://servidor/...), que é o que Path.as_uri() produz."""
    from urllib.parse import quote
    texto = str(caminho.resolve()).replace("\\", "/")
    if texto.startswith("//"):
        return "file://" + quote("//" + texto.lstrip("/"), safe="/$:")
    return caminho.resolve().as_uri()


def conectar(caminho: Path, somente_leitura: bool = False) -> sqlite3.Connection:
    """Abre o banco; `somente_leitura` abre por URI mode=ro (qualquer escrita levanta OperationalError)."""
    caminho = Path(caminho)
    if somente_leitura:
        con = sqlite3.connect(f"{_uri(caminho)}?mode=ro", uri=True)
    else:
        con = sqlite3.connect(caminho)
    _pragmas(con)
    return con
