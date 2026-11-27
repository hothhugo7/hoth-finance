"""Importação planilha → banco, a partir do `Conteudo` que `planilha_atual.ler` já monta (a mesma leitura que o app
usa hoje) e das regras fixas (`Regras fixas.json`). Recria o banco do zero, numa transação só; nada é arredondado.
"""
import datetime as dt
import hashlib
import json
from pathlib import Path

from . import esquema


def para_banco(v):
    """Valor Python → SQLite, sem perder informação: data/hora em ISO; o resto como está (int, float, texto, None)."""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    return v


def _b(v) -> int:
    return 1 if v else 0


def hash_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def inserir_tudo(con, cont, regras_fixas: dict | None, *, auditoria: bool):
    """Insere o `Conteudo` (e as regras fixas, se dadas) nas tabelas vazias. Usado na importação e ao reconstruir."""
    est = cont.estrutura
    p = para_banco
    con.execute("insert into empresa values (?,?,?)", (est.empresa, est.ano, cont.meses_fechados))
    con.executemany("insert into grupo values (?,?,?,?,?,?,?,?)",
                    [(g.codigo, g.nome, g.natureza, _b(g.entra_dre), _b(g.entra_dfc), g.resultado_apos,
                      _b(g.base_percentual), i) for i, g in enumerate(est.grupos)])
    con.executemany("insert into conta values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(c.codigo, c.nome, c.grupo, c.grupo_dre, _b(c.entra_dfc), _b(c.entra_dre), c.fixo_variavel,
                      _b(c.ativa), c.ordem, c.ordem_dre, _b(c.dre_manual), c.observacao) for c in est.contas])
    con.executemany("insert into banco values (?,?,?,?,?)",
                    [(b.nome, b.tipo, b.saldo_inicial, _b(b.ativo), i) for i, b in enumerate(est.bancos)])
    con.executemany("insert into lancamento values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(i, l.get("id"), l.get("banco"), p(l.get("data")), l.get("descricao"), l.get("documento"),
                      l.get("valor"), l.get("conta"), l.get("codigo"), l.get("grupo"), l.get("origem"),
                      l.get("referencia"), l.get("observacao"), p(l.get("importado_em")))
                     for i, l in enumerate(cont.lancamentos)])
    con.executemany("insert into saldo_informado values (?,?,?,?,?)",
                    [(i, s["banco"], s["ano"], s["mes"], s["saldo"]) for i, s in enumerate(cont.saldos)])
    con.executemany("insert into ajuste_dre values (?,?,?,?,?,?,?)",
                    [(i, a["ano"], a["mes"], a["conta"], a["tipo"], a["valor"], a.get("motivo")) for i, a in enumerate(cont.ajustes)])
    con.executemany("insert into orcamento values (?,?,?,?,?)",
                    [(i, o["ano"], o["mes"], o["conta"], o["valor"]) for i, o in enumerate(cont.orcamento)])
    con.executemany("insert into dre_manual values (?,?,?,?,?)",
                    [(i, d["ano"], d["mes"], d["conta"], d["valor"]) for i, d in enumerate(cont.dre_manual)])
    if regras_fixas is not None:
        con.executemany("insert into regra_fixa values (?,?,?)",
                    [(k, r.get("conta"), json.dumps(r, ensure_ascii=False)) for k, r in regras_fixas.items()])
    if auditoria:
        con.executemany("insert into auditoria_planilha values (?,?,?,?,?,?,?)",
                    [(i, *[p(x) for x in a]) for i, a in enumerate(cont.auditoria)])


def _usuarios_existentes(destino) -> list[tuple]:
    import sqlite3
    if not Path(destino).exists():
        return []
    try:
        con = sqlite3.connect(destino)
        try:
            cols = {r[1] for r in con.execute("pragma table_info(usuario)")}
            foto = "foto" if "foto" in cols else "null"
            return con.execute(f"select nome, perfil, senha_hash, criado_em, ativo, {foto} from usuario").fetchall()
        finally:
            con.close()
    except sqlite3.Error:   # banco antigo sem a tabela, ou arquivo inválido
        return []


def importar(cont, regras_fixas: dict, destino: Path, *, origem: str, hash_planilha: str) -> dict:
    """Recria `destino` com tudo do `cont` e das regras fixas. Devolve {tabela: quantidade}.
    Os usuários de um banco anterior no mesmo caminho são mantidos (regerar não apaga quem tem acesso)."""
    usuarios = _usuarios_existentes(destino)
    con = esquema.criar(destino)
    try:
        with con:
            con.executemany("insert into usuario (nome, perfil, senha_hash, criado_em, ativo, foto) values (?,?,?,?,?,?)", usuarios)
            inserir_tudo(con, cont, regras_fixas, auditoria=True)
            agora = dt.datetime.now().replace(microsecond=0).isoformat()
            con.executemany("insert into metadados values (?,?)",
                            [("origem", origem), ("hash_planilha", hash_planilha), ("importado_em", agora)])
        tabelas = ["empresa", "grupo", "conta", "banco", "lancamento", "saldo_informado", "ajuste_dre", "orcamento",
                   "dre_manual", "regra_fixa", "auditoria_planilha"]
        return {t: con.execute(f"select count(*) from {t}").fetchone()[0] for t in tabelas}
    finally:
        con.close()
