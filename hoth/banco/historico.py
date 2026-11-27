"""Histórico append-only do banco: o que mudou em cada gravação, registro a registro, antes → depois.

As diferenças saem de uma foto das tabelas tocadas tirada antes e depois da alteração, dentro da mesma transação
(`BancoEmUso._gravando`). Linhas idênticas não entram (a ordem das linhas não importa); uma linha que sai e outra que
entra com a mesma chave viram uma alteração com só os campos que mudaram.
"""
import json
from collections import Counter

# chave natural de cada tabela (o que identifica o registro para quem lê o log)
CHAVES: dict[str, tuple[str, ...]] = {
    "lancamento": ("id",),
    "saldo_informado": ("banco", "ano", "mes"),
    "ajuste_dre": ("ano", "mes", "conta", "tipo"),
    "orcamento": ("ano", "mes", "conta"),
    "dre_manual": ("ano", "mes", "conta"),
    "empresa": (),
    "regra_fixa": ("chave",),
    "grupo": ("codigo",),
    "conta": ("codigo",),
    "banco": ("nome",),
}


def foto(con, tabela: str, onde: str = "", args=()) -> list[dict]:
    """As linhas da tabela (ou só as do filtro `onde`) como dicionários. A coluna técnica `ordem` vai como `_ordem`:
    não conta como mudança, só ajuda a parear lançamentos de ID repetido ou vazio."""
    cur = con.execute(f"select * from {tabela}" + (f" where {onde}" if onde else ""), tuple(args))
    nomes = ["_ordem" if d[0] == "ordem" else d[0] for d in cur.description]
    return [dict(zip(nomes, r)) for r in cur]


def _rotulo(tabela: str, chave: tuple, linha: dict | None = None) -> str:
    if tabela == "empresa":
        return "Empresa"
    if tabela == "lancamento":
        if chave[0] not in (None, ""):
            return f"ID {chave[0]}"
        l = linha or {}
        return " · ".join(str(x) for x in ("sem ID", l.get("data"), l.get("descricao"), l.get("valor")) if x not in (None, ""))
    if tabela in ("orcamento", "dre_manual", "ajuste_dre", "saldo_informado") and len(chave) >= 3:
        if tabela == "saldo_informado":
            banco, ano, mes = chave
            return f"{ano}-{int(mes):02d} · {banco}" if isinstance(mes, (int, float)) else f"{ano}-{mes} · {banco}"
        ano, mes, *resto = chave
        m = f"{int(mes):02d}" if isinstance(mes, (int, float)) else str(mes)
        return " · ".join([f"{ano}-{m}", *(str(x) for x in resto if x not in (None, ""))])
    return " · ".join(str(x) for x in chave)


def _texto(v) -> str:
    """Valor comparável: 1 e 1.0 são o mesmo número (o Excel e o SQLite trocam um pelo outro)."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return json.dumps(v, ensure_ascii=False, default=str)


def _congelar(d: dict) -> tuple:
    return tuple(sorted((k, _texto(v)) for k, v in d.items() if k != "_ordem"))


def _limpo(d: dict) -> dict:
    return {k: v for k, v in d.items() if k != "_ordem"}


def diferencas(tabela: str, antes: list[dict], depois: list[dict]) -> list[dict]:
    ca, cd = Counter(_congelar(x) for x in antes), Counter(_congelar(x) for x in depois)
    so_antes, so_depois = ca - cd, cd - ca
    if not so_antes and not so_depois:
        return []
    def _sobra(linhas, cont):
        fora = []
        for x in linhas:
            f = _congelar(x)
            if cont[f] > 0:
                cont[f] -= 1
                fora.append(x)
        return fora

    saiu, entrou = _sobra(antes, so_antes), _sobra(depois, so_depois)
    campos = CHAVES.get(tabela, ())
    chave = lambda x: tuple(x.get(c) for c in campos)   # noqa: E731
    pares: dict[tuple, list] = {}
    for x in entrou:
        pares.setdefault(chave(x), []).append(x)
    itens = []
    for x in saiu:
        k = chave(x)
        if pares.get(k):
            cand = pares[k]   # mesma chave: prefere a mesma posição (ID repetido ou vazio)
            y = cand.pop(next((i for i, c in enumerate(cand) if "_ordem" in x and c.get("_ordem") == x["_ordem"]), 0))
            x, y = _limpo(x), _limpo(y)
            mud = [c for c in {**x, **y} if _texto(x.get(c)) != _texto(y.get(c))]
            if mud:
                itens.append({"tabela": tabela, "chave": _rotulo(tabela, k, y),
                              "antes": {c: x.get(c) for c in mud}, "depois": {c: y.get(c) for c in mud}})
        else:
            itens.append({"tabela": tabela, "chave": _rotulo(tabela, k, x), "antes": _limpo(x), "depois": None})
    for k, resto in pares.items():
        for y in resto:
            itens.append({"tabela": tabela, "chave": _rotulo(tabela, k, y), "antes": None, "depois": _limpo(y)})
    return itens


def _json(v):
    return None if v is None else json.dumps(v, ensure_ascii=False, default=str)


def registrar(con, itens: list[dict], *, quando: str, usuario: str, perfil: str, acao: str, tela: str, motivo: str, lote):
    con.executemany(
        "insert into historico (quando, usuario, perfil, acao, tela, tabela, chave, antes, depois, motivo, lote)"
        " values (?,?,?,?,?,?,?,?,?,?,?)",
        [(quando, usuario, perfil, acao, tela, i["tabela"], i["chave"], _json(i["antes"]), _json(i["depois"]), motivo, lote)
         for i in itens])


# ------------------------------------------------------------ leitura do log (Configurações → Histórico)
_UNIAO = """
select id, quando, usuario, perfil, acao, tela, tabela, chave, antes, depois, motivo, lote, 'app' as origem from historico
union all
select null, quando, '', '', acao, '', '', detalhe, null, null, detalhe, linhas, 'planilha' from auditoria_planilha
"""


def _filtros(de, ate, acao, usuario, busca, conta=None) -> tuple[str, list]:
    cond, args = [], []
    if de:
        cond.append("substr(quando, 1, 10) >= ?"); args.append(str(de)[:10])
    if ate:
        cond.append("substr(quando, 1, 10) <= ?"); args.append(str(ate)[:10])
    if acao:
        cond.append("acao = ?"); args.append(acao)
    if usuario:
        cond.append("usuario = ?"); args.append(usuario)
    if busca:
        cond.append("(chave like ? or motivo like ? or antes like ? or depois like ?)")
        args += [f"%{busca}%"] * 4
    if conta:   # a conta aparece no registro (ex.: "2026-03 · ALUGUEL") ou como valor no antes/depois
        cond.append("(chave like ? or antes like ? or depois like ?)")
        args += [f"%{conta}%", f'%"{conta}"%', f'%"{conta}"%']
    return (" where " + " and ".join(cond)) if cond else "", args


def listar(caminho, *, de=None, ate=None, acao=None, usuario=None, busca=None, conta=None, pagina: int = 1, por_pagina: int = 50) -> dict:
    """Histórico do banco + Auditoria antiga da planilha (origem "planilha"), mais novos primeiro, filtrado e paginado no SQL."""
    from . import esquema
    con = esquema.conectar(caminho, somente_leitura=True)
    try:
        onde, args = _filtros(de, ate, acao, usuario, busca, conta)
        base = f"select * from ({_UNIAO}){onde}"
        total = con.execute(f"select count(*) from ({base})", args).fetchone()[0]
        pagina = max(1, int(pagina))
        cur = con.execute(f"{base} order by quando desc, id desc limit ? offset ?", [*args, por_pagina, (pagina - 1) * por_pagina])
        nomes = [d[0] for d in cur.description]
        itens = []
        for r in cur:
            d = dict(zip(nomes, r))
            d["antes"] = json.loads(d["antes"]) if d["antes"] else None
            d["depois"] = json.loads(d["depois"]) if d["depois"] else None
            itens.append(d)
        acoes = [r[0] for r in con.execute(f"select distinct acao from ({_UNIAO}) where acao <> '' order by acao")]
        usuarios = [r[0] for r in con.execute("select distinct usuario from historico where usuario <> '' order by usuario")]
        return {"total": total, "itens": itens, "acoes": acoes, "usuarios": usuarios}
    finally:
        con.close()


def listar_auditoria(auditoria: list, *, de=None, ate=None, acao=None, usuario=None, busca=None, conta=None,
                     pagina: int = 1, por_pagina: int = 50) -> dict:
    """Fonte planilha: a aba Auditoria no mesmo formato do log (origem "planilha", sem antes/depois)."""
    def iso(v):
        return v.isoformat() if hasattr(v, "isoformat") else str(v or "")
    linhas = [{"id": None, "quando": iso(a[0]), "usuario": "", "perfil": "", "acao": a[1] or "", "tela": "", "tabela": "",
               "chave": a[2] or "", "antes": None, "depois": None, "motivo": a[2] or "", "lote": a[3], "origem": "planilha"}
              for a in auditoria]
    b = (busca or "").lower()
    sel = [x for x in linhas if (not de or x["quando"][:10] >= str(de)[:10]) and (not ate or x["quando"][:10] <= str(ate)[:10])
           and (not acao or x["acao"] == acao) and (not usuario) and (not b or b in x["chave"].lower())
           and (not conta or conta.lower() in x["chave"].lower())]
    sel.sort(key=lambda x: x["quando"], reverse=True)
    pagina = max(1, int(pagina))
    return {"total": len(sel), "itens": sel[(pagina - 1) * por_pagina: pagina * por_pagina],
            "acoes": sorted({x["acao"] for x in linhas if x["acao"]}), "usuarios": []}
