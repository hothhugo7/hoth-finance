"""Acesso ao app quando a fonte é o banco: usuários (Administrador / Consulta), senhas e sessões.

- Senha só como hash scrypt com sal (nunca em texto, nunca no histórico).
- Sessão = token aleatório guardado só na memória deste processo: some quando o app fecha.
- 5 senhas erradas seguidas para o mesmo usuário ⇒ 30 s de espera.
- Toda alteração de usuário grava uma linha de histórico (sem a senha) na mesma transação.
"""
import base64
import contextvars
import datetime as dt
import hashlib
import hmac
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from .banco import esquema, historico

N, R, P, SAL, DK = 2 ** 14, 8, 1, 16, 32
MIN_SENHA = 4
MAX_ERROS, ESPERA = 5, 30


class SenhaInvalida(Exception):
    pass


class Bloqueado(Exception):
    pass


@dataclass(frozen=True)
class Sessao:
    token: str
    nome: str
    perfil: str


# quem está fazendo a requisição atual (a API define; o BancoEmUso lê para o histórico)
atual: contextvars.ContextVar[Sessao | None] = contextvars.ContextVar("hoth_sessao", default=None)

_sessoes: dict[str, Sessao] = {}
_erros: dict[str, tuple[int, float]] = {}   # nome (minúsculo) → (erros seguidos, instante do último)


def _agora() -> float:
    return time.monotonic()


def limpar_sessoes():
    _migrados.clear()
    _sessoes.clear()
    _erros.clear()


# ------------------------------------------------------------------ senhas
def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(SAL)
    h = hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=N, r=R, p=P, dklen=DK)
    return f"scrypt${N}${R}${P}${_b64(sal)}${_b64(h)}"


def confere(senha: str, guardado: str) -> bool:
    try:
        tipo, n, r, p, sal, h = guardado.split("$")
        if tipo != "scrypt":
            return False
        calc = hashlib.scrypt(senha.encode("utf-8"), salt=base64.b64decode(sal), n=int(n), r=int(r), p=int(p),
                              dklen=len(base64.b64decode(h)))
        return hmac.compare_digest(calc, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


# ------------------------------------------------------------------ usuários
_migrados: set[str] = set()


def _garantir(banco):
    """Banco de versão anterior ainda sem a tabela de usuários: migra uma vez por processo."""
    k = str(Path(banco).resolve())
    if k in _migrados:
        return
    con = esquema.conectar(Path(banco))
    try:
        esquema.migrar(con)
    finally:
        con.close()
    _migrados.add(k)


def _ler(banco):
    _garantir(banco)
    return esquema.conectar(Path(banco), somente_leitura=True)


def ha_usuarios(banco) -> bool:
    con = _ler(banco)
    try:
        return con.execute("select count(*) from usuario").fetchone()[0] > 0
    finally:
        con.close()


def listar_usuarios(banco) -> list[dict]:
    con = _ler(banco)
    try:
        return [{"nome": n, "perfil": p, "ativo": bool(a), "criado_em": c, "foto": bool(f)}
                for n, p, a, c, f in con.execute("select nome, perfil, ativo, criado_em, foto is not null from usuario order by perfil, nome")]
    finally:
        con.close()


def _alterar(banco, por, acao, chave, antes, depois, fazer):
    """Abre transação exclusiva, aplica `fazer(con)`, confere que sobra um admin ativo e grava o histórico."""
    _garantir(banco)
    con = esquema.conectar(Path(banco))
    con.isolation_level = None
    try:
        con.execute("begin exclusive")
        try:
            fazer(con)
            if con.execute("select count(*) from usuario where perfil='admin' and ativo=1").fetchone()[0] == 0:
                raise ValueError("O app precisa de pelo menos um administrador ativo.")
            agora = dt.datetime.now().replace(microsecond=0).isoformat()
            historico.registrar(con, [{"tabela": "usuario", "chave": chave, "antes": antes, "depois": depois}],
                                quando=agora, usuario=por or chave, perfil="admin", acao=acao, tela="Usuários",
                                motivo=acao, lote=None)
            con.execute("commit")
        except BaseException:
            con.execute("rollback")
            raise
    finally:
        con.close()


def _validar_senha(senha: str):
    if len(senha or "") < MIN_SENHA:
        raise ValueError(f"A senha precisa ter pelo menos {MIN_SENHA} caracteres.")


def criar_usuario(banco, nome: str, senha: str, perfil: str, *, por: str | None):
    nome = (nome or "").strip()
    if not nome:
        raise ValueError("Informe o nome do usuário.")
    if perfil not in ("admin", "consulta"):
        raise ValueError("Perfil inválido.")
    _validar_senha(senha)
    if not ha_usuarios(banco) and perfil != "admin":
        raise ValueError("O primeiro usuário precisa ser administrador.")
    h = hash_senha(senha)

    def fazer(con):
        if por is None and con.execute("select count(*) from usuario").fetchone()[0]:   # dentro da transação
            raise ValueError("O administrador já foi criado.")
        if con.execute("select 1 from usuario where nome = ?", (nome,)).fetchone():
            raise ValueError(f"O usuário {nome} já existe.")
        con.execute("insert into usuario (nome, perfil, senha_hash, criado_em, ativo) values (?,?,?,?,1)",
                    (nome, perfil, h, dt.datetime.now().replace(microsecond=0).isoformat()))
    _alterar(banco, por, "Usuário criado", nome, None, {"perfil": perfil, "ativo": True}, fazer)


def _existe(con, nome):
    r = con.execute("select nome, ativo from usuario where nome = ?", (nome,)).fetchone()
    if not r:
        raise ValueError(f"Usuário {nome} não encontrado.")
    return r


def trocar_senha(banco, nome: str, nova: str, *, por: str):
    _validar_senha(nova)
    h = hash_senha(nova)

    def fazer(con):
        _existe(con, nome)
        con.execute("update usuario set senha_hash = ? where nome = ?", (h, nome))
    _alterar(banco, por, "Senha trocada", nome, None, {"senha": "alterada"}, fazer)
    for t, s in list(_sessoes.items()):   # outras sessões do usuário caem
        if s.nome.lower() == nome.lower() and (por or "").lower() != nome.lower():
            _sessoes.pop(t, None)


def definir_ativo(banco, nome: str, ativo: bool, *, por: str):
    def fazer(con):
        _existe(con, nome)
        con.execute("update usuario set ativo = ? where nome = ?", (1 if ativo else 0, nome))
    _alterar(banco, por, "Usuário ativado" if ativo else "Usuário desativado", nome,
             {"ativo": not ativo}, {"ativo": ativo}, fazer)


def trocar_minha_senha(banco, token: str, atual: str, nova: str):
    """O próprio usuário troca a senha informando a atual; as OUTRAS sessões dele caem (ex.: suspeita de senha vista)."""
    s = sessao(banco, token)
    if s is None:
        raise ValueError("Entre de novo para trocar a senha.")
    con = _ler(banco)
    try:
        r = con.execute("select senha_hash from usuario where nome = ?", (s.nome,)).fetchone()
    finally:
        con.close()
    if not r or not confere(atual or "", r[0]):
        raise ValueError("A senha atual não confere.")
    trocar_senha(banco, s.nome, nova, por=s.nome)
    for t, x in list(_sessoes.items()):
        if x.nome.lower() == s.nome.lower() and t != token:
            _sessoes.pop(t, None)


MAX_FOTO = 300_000


def renomear(banco, nome: str, novo: str, *, por: str):
    novo = (novo or "").strip()
    if not novo:
        raise ValueError("Informe o novo nome.")

    def fazer(con):
        _existe(con, nome)
        r = con.execute("select nome from usuario where nome = ?", (novo,)).fetchone()
        if r and r[0].lower() != nome.lower():
            raise ValueError(f"O usuário {novo} já existe.")
        con.execute("update usuario set nome = ? where nome = ?", (novo, nome))
    _alterar(banco, por, "Usuário renomeado", novo, {"nome": nome}, {"nome": novo}, fazer)
    for t, s in list(_sessoes.items()):   # quem está logado continua, com o nome novo
        if s.nome.lower() == nome.lower():
            _sessoes[t] = Sessao(t, novo, s.perfil)


def definir_foto(banco, nome: str, imagem: bytes | None, *, por: str):
    """Foto de perfil (JPEG/PNG/WebP, até 300 KB) ou None para tirar. O histórico registra só que mudou."""
    if imagem is not None:
        if not (imagem[:3] == b"\xff\xd8\xff" or imagem[:8] == b"\x89PNG\r\n\x1a\n" or (imagem[:4] == b"RIFF" and imagem[8:12] == b"WEBP")):
            raise ValueError("O arquivo não é uma imagem (JPEG, PNG ou WebP).")
        if len(imagem) > MAX_FOTO:
            raise ValueError("Imagem grande demais (máximo 300 KB).")

    def fazer(con):
        _existe(con, nome)
        con.execute("update usuario set foto = ? where nome = ?", (imagem, nome))
    _alterar(banco, por, "Foto de perfil", nome, None, {"foto": "alterada" if imagem else "removida"}, fazer)


def foto(banco, nome: str) -> bytes | None:
    con = _ler(banco)
    try:
        r = con.execute("select foto from usuario where nome = ? and ativo = 1", (nome,)).fetchone()
        return bytes(r[0]) if r and r[0] is not None else None
    finally:
        con.close()


# ------------------------------------------------------------------ sessões
def entrar(banco, nome: str, senha: str) -> Sessao:
    k = (nome or "").strip().lower()
    erros, quando = _erros.get(k, (0, 0.0))
    if erros >= MAX_ERROS and _agora() - quando < ESPERA:
        raise Bloqueado(f"Muitas tentativas. Tente de novo em {ESPERA} s.")
    con = _ler(banco)
    try:
        r = con.execute("select nome, perfil, senha_hash from usuario where nome = ? and ativo = 1", ((nome or "").strip(),)).fetchone()
    finally:
        con.close()
    if not r or not confere(senha or "", r[2]):
        if not r:
            confere(senha or "", hash_senha("x"))   # mesmo tempo com ou sem usuário
        _erros[k] = ((0 if erros >= MAX_ERROS else erros) + 1, _agora())
        raise SenhaInvalida("Usuário ou senha incorretos.")
    _erros.pop(k, None)
    s = Sessao(secrets.token_urlsafe(32), r[0], r[1])
    _sessoes[s.token] = s
    return s


def sessao(banco, token: str | None) -> Sessao | None:
    s = _sessoes.get(token or "")
    if not s:
        return None
    con = _ler(banco)
    try:
        r = con.execute("select perfil from usuario where nome = ? and ativo = 1", (s.nome,)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    if not r:
        _sessoes.pop(s.token, None)
        return None
    return s if r[0] == s.perfil else Sessao(s.token, s.nome, r[0])


def sair(token: str | None):
    _sessoes.pop(token or "", None)
