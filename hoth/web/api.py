"""API local do app Hoth (FastAPI). Só escuta em 127.0.0.1.

Leituras usam a planilha em uso; toda gravação passa por PlanilhaEmUso (backup antes, cópia temporária,
troca no fim). Uma gravação por vez.
"""
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import threading
import time
from urllib.parse import quote
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import acesso, caixa, colagem, config, fonte as fonte_dados, despesas, dre, fechamento, setores
from ..classificador import Classificador, chave_regra_descricao, codigo_fornecedor
from ..comprovantes import ler_pasta
from ..conciliacao import PAGOS, SITUACOES, aplicar_resultado, conciliar
from ..consulta import candidatos_malote
from ..fatura import (DEBITO, SenhaFatura, aberta_a_mao, achar_debito, classificar_itens,
                      itens_como_lancamentos, ler_fatura, listar_pdfs)
from ..fatura import agrupar as agrupar_itens
from ..fatura import sha256 as fatura_sha256
from ..fluxo import NOME_ARQUIVO as NOME_FLUXO
from ..fluxo import SEM_CATEGORIA, calcular, gerar_planilha, movimentos, por_mes, sugestao_entradas
from ..gravacao import PlanilhaEmUso, PlanilhaOcupada, _substituir
from ..importacao import (arquivo_regras_fixas, carregar_regras_fixas, importar_escolhas, previa, salvar_regra_fixa,
                          titulos_identificados)
from ..titulos import (MARCAS, ligar_automatico, migrar_gemeos, ArquivoTitulos, aplicar_importacao, cadastro_loja, comparar_importacao,
                       aplicar_importacao_pagas, comparar_importacao_pagas, conferir_titulos_do_malote, criar_categoria,
                       definir_categorias, editar_malote, eh_ret_pagas, excluir_malote, ler_ret_abertos, ler_ret_pagas,
                       ligar_linha_malote, novo_id_malote, sugestoes_malote, titulos_em_malote)
from ..plano import ErroPlano, Rascunho, editor_com_rascunho
from ..planilha_atual import aplicar_renomeacoes, ler
from ..resultados import bases as bases_dre
from ..resultados import calcular as calcular_resultados
from ..resultados import dfc as calcular_dfc
from ..resultados import realizado_por_conta
from ..texto import chave

RAIZ = config.RAIZ
ESTATICO = Path(__file__).resolve().parent / "static"
DADOS = RAIZ / "Dados"

_trava = threading.Lock()
_sessoes: dict[str, dict] = {}
_cache = {"chave": None, "conteudo": None}


def _planilha():
    """A fonte de dados configurada: PlanilhaEmUso (hoje) ou BancoEmUso (depois da troca) — mesmos métodos."""
    return fonte_dados.fonte()


def _origem_previa():
    """O que a prévia do extrato lê (histórico e regras fixas): o caminho da planilha ou o próprio banco."""
    f = _planilha()
    return f if fonte_dados.e_banco(f) else f.caminho


def _origem_regras() -> str:
    """Onde as regras fixas ficam (para a tela de Aprendizado): o arquivo ao lado da planilha ou o banco."""
    f = _planilha()
    return f"{f.caminho} (banco)" if fonte_dados.e_banco(f) else str(arquivo_regras_fixas(f.caminho))


def _caminho_planilha() -> Path:
    """A planilha Excel em si (validação da migração, abrir no Excel), qualquer que seja a fonte."""
    return Path(config.carregar()["planilha"])


def _chave_cache(caminho: Path) -> tuple:
    """Muda a cada gravação: o arquivo e, se existir, o diário WAL do SQLite (onde a gravação fica antes do checkpoint)."""
    k = [str(caminho)]
    for f in (caminho, caminho.with_name(caminho.name + "-wal")):
        if f.exists():
            st = f.stat()
            k += [st.st_mtime_ns, st.st_size]
    return tuple(k)


def _conteudo():
    pl = _planilha()
    k = _chave_cache(pl.caminho)
    if _cache["chave"] != k:
        _cache["conteudo"], _cache["chave"] = fonte_dados.ler_conteudo(pl), k
    return _cache["conteudo"]


def _gravando(func):
    """Executa uma gravação com a trava e traduz os erros conhecidos para HTTP."""
    if not _trava.acquire(blocking=False):
        raise HTTPException(409, "Já existe uma gravação em andamento. Aguarde.")
    try:
        from ..banco.gravar import BancoEmUso
        BancoEmUso.ultimo_aviso = ""
        r = func()
        if BancoEmUso.ultimo_aviso and isinstance(r, dict):
            r = {**r, "aviso_espelho": BancoEmUso.ultimo_aviso}
        return r
    except PlanilhaOcupada as e:
        raise HTTPException(423, str(e))
    except (ValueError, ErroPlano) as e:
        raise HTTPException(400, str(e))
    finally:
        _trava.release()
        _cache["chave"] = None


def _rascunho() -> Rascunho:
    return Rascunho(DADOS / "plano_rascunho.json")


def _uso(cont) -> Counter:
    uso = Counter(l["conta"] for l in cont.lancamentos if l["conta"])
    for lista in (cont.ajustes, cont.orcamento, cont.dre_manual):
        uso.update(x["conta"] for x in lista if x.get("conta"))
    return uso


app = FastAPI(title="Hoth Finance")


# ------------------------------------------------------------------- acesso (fonte banco: usuário e senha)
COOKIE = "hoth_sessao"
# não pedem sessão (entrar/criar o primeiro administrador) ou são desta máquina (tema da tela)
_LIVRES_PREFIXO = ("/api/usuarios/foto/",)   # foto de perfil: aparece na tela de entrada (sem sessão)
_LIVRES = {("GET", "/api/sessao"), ("POST", "/api/sessao/entrar"), ("POST", "/api/sessao/sair"),
           ("POST", "/api/sessao/primeiro-admin"), ("GET", "/api/preferencias"), ("POST", "/api/preferencias")}


# preferências desta máquina que qualquer perfil pode gravar (com sessão): não mexem nos dados
_LOCAIS_COM_SESSAO = {("POST", "/api/preferencias/favorito")}


def _banco_acesso() -> Path | None:
    """O banco, quando é a fonte (aí o app pede usuário e senha); None com a planilha (app como sempre foi)."""
    c = fonte_dados.caminhos()
    return c["banco"] if c["fonte"] == "banco" else None


@app.middleware("http")
async def controle_de_acesso(request: Request, call_next):
    """Sem sessão ⇒ 401; perfil Consulta ⇒ 403 em todo método que não seja leitura (bloqueio no servidor,
    por método: uma rota de gravação nova já nasce bloqueada)."""
    caminho, metodo = request.url.path, request.method
    if not caminho.startswith("/api/") or (metodo, caminho) in _LIVRES or (metodo == "GET" and caminho.startswith(_LIVRES_PREFIXO)):
        return await call_next(request)
    banco = _banco_acesso()
    if banco is None:
        return await call_next(request)
    s = acesso.sessao(banco, request.cookies.get(COOKIE))
    if s is None:
        return JSONResponse({"detail": "Entre com usuário e senha."}, status_code=401)
    if s.perfil != "admin" and metodo not in ("GET", "HEAD") and (metodo, caminho) not in _LOCAIS_COM_SESSAO:
        return JSONResponse({"detail": "Perfil Consulta: somente leitura."}, status_code=403)
    marca = acesso.atual.set(s)
    try:
        return await call_next(request)
    finally:
        acesso.atual.reset(marca)


def _guardar_cookie(resposta: Response, s):
    resposta.set_cookie(COOKIE, s.token, httponly=True, samesite="strict")   # sem validade: some ao fechar o app
    try:   # só o NOME do último que entrou neste computador (a senha nunca é guardada)
        DADOS.mkdir(parents=True, exist_ok=True)
        (DADOS / "ultimo_usuario.txt").write_text(s.nome, encoding="utf-8")
    except OSError:
        pass


def _ler_local(nome: str) -> str:
    try:
        return (DADOS / nome).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _ultimo_usuario() -> str:
    return _ler_local("ultimo_usuario.txt")


class Favorito(BaseModel):
    nome: str


@app.post("/api/preferencias/favorito")
def preferencias_favorito(req: Favorito):
    """Usuário que aparece primeiro na entrada DESTE computador ("" tira)."""
    banco = _banco_acesso()
    nome = req.nome.strip()
    if nome and (banco is None or not any(u["nome"] == nome and u["ativo"] for u in acesso.listar_usuarios(banco))):
        raise HTTPException(400, "Usuário não encontrado.")
    DADOS.mkdir(parents=True, exist_ok=True)
    (DADOS / "usuario_favorito.txt").write_text(nome, encoding="utf-8")
    return {"favorito": nome}


class Entrada(BaseModel):
    nome: str
    senha: str


@app.get("/api/sessao")
def sessao_estado(request: Request):
    banco = _banco_acesso()
    if banco is None:
        return {"ativo": False, "precisa_criar_admin": False, "usuario": None, "ultimo_usuario": "", "usuarios": [], "favorito": ""}
    s = acesso.sessao(banco, request.cookies.get(COOKIE))
    # sem sessão: os cartões da tela de entrada (só ativos; administradores primeiro) — nunca dados de senha
    usuarios = [] if s else [{"nome": u["nome"], "perfil": u["perfil"], "foto": u["foto"]} for u in
                             sorted(acesso.listar_usuarios(banco), key=lambda u: (u["perfil"] != "admin", u["criado_em"] or "")) if u["ativo"]]
    return {"ativo": True, "precisa_criar_admin": not acesso.ha_usuarios(banco),
            "usuario": {"nome": s.nome, "perfil": s.perfil, "foto": acesso.foto(banco, s.nome) is not None} if s else None,
            "ultimo_usuario": _ultimo_usuario(),
            "usuarios": usuarios, "favorito": _ler_local("usuario_favorito.txt")}


@app.post("/api/sessao/entrar")
def sessao_entrar(req: Entrada, resposta: Response):
    banco = _banco_acesso()
    if banco is None:
        raise HTTPException(400, "O acesso com senha só vale com o banco de dados como fonte.")
    try:
        s = acesso.entrar(banco, req.nome, req.senha)
    except acesso.Bloqueado as e:
        raise HTTPException(429, str(e))
    except acesso.SenhaInvalida as e:
        raise HTTPException(401, str(e))
    _guardar_cookie(resposta, s)
    return {"nome": s.nome, "perfil": s.perfil}


@app.post("/api/sessao/sair")
def sessao_sair(request: Request, resposta: Response):
    acesso.sair(request.cookies.get(COOKIE))
    resposta.delete_cookie(COOKIE)
    return {"ok": True}


@app.post("/api/sessao/primeiro-admin")
def sessao_primeiro_admin(req: Entrada, resposta: Response):
    banco = _banco_acesso()
    if banco is None or acesso.ha_usuarios(banco):
        raise HTTPException(403, "O administrador já foi criado.")
    try:
        acesso.criar_usuario(banco, req.nome, req.senha, "admin", por=None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    s = acesso.entrar(banco, req.nome, req.senha)
    _guardar_cookie(resposta, s)
    return {"nome": s.nome, "perfil": s.perfil}


def _admin() -> tuple[Path, str]:
    s, banco = acesso.atual.get(), _banco_acesso()
    if banco is None:
        raise HTTPException(400, "Usuários só existem com o banco de dados como fonte.")
    if s is None or s.perfil != "admin":
        raise HTTPException(403, "Só o administrador gerencia usuários.")
    return banco, s.nome


def _usuarios_fazer(f):
    try:
        f()
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


class NovoUsuario(BaseModel):
    nome: str
    senha: str
    perfil: str = "consulta"


class NovaSenha(BaseModel):
    nome: str
    nova: str


class MinhaSenha(BaseModel):
    atual: str
    nova: str


class Ativo(BaseModel):
    nome: str
    ativo: bool


@app.get("/api/usuarios")
def usuarios_listar():
    banco, _ = _admin()
    return acesso.listar_usuarios(banco)


@app.post("/api/usuarios/criar")
def usuarios_criar(req: NovoUsuario):
    banco, por = _admin()
    return _usuarios_fazer(lambda: acesso.criar_usuario(banco, req.nome, req.senha, req.perfil, por=por))


@app.post("/api/usuarios/senha")
def usuarios_senha(req: NovaSenha):
    banco, por = _admin()
    return _usuarios_fazer(lambda: acesso.trocar_senha(banco, req.nome, req.nova, por=por))


@app.post("/api/usuarios/ativo")
def usuarios_ativo(req: Ativo):
    banco, por = _admin()
    return _usuarios_fazer(lambda: acesso.definir_ativo(banco, req.nome, req.ativo, por=por))


class Renomear(BaseModel):
    nome: str
    novo: str


class FotoPerfil(BaseModel):
    nome: str
    imagem: str | None = None   # data URL (data:image/jpeg;base64,…) ou None para tirar


@app.post("/api/usuarios/renomear")
def usuarios_renomear(req: Renomear):
    banco, por = _admin()

    def fazer():
        acesso.renomear(banco, req.nome, req.novo, por=por)
        for arq in ("ultimo_usuario.txt", "usuario_favorito.txt"):   # as preferências deste computador acompanham
            if _ler_local(arq).lower() == req.nome.lower():
                (DADOS / arq).write_text(req.novo.strip(), encoding="utf-8")
    return _usuarios_fazer(fazer)


@app.post("/api/usuarios/foto")
def usuarios_foto(req: FotoPerfil):
    import base64
    banco, por = _admin()
    imagem = None
    if req.imagem:
        try:
            imagem = base64.b64decode(req.imagem.split(",", 1)[-1], validate=True)
        except ValueError:
            raise HTTPException(400, "Imagem inválida.")
    return _usuarios_fazer(lambda: acesso.definir_foto(banco, req.nome, imagem, por=por))


@app.get("/api/usuarios/foto/{nome}")
def usuarios_foto_ler(nome: str):
    banco = _banco_acesso()
    dados = acesso.foto(banco, nome) if banco else None
    if not dados:
        raise HTTPException(404, "Sem foto.")
    tipo = "image/png" if dados[:4] == b"\x89PNG" else "image/webp" if dados[:4] == b"RIFF" else "image/jpeg"
    return Response(dados, media_type=tipo, headers={"Cache-Control": "no-store"})


@app.post("/api/usuarios/minha-senha")
def usuarios_minha_senha(req: MinhaSenha, request: Request):
    s, banco = acesso.atual.get(), _banco_acesso()
    if s is None or banco is None:
        raise HTTPException(401, "Entre com usuário e senha.")
    return _usuarios_fazer(lambda: acesso.trocar_minha_senha(banco, request.cookies.get(COOKIE), req.atual, req.nova))


@app.middleware("http")
async def sem_cache(request, call_next):
    resposta = await call_next(request)
    if request.url.path.startswith("/api/"):
        resposta.headers["Cache-Control"] = "no-store"
    return resposta


# ------------------------------------------------------------------- estado
@app.get("/api/estado")
def estado():
    pl = _planilha()
    cont = _conteudo()
    lanc = cont.lancamentos
    pendentes = [l for l in lanc if not l["conta"]]
    try:
        pl.verificar_livre()
        aberta = ""
    except PlanilhaOcupada as e:
        aberta = str(e)
    ultimas = [a for a in cont.auditoria if a[1] and a[1].startswith("Importação")]
    por_banco = Counter(l["banco"] for l in lanc)
    ultima_data = {}
    for l in lanc:
        if l["data"] and (l["banco"] not in ultima_data or l["data"] > ultima_data[l["banco"]]):
            ultima_data[l["banco"]] = l["data"]
    return {
        "empresa": cont.estrutura.empresa, "ano": cont.estrutura.ano, "planilha": str(pl.caminho),
        "fonte": "banco" if fonte_dados.e_banco(pl) else "planilha",
        "planilha_aberta": aberta, "lancamentos": len(lanc), "pendentes": len(pendentes),
        "pendentes_valor": round(sum(l["valor"] for l in pendentes), 2),
        "bancos": [{"banco": b, "lancamentos": n, "ultima_data": ultima_data.get(b)} for b, n in por_banco.most_common()],
        "ultima_importacao": ultimas[-1] if ultimas else None, "backups": len(pl.listar_backups()),
        "rascunho_plano": len(_rascunho().operacoes()),
    }


# ---------------------------------------------------------------- importação
@app.post("/api/importacao/previa")
async def importacao_previa(arquivo: UploadFile = File(...)):
    dados = await arquivo.read()
    sufixo = Path(arquivo.filename or "").suffix.lower()
    if sufixo not in (".xlsx", ".xls", ".ofx"):
        raise HTTPException(400, "Envie o extrato do Santander (.xlsx), o OFX da Cora (.ofx) ou o relatório da lotérica do RET (.xls)")
    h = hashlib.sha256(dados).hexdigest()
    pasta = DADOS / "Extratos" / f"{dt.date.today():%Y-%m}"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{Path(arquivo.filename).stem} [{h[:8]}]{sufixo}"
    if not destino.exists():
        destino.write_bytes(dados)
    cfg = config.carregar()
    try:
        p = previa(destino, _origem_previa(), cfg["pasta_comprovantes"], _comprovantes_lidos())
    except ValueError as e:
        raise HTTPException(400, str(e))
    token = secrets.token_urlsafe(12)
    _sessoes[token] = {"extrato": str(destino), "sha256": p["sha256"]}
    return {
        "token": token, "banco": p["banco"], "arquivo": arquivo.filename, "lidos": p["lidos"],
        "ja_existem": p["ja_existem"], "saldos": p["saldos"], "comprovantes_nao_lidos": p["comprovantes_nao_lidos"],
        "novos": [{
            "id": l["id"], "data": l["data"], "descricao": l["descricao"], "valor": l["valor"],
            "proposta": l["proposta"], "regra": l["regra"], "confianca": l["confianca"],
            "favorecido": l["favorecido"], "comprovante": l["comprovante"], "cpf_cnpj": l.get("cpf_cnpj", ""),
            "sugestoes": [{"conta": s[0], "motivo": s[1]} for s in l["sugestoes"]], "candidatos": l["candidatos"],
        } for l in sorted(p["novos"], key=lambda l: l["data"])],
    }


class Gravar(BaseModel):
    token: str
    escolhas: dict[str, str]


@app.post("/api/importacao/gravar")
def importacao_gravar(req: Gravar):
    s = _sessoes.get(req.token)
    if not s:
        raise HTTPException(404, "Prévia expirada. Envie o extrato de novo.")
    cfg = config.carregar()

    def fazer():
        info = importar_escolhas(s["extrato"], s["sha256"], req.escolhas, _planilha(), cfg["pasta_comprovantes"])
        _sessoes.pop(req.token, None)
        info["backup"] = str(info["backup"]) if info.get("backup") else None
        return info

    return _gravando(fazer)


# ------------------------------------------------------- colagem Caixa Loja
def _contas_ativas(cont) -> list[str]:
    return [c.nome for c in cont.estrutura.contas if c.ativa]


class Abrir(BaseModel):
    qual: str = "oficial"


@app.post("/api/abrir")
def abrir_planilha(req: Abrir):
    """Abre a planilha no Excel deste computador (oficial ou a do fluxo projetado). Lembrete: aberta, ela impede gravar."""
    caminho = _caminho_planilha() if req.qual == "oficial" else _arquivo_fluxo().caminho
    if not caminho.exists():
        raise HTTPException(404, f"Planilha não encontrada: {caminho}")
    os.startfile(str(caminho))
    return {"detalhe": f"Abrindo {caminho.name} no Excel. Feche antes de importar ou gravar no app."}


@app.get("/api/caixa/ultimo")
def caixa_ultimo():
    """A última linha do CONTROLE DE CAIXA que está na Hoth (sem os boletos do RET, "00025 - ..."): no CONTROLE,
    cola-se tudo o que vem abaixo dela. No mesmo dia vale a ordem da planilha, que é a ordem em que foi colado."""
    do_controle = [(i, l) for i, l in enumerate(_conteudo().lancamentos) if l["banco"] == colagem.BANCO and l.get("data")
                   and not re.match(r"^\d{3,6} - ", str(l["descricao"]))]
    if not do_controle:
        return {"ultima_data": None, "linhas": [], "ultima_colagem": None}
    _, ultima = max(do_controle, key=lambda il: (il[1]["data"], il[0]))
    quando = max((l["importado_em"] for _, l in do_controle
                  if str(l.get("origem") or "").startswith("Colagem") and l.get("importado_em")), default=None)
    return {"ultima_data": ultima["data"], "ultima_colagem": quando,
            "linhas": [{k: ultima[k] for k in ("data", "descricao", "valor", "conta")}]}


class Colado(BaseModel):
    texto: str
    desde: dt.date | None = None


@app.post("/api/caixa/interpretar")
def caixa_interpretar(req: Colado):
    if "\t" not in req.texto:
        raise HTTPException(400, "Isso não parece linhas copiadas do CONTROLE DE CAIXA. Selecione as células de DATA "
                                 "até SAÍDA no Excel, copie (Ctrl+C) e cole aqui.")
    cont = _conteudo()
    linhas = colagem.interpretar(req.texto, _contas_ativas(cont), {l["id"] for l in cont.lancamentos},
                                 [l for l in cont.lancamentos if l["banco"] == colagem.BANCO], req.desde)
    if not linhas:
        raise HTTPException(400, "Nada para ler. Copie as linhas do CONTROLE DE CAIXA (de DATA até SAÍDA) e cole aqui.")
    return {"linhas": linhas}


class LinhaCaixa(BaseModel):
    linha: int
    data: str | None
    descricao: str
    plano_original: str = ""
    conta: str = ""
    valor: float
    incluir: bool
    ja_existe: bool = False


class GravarCaixa(BaseModel):
    linhas: list[LinhaCaixa]


@app.post("/api/caixa/gravar")
def caixa_gravar(req: GravarCaixa):
    def fazer():
        cont = fonte_dados.ler_conteudo()   # leitura fresca: a planilha pode ter mudado depois da colagem
        regs = colagem.registros([l.model_dump() for l in req.linhas], _contas_ativas(cont),
                                 {l["id"] for l in cont.lancamentos})
        if not regs:
            raise ValueError("Nenhuma linha marcada para gravar.")
        datas = [r["data"] for r in regs]
        pendentes = sum(1 for r in regs if not r["conta"])
        detalhe = (f"{len(regs)} lançamentos Caixa Loja colados do CONTROLE DE CAIXA, de {min(datas):%d/%m} a "
                   f"{max(datas):%d/%m/%Y}: {len(regs) - pendentes} com conta, {pendentes} pendentes")
        info = _planilha().gravar_lancamentos(regs, acao="Colagem Caixa Loja", detalhe=detalhe,
                                              arquivo="CONTROLE DE CAIXA (colado)")
        return {"gravados": info["gravados"], "duplicados_ignorados": info["duplicados_ignorados"],
                "detalhe": detalhe, "backup": str(info["backup"]) if info.get("backup") else None}

    return _gravando(fazer)


# ------------------------------------------------------------ contas a pagar
_cp_cache = {"chave": None, "valor": None}
_comp_cache = {"quando": 0.0, "lidos": None, "lista": [], "versao": ""}
_cp_sessoes: dict[str, dict] = {}


def _arquivo_titulos() -> ArquivoTitulos:
    return ArquivoTitulos.da_config(config.carregar())


def _comprovantes_lidos() -> dict:
    """PDFs já lidos (cache em disco, `Dados\comprovantes_lidos.json`): abrir o app não relê os comprovantes."""
    if _comp_cache["lidos"] is None:
        from ..comprovantes import carregar_cache
        _comp_cache["lidos"] = carregar_cache(DADOS / "comprovantes_lidos.json")
    return _comp_cache["lidos"]


def _comprovantes() -> list:
    """Comprovantes do Santander. A pasta é olhada no máximo a cada 5 minutos e só os PDFs novos são lidos."""
    if time.time() - _comp_cache["quando"] > 300:
        lidos = _comprovantes_lidos()
        antes = len(lidos)
        try:
            _comp_cache["lista"], _ = ler_pasta(config.carregar()["pasta_comprovantes"], lidos)
        except OSError:
            _comp_cache["lista"] = []   # pasta da rede indisponível: segue sem comprovantes
        if len(lidos) != antes:
            from ..comprovantes import salvar_cache
            try:
                salvar_cache(lidos, DADOS / "comprovantes_lidos.json")
            except OSError:
                pass
        _comp_cache["quando"] = time.time()
        _comp_cache["versao"] = hashlib.md5(repr([(c.arquivo, c.data, c.valor, c.favorecido) for c in _comp_cache["lista"]])
                                            .encode()).hexdigest()
    return _comp_cache["lista"]


_conf_cache: dict = {"obj": None}
_cartao_cache: dict = {"itens": [], "faturas": [], "quando": 0.0, "lendo": False, "versao": 0}


def _conferencia():
    """Extratos importados só para conferência do contas a pagar (não viram lançamentos)."""
    from ..conferencia import Conferencia
    if _conf_cache["obj"] is None:
        _conf_cache["obj"] = Conferencia(DADOS / "conferencia_extratos.json")
    return _conf_cache["obj"]


def _itens_cartao(atualizar: bool = False) -> list:
    """Compras das faturas do cartão da pasta de faturas (abertas ou não), lidas em segundo plano a cada 10 minutos,
    só pelas telas do contas a pagar. Só faturas com vencimento a partir de 60 dias atrás."""
    if atualizar and not _cartao_cache["lendo"] and time.time() - _cartao_cache["quando"] > 600:
        _cartao_cache["lendo"], _cartao_cache["quando"] = True, time.time()

        def ler():
            try:
                itens, faturas, vistos = [], [], set()
                limite = dt.date.today() - dt.timedelta(days=60)
                for pasta in _pastas_fatura():
                    for p in listar_pdfs(pasta):
                        if dt.date.fromtimestamp(p.stat().st_mtime) < limite - dt.timedelta(days=60):
                            continue      # PDF antigo: nem abre
                        try:
                            f = _ler_fatura(p)
                        except (SenhaFatura, ValueError, OSError):
                            continue
                        k = (f["vencimento"], round(f["total"], 2))
                        if f["vencimento"] < limite or k in vistos:
                            continue
                        vistos.add(k)
                        faturas.append({"vencimento": f["vencimento"], "total": f["total"], "arquivo": p.name, "itens": len(f["itens"])})
                        itens += [{**x, "vencimento": f["vencimento"]} for x in f["itens"] if x["descricao"] != "SALDO DA FATURA ANTERIOR"]
                _cartao_cache.update(itens=itens, faturas=faturas, versao=_cartao_cache["versao"] + 1)
            except OSError:
                pass
            finally:
                _cartao_cache["lendo"] = False
        threading.Thread(target=ler, daemon=True).start()
    return _cartao_cache["itens"]


def _contas_pagar(ler_xml: bool = False):
    """(carteira, resultado da conciliação, favorecidos, lançamentos), com cache. `ler_xml` (telas do contas a pagar):
    atualiza as faturas do cartão em segundo plano. Os lançamentos incluem os extratos de conferência (`conferencia`)."""
    cont = _conteudo()
    arq = _arquivo_titulos()
    comps = _comprovantes()
    itens_cartao = _itens_cartao(ler_xml)
    conf = _conferencia()
    k = (_cache["chave"], str(arq.caminho), arq.assinatura(), _comp_cache["versao"], dt.date.today(),
         _cartao_cache["versao"], conf.versao)
    if _cp_cache["chave"] != k:
        carteira = arq.ler()
        ids = {l["id"] for l in cont.lancamentos}
        lanc = cont.lancamentos + conf.lancamentos(ids, dt.date.today())
        favorecidos = titulos_identificados(lanc, comps)
        resultado = conciliar(carteira.titulos, lanc, favorecidos, carteira, itens_cartao=itens_cartao)
        de_conf = {l["id"] for l in lanc if l.get("conferencia")}
        for r in resultado.values():
            if r.get("id_lancamento") in de_conf:
                r["prova"] = (r.get("prova") or "") + " · extrato de conferência (ainda não importado nos lançamentos)"
        _cp_cache["chave"], _cp_cache["valor"] = k, (carteira, resultado, favorecidos, lanc)
    return _cp_cache["valor"]


@app.post("/api/cp/conferencia")
async def cp_conferencia(arquivo: UploadFile = File(...)):
    """Extrato só para conferir pagamentos (Santander .xlsx, Cora .ofx, lotérica do RET .xls): entra na conciliação do
    contas a pagar sem gravar lançamentos. Quando o mesmo extrato for importado de verdade, a cópia deixa de contar."""
    from ..leitores import ler_extrato
    dados = await arquivo.read()
    pasta = DADOS / "Conferencia"
    pasta.mkdir(parents=True, exist_ok=True)
    nome = Path(arquivo.filename or "extrato").name
    destino = pasta / f"{dt.datetime.now():%Y-%m-%d %H%M%S} {nome}"
    destino.write_bytes(dados)
    try:
        lido = ler_extrato(destino)
    except (ValueError, KeyError, IndexError) as e:
        raise HTTPException(400, f"Não consegui ler {nome}: {e}")
    _, antes, *_ = _contas_pagar()
    pagos_antes = {i for i, r in antes.items() if r.get("situacao") in PAGOS}
    r = _conferencia().adicionar(lido["lancamentos"], nome, lido["banco"])
    _, depois, *_ = _contas_pagar()
    novos_pagos = [i for i, x in depois.items() if x.get("situacao") in PAGOS and i not in pagos_antes]
    datas = [l["data"] for l in lido["lancamentos"]]
    periodo = f"{min(datas):%d/%m} a {max(datas):%d/%m}" if datas else "sem movimentos"
    return {"detalhe": f"{lido['banco']} ({periodo}): {r['lidos']} movimentos para conferência · {len(novos_pagos)} título(s) "
                       f"encontrado(s) pagos. Nada foi gravado nos lançamentos.", "novos_pagos": len(novos_pagos)}


@app.post("/api/cp/conferencia/limpar")
def cp_conferencia_limpar():
    _conferencia().limpar()
    return {"detalhe": "Extratos de conferência removidos."}


def _resumo_cp_hoje() -> dict:
    from .. import cp_hoje
    carteira, resultado, *_ = _contas_pagar(ler_xml=True)
    ult = next((a for a in reversed(carteira.auditoria) if a["acao"] == "Importação RET"), None)
    return cp_hoje.montar(carteira.titulos, resultado, hoje=dt.date.today(), ultima_importacao=ult["quando"] if ult else None,
                          malotes_envio={m["id"]: m["envio"] for m in carteira.malotes})


@app.get("/api/cp/hoje")
def cp_hoje_ler():
    """O dia do contas a pagar: vence hoje, vencidos, próximos 7 dias, conferidos desde ontem e alertas."""
    r = _resumo_cp_hoje()
    return {**r,
            "conferencia": _conferencia().importacoes()[:5],
            "cartao": {"faturas": _cartao_cache["faturas"], "lendo": _cartao_cache["lendo"]}}


def _titulo_json(t, r, lanc_por_id):
    cands = [{"id": c, "data": lanc_por_id[c]["data"], "banco": lanc_por_id[c]["banco"],
              "descricao": lanc_por_id[c]["descricao"]} for c in r.get("candidatos", []) if c in lanc_por_id]
    return {k: t.get(k) for k in ("id", "codigo", "fornecedor", "documento", "parcela", "duplicata", "compra",
                                  "vencimento", "valor", "banco_ret", "conta", "no_ret", "marca", "observacao",
                                  "historico")} | {
        "situacao": r.get("situacao", ""), "situacao_texto": SITUACOES.get(r.get("situacao", ""), ""),
        "prova": r.get("prova", ""), "data_pagamento": r.get("data_pagamento"), "valor_pago": r.get("valor_pago"),
        "banco_pagamento": r.get("banco_pagamento", ""), "descricao_pagamento": r.get("descricao_pagamento", ""),
        "id_lancamento": r.get("id_lancamento", ""), "malote": r.get("malote", ""), "candidatos": cands}


def _termos_busca(busca: str) -> list[str]:
    """Termos da busca; valores em qualquer formato (1.234,56 · 1234,56 · 1234.56) viram 1234.56."""
    saida = []
    for x in chave(busca).split():
        if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d{1,2})?|\d+,\d{1,2}", x):
            x = x.replace(".", "").replace(",", ".")
        saida.append(x)
    return saida


def _texto_busca(t: dict, r: dict) -> str:
    """Tudo que a busca do contas a pagar enxerga num título: fornecedor, código, documento, valor, vencimento
    (dd/mm/aaaa) e o pagamento encontrado (banco e descrição)."""
    venc = t["vencimento"].strftime("%d/%m/%Y") if isinstance(t.get("vencimento"), dt.date) else ""
    return chave(f"{t['fornecedor']} {t.get('codigo', '')} {t['documento']} {float(t['valor'] or 0):.2f} {venc} "
                 f"{r.get('banco_pagamento', '')} {r.get('descricao_pagamento', '')} {r.get('prova', '')}")


@app.get("/api/cp/titulos")
def cp_titulos(situacao: str = "", busca: str = "", ate: dt.date | None = None):
    carteira, resultado, _, lanc = _contas_pagar(ler_xml=True)
    lanc_por_id = {l["id"]: l for l in lanc}
    termos = chave(busca).split()
    resumo = {}
    for t in carteira.titulos:
        s = resultado.get(t["id"], {}).get("situacao", "")
        r = resumo.setdefault(s, {"situacao": s, "texto": SITUACOES.get(s, s), "quantidade": 0, "valor": 0.0})
        r["quantidade"] += 1
        r["valor"] = round(r["valor"] + float(t["valor"] or 0), 2)
    sel = [t for t in carteira.titulos
           if (termos or not situacao or resultado.get(t["id"], {}).get("situacao") in situacao.split(","))
           and (ate is None or (isinstance(t["vencimento"], dt.date) and t["vencimento"] <= ate))
           and all(x in _texto_busca(t, resultado.get(t["id"], {})) for x in _termos_busca(busca))]
    sel.sort(key=lambda t: (t["vencimento"] if isinstance(t["vencimento"], dt.date) else dt.date.max, t["fornecedor"]))
    arq = _arquivo_titulos()
    return {"arquivo": str(arq.caminho), "existe": arq.caminho.exists(), "resumo": list(resumo.values()),
            "total": len(sel), "soma": round(sum(float(t["valor"] or 0) for t in sel), 2),
            "itens": [_titulo_json(t, resultado.get(t["id"], {}), lanc_por_id) for t in sel[:1000]],
            "ultima_importacao": next((a for a in reversed(carteira.auditoria) if a["acao"] == "Importação RET"), None)}


@app.post("/api/cp/previa")
async def cp_previa(arquivo: UploadFile = File(...)):
    dados = await arquivo.read()
    if Path(arquivo.filename or "").suffix.lower() != ".xls":
        raise HTTPException(400, "Envie o relatório do RET de contas em aberto ou de contas pagas (.xls)")
    h = hashlib.sha256(dados).hexdigest()
    pasta = DADOS / "Contas a Pagar" / f"{dt.date.today():%Y-%m}"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{Path(arquivo.filename).stem} [{h[:8]}].xls"
    if not destino.exists():
        destino.write_bytes(dados)
    from ..leitores import _linhas_xls
    if eh_ret_pagas(_linhas_xls(destino)):
        try:
            lido = ler_ret_pagas(destino)
        except ValueError as e:
            raise HTTPException(400, str(e))
        cmp = comparar_importacao_pagas(_contas_pagar()[0], lido)
        token = secrets.token_urlsafe(12)
        _cp_sessoes[token] = {"arquivo": str(destino), "sha256": h, "tipo": "pagas"}
        return {"tipo": "pagas", "token": token, "arquivo": arquivo.filename, "lidos": cmp["lidos"], "total": cmp["total"],
                "de": cmp["de"], "ate": cmp["ate"], "novos": len(cmp["novos"]), "conhecidos": cmp["conhecidos"],
                "ja_registrados": cmp["ja_registrados"], "valor_novos": round(sum(t["pago_ret"] for t in cmp["novos"]), 2),
                "mudaram": [], "sairam": []}
    try:
        lido = ler_ret_abertos(destino)
    except ValueError as e:
        raise HTTPException(400, str(e))
    carteira, *_ = _contas_pagar()
    cmp = comparar_importacao(carteira, lido)
    token = secrets.token_urlsafe(12)
    _cp_sessoes[token] = {"arquivo": str(destino), "sha256": h, "tipo": "abertos"}
    resumo = lambda lista: [{k: t.get(k) for k in ("fornecedor", "documento", "vencimento", "valor",
                                                   "valor_antes", "vencimento_antes")} for t in lista[:300]]
    return {"tipo": "abertos", "token": token, "arquivo": arquivo.filename, "lidos": cmp["lidos"], "total": cmp["total"],
            "de": cmp["de"], "ate": cmp["ate"], "novos": len(cmp["novos"]), "mudaram": resumo(cmp["mudaram"]),
            "sairam": resumo(cmp["sairam"]), "valor_novos": round(sum(t["valor"] for t in cmp["novos"]), 2)}


class Token(BaseModel):
    token: str


def _gravar_carteira(carteira, acao, detalhe):
    """Concilia de novo, copia a situação para os títulos (para o Power BI) e grava o arquivo."""
    cont = _conteudo()
    favorecidos = titulos_identificados(cont.lancamentos, _comprovantes())
    resultado = conciliar(carteira.titulos, cont.lancamentos, favorecidos, carteira)
    aplicar_resultado(carteira.titulos, resultado)
    backup = _arquivo_titulos().gravar(carteira, acao, detalhe)
    _cp_cache["chave"] = None
    _fluxo_status["aviso"] = _atualizar_planilha_fluxo(carteira, resultado)
    return backup


# ----------------------------------------------------------------- fluxo de caixa
_fluxo_status = {"aviso": ""}


def _arquivo_fluxo() -> PlanilhaEmUso:
    cfg = config.carregar()
    caminho = cfg.get("arquivo_fluxo") or str(Path(cfg["planilha"]).with_name(NOME_FLUXO))
    bkp = cfg.get("pasta_bkp_fluxo") or str(Path(cfg["pasta_bkp"]) / "Fluxo de Caixa")
    return PlanilhaEmUso(caminho, bkp, cfg.get("manter_backups", 60))


def _loja() -> dict:
    """Cadastro de categorias da versão da loja: no pacote vai junto do executável; no código, fica na pasta acima."""
    cfg = config.carregar()
    if cfg.get("cadastro_loja"):
        return cadastro_loja(cfg["cadastro_loja"])
    no_pacote = RAIZ / "cadastro_loja.sqlite3"
    return cadastro_loja(no_pacote if no_pacote.exists() else RAIZ.parent / "Dados" / "classificacoes.sqlite3")


def _categorias_efetivas(carteira) -> tuple[dict, dict]:
    """({código: categoria} usado no fluxo, {código: origem}). Sem escolha sua, vale a da versão da loja."""
    proprias = carteira.categoria_por_codigo()
    validas = {chave(n): n for n in carteira.nomes_categorias()}
    efetivas, origem = {}, {}
    for cod, cat in _loja().items():
        if chave(cat) in validas:
            efetivas[cod], origem[cod] = validas[chave(cat)], "exemplo"
    for cod, cat in proprias.items():
        efetivas[cod], origem[cod] = cat, "voce"
    return efetivas, origem


def _movimentos(carteira, resultado):
    efetivas, _ = _categorias_efetivas(carteira)
    envio = {m["id"]: m["envio"] for m in carteira.malotes}
    return movimentos(carteira.titulos, resultado, efetivas, envio)


def _periodo_planilha(movs) -> tuple[dt.date, dt.date]:
    hoje = dt.date.today()
    de = (hoje.replace(day=1) - dt.timedelta(days=1)).replace(day=1)          # início do mês anterior
    fim_mes_seguinte = (hoje.replace(day=28) + dt.timedelta(days=40)).replace(day=1) - dt.timedelta(days=1)
    futuros = [m["data"] for m in movs if m["data"] >= hoje]
    ate = min(max(futuros + [fim_mes_seguinte]), hoje + dt.timedelta(days=400))
    return de, ate


def _atualizar_planilha_fluxo(carteira, resultado) -> str:
    """Refaz a planilha do fluxo. Não impede a gravação do contas a pagar: se falhar, devolve o aviso."""
    try:
        movs = _movimentos(carteira, resultado)
        de, ate = _periodo_planilha(movs)
        calc = calcular(movs, carteira.entradas, de, ate, carteira.nomes_categorias())
        sem_cat = sum(1 for m in movs if m["categoria"] == SEM_CATEGORIA)
        conferencia = [
            ("Títulos no fluxo", len(movs), True),
            ("Títulos sem categoria (classifique no app)", sem_cat, sem_cat == 0),
            ("Saídas no período", calc["totais"]["saidas"], True),
            ("Entradas no período", calc["totais"]["entradas"], True),
        ]
        arq = _arquivo_fluxo()
        tmp = arq.caminho.with_name(f"~hoth_gravando_{arq.caminho.name}")
        gerar_planilha(tmp, calculo=calc, movs=movs, entradas=carteira.entradas, empresa=_conteudo().estrutura.empresa,
                       gerado_em=dt.datetime.now(), conferencia=conferencia)
        try:
            if arq.caminho.exists():
                arq.verificar_livre()
                arq.backup("atualizacao")
            _substituir(tmp, arq.caminho)
        finally:
            tmp.unlink(missing_ok=True)
        arq._limpar_backups()
        return ""
    except PlanilhaOcupada:
        return "A planilha do fluxo está aberta no Excel e não foi atualizada. Feche-a e clique em Atualizar planilha."
    except OSError as e:
        return f"Não consegui atualizar a planilha do fluxo: {e}"


def _pagos_por_outro_meio(carteira, cont) -> set:
    """Títulos que a conciliação já achou pagos com lançamento de banco ou comprovante (não entram no malote)."""
    res = conciliar(carteira.titulos, cont.lancamentos, titulos_identificados(cont.lancamentos, _comprovantes()), carteira)
    return {i for i, r in res.items() if r.get("id_lancamento")}


def _malote_depois_da_importacao(carteira, cont) -> str:
    """Toda importação do RET junta os registros duplicados pelo texto cortado e procura de novo os boletos das linhas
    de malote sem título."""
    juntados = migrar_gemeos(carteira)
    ligados = ligar_automatico(carteira, _pagos_por_outro_meio(carteira, cont))
    voltaram = sum(1 for t in carteira.titulos if isinstance(t.get("baixa_ret"), dt.date) and t["id"] in titulos_em_malote(carteira))
    texto = f" · malote: {len(ligados)} boleto(s) ligado(s) sozinho(s)" if ligados else ""
    texto += f" · {juntados} boleto(s) duplicado(s) pelo texto do RET juntado(s)" if juntados else ""
    return texto + (f" · {voltaram} título(s) de malote com baixa no RET" if voltaram else "")


@app.post("/api/cp/malote/procurar")
def cp_malote_procurar():
    """Procura agora os boletos das linhas de malote sem título (o mesmo que a importação do RET faz)."""
    def fazer():
        cont = _conteudo()
        carteira = _arquivo_titulos().ler()
        juntados = migrar_gemeos(carteira)
        ligados = ligar_automatico(carteira, _pagos_por_outro_meio(carteira, cont))
        if juntados and not ligados:
            detalhe = f"{juntados} boleto(s) duplicado(s) pelo texto do RET juntado(s); o malote passou para o registro atual."
            _gravar_carteira(carteira, "Malote", detalhe)
            return {"detalhe": detalhe, "ligados": 0}
        if not ligados:
            return {"detalhe": "Nenhuma linha com uma única opção de boleto. As que têm várias opções continuam com sugestões.",
                    "ligados": 0}
        detalhe = f"{len(ligados)} linha(s) de malote ligada(s) sozinha(s): " + ", ".join(f"{m} #{o}" for m, o, _ in ligados)
        _gravar_carteira(carteira, "Malote", detalhe)
        return {"detalhe": detalhe, "ligados": len(ligados)}
    return _gravando(fazer)


@app.post("/api/cp/importar")
def cp_importar(req: Token):
    s = _cp_sessoes.get(req.token)
    if not s:
        raise HTTPException(404, "Prévia expirada. Envie o relatório de novo.")

    def fazer():
        if hashlib.sha256(Path(s["arquivo"]).read_bytes()).hexdigest() != s["sha256"]:
            raise ValueError("O relatório mudou depois da prévia. Envie de novo.")
        cont = _conteudo()
        carteira = _arquivo_titulos().ler()
        clf = Classificador(cont.lancamentos, None, fonte_dados.regras_fixas())
        classificar = lambda t: clf.classificar({"banco": "Caixa Loja", "descricao": t["fornecedor"],
                                                 "valor": -t["valor"]}).conta
        if s.get("tipo") == "pagas":
            cmp = aplicar_importacao_pagas(carteira, ler_ret_pagas(s["arquivo"]), classificar)
            detalhe = (f"{cmp['lidos']} contas pagas no RET (baixas de {cmp['de']:%d/%m/%Y} a {cmp['ate']:%d/%m/%Y}): "
                       f"{len(cmp['novos'])} boletos novos, {cmp['conhecidos']} já conhecidos, "
                       f"{cmp['ja_registrados']} já registrados") + _malote_depois_da_importacao(carteira, cont)
            backup = _gravar_carteira(carteira, "Importação RET pagas", detalhe)
            _cp_sessoes.pop(req.token, None)
            return {"detalhe": detalhe, "backup": str(backup) if backup else None}
        cmp = aplicar_importacao(carteira, ler_ret_abertos(s["arquivo"]), classificar)
        detalhe = (f"{cmp['lidos']} títulos em aberto (vencimentos {cmp['de']:%d/%m/%Y} a {cmp['ate']:%d/%m/%Y}): "
                   f"{len(cmp['novos'])} novos, {len(cmp['mudaram'])} alterados, {len(cmp['sairam'])} saíram do RET"
                   ) + _malote_depois_da_importacao(carteira, cont)
        backup = _gravar_carteira(carteira, "Importação RET", detalhe)
        _cp_sessoes.pop(req.token, None)
        return {"detalhe": detalhe, "backup": str(backup) if backup else None}

    return _gravando(fazer)


class Marcar(BaseModel):
    ids: list[str]
    marca: str
    observacao: str = ""
    lancamento: str = ""


@app.post("/api/cp/marcar")
def cp_marcar(req: Marcar):
    if req.marca not in MARCAS:
        raise HTTPException(400, f"Marcação inválida: {req.marca}")

    def fazer():
        _, resultado, *_ = _contas_pagar()       # pagamento proposto hoje (para "confirmar")
        carteira = _arquivo_titulos().ler()      # leitura fresca para gravar
        por_id = carteira.por_id()
        alvo = [por_id[i] for i in req.ids if i in por_id]
        for t in alvo:
            t["marca"] = req.marca
            if req.marca == "confirmado":
                t["lancamento_confirmado"] = req.lancamento or resultado.get(t["id"], {}).get("id_lancamento", "")
                if not t["lancamento_confirmado"]:
                    raise ValueError(f"{t['fornecedor']}: não há pagamento para confirmar.")
            else:
                t["lancamento_confirmado"] = ""
            if req.observacao:
                t["observacao"] = req.observacao
        texto = MARCAS[req.marca] or "Marcação removida"
        _gravar_carteira(carteira, "Marcação", f"{len(alvo)} títulos: {texto}")
        return {"alterados": len(alvo)}

    return _gravando(fazer)


class ValorMalote(BaseModel):
    valor: float
    envio: dt.date
    escolhidos: list[str] = []
    malote: str = ""   # malote em edição: os títulos dele não contam como "em outro malote"


@app.post("/api/cp/malote/candidatos")
def cp_malote_candidatos(req: ValorMalote):
    carteira, resultado, *_ = _contas_pagar()
    em_outro = {t: m for t, m in titulos_em_malote(carteira).items() if m != req.malote}
    return candidatos_malote(req.valor, req.envio, carteira.titulos, resultado, set(req.escolhidos), em_outro)


class LinhaMalote(BaseModel):
    valor: float
    titulo: str = ""
    observacao: str = ""


class NovoMalote(BaseModel):
    envio: dt.date
    total_fita: float | None = None
    observacao: str = ""
    valores: list[LinhaMalote]


@app.post("/api/cp/malote")
def cp_malote_salvar(req: NovoMalote):
    if not req.valores:
        raise HTTPException(400, "Digite pelo menos um valor da fita.")

    def fazer():
        carteira = _arquivo_titulos().ler()
        if not carteira.titulos:
            raise ValueError("Importe o relatório de contas em aberto do RET antes de registrar malotes.")
        conferir_titulos_do_malote(carteira, [v.titulo for v in req.valores])
        ids = [v.titulo for v in req.valores if v.titulo]
        mid = novo_id_malote(carteira, req.envio)
        carteira.malotes.append({"id": mid, "envio": req.envio, "total_fita": req.total_fita,
                                 "observacao": req.observacao, "criado_em": dt.datetime.now().replace(microsecond=0)})
        for i, v in enumerate(req.valores, start=1):
            carteira.malote_valores.append({"malote": mid, "ordem": i, "valor": round(v.valor, 2), "titulo": v.titulo,
                                            "observacao": v.observacao})
        soma = round(sum(v.valor for v in req.valores), 2)
        detalhe = (f"Malote {mid} de {req.envio:%d/%m/%Y}: {len(req.valores)} valores, R$ {soma:.2f}, "
                   f"{len(ids)} com título")
        _gravar_carteira(carteira, "Malote", detalhe)
        return {"id": mid, "detalhe": detalhe}

    return _gravando(fazer)


class EdicaoMalote(NovoMalote):
    id: str
    conferido: bool = False


@app.post("/api/cp/malote/editar")
def cp_malote_editar(req: EdicaoMalote):
    if not req.conferido:
        raise HTTPException(400, "Confirme que conferiu as alterações do malote.")

    def fazer():
        carteira = _arquivo_titulos().ler()
        envio_antes = next((m["envio"] for m in carteira.malotes if m["id"] == req.id), None)
        qtd_antes = sum(1 for v in carteira.malote_valores if v["malote"] == req.id)
        novo = editar_malote(carteira, req.id, req.envio, req.total_fita, req.observacao,
                             [v.model_dump() for v in req.valores])
        soma = round(sum(v.valor for v in req.valores), 2)
        data_antes = f"{envio_antes:%d/%m/%Y}" if isinstance(envio_antes, dt.date) else "?"
        detalhe = (f"Malote {req.id} editado: envio {data_antes} -> {req.envio:%d/%m/%Y}, "
                   f"{qtd_antes} -> {len(req.valores)} valores, R$ {soma:.2f}" + (f", agora {novo}" if novo != req.id else ""))
        _gravar_carteira(carteira, "Malote editado", detalhe)
        return {"id": novo, "detalhe": detalhe}

    return _gravando(fazer)


class LigacaoMalote(BaseModel):
    malote: str
    ordem: int
    titulo: str
    conferido: bool = False


@app.post("/api/cp/malote/ligar")
def cp_malote_ligar(req: LigacaoMalote):
    if not req.conferido:
        raise HTTPException(400, "Confirme que conferiu o boleto antes de ligar.")

    def fazer():
        carteira = _arquivo_titulos().ler()
        t = ligar_linha_malote(carteira, req.malote, req.ordem, req.titulo)
        detalhe = f"Malote {req.malote}: linha {req.ordem} ligada a {t['fornecedor']} (doc. {t['documento']})"
        _gravar_carteira(carteira, "Malote ligado", detalhe)
        return {"detalhe": detalhe}

    return _gravando(fazer)


class ExclusaoMalote(BaseModel):
    id: str
    conferido: bool = False


@app.post("/api/cp/malote/excluir")
def cp_malote_excluir(req: ExclusaoMalote):
    if not req.conferido:
        raise HTTPException(400, "Confirme que quer excluir o malote.")

    def fazer():
        carteira = _arquivo_titulos().ler()
        qtd = sum(1 for v in carteira.malote_valores if v["malote"] == req.id)
        malote = excluir_malote(carteira, req.id)
        detalhe = f"Malote {req.id} de {malote['envio']:%d/%m/%Y} excluído: {qtd} valores"
        _gravar_carteira(carteira, "Malote excluído", detalhe)
        return {"detalhe": detalhe}

    return _gravando(fazer)


@app.get("/api/cp/malotes")
def cp_malotes():
    carteira, resultado, *_ = _contas_pagar()
    nomes = carteira.por_id()
    sugestoes = sugestoes_malote(carteira)
    saida = []
    for m in sorted(carteira.malotes, key=lambda m: m["envio"], reverse=True):
        valores = []
        for v in sorted((v for v in carteira.malote_valores if v["malote"] == m["id"]), key=lambda v: v["ordem"]):
            t = nomes.get(v.get("titulo"))
            r = resultado.get(v.get("titulo"), {})
            valores.append({"valor": v["valor"], "titulo": v.get("titulo") or "", "observacao": v.get("observacao", ""),
                            "fornecedor": t["fornecedor"] if t else "", "vencimento": t["vencimento"] if t else None,
                            "documento": t["documento"] if t else "", "parcela": t["parcela"] if t else "",
                            "situacao": r.get("situacao", ""), "situacao_texto": SITUACOES.get(r.get("situacao", ""), ""),
                            "voltou": r.get("situacao") in PAGOS, "data_pagamento": r.get("data_pagamento"),
                            "ordem": v["ordem"],
                            "sugestoes": [{k: s.get(k) for k in ("id", "fornecedor", "documento", "vencimento", "baixa_ret")}
                                          for s in sugestoes.get((m["id"], v["ordem"]), [])]})
        pend = [v for v in valores if not v["voltou"]]
        saida.append({**m, "valores": valores, "quantidade": len(valores),
                      "para_ligar": sum(1 for v in valores if v["sugestoes"]),
                      "soma": round(sum(v["valor"] for v in valores), 2), "pendentes": len(pend),
                      "valor_pendente": round(sum(v["valor"] for v in pend), 2),
                      "dias": (dt.date.today() - m["envio"]).days if isinstance(m["envio"], dt.date) else None})
    return saida


@app.get("/api/resultados")
def resultados():
    """Faturamento, CMV, EBITDA e demais linhas da DRE, mês a mês, para o Painel e o Dashboard."""
    try:
        return calcular_resultados(_conteudo())
    except ValueError as e:
        raise HTTPException(400, str(e))


def _assinatura_ajustes(ajustes) -> str:
    """Muda quando alguém mexe na aba Ajustes DRE: a tela não grava por cima de uma alteração que não viu."""
    linhas = sorted(json.dumps([a["ano"], a["mes"], a["conta"], a["tipo"], round(float(a["valor"] or 0), 2), a.get("motivo") or ""],
                               ensure_ascii=False) for a in ajustes)
    return hashlib.sha256("\n".join(linhas).encode()).hexdigest()[:16]


@app.get("/api/ajustes")
def ajustes_ler():
    cont = _conteudo()
    est = cont.estrutura
    grupos = {g.codigo: g for g in est.grupos}
    contas = [{"nome": c.nome, "codigo": c.codigo, "grupo": c.grupo_na_dre, "grupo_nome": grupos[c.grupo_na_dre].nome,
               "saida": grupos[c.grupo_na_dre].natureza != "Entrada", "manual": c.dre_manual}
              for c in sorted(est.contas, key=lambda c: c.codigo) if c.entra_dre and c.ativa and c.grupo_na_dre in grupos]
    return {"ano": est.ano, "meses_fechados": cont.meses_fechados, "contas": contas,
            "ajustes": [{k: a[k] for k in ("ano", "mes", "conta", "tipo", "valor", "motivo")} for a in cont.ajustes],
            "bases": bases_dre(cont), "assinatura": _assinatura_ajustes(cont.ajustes)}


class Ajuste(BaseModel):
    ano: int
    mes: int
    conta: str
    tipo: str
    valor: float
    motivo: str = ""


class GravarAjustes(BaseModel):
    ajustes: list[Ajuste]
    assinatura: str
    resumo: str = ""


@app.post("/api/ajustes")
def ajustes_gravar(req: GravarAjustes):
    def fazer():
        cont = _conteudo()
        if _assinatura_ajustes(cont.ajustes) != req.assinatura:
            raise ValueError("A aba Ajustes DRE mudou na planilha depois que a tela abriu. Atualize a tela e refaça.")
        validas = {chave(c.nome): c.nome for c in cont.estrutura.contas}
        lista = []
        for a in req.ajustes:
            if chave(a.conta) not in validas:
                raise ValueError(f"Conta não existe: {a.conta}")
            if a.tipo not in ("SOMA", "SUBSTITUI") or not 1 <= a.mes <= 12:
                raise ValueError(f"Ajuste inválido: {a.conta} mês {a.mes} tipo {a.tipo}")
            lista.append({"ano": a.ano, "mes": a.mes, "conta": validas[chave(a.conta)], "tipo": a.tipo,
                          "valor": round(a.valor, 2), "motivo": a.motivo.strip()})
        lista.sort(key=lambda a: (a["ano"], a["conta"], a["mes"]))
        bkp = _planilha().gravar_ajustes(lista, detalhe=req.resumo or f"{len(lista)} ajustes")
        return {"detalhe": f"Ajustes gravados: {req.resumo or len(lista)}", "backup": str(bkp)}

    return _gravando(fazer)


def _contas_dre(est) -> list[dict]:
    grupos = {g.codigo: g for g in est.grupos}
    return [{"nome": c.nome, "codigo": c.codigo, "grupo": c.grupo_na_dre, "grupo_nome": grupos[c.grupo_na_dre].nome,
             "saida": grupos[c.grupo_na_dre].natureza != "Entrada", "manual": c.dre_manual}
            for c in sorted(est.contas, key=lambda c: c.codigo) if c.entra_dre and c.ativa and c.grupo_na_dre in grupos]


def _assinatura_orcamento(linhas) -> str:
    texto = "\n".join(sorted(f'{o["ano"]}|{o["mes"]}|{o["conta"]}|{round(float(o["valor"] or 0), 2)}' for o in linhas))
    return hashlib.sha256(texto.encode()).hexdigest()[:16]


@app.get("/api/orcamento")
def orcamento_ler():
    """Previsto (aba Orçamento) e realizado da DRE por conta e mês. Separado dos Ajustes DRE de propósito."""
    cont = _conteudo()
    est = cont.estrutura
    return {"ano": est.ano, "meses_fechados": cont.meses_fechados, "contas": _contas_dre(est),
            "orcamento": [{"ano": o["ano"], "mes": o["mes"], "conta": o["conta"], "valor": float(o["valor"] or 0)}
                          for o in cont.orcamento if o["ano"] == est.ano and o["conta"]],
            "realizado": realizado_por_conta(cont), "assinatura": _assinatura_orcamento(cont.orcamento)}


class LinhaOrcamento(BaseModel):
    ano: int
    mes: int
    conta: str
    valor: float


class GravarOrcamento(BaseModel):
    linhas: list[LinhaOrcamento]
    assinatura: str
    resumo: str = ""


@app.post("/api/orcamento")
def orcamento_gravar(req: GravarOrcamento):
    def fazer():
        cont = _conteudo()
        if _assinatura_orcamento(cont.orcamento) != req.assinatura:
            raise ValueError("A aba Orçamento mudou na planilha depois que a tela abriu. Atualize a tela e refaça.")
        validas = {chave(c.nome): c.nome for c in cont.estrutura.contas}
        vistos, lista = set(), []
        # linhas de outros anos ficam como estão
        lista += [{"ano": o["ano"], "mes": o["mes"], "conta": o["conta"], "valor": o["valor"]}
                  for o in cont.orcamento if o["ano"] != cont.estrutura.ano]
        for o in req.linhas:
            if chave(o.conta) not in validas:
                raise ValueError(f"Conta não existe: {o.conta}")
            if not 1 <= o.mes <= 12 or o.ano != cont.estrutura.ano:
                raise ValueError(f"Linha inválida: {o.conta} mês {o.mes}/{o.ano}")
            k = (chave(o.conta), o.mes)
            if k in vistos:
                raise ValueError(f"Conta repetida no mesmo mês: {o.conta} mês {o.mes}")
            vistos.add(k)
            lista.append({"ano": o.ano, "mes": o.mes, "conta": validas[chave(o.conta)], "valor": o.valor})  # sem arredondar: preserva o que não foi editado
        lista.sort(key=lambda o: (o["ano"], o["conta"], o["mes"]))
        bkp = _planilha().gravar_orcamento(lista, detalhe=req.resumo or f"{len(lista)} linhas")
        return {"detalhe": f"Orçamento gravado: {req.resumo or len(lista)}", "backup": str(bkp)}

    return _gravando(fazer)


@app.get("/api/dfc")
def dfc_ler():
    """Fluxo de caixa realizado (DFC) por grupo e conta, mês a mês, com saldos por banco."""
    cont = _conteudo()
    return {**calcular_dfc(cont), "meses_fechados": cont.meses_fechados}


# ---------------------------------------------------------------- DRE Gerencial
def _meses(texto: str) -> list[int]:
    try:
        meses = sorted({int(x) for x in texto.split(",") if x.strip()})
    except ValueError:
        raise HTTPException(400, "Meses inválidos.")
    if not meses or not all(1 <= m <= 12 for m in meses):
        raise HTTPException(400, "Meses inválidos.")
    return meses


@app.get("/api/despesas")
def despesas_ler(de: int = 1, ate: int = 0):
    """Contas e Despesas: pagamentos do período por categoria, maiores lançamentos/contas/fornecedores e contas a pagar."""
    cont = _conteudo()
    ate = ate or max(1, min(12, cont.meses_fechados))
    if not 1 <= de <= ate <= 12:
        raise HTTPException(400, "Período inválido.")
    carteira, resultado, favorecidos, _ = _contas_pagar()
    return {**despesas.calcular(cont, carteira, resultado, de, ate, favorecidos=favorecidos), "meses_fechados": cont.meses_fechados}


@app.get("/api/caixa/painel")
def caixa_painel():
    """Painel do Fluxo de Caixa: cascata da geração de caixa (DFC) e tendência/provisões dos próximos meses."""
    cont = _conteudo()
    real = caixa.realizado(cont)
    carteira, resultado, _, lanc = _contas_pagar()
    proj = caixa.projetado(cont, real, _movimentos(carteira, resultado), carteira.entradas, dt.date.today(), sugestao_entradas(lanc))
    return {"realizado": real, "projetado": proj}


@app.post("/api/banco/importar")
def banco_importar():
    """Validação da migração: gera o banco (Dados\\validacao\\Hoth.db) a partir da planilha configurada. Só LÊ a planilha."""
    from ..banco import validacao
    if not _trava.acquire(blocking=False):
        raise HTTPException(409, "Já existe uma gravação em andamento. Aguarde.")
    try:
        return validacao.gerar(_caminho_planilha())
    finally:
        _trava.release()


PASTA_RELATORIOS = config.RAIZ / "Dados" / "validacao" / "relatorios"


class Confirmacao(BaseModel):
    confirmacao: str


@app.get("/api/banco/troca")
def banco_troca_estado():
    from ..banco.troca import pode_trocar
    c = fonte_dados.caminhos()
    return {"fonte": c["fonte"], "banco": str(c["banco"]), "planilha": str(c["planilha"]),
            **pode_trocar(c["planilha"], PASTA_RELATORIOS)}


@app.post("/api/banco/trocar")
def banco_trocar(req: Confirmacao):
    """A troca para o banco (só com o relatório de validação ✓ e a confirmação digitada)."""
    from ..banco.troca import trocar
    if req.confirmacao.strip().upper() != "TROCAR":
        raise HTTPException(400, "Digite TROCAR para confirmar.")
    c = fonte_dados.caminhos()
    if c["fonte"] == "banco":
        raise HTTPException(400, "O app já usa o banco de dados.")
    return _gravando(lambda: trocar(c["planilha"], c["banco"], c["espelho"], PASTA_RELATORIOS))


@app.post("/api/banco/voltar")
def banco_voltar(req: Confirmacao):
    from ..banco.troca import voltar_para_planilha
    if req.confirmacao.strip().upper() != "VOLTAR":
        raise HTTPException(400, "Digite VOLTAR para confirmar.")
    return _gravando(lambda: voltar_para_planilha(fonte_dados.caminhos()["banco"]))


@app.post("/api/banco/relatorio")
def banco_relatorio():
    """Relatório de validação completo (importação + conferência + cenários, só em cópias) — arquivado. Leva minutos."""
    from ..banco.relatorio import gerar_relatorio
    if not _trava.acquire(blocking=False):
        raise HTTPException(409, "Já existe uma gravação em andamento. Aguarde.")
    try:
        return gerar_relatorio(_caminho_planilha(), config.RAIZ / "Dados" / "validacao" / "trabalho", PASTA_RELATORIOS)
    finally:
        _trava.release()


@app.get("/api/banco/relatorios")
def banco_relatorios():
    from ..banco.relatorio import listar_relatorios
    return listar_relatorios(PASTA_RELATORIOS)


@app.get("/api/banco/relatorios/{nome}")
def banco_relatorio_ler(nome: str):
    from ..banco.relatorio import ler_relatorio
    try:
        return ler_relatorio(PASTA_RELATORIOS, nome)
    except (ValueError, OSError):
        raise HTTPException(404, "Relatório não encontrado.")


@app.post("/api/banco/cenarios")
def banco_cenarios():
    """Roda os cenários (extrato, Caixa Loja, reclassificar, dado antigo, comentário, manual, ajustes, orçamento, DRE
    Manual, fatura, fechar/reabrir, regra fixa) numa CÓPIA da planilha e num banco gerado dela, e compara. Leva minutos
    (o Excel grava a cópia a cada cenário). A planilha oficial só é copiada."""
    from ..banco.cenarios import rodar
    if not _trava.acquire(blocking=False):
        raise HTTPException(409, "Já existe uma gravação em andamento. Aguarde.")
    try:
        pasta = config.RAIZ / "Dados" / "validacao" / "cenarios"
        r = rodar(_caminho_planilha(), pasta, progresso=lambda m: None)
        return {"ok": all(x["ok"] for x in r), "cenarios": r, "quando": dt.datetime.now().replace(microsecond=0).isoformat()}
    finally:
        _trava.release()


@app.get("/api/banco/conferencia")
def banco_conferencia():
    """Planilha × banco: dados campo a campo, regras e indicadores mês a mês."""
    from ..banco import validacao
    return validacao.conferir_arquivos(_caminho_planilha())


@app.get("/api/fechamento")
def fechamento_ler():
    """Situação do fechamento: quantos meses estão fechados e o que falta conferir no próximo."""
    cont = _conteudo()
    mf = cont.meses_fechados
    proximo = mf + 1 if mf < 12 else None
    pend = fechamento.checar(cont, calcular_dfc(cont), proximo) if proximo else []
    return {"ano": cont.estrutura.ano, "meses_fechados": mf, "proximo": proximo, "pendencias": pend}


# ---------------------------------------------------------------- checklist do Painel
MANUAIS = {"dia": {"comprovantes"}, "mes": {"loterica_mes", "impressos", "fechar"}}


def _arquivo_checklist() -> Path:
    return DADOS / "checklist.json"


def _marcados() -> dict:
    try:
        return json.loads(_arquivo_checklist().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_cp_fundo = {"rodando": False}


def _cp_em_segundo_plano():
    """Calcula o contas a pagar (comprovantes, faturas e conciliação) sem segurar a tela que pediu."""
    if _cp_fundo["rodando"]:
        return

    def calcular():
        try:
            _contas_pagar()
        except Exception:  # noqa: BLE001 — o erro aparece quando a tela do contas a pagar abrir
            pass
        finally:
            _cp_fundo["rodando"] = False
    _cp_fundo["rodando"] = True
    threading.Thread(target=calcular, daemon=True).start()


def _cp_dia() -> dict | None:
    """Contas a pagar do dia, só com o RET (rápido: lê o arquivo de títulos, sem extratos nem comprovantes)."""
    from .. import cp_dia
    try:
        arq = _arquivo_titulos()
        if not arq.caminho.exists():
            return None
        k = (str(arq.caminho), arq.assinatura(), dt.date.today())
        if _dia_cache.get("chave") != k:
            carteira = arq.ler()
            ult = next((a for a in reversed(carteira.auditoria) if a["acao"] == "Importação RET"), None)
            _dia_cache.update(chave=k, carteira=carteira,
                              valor=cp_dia.montar(carteira.titulos, hoje=dt.date.today(), ultima_importacao=ult["quando"] if ult else None))
        return _dia_cache["valor"]
    except (OSError, KeyError, ValueError):
        return None


_dia_cache: dict = {}


@app.get("/api/cp/dia")
def cp_dia_ler():
    """O dia do contas a pagar, só com o RET: em aberto = falta pagar; saiu do RET = pago."""
    r = _cp_dia()
    if r is None:
        raise HTTPException(404, "Ainda não há títulos: importe o contas a pagar em aberto do RET.")
    return r


@app.get("/api/cp/buscar")
def cp_buscar(q: str = ""):
    from .. import cp_dia
    if not _cp_dia() or not q.strip():
        return {"itens": []}
    return {"itens": cp_dia.buscar(_dia_cache["carteira"].titulos, _termos_busca(q), lambda t: _texto_busca(t, {}))}


@app.get("/api/checklist")
def checklist_ler():
    """Checklist diário e do fechamento do mês em aberto: o que o app verifica vem marcado; o resto o usuário marca."""
    from .. import checklist
    cont = _conteudo()
    mf = cont.meses_fechados
    pend = fechamento.checar(cont, calcular_dfc(cont), mf + 1) if mf < 12 else []
    cp = _cp_dia()
    falta = None
    if mf < 12:
        try:
            from .. import central
            reg = central.registro(_raiz_fechamento(), cont.estrutura.ano, mf + 1)
            falta = [central.TIPOS[t].titulo for t in central.faltando(reg)]
        except OSError:
            falta = None   # pasta da rede fora do ar: o item fica pendente com aviso
    return checklist.montar(cont.lancamentos, meses_fechados=mf, ano=cont.estrutura.ano, hoje=dt.date.today(),
                            pendencias_mes=pend, marcados=_marcados(), relatorios_faltando=falta, contas_pagar=cp)


# ---------------------------------------------------------------- central de relatórios

def _raiz_fechamento() -> Path:
    return Path(config.carregar().get("pasta_fechamento") or config.PADRAO["pasta_fechamento"])


def _mes_central(cont, mes: int | None) -> int:
    m = mes or min(cont.meses_fechados + 1, 12)
    if not 1 <= m <= 12:
        raise HTTPException(400, "Mês inválido.")
    return m


@app.get("/api/central")
def central_ler(mes: int | None = None):
    """Cartões dos relatórios do mês, o que já foi importado e as propostas para a DRE Manual."""
    from .. import central
    cont = _conteudo()
    ano, m = cont.estrutura.ano, _mes_central(cont, mes)
    raiz = _raiz_fechamento()
    try:
        reg = central.registro(raiz, ano, m)
        pasta, erro_pasta = str(central.pasta_mes(raiz, ano, m, criar=False)), ""
    except OSError as e:
        reg, pasta, erro_pasta = {}, "", f"Não consegui abrir a pasta do fechamento ({e})."
    def importado(tid):
        r = reg.get(tid)
        if not r:
            return None
        resumo = {k: v for k, v in (r.get("resumo") or {}).items() if not k.startswith("_")}
        if tid == "santander" and "_linhas" in (r.get("resumo") or {}):
            resumo["conciliacao"] = central.conciliar_santander(r["resumo"]["_linhas"], cont.lancamentos, ano, m)
        return {**r, "resumo": resumo}
    cartoes = [{"id": t.id, "titulo": t.titulo, "grupo": t.grupo, "descricao": t.descricao, "ext": list(t.ext),
                "multiplo": t.multiplo, "obrigatorio": t.id in central.OBRIGATORIOS, "subpasta": t.subpasta,
                "importado": importado(t.id)} for t in central.TIPOS.values()]
    por_chave = {chave(c.nome): c for c in cont.estrutura.contas if c.dre_manual}
    vals = {(chave(d["conta"]), int(d["mes"])): d["valor"] for d in cont.dre_manual if d["ano"] == ano}
    props = []
    for p in central.propostas(reg, config.carregar()):
        c = por_chave.get(chave(p["conta"]))
        if not c:
            continue
        atual = vals.get((chave(c.nome), m))
        props.append({"codigo": c.codigo, "conta": c.nome, "atual": atual, "proposto": p["valor"], "origem": p["origem"],
                      "diferenca": round(p["valor"] - (atual or 0), 2)})
    tem_curvas = all(t in reg for t in central.CURVAS)
    try:
        gerado = (_arquivo_setores().pasta / f"{ano}-{m:02d}" / "resultado.json").exists()
    except (OSError, KeyError):
        gerado = False
    setor = {"curvas": tem_curvas, "gerado": gerado, **(reg.get("_setores") or {})}
    return {"setores": setor, "ano": ano, "mes": m, "meses_fechados": cont.meses_fechados, "fechado": m <= cont.meses_fechados,
            "pasta": pasta, "erro_pasta": erro_pasta, "cartoes": cartoes, "propostas": props,
            "faltando": [central.TIPOS[t].titulo for t in central.faltando(reg)],
            "assinatura": dre.assinatura_dre_manual([d for d in cont.dre_manual if d["ano"] == ano])}


class MesCentral(BaseModel):
    mes: int


@app.post("/api/central/setores")
def central_gerar_setores(req: MesCentral):
    """Gera (de novo) o Desempenho por setor do mês com as 4 Curvas ABC já arquivadas, sem reimportar."""
    from .. import central
    cont = _conteudo()
    ano, m = cont.estrutura.ano, _mes_central(cont, req.mes)
    return _gravando(lambda: {"detalhe": _central_setores(central, _raiz_fechamento(), ano, m)})


@app.post("/api/central/importar")
async def central_importar(mes: int = Form(...), tipo: str = Form(...), arquivos: list[UploadFile] = File(...)):
    """Lê o relatório, arquiva na pasta do mês com o nome padrão e devolve o resumo. A DRE não muda aqui."""
    from .. import central
    cont = _conteudo()
    ano, m = cont.estrutura.ano, _mes_central(cont, mes)
    lidos = [(a.filename or "arquivo", await a.read()) for a in arquivos]
    try:
        resumo = central.ler(tipo, lidos, config.carregar())
    except central.ErroCentral as e:
        raise HTTPException(400, str(e))
    sessao = acesso.atual.get()
    raiz = _raiz_fechamento()

    def fazer():
        try:
            gravados = central.arquivar(raiz, ano, m, tipo, lidos, resumo, usuario=sessao.nome if sessao else "")
        except OSError as e:
            raise ValueError(f"Não consegui gravar na pasta do fechamento: {e}")
        aviso = _central_setores(central, raiz, ano, m) if tipo in central.CURVAS else ""
        return {"detalhe": f"{central.TIPOS[tipo].titulo} arquivado ({len(gravados)} arquivo{'s' if len(gravados) > 1 else ''})",
                "arquivos": gravados, "resumo": {k: v for k, v in resumo.items() if not k.startswith("_")}, "aviso": aviso}

    return _gravando(fazer)


def _central_setores(central, raiz, ano, m) -> str:
    """Com as 4 Curvas ABC do mês arquivadas, atualiza o Desempenho por setor (mesma regra da tela de setores)."""
    reg = central.registro(raiz, ano, m)
    falta = [central.TIPOS[t].titulo for t in central.CURVAS if t not in reg]
    if falta:
        return "Desempenho por setor: falta " + ", ".join(falta) + "."
    try:
        lidos, arquivos = {}, {}
        for t, papel in central.CURVAS.items():
            p = Path(reg[t]["arquivos"][0])
            conteudo = p.read_bytes()
            arquivos[papel] = (p.name, conteudo)
            lidos[papel] = setores.ler_curva(conteudo, p.name)
        resultado = setores.processar(lidos, f"{ano}-{m:02d}")
        if resultado["estado"] != "FINAL":
            texto = "Desempenho por setor não atualizado: " + "; ".join(str(b) for b in resultado["bloqueios"][:3])
        else:
            _arquivo_setores().gravar(resultado, arquivos, substituir=True)
            texto = "Desempenho por setor atualizado."
    except (setores.ErroSetores, OSError) as e:
        texto = f"Desempenho por setor não atualizado: {e}"
    try:   # o resultado fica no registro do mês: o cartão mostra mesmo depois que o aviso some
        central.anotar(raiz, ano, m, "_setores", {"texto": texto, "ok": texto.endswith("atualizado."),
                                                  "quando": dt.datetime.now().isoformat(timespec="seconds")})
    except OSError:
        pass
    return texto


class Marcar(BaseModel):
    tipo: str      # "dia" | "mes"
    periodo: str   # AAAA-MM-DD | AAAA-MM
    id: str
    feito: bool


@app.post("/api/checklist/marcar")
def checklist_marcar(req: Marcar):
    if req.tipo not in MANUAIS or req.id not in MANUAIS[req.tipo]:
        raise HTTPException(400, "Este item é marcado pelo próprio app.")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}" if req.tipo == "dia" else r"\d{4}-\d{2}", req.periodo):
        raise HTTPException(400, "Período inválido.")
    dados = _marcados()
    lista = set(dados.setdefault(req.tipo, {}).get(req.periodo, []))
    (lista.add if req.feito else lista.discard)(req.id)
    dados[req.tipo][req.periodo] = sorted(lista)
    if req.tipo == "dia":   # guarda só os últimos 90 dias
        dados["dia"] = dict(sorted(dados["dia"].items())[-90:])
    DADOS.mkdir(parents=True, exist_ok=True)
    tmp = _arquivo_checklist().with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _arquivo_checklist())
    return {"ok": True}


class Fechar(BaseModel):
    acao: str           # "fechar" | "reabrir"
    motivo: str = ""
    confirmar: bool = False


@app.post("/api/fechamento")
def fechamento_gravar(req: Fechar):
    def fazer():
        cont = fonte_dados.ler_conteudo()
        mf, ano = cont.meses_fechados, cont.estrutura.ano
        nomes = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
        motivo = req.motivo.strip()
        if req.acao == "fechar":
            if mf >= 12:
                raise ValueError("Os 12 meses já estão fechados.")
            pend = fechamento.checar(cont, calcular_dfc(cont), mf + 1)
            if pend and not req.confirmar:
                raise HTTPException(409, "Pendências: " + "; ".join(p["texto"] for p in pend) + ". Feche mesmo assim informando o motivo.")
            if pend and len(motivo) < 3:
                raise ValueError("Com pendência, escreva o motivo para fechar mesmo assim.")
            novo = mf + 1
            detalhe = f"{nomes[novo - 1].capitalize()}/{ano} fechado ({mf} → {novo} meses fechados)" + (
                f" com {len(pend)} pendência(s): " + "; ".join(p["texto"] for p in pend) if pend else "") + (f" · motivo: {motivo}" if motivo else "")
            acao = "Fechamento do mês"
        elif req.acao == "reabrir":
            if mf <= 0:
                raise ValueError("Não há mês fechado para reabrir.")
            if len(motivo) < 3:
                raise ValueError("Escreva o motivo para reabrir o mês.")
            novo = mf - 1
            detalhe = f"{nomes[mf - 1].capitalize()}/{ano} reaberto ({mf} → {novo} meses fechados) · motivo: {motivo}"
            acao = "Reabertura do mês"
        else:
            raise ValueError("Ação inválida.")
        _planilha().definir_meses_fechados(novo, acao=acao, detalhe=detalhe)
        return {"detalhe": detalhe, "meses_fechados": novo}

    return _gravando(fazer)


@app.get("/api/dre-manual")
def dre_manual_ler():
    """Grade das contas com "Valor na DRE = Manual": conta × mês, como está na aba DRE Manual."""
    cont = _conteudo()
    vals = {(chave(d["conta"]), int(d["mes"])): d["valor"] for d in cont.dre_manual if d["ano"] == cont.estrutura.ano}
    grupos = {g.codigo: g.nome for g in cont.estrutura.grupos}
    contas = [{"codigo": c.codigo, "conta": c.nome, "grupo": grupos.get(c.grupo_na_dre or c.grupo, ""),
               "valores": [vals.get((chave(c.nome), m)) for m in range(1, 13)]}
              for c in sorted(cont.estrutura.contas, key=lambda c: c.codigo) if c.dre_manual]
    return {"ano": cont.estrutura.ano, "meses_fechados": cont.meses_fechados, "contas": contas,
            "assinatura": dre.assinatura_dre_manual([d for d in cont.dre_manual if d["ano"] == cont.estrutura.ano])}


class AlteracaoManual(BaseModel):
    codigo: str
    mes: int = Field(ge=1, le=12)
    valor: float | None = None


class GravarDreManual(BaseModel):
    alteracoes: list[AlteracaoManual]
    assinatura: str
    motivo: str = ""
    confirmar: bool = False


@app.post("/api/dre-manual")
def dre_manual_gravar(req: GravarDreManual):
    def fazer():
        cont = fonte_dados.ler_conteudo()
        ano = cont.estrutura.ano
        atuais = [d for d in cont.dre_manual if d["ano"] == ano]
        if dre.assinatura_dre_manual(atuais) != req.assinatura:
            raise ValueError("A DRE Manual mudou na planilha depois que a tela abriu. Recarregue a tela.")
        if len(req.motivo.strip()) < 3:
            raise ValueError("Escreva o motivo da alteração (fica no histórico).")
        manuais = {c.codigo: c for c in cont.estrutura.contas if c.dre_manual}
        for a in req.alteracoes:
            if a.codigo not in manuais:
                raise ValueError(f"A conta {a.codigo} não é de DRE Manual.")
        vals = {(chave(d["conta"]), int(d["mes"])): d["valor"] for d in atuais}
        atual = {(c.codigo, m): vals.get((chave(c.nome), m)) for c in manuais.values() for m in range(1, 13)}
        mud = dre.diff_dre_manual(atual, [a.model_dump() for a in req.alteracoes])
        if not mud:
            raise ValueError("Nada mudou.")
        fechados = sorted({m["mes"] for m in mud if m["mes"] <= cont.meses_fechados})
        if fechados and not req.confirmar:
            raise HTTPException(409, f"{', '.join(f'{m:02d}/{ano}' for m in fechados)} já está fechado. Confirme para alterar mesmo assim.")
        detalhe = "; ".join(f"{manuais[m['codigo']].nome} {m['mes']:02d}/{ano}: {_txt(m['antes']) if m['antes'] is not None else '(vazio)'} → "
                            f"{_txt(m['valor']) if m['valor'] is not None else '(vazio)'}" for m in mud) + f" · motivo: {req.motivo.strip()}"
        info = _planilha().gravar_dre_manual(mud, detalhe=detalhe)
        return {"detalhe": detalhe, "alterados": len(mud), "backup": str(info["backup"])}

    return _gravando(fazer)


@app.get("/api/dre")
def dre_ler():
    """DRE completa: grupos, contas e linhas de resultado, mês a mês, com o orçado (mesma regra da aba DRE)."""
    return dre.completa(_conteudo())


@app.post("/api/relatorio/planilha/abrir")
def relatorio_planilha():
    """A "Hoth – Fechamento Financeiro" gerada da fonte atual, só com valores (para reunião e contador). Como na DRE:
    a janela do app não baixa arquivos, então grava em Downloads (ou Documentos) e abre no Excel deste PC."""
    from ..banco.planilha_gerada import gerar_xlsx
    cont = _conteudo()
    pasta = next((p for p in (Path.home() / "Downloads", Path.home() / "Documents") if p.exists()), Path.home())
    destino = pasta / f"Hoth - Fechamento Financeiro {cont.estrutura.ano} (gerada {dt.datetime.now():%Y-%m-%d %H%M}).xlsx"
    gerar_xlsx(cont, destino)
    try:
        os.startfile(destino)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass
    return {"detalhe": f"Planilha gerada: {destino.name}", "arquivo": str(destino)}


@app.get("/api/dre/detalhe")
def dre_detalhe(conta: str, meses: str):
    """Lançamentos, valores da DRE Manual e ajustes que formam o valor da conta nos meses pedidos."""
    try:
        return dre.detalhe(_conteudo(), conta, _meses(meses))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/dre/excel")
def dre_excel(de: int = 1, ate: int = 12):
    if not 1 <= de <= ate <= 12:
        raise HTTPException(400, "Período inválido.")
    nome = f"DRE Gerencial {de:02d}-{ate:02d} {dt.date.today():%Y-%m-%d}.xlsx"
    return Response(dre.exportar(_conteudo(), de, ate), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(nome)}"})


class ExportarDre(BaseModel):
    de: int
    ate: int


@app.post("/api/dre/excel/abrir")
def dre_excel_abrir(req: ExportarDre):
    """Na janela do app não há download: grava o .xlsx em Downloads (ou Documentos) e abre no Excel deste PC."""
    if not 1 <= req.de <= req.ate <= 12:
        raise HTTPException(400, "Período inválido.")
    pasta = next((p for p in (Path.home() / "Downloads", Path.home() / "Documents") if p.exists()), Path.home())
    destino = pasta / f"DRE Gerencial {req.de:02d}-{req.ate:02d} {dt.datetime.now():%Y-%m-%d %H%M}.xlsx"
    destino.write_bytes(dre.exportar(_conteudo(), req.de, req.ate))
    try:
        os.startfile(destino)  # type: ignore[attr-defined]  (só existe no Windows)
    except (AttributeError, OSError):
        pass
    return {"detalhe": f"DRE exportada: {destino.name}", "arquivo": str(destino)}


@app.get("/api/pendencias")
def pendencias():
    """Números do menu, só com o RET: boletos em atraso (em aberto no RET) e linhas de malote com boleto sugerido."""
    d = _cp_dia()
    if d is None:
        return {"situacoes": [], "para_ligar": 0}
    return {"situacoes": [{"situacao": "vencido", "texto": "Em atraso no RET", "quantidade": len(d["atrasados"]),
                           "valor": d["valor_atrasados"]}],
            "para_ligar": len(sugestoes_malote(_dia_cache["carteira"]))}


# ---------------------------------------------------------------- desempenho por setor (Curva ABC do RET)
_setor_sessoes: dict[str, dict] = {}


def _arquivo_setores() -> setores.ArquivoSetores:
    cfg = config.carregar()
    return setores.ArquivoSetores(Path(cfg.get("pasta_setores") or Path(cfg["planilha"]).parent / "Setores"))


@app.post("/api/setores/previa")
async def setores_previa(periodo: str = Form(...), geral: UploadFile = File(...), acougue: UploadFile = File(...),
                         hortifruti: UploadFile = File(...), padaria: UploadFile = File(...)):
    """Os 4 relatórios Curva ABC do mesmo mês -> conferência completa. Nada é gravado aqui."""
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", periodo):
        raise HTTPException(400, "Escolha o mês do relatório.")
    arquivos, lidos = {}, {}
    try:
        for papel, up in (("geral", geral), ("acougue", acougue), ("hortifruti", hortifruti), ("padaria", padaria)):
            conteudo = await up.read()
            arquivos[papel] = (up.filename or f"{papel}.xls", conteudo)
            lidos[papel] = setores.ler_curva(conteudo, up.filename or papel)
        resultado = setores.processar(lidos, periodo)
    except setores.ErroSetores as e:
        raise HTTPException(400, str(e))
    token = secrets.token_urlsafe(12)
    _setor_sessoes.clear()   # uma prévia por vez: são arquivos grandes
    _setor_sessoes[token] = {"resultado": resultado, "arquivos": arquivos}
    existente = _arquivo_setores().ler(periodo)
    return {"token": token, "ja_existe": existente is not None,
            **{k: resultado[k] for k in ("periodo", "estado", "bloqueios", "fontes", "total", "indicadores", "conciliacao",
                                         "divergencias", "lucro_x_venda_menos_cmv", "abc_diferente_do_controle", "alertas")}}


class GravarSetores(BaseModel):
    token: str
    substituir: bool = False


@app.post("/api/setores/gravar")
def setores_gravar(req: GravarSetores):
    s = _setor_sessoes.get(req.token)
    if not s:
        raise HTTPException(400, "A prévia expirou. Envie os arquivos de novo.")
    try:
        destino = _arquivo_setores().gravar(s["resultado"], s["arquivos"], substituir=req.substituir)
    except setores.ErroSetores as e:
        raise HTTPException(400, str(e))
    except OSError as e:
        raise HTTPException(400, f"Não consegui gravar na pasta Setores: {e}")
    _setor_sessoes.pop(req.token, None)
    return {"detalhe": f"{s['resultado']['periodo']} gravado: {len(s['resultado']['produtos'])} produtos", "pasta": str(destino)}


@app.get("/api/setores")
def setores_lista():
    return {"pasta": str(_arquivo_setores().pasta), "periodos": _arquivo_setores().periodos()}


@app.get("/api/setores/produto/{codigo}")
def setores_produto(codigo: str):
    """Histórico de um produto em todos os meses importados (mesmo código; só leitura dos resultado.json)."""
    return {"codigo": codigo, "historico": setores.historico_produto(_arquivo_setores(), codigo)}


@app.get("/api/setores/{periodo}")
def setores_periodo(periodo: str):
    arq = _arquivo_setores()
    atual = arq.ler(periodo)
    if not atual:
        raise HTTPException(404, f"{periodo} não foi importado.")
    ano, mes = map(int, periodo.split("-"))
    anterior = arq.ler(f"{ano - (mes == 1)}-{12 if mes == 1 else mes - 1:02d}")
    return {**atual, "comparacao": setores.comparar(atual, anterior)}


class Preferencias(BaseModel):
    tema: str


def _arquivo_preferencias() -> Path:
    return DADOS / "preferencias.json"


@app.get("/api/preferencias")
def preferencias_ler():
    try:
        return json.loads(_arquivo_preferencias().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"tema": "escuro"}


@app.post("/api/preferencias")
def preferencias_gravar(req: Preferencias):
    if req.tema not in ("escuro", "claro"):
        raise HTTPException(400, "Tema inválido.")
    _arquivo_preferencias().parent.mkdir(parents=True, exist_ok=True)
    _arquivo_preferencias().write_text(json.dumps({"tema": req.tema}), encoding="utf-8")
    return {"tema": req.tema}


@app.get("/api/cp/categorias")
def cp_categorias():
    """Fornecedores dos títulos (em aberto primeiro) com a categoria de cada um."""
    carteira, resultado, *_ = _contas_pagar()
    efetivas, origem = _categorias_efetivas(carteira)
    # Sugestão pela conta do plano que o classificador deu ao boleto: grupo 03 (CPV) = mercadoria.
    grupo_da_conta = {chave(c.nome): c.grupo for c in _conteudo().estrutura.contas}
    nomes = {chave(n): n for n in carteira.nomes_categorias()}
    sugerir = lambda conta: (nomes.get("MERCADORIA") if grupo_da_conta.get(chave(conta)) == "03"
                             else nomes.get("DESPESA")) if conta else ""
    forn = {}
    for t in carteira.titulos:
        cod = str(t.get("codigo") or "")
        if not cod:
            continue
        f = forn.setdefault(cod, {"codigo": cod, "fornecedor": t["fornecedor"], "categoria": efetivas.get(cod, ""),
                                  "origem": origem.get(cod, ""), "titulos": 0, "em_aberto": 0.0, "sugestao": "",
                                  "conta": ""})
        if not f["sugestao"] and t.get("conta"):
            f["sugestao"], f["conta"] = sugerir(t["conta"]) or "", t["conta"]
        f["titulos"] += 1
        if resultado.get(t["id"], {}).get("situacao") in ("vencido", "a_vencer", "aguardando_fatura", "no_malote"):
            f["em_aberto"] = round(f["em_aberto"] + float(t["valor"] or 0), 2)
    lista = sorted(forn.values(), key=lambda f: (f["origem"] == "voce", -f["em_aberto"], f["fornecedor"]))
    return {"categorias": carteira.nomes_categorias(), "fornecedores": lista,
            "pendentes": sum(1 for f in lista if not f["categoria"]),
            "da_versao_loja": sum(1 for f in lista if f["origem"] == "exemplo")}


class ItemCategoria(BaseModel):
    codigo: str
    fornecedor: str = ""
    categoria: str


class Categorias(BaseModel):
    itens: list[ItemCategoria] = []
    nova: str = ""


@app.post("/api/cp/categorias")
def cp_categorias_salvar(req: Categorias):
    def fazer():
        carteira = _arquivo_titulos().ler()
        partes = []
        if req.nova.strip():
            partes.append(f"categoria nova {criar_categoria(carteira, req.nova)}")
        if req.itens:
            definir_categorias(carteira, [i.model_dump() for i in req.itens])
            partes.append(f"{len(req.itens)} fornecedor(es) classificados")
        if not partes:
            raise ValueError("Nada para gravar.")
        _gravar_carteira(carteira, "Categorias", "; ".join(partes))
        detalhe = "; ".join(partes)
        return {"detalhe": detalhe[:1].upper() + detalhe[1:], "aviso_fluxo": _fluxo_status["aviso"]}

    return _gravando(fazer)


@app.get("/api/fluxo")
def fluxo(de: dt.date | None = None, ate: dt.date | None = None):
    carteira, resultado, _, lanc = _contas_pagar()
    hoje = dt.date.today()
    de = de or hoje
    ate = ate or hoje + dt.timedelta(days=30)
    if ate < de:
        raise HTTPException(400, "A data final é anterior à inicial.")
    if (ate - de).days > 800:
        raise HTTPException(400, "Escolha um período de até 2 anos.")
    movs = _movimentos(carteira, resultado)
    calc = calcular(movs, carteira.entradas, de, ate, carteira.nomes_categorias())
    no_periodo = [m for m in movs if de <= m["data"] <= ate]
    arq = _arquivo_fluxo()
    return {**calc, "meses": por_mes(calc["dias"], calc["categorias"]),
            "titulos": sorted(no_periodo, key=lambda m: (m["data"], -m["valor"]))[:500],
            "sem_categoria": sum(1 for m in no_periodo if m["categoria"] == SEM_CATEGORIA),
            "entradas_lancadas": sorted([e for e in carteira.entradas if isinstance(e.get("data"), dt.date)],
                                        key=lambda e: e["data"]),
            "sugestao": sugestao_entradas(lanc), "planilha": str(arq.caminho), "planilha_existe": arq.caminho.exists(),
            "aviso_planilha": _fluxo_status["aviso"]}


class Entrada(BaseModel):
    data: dt.date
    descricao: str
    valor: float
    forma: str = ""
    repetir_ate: dt.date | None = None   # repete no mesmo dia da semana até essa data


class Entradas(BaseModel):
    incluir: list[Entrada] = []
    remover: list[str] = []


@app.post("/api/fluxo/entradas")
def fluxo_entradas(req: Entradas):
    def fazer():
        carteira = _arquivo_titulos().ler()
        antes = len(carteira.entradas)
        carteira.entradas = [e for e in carteira.entradas if e["id"] not in set(req.remover)]
        removidas = antes - len(carteira.entradas)
        novas = 0
        for e in req.incluir:
            if e.valor <= 0 or not e.descricao.strip():
                raise ValueError("Cada entrada precisa de descrição e valor maior que zero.")
            d = e.data
            while True:
                carteira.entradas.append({"id": secrets.token_hex(6).upper(), "data": d, "descricao": e.descricao.strip(),
                                          "valor": round(e.valor, 2), "forma": e.forma.strip()})
                novas += 1
                d += dt.timedelta(days=7)
                if not e.repetir_ate or d > e.repetir_ate or novas > 200:
                    break
        detalhe = f"{novas} entrada(s) incluída(s), {removidas} removida(s)"
        _gravar_carteira(carteira, "Entradas", detalhe)
        return {"detalhe": detalhe, "aviso_fluxo": _fluxo_status["aviso"]}

    return _gravando(fazer)


@app.post("/api/fluxo/planilha")
def fluxo_planilha():
    def fazer():
        carteira, resultado, *_ = _contas_pagar()
        aviso = _atualizar_planilha_fluxo(carteira, resultado)
        _fluxo_status["aviso"] = aviso
        if aviso:
            raise ValueError(aviso)
        return {"detalhe": f"Planilha atualizada: {_arquivo_fluxo().caminho}"}

    return _gravando(fazer)


# ------------------------------------------------- aprendizado das classificações
@app.get("/api/aprendizado")
def aprendizado(busca: str = "", banco: str = "", sentido: str = ""):
    """O que o classificador aprendeu: cada descrição já classificada (por banco e sentido), a conta mais usada e a
    consistência; e as regras fixas (por fornecedor e por descrição) que valem antes do aprendizado."""
    cont = _conteudo()
    bruto = fonte_dados.regras_fixas_brutas()
    regras = [{"tipo": "descricao" if k.startswith("desc:") else "fornecedor", "chave": k,
               "nome": r.get("descricao") or r.get("fornecedor") or "", "conta": r.get("conta", "")}
              for k, r in sorted(bruto.items())]
    grupos: dict = {}
    for l in cont.lancamentos:
        if not l.get("conta") or not l.get("descricao"):
            continue
        k = (l["banco"], chave(l["descricao"]), (l["valor"] or 0) > 0)
        g = grupos.setdefault(k, {"descricao": l["descricao"], "contas": Counter()})
        g["contas"][l["conta"]] += 1
    termos = chave(busca).split()
    saida = []
    for (b, desc, entrada), g in grupos.items():
        if (banco and b != banco) or (sentido and sentido != ("entrada" if entrada else "saída")) \
                or not all(t in desc for t in termos):
            continue
        conta, n = g["contas"].most_common(1)[0]
        total = sum(g["contas"].values())
        k_desc = chave_regra_descricao(g["descricao"])
        k_cod = codigo_fornecedor(g["descricao"])
        regra = k_desc if k_desc in bruto else (k_cod if k_cod in bruto else None)
        saida.append({"banco": b, "descricao": g["descricao"], "sentido": "entrada" if entrada else "saída",
                      "vezes": total, "conta": conta, "consistencia": round(n / total, 2),
                      "outras": [{"conta": c, "vezes": q} for c, q in g["contas"].most_common()[1:4]], "regra": regra})
    saida.sort(key=lambda x: (x["consistencia"] >= 0.95, -x["vezes"]))   # divididas primeiro (são as que pedem decisão)
    return {"regras": regras, "aprendidos": saida[:300], "total": len(saida), "arquivo_regras": _origem_regras()}


class RegraReq(BaseModel):
    tipo: str            # fornecedor | descricao
    chave: str           # código do fornecedor ("00487") ou a descrição
    nome: str = ""
    conta: str | None    # None = tirar a regra; "" = sempre revisar


@app.post("/api/aprendizado/regra")
def aprendizado_regra(req: RegraReq):
    def fazer():
        if req.tipo == "descricao":
            k = req.chave if req.chave.startswith("desc:") else chave_regra_descricao(req.chave)
        elif req.tipo == "fornecedor" and re.fullmatch(r"\d{3,6}", req.chave.strip()):
            k = req.chave.strip()
        else:
            raise ValueError("Regra inválida: use o código do fornecedor (ex.: 00487) ou uma descrição.")
        conta = req.conta
        if conta:
            validas = {chave(c): c for c in _planilha().contas()}
            if chave(conta) not in validas:
                raise ValueError(f"Conta não existe no Plano de Contas: {conta}")
            conta = validas[chave(conta)]
        fonte_dados.salvar_regra(k, req.nome or req.chave, conta)
        texto = "removida" if conta is None else ("sempre revisar" if conta == "" else f"sempre {conta}")
        return {"detalhe": f"Regra {texto}: {req.nome or req.chave}"}

    return _gravando(fazer)


# ----------------------------------------------------------- fatura do cartão
_fat_cache: dict = {}       # caminho -> (mtime, resumo lido)
_fat_sessoes: dict[str, dict] = {}


def _pastas_fatura() -> list[Path]:
    cfg = config.carregar()
    return [Path(p) for p in [cfg.get("pasta_faturas"), DADOS / "Faturas"] if p]


def _ler_fatura(caminho: Path) -> dict:
    mt = caminho.stat().st_mtime
    if caminho not in _fat_cache or _fat_cache[caminho][0] != mt:
        _fat_cache[caminho] = (mt, ler_fatura(caminho, config.carregar().get("senha_fatura", "")))
    return _fat_cache[caminho][1]


def _fatura_permitida(arquivo: str) -> Path:
    alvo = Path(arquivo).resolve()
    if not any(p.resolve() in alvo.parents for p in _pastas_fatura() if p.exists()) or not alvo.is_file():
        raise HTTPException(404, "Fatura não encontrada na pasta de faturas")
    return alvo


@app.get("/api/fatura/lista")
def fatura_lista():
    carteira, *_ = _contas_pagar()
    lanc = _conteudo().lancamentos
    abertas = {(f["vencimento"], round(float(f["total"] or 0), 2)): f for f in carteira.faturas if f.get("situacao") == "aberta"}
    ano = _conteudo().estrutura.ano
    saida, ignoradas, vistos = [], 0, set()
    for pasta in _pastas_fatura():
        for p in listar_pdfs(pasta):
            try:
                f = _ler_fatura(p)
            except (SenhaFatura, ValueError):
                ignoradas += 1        # layout antigo (2024–2025) ou PDF que não é fatura
                continue
            k = (f["vencimento"], round(f["total"], 2))
            if f["vencimento"].year != ano or k in vistos:   # só o ano da planilha; cópias repetidas uma vez só
                continue
            vistos.add(k)
            aberta = abertas.get(k)
            deb = achar_debito(f, lanc, carteira.debitos_abertos()) if not aberta else []
            mao = aberta_a_mao(f, lanc) if not aberta and not deb else None
            situacao = ("aberta" if aberta else "pronta" if len(deb) == 1 else "aberta_mao" if mao
                        else "sem_debito" if not deb else "varios_debitos")
            saida.append({"arquivo": str(p), "nome": p.name, "pasta": p.parent.name, "vencimento": f["vencimento"],
                          "total": f["total"], "itens": len(f["itens"]), "confere": abs(f["total"] - f["soma_itens"]) < 0.005,
                          "situacao": situacao, "aberta_em": aberta.get("aberta_em") if aberta else None,
                          "aberta_mao": mao["data"] if mao else None,
                          "debito": {"data": deb[0]["data"], "valor": deb[0]["valor"]} if len(deb) == 1 else None})
    # Débitos de fatura no extrato que ainda não foram abertos (falta o PDF?)
    ja = {(x["vencimento"], round(x["total"], 2)) for x in saida}
    sem_pdf = [{"data": l["data"], "valor": l["valor"], "descricao": l["descricao"]} for l in lanc
               if l["banco"] == "Santander" and l.get("data") and DEBITO.search(str(l["descricao"]))
               and l["id"] not in carteira.debitos_abertos()
               and not any(k[1] == round(-l["valor"], 2) for k in ja)]
    ordem = {"pronta": 0, "sem_debito": 1, "varios_debitos": 2, "aberta": 3, "aberta_mao": 4}
    saida.sort(key=lambda x: (ordem[x["situacao"]], -x["vencimento"].toordinal()))
    return {"faturas": saida, "debitos_sem_pdf": sorted(sem_pdf, key=lambda x: x["data"]), "ignoradas": ignoradas,
            "pasta": str(_pastas_fatura()[0]) if _pastas_fatura() else "",
            "abertas": sorted(carteira.faturas, key=lambda f: f["vencimento"], reverse=True)}


class PreviaFatura(BaseModel):
    arquivo: str
    agrupar: bool = False


def _previa_fatura(caminho: Path, agrupar: bool):
    carteira, *_ = _contas_pagar()
    cont = _conteudo()
    f = _ler_fatura(caminho)
    if abs(f["total"] - f["soma_itens"]) >= 0.005:
        raise HTTPException(400, f"A soma das compras ({f['soma_itens']:.2f}) não bate com o total da fatura "
                                 f"({f['total']:.2f}). Não é seguro abrir esta fatura automaticamente.")
    if any(x.get("situacao") == "aberta" and x["vencimento"] == f["vencimento"]
           and abs(float(x["total"] or 0) - f["total"]) < 0.005 for x in carteira.faturas):
        raise HTTPException(400, f"A fatura de vencimento {f['vencimento']:%d/%m/%Y} já foi aberta.")
    debitos = achar_debito(f, cont.lancamentos, carteira.debitos_abertos())
    itens = agrupar_itens(f["itens"]) if agrupar else [dict(x) for x in f["itens"]]
    clf = Classificador(cont.lancamentos, None, fonte_dados.regras_fixas())
    classificar_itens(itens, cont.lancamentos, clf)
    lancs = itens_como_lancamentos(itens, debitos[0]) if len(debitos) == 1 else []
    for x, l in zip(itens, lancs):
        x["id"] = l["id"]
    token = secrets.token_urlsafe(12)
    _fat_sessoes[token] = {"arquivo": str(caminho), "agrupar": agrupar, "itens": itens, "lancs": lancs,
                           "debito": debitos[0] if len(debitos) == 1 else None, "fatura": f}
    return {"token": token, "arquivo": caminho.name, "vencimento": f["vencimento"], "fechamento": f["fechamento"],
            "total": f["total"], "cartao": f["cartao"], "agrupada": agrupar,
            "debito": {"data": debitos[0]["data"], "valor": debitos[0]["valor"], "descricao": debitos[0]["descricao"],
                       "conta": debitos[0].get("conta", "")} if len(debitos) == 1 else None,
            "aviso": "" if len(debitos) == 1 else (
                "O débito desta fatura ainda não está no extrato do Santander importado. Importe o extrato e tente de novo."
                if not debitos else f"Há {len(debitos)} débitos com esse valor; abra pela planilha."),
            "itens": [{"id": x.get("id", str(i)), "data_compra": x["data_compra"], "descricao": x["descricao"],
                       "valor": x["valor"], "texto_fatura": x["texto_fatura"], "proposta": x.get("proposta", ""),
                       "regra": x.get("regra", ""), "confianca": x.get("confianca", ""),
                       "sugestoes": x.get("sugestoes", [])} for i, x in enumerate(itens)]}


@app.post("/api/fatura/previa")
def fatura_previa(req: PreviaFatura):
    try:
        return _previa_fatura(_fatura_permitida(req.arquivo), req.agrupar)
    except SenhaFatura as e:
        raise HTTPException(400, str(e))


@app.post("/api/fatura/enviar")
async def fatura_enviar(arquivo: UploadFile = File(...)):
    dados = await arquivo.read()
    if Path(arquivo.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(400, "Envie o PDF da fatura do cartão.")
    pasta = DADOS / "Faturas"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{Path(arquivo.filename).stem} [{hashlib.sha256(dados).hexdigest()[:8]}].pdf"
    if not destino.exists():
        destino.write_bytes(dados)
    try:
        return _previa_fatura(destino, False)
    except (SenhaFatura, ValueError) as e:
        raise HTTPException(400, str(e))


class GravarFatura(BaseModel):
    token: str
    escolhas: dict[str, str]


@app.post("/api/fatura/gravar")
def fatura_gravar(req: GravarFatura):
    s = _fat_sessoes.get(req.token)
    if not s:
        raise HTTPException(404, "Prévia expirada. Abra a fatura de novo.")
    if not s["debito"]:
        raise HTTPException(400, "Sem o débito da fatura no extrato não dá para abrir.")

    def fazer():
        validas = {chave(c): c for c in _planilha().contas()}
        invalidas = sorted({c for c in req.escolhas.values() if c and chave(c) not in validas})
        if invalidas:
            raise ValueError("Contas que não existem no Plano de Contas: " + "; ".join(invalidas))
        titulos = _arquivo_titulos()
        if titulos.caminho.exists():   # o registro da fatura vai para lá: confere antes de mexer na planilha
            titulos._uso.verificar_livre()
        nome = Path(s["arquivo"]).name
        registros, pendentes = [], 0
        for x, l in zip(s["itens"], s["lancs"]):
            conta = validas.get(chave(req.escolhas.get(l["id"], "")), "")
            pendentes += not conta
            modo = ("pendente de revisão" if not conta else
                    f"automática ({x['regra']}, {x['confianca']})" if conta == x.get("proposta") else "revisão manual")
            registros.append({**l, "conta": conta, "origem": f"Fatura do cartão: {modo}", "referencia": nome,
                              "observacao": f"Compra em {x['data_compra']:%d/%m/%Y} · fatura venc. "
                                            f"{s['fatura']['vencimento']:%d/%m/%Y} · {x['texto_fatura']}"})
        d = s["debito"]
        detalhe = (f"Fatura do cartão venc. {s['fatura']['vencimento']:%d/%m/%Y} ({s['fatura']['total']:.2f}): débito de "
                   f"{d['data']:%d/%m/%Y} trocado por {len(registros)} compras ({pendentes} sem conta)")
        info = _planilha().substituir_lancamentos([d["id"]], registros, acao="Fatura do cartão", detalhe=detalhe,
                                                  arquivo=s["arquivo"])
        carteira = _arquivo_titulos().ler()
        carteira.faturas.append({
            "id": f"F{s['fatura']['vencimento']:%Y%m%d}-{len(carteira.faturas) + 1}", "vencimento": s["fatura"]["vencimento"],
            "total": s["fatura"]["total"], "cartao": s["fatura"]["cartao"], "arquivo": s["arquivo"],
            "sha256": fatura_sha256(s["arquivo"]), "id_debito": d["id"], "data_debito": d["data"],
            "descricao_debito": d["descricao"], "conta_debito": d.get("conta", ""), "origem_debito": d.get("origem", ""),
            "itens": len(registros), "ids_itens": ";".join(r["id"] for r in registros), "agrupada": "Sim" if s["agrupar"] else "Não",
            "situacao": "aberta", "aberta_em": dt.datetime.now().replace(microsecond=0), "backup": str(info["backup"])})
        _gravar_carteira(carteira, "Fatura do cartão", detalhe)
        _fat_sessoes.pop(req.token, None)
        return {"detalhe": detalhe, "backup": str(info["backup"]), "aviso_fluxo": _fluxo_status["aviso"]}

    return _gravando(fazer)


class Desfazer(BaseModel):
    id: str


@app.post("/api/fatura/desfazer")
def fatura_desfazer(req: Desfazer):
    def fazer():
        carteira = _arquivo_titulos().ler()
        f = next((x for x in carteira.faturas if x["id"] == req.id and x.get("situacao") == "aberta"), None)
        if not f:
            raise ValueError("Fatura não encontrada ou já desfeita.")
        debito = {"id": str(f["id_debito"]), "banco": "Santander", "data": f["data_debito"],
                  "descricao": f["descricao_debito"], "documento": "", "valor": -round(float(f["total"]), 2),
                  "conta": f.get("conta_debito") or "", "origem": f.get("origem_debito") or "Fatura desfeita",
                  "referencia": "", "observacao": f"Fatura venc. {f['vencimento']:%d/%m/%Y} desfeita no app"}
        ids = [i for i in str(f["ids_itens"]).split(";") if i]
        detalhe = f"Fatura venc. {f['vencimento']:%d/%m/%Y} desfeita: {len(ids)} compras voltaram a ser o débito"
        info = _planilha().substituir_lancamentos(ids, [debito], acao="Desfazer fatura", detalhe=detalhe)
        f["situacao"] = "desfeita"
        _gravar_carteira(carteira, "Desfazer fatura", detalhe)
        return {"detalhe": detalhe, "backup": str(info["backup"])}

    return _gravando(fazer)


# --------------------------------------------------------------- lançamentos
@app.get("/api/lancamentos")
def lancamentos(busca: str = "", banco: str = "", mes: int = 0, conta: str = "", pendentes: bool = False,
                de: dt.date | None = None, ate: dt.date | None = None, vmin: float | None = None, vmax: float | None = None,
                tipo: str = "", origem: str = "", ordem: str = "data", desc: bool = True, pagina: int = 1, por_pagina: int = 100):
    """Consulta: texto (descrição, observação, documento, referência, conta, valor), banco, mês ou período por data,
    faixa de valor (pelo tamanho, sem sinal), entrada/saída, origem. Devolve também os totais do filtro."""
    lanc = _conteudo().lancamentos
    termos = chave(busca).split()
    org = chave(origem)

    def passa(l):
        d, v = l["data"], float(l["valor"] or 0)
        return ((not banco or l["banco"] == banco) and (not mes or (d and d.month == mes))
                and (not de or (d and d >= de)) and (not ate or (d and d <= ate))
                and (vmin is None or abs(v) >= vmin) and (vmax is None or abs(v) <= vmax)
                and (tipo != "entrada" or v > 0) and (tipo != "saida" or v < 0)
                and (not conta or l["conta"] == conta) and (not pendentes or not l["conta"])
                and (not org or org in chave(l.get("origem") or ""))
                and all(t in chave(f"{l['descricao']} {l['observacao']} {l.get('documento') or ''} {l.get('referencia') or ''} "
                                   f"{l['conta']} {abs(v):.2f} {dinheiro_br(abs(v))}") for t in termos))
    sel = [l for l in lanc if passa(l)]
    chaves = {"valor": lambda l: abs(float(l["valor"] or 0)), "banco": lambda l: l["banco"] or "",
              "conta": lambda l: l["conta"] or "", "descricao": lambda l: l["descricao"] or ""}
    sel.sort(key=chaves.get(ordem, lambda l: (l["data"] or dt.date.min)), reverse=desc)
    ini = (max(pagina, 1) - 1) * por_pagina
    entradas = sum(l["valor"] for l in sel if l["valor"] > 0)
    saidas = sum(l["valor"] for l in sel if l["valor"] < 0)
    origens = sorted({(l.get("origem") or "").split(":")[0].split(" em ")[0].strip() for l in lanc} - {""})
    campos = ("id", "banco", "data", "descricao", "documento", "valor", "conta", "codigo", "grupo", "origem", "referencia",
              "observacao", "importado_em")
    return {"total": len(sel), "soma": round(entradas + saidas, 2), "entradas": round(entradas, 2), "saidas": round(saidas, 2),
            "origens": origens, "editavel_banco": colagem.BANCO,
            "itens": [{k: l.get(k) for k in campos} for l in sel[ini:ini + por_pagina]]}


def dinheiro_br(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


class EdicaoLancamento(BaseModel):
    id: str = ""
    data: dt.date | None = None
    descricao: str | None = None
    valor: float | None = None
    conta: str | None = None
    observacao: str | None = None
    motivo: str = ""
    confirmar: bool = False     # confirma mês fechado / possível duplicado


def _lanc_caixa(cont, id_: str) -> dict:
    l = next((x for x in cont.lancamentos if x["id"] == id_), None)
    if not l:
        raise HTTPException(404, "Lançamento não encontrado (a planilha mudou?). Atualize a tela.")
    if l["banco"] != colagem.BANCO:
        raise HTTPException(400, f"Só lançamentos do {colagem.BANCO} podem ser alterados aqui; os de banco vêm do extrato.")
    return l


def _exigir(req: EdicaoLancamento, cont, datas: list):
    if len(req.motivo.strip()) < 3:
        raise HTTPException(400, "Escreva o motivo da alteração (fica no histórico).")
    fechados = [d for d in datas if d and d.year == cont.estrutura.ano and d.month <= cont.meses_fechados]
    if fechados and not req.confirmar:
        raise HTTPException(409, f"{fechados[0]:%m/%Y} já está fechado. Confirme para alterar mesmo assim.")


def _txt(v):
    if isinstance(v, dt.date):
        return f"{v:%d/%m/%Y}"
    if isinstance(v, (int, float)):
        return dinheiro_br(v)
    return f'"{v}"' if v else "(vazio)"


@app.post("/api/lancamentos/editar")
def lancamento_editar(req: EdicaoLancamento):
    def fazer():
        cont = fonte_dados.ler_conteudo()   # leitura fresca
        l = _lanc_caixa(cont, req.id)
        validas = {chave(c.nome): c.nome for c in cont.estrutura.contas}
        novo = {k: v for k, v in req.model_dump(include={"data", "descricao", "valor", "conta", "observacao"}).items() if v is not None}
        if "conta" in novo:
            if novo["conta"] and chave(novo["conta"]) not in validas:
                raise ValueError(f"Conta não existe: {novo['conta']}")
            novo["conta"] = validas.get(chave(novo["conta"]), "")
        if "valor" in novo and not novo["valor"]:
            raise ValueError("O valor não pode ser zero (para tirar o lançamento, use Excluir).")
        mud = {k: v for k, v in novo.items() if (l.get(k) or "") != (v or "") and not (k == "valor" and abs(float(l[k] or 0) - v) < 0.005)}
        if not mud:
            raise ValueError("Nada mudou.")
        _exigir(req, cont, [l["data"], mud.get("data")])
        detalhe = (f"{colagem.BANCO} {l['data']:%d/%m/%Y} \"{l['descricao']}\" (ID {l['id']}): "
                   + "; ".join(f"{k} {_txt(l.get(k))} → {_txt(v)}" for k, v in mud.items()) + f" · motivo: {req.motivo.strip()}")
        info = _planilha().editar_lancamento(l["id"], mud, origem=f"Editado no app em {dt.date.today():%d/%m/%Y}",
                                             acao="Edição de lançamento", detalhe=detalhe)
        return {"detalhe": detalhe, "backup": str(info["backup"])}

    return _gravando(fazer)


class Comentario(BaseModel):
    id: str
    observacao: str = ""


def detalhe_comentario(l: dict, nova: str) -> str:
    """Linha da Auditoria de um comentário: qual lançamento e o texto antes → depois."""
    return (f"{l['banco']} {l['data']:%d/%m/%Y} \"{l['descricao']}\" (ID {l['id']}): observação "
            f"{_txt(l.get('observacao') or '')} → {_txt(nova)}")


@app.post("/api/lancamentos/comentar")
def lancamento_comentar(req: Comentario):
    """Comentário (coluna Observação) em qualquer lançamento, inclusive de banco. Só a observação muda: valor, data,
    conta e origem ficam como vieram do extrato. Não pede mês aberto, porque não altera valor."""
    def fazer():
        cont = fonte_dados.ler_conteudo()
        l = next((x for x in cont.lancamentos if x["id"] == req.id), None)
        if not l:
            raise HTTPException(404, "Lançamento não encontrado (a planilha mudou?). Atualize a tela.")
        nova = req.observacao.strip()
        if nova == (l.get("observacao") or "").strip():
            raise ValueError("Nada mudou.")
        detalhe = detalhe_comentario(l, nova)
        info = _planilha().editar_lancamento(l["id"], {"observacao": nova}, origem=l.get("origem") or None,
                                             acao="Comentário em lançamento", detalhe=detalhe)
        return {"detalhe": detalhe, "backup": str(info["backup"])}

    return _gravando(fazer)


@app.post("/api/lancamentos/excluir")
def lancamento_excluir(req: EdicaoLancamento):
    def fazer():
        cont = fonte_dados.ler_conteudo()
        l = _lanc_caixa(cont, req.id)
        _exigir(req, cont, [l["data"]])
        detalhe = (f"{colagem.BANCO} {l['data']:%d/%m/%Y} \"{l['descricao']}\" {_txt(l['valor'])} conta {_txt(l['conta'])} "
                   f"(ID {l['id']}) excluído · motivo: {req.motivo.strip()}")
        info = _planilha().substituir_lancamentos([l["id"]], [], acao="Exclusão de lançamento", detalhe=detalhe)
        return {"detalhe": detalhe, "backup": str(info["backup"])}

    return _gravando(fazer)


@app.post("/api/lancamentos/incluir")
def lancamento_incluir(req: EdicaoLancamento):
    def fazer():
        cont = fonte_dados.ler_conteudo()
        if not req.data or not (req.descricao or "").strip() or not req.valor:
            raise ValueError("Preencha data, descrição e valor (entrada positiva, saída negativa).")
        validas = {chave(c.nome): c.nome for c in cont.estrutura.contas}
        if req.conta and chave(req.conta) not in validas:
            raise ValueError(f"Conta não existe: {req.conta}")
        _exigir(req, cont, [req.data])
        iguais = [x for x in cont.lancamentos if x["banco"] == colagem.BANCO and x["data"] == req.data
                  and abs(float(x["valor"] or 0) - req.valor) < 0.005]
        if iguais and not req.confirmar:
            raise HTTPException(409, f"Já existe no {colagem.BANCO} um lançamento de {_txt(req.valor)} em {req.data:%d/%m/%Y} "
                                     f"(\"{iguais[0]['descricao']}\"). Confirme se não é duplicado.")
        novo = {"id": f"MAN{dt.datetime.now():%Y%m%d%H%M%S}{secrets.token_hex(2).upper()}", "banco": colagem.BANCO,
                "data": req.data, "descricao": req.descricao.strip(), "documento": "", "valor": round(req.valor, 2),
                "conta": validas.get(chave(req.conta or ""), ""), "origem": f"Lançado no app em {dt.date.today():%d/%m/%Y}",
                "referencia": "Lançamento manual", "observacao": (req.observacao or "").strip()}
        detalhe = (f"{colagem.BANCO} {req.data:%d/%m/%Y} \"{novo['descricao']}\" {_txt(novo['valor'])} conta {_txt(novo['conta'])} "
                   f"incluído · motivo: {req.motivo.strip()}")
        info = _planilha().gravar_lancamentos([novo], acao="Lançamento manual", detalhe=detalhe, arquivo="")
        return {"detalhe": detalhe, "id": novo["id"], "backup": str(info["backup"])}

    return _gravando(fazer)


class Reclassificar(BaseModel):
    ids: list[str]
    conta: str


@app.post("/api/lancamentos/reclassificar")
def reclassificar(req: Reclassificar):
    cont = _conteudo()
    validas = {chave(c.nome): c.nome for c in cont.estrutura.contas}
    if req.conta and chave(req.conta) not in validas:
        raise HTTPException(400, f"Conta não existe: {req.conta}")
    conta = validas.get(chave(req.conta), "")
    origem = f"Reclassificado no app em {dt.date.today():%d/%m/%Y}"

    def fazer():
        info = _planilha().reclassificar(req.ids, conta, origem)
        return {"alterados": info["alterados"], "backup": str(info["backup"])}

    return _gravando(fazer)


@app.get("/api/contas")
def contas():
    return [c.nome for c in sorted(_conteudo().estrutura.contas, key=lambda c: c.codigo) if c.ativa]


# ------------------------------------------------------------ plano de contas
def _plano_json(ed, cont):
    uso = _uso(cont)
    grupos = {g.codigo: g.nome for g in ed.est.grupos}
    return {
        "grupos": [{"codigo": g.codigo, "nome": g.nome, "natureza": g.natureza, "entra_dre": g.entra_dre,
                    "entra_dfc": g.entra_dfc, "resultado_apos": g.resultado_apos,
                    "base_percentual": g.base_percentual} for g in ed.est.grupos],
        "contas": [{"codigo": c.codigo, "nome": c.nome, "grupo": c.grupo, "grupo_nome": grupos.get(c.grupo, ""),
                    "grupo_dre": c.grupo_dre, "entra_dfc": c.entra_dfc, "entra_dre": c.entra_dre,
                    "dre_manual": c.dre_manual, "fixo_variavel": c.fixo_variavel, "ativa": c.ativa,
                    "observacao": c.observacao,
                    "uso": uso.get(c.nome, 0) + sum(uso.get(a, 0) for a, n in ed.renomeacoes.items() if n == c.nome)}
                   for c in sorted(ed.est.contas, key=lambda c: (list(grupos).index(c.grupo)
                                                                 if c.grupo in grupos else 99, c.ordem, c.codigo))],
        "rascunho": ed.operacoes, "renomeacoes": ed.renomeacoes,
    }


@app.get("/api/plano")
def plano():
    cont = _conteudo()
    try:
        ed = editor_com_rascunho(cont.estrutura, _uso(cont), _rascunho().operacoes())
    except ErroPlano as e:
        _rascunho().limpar()
        raise HTTPException(409, f"O rascunho não vale mais para a planilha atual e foi descartado: {e}")
    return _plano_json(ed, cont)


@app.post("/api/plano/operacao")
def plano_operacao(op: dict):
    cont = _conteudo()
    ops = _rascunho().operacoes()
    try:
        ed = editor_com_rascunho(cont.estrutura, _uso(cont), ops)
        ed.aplicar(op)
    except ErroPlano as e:
        raise HTTPException(400, str(e))
    _rascunho().salvar(ops + [op])
    return _plano_json(ed, cont)


@app.delete("/api/plano/rascunho")
def plano_descartar():
    _rascunho().limpar()
    return plano()


@app.post("/api/plano/aplicar")
def plano_aplicar():
    ops = _rascunho().operacoes()
    if not ops:
        raise HTTPException(400, "Não há alterações para aplicar")

    def fazer():
        cont = fonte_dados.ler_conteudo()
        ed = editor_com_rascunho(cont.estrutura, _uso(cont), ops)
        cont.estrutura = ed.est
        aplicar_renomeacoes(cont, ed.renomeacoes)
        detalhe = f"{len(ops)} alterações no plano de contas/grupos"
        if ed.renomeacoes:
            detalhe += "; renomeadas/mescladas: " + "; ".join(f"{a} -> {n}" for a, n in ed.renomeacoes.items())
        bkp = _planilha().reconstruir(cont, "Alteração do plano", detalhe)
        _rascunho().limpar()
        return {"backup": str(bkp), "detalhe": detalhe}

    return _gravando(fazer)


# ----------------------------------------------------------------- versões
@app.get("/api/versoes")
def versoes():
    pl = _planilha()
    return {"backups": [{"arquivo": b.name, "tamanho": b.stat().st_size,
                         "data": dt.datetime.fromtimestamp(b.stat().st_mtime).replace(microsecond=0)}
                        for b in pl.listar_backups()],
            "auditoria": list(reversed(_conteudo().auditoria))}


class Restaurar(BaseModel):
    arquivo: str


@app.post("/api/versoes/restaurar")
def restaurar(req: Restaurar):
    pl = _planilha()
    alvo = pl.pasta_bkp / Path(req.arquivo).name  # só arquivos da pasta BKP
    return _gravando(lambda: {"backup": str(pl.restaurar(alvo))})


@app.get("/api/historico")
def historico_log(de: str | None = None, ate: str | None = None, acao: str | None = None, usuario: str | None = None,
                  busca: str | None = None, conta: str | None = None, pagina: int = 1):
    """Log detalhado (Configurações → Histórico): no banco, o histórico antes → depois + a Auditoria antiga da planilha;
    com a planilha como fonte, a aba Auditoria."""
    from ..banco import historico as hist
    filtros = dict(de=de, ate=ate, acao=acao or None, usuario=usuario or None, busca=(busca or "").strip() or None,
                   conta=(conta or "").strip() or None, pagina=pagina)
    f = _planilha()
    if fonte_dados.e_banco(f):
        return hist.listar(f.caminho, **filtros)
    return hist.listar_auditoria(_conteudo().auditoria, **filtros)


# --------------------------------------------------------------- frontend
if ESTATICO.exists():
    app.mount("/assets", StaticFiles(directory=ESTATICO / "assets"), name="assets")

    @app.get("/{caminho:path}")
    def spa(caminho: str):
        arquivo = ESTATICO / caminho
        if caminho and arquivo.is_file():
            return FileResponse(arquivo)
        return FileResponse(ESTATICO / "index.html")

